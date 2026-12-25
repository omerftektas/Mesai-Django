import getpass
import re
from django.core.management.base import BaseCommand, CommandError
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state, save_state

class Command(BaseCommand):
    help = 'İlk ana yönetici hesabını etkileşimli oluşturur. Şifre kaynağa veya komut satırına yazılmaz.'

    def handle(self, *args, **options):
        if Account.objects.filter(role='admin').exists():
            self.stdout.write('Ana yönetici hesabı zaten var. Hesap oluşturulmadı.')
            return
        name = input('Ana yönetici adı [Osman Şimşek]: ').strip() or 'Osman Şimşek'
        username = input('Kullanıcı adı: ').strip().lower()
        if not re.fullmatch(r'[a-zA-Z0-9_.-]{2,40}', username) or not name or len(name) > 80: raise CommandError('Geçerli ad ve kullanıcı adı gerekli.')
        pw = getpass.getpass('Şifre: ')
        if pw != getpass.getpass('Şifreyi tekrar gir: '): raise CommandError('Şifreler uyuşmuyor.')
        try: encoded = d.encoded_password(pw, {'name': name, 'username': username})
        except d.DomainError as exc: raise CommandError(str(exc)) from exc
        with locked_state() as (site, state):
            if any(p['role'] == 'admin' for p in state['users']): raise CommandError('Başka bir yönetici hesabı oluşturulmuş.')
            if any(p['username'] == username for p in state['users']): raise CommandError('Kullanıcı adı kullanılıyor.')
            u = {'id': d.uid(), 'name': name, 'username': username, 'password': encoded, 'role': 'admin', 'kind': 'part', 'teamId': 'office', 'active': True, 'mustChange': False}
            state['users'].append(u); d.audit(state, u, 'setup', {}); save_state(site, state)
        self.stdout.write(self.style.SUCCESS('Ana yönetici oluşturuldu. Uygulamaya kullanıcı adı ve şifrenle giriş yapabilirsin.'))
