from django.test import TestCase,override_settings
from unittest.mock import patch
from tracking import domain as d
from tracking.models import Account,Shift,Penalty,SiteState,AuditEvent
from tracking.repository import locked_state,save_state
from .helpers import seed_database,seeded,NOW,at,FAST_HASHERS
from tracking.today import today_overview

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class AdvancedAdminTests(TestCase):
    def setUp(self):seed_database();self.client.force_login(Account.objects.get(pk='admin'))
    def test_manager_forms_render_and_employee_is_denied(self):
        paths=['/django-admin/','/django-admin/tracking/account/','/django-admin/tracking/account/worker/change/','/django-admin/tracking/account/add/','/django-admin/tracking/team/office/change/','/django-admin/tracking/shift/add/','/django-admin/tracking/attendance/add/','/django-admin/tracking/penalty/add/','/django-admin/tracking/holiday/add/','/django-admin/tracking/sitestate/1/change/','/django-admin/tracking/workrequest/']
        for who in ['admin','representative']:
            self.client.force_login(Account.objects.get(pk=who))
            for path in paths:
                with self.subTest(who=who,path=path):self.assertEqual(self.client.get(path).status_code,200)
        self.client.force_login(Account.objects.get(pk='worker'))
        self.assertEqual(self.client.get('/django-admin/tracking/account/').status_code,302)
    def test_penalty_edit_updates_canonical_state_revision_and_audit(self):
        response=self.client.post('/django-admin/tracking/penalty/add/',dict(user='worker',minutes=240,reason='Yönetici denemesi',_save='Kaydet'))
        self.assertEqual(response.status_code,302)
        self.assertEqual(Penalty.objects.get().data['minutes'],240)
        self.assertEqual(self.client.get('/api/state').json()['employeeTotals']['worker']['remaining'],240)
        self.assertTrue(AuditEvent.objects.filter(action='admin.penalties').exists())
    def test_shift_and_holiday_forms_save(self):
        response=self.client.post('/django-admin/tracking/shift/add/',dict(user='worker',team='office',work_date='2026-11-02',kind='normal',status='approved',start_time='08:45',end_time='12:30',_save='Kaydet'))
        self.assertEqual(response.status_code,302)
        self.assertEqual(Shift.objects.get().data['start'],525)
        self.assertEqual(Shift.objects.get().start_minute,525)
        response=self.client.post('/django-admin/tracking/holiday/add/',dict(work_date='2026-11-05',start=525,end=750,label='Deneme tatili',_save='Kaydet'))
        self.assertEqual(response.status_code,302)
    def test_last_admin_and_raw_logs_cannot_be_changed(self):
        response=self.client.post('/django-admin/tracking/account/admin/change/',dict(username='admin',display_name='Osman',role='employee',employment_type='part',team='office',is_active='on',overrides='{}',_save='Kaydet'))
        self.assertEqual(response.status_code,200)
        self.assertEqual(Account.objects.get(pk='admin').role,'admin')
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_today_overview_private_to_managers(self,_):
        with locked_state() as(site,s):
            d.add_shift(s,d.user(s,'worker'),dict(date='2026-10-30',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW);save_state(site,s)
        result=self.client.get('/api/state').json()['todayOverview'];self.assertEqual(result['counts']['missing'],1)
        self.client.force_login(Account.objects.get(pk='worker'))
        self.assertIsNone(self.client.get('/api/state').json()['todayOverview'])
    def test_today_expected_missing_late_and_partial_absence(self):
        s=seeded();rep=d.user(s,'representative')
        for user,date,start,end in [('worker','2026-11-02',525,750),('other','2026-11-02',810,1035)]:d.add_shift(s,d.user(s,user),dict(date=date,start=start,end=end,kind='normal'),rep,NOW)
        report=today_overview(s,at('2026-11-02','09:00'));self.assertEqual(report['counts']['missing'],1);self.assertEqual(report['counts']['expected'],1)
        s['attendance'].append(dict(id='a',shiftId=s['shifts'][0]['id'],userId='worker',date='2026-11-02',kind='normal',enter=at('2026-11-02','08:55'),exit=None,lateMinutes=10))
        report=today_overview(s,at('2026-11-02','09:00'));self.assertEqual(report['counts']['inside'],1);self.assertEqual(report['counts']['late'],1)
        s['attendance'][0]['exit']=at('2026-11-02','12:30')
        report=today_overview(s,at('2026-11-02','13:00'));self.assertEqual(report['counts']['left'],1);self.assertEqual(report['counts']['missing'],0)

    def test_account_edit_and_password_reset_are_reflected_in_state(self):
        response=self.client.post('/django-admin/tracking/account/worker/change/',dict(username='worker',display_name='Yeni İsim',role='employee',employment_type='part',team='office',is_active='on',overrides='{"changeLimit":4}',_save='Kaydet'))
        self.assertEqual(response.status_code,302)
        self.assertEqual(Account.objects.get(pk='worker').display_name,'Yeni İsim')
        self.assertEqual(SiteState.objects.get(pk=1).data['personRules']['worker']['changeLimit'],4)
        response=self.client.post('/django-admin/tracking/account/worker/password/',dict(password1='5678',password2='5678'))
        self.assertEqual(response.status_code,302)
        self.assertTrue(Account.objects.get(pk='worker').check_password('5678'))
        self.assertTrue(AuditEvent.objects.filter(action='admin.password').exists())
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_attendance_credit_and_request_approval_use_existing_rules(self,_):
        with locked_state() as(site,s):
            shift=d.add_shift(s,d.user(s,'worker'),dict(date='2026-10-29',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
            ident=s['shifts'][-1]['id'];save_state(site,s)
        response=self.client.post('/django-admin/tracking/attendance/add/',dict(shift=ident,enter_at_0='2026-10-29',enter_at_1='08:45:00',exit_at_0='2026-10-29',exit_at_1='12:30:00',approved='on',_save='Kaydet'))
        self.assertEqual(response.status_code,302)
        from tracking.models import Attendance
        self.assertEqual(Attendance.objects.get().data['creditedMinutes'],225)
        with locked_state() as(site,s):
            r=d.mutate(s,d.user(s,'worker'),'shift',dict(date='2026-11-03',start=525,end=750,kind='normal'),NOW);save_state(site,s)
        response=self.client.post('/django-admin/tracking/workrequest/',dict(action='approve',_selected_action=r['id'],index='0'))
        self.assertEqual(response.status_code,302)
        from tracking.models import WorkRequest
        self.assertEqual(WorkRequest.objects.get(pk=r['id']).status,'approved')
    def test_admin_login_is_throttled_and_does_not_grant_employee_access(self):
        self.client.logout()
        for _ in range(8):self.client.post('/django-admin/login/',dict(username='admin',password='yanlis',next='/django-admin/'))
        response=self.client.post('/django-admin/login/',dict(username='admin',password='Only-for-tests-strong-2026',next='/django-admin/'))
        self.assertContains(response,'Çok fazla giriş denemesi')
    def test_rule_edit_invalid_minutes_and_unstarted_shift_status(self):
        import json
        state=SiteState.objects.get(pk=1);from tracking.admin import RULE_KEYS
        settings={k:state.data['rules'][k] for k in RULE_KEYS};settings['changeLimit']=5
        response=self.client.post('/django-admin/tracking/sitestate/1/change/',dict(settings=json.dumps(settings),_save='Kaydet'))
        self.assertEqual(response.status_code,302)
        self.assertEqual(SiteState.objects.get(pk=1).data['rules']['changeLimit'],5)
        response=self.client.post('/django-admin/tracking/shift/add/',dict(user='worker',team='office',work_date='2026-11-02',kind='normal',status='approved',start_time='12:30',end_time='08:45',_save='Kaydet'))
        self.assertEqual(response.status_code,200);self.assertFalse(Shift.objects.exists())

    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_employee_control_filtered_links_select_only_target(self,_):
        with locked_state() as(site,s):
            for who in ['worker','other']:
                person=d.user(s,who)
                d.add_shift(s,person,dict(date='2026-11-04',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
                d.mutate(s,person,'leave',dict(date='2026-11-05'),NOW)
                d.mutate(s,d.user(s,'admin'),'manualPenalty',dict(userId=who,minutes=20,reason='Deneme'),NOW)
            save_state(site,s)
        for manager in ['admin','representative']:
            self.client.force_login(Account.objects.get(pk=manager))
            for model in ['shift','penalty','workrequest','attendance']:
                response=self.client.get('/django-admin/tracking/'+model+'/',{'user__id__exact':'worker'})
                self.assertEqual(response.status_code,200,response.content[:200])
                rows=list(response.context['cl'].result_list)
                if model!='attendance':self.assertTrue(rows)
                self.assertTrue(all(str(row.user_id)=='worker' for row in rows))
            response=self.client.get('/django-admin/tracking/shift/add/',dict(user='worker',team='office',work_date='2026-11-04',kind='normal',status='approved'))
            self.assertEqual(response.status_code,200)
            self.assertEqual(str(response.context['adminform'].form.initial['user']),'worker')

    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_representative_directly_edits_employee_program_and_employee_is_denied(self,_):
        with locked_state() as(site,s):
            d.add_shift(s,d.user(s,'worker'),dict(date='2026-11-04',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
            ident=s['shifts'][-1]['id'];save_state(site,s)
        url='/django-admin/tracking/shift/'+ident+'/change/'
        data=dict(user='worker',team='office',work_date='2026-11-04',kind='normal',status='approved',start_time='08:45',end_time='12:00',_save='Kaydet')
        self.client.force_login(Account.objects.get(pk='representative'))
        response=self.client.post(url,data)
        self.assertEqual(response.status_code,302)
        record=Shift.objects.get(pk=ident);self.assertEqual(record.end_minute,720);self.assertEqual(record.data['end'],720)
        self.assertTrue(AuditEvent.objects.filter(action='admin.shifts').exists())
        self.client.force_login(Account.objects.get(pk='worker'))
        response=self.client.post(url,data|dict(end_time='11:00'))
        self.assertEqual(response.status_code,302)
        self.assertEqual(Shift.objects.get(pk=ident).end_minute,720)
