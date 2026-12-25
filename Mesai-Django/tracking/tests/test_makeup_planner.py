from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,NOW,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class MakeupPlannerTests(TestCase):
    def setUp(self):
        self.s=seeded();self.u=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        self.plan=dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=750)])
    def debt(self,minutes=225):
        self.s['requests'].append(dict(id='absence',userId=self.u['id'],type='absence',status='approved',createdAt=NOW,decidedAt=NOW,data=dict(minutes=minutes,sourceWeek='2026-11-02')))
    def test_zero_debt_and_excess_rejected(self):
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.u,'makeupPlan',self.plan,NOW)
        self.debt(20)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.u,'makeupPlan',self.plan,NOW)
    def test_approval_adds_makeup_without_reducing_balance(self):
        self.debt();r=d.mutate(self.s,self.u,'makeupPlan',self.plan,NOW)
        self.assertEqual(r['type'],'makeupPlan');self.assertFalse(self.s['shifts'])
        self.assertIn('telafi',r['data']['systemSummary'].lower())
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.u,'makeupPlan',self.plan,NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
        self.assertEqual(self.s['shifts'][0]['kind'],'makeup')
        self.assertEqual(d.makeup_balance(self.s,self.u,'2026-11-02')['remaining'],225)
        self.assertEqual(d.makeup_planning(self.s,self.u,NOW)['unplanned'],0)
        moved=d.mutate(self.s,self.u,'makeupPlan',dict(week='2026-11-09',slots=[dict(date='2026-11-10',start=525,end=750)]),NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=moved['id'],approve=True),NOW)
        self.assertEqual(sum(x['end']-x['start'] for x in self.s['shifts'] if x['status']=='approved'),225)
    def test_normal_and_penalty_conflicts_and_residual_minute(self):
        self.debt(3)
        for kind in ['normal','penalty']:
            state=__import__('copy').deepcopy(self.s)
            if kind=='penalty':state['penalties'].append(dict(id='penalty',userId=self.u['id'],minutes=20,at=NOW))
            d.add_shift(state,self.u,dict(date='2026-11-03',start=525,end=540,kind=kind),self.rep,NOW)
            with self.assertRaises(d.DomainError):d.mutate(state,self.u,'makeupPlan',dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=528)]),NOW)
        r=d.mutate(self.s,self.u,'makeupPlan',dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=528)]),NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
        self.assertEqual(self.s['shifts'][0]['end']-self.s['shifts'][0]['start'],3)

    def test_partial_transfer_preserves_old_remainder_and_rejection_preserves_booking(self):
        self.debt()
        d.add_shift(self.s,self.u,dict(date='2026-11-13',start=810,end=1035,kind='makeup',sourceWeek='2026-11-02'),self.rep,NOW)
        old=self.s['shifts'][0]
        plan=dict(week='2026-11-02',slots=[dict(date='2026-11-03',start=525,end=585)])
        r=d.mutate(self.s,self.u,'makeupPlan',plan,NOW)
        self.assertEqual(old['status'],'approved')
        self.assertEqual(r['data']['remainingMakeup'][0]['start'],870)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=False),NOW)
        self.assertEqual(old['status'],'approved')
        r=d.mutate(self.s,self.u,'makeupPlan',plan,NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
        self.assertEqual(old['status'],'cancelled')
        self.assertEqual(sum(x['end']-x['start'] for x in self.s['shifts'] if x['status']=='approved'),225)
        self.assertEqual(d.makeup_balance(self.s,self.u,'2026-11-02')['remaining'],225)

    def test_transfer_rechecks_changed_source_booking(self):
        self.debt()
        d.add_shift(self.s,self.u,dict(date='2026-11-13',start=810,end=1035,kind='makeup',sourceWeek='2026-11-02'),self.rep,NOW)
        r=d.mutate(self.s,self.u,'makeupPlan',self.plan,NOW)
        self.s['shifts'][0]['date']='2026-11-03'
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
