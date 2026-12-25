"""Run every five minutes on a separate computer; email only on status changes."""
import argparse,json,os,smtplib,urllib.request
from pathlib import Path
from email.message import EmailMessage
parser=argparse.ArgumentParser();parser.add_argument('--url',required=True);parser.add_argument('--state',type=Path,required=True);args=parser.parse_args()
if not args.url.startswith('https://'): parser.error('HTTPS gerekli')
try:
    with urllib.request.urlopen(args.url.rstrip('/')+'/health/',timeout=20) as response: healthy=response.status==200 and json.load(response).get('status')=='ok'
except Exception: healthy=False
try: previous=json.loads(args.state.read_text())['healthy']
except (OSError,ValueError,KeyError): previous=True
if healthy!=previous:
    title='Mesai sitesi yeniden açıldı' if healthy else 'Mesai sitesine ulaşılamıyor'
    if os.getenv('MONITOR_EMAIL_TO'):
        mail=EmailMessage();mail['Subject']=title;mail['From']=os.environ['SMTP_FROM'];mail['To']=os.environ['MONITOR_EMAIL_TO'];mail.set_content(title)
        with smtplib.SMTP_SSL(os.environ['SMTP_HOST'],int(os.getenv('SMTP_PORT','465')),timeout=20) as smtp:
            if os.getenv('SMTP_USER'): smtp.login(os.environ['SMTP_USER'],os.environ['SMTP_PASSWORD'])
            smtp.send_message(mail)
    print(title)
    args.state.parent.mkdir(parents=True,exist_ok=True);args.state.write_text(json.dumps({'healthy':healthy}))
