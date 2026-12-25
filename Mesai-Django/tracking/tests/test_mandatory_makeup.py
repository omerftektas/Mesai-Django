from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,NOW,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class MandatoryMakeupTests(TestCase):
    def setUp(self):
        self.s=seeded();self.p=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        d.add_shift(self.s,self.p,dict(date='2026-11-02',start=525,end=750,kind='normal'),self.rep,NOW)
        r=d.mutate(self.s,self.p,'absence',dict(shiftId=self.s['shifts'][0]['id'],makeupSlots=[dict(date='2026-11-04',start=810,end=1035)]),NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
    def test_unworked_expired_makeup_is_mandatory_and_cannot_be_omitted(self):
        now=at('2026-11-05','07:00')
        slots=[dict(date=day,start=525,end=750) for day in ['2026-11-09','2026-11-10']]
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-11-09',now),225)
        self.assertEqual(d.validate_weekly_plan(self.s,self.p,dict(week='2026-11-09',slots=slots),now)['requiredMakeup'],0)
        slots.append(dict(date='2026-11-11',start=525,end=750))
        r=d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-09',slots=slots),now)
        self.assertEqual(r['data']['requiredMakeup'],225)
        self.assertEqual(sum(x['end']-x['start'] for x in r['data']['slots'] if x['kind']=='makeup'),225)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),now)
        t=d.totals(self.s,self.p,'2026-11-09')
        self.assertEqual(t['planned'],450);self.assertEqual(t['makeupPlanned'],225)
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-11-09',now),0)
    def test_already_scheduled_makeup_is_not_added_twice(self):
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-11-09',NOW),0)
    def test_future_makeup_can_be_moved_into_this_weeks_combined_program(self):
        old=next(x for x in self.s['shifts'] if x['kind']=='makeup');old['date']='2026-11-13'
        slots=[dict(date=day,start=525,end=750) for day in ['2026-11-03','2026-11-04','2026-11-06']]
        r=d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-02',slots=slots),NOW)
        self.assertEqual(r['data']['makeupMoveIds'],[old['id']])
        self.assertEqual(old['status'],'approved')
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)
        self.assertEqual(old['status'],'cancelled')
        self.assertEqual(d.totals(self.s,self.p,'2026-11-02')['planned'],450)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-02')['makeupPlanned'],225)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-09')['makeupPlanned'],0)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-02')['remaining'],225)
    def test_rejected_transfer_preserves_existing_makeup_booking(self):
        old=next(x for x in self.s['shifts'] if x['kind']=='makeup');old['date']='2026-11-13'
        slots=[dict(date=day,start=525,end=750) for day in ['2026-11-03','2026-11-04','2026-11-06']]
        r=d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-02',slots=slots),NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=False),NOW)
        self.assertEqual(old['status'],'approved')
        self.assertEqual(d.totals(self.s,self.p,'2026-11-02')['makeupPlanned'],0)
    def test_debt_carries_over_repeatedly_without_growing_or_resetting(self):
        now=at('2026-11-19','07:00')
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-11-23',now),225)
        slots=[dict(date=day,start=525,end=750) for day in ['2026-11-23','2026-11-24','2026-11-25']]
        r=d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-23',slots=slots),now)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),now)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-23')['remaining'],225)
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-11-23',now),0)
        # The replacement is also missed: same debt returns, without a second charge.
        later=at('2026-12-03','07:00')
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-12-07',later),225)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-12-07')['owed'],225)
    def test_only_approved_work_reduces_carried_debt(self):
        shift=next(x for x in self.s['shifts'] if x['kind']=='makeup')
        a=dict(id='partial',userId=self.p['id'],shiftId=shift['id'],date=shift['date'],kind='makeup',enter=at('2026-11-04','13:30'),exit=at('2026-11-04','14:30'),approved=False,lateMinutes=0)
        self.s['attendance'].append(a)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-12-07')['remaining'],225)
        d.credit(a,shift,self.rep)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-12-07')['remaining'],165)
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-12-07',at('2026-12-03','07:00')),165)
    def test_approval_rechecks_new_unplanned_debt(self):
        slots=[dict(date=day,start=525,end=750) for day in ['2026-11-09','2026-11-10']]
        r=d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-09',slots=slots),NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),at('2026-11-05','07:00'))
        self.assertEqual(r['status'],'approved')

    def test_residual_minutes_can_be_planned_exactly_without_changing_normal_step(self):
        shift=next(x for x in self.s['shifts'] if x['kind']=='makeup')
        a=dict(id='residual',userId=self.p['id'],shiftId=shift['id'],date=shift['date'],kind='makeup',enter=at('2026-11-04','13:30'),exit=at('2026-11-04','17:12'),approved=False,lateMinutes=0)
        self.s['attendance'].append(a);d.credit(a,shift,self.rep)
        now=at('2026-11-05','07:00')
        self.assertEqual(d.required_makeup(self.s,self.p,'2026-11-09',now),3)
        slots=[dict(date=day,start=525,end=750) for day in ['2026-11-09','2026-11-10']]+[dict(date='2026-11-11',start=525,end=528)]
        r=d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-09',slots=slots),now)
        self.assertEqual(sum(x['end']-x['start'] for x in r['data']['slots'] if x['kind']=='makeup'),3)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),now)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-09')['planned'],450)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-09')['makeupPlanned'],3)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-09')['remaining'],3)
        with self.assertRaises(d.DomainError):d.validate_shift(self.s,self.p,dict(date='2026-11-12',start=525,end=528,kind='normal'),now=now)

    def test_minute_precision_cannot_be_used_to_fragment_normal_work(self):
        self.s['attendance'].append(dict(id='residual',userId=self.p['id'],shiftId=next(x['id'] for x in self.s['shifts'] if x['kind']=='makeup'),date='2026-11-04',kind='makeup',enter=NOW,exit=NOW+222*60000,approved=True,creditedMinutes=222,lateMinutes=0))
        slots=[dict(date='2026-11-09',start=525,end=749),dict(date='2026-11-10',start=525,end=750),dict(date='2026-11-11',start=525,end=529)]
        with self.assertRaisesMessage(d.DomainError,'yalnızca kalan telafi'):
            d.mutate(self.s,self.p,'weeklyPlan',dict(week='2026-11-09',slots=slots),at('2026-11-05','07:00'))
