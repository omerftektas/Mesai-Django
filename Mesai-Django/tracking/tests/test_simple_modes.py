import json
from django.test import TestCase,override_settings
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state,save_state
from .helpers import seed_database,NOW,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class SimpleModeTests(TestCase):
    def setUp(self):seed_database()
    def test_representative_work_mode_filters_private_data_without_removing_authority(self):
        with locked_state() as(site,s):
            d.mutate(s,d.user(s,'worker'),'leave',dict(date='2026-11-02'),NOW)
            d.mutate(s,d.user(s,'representative'),'leave',dict(date='2026-11-03'),NOW)
            d.notice(s,'management','Yöneticiye özel');d.notice(s,'representative','Kişisel bildirim');save_state(site,s)
        self.client.force_login(Account.objects.get(pk='representative'))
        management=self.client.get('/api/state?mode=management').json()
        work=self.client.get('/api/state?mode=work').json()
        self.assertEqual(len(management['requests']),2);self.assertEqual(len(work['requests']),1)
        self.assertEqual(work['requests'][0]['userId'],'representative')
        self.assertTrue(work['me']['canManage']);self.assertIsNone(work['todayOverview'])
        self.assertFalse(any(n['title']=='Yöneticiye özel' for n in work['notifications']))
        self.assertNotEqual(management['syncToken'],work['syncToken'])
        self.assertEqual(self.client.get('/django-admin/').status_code,200)
    def test_osman_always_management_and_only_qr_account_can_see_qr(self):
        with locked_state() as(site,s):
            from django.contrib.auth.hashers import make_password
            s['users'].append(dict(id='screen',username='qr',name='QR',role='kiosk',kind='part',teamId=None,active=True,mustChange=False,password=make_password('1234')));save_state(site,s)
        for who in ['admin','representative','worker']:
            self.client.force_login(Account.objects.get(pk=who))
            self.assertEqual(self.client.get('/kiosk/').status_code,403)
            self.assertEqual(self.client.get('/api/kiosk?key=old').status_code,403)
            self.assertEqual(self.client.get('/api/qr').status_code,403)
        self.client.force_login(Account.objects.get(pk='admin'))
        self.assertEqual(self.client.get('/api/state?mode=work').json()['viewMode'],'management')
        self.client.force_login(Account.objects.get(pk='screen'))
        self.assertEqual(self.client.get('/kiosk/').status_code,200)
        self.assertEqual(self.client.get('/api/kiosk').status_code,200)
    def test_daily_report_removed_without_deleting_existing_records(self):
        with locked_state() as(site,s):
            with self.assertRaises(d.DomainError) as caught:d.mutate(s,d.user(s,'lead'),'dailyReport',dict(teamId='office',result='normal'),NOW)
            self.assertEqual(caught.exception.status,410)
            d.create_case(s,d.user(s,'lead'),dict(kind='daily',teamId='office',title='Eski rapor',summary='Eski kayıt'),NOW);save_state(site,s)
        self.client.force_login(Account.objects.get(pk='admin'))
        self.assertFalse(self.client.get('/api/state').json()['cases'])
        from tracking.models import Case
        self.assertEqual(Case.objects.count(),1)

    def test_management_mode_cannot_create_personal_request(self):
        for who in ['admin','representative']:
            self.client.force_login(Account.objects.get(pk=who))
            for action in ['leave','weeklyPlan','makeupPlan','penaltyPlan','special','missingAttendance']:
                response=self.client.post('/api/action',json.dumps(dict(action=action,data={})),content_type='application/json',HTTP_X_MESAI_REQUEST='1',HTTP_X_MESAI_MODE='management')
                self.assertEqual(response.status_code,403,(who,action,response.content))
        self.client.force_login(Account.objects.get(pk='admin'))
        response=self.client.post('/api/action',json.dumps(dict(action='leave',data=dict(date='2026-11-02'))),content_type='application/json',HTTP_X_MESAI_REQUEST='1',HTTP_X_MESAI_MODE='work')
        self.assertEqual(response.status_code,403)

    def test_representative_work_mode_and_employee_can_create_requests(self):
        for who in ['representative','worker']:
            self.client.force_login(Account.objects.get(pk=who))
            response=self.client.post('/api/action',json.dumps(dict(action='leave',data=dict(date='2026-11-02'))),content_type='application/json',HTTP_X_MESAI_REQUEST='1',HTTP_X_MESAI_MODE='work')
            self.assertEqual(response.status_code,200,response.content)
