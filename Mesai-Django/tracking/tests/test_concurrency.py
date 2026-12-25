import threading
from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless
from django.db import connection, connections
from django.test import TransactionTestCase, override_settings
from tracking import domain as d
from tracking.models import Shift
from tracking.repository import locked_state, save_state
from .helpers import seed_database, NOW, FAST_HASHERS

@skipUnless(connection.vendor == 'postgresql', 'Gerçek satır kilidi testi PostgreSQL üzerinde çalışır.')
@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ConcurrencyTests(TransactionTestCase):
    def test_panel_snapshot_is_consistent_without_blocking_writes(self):
        seed_database()
        from tracking.repository import read_state
        from tracking.models import SiteState
        def update():
            try:
                with locked_state() as(site,s):
                    d.notice(s,'all','Eşzamanlı bildirim');save_state(site,s)
            finally:connections.close_all()
        with read_state() as(site,s):
            revision=site.revision
            with ThreadPoolExecutor(max_workers=1) as executor:executor.submit(update).result(timeout=10)
            self.assertEqual(SiteState.objects.get(pk=1).revision,revision)
            self.assertFalse(s['notifications'])
        self.assertEqual(SiteState.objects.get(pk=1).revision,revision+1)

    def simultaneous(self, operation):
        barrier = threading.Barrier(2)
        def run(_):
            try:
                barrier.wait(timeout=10)
                with locked_state() as(site,s):
                    operation(s); save_state(site,s)
                return 'saved'
            except d.DomainError: return 'blocked'
            finally: connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as executor: return list(executor.map(run,range(2)))

    def test_same_qr_checkin_cannot_create_two_entries(self):
        seed_database()
        from .helpers import at
        from tracking.models import Attendance
        with locked_state() as(site,s):
            d.add_shift(s,d.user(s,'worker'),dict(date='2026-11-02',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW)
            shift_id=s['shifts'][-1]['id'];save_state(site,s)
        now=at('2026-11-02','08:45')
        result=self.simultaneous(lambda s:d.mutate(s,d.user(s,'worker'),'checkin',dict(shiftId=shift_id,code=d.qr(s,now)['code']),now))
        self.assertCountEqual(result,['saved','blocked'])
        self.assertEqual(Attendance.objects.count(),1)

    def test_two_managers_cannot_apply_same_penalty_twice(self):
        seed_database()
        from tracking.models import Penalty
        with locked_state() as(site,s):
            request=d.new_request(s,d.user(s,'worker'),'penalty',dict(minutes=20,reason='Test gecikmesi'))
            ident=request['id'];save_state(site,s)
        result=self.simultaneous(lambda s:d.mutate(s,d.user(s,'admin'),'decision',dict(id=ident,approve=True),NOW))
        self.assertCountEqual(result,['saved','blocked'])
        self.assertEqual(Penalty.objects.count(),1)

    def test_two_approvals_cannot_overbook_last_slot(self):
        seed_database()
        with locked_state() as (site, s):
            next(t for t in s['teams'] if t['id'] == 'office')['max'] = 1
            ids = [d.mutate(s, d.user(s, who), 'shift', dict(date='2026-11-02', start=525, end=750, kind='normal'), NOW)['id'] for who in ['worker', 'lead']]
            save_state(site, s)
        barrier = threading.Barrier(2)
        def approve(ident):
            try:
                barrier.wait(timeout=10)
                with locked_state() as (site, s):
                    d.mutate(s, d.user(s, 'admin'), 'decision', dict(id=ident, approve=True, reason='Uygun'), NOW); save_state(site, s)
                return 'approved'
            except d.DomainError:
                return 'blocked'
            finally:
                connections.close_all()
        with ThreadPoolExecutor(max_workers=2) as executor: result = list(executor.map(approve, ids))
        self.assertCountEqual(result, ['approved', 'blocked']); self.assertEqual(Shift.objects.count(), 1)
