from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,NOW,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class WorkflowTests(TestCase):
    def setUp(self):
        self.s=seeded();self.p=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        for day in ['2026-11-02','2026-11-03']:d.add_shift(self.s,self.p,dict(date=day,start=525,end=750,kind='normal'),self.rep,NOW)
        self.shift=self.s['shifts'][0]
    def test_twelve_hour_boundary_and_later_approval(self):
        body=dict(shiftId=self.shift['id'],makeupSlots=[dict(date='2026-11-04',start=810,end=1035)])
        boundary=at('2026-11-01','20:45')
        with self.assertRaisesMessage(d.DomainError,'12 saat'):d.mutate(self.s,self.p,'absence',body,boundary+1)
        r=d.mutate(self.s,self.p,'absence',body,boundary)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),at('2026-11-02','08:00'))
        self.assertEqual(self.shift['status'],'cancelled')
    def test_missing_attendance_only_created_on_approval_no_duplicates(self):
        body=dict(shiftId=self.shift['id'],enter='2026-11-02T08:45:00+03:00',exit='2026-11-02T12:30:00+03:00')
        now=at('2026-11-02','14:00')
        r=d.mutate(self.s,self.p,'missingAttendance',body,now)
        self.assertFalse(self.s['attendance'])
        self.assertIn('08:45',r['data']['systemSummary'])
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'missingAttendance',body,now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,d.user(self.s,'other'),'missingAttendance',body,now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'decision',dict(id=r['id'],approve=True),now)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=True),now)
        self.assertEqual(len(self.s['attendance']),1);self.assertEqual(self.s['attendance'][0]['creditedMinutes'],225)
    def test_employee_cannot_reply_without_manager_question(self):
        r=d.mutate(self.s,self.p,'leave',dict(date='2026-11-03'),NOW)
        body=dict(workKind='request',workId=r['id'],text='Yanıt')
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'workReply',body,NOW)
        d.mutate(self.s,self.rep,'workAskInfo',body,NOW)
        d.mutate(self.s,self.p,'workReply',body,NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'workReply',body,NOW)
    def test_person_editor_saves_rules_and_automatically_grants_access(self):
        p=self.p;body=dict(id=p['id'],name=p['name'],username=p['username'],kind=p['kind'],teamId=p['teamId'],active=True,grantPlanning=True,overrides={'changeLimit':0,'shortPenalty':20})
        d.mutate(self.s,self.rep,'user',body,NOW)
        self.assertEqual(d.effective_rules(self.s,p)['changeLimit'],1)
        self.assertEqual(d.effective_rules(self.s,p)['shortPenalty'],20)
        self.assertGreater(d.selection_deadline(self.s,p,'2026-11-02'),NOW)
    def test_monday_continue_confirms_existing_program_and_rejects_other_week(self):
        now=at('2026-11-02','07:00')
        d.mutate(self.s,self.p,'weeklyContinue',{'week':'2026-11-02'},now)
        self.assertIn('2026-11-02',self.s['weeklyConfirmations']['worker'])
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'weeklyContinue',{'week':'2026-11-09'},now)
    def test_monday_copy_goes_to_manager_and_does_not_create_approved_shifts(self):
        now=at('2026-11-09','07:00')
        r=d.mutate(self.s,self.p,'weeklyContinue',{'week':'2026-11-09'},now)
        self.assertEqual(r['type'],'weeklyPlan');self.assertEqual(r['status'],'pending')
        self.assertFalse(any(x['date']=='2026-11-09' for x in self.s['shifts']))
