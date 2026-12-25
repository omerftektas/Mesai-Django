import hashlib
import json
import re
import tarfile
import tempfile
from pathlib import Path
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError
from django.conf import settings

class Command(BaseCommand):
    help = 'Tam yedeği yalnızca boş Django kurulumuna geri yükler. Dolu veritabanını silmez.'
    def add_arguments(self, parser): parser.add_argument('archive', type=Path)
    def handle(self, *args, **o):
        try:
            if o['archive'].stat().st_size > 20_000_000_000: raise CommandError('Yedek arşivi çok büyük.')
            with tarfile.open(o['archive'], 'r:gz') as archive, tempfile.TemporaryDirectory(prefix='mesai-restore-', dir=settings.DATA_DIR) as temporary:
                root = Path(temporary); total = 0; seen = set(); members = []
                for member in archive:
                    if not member.isfile() or member.name in seen or not (member.name in ['state.json', 'manifest.json'] or re.fullmatch(r'photos/[a-zA-Z0-9_.-]{1,128}\.jpg', member.name)): raise CommandError('Yedek arşivinde geçersiz dosya var.')
                    seen.add(member.name); total += member.size; members.append(member)
                    if total > 20_000_000_000 or len(members) > 50000: raise CommandError('Yedek boyutu sınırı aşıldı.')
                    if member.name == 'manifest.json' and member.size > 1_000_000: raise CommandError('Yedek doğrulama bilgisi çok büyük.')
                    if member.name == 'state.json' and member.size > 100_000_000: raise CommandError('Kayıt yedeği çok büyük.')
                    if member.name.startswith('photos/') and member.size > 1_500_000: raise CommandError('Fotoğraf çok büyük.')
                if 'state.json' not in seen: raise CommandError('Kayıt yedeği bulunamadı.')
                manifest=json.load(archive.extractfile('manifest.json')) if 'manifest.json' in seen else {}
                if not isinstance(manifest,dict): raise CommandError('Yedek doğrulama bilgisi geçersiz.')
                hashes=manifest.get('sha256', {})
                if not isinstance(hashes,dict) or any(not isinstance(name,str) or not isinstance(digest,str) or not re.fullmatch(r'[a-f0-9]{64}',digest) for name,digest in hashes.items()): raise CommandError('Yedek doğrulama bilgisi geçersiz.')
                if hashes and set(hashes)!=seen-{'manifest.json'}: raise CommandError('Yedek bütünlük listesi eksik.')
                for name, expected in hashes.items():
                    if hashlib.sha256(archive.extractfile(name).read()).hexdigest()!=expected: raise CommandError('Yedek bütünlüğü bozulmuş.')
                for member in members:
                    target = root / member.name; target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(archive.extractfile(member).read())
                call_command('import_legacy', str(root / 'state.json'), photos_dir=root / 'photos', stdout=self.stdout)
        except (OSError, tarfile.TarError, ValueError, UnicodeError) as exc: raise CommandError('Yedek okunamadı.') from exc
