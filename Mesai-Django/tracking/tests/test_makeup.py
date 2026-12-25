import copy
from django.test import TestCase,override_settings
from tracking import domain as d
from tracking.repository import locked_state,save_state
from tracking.importing import normalize_backup
from .helpers import seeded,NOW,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class MakeupTests(TestCase):
    def setUp(self):
        self.s=seeded();self.p=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        for day in ['2026-11-02','2026-11-03']:d.add_shift(self.s,self.p,dict(date=day,start=525,end=750,kind='normal'),self.rep,NOW)
        self.source=self.s['shifts'][0]
        self.body={'shiftId':self.source['id'],'makeupSlots':[dict(date='2026-11-09',start=810,end=1035)]}
    def request(self,body=None):return d.mutate(self.s,self.p,'absence',body or self.body,NOW)
    def approve(self,r,now=NOW):return d.mutate(self.s,self.rep,'decision',{'id':r['id'],'approve':True},now)
    def test_absence_and_next_week_extra_hours_need_one_manager_approval(self):
        r=self.request();self.assertEqual(self.source['status'],'approved')
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-09')['owed'],0)
        self.assertIn('Eksik 225 dk',r['data']['systemSummary'])
        self.approve(r)
        self.assertEqual(self.source['status'],'cancelled')
        self.assertEqual(d.target(self.s,self.p,'2026-11-02'),450)
        self.assertEqual(d.target(self.s,self.p,'2026-11-09'),450)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-09')['makeupPlanned'],225)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-09')['remaining'],225)
        self.assertFalse(self.s['penalties'])
    def test_same_week_and_partial_absence_preserve_remaining_normal_hours(self):
        r=self.request(self.body|{'absentStart':600,'absentEnd':660,'makeupSlots':[dict(date='2026-11-04',start=810,end=870)]})
        self.approve(r)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-02')['planned'],390)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-02')['makeupPlanned'],60)
        self.assertEqual(d.target(self.s,self.p,'2026-11-02'),450)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-02')['plannedThisWeek'],60)
    def test_invalid_week_duration_source_and_overlap_are_rejected(self):
        for body in [self.body|{'makeupSlots':[dict(date='2026-11-16',start=810,end=1035)]},self.body|{'makeupSlots':[dict(date='2026-11-09',start=810,end=1020)]},self.body|{'makeupSlots':[dict(date='2026-11-02',start=525,end=750)]},self.body|{'makeupSlots':[dict(date='2026-11-03',start=525,end=750)]},self.body|{'absentStart':750,'absentEnd':525}]:
            with self.assertRaises(d.DomainError):self.request(body)
        with self.assertRaises(d.DomainError):d.mutate(self.s,d.user(self.s,'other'),'absence',self.body,NOW)
        self.assertFalse(self.s['requests'])
    def test_duplicate_submission_and_changed_source_are_rechecked(self):
        r=self.request()
        with self.assertRaises(d.DomainError):self.request()
        self.source['status']='cancelled'
        with self.assertRaises(d.DomainError):self.approve(r)
        self.assertEqual(r['status'],'pending')
    def test_rejection_creates_no_extra_obligation(self):
        r=self.request();d.mutate(self.s,self.rep,'decision',{'id':r['id'],'approve':False},NOW)
        self.assertEqual(self.source['status'],'approved');self.assertEqual(d.target(self.s,self.p,'2026-11-02'),450)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-09')['owed'],0)
    def test_makeup_work_is_credited_separately_and_reduces_extra_balance(self):
        r=self.request();self.approve(r)
        shift=next(x for x in self.s['shifts'] if x['kind']=='makeup')
        enter=at('2026-11-09','13:30');exit_=at('2026-11-09','17:15')
        d.mutate(self.s,self.p,'checkin',{'shiftId':shift['id'],'code':d.qr(self.s,enter)['code']},enter)
        d.mutate(self.s,self.p,'checkout',{'code':d.qr(self.s,exit_)['code']},exit_)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-09')['remaining'],225)
        completion=next(x for x in self.s['requests'] if x['type']=='completion');self.approve(completion,exit_)
        self.assertEqual(d.makeup_balance(self.s,self.p,'2026-11-09')['remaining'],0)
        self.assertEqual(d.totals(self.s,self.p,'2026-11-09')['worked'],0)
    def test_makeup_cannot_be_created_without_absence_or_cancelled_to_erase_hours(self):
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'shift',dict(date='2026-11-09',start=810,end=1035,kind='makeup'),NOW)
        r=self.request();self.approve(r);shift=next(x for x in self.s['shifts'] if x['kind']=='makeup')
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'change',{'shiftId':shift['id'],'cancel':True},NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.p,'change',{'shiftId':shift['id'],'date':'2026-11-16','start':810,'end':1035},NOW)
        change=d.mutate(self.s,self.p,'change',{'shiftId':shift['id'],'date':'2026-11-10','start':525,'end':750},NOW)
        self.approve(change)
        moved=next(x for x in self.s['shifts'] if x['kind']=='makeup' and x['status']=='approved')
        self.assertEqual(moved['sourceWeek'],'2026-11-02')
    def test_attendance_conflict_and_open_entry_are_not_silently_discarded(self):
        self.s['attendance']=[dict(id='a',userId='worker',shiftId=self.source['id'],date='2026-11-02',kind='normal',enter=at('2026-11-02','08:45'),exit=None)]
        with self.assertRaises(d.DomainError):self.request()
        self.s['attendance'][0]['exit']=at('2026-11-02','12:30')
        with self.assertRaises(d.DomainError):self.request()
    def test_orm_and_backup_preserve_makeup_kind_and_source_link(self):
        r=self.request();self.approve(r)
        with locked_state() as(site,_):save_state(site,self.s)
        with locked_state() as(_,s):
            restored=normalize_backup(copy.deepcopy(s));shift=next(x for x in restored['shifts'] if x['kind']=='makeup')
            self.assertEqual(shift['makeupRequestId'],r['id'])
            self.assertEqual(d.view(s,d.user(s,'worker'),'2026-11-09')['makeupBalance']['remaining'],225)

    def test_partial_attended_shift_retains_history_and_never_credits_excused_interval(self):
        a=dict(id='a',userId='worker',shiftId=self.source['id'],date='2026-11-02',kind='normal',enter=at('2026-11-02','08:45'),exit=at('2026-11-02','09:30'),approved=True,creditedMinutes=45,lateMinutes=0)
        self.s['attendance'].append(a);now=at('2026-11-02','14:00')
        body=self.body|{'absentStart':570,'absentEnd':750,'makeupSlots':[dict(date='2026-11-04',start=810,end=990)]}
        with self.assertRaisesMessage(d.DomainError,'12 saat'):d.mutate(self.s,self.p,'absence',body,now)
        # Legacy, already-submitted requests can still be reviewed without losing attendance history.
        data=d.validate_absence(self.s,self.p,body,now,approval=True)
        r=d.new_request(self.s,self.p,'absence',data)
        self.approve(r,now)
        self.assertEqual(a['shiftId'],self.source['id']);self.assertEqual(a['creditedMinutes'],45)
        self.assertEqual(d.target(self.s,self.p,'2026-11-02'),450)
        a['exit']=at('2026-11-02','12:30');d.credit(a,self.source,self.rep)
        self.assertEqual(a['creditedMinutes'],45)
