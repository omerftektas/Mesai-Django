from django.core.management.base import BaseCommand
from tracking.models import Account
from tracking.repository import locked_state, save_state
from tracking import domain as d

class Command(BaseCommand):
    help = 'Demo şifresi kullanan hesaplara ilk girişte şifre değişimi zorunluluğu koyar.'
    def handle(self, *args, **options):
        weak = [str(u.pk) for u in Account.objects.filter(is_active=True).exclude(role='kiosk') if u.check_password('1234')]
        with locked_state() as (site,state):
            for u in state['users']:
                if u['id'] in weak: u['mustChange']=True
            if weak: save_state(site,state)
        self.stdout.write(f'{len(weak)} hesap ilk girişte şifresini değiştirecek. Mevcut şifreler silinmedi.')
