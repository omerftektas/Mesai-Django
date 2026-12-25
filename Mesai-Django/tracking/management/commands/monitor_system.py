import json
import os
import smtplib
import time
import urllib.request
from email.message import EmailMessage
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from tracking.operations import report_issue

class Command(BaseCommand):
    help = 'HTTPS erişimi ve doğrulanmış son yedeği kontrol eder; durum değişince bildirim verir.'
    def add_arguments(self,parser):
        parser.add_argument('--url',required=True)
        parser.add_argument('--backup-marker',type=Path,required=True)
        parser.add_argument('--status-file',type=Path,required=True)
    def handle(self,*args,**o):
        if not o['url'].startswith('https://'): raise CommandError('HTTPS adresi gerekli.')
        problems=[]
        try:
            with urllib.request.urlopen(o['url'].rstrip('/')+'/health/',timeout=15) as response:
                if response.status != 200 or json.load(response).get('status')!='ok': problems.append('Site sağlık kontrolü başarısız.')
        except Exception: problems.append('Siteye HTTPS üzerinden ulaşılamıyor.')
        try:
            if time.time()-o['backup_marker'].stat().st_mtime>30*3600: problems.append('Doğrulanmış yedek 30 saatten eski.')
        except OSError: problems.append('Doğrulanmış yedek bulunamadı.')
        signature=' | '.join(problems)
        try: previous=json.loads(o['status_file'].read_text()).get('problem','')
        except (OSError,ValueError): previous=''
        if signature!=previous:
            title='Sistem kontrolü: sorun var' if problems else 'Sistem kontrolü: normale döndü'
            persisted=report_issue('monitor',title,signature or 'Site ve yedekleme kontrolleri başarılı.',recovered=not problems)
            # Optional external notification remains configurable; no credentials in source.
            if os.getenv('MONITOR_EMAIL_TO'):
                message=EmailMessage();message['Subject']=title;message['From']=os.environ['SMTP_FROM'];message['To']=os.environ['MONITOR_EMAIL_TO'];message.set_content(signature or 'Kontroller başarılı.')
                with smtplib.SMTP_SSL(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','465')),timeout=15) as smtp:
                    if os.getenv('SMTP_USER'): smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
                    smtp.send_message(message)
            if not persisted: raise CommandError('Yönetici bildirimi kaydedilemedi; sonraki kontrolde yeniden denenecek.')
            o['status_file'].parent.mkdir(parents=True,exist_ok=True)
            o['status_file'].write_text(json.dumps({'problem':signature,'at':int(time.time())}))
        self.stdout.write(signature or 'Site ve yedek kontrolü başarılı.')
