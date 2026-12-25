import base64
import copy
import hashlib
import json
import re
from django.contrib.auth.hashers import identify_hasher
from . import domain as d

def legacy_password(value):
    if isinstance(value, str):
        try: identify_hasher(value)
        except ValueError as exc: raise ValueError('Desteklenmeyen şifre özeti.') from exc
        return value
    if not isinstance(value, dict) or not isinstance(value.get('salt'), str) or not re.fullmatch(r'[0-9a-f]{64}', str(value.get('hash', ''))): raise ValueError('Eski şifre özeti geçersiz.')
    salt = value['salt']
    if not salt or '$' in salt or len(salt) > 128: raise ValueError('Eski şifre tuzu geçersiz.')
    return 'pbkdf2_sha256$100000$'+salt+'$'+base64.b64encode(bytes.fromhex(value['hash'])).decode()

def normalize_backup(raw):
    if not isinstance(raw, dict): raise ValueError('JSON yedeği nesne olmalı.')
    if raw.get('version') == 1:
        if not all(isinstance(raw.get(k), list) for k in ['employees', 'normals', 'extras', 'penalties']): raise ValueError('Eski program yedeği geçersiz.')
        return {'archiveOnly': True, 'legacy': copy.deepcopy(raw)}
    if raw.get('version') != 2: raise ValueError('Desteklenmeyen yedek sürümü.')
    s = d.upgrade(copy.deepcopy(raw)); s.pop('sessions', None); s.pop('attempts', None)
    for key in d.COLLECTIONS:
        if not isinstance(s.get(key), list) or len(s[key]) > 100000: raise ValueError('Kayıt dizisi geçersiz: '+key)
        if key == 'holidays':
            for h in s[key]: h.setdefault('id', 'holiday-'+hashlib.sha256(json.dumps(h, sort_keys=True).encode()).hexdigest()[:32])
        ids = [x.get('id') for x in s[key] if isinstance(x, dict)]
        if len(ids) != len(s[key]) or len(ids) != len(set(ids)) or any(not isinstance(x, str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', x) for x in ids): raise ValueError('Tekrarlı veya geçersiz kayıt kimliği: '+key)
    users = {p['id'] for p in s['users']}; teams = {p['id'] for p in s['teams']}; shifts = {p['id'] for p in s['shifts']}; requests = {p['id'] for p in s['requests']}
    names = set()
    for u in s['users']:
        username = str(u.get('username', '')).lower()
        if not re.fullmatch(r'[a-zA-Z0-9_.-]{2,40}', username) or username in names: raise ValueError('Kullanıcı adı geçersiz veya tekrarlı.')
        names.add(username); u['username'] = username
        if u.get('role') not in ['admin', 'employee', 'kiosk'] or u.get('kind') not in ['part', 'iskur'] or not isinstance(u.get('name'), str) or not 1 <= len(u['name']) <= 80: raise ValueError('Kullanıcı alanları geçersiz.')
        if u.get('teamId') is not None and u['teamId'] not in teams: raise ValueError('Kullanıcının ekibi bulunamadı.')
        u['password'] = legacy_password(u.get('password')); u.setdefault('active', True); u.setdefault('mustChange', False)
    for key in ['shifts', 'attendance', 'requests', 'penalties']:
        for x in s[key]:
            if x.get('userId') not in users: raise ValueError('Kullanıcı referansı yok: '+key)
    for t in s['teams']:
        if not isinstance(t.get('name'), str) or len(t['name']) > 80 or not d.integer(t.get('min'), 0, 100) or not d.integer(t.get('max'), 1, 100) or t['min'] > t['max']: raise ValueError('Ekip sınırları geçersiz.')
        if t.get('leadId') and (t['leadId'] not in users or d.user(s,t['leadId'])['role']!='employee'): raise ValueError('Ekip başı aktif çalışan hesabı olmalı.')
    for x in s['shifts']:
        if x.get('teamId') not in teams or not d.valid_date(x.get('date')) or not d.integer(x.get('start'), 0, 1439) or not d.integer(x.get('end'), 1, 1440) or x['end'] <= x['start'] or x.get('kind') not in ['normal', 'penalty','makeup'] or x.get('status') not in ['approved', 'cancelled']: raise ValueError('Mesai kaydı geçersiz.')
    seen_shifts = set()
    for a in s['attendance']:
        if a.get('shiftId') not in shifts or a['shiftId'] in seen_shifts or not d.valid_date(a.get('date')) or not isinstance(a.get('enter'), (int, float)): raise ValueError('Giriş kaydı veya mesai referansı geçersiz.')
        seen_shifts.add(a['shiftId'])
        if a.get('exit') is not None and (not isinstance(a['exit'], (int, float)) or a['exit'] < a['enter']): raise ValueError('Çıkış saati geçersiz.')
    for p in s['penalties']:
        if type(p.get('minutes')) is not int or abs(p['minutes']) > 600000 or p.get('requestId') and p['requestId'] not in requests: raise ValueError('Ceza veya talep referansı geçersiz.')
    photo_ids = set()
    for c in s['cases']:
        if c.get('authorId') not in users or c.get('teamId') is not None and c['teamId'] not in teams or not d.valid_date(c.get('date')) or c.get('stage') not in ['admin', 'representative'] or c.get('kind') not in ['daily', 'external', 'special'] or not isinstance(c.get('photos'), list) or len(c['photos']) > 5 or not isinstance(c.get('history'), list): raise ValueError('Konu kaydı geçersiz.')
        for p in c['photos']:
            if not re.fullmatch(r'[a-zA-Z0-9_.-]{1,128}', str(p.get('id', ''))) or p['id'] in photo_ids or p.get('userId') not in users or p.get('mime') not in ['image/jpeg', 'image/png', 'image/webp'] or not isinstance(p.get('uploadedAt'), (int, float)) or not d.integer(p.get('size'), 0, 1500000): raise ValueError('Fotoğraf kaydı geçersiz.')
            photo_ids.add(p['id']); p.pop('file', None)
            key = p.get('key', '')
            if not isinstance(key, str) or len(key) > 256 or not re.fullmatch(r'[a-zA-Z0-9_./-]+', key) or '..' in key or key.startswith('/'): raise ValueError('Fotoğraf anahtarı geçersiz.')
    for a in s['audit']:
        if a.get('actor') and a['actor'] not in users: raise ValueError('İşlem geçmişi kullanıcı referansı eksik.')
    if s['governance'].get('representativeId') and (s['governance']['representativeId'] not in users or d.user(s,s['governance']['representativeId'])['role']!='employee'): raise ValueError('Temsilci çalışan hesabı olmalı.')
    r = s.get('rules', {})
    for key, low, high in [('step', 15, 225), ('changeLimit', 0, 20), ('lateLimit', 0, 20), ('grace', 1, 60), ('penalty', 15, 600), ('deadlineDay', 0, 6)]:
        if not d.integer(r.get(key), low, high): raise ValueError('Kural geçersiz: '+key)
    if r['step'] not in [15, 45, 75, 225] or r.get('periods') != [[525, 750], [810, 1035]] or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', str(r.get('deadlineTime', ''))): raise ValueError('Çalışma saatleri veya seçim saati geçersiz.')
    for h in s['holidays']:
        if not d.valid_date(h.get('date')) or not d.integer(h.get('start'), 0, 1439) or not d.integer(h.get('end'), 1, 1440) or h['end'] <= h['start']: raise ValueError('Tatil kaydı geçersiz.')
    s.setdefault('qrSecret', d.uid()+d.uid())
    return s
