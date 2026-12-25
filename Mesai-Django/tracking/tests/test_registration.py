import json
from django.test import TestCase,Client,override_settings
from django.contrib.auth.hashers import check_password
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state,save_state
from .helpers import seed_database,seeded,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class RegistrationTests(TestCase):
    def setUp(self):
        seed_database()
        self.data=dict(firstName='Yeni',lastName='Çalışan',username='yeni',password='1234',kind='part',teamId='office')
    def register(self,data=None,client=None):
        return (client or self.client).post('/api/register',json.dumps(data or self.data),content_type='application/json',HTTP_X_MESAI_REQUEST='1')
    def test_part_time_registration_logs_in_immediately_and_has_no_privileges(self):
        r=self.register(self.data|{'weeklyMinutes':2250,'role':'admin','is_superuser':True,'active':False,'mustChange':True})
        self.assertEqual(r.status_code,201)
        p=Account.objects.get(username='yeni');self.assertTrue(p.is_active);self.assertFalse(p.is_superuser);self.assertFalse(p.is_staff)
        self.assertEqual(p.display_name,'Yeni Çalışan');self.assertTrue(check_password('1234',p.password))
        data=self.client.get('/api/state').json();self.assertEqual(data['effectiveRules']['weeklyMinutes'],450)
        self.assertFalse(data['me']['mustChange']);self.assertEqual(self.client.get('/api/backup').status_code,403)
        self.assertNotIn('password',r.content.decode())
        with locked_state() as(_,s):self.assertTrue(any(n['recipient']=='management' and 'kayıt' in n['title'] for n in s['notifications']))
    def test_iskur_default_and_custom_hours_are_persistent(self):
        for i,minutes in enumerate([None,1200]):
            client=Client();body=self.data|{'username':f'iskur{i}','kind':'iskur'}
            if minutes is not None:body['weeklyMinutes']=minutes
            self.assertEqual(self.register(body,client).status_code,201)
            self.assertEqual(client.get('/api/state').json()['effectiveRules']['weeklyMinutes'],1350 if minutes is None else minutes)
    def test_duplicate_username_case_and_existing_account_are_preserved(self):
        before=Account.objects.get(pk='worker').password
        self.assertEqual(self.register(self.data|{'username':'WORKER'}).status_code,409)
        self.assertEqual(Account.objects.get(pk='worker').password,before)
    def test_invalid_fields_and_hour_limits_do_not_create_accounts(self):
        before=Account.objects.count()
        for extra in [{'firstName':''},{'lastName':[]},{'username':'a'},{'password':''},{'teamId':'missing'},{'kind':'admin'},{'kind':'iskur','weeklyMinutes':True},{'kind':'iskur','weeklyMinutes':15},{'kind':'iskur','weeklyMinutes':1351},{'kind':'iskur','weeklyMinutes':1500}]:
            self.assertEqual(self.register(self.data|extra).status_code,400,extra)
        self.assertEqual(Account.objects.count(),before)
    def test_registration_rate_limit(self):
        for _ in range(50):self.assertEqual(self.register(self.data|{'username':'worker'}).status_code,409)
        self.assertEqual(self.register().status_code,429)
    def test_registration_requires_csrf_and_bootstrapped_admin(self):
        client=Client(enforce_csrf_checks=True);client.get('/')
        self.assertEqual(self.register(client=client).status_code,403)
        token=client.cookies['csrftoken'].value
        r=client.post('/api/register',json.dumps(self.data),content_type='application/json',HTTP_X_MESAI_REQUEST='1',HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code,201);self.assertEqual(client.get('/api/state').status_code,200)
        self.assertNotEqual(client.cookies['csrftoken'].value,token)
        s=d.initial()
        with self.assertRaises(d.DomainError):d.register_employee(s,self.data)
    def test_logged_in_account_cannot_register_another_user(self):
        self.client.force_login(Account.objects.get(pk='worker'))
        self.assertEqual(self.register().status_code,400)
    def test_one_penalty_amount_for_both_delay_conditions(self):
        for kind,minutes in [('part',20),('iskur',60)]:
            for late in ['08:50','09:01']:
                s=seeded();s['rules'].update(partPenalty=20,iskurPenalty=60,lateLimit=0)
                p=d.user(s,'worker');p['kind']=kind
                s['personRules'][p['id']]={'longPenalty':120}
                self.assertEqual(d.effective_rules(s,p)['longPenalty'],minutes)
                now=at('2026-11-02',late)
                d.add_shift(s,p,dict(date='2026-11-02',start=525,end=750,kind='normal'),d.user(s,'admin'),now)
                d.mutate(s,p,'checkin',{'shiftId':s['shifts'][0]['id'],'code':d.qr(s,now)['code']},now)
                self.assertEqual(next(r for r in s['requests'] if r['type']=='penalty')['data']['minutes'],minutes)
                self.assertFalse(s['penalties'])
