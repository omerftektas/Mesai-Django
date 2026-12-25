"""Restore a backup into a temporary, isolated SQLite database and validate records."""
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

class Command(BaseCommand):
    help = 'Yedeği geçici veritabanına geri yükleyerek doğrular; canlı kayıtlara dokunmaz.'
    def add_arguments(self, parser): parser.add_argument('archive', type=Path)
    def handle(self, *args, **options):
        archive = options['archive'].resolve()
        try:
            with tarfile.open(archive) as tar:
                member=tar.getmember('state.json')
                if not member.isfile() or member.size>100_000_000: raise CommandError('Kayıt yedeği geçersiz.')
                original = json.load(tar.extractfile(member))
                photo_names={name for name in tar.getnames() if name.startswith('photos/')}
            with tempfile.TemporaryDirectory(prefix='mesai-verify-') as folder:
                env = os.environ.copy()
                env.update(DJANGO_ENV='development', DJANGO_DEBUG='0', DATA_DIR=folder, DATABASE_URL='', DJANGO_ALLOWED_HOSTS='localhost')
                for command in [['migrate','--noinput'], ['restore_backup',str(archive)], ['backup_data','--output',str(Path(folder)/'roundtrip.tar.gz')]]:
                    result = subprocess.run([sys.executable, str(settings.BASE_DIR/'manage.py'), *command],env=env,cwd=settings.BASE_DIR,capture_output=True,text=True)
                    if result.returncode: raise CommandError('Deneme geri yüklemesi başarısız. Canlı veriler değiştirilmedi.')
                with tarfile.open(Path(folder)/'roundtrip.tar.gz') as tar:
                    restored = json.load(tar.extractfile('state.json'))
                    if photo_names!={name for name in tar.getnames() if name.startswith('photos/')}: raise CommandError('Fotoğraf dosyaları eksik geri yüklendi.')
                    for key in ['users','teams','shifts','attendance','requests','penalties','cases','holidays','notifications','audit']:
                        before = sorted(original.get(key,[]),key=lambda r:r['id'])
                        after = sorted(restored.get(key,[]),key=lambda r:r['id'])
                        if key=='cases':
                            for case in before+after:
                                for photo in case.get('photos',[]):
                                    for field in ['file','mime','size']: photo.pop(field,None)
                        if before != after: raise CommandError('Geri yükleme karşılaştırması başarısız: '+key)
                    ignored={'revision','importDigest','sessions','attempts',*['users','teams','shifts','attendance','requests','penalties','cases','holidays','notifications','audit']}
                    original_config={k:v for k,v in original.items() if k not in ignored}
                    restored_config={k:v for k,v in restored.items() if k not in ignored}
                    if original_config!=restored_config: raise CommandError('Kurallar veya sistem ayarları geri yüklenemedi.')
                self.stdout.write('Yedek ayrı veritabanına geri yüklendi; tüm kayıtlar doğrulandı.')
        except (OSError,tarfile.TarError,KeyError,ValueError) as exc:
            raise CommandError('Yedek doğrulanamadı.') from exc
