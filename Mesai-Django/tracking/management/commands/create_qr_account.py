import getpass
from django.core.management.base import BaseCommand,CommandError
from tracking import domain as d
from tracking.repository import locked_state,save_state

class Command(BaseCommand):
    help='Yalnızca QR ekranını açabilen qr hesabını oluşturur. Mevcut hesabın şifresini değiştirmez.'
    def add_arguments(self,parser):parser.add_argument('--password-stdin',action='store_true',help='Otomatik kurulumda şifreyi standart girdiden al.')
    def handle(self,*args,**options):
        password=input().rstrip('\r\n') if options['password_stdin'] else getpass.getpass('QR hesabının şifresi: ')
        try:hashed=d.encoded_password(password)
        except d.DomainError as exc:raise CommandError(str(exc)) from exc
        with locked_state() as(site,s):
            existing=next((u for u in s['users'] if u['username']=='qr'),None)
            if existing:
                if existing['role']!='kiosk':raise CommandError('qr kullanıcı adı başka bir hesapta kullanılıyor; üzerine yazılmadı.')
                self.stdout.write('QR hesabı zaten var; şifresi ve kayıtlar korundu.');return
            u=dict(id=d.uid(),username='qr',name='İş Yeri QR Ekranı',role='kiosk',kind='part',teamId=None,active=True,mustChange=False,password=hashed)
            s['users'].append(u);d.audit(s,u,'kiosk.create',{});save_state(site,s)
        self.stdout.write(self.style.SUCCESS('qr hesabı oluşturuldu. Yalnız QR ekranına erişebilir.'))
