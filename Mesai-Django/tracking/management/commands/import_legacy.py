import hashlib
import io
import json
from pathlib import Path
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from tracking.importing import normalize_backup
from tracking.repository import locked_state, save_state
from tracking import domain as d
from tracking.models import Team, Holiday
from tracking.views import normalized_photo
import base64

class Command(BaseCommand):
    help = 'Eski Node/Sites JSON yedeğini boş Django veritabanına aktarır. Var olan kayıtların üzerine yazmaz.'
    def add_arguments(self, parser):
        parser.add_argument('backup')
        parser.add_argument('--dry-run', action='store_true')
        parser.add_argument('--photos-dir', type=Path)

    def handle(self, *args, **o):
        try:
            path = Path(o['backup'])
            if path.stat().st_size > 100_000_000: raise ValueError('Yedek çok büyük.')
            source = normalize_backup(json.loads(path.read_text(encoding='utf-8-sig')))
        except (OSError, ValueError, TypeError, KeyError) as exc: raise CommandError('Yedek doğrulanamadı: '+str(exc)) from exc
        archive_only = source.get('archiveOnly', False)
        count = len(source['legacy'].get('extras', [])) if archive_only else len(source['users'])
        self.stdout.write(f'Doğrulandı: {count} '+('eski ceza çalışma aralığı' if archive_only else 'kullanıcı')+'.')
        if o['dry_run']: return
        created_files = []
        try:
            with locked_state() as (site, existing):
                digest = hashlib.sha256(path.read_bytes()).hexdigest()
                if existing.get('importDigest') == digest:
                    self.stdout.write('Bu yedek daha önce aktarılmış. Tekrar eklenmedi.'); return
                if archive_only:
                    existing['legacy'] = source['legacy']; existing['importDigest'] = digest; save_state(site, existing)
                else:
                    if existing['users'] or existing['shifts'] or existing['requests'] or existing['cases']: raise CommandError('Veritabanı boş değil. Aktarım yalnızca boş kurulumda yapılır; üzerine yazılmaz.')
                    missing = 0
                    root = o['photos_dir'].resolve() if o['photos_dir'] else None
                    for c in source['cases']:
                        for p in c['photos']:
                            candidates = [root / p['key'], root / Path(p['key']).name, root / (Path(p['key']).name+'.jpg'), root / (p['id']+'.jpg')] if root else []
                            file = next((f for f in candidates if f.is_file() and f.resolve().is_relative_to(root)), None)
                            if file:
                                raw = normalized_photo({'mime': p['mime'], 'data': base64.b64encode(file.read_bytes()).decode()})
                                name = default_storage.save('case-photos/'+d.uid()+'.jpg', ContentFile(raw)); created_files.append(name); p.update(file=name, mime='image/jpeg', size=len(raw))
                            else: missing += 1
                    # Empty installations contain default teams/holidays; replace these with the archive exactly.
                    Holiday.objects.exclude(pk__in=[h['id'] for h in source['holidays']]).delete()
                    Team.objects.exclude(pk__in=[t['id'] for t in source['teams']]).delete()
                    source['importDigest'] = digest; save_state(site, source)
                    if missing: self.stdout.write(self.style.WARNING(f'{missing} fotoğrafın yalnızca kaydı aktarıldı; dosyası bulunamadı. Fotoğraf asıllarını ayrıca eski depodan almalısın.'))
        except Exception:
            for name in created_files: default_storage.delete(name)
            raise
        self.stdout.write(self.style.SUCCESS('Aktarım tamamlandı. Eski oturumlar taşınmadı; kullanıcılar yeniden giriş yapmalı.'))
