import base64
import io
import json
import tempfile
from unittest.mock import patch
from PIL import Image
from django.test import TestCase, Client, override_settings
from django.conf import settings
from tracking.models import Account, Case, Photo, Team, Shift
from .helpers import seed_database, PASSWORD, FAST_HASHERS, NOW

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ApiTests(TestCase):
    def setUp(self):
        seed_database()
        self.client.force_login(Account.objects.get(pk='worker'))
        self.media = tempfile.TemporaryDirectory(dir=settings.DATA_DIR); self.addCleanup(self.media.cleanup)
        setting = override_settings(STORAGES={'default': {'BACKEND': 'django.core.files.storage.FileSystemStorage', 'OPTIONS': {'location': self.media.name}}, 'staticfiles': {'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}})
        setting.enable(); self.addCleanup(setting.disable)

    def post(self, action, data): return self.client.post('/api/action', json.dumps(dict(action=action, data=data)), content_type='application/json', HTTP_X_MESAI_REQUEST='1')

    def test_normalized_models_and_anonymous_access(self):
        self.assertEqual(Team.objects.get(pk='office').lead_id, 'lead')
        self.assertEqual(Client().get('/api/state').status_code, 401)
        data = self.client.get('/api/state').json()
        self.assertNotIn('password', json.dumps(data))
        self.assertEqual(self.client.get('/api/backup').status_code, 403)
        self.assertEqual(self.client.get('/api/qr').status_code, 403)
        self.assertEqual(self.post('manualPenalty', dict(userId='worker', minutes=60, reason='Yetkisiz')).status_code, 403)

    def test_csrf_real_login_and_logout(self):
        client = Client(enforce_csrf_checks=True); client.get('/')
        self.assertEqual(client.post('/api/login', '{}', content_type='application/json', HTTP_X_MESAI_REQUEST='1').status_code, 403)
        token = client.cookies['csrftoken'].value
        r = client.post('/api/login', json.dumps(dict(username='worker', password=PASSWORD)), content_type='application/json', HTTP_X_MESAI_REQUEST='1', HTTP_X_CSRFTOKEN=token)
        self.assertEqual(r.status_code, 200)
        self.assertNotEqual(token, client.cookies['csrftoken'].value)
        self.assertEqual(client.get('/api/state').status_code, 200)
        self.assertTrue(client.cookies['sessionid']['httponly'])

    def test_password_change_invalidates_other_sessions(self):
        other = Client(); other.force_login(Account.objects.get(pk='worker'))
        r = self.post('password', dict(current=PASSWORD, password='Updated-strong-secret-2026'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(other.get('/api/state').status_code, 401)
        self.assertEqual(self.client.get('/api/state').status_code, 401)

    def test_login_rate_limit(self):
        client = Client()
        for _ in range(8): self.assertEqual(client.post('/api/login', json.dumps(dict(username='worker', password='wrong-password')), content_type='application/json', HTTP_X_MESAI_REQUEST='1').status_code, 401)
        self.assertEqual(client.post('/api/login', json.dumps(dict(username='worker', password=PASSWORD)), content_type='application/json', HTTP_X_MESAI_REQUEST='1').status_code, 429)

    @patch('tracking.domain.now_ms', return_value=NOW)
    def test_schedule_api_and_double_decision(self, _):
        r = self.post('shift', dict(date='2026-11-02', start=525, end=750, kind='normal')); self.assertEqual(r.status_code, 200); ident = r.json()['id']
        self.assertEqual(Shift.objects.count(), 0)
        self.client.force_login(Account.objects.get(pk='admin'))
        self.assertEqual(self.post('decision', dict(id=ident, approve=True, reason='Uygun')).status_code, 200)
        self.assertEqual(Shift.objects.count(), 1)
        self.assertEqual(self.post('decision', dict(id=ident, approve=True, reason='Tekrar')).status_code, 409)

    def test_private_photo_real_decode(self):
        result = self.post('special', dict(reason='Fotoğraflı özel durum')); self.assertEqual(result.status_code, 200); ident = result.json()['caseId']
        out = io.BytesIO(); Image.new('RGB', (128, 64), 'blue').save(out, format='PNG'); raw = out.getvalue()
        payload = dict(caseId=ident, mime='image/png', data=base64.b64encode(raw).decode())
        r = self.client.post('/api/photo', json.dumps(payload), content_type='application/json', HTTP_X_MESAI_REQUEST='1'); self.assertEqual(r.status_code, 200); photo_id = r.json()['photoId']
        self.assertEqual(Photo.objects.count(), 1)
        self.assertEqual(Client().get('/api/photo?id='+photo_id).status_code, 401)
        other = Client(); other.force_login(Account.objects.get(pk='other')); self.assertEqual(other.get('/api/photo?id='+photo_id).status_code, 404)
        rep = Client(); rep.force_login(Account.objects.get(pk='representative')); photo = rep.get('/api/photo?id='+photo_id)
        self.assertEqual(photo.status_code, 200); converted = b''.join(photo.streaming_content); self.assertEqual(Image.open(io.BytesIO(converted)).format, 'JPEG')
        self.assertNotIn('file', rep.get('/api/state').json()['cases'][0]['photos'][0])
        payload['data'] = base64.b64encode(b'<svg onload="alert(1)"></svg>').decode()
        self.assertEqual(self.client.post('/api/photo', json.dumps(payload), content_type='application/json', HTTP_X_MESAI_REQUEST='1').status_code, 400)
