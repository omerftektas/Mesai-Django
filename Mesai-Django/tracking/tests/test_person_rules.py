from django.test import TestCase, override_settings
from tracking import domain as d
from tracking.repository import locked_state, save_state
from .helpers import seeded, seed_database, NOW, at, FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class PersonRuleTests(TestCase):
    def setUp(self):
        self.s=seeded();self.s['rules']['weeklyPlanRequired']=True
        self.worker=d.user(self.s,'worker');self.rep=d.user(self.s,'representative');self.admin=d.user(self.s,'admin')

    def edit(self,values,actor=None):return d.mutate(self.s,actor or self.admin,'personRules',dict(userId='worker',overrides=values),NOW)

    def test_overrides_affect_only_selected_person_and_are_private(self):
        self.edit(dict(weeklyMinutes=600,minWorkDays=3,changeLimit=4,lateLimit=1,shortPenalty=30))
        self.assertEqual(d.target(self.s,self.worker,'2026-11-02'),600)
        self.assertEqual(d.target(self.s,d.user(self.s,'lead'),'2026-11-02'),450)
        view=d.view(self.s,self.worker,'2026-11-02')
        self.assertEqual(view['effectiveRules']['changeLimit'],4);self.assertEqual(view['changesLeft'],4)
        self.assertEqual(view['personRules'],{});self.assertEqual(view['employeeTotals'],{})
        self.assertEqual(d.view(self.s,self.rep,'2026-11-02')['employeeTotals']['worker']['target'],600)
        self.assertEqual(d.view(self.s,d.user(self.s,'other'))['effectiveRules']['weeklyMinutes'],450)

    def test_both_managers_can_edit_and_employee_cannot(self):
        self.edit(dict(changeLimit=4),self.rep)
        self.edit(dict(lateLimit=2),self.admin)
        with self.assertRaises(d.DomainError):self.edit(dict(changeLimit=20),self.worker)
        self.assertEqual(self.s['personRules']['worker'],dict(lateLimit=2))

    def test_personal_minimum_days_and_target_checked_at_approval(self):
        self.edit(dict(weeklyMinutes=450,minWorkDays=1))
        plan=dict(week='2026-11-02',slots=[dict(date='2026-11-02',start=525,end=750),dict(date='2026-11-02',start=810,end=1035)])
        r=d.mutate(self.s,self.worker,'weeklyPlan',plan,NOW)
        self.edit(dict(weeklyMinutes=600,minWorkDays=2))
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
        self.edit(dict(weeklyMinutes=450,minWorkDays=1))
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
        self.assertEqual(d.totals(self.s,self.worker,'2026-11-02')['planned'],450)
        self.edit(dict(changeLimit=0,minWorkDays=1))
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=750),dict(date='2026-11-03',start=810,end=1035)],reason='Değişiklik.'),NOW)

    def test_personal_delay_limit_and_both_penalty_amounts(self):
        self.edit(dict(lateLimit=1,grace=5,shortPenalty=30))
        for i,(day,clock_) in enumerate([('2026-11-02','08:48'),('2026-11-03','08:48'),('2026-11-04','08:51')]):
            d.add_shift(self.s,self.worker,dict(date=day,start=525,end=750,kind='normal'),self.rep,NOW)
            shift=self.s['shifts'][-1];enter=at(day,clock_)
            d.mutate(self.s,self.worker,'checkin',dict(shiftId=shift['id'],code=d.qr(self.s,enter)['code']),enter)
            exit_=at(day,'12:30');d.mutate(self.s,self.worker,'checkout',dict(code=d.qr(self.s,exit_)['code']),exit_)
        proposals=[r for r in self.s['requests'] if r['type']=='penalty']
        self.assertEqual([r['data']['minutes'] for r in proposals],[30,30])
        self.assertFalse(self.s['penalties'])
        self.edit(dict(lateLimit=1,grace=1,shortPenalty=60))
        self.assertEqual(d.late_count(self.s,'worker','2026-11-04'),2)
        self.assertEqual([r['data']['minutes'] for r in proposals],[30,30])

    def test_reset_returns_to_live_global_defaults(self):
        self.edit(dict(changeLimit=6,weeklyMinutes=600))
        self.s['rules']['changeLimit']=3
        self.assertEqual(d.effective_rules(self.s,self.worker)['changeLimit'],6)
        d.mutate(self.s,self.rep,'personRules',dict(userId='worker',reset=True),NOW)
        self.assertNotIn('worker',self.s['personRules'])
        self.assertEqual(d.effective_rules(self.s,self.worker)['changeLimit'],3)
        self.assertEqual(d.target(self.s,self.worker,'2026-11-02'),450)
        self.assertTrue(any(a['action']=='user.rules' and a['details']['before'] for a in self.s['audit']))

    def test_invalid_values_and_admin_target_rejected(self):
        for values in [dict(weeklyMinutes=451),dict(minWorkDays=0),dict(grace=True),dict(shortPenalty=21),dict(unknown=1),dict(changeLimit=21),dict(longPenalty=60)]:
            with self.assertRaises(d.DomainError):self.edit(values)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.admin,'personRules',dict(userId='admin',overrides=dict(weeklyMinutes=450)),NOW)

    def test_personal_rules_survive_orm_roundtrip(self):
        seed_database()
        with locked_state() as(site,s):
            d.mutate(s,d.user(s,'representative'),'personRules',dict(userId='worker',overrides=dict(weeklyMinutes=600,shortPenalty=40)),NOW)
            save_state(site,s)
        with locked_state() as(_,s):
            self.assertEqual(s['personRules']['worker']['weeklyMinutes'],600)
            self.assertEqual(d.effective_rules(s,d.user(s,'worker'))['shortPenalty'],40)

    def test_iskur_weekly_limit_is_enforced_for_managers_and_old_overrides(self):
        self.worker['kind']='iskur'
        self.edit(dict(weeklyMinutes=1350))
        self.assertEqual(d.target(self.s,self.worker,'2026-11-02'),1350)
        with self.assertRaises(d.DomainError):self.edit(dict(weeklyMinutes=1365))
        self.s['personRules']['worker']['weeklyMinutes']=1800
        self.assertEqual(d.target(self.s,self.worker,'2026-11-02'),1350)
