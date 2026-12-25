import copy
import hashlib
from django.test import TestCase, override_settings
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state, save_state
from .helpers import seeded, seed_database, NOW, at, FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class SchoolWorkflowTests(TestCase):
    def setUp(self):
        self.s=seeded();self.s['rules'].update(weeklyPlanRequired=True,partPenalty=20,iskurPenalty=60,checkLessons=True)
        self.worker=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        self.plan=dict(week='2026-11-02',slots=[dict(date='2026-11-02',start=525,end=750),dict(date='2026-11-03',start=810,end=1035)])

    def test_full_week_approved_as_one_and_visible_to_others(self):
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        self.assertFalse(self.s['shifts'])
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True,reason='Uygun.'),NOW)
        self.assertEqual(len(self.s['shifts']),2)
        self.assertEqual(d.totals(self.s,self.worker,'2026-11-02')['planned'],450)
        self.assertEqual(len(d.view(self.s,d.user(self.s,'other'))['shifts']),2)
        self.assertEqual(d.change_count(self.s,'worker','2026-10-30'),0)

    def test_lesson_entry_disabled_and_saved_lessons_do_not_block(self):
        self.s['rules']['checkLessons']=False
        self.s['lessonSchedules']['worker']=[dict(day=0,start=525,end=750)]
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        self.assertEqual(r['status'],'pending')
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'lessons',dict(lessons=[]),NOW)

    def test_exact_total_and_two_days_and_no_lunch(self):
        for slots in [[dict(date='2026-11-02',start=525,end=750)], [dict(date='2026-11-02',start=525,end=750),dict(date='2026-11-02',start=810,end=1035)], [dict(date='2026-11-02',start=735,end=825),dict(date='2026-11-03',start=525,end=750)]]:
            with self.assertRaises(d.DomainError): d.mutate(copy.deepcopy(self.s),self.worker,'weeklyPlan',dict(week='2026-11-02',slots=slots),NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'shift',self.plan['slots'][0]|{'kind':'normal'},NOW)

    def test_iskur_target_and_lessons_privacy(self):
        self.worker['kind']='iskur'
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        slots=[dict(date=d.plus('2026-11-02',i),start=a,end=b) for i in range(3) for a,b in self.s['rules']['periods']]
        r=d.mutate(self.s,self.worker,'weeklyPlan',dict(week='2026-11-02',slots=slots),NOW)
        self.assertEqual(len(r['data']['slots']),6)
        d.mutate(self.s,self.worker,'lessons',dict(lessons=[dict(day=0,start=600,end=660)]),NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True,reason='Kontrol.'),NOW)
        self.assertFalse(d.view(self.s,d.user(self.s,'other'))['lessons'])
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',dict(week='2026-11-09',slots=[dict(date='2026-11-09',start=525,end=750)]),NOW)

    def test_weekly_change_preserves_total_and_counts_once(self):
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True,reason='Uygun.'),NOW)
        new=copy.deepcopy(self.plan);new['slots'][1]['date']='2026-11-04';new['reason']='Ders değişti.'
        r=d.mutate(self.s,self.worker,'weeklyPlan',new,NOW)
        self.assertEqual(len([x for x in self.s['shifts'] if x['status']=='approved']),2)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True,reason='Uygun.'),NOW)
        self.assertEqual(d.change_count(self.s,'worker','2026-10-30'),1)
        self.assertEqual(d.totals(self.s,self.worker,'2026-11-02')['planned'],450)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'lessons',dict(lessons=[dict(day=0,start=600,end=660)]),NOW)

    def test_stale_plan_rejected(self):
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        d.add_shift(self.s,self.worker,self.plan['slots'][0]|{'kind':'normal'},self.rep,NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True,reason='Uygun.'),NOW)

    def test_late_penalties_by_type_and_checkout_requires_fresh_qr(self):
        for kind,minutes in [('part',20),('iskur',60)]:
            s=copy.deepcopy(self.s);worker=d.user(s,'worker');worker['kind']=kind
            for i,day in enumerate(['2026-11-02','2026-11-03','2026-11-04','2026-11-05']):
                shift=dict(id='s'+str(i),userId='worker',teamId='office',date=day,start=525,end=750,kind='normal',status='approved');s['shifts'].append(shift)
                enter=at(day,'09:00');d.mutate(s,worker,'checkin',dict(shiftId=shift['id'],code=d.qr(s,enter)['code']),enter)
                with self.assertRaises(d.DomainError):d.mutate(s,worker,'checkout',{},at(day,'12:30'))
                d.mutate(s,worker,'checkout',dict(code=d.qr(s,at(day,'12:30'))['code']),at(day,'12:30'))
            proposals=[r for r in s['requests'] if r['type']=='penalty'];self.assertEqual(len(proposals),1);self.assertEqual(proposals[0]['data']['minutes'],minutes)
            self.assertFalse(s['penalties'])
            self.assertTrue(any(n['recipient']=='management' and 'Ceza önerisi' in n['title'] for n in s['notifications']))
            d.mutate(s,d.user(s,'representative'),'decision',dict(id=proposals[0]['id'],approve=True,reason='Gecikme doğrulandı.'),at('2026-11-05','13:00'))
            self.assertEqual(d.totals(s,worker,'2026-11-02')['remaining'],minutes)

    def test_long_delay_and_exact_twenty_minute_penalty_slot(self):
        d.add_shift(self.s,self.worker,dict(date='2026-11-02',start=525,end=750,kind='normal'),self.rep,NOW)
        enter=at('2026-11-02','09:01');d.mutate(self.s,self.worker,'checkin',dict(shiftId=self.s['shifts'][0]['id'],code=d.qr(self.s,enter)['code']),enter)
        r=next(r for r in self.s['requests'] if r['type']=='penalty');self.assertEqual(r['data']['minutes'],20)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True,reason='Uygun.'),enter)
        d.validate_shift(self.s,self.worker,dict(date='2026-11-03',start=525,end=545,kind='penalty'),now=NOW)

    def test_qr_rotates_at_thirty_minutes_and_kiosk_has_no_personal_data(self):
        begin=(NOW//1800000)*1800000;q=d.qr(self.s,begin)
        self.assertEqual(q['code'],d.qr(self.s,begin+1799999)['code'])
        self.assertFalse(d.valid_qr(self.s,q['code'],begin+1800000))
        seed_database()
        with locked_state() as(site,s):key=hashlib.sha256(('kiosk:'+s['qrSecret']).encode()).hexdigest()
        self.assertEqual(self.client.get('/api/kiosk?key=wrong').status_code,401)
        self.assertEqual(self.client.get('/api/kiosk?key='+key).status_code,401)
        self.assertEqual(self.client.get('/kiosk/').status_code,302)
        self.assertEqual(self.client.get('/kiosk/?key='+key).status_code,302)
