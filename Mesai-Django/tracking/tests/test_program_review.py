import copy
from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,NOW,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ProgramReviewTests(TestCase):
    def setUp(self):
        self.s=seeded();self.s['rules']['weeklyPlanRequired']=True
        self.worker=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        self.plan=dict(week='2026-11-02',slots=[dict(date='2026-11-02',start=525,end=750),dict(date='2026-11-03',start=810,end=1035)])

    def approve(self,r):d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),NOW)

    def test_first_program_has_empty_before_and_full_after(self):
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        self.assertEqual(r['data']['beforeSlots'],[])
        self.assertEqual(len(r['data']['afterSlots']),2)
        self.assertEqual(sum(x['end']-x['start'] for x in r['data']['afterSlots']),450)

    def test_changed_program_keeps_before_even_after_old_shifts_cancel(self):
        initial=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW);self.approve(initial)
        new=copy.deepcopy(self.plan);new['slots'][1]['date']='2026-11-05';new['reason']='Günümü değiştirdim.'
        r=d.mutate(self.s,self.worker,'weeklyPlan',new,NOW)
        self.assertEqual([x['date'] for x in r['data']['beforeSlots']],['2026-11-02','2026-11-03'])
        self.approve(r)
        v=d.view(self.s,self.rep,'2026-11-02')
        shown=next(x for x in v['requests'] if x['id']==r['id'])
        self.assertEqual(shown['data']['beforeSlots'][1]['date'],'2026-11-03')
        self.assertEqual(shown['data']['afterSlots'][1]['date'],'2026-11-05')
        self.assertFalse(any(x['date']=='2026-11-03' for x in v['shifts']))
        self.assertEqual(initial['data']['afterSlots'][1]['date'],'2026-11-03')

    def test_client_cannot_forge_before_snapshot(self):
        data=copy.deepcopy(self.plan);data['beforeSlots']=[dict(date='2026-11-02',start=0,end=999)]
        r=d.mutate(self.s,self.worker,'weeklyPlan',data,NOW)
        self.assertEqual(r['data']['beforeSlots'],[])

    def test_old_request_gains_snapshot_when_approved(self):
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,NOW)
        r['data'].pop('beforeSlots');r['data'].pop('afterSlots')
        self.approve(r)
        self.assertEqual(r['data']['beforeSlots'],[])
        self.assertEqual(len(r['data']['afterSlots']),2)

    def test_report_can_be_rejected_without_note_and_worker_cannot_decide(self):
        result={'caseId':d.create_case(self.s,d.user(self.s,'lead'),dict(kind='external',title='Deneme',summary='Deneme'),NOW)['id']}
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'caseDecision',dict(caseId=result['caseId'],approve=True),NOW)
        d.mutate(self.s,self.rep,'caseDecision',dict(caseId=result['caseId'],approve=False),NOW)
        case=d.get_record(self.s,'cases',result['caseId'])
        self.assertEqual(case['decision'],'rejected');self.assertEqual(case['resolution'],'')
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'caseDecision',dict(caseId=result['caseId'],approve=True),NOW)
