"""Release tests must use an isolated PostgreSQL database."""
import os
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(PROJECT_ROOT))
os.environ.setdefault('DJANGO_SETTINGS_MODULE','config.settings')
import django
django.setup()
from django.db import connection

if connection.vendor != 'postgresql' or connection.settings_dict['NAME'] != 'mesai_checks' or connection.settings_dict['HOST'] != 'test-db':
    raise SystemExit('Yayın kontrolü yalnız ayrı test veritabanında çalışır.')
for args in [
    ['check','--fail-level','ERROR'],
    ['makemigrations','--check','--dry-run'],
    ['test','tracking.tests','--noinput'],
]:
    subprocess.run([sys.executable,'manage.py',*args],check=True,cwd=PROJECT_ROOT)
