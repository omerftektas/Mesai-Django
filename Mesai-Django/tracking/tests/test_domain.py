from django.test import TestCase, override_settings
from tracking import domain as d
from .helpers import seeded, NOW, at, FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class DomainTests(TestCase):
    def setUp(self):
        self.s = seeded(); self.admin = d.user(self.s, 'admin'); self.worker = d.user(self.s, 'worker'); self.rep = d.user(self.s, 'representative'); self.lead = d.user(self.s, 'lead')

    def test_weekly_targets_and_lunch(self):
        self.assertEqual(d.totals(self.s, self.worker, '2026-11-02')['target'], 450)
        self.worker['kind'] = 'iskur'; self.assertEqual(d.totals(self.s, self.worker, '2026-11-02')['target'], 1350)
        with self.assertRaises(d.DomainError): d.validate_shift(self.s, self.worker, dict(date='2026-11-02', start=735, end=825, kind='normal'), now=NOW)
        self.s['holidays'].append(dict(date='2026-11-02', start=525, end=1035, reduce=True)); self.assertEqual(d.target(self.s, self.worker, '2026-11-02'), 900)

    def test_approval_overlap_and_capacity(self):
        r = d.mutate(self.s, self.worker, 'shift', dict(date='2026-11-02', start=525, end=750, kind='normal'), NOW)
        self.assertFalse(self.s['shifts'])
        d.mutate(self.s, self.admin, 'decision', dict(id=r['id'], approve=True, reason='Uygun'), NOW)
        self.assertEqual(d.totals(self.s, self.worker, '2026-11-02')['planned'], 225)
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.admin, 'decision', dict(id=r['id'], approve=True, reason='Tekrar'), NOW)
        with self.assertRaises(d.DomainError): d.validate_shift(self.s, self.worker, r['data'], now=NOW)
        self.s['teams'][0]['max'] = 1
        with self.assertRaises(d.DomainError): d.validate_shift(self.s, self.lead, r['data'], now=NOW)

    def test_lateness_first_three_fourth_and_actual_credit(self):
        for i, day in enumerate(['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05']):
            shift = dict(id='shift'+str(i), userId='worker', teamId='office', date=day, start=525, end=750, kind='normal', status='approved'); self.s['shifts'].append(shift)
            when = at(day, '09:00'); code = d.qr(self.s, when)['code']
            d.mutate(self.s, self.worker, 'checkin', dict(shiftId=shift['id'], code=code), when)
            with self.assertRaises(d.DomainError): d.mutate(self.s, self.worker, 'checkin', dict(shiftId=shift['id'], code=code), when)
            d.mutate(self.s, self.worker, 'checkout', {'code': d.qr(self.s, at(day, '12:30'))['code']}, at(day, '12:30'))
        self.assertFalse(self.s['penalties'])
        proposals = [r for r in self.s['requests'] if r['type'] == 'penalty']; self.assertEqual(len(proposals), 1)
        d.mutate(self.s, self.admin, 'decision', dict(id=proposals[0]['id'], approve=True, reason='Gecikme doğrulandı'), at('2026-11-05', '13:00'))
        self.assertEqual(d.totals(self.s, self.worker, '2026-11-02')['remaining'], 60)
        self.assertEqual(d.totals(self.s, self.worker, '2026-11-02')['worked'], 0)
        r = next(r for r in self.s['requests'] if r['type'] == 'completion')
        d.mutate(self.s, self.admin, 'decision', dict(id=r['id'], approve=True, reason='Çalışma doğrulandı'), at('2026-11-05', '13:00'))
        self.assertEqual(d.totals(self.s, self.worker, '2026-11-02')['worked'], 210)

    def test_long_delay_and_bad_qr(self):
        self.s['shifts'].append(dict(id='s', userId='worker', teamId='office', date='2026-11-02', start=525, end=750, kind='normal', status='approved'))
        now = at('2026-11-02', '09:01')
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.worker, 'checkin', dict(shiftId='s', code='INVALID'), now)
        d.mutate(self.s, self.worker, 'checkin', dict(shiftId='s', code=d.qr(self.s, now)['code']), now)
        self.assertEqual(len([r for r in self.s['requests'] if r['type'] == 'penalty']), 1)

    def test_monthly_change_reset(self):
        self.s['shifts'].append(dict(id='s', userId='worker', teamId='office', date='2026-11-09', start=525, end=750, kind='normal', status='approved'))
        self.s['requests'] = [dict(id=str(i), userId='worker', type='change', status='approved', decidedAt=at('2026-11-01', '10:00')) for i in range(2)]
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.worker, 'change', dict(shiftId='s', cancel=True, reason='Deneme'), at('2026-11-02', '10:00'))
        for r in self.s['requests']: r['decidedAt'] = NOW
        d.mutate(self.s, self.worker, 'change', dict(shiftId='s', cancel=True, reason='Uygun'), at('2026-11-02', '10:00'))

    def test_hierarchy_daily_report_escalation_photo_and_privacy(self):
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.lead,'dailyReport',dict(teamId='office',result='normal'),NOW)
        result = d.mutate(self.s, self.worker, 'special', dict(reason='Özel durumum var.'), NOW); c = d.get_record(self.s, 'cases', result['caseId'])
        self.assertFalse(d.can_view_case(self.s, self.lead, c))
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.rep, 'caseResolve', dict(caseId=c['id'], text='Fotoğrafsız çözüm'), NOW+1000)
        d.attach_photo(self.s, self.worker, c['id'], dict(id='p1', userId='worker', key='private/key', uploadedAt=NOW+2000, mime='image/jpeg', size=100), NOW+2000)
        d.mutate(self.s, self.rep, 'casePhotoRequest', dict(caseId=c['id'], text='Yeni fotoğraf'), NOW+3000)
        self.assertTrue(d.needs_photo(c))
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.rep, 'caseEscalate', dict(caseId=c['id'], text='Eski işlem.'), NOW+4000)
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.rep, 'caseResolve', dict(caseId=c['id'], text='Yetkisiz'), NOW+5000)
        with self.assertRaises(d.DomainError): d.mutate(self.s, self.admin, 'decision', dict(id=c['requestId'], approve=True, reason='Fotoğraf yok'), NOW+6000)
        d.attach_photo(self.s, self.worker, c['id'], dict(id='p2', userId='worker', key='private/key2', uploadedAt=NOW+7000, mime='image/jpeg', size=100), NOW+7000)
        d.mutate(self.s, self.admin, 'decision', dict(id=c['requestId'], approve=True, reason='Uygun'), NOW+8000)
        self.assertEqual(c['status'], 'resolved')
        self.assertNotIn('key', d.view(self.s, self.rep)['cases'][-1]['photos'][0])
        d.mutate(self.s, self.rep, 'manualPenalty', dict(userId='worker', minutes=60, reason='Temsilci kararı'), NOW)
        self.assertEqual(self.s['penalties'][-1]['approvedBy'], self.rep['id'])
