"""Run locally on the chosen server, once, before docker compose up."""
import os
import re
import secrets
from pathlib import Path

target = Path(__file__).resolve().parent.parent / '.env'
if target.exists():
    raise SystemExit('.env zaten var. Mevcut anahtar ve veritabanı şifresi değiştirilmedi.')
domain = input('Alan adı (örnek mesai.kurumunuz.com, https yazmadan): ').strip().lower()
if not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}', domain):
    raise SystemExit('Geçerli bir alan adı gir.')
with target.open('x', encoding='utf-8') as file:
    file.write(f'DOMAIN={domain}\nDJANGO_SECRET_KEY={secrets.token_urlsafe(64)}\nDB_PASSWORD={secrets.token_hex(32)}\n')
os.chmod(target, 0o600)
print('.env hazırlandı. Gizli değerler ekrana yazılmadı.')
