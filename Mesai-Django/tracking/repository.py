"""ORM persistence. SiteState is a transaction lock/configuration row, not a record dump.

Core records live in separate tables with foreign keys and searchable fields.
JSON metadata retains legacy fields and the stable browser API representation.
"""
import copy
import json
from contextlib import contextmanager
from datetime import datetime, timezone as dt_timezone
from django.conf import settings
from django.db import transaction, connection
from . import domain as d
from .models import Account, Team, SiteState, Shift, Attendance, WorkRequest, Penalty, Case, Photo, Holiday, Notification, AuditEvent, Snapshot

TABLES = {'teams': Team, 'shifts': Shift, 'attendance': Attendance, 'requests': WorkRequest, 'penalties': Penalty, 'cases': Case, 'holidays': Holiday, 'notifications': Notification, 'audit': AuditEvent}

def from_ms(value): return datetime.fromtimestamp(value / 1000, dt_timezone.utc) if value is not None else None
def to_ms(value): return int(value.timestamp() * 1000)

def account_data(p):
    return {'id': str(p.pk), 'name': p.display_name, 'username': p.username, 'password': p.password, 'role': p.role, 'kind': p.employment_type, 'teamId': p.team_id, 'active': p.is_active, 'mustChange': p.must_change_password}

def ensure_site():
    site = SiteState.objects.filter(pk=1).first()
    if site is not None: return site
    seed = settings.BASE_DIR / 'seed' / 'legacy.json'
    initial = d.initial(json.loads(seed.read_text(encoding='utf-8-sig')) if seed.exists() else None)
    config = {k: v for k, v in initial.items() if k not in d.COLLECTIONS + ['revision', 'sessions', 'attempts']}
    site, created = SiteState.objects.get_or_create(pk=1, defaults={'data': config})
    if created:
        for t in initial['teams']: Team.objects.create(id=t['id'], name=t['name'], min_staff=t['min'], max_staff=t['max'], data=t)
        for h in initial['holidays']: Holiday.objects.create(id=h['id'], work_date=h['date'], data=h)
    return site

def load_state(site, recent_audit=False):
    state = copy.deepcopy(site.data)
    state.update(version=2, revision=site.revision, users=[account_data(p) for p in Account.objects.order_by('date_joined', 'id')])
    for key, model in TABLES.items():
        records = model.objects.order_by('-at', '-id')[:300] if key == 'audit' and recent_audit else model.objects.order_by('id')
        state[key] = list(records.values_list('data', flat=True))
    for key, field in [('requests', 'createdAt'), ('cases', 'createdAt'), ('audit', 'at'), ('notifications', 'at'), ('penalties', 'at'), ('attendance', 'enter')]: state[key].sort(key=lambda x: (x.get(field, 0), x['id']))
    return d.upgrade(state)

@contextmanager
def locked_state():
    with transaction.atomic():
        ensure_site()
        site = SiteState.objects.select_for_update().get(pk=1)
        yield site, load_state(site)

@contextmanager
def read_state():
    """One consistent PostgreSQL snapshot, without blocking managers or other readers."""
    ensure_site()
    outer = not connection.in_atomic_block
    with transaction.atomic():
        if outer and connection.vendor == 'postgresql':
            with connection.cursor() as cursor: cursor.execute('SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY')
        site = SiteState.objects.get(pk=1)
        yield site, load_state(site, recent_audit=True)

def fields_for(key, x):
    if key == 'teams': return dict(name=x['name'], min_staff=x['min'], max_staff=x['max'], lead_id=x.get('leadId'))
    if key == 'shifts': return dict(user_id=x['userId'], team_id=x['teamId'], work_date=x['date'], start_minute=x['start'], end_minute=x['end'], kind=x['kind'], status=x['status'])
    if key == 'attendance': return dict(user_id=x['userId'], shift_id=x['shiftId'], work_date=x['date'], enter_at=from_ms(x['enter']), exit_at=from_ms(x.get('exit')), approved=x.get('approved', False))
    if key == 'requests': return dict(user_id=x['userId'], kind=x['type'], status=x['status'], created_at=from_ms(x['createdAt']))
    if key == 'penalties': return dict(user_id=x['userId'], minutes=x['minutes'], request_id=x.get('requestId'))
    if key == 'cases': return dict(author_id=x['authorId'], team_id=x.get('teamId'), kind=x['kind'], stage=x['stage'], status=x['status'], work_date=x['date'])
    if key == 'holidays': return dict(work_date=x['date'])
    if key == 'notifications': return dict(recipient=x['recipient'], at=from_ms(x['at']))
    if key == 'audit': return dict(actor_id=x.get('actor'), at=from_ms(x['at']), action=x['action'])
    raise ValueError(key)

def save_records(key, records, skip_leads=False):
    model = TABLES[key]
    existing = dict(model.objects.values_list('pk', 'data'))
    created, changed = [], []
    field_names = None
    for x in records:
        item = existing.get(x['id'])
        if item == x and not skip_leads: continue
        attrs = fields_for(key, x)
        if skip_leads: attrs['lead_id'] = None
        data = copy.deepcopy(x)
        if skip_leads: data['leadId'] = None
        record = model(pk=x['id'], data=data, **attrs)
        (changed if x['id'] in existing else created).append(record)
        field_names = ['data', *attrs]
    if created: model.objects.bulk_create(created, batch_size=200)
    if changed: model.objects.bulk_update(changed, field_names, batch_size=200)

def save_state(site, state, snapshot=True):
    # New teams must exist before new accounts; leaders are connected afterwards.
    known_teams = set(Team.objects.values_list('id', flat=True))
    save_records('teams', [t for t in state['teams'] if t['id'] not in known_teams], skip_leads=True)
    existing = {str(p.pk): p for p in Account.objects.all()}
    for u in state['users']:
        p = existing.get(u['id'])
        manager = d.is_manager(state, u)
        if p is not None and account_data(p) == u and p.is_staff == manager and p.is_superuser == manager: continue
        Account.objects.update_or_create(pk=u['id'], defaults=dict(username=u['username'], display_name=u['name'], password=u['password'], role=u['role'], employment_type=u['kind'], team_id=u.get('teamId'), is_active=u['active'], must_change_password=u.get('mustChange', False), is_staff=manager, is_superuser=manager))
    for key in TABLES: save_records(key, state[key])
    photos = {str(p.pk): p for p in Photo.objects.all()}
    for c in state['cases']:
        for p in c['photos']:
            defaults = dict(case_id=c['id'], uploaded_by_id=p['userId'], uploaded_at=from_ms(p['uploadedAt']), mime=p['mime'], size=p['size'], legacy_key=p.get('key', ''))
            if p.get('file'): defaults['image'] = p['file']
            existing_photo = photos.get(p['id'])
            if existing_photo and all((existing_photo.image.name if key == 'image' else getattr(existing_photo, key)) == value for key, value in defaults.items()): continue
            Photo.objects.update_or_create(pk=p['id'], defaults=defaults)
    site.revision += 1
    state['revision'] = site.revision
    site.data = {k: copy.deepcopy(v) for k, v in state.items() if k not in d.COLLECTIONS + ['revision', 'sessions', 'attempts']}
    site.representative_id = state['governance'].get('representativeId')
    site.save(update_fields=['revision', 'data', 'representative'])
    if snapshot:
        Snapshot.objects.create(revision=site.revision, data=copy.deepcopy(state))
        keep = list(Snapshot.objects.order_by('-at').values_list('id', flat=True)[:100])
        Snapshot.objects.exclude(id__in=keep).delete()

def get_snapshot():
    with locked_state() as (_, state): return copy.deepcopy(state)
