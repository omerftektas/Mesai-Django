import base64
import hashlib
import io
import json
import tarfile
import tempfile
from pathlib import Path
from PIL import Image
from django.conf import settings
from django.contrib.auth.hashers import check_password
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import TestCase, override_settings
from tracking import domain as d
from tracking.importing import legacy_password
from tracking.models import Account, Case, Photo, Team
from tracking.repository import locked_state, save_state
from .helpers import seeded, NOW, FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class TransferTests(TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=settings.DATA_DIR); self.addCleanup(self.temp.cleanup); self.root = Path(self.temp.name)
        setting = override_settings(STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage', 'OPTIONS': {'location': self.root/'private'}}, 'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}})
        setting.enable(); self.addCleanup(setting.disable)

    def source(self):
        s = seeded(); u = d.user(s, 'worker'); salt = 'legacy-salt'
        u['password'] = {'salt': salt, 'hash': hashlib.pbkdf2_hmac('sha256', b'Legacy-password-2026', salt.encode(), 100000).hex()}
        c = d.mutate(s, u, 'special', {'reason': 'Aktarılacak özel talep'}, NOW)
        case = d.get_record(s, 'cases', c['caseId']); case['photos'].append({'id': 'photo-legacy', 'key': 'case-photos/legacy-image', 'userId': 'worker', 'mime': 'image/png', 'size': 100, 'uploadedAt': NOW+1000})
        return s

    def test_old_password_and_idempotent_import(self):
        source = self.source(); file = self.root/'legacy.json'; file.write_text(json.dumps(source), encoding='utf-8')
        call_command('import_legacy', str(file), dry_run=True, stdout=io.StringIO()); self.assertEqual(Account.objects.count(), 0)
        call_command('import_legacy', str(file), stdout=io.StringIO())
        self.assertEqual(Account.objects.count(), 5); self.assertTrue(Account.objects.get(pk='worker').check_password('Legacy-password-2026'))
        self.assertEqual(Team.objects.get(pk='office').lead_id, 'lead')
        self.assertEqual(Case.objects.count(), 1); self.assertEqual(Photo.objects.count(), 1)
        self.assertFalse(Photo.objects.first().image)
        call_command('import_legacy', str(file), stdout=io.StringIO()); self.assertEqual(Case.objects.count(), 1)
        other = self.root/'other.json'; source['users'][0]['name'] = 'Başka'; other.write_text(json.dumps(source), encoding='utf-8')
        with self.assertRaises(CommandError): call_command('import_legacy', str(other), stdout=io.StringIO())

    @override_settings(PASSWORD_HASHERS=['django.contrib.auth.hashers.PBKDF2PasswordHasher'])
    def test_full_photo_restore_and_backup(self):
        source = self.source(); pixels = io.BytesIO(); Image.new('RGB', (50, 50), 'green').save(pixels, 'PNG'); raw = pixels.getvalue(); source['cases'][0]['photos'][0]['size'] = len(raw)
        archive_path = self.root/'input.tar.gz'
        with tarfile.open(archive_path, 'w:gz') as ar:
            for name, data in [('state.json', json.dumps(source).encode()), ('photos/photo-legacy.jpg', raw)]:
                info = tarfile.TarInfo(name); info.size = len(data); ar.addfile(info, io.BytesIO(data))
        call_command('restore_backup', str(archive_path), stdout=io.StringIO())
        photo = Photo.objects.get(pk='photo-legacy'); self.assertTrue(photo.image.storage.exists(photo.image.name)); self.assertEqual(photo.mime, 'image/jpeg')
        output = self.root/'output.tar.gz'; call_command('backup_data', output=output, stdout=io.StringIO())
        with tarfile.open(output) as ar:
            self.assertIn('photos/photo-legacy.jpg', ar.getnames())
            state = json.load(ar.extractfile('state.json')); self.assertNotIn('sessions', state); self.assertEqual(len(state['users']), 5)
        call_command('verify_backup', str(output), stdout=io.StringIO())

    def test_restore_rejects_path_traversal(self):
        path = self.root/'bad.tar.gz'
        with tarfile.open(path, 'w:gz') as ar:
            info = tarfile.TarInfo('../escape'); info.size = 4; ar.addfile(info, io.BytesIO(b'bad!'))
        with self.assertRaises(CommandError): call_command('restore_backup', str(path), stdout=io.StringIO())
        self.assertEqual(Account.objects.count(), 0)
