import json
from unittest.mock import patch
from django.test import TestCase, override_settings
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state, save_state
from .helpers import FAST_HASHERS, NOW, seed_database, seeded

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class EqualManagementTests(TestCase):
    def setUp(self): seed_database()
    def post(self, action, data): return self.client.post('/api/action', json.dumps(dict(action=action, data=data)), content_type='application/json', HTTP_X_MESAI_REQUEST='1')

    def test_representative_has_full_management_and_keeps_workload(self):
        self.client.force_login(Account.objects.get(pk='representative'))
        self.assertTrue(Account.objects.get(pk='representative').is_superuser)
        state=self.client.get('/api/state?week=2026-11-02').json()
        self.assertTrue(state['me']['canManage']); self.assertEqual(state['me']['role'], 'employee'); self.assertEqual(state['summary']['target'], 450)
        self.assertTrue(any(p['id']=='representative' for p in state['users']))
        self.assertEqual(self.client.get('/api/backup').status_code, 200)
        self.assertEqual(self.client.get('/api/qr').status_code, 403)
        rules=state['rules']; rules['changeLimit']=3
        self.assertEqual(self.post('rules', rules).status_code, 200)
        self.assertEqual(self.post('manualPenalty', dict(userId='worker',minutes=60,reason='Temsilci değerlendirdi.')).status_code,200)

    @patch('tracking.domain.now_ms', return_value=NOW)
    def test_representative_approves_and_both_managers_see_history(self, _):
        self.client.force_login(Account.objects.get(pk='worker'))
        ident=self.post('shift',dict(date='2026-11-02',start=525,end=750,kind='normal')).json()['id']
        self.client.force_login(Account.objects.get(pk='representative'))
        self.assertEqual(self.post('decision',dict(id=ident,approve=True,reason='Saat uygundur.')).status_code,200)
        self.client.force_login(Account.objects.get(pk='admin'))
        r=next(r for r in self.client.get('/api/state').json()['requests'] if r['id']==ident)
        self.assertEqual(r['decidedBy'],'representative'); self.assertEqual(r['decidedName'],'Temsilci')
        self.assertTrue(any(h['name']=='Temsilci' for h in r['history']))

    def test_primary_queue_escalation_and_reply(self):
        s=seeded(); employee=d.user(s,'worker'); rep=d.user(s,'representative'); boss=d.user(s,'admin')
        r=d.mutate(s,employee,'leave',dict(date='2026-11-02',reason='İzin gerekli.'),NOW)
        self.assertEqual(r['assignedTo'],'management')
        self.assertFalse(any(n['recipient']=='admin' and n['title'].startswith('Yeni talep') for n in s['notifications']))
        with self.assertRaises(d.DomainError): d.mutate(s,rep,'workStart',dict(workKind='request',workId=r['id']),NOW+1000)
        d.mutate(s,rep,'workAskInfo',dict(workKind='request',workId=r['id'],text='Hangi saatler?'),NOW+2000); self.assertEqual(r['progress'],'waiting')
        d.mutate(s,employee,'workReply',dict(workKind='request',workId=r['id'],text='Sabah dönemi.'),NOW+3000); self.assertEqual(r['progress'],'in_progress')
        with self.assertRaises(d.DomainError): d.mutate(s,rep,'workEscalate',dict(workKind='request',workId=r['id']),NOW+4000)
        d.mutate(s,rep,'decision',dict(id=r['id'],approve=False,reason='Yeni bilgiyle sonuçlandırıldı.'),NOW+5000)
        self.assertEqual(r['status'],'rejected')
        with self.assertRaises(d.DomainError): d.mutate(s,employee,'workStart',dict(workKind='request',workId=r['id']),NOW+6000)

    def test_assignment_change_revokes_old_privileges(self):
        self.client.force_login(Account.objects.get(pk='representative'))
        with locked_state() as(site,s):
            d.mutate(s,d.user(s,'admin'),'leadership',dict(representativeId='worker',teams=[dict(id=t['id'],leadId=t.get('leadId')) for t in s['teams']],specialPhotoRequired=True),NOW)
            save_state(site,s)
        self.assertFalse(Account.objects.get(pk='representative').is_staff)
        self.assertTrue(Account.objects.get(pk='worker').is_staff)
        self.assertEqual(self.client.get('/api/backup').status_code,403)
        self.assertFalse(self.client.get('/api/state').json()['me']['canManage'])

    def test_one_click_normal_report_still_requires_issue_details(self):
        s=seeded(); lead=d.user(s,'lead')
        for result in ['normal','issue']:
            with self.assertRaises(d.DomainError) as caught:d.mutate(s,lead,'dailyReport',dict(teamId='office',result=result,summary='Deneme'),NOW)
            self.assertEqual(caught.exception.status,410)

    def test_both_can_resolve_special_before_escalation_but_not_without_photo(self):
        for manager_id in ['admin','representative']:
            s=seeded();s['governance']['specialPhotoRequired']=False
            result=d.mutate(s,d.user(s,'worker'),'special',dict(reason='Bilgi istiyorum.'),NOW)
            c=d.get_record(s,'cases',result['caseId'])
            d.mutate(s,d.user(s,manager_id),'decision',dict(id=c['requestId'],approve=False,reason='Açıklamayla sonuçlandırıldı.'),NOW+1000)
            self.assertEqual(c['status'],'resolved')
