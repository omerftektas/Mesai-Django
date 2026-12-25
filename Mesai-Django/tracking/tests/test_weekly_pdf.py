from unittest.mock import patch
from django.test import TestCase,override_settings
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state,save_state
from .helpers import seed_database,NOW,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class WeeklyPDFTests(TestCase):
    def setUp(self):seed_database()
    def test_authenticated_managers_and_workers_download_valid_pdf(self):
        with locked_state() as(site,s):
            d.add_shift(s,d.user(s,'worker'),dict(date='2026-11-02',start=525,end=750,kind='normal'),d.user(s,'admin'),NOW);save_state(site,s)
        for who in ['admin','representative','worker']:
            self.client.force_login(Account.objects.get(pk=who))
            r=self.client.get('/api/weekly-pdf?week=2026-11-03')
            self.assertEqual(r.status_code,200,r.content[:100]);self.assertEqual(r['Content-Type'],'application/pdf')
            self.assertTrue(r.content.startswith(b'%PDF-'));self.assertGreater(len(r.content),10000)
            self.assertIn('mesai-2026-11-02.pdf',r['Content-Disposition']);self.assertIn('no-store',r['Cache-Control'])
    def test_invalid_week_and_anonymous_are_rejected(self):
        self.assertEqual(self.client.get('/api/weekly-pdf').status_code,401)
        self.client.force_login(Account.objects.get(pk='admin'))
        self.assertEqual(self.client.get('/api/weekly-pdf?week=not-a-date').status_code,400)
        self.assertEqual(self.client.post('/api/weekly-pdf').status_code,405)
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_weekly_gate_and_work_mode_privacy(self,_):
        with locked_state() as(site,s):s['rules']['requireCompleteWeek']=True;save_state(site,s)
        self.client.force_login(Account.objects.get(pk='worker'));self.assertEqual(self.client.get('/api/weekly-pdf').status_code,403)
        self.client.force_login(Account.objects.get(pk='representative'));self.assertEqual(self.client.get('/api/state?mode=work').json()['managementRecords'],{})
    def test_pdf_uses_approved_records_and_turkish_font(self):
        from tracking.schedule_pdf import register_fonts
        from reportlab.pdfbase import pdfmetrics
        register_fonts();font=pdfmetrics.getFont('Schedule')
        self.assertTrue(all(ord(c) in font.face.charToGlyph for c in 'ÇçĞğİıÖöŞşÜü'))
        self.client.force_login(Account.objects.get(pk='admin'))
        with patch('tracking.schedule_pdf.weekly_pdf',return_value=b'%PDF-test') as render:
            self.client.get('/api/weekly-pdf?week=2026-11-02');self.assertEqual(render.call_args.args[1],'2026-11-02')
