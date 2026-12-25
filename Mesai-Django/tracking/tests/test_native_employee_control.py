import copy,json
from unittest.mock import patch
from django.test import TestCase,override_settings
from tracking import domain as d
from tracking.models import Account,Shift,Attendance,Penalty,AuditEvent,Notification
from tracking.repository import locked_state,save_state
from .helpers import seed_database,NOW,FAST_HASHERS,at

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class NativeEmployeeControlTests(TestCase):
    def setUp(self):seed_database();self.client.force_login(Account.objects.get(pk='admin'))
    def post(self,collection,values,ident=None,expected=None,person='worker',mode='management'):
        with patch('tracking.domain.now_ms',return_value=NOW):
            return self.client.post('/api/action',json.dumps(dict(action='managerRecord',data=dict(collection=collection,userId=person,id=ident,expected=expected,values=values))),content_type='application/json',HTTP_X_MESAI_REQUEST='1',HTTP_X_MESAI_MODE=mode)
    def shift(self,**changes):return dict(date='2026-11-02',start=525,end=750,kind='normal',status='approved')|changes
    def test_create_edit_cancel_and_notify_without_request(self):
        created=self.post('shifts',self.shift());self.assertEqual(created.status_code,200,created.content)
        obj=Shift.objects.get();before=copy.deepcopy(obj.data)
        r=self.post('shifts',self.shift(end=720),str(obj.pk),before);self.assertEqual(r.status_code,200,r.content)
        obj.refresh_from_db();self.assertEqual(obj.data['end'],720)
        stale=self.post('shifts',self.shift(end=690),str(obj.pk),before);self.assertEqual(stale.status_code,409)
        r=self.post('shifts',self.shift(end=720,status='cancelled'),str(obj.pk),obj.data);self.assertEqual(r.status_code,200)
        self.assertEqual(Shift.objects.get().status,'cancelled')
        self.assertEqual(AuditEvent.objects.filter(action='management.shifts').count(),3)
        self.assertTrue(Notification.objects.filter(recipient='worker').exists())
    def test_overlap_and_cross_person_edits_rejected(self):
        self.post('shifts',self.shift());obj=Shift.objects.get()
        self.assertEqual(self.post('shifts',self.shift()).status_code,400)
        self.assertEqual(self.post('shifts',self.shift(),str(obj.pk),obj.data,person='other').status_code,404)
        self.assertEqual(Shift.objects.count(),1)
    def test_employee_and_work_mode_denied(self):
        self.client.force_login(Account.objects.get(pk='worker'))
        self.assertEqual(self.post('shifts',self.shift()).status_code,403)
        self.client.force_login(Account.objects.get(pk='representative'))
        self.assertEqual(self.post('shifts',self.shift(),mode='work').status_code,403)
        self.assertEqual(self.post('shifts',self.shift()).status_code,200)
    def test_attendance_credit_recalculated_and_shift_protected(self):
        self.post('penalties',dict(minutes=60,reason='Deneme'))
        self.post('shifts',self.shift(date='2026-10-30',kind='penalty',end=585))
        shift=Shift.objects.get()
        values=dict(shiftId=str(shift.pk),enter='2026-10-30T08:45:00+03:00',exit='2026-10-30T09:05:00+03:00',approved=True)
        r=self.post('attendance',values);self.assertEqual(r.status_code,200,r.content)
        entry=Attendance.objects.get();self.assertEqual(entry.data['creditedMinutes'],20)
        r=self.post('attendance',values|dict(exit='2026-10-30T09:15:00+03:00'),str(entry.pk),entry.data);self.assertEqual(r.status_code,200)
        self.assertEqual(Attendance.objects.get().data['creditedMinutes'],30)
        self.assertEqual(self.post('shifts',self.shift(date='2026-10-30',kind='penalty',end=585),str(shift.pk),shift.data).status_code,400)
        self.assertEqual(self.post('attendance',values).status_code,409)
    def test_future_or_wrong_person_attendance_rejected(self):
        self.post('shifts',self.shift());shift=Shift.objects.get()
        values=dict(shiftId=str(shift.pk),enter='2026-11-02T08:45+03:00',exit=None,approved=False)
        self.assertEqual(self.post('attendance',values).status_code,400)
        self.assertEqual(self.post('attendance',values,person='other').status_code,400)
        self.assertEqual(Attendance.objects.count(),0)
    def test_makeup_budget_and_penalty_validation(self):
        self.assertEqual(self.post('shifts',self.shift(kind='makeup')).status_code,400)
        self.assertEqual(self.post('penalties',dict(minutes=True,reason='Deneme')).status_code,400)
        self.assertEqual(self.post('penalties',dict(minutes=20,reason='')).status_code,400)
        self.assertEqual(self.post('penalties',dict(minutes=-20,reason='Borç düzeltmesi')).status_code,200)
        with locked_state() as(site,state):
            state['requests'].append(dict(id='minute-debt',userId='worker',type='absence',status='approved',createdAt=NOW,decidedAt=NOW,data=dict(minutes=3,sourceWeek='2026-11-02')))
            save_state(site,state)
        r=self.post('shifts',self.shift(kind='makeup',end=528));self.assertEqual(r.status_code,200,r.content)
        self.assertEqual(Shift.objects.get().end_minute-Shift.objects.get().start_minute,3)
        self.assertEqual(self.post('shifts',self.shift(date='2026-11-03',kind='makeup',end=526)).status_code,400)
    def test_cancelled_management_records_are_private(self):
        self.post('shifts',self.shift(status='cancelled'))
        data=self.client.get('/api/state').json();self.assertEqual(len(data['managementRecords']['shifts']),1)
        self.client.force_login(Account.objects.get(pk='worker'));self.assertEqual(self.client.get('/api/state').json()['managementRecords'],{})
        self.client.force_login(Account.objects.get(pk='representative'));self.assertEqual(self.client.get('/api/state?mode=work').json()['managementRecords'],{})
