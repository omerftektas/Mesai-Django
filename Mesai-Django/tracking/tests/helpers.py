from datetime import datetime
from django.contrib.auth.hashers import make_password
from tracking import domain as d
from tracking.repository import locked_state, save_state

PASSWORD = 'Only-for-tests-strong-2026'
FAST_HASHERS = ['django.contrib.auth.hashers.MD5PasswordHasher', 'django.contrib.auth.hashers.PBKDF2PasswordHasher']
NOW = int(datetime(2026, 10, 30, 10, 0, tzinfo=d.TZ).timestamp()*1000)

def at(day, time): return d.parse_time(day+'T'+time+':00+03:00')

def seeded():
    s = d.initial({'version': 1, 'employees': [], 'normals': [], 'extras': [], 'penalties': []})
    s['users'] = [{'id': ident, 'name': name, 'username': ident, 'role': role, 'teamId': team, 'kind': 'part', 'active': True, 'mustChange': False, 'password': make_password(PASSWORD)} for ident, name, role, team in [('admin', 'Osman Şimşek', 'admin', 'office'), ('representative', 'Temsilci', 'employee', 'office'), ('lead', 'Ekip Başı', 'employee', 'office'), ('worker', 'Çalışan', 'employee', 'office'), ('other', 'Başka Ekip', 'employee', 'technical')]]
    s['rules']['requireCompleteWeek']=False; s['rules']['weeklyPlanRequired']=False; s['rules']['partPenalty']=60
    s['governance']['representativeId'] = 'representative'; s['teams'][0]['leadId'] = 'lead'
    return s

def seed_database():
    with locked_state() as (site, _):
        s = seeded(); save_state(site, s)
    return s
