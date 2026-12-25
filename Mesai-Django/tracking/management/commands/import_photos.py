import base64
from pathlib import Path
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management.base import BaseCommand, CommandError
from tracking import domain as d
from tracking.models import Photo
from tracking.repository import locked_state, save_state
from tracking.views import normalized_photo

class Command(BaseCommand):
    help = 'Daha önce yalnızca metadata olarak aktarılmış fotoğrafların dosyalarını tamamlar.'
    def add_arguments(self, parser): parser.add_argument('directory', type=Path)
    def handle(self, *args, **options):
        root = options['directory'].resolve()
        if not root.is_dir(): raise CommandError('Fotoğraf klasörü bulunamadı.')
        created, count, missing = [], 0, 0
        try:
            with locked_state() as (site, state):
                for c in state['cases']:
                    for p in c['photos']:
                        record = Photo.objects.get(pk=p['id'])
                        if record.image and default_storage.exists(record.image.name): continue
                        key = p.get('key', '')
                        candidates = [root / (p['id']+'.jpg'), root / key, root / Path(key).name, root / (Path(key).name+'.jpg')]
                        src = next((f for f in candidates if f.is_file() and f.resolve().is_relative_to(root)), None)
                        if not src: missing += 1; continue
                        if src.stat().st_size > 1500000: raise CommandError('Fotoğraf 1,5 MB sınırını aşıyor: '+src.name)
                        raw = normalized_photo({'mime': p['mime'], 'data': base64.b64encode(src.read_bytes()).decode()})
                        name = default_storage.save('case-photos/'+d.uid()+'.jpg', ContentFile(raw)); created.append(name); p.update(file=name, mime='image/jpeg', size=len(raw)); count += 1
                if count: save_state(site, state)
        except Exception:
            for name in created: default_storage.delete(name)
            raise
        self.stdout.write(f'{count} fotoğraf dosyası eklendi; {missing} dosya eksik.')
