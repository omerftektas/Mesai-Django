import hashlib
import io
import json
import os
import tarfile
from pathlib import Path
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from tracking.repository import locked_state
from tracking.models import Photo

class Command(BaseCommand):
    help = 'Tutarlı kayıt JSONunu ve erişilebilen özel fotoğrafları tek .tar.gz yedeğinde toplar.'
    def add_arguments(self, parser): parser.add_argument('--output', required=True, type=Path)
    def handle(self, *args, **o):
        target = o['output'].resolve(); target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists(): raise CommandError('Bu yedek dosyası zaten var; farklı bir ad kullan.')
        tmp = target.with_name(target.name+'.partial')
        missing = []; checksums = {}
        try:
            with locked_state() as (_, state):
                records = list(Photo.objects.all())
                with tmp.open('xb') as stream:
                    try: os.chmod(tmp, 0o600)
                    except OSError: pass
                    with tarfile.open(fileobj=stream, mode='w:gz') as archive:
                        body = json.dumps(state, ensure_ascii=False).encode(); checksums['state.json']=hashlib.sha256(body).hexdigest(); info = tarfile.TarInfo('state.json'); info.size = len(body); archive.addfile(info, io.BytesIO(body))
                        for p in records:
                            if not p.image or not default_storage.exists(p.image.name): missing.append(p.id); continue
                            with default_storage.open(p.image.name, 'rb') as photo: data = photo.read()
                            checksums['photos/'+p.id+'.jpg']=hashlib.sha256(data).hexdigest(); info = tarfile.TarInfo('photos/'+p.id+'.jpg'); info.size = len(data); archive.addfile(info, io.BytesIO(data))
                        manifest = json.dumps({'format': 'mesai-django-1', 'missingPhotoIds': missing, 'sha256': checksums}).encode(); info = tarfile.TarInfo('manifest.json'); info.size = len(manifest); archive.addfile(info, io.BytesIO(manifest))
            tmp.replace(target)
        except Exception:
            if tmp.exists(): tmp.unlink()
            raise
        self.stdout.write(self.style.SUCCESS(str(target)))
        if missing: self.stderr.write(self.style.WARNING(f'{len(missing)} fotoğraf dosyası eski kayıtta eksik; yedekte yalnızca kaydı var.'))
