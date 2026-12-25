from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class WeeklyCompletionTests(TestCase):
    def setUp(self):
        self.s=seeded();self.s['rules']['requireCompleteWeek']=True
        self.u=d.user(self.s,'worker');self.rep=d.user(self.s,'representative');self.now=at('2026-11-02','07:00')
        d.add_shift(self.s,self.u,dict(date='2026-11-03',start=525,end=750,kind='normal'),self.rep,self.now)
    def test_partial_week_blocks_continuation_and_other_requests(self):
        self.assertFalse(d.weekly_gate(self.s,self.u,self.now)['ready'])
        for action,data in [('weeklyContinue',dict(week='2026-11-02')),('leave',dict(date='2026-11-05')),('special',dict(reason='Deneme'))]:
            with self.subTest(action=action),self.assertRaisesMessage(d.DomainError,'Önce'):
                d.mutate(self.s,self.u,action,data,self.now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.u,'weeklyPlan',dict(week='2026-11-09',slots=[]),self.now)
    def test_completion_requires_approval_and_preserves_manager_access(self):
        plan=dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=750),dict(date='2026-11-05',start=525,end=750)])
        r=d.mutate(self.s,self.u,'weeklyPlan',plan,self.now)
        self.assertFalse(d.weekly_gate(self.s,self.u,self.now)['ready'])
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),self.now)
        self.assertTrue(d.weekly_gate(self.s,self.u,self.now)['ready'])
        result=d.mutate(self.s,self.u,'weeklyContinue',dict(week='2026-11-02'),self.now)
        self.assertTrue(result['ok'])
    def test_incomplete_week_can_be_repaired_when_change_rights_exhausted(self):
        self.s['personRules'][self.u['id']]={'changeLimit':0}
        plan=dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=750),dict(date='2026-11-05',start=525,end=750)])
        r=d.mutate(self.s,self.u,'weeklyPlan',plan,self.now)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),self.now)
        self.assertTrue(d.weekly_gate(self.s,self.u,self.now)['ready'])

    def test_extra_planning_allowed_while_complete_normal_plan_waits_for_approval(self):
        normal=dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=750),dict(date='2026-11-05',start=525,end=750)])
        d.mutate(self.s,self.u,'weeklyPlan',normal,self.now)
        self.s['requests'].append(dict(id='owed',userId=self.u['id'],type='absence',status='approved',createdAt=self.now,decidedAt=self.now,data=dict(minutes=225,sourceWeek='2026-11-02')))
        request=d.mutate(self.s,self.u,'makeupPlan',dict(week='2026-11-02',slots=[dict(date='2026-11-04',start=525,end=750)]),self.now)
        self.assertEqual(request['status'],'pending')
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.u,'special',dict(reason='Henüz normal program onaylanmadı'),self.now)
