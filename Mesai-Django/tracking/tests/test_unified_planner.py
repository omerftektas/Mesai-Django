import copy
from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,NOW,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class UnifiedPlannerTests(TestCase):
    def setUp(self):
        self.s=seeded();self.s['rules']['weeklyPlanRequired']=True
        self.worker=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        self.plan={'week':'2026-11-02','slots':[{'date':'2026-11-02','start':525,'end':750},{'date':'2026-11-03','start':810,'end':885}]}
    def debt(self,minutes=300):self.s['penalties'].append({'id':'debt','userId':'worker','minutes':minutes,'at':NOW,'reason':'Test','approvedBy':'admin'})
    def approve(self,r):return d.mutate(self.s,self.rep,'decision',{'id':r['id'],'approve':True},NOW)
    def test_five_hour_penalty_is_a_single_weekly_request_with_automatic_summary(self):
        self.debt();r=d.mutate(self.s,self.worker,'penaltyPlan',self.plan,NOW)
        self.assertEqual(r['type'],'penaltyPlan');self.assertFalse(self.s['shifts'])
        self.assertIn('300 dk',r['data']['systemSummary']);self.assertIn('08:45–12:30',r['data']['systemSummary'])
        self.assertTrue(any('300 dk' in n['detail'] and n['recipient']=='management' for n in self.s['notifications']))
        self.approve(r)
        self.assertTrue(all(x['kind']=='penalty' for x in self.s['shifts']))
        self.assertEqual(d.totals(self.s,self.worker,'2026-11-02')['planned'],0)
        self.assertEqual(d.penalty_planning(self.s,self.worker,NOW)['unplanned'],0)
    def test_zero_debt_excess_overlap_and_double_submission_rejected(self):
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'penaltyPlan',self.plan,NOW)
        self.debt(20)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'penaltyPlan',self.plan,NOW)
        plan=self.plan|{'slots':[{'date':'2026-11-02','start':525,'end':545}]}
        r=d.mutate(self.s,self.worker,'penaltyPlan',plan,NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'penaltyPlan',plan,NOW)
        self.approve(r)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'penaltyPlan',self.plan|{'week':'2026-11-09','slots':[{'date':'2026-11-09','start':525,'end':545}]},NOW)
    def test_penalty_changes_are_compared_and_revalidated_at_approval(self):
        self.debt();r=d.mutate(self.s,self.worker,'penaltyPlan',self.plan,NOW);self.approve(r)
        plan=copy.deepcopy(self.plan);plan['slots'][1]['date']='2026-11-04'
        changed=d.mutate(self.s,self.worker,'penaltyPlan',plan,NOW)
        summary=changed['data']['systemSummary']
        self.assertIn('Kaldırıldı: 2026-11-03',summary);self.assertIn('Eklendi: 2026-11-04',summary)
        self.approve(changed);self.assertEqual(d.change_count(self.s,'worker','2026-10-30'),1)
        self.assertEqual(sum(x['end']-x['start'] for x in self.s['shifts'] if x['status']=='approved'),300)
    def test_changed_debt_and_capacity_are_rechecked(self):
        self.debt();r=d.mutate(self.s,self.worker,'penaltyPlan',self.plan,NOW)
        self.s['penalties'][0]['minutes']=20
        with self.assertRaises(d.DomainError):self.approve(r)
        self.assertEqual(r['status'],'pending')
        self.assertFalse(self.s['shifts'])
    def test_missed_old_penalty_can_be_scheduled_again(self):
        self.debt(20)
        d.add_shift(self.s,self.worker,{'date':'2026-10-29','start':525,'end':545,'kind':'penalty'},self.rep,NOW)
        r=d.mutate(self.s,self.worker,'penaltyPlan',self.plan|{'slots':[{'date':'2026-11-02','start':525,'end':545}]},NOW)
        self.approve(r);self.assertEqual(d.penalty_planning(self.s,self.worker,NOW)['unplanned'],0)
    def test_normal_change_needs_no_typed_reason_and_notifies_exact_difference(self):
        plan=self.plan|{'slots':[{'date':'2026-11-02','start':525,'end':750},{'date':'2026-11-03','start':810,'end':1035}]}
        r=d.mutate(self.s,self.worker,'weeklyPlan',plan,NOW);self.approve(r)
        changed=copy.deepcopy(plan);changed['slots'][1]['date']='2026-11-04'
        r=d.mutate(self.s,self.worker,'weeklyPlan',changed,NOW)
        self.assertIn('Kaldırıldı: 2026-11-03',r['data']['systemSummary'])
        self.assertIn('Eklendi: 2026-11-04',r['data']['systemSummary'])
        self.assertEqual(r['data']['reason'],'')
    def test_leave_and_special_need_no_notification_text(self):
        leave=d.mutate(self.s,self.worker,'leave',{'date':'2026-11-02'},NOW)
        self.assertIn('İzin günü: 2026-11-02',leave['data']['systemSummary'])
        special=d.mutate(self.s,self.worker,'special',{},NOW)
        self.assertIn('caseId',special)

    def test_last_penalty_minute_can_be_planned_after_partial_credit(self):
        self.debt(20)
        self.s['attendance'].append(dict(id='paid19',shiftId='old',userId=self.worker['id'],date='2026-10-29',kind='penalty',enter=NOW-86400000,exit=NOW-86400000+19*60000,approved=True,creditedMinutes=19,lateMinutes=0))
        plan=dict(week='2026-11-02',slots=[dict(date='2026-11-02',start=525,end=526)])
        r=d.mutate(self.s,self.worker,'penaltyPlan',plan,NOW);self.approve(r)
        self.assertEqual(d.penalty_planning(self.s,self.worker,NOW)['unplanned'],0)
        self.assertEqual(d.totals(self.s,self.worker,'2026-11-02')['remaining'],1)

    def test_regular_penalty_still_requires_five_minute_steps(self):
        self.debt(20)
        with self.assertRaises(d.DomainError):
            d.mutate(self.s,self.worker,'penaltyPlan',dict(week='2026-11-02',slots=[dict(date='2026-11-02',start=525,end=526)]),NOW)
