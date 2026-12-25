from django.core.management.base import BaseCommand
from tracking.operations import report_issue
class Command(BaseCommand):
    help='Düzeltilen uygulama hatasının açık uyarısını kapatır.'
    def handle(self,*args,**options):
        report_issue('application','Uygulama hatası giderildi','Teknik kontrol tamamlandı.',recovered=True)
        self.stdout.write('Açık uygulama uyarısı kapatıldı.')
