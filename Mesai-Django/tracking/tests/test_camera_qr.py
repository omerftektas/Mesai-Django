import json
import copy
from unittest.mock import patch
from django.test import TestCase,override_settings,Client
from django.contrib.auth.hashers import make_password
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state,save_state
from .helpers import seed_database,seeded,NOW,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class CameraQrTests(TestCase):
    def setUp(self):
        seed_database()
        with locked_state() as(site,s):
            s['users'].append(dict(id='screen',username='qr',name='QR',role='kiosk',kind='part',teamId=None,active=True,mustChange=False,password=make_password('1234')))
            save_state(site,s)
        self.kiosk=Account.objects.get(pk='screen')

    def test_qr_account_can_only_see_screen_and_own_identity(self):
        self.assertFalse(self.kiosk.is_staff);self.assertFalse(self.kiosk.is_superuser)
        result=self.client.post('/api/login',json.dumps(dict(username='qr',password='1234')),content_type='application/json',HTTP_X_MESAI_REQUEST='1').json()
        self.assertEqual(result['redirectTo'],'/kiosk/')
        self.assertEqual(self.client.get('/').status_code,302)
        self.assertEqual(self.client.get('/kiosk/').status_code,200)
        self.assertEqual(set(self.client.get('/api/state').json()),{'me','serverTime'})
        self.assertEqual(set(self.client.get('/api/kiosk').json()),{'code','expiresAt','serverTime'})
        for path in ['/api/backup','/api/backups','/api/photo?id=anything','/api/qr']:
            self.assertEqual(self.client.get(path).status_code,403)
        for path,data in [('/api/action',dict(action='rules',data={})),('/api/photo',{}),('/api/scan-qr',dict(code='12345678'))]:
            self.assertEqual(self.client.post(path,json.dumps(data),content_type='application/json',HTTP_X_MESAI_REQUEST='1').status_code,403)

    def test_qr_not_counted_as_worker_and_cannot_be_representative(self):
        with locked_state() as(_,s):
            worker=d.user(s,'worker');rep=d.user(s,'representative');admin=d.user(s,'admin');qr=d.user(s,'screen')
            for actor in [worker,rep,admin]:
                self.assertFalse(any(u['id']=='screen' for u in d.view(s,actor)['users']))
                self.assertFalse(any(u['userId']=='screen' for u in d.view(s,actor)['missing']))
            with self.assertRaises(d.DomainError):d.mutate(s,qr,'password',dict(current='1234',password='new'),NOW)
            with self.assertRaises(d.DomainError):d.mutate(s,admin,'leadership',dict(representativeId='screen',teams=[]),NOW)
            s['governance']['representativeId']='screen';self.assertFalse(d.is_manager(s,qr))

    def test_scan_context_then_real_checkin_and_checkout(self):
        s=seeded();worker=d.user(s,'worker');now=at('2026-11-02','08:45')
        d.add_shift(s,worker,dict(date='2026-11-02',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
        code=d.qr(s,now)['code'];result=d.scan_context(s,worker,code,now)
        self.assertEqual(result['mode'],'checkin');self.assertFalse(s['attendance'])
        d.mutate(s,worker,'checkin',dict(shiftId=result['shifts'][0]['id'],code=code),now)
        later=at('2026-11-02','12:30');result=d.scan_context(s,worker,d.qr(s,later)['code'],later)
        self.assertEqual(result['mode'],'checkout');self.assertFalse(s['attendance'][0]['exit'])
        d.mutate(s,worker,'checkout',dict(code=d.qr(s,later)['code']),later)
        self.assertEqual(s['attendance'][0]['exit'],later)

    def test_invalid_expired_and_foreign_shift_do_not_create_attendance(self):
        s=seeded();worker=d.user(s,'worker');now=at('2026-11-02','08:45')
        d.add_shift(s,d.user(s,'other'),dict(date='2026-11-02',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
        for code in ['WRONG',d.qr(s,now-1800000)['code'],d.qr(s,now)['code']]:
            with self.assertRaises(d.DomainError):d.scan_context(s,worker,code,now)
        self.assertFalse(s['attendance'])

    def test_backup_can_restore_qr_role_but_not_grant_it_management(self):
        from tracking.importing import normalize_backup
        with locked_state() as(_,s):
            restored=normalize_backup(copy.deepcopy(s))
            self.assertEqual(d.user(restored,'screen')['role'],'kiosk')
            self.assertFalse(d.is_manager(restored,d.user(restored,'screen')))
            s['governance']['representativeId']='screen'
            with self.assertRaises(ValueError):normalize_backup(copy.deepcopy(s))

    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_employee_and_representative_scan_endpoint(self,_):
        for username in ['worker','representative']:
            self.client.force_login(Account.objects.get(pk=username))
            with locked_state() as(site,s):
                d.add_shift(s,d.user(s,username),dict(date='2026-10-30',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
                save_state(site,s);code=d.qr(s,NOW)['code']
            result=self.client.post('/api/scan-qr',json.dumps(dict(code=code)),content_type='application/json',HTTP_X_MESAI_REQUEST='1')
            self.assertEqual(result.status_code,200);self.assertEqual(result.json()['mode'],'checkin')
        self.assertEqual(Client().post('/api/scan-qr','{}',content_type='application/json',HTTP_X_MESAI_REQUEST='1').status_code,401)
