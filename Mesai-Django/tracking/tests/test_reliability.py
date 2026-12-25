import io
import tempfile
from pathlib import Path
from unittest.mock import patch
from django.test import TestCase, override_settings
from django.core.management import call_command
from tracking import domain as d
from tracking.operations import report_issue
from tracking.models import Account, Notification
from .helpers import seeded, seed_database, FAST_HASHERS, NOW

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ReliabilityTests(TestCase):
    def test_history_reconciles_credits_and_appeal_without_exposing_other_people(self):
        s=seeded();worker=d.user(s,'worker');boss=d.user(s,'admin')
        d.mutate(s,boss,'manualPenalty',dict(userId='worker',minutes=60,reason='Deneme'),NOW)
        s['penalties'].append(dict(id='refund',userId='worker',minutes=-20,reason='Ã„Â°tiraz',at=NOW+1,approvedBy='admin'))
        s['attendance'].append(dict(id='paid',userId='worker',shiftId='some',date='2026-11-02',kind='penalty',enter=NOW,exit=NOW+600000,approved=True,approvedBy='admin',creditedMinutes=10,lateMinutes=0))
        result=d.view(s,worker,'2026-11-02')
        self.assertEqual(set(result['debtHistory']),{'worker'})
        rows=result['debtHistory']['worker']
        self.assertEqual(sum(r['minutes'] for r in rows),30)
        self.assertEqual(result['summary']['remaining'],30)
        self.assertTrue(all(r['approvedBy']==boss['name'] for r in rows))
        self.assertIn('worker',d.view(s,boss,'2026-11-02')['debtHistory'])

    def test_operational_notice_is_deduplicated_and_recovery_is_visible(self):
        seed_database()
        report_issue('monitor','Sorun','Kontrol')
        report_issue('monitor','Sorun','Kontrol')
        self.assertEqual(Notification.objects.filter(data__title='Sorun').count(),1)
        report_issue('monitor','DÃƒÂ¼zeldi','Kontrol',recovered=True)
        self.assertEqual(Notification.objects.filter(data__title='DÃƒÂ¼zeldi').count(),1)

    def test_prepare_live_flags_only_demo_passwords(self):
        seed_database()
        person=Account.objects.get(pk='worker');person.set_password('1234');person.must_change_password=False;person.save()
        call_command('prepare_live',stdout=io.StringIO())
        person.refresh_from_db();self.assertTrue(person.must_change_password);self.assertTrue(person.check_password('1234'))

    def test_server_exposes_exceptional_weekly_targets(self):
        s=seeded();worker=d.user(s,'worker')
        s['holidays'].append(dict(id='new-holiday',date='2026-11-04',start=525,end=750,reduce=True))
        result=d.view(s,worker,'2026-11-02')
        self.assertEqual(result['normalTargets']['2026-11-02'],225)
        self.assertEqual(result['summary']['target'],225)

    def test_backup_checksum_rejects_tampering(self):
        import json,tarfile,hashlib
        from django.core.management.base import CommandError
        with tempfile.TemporaryDirectory() as folder:
            archive=Path(folder)/'broken.tar.gz'
            manifest=json.dumps({'sha256':{'state.json':hashlib.sha256(b'original').hexdigest()}}).encode()
            with tarfile.open(archive,'w:gz') as tar:
                for name,data in [('state.json',b'{}'),('manifest.json',manifest)]:
                    info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
            with self.assertRaisesMessage(CommandError,'bütünlüğü'):
                call_command('restore_backup',str(archive),stdout=io.StringIO())

    def test_monitor_emits_one_problem_and_one_recovery(self):
        import json
        seed_database()
        with tempfile.TemporaryDirectory() as folder:
            marker=Path(folder)/'backup';marker.touch()
            status=Path(folder)/'status.json'
            options=dict(url='https://mesai.example.org',backup_marker=marker,status_file=status,stdout=io.StringIO())
            with patch('urllib.request.urlopen',side_effect=OSError('offline')):
                call_command('monitor_system',**options);call_command('monitor_system',**options)
            self.assertEqual(Notification.objects.filter(data__title='Sistem kontrolü: sorun var').count(),1)
            with patch('urllib.request.urlopen') as request:
                reply=request.return_value.__enter__.return_value;reply.status=200;reply.read.return_value=b'{"status":"ok"}'
                call_command('monitor_system',**options)
            self.assertEqual(Notification.objects.filter(data__title='Sistem kontrolü: normale döndü').count(),1)

    def test_changed_operational_problem_is_not_suppressed(self):
        seed_database()
        self.assertTrue(report_issue('monitor','Sorun','Site kapalı'))
        self.assertTrue(report_issue('monitor','Sorun','Yedek eski'))
        self.assertTrue(report_issue('monitor','Sorun','Yedek eski'))
        self.assertEqual(Notification.objects.filter(data__title='Sorun').count(),2)

    def test_failed_notice_does_not_advance_monitor_state(self):
        from django.core.management.base import CommandError
        with tempfile.TemporaryDirectory() as folder:
            marker=Path(folder)/'backup';marker.touch();status=Path(folder)/'status.json'
            with patch('urllib.request.urlopen',side_effect=OSError()), patch('tracking.management.commands.monitor_system.report_issue',return_value=False), patch.dict('os.environ',{'MONITOR_EMAIL_TO':''}):
                with self.assertRaises(CommandError):
                    call_command('monitor_system',url='https://mesai.example.org',backup_marker=marker,status_file=status,stdout=io.StringIO())
            self.assertFalse(status.exists())

    def test_invalid_manifest_is_reported_as_command_error(self):
        import json,tarfile
        from django.core.management.base import CommandError
        for manifest in [[], {'sha256':[]}, {'sha256':{'state.json':7}}, {'sha256':{'state.json':'invalid'}}]:
            with self.subTest(manifest=manifest),tempfile.TemporaryDirectory() as folder:
                archive=Path(folder)/'invalid.tar.gz'
                with tarfile.open(archive,'w:gz') as tar:
                    for name,data in [('state.json',b'{}'),('manifest.json',json.dumps(manifest).encode())]:
                        info=tarfile.TarInfo(name);info.size=len(data);tar.addfile(info,io.BytesIO(data))
                with self.assertRaises(CommandError):call_command('restore_backup',str(archive),stdout=io.StringIO())
