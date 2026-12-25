"""Regression checks for the production review; all data is isolated in the test DB."""
import copy
import json
from unittest.mock import patch
from django.db import connection
from django.test import TestCase, Client, override_settings
from django.test.utils import CaptureQueriesContext
from tracking import domain as d
from tracking.models import Account, SiteState, Shift
from tracking.repository import locked_state, save_state
from .helpers import seeded, seed_database, NOW, FAST_HASHERS


@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ReviewRegressionTests(TestCase):
    def setUp(self):
        seed_database()
        self.client.force_login(Account.objects.get(pk='worker'))

    def post(self, action, data):
        return self.client.post('/api/action', json.dumps({'action': action, 'data': data}), content_type='application/json', HTTP_X_MESAI_REQUEST='1')

    @patch('tracking.domain.now_ms', return_value=NOW)
    def test_unchanged_poll_does_not_read_history_or_take_write_lock(self, _):
        full = self.client.get('/api/state?week=2026-11-02').json()
        with CaptureQueriesContext(connection) as queries:
            response = self.client.get('/api/state', {'week':'2026-11-02', 'since':full['syncToken']})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()['unchanged'])
        self.assertLess(len(response.content), 220)
        sql = '\n'.join(q['sql'].lower() for q in queries)
        for table in ['tracking_shift', 'tracking_attendance', 'tracking_auditevent', 'tracking_workrequest', 'tracking_snapshot']:
            self.assertNotIn(table, sql)
        self.assertNotIn('for update', sql)
        self.assertLessEqual(len(queries), 5)

    @patch('tracking.domain.now_ms', return_value=NOW)
    def test_poll_refreshes_on_change_week_minute_and_user(self, _):
        full = self.client.get('/api/state?week=2026-11-02').json()
        query = {'week':'2026-11-02', 'since':full['syncToken']}
        self.assertNotIn('unchanged', self.client.get('/api/state', query | {'week':'2026-11-09'}).json())
        with patch('tracking.domain.now_ms', return_value=NOW+60000):
            self.assertNotIn('unchanged', self.client.get('/api/state', query).json())
        other = Client(); other.force_login(Account.objects.get(pk='other'))
        self.assertNotIn('unchanged', other.get('/api/state', query).json())
        self.assertEqual(self.post('leave', {'date':'2026-11-02','reason':'İzin talebi'}).status_code, 200)
        refreshed = self.client.get('/api/state', query).json()
        self.assertNotIn('unchanged', refreshed)
        self.assertEqual(len(refreshed['requests']), 1)

    def test_unchanged_token_never_bypasses_session_revocation(self):
        full = self.client.get('/api/state').json()
        Account.objects.filter(pk='worker').update(is_active=False)
        self.assertEqual(self.client.get('/api/state', {'since':full['syncToken']}).status_code, 401)

    def test_temporary_password_blocks_early_action_branches(self):
        with locked_state() as (site,s):
            d.user(s,'worker')['mustChange'] = True; save_state(site,s)
        for action, data in [('weeklyPlan',{}), ('personRules',{}), ('lessons',{}), ('leave',{'date':'2026-11-02','reason':'İzin'})]:
            self.assertEqual(self.post(action,data).status_code, 403, action)

    def test_malformed_requests_return_errors_without_writes(self):
        revision = SiteState.objects.get(pk=1).revision
        self.client.force_login(Account.objects.get(pk='admin'))
        for action,data in [('leadership',{'teams':[None]*4}),('leadership',{'teams':[{'id':[]}]*4}),('rules',{}),('user',{'username':[]} )]:
            self.assertEqual(self.post(action,data).status_code, 400, action)
        for week in ['not-a-date','2026-02-30']:
            self.assertEqual(self.client.get('/api/state', {'week':week}).status_code, 400)
        self.assertEqual(SiteState.objects.get(pk=1).revision, revision)

    def test_body_size_limit_returns_json(self):
        with override_settings(DATA_UPLOAD_MAX_MEMORY_SIZE=100):
            response = self.client.post('/api/action', json.dumps({'action':'leave','data':{'reason':'x'*200}}), content_type='application/json', HTTP_X_MESAI_REQUEST='1')
        self.assertEqual(response.status_code,413)
        self.assertIn('error',response.json())

    def test_private_and_management_routes_do_not_accept_worker(self):
        for path in ['/api/backup','/api/backups','/api/qr','/api/kiosk']:
            self.assertEqual(self.client.get(path).status_code,403,path)
        for action in ['rules','team','holiday','leadership','manualPenalty','manualAttendance','decision','personRules']:
            self.assertEqual(self.post(action,{}).status_code,403,action)

    def test_inactive_employee_request_can_only_be_rejected(self):
        s=seeded(); worker=d.user(s,'worker'); boss=d.user(s,'admin')
        r=d.mutate(s,worker,'leave',{'date':'2026-11-02','reason':'İzin'},NOW)
        worker['active']=False
        with self.assertRaises(d.DomainError): d.mutate(s,boss,'decision',{'id':r['id'],'approve':True,'reduceMinutes':0},NOW)
        d.mutate(s,boss,'decision',{'id':r['id'],'approve':False},NOW)
        self.assertEqual(r['status'],'rejected')

    def test_adjacent_penalty_intervals_do_not_overcount_team_capacity(self):
        s=seeded(); s['teams'][0]['max']=2
        for ident,start,end in [('a',525,530),('b',530,535)]:
            s['shifts'].append(dict(id=ident,userId='lead',teamId='office',date='2026-11-02',start=start,end=end,kind='penalty',status='approved'))
        interval=dict(date='2026-11-02',start=525,end=540,kind='normal')
        d.validate_shift(s,d.user(s,'worker'),interval,now=NOW)
        s['teams'][0]['max']=1
        with self.assertRaises(d.DomainError): d.validate_shift(s,d.user(s,'worker'),interval,now=NOW)

    def test_persistence_updates_only_changed_records(self):
        with locked_state() as(site,s):
            for i in range(100):
                s['shifts'].append(dict(id='shift-'+str(i),userId='worker',teamId='office',date='2026-11-02',start=525,end=750,kind='normal',status='approved'))
            save_state(site,s,snapshot=False)
        with locked_state() as(site,s):
            s['shifts'][0]['status']='cancelled'
            with CaptureQueriesContext(connection) as queries: save_state(site,s,snapshot=False)
        self.assertLess(len(queries),30)
        self.assertEqual(Shift.objects.filter(status='cancelled').count(),1)
        self.assertEqual(Shift.objects.count(),100)
