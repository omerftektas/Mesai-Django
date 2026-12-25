import json
from unittest.mock import patch
from django.test import TestCase,Client,override_settings
from tracking import domain as d
from tracking.models import Account,Attendance
from tracking.repository import locked_state,save_state
from .helpers import seed_database,seeded,NOW,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class PenaltyAttendanceTests(TestCase):
    def setUp(self):
        seed_database();self.client.force_login(Account.objects.get(pk='worker'))
        with locked_state() as(site,s):
            s['rules']['requireQr']=False
            s['penalties'].append(dict(id='debt',userId='worker',minutes=20,reason='Onaylı ceza',at=NOW,approvedBy='admin'))
            d.add_shift(s,d.user(s,'worker'),dict(date='2026-10-30',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
            self.shift=s['shifts'][-1]['id'];self.code=d.qr(s,NOW)['code'];save_state(site,s)
    def plan(self):
        with locked_state() as(site,s):
            d.add_shift(s,d.user(s,'worker'),dict(date='2026-11-02',start=525,end=545,kind='penalty'),d.user(s,'admin'),NOW);save_state(site,s)
    def post(self,path,data,client=None):return (client or self.client).post('/api/'+path,json.dumps(data),content_type='application/json',HTTP_X_MESAI_REQUEST='1')
    def action(self,action,data):return self.post('action',{'action':action,'data':data})
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_unplanned_debt_does_not_block_qr_entry(self,_):
        scan=self.post('scan-qr',{'code':self.code});self.assertEqual(scan.status_code,200)
        self.assertEqual(self.action('checkin',{'shiftId':self.shift,'code':self.code,'scanToken':scan.json()['scanToken']}).status_code,200)
        self.assertTrue(Attendance.objects.exists())
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_planned_debt_requires_one_use_qr_context_even_when_global_qr_disabled(self,_):
        self.plan()
        body={'shiftId':self.shift,'code':self.code,'qr_verified':True}
        self.assertEqual(self.action('checkin',body).status_code,403)
        self.assertEqual(self.action('checkin',body|{'scanToken':'forged'}).status_code,403)
        scan=self.post('scan-qr',{'code':self.code}).json();self.assertEqual(scan['mode'],'checkin')
        self.assertEqual(self.action('checkin',body|{'scanToken':scan['scanToken']}).status_code,200)
        self.assertTrue(Attendance.objects.get().data['requiresQrScan'])
        self.assertEqual(self.action('checkin',body|{'scanToken':scan['scanToken']}).status_code,403)
        self.assertEqual(self.action('checkout',{'code':self.code}).status_code,403)
        # A newly approved debt during an open shift must not trap the employee.
        with locked_state() as(site,s):s['penalties'][0]['minutes']=40;save_state(site,s)
        scan=self.post('scan-qr',{'code':self.code}).json();self.assertEqual(scan['mode'],'checkout')
        self.assertEqual(self.action('checkout',{'code':self.code,'scanToken':scan['scanToken']}).status_code,200)
        self.assertIsNotNone(Attendance.objects.get().exit_at)
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_qr_context_expires_and_does_not_transfer_to_other_session(self,_):
        self.plan();scan=self.post('scan-qr',{'code':self.code}).json()
        another=Client();another.force_login(Account.objects.get(pk='worker'))
        data={'shiftId':self.shift,'code':self.code,'scanToken':scan['scanToken']}
        self.assertEqual(self.post('action',{'action':'checkin','data':data},another).status_code,403)
        with patch('tracking.domain.now_ms',return_value=NOW+1800000):self.assertEqual(self.action('checkin',data).status_code,403)
        self.assertFalse(Attendance.objects.exists())
    def test_past_cancelled_or_pending_penalty_choices_do_not_unlock_entry(self):
        s=seeded();p=d.user(s,'worker')
        s['penalties']=[dict(id='p',userId=p['id'],minutes=20)]
        s['shifts']=[dict(id='old',userId=p['id'],teamId='office',kind='penalty',status='approved',date='2026-10-29',start=525,end=545)]
        self.assertEqual(d.penalty_planning(s,p,NOW)['unplanned'],20)
        s['shifts'][0].update(date='2026-11-02',status='cancelled')
        self.assertEqual(d.penalty_planning(s,p,NOW)['unplanned'],20)
        s['shifts'][0]['status']='approved'
        self.assertEqual(d.penalty_planning(s,p,NOW)['unplanned'],0)
    def test_notification_receipts_are_private_and_later_notices_remain_unread(self):
        with locked_state() as(site,s):
            d.notice(s,'worker','Kişisel bildirim');d.notice(s,'management','Yönetim bildirimi');save_state(site,s)
        view=self.client.get('/api/state').json();self.assertEqual(view['unreadNotifications'],1)
        own=view['notifications'][0]['id']
        with locked_state() as(_,s):manager=next(n['id'] for n in s['notifications'] if n['recipient']=='management')
        self.assertEqual(self.action('readNotifications',{'ids':[manager]}).status_code,400)
        self.assertEqual(self.action('readNotifications',{'ids':[own]}).status_code,200)
        self.assertEqual(self.client.get('/api/state').json()['unreadNotifications'],0)
        with locked_state() as(site,s):d.notice(s,'worker','Yeni bildirim');save_state(site,s)
        self.assertEqual(self.client.get('/api/state').json()['unreadNotifications'],1)
        for who in ['admin','representative']:
            client=Client();client.force_login(Account.objects.get(pk=who))
            self.assertEqual(client.get('/api/state').json()['unreadNotifications'],1)
