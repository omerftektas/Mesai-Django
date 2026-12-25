from django.test import TestCase,override_settings
from tracking import domain as d
from .helpers import seeded,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class DebtDeadlineTests(TestCase):
    def test_second_week_warning_disappears_when_planned(self):
        s=seeded();u=d.user(s,'worker');rep=d.user(s,'representative');created=at('2026-11-02','09:00')
        d.mutate(s,rep,'manualPenalty',dict(userId=u['id'],minutes=240,reason='Deneme'),created)
        self.assertEqual(d.debt_planning_alerts(s,u,at('2026-11-05','08:00')),[])
        now=at('2026-11-09','09:00');alerts=d.debt_planning_alerts(s,u,now)
        self.assertEqual(alerts[0]['minutes'],240);self.assertEqual(alerts[0]['deadline'],'2026-11-16')
        d.add_shift(s,u,dict(date='2026-11-10',start=525,end=750,kind='penalty'),rep,now)
        d.add_shift(s,u,dict(date='2026-11-11',start=525,end=540,kind='penalty'),rep,now)
        self.assertEqual(d.debt_planning_alerts(s,u,now),[])
    def test_old_paid_debt_does_not_make_new_debt_overdue(self):
        s=seeded();u=d.user(s,'worker');rep=d.user(s,'representative')
        for when in ['2026-10-01','2026-11-09']:d.mutate(s,rep,'manualPenalty',dict(userId=u['id'],minutes=20,reason='Deneme'),at(when,'09:00'))
        s['attendance'].append(dict(id='paid',userId=u['id'],shiftId='old',date='2026-10-02',kind='penalty',enter=at('2026-10-02','09:00'),exit=at('2026-10-02','09:20'),approved=True,creditedMinutes=20,lateMinutes=0))
        self.assertEqual(d.debt_planning_alerts(s,u,at('2026-11-09','10:00')),[])
    def test_makeup_overdue_warning_persists(self):
        s=seeded();u=d.user(s,'worker')
        s['requests'].append(dict(id='absence',userId=u['id'],type='absence',status='approved',createdAt=at('2026-11-02','09:00'),decidedAt=at('2026-11-02','09:00'),data=dict(minutes=225,sourceWeek='2026-11-02')))
        alerts=d.debt_planning_alerts(s,u,at('2026-11-16','09:00'))
        self.assertEqual(alerts[0]['kind'],'makeup');self.assertTrue(alerts[0]['overdue'])

    def test_exact_fourteen_days_and_daily_reminder(self):
        s=seeded();u=d.user(s,'worker');rep=d.user(s,'representative');created=at('2026-11-04','14:00')
        d.mutate(s,rep,'manualPenalty',dict(userId=u['id'],minutes=240,reason='Deneme'),created)
        self.assertEqual(d.debt_planning_alerts(s,u,at('2026-11-11','13:59')),[])
        alerts=d.debt_planning_alerts(s,u,at('2026-11-11','14:00'))
        self.assertEqual(alerts[0]['deadline'],'2026-11-18');self.assertFalse(alerts[0]['overdue'])
        self.assertTrue(d.daily_debt_reminder(s,u,at('2026-11-11','14:00')))
        count=len(s['notifications'])
        self.assertFalse(d.daily_debt_reminder(s,u,at('2026-11-11','15:00')))
        self.assertEqual(len(s['notifications']),count)
        self.assertTrue(d.daily_debt_reminder(s,u,at('2026-11-12','09:00')))
        self.assertEqual(len(s['notifications']),count+1)
        self.assertTrue(d.debt_planning_alerts(s,u,at('2026-11-18','14:00'))[0]['overdue'])

    def test_panel_writes_daily_notification_once(self):
        from unittest.mock import patch
        from .helpers import seed_database
        from tracking.models import Account,Notification
        from tracking.repository import locked_state,save_state
        seed_database();self.client.force_login(Account.objects.get(pk='worker'))
        with locked_state() as(site,s):
            d.mutate(s,d.user(s,'representative'),'manualPenalty',dict(userId='worker',minutes=240,reason='Deneme'),at('2026-11-02','14:00'));save_state(site,s)
        with patch('tracking.domain.now_ms',return_value=at('2026-11-11','15:00')):
            self.assertEqual(self.client.get('/api/state').status_code,200)
            self.assertEqual(self.client.get('/api/state').status_code,200)
        self.assertEqual(Notification.objects.filter(data__title='Ceza saatlerini programa dağıt').count(),1)
        with patch('tracking.domain.now_ms',return_value=at('2026-11-12','15:00')):
            self.assertEqual(self.client.get('/api/state').status_code,200)
        self.assertEqual(Notification.objects.filter(data__title='Ceza saatlerini programa dağıt').count(),2)
