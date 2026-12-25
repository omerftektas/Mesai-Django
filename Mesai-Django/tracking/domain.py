"""Business rules independent of HTTP, storage, and browser time."""
import copy
import hashlib
import math
import re
import time
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
from django.contrib.auth.hashers import check_password, make_password
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError

from .balances import balance, debt_history

TZ = ZoneInfo('Europe/Istanbul')
LABELS = dict(makeupPlan='Haftalık telafi programı',absence='Gelemedim / Telafi',penaltyPlan='Haftalık ceza programı', weeklyPlan='Haftalık program', shift='Saat seçimi', change='Program değişikliği', special='Özel durum', leave='İzin / rapor', missingAttendance='Unutulan giriş / çıkış', correction='Kayıt düzeltme', penalty='Ceza önerisi', completion='Çalışma tamamlama', appeal='Ceza itirazı')
COLLECTIONS = ['users', 'teams', 'shifts', 'attendance', 'requests', 'penalties', 'cases', 'holidays', 'notifications', 'audit']

class DomainError(Exception):
    def __init__(self, message, status=400):
        self.status = status
        super().__init__(message)

def fail(message, status=400):
    raise DomainError(message, status)

def uid(): return str(uuid.uuid4())
def now_ms(): return int(time.time() * 1000)
def date_at(ms=None): return datetime.fromtimestamp((now_ms() if ms is None else ms) / 1000, TZ).date().isoformat()
def minute_at(ms):
    t = datetime.fromtimestamp(ms / 1000, TZ)
    return t.hour * 60 + t.minute
def plus(d, n): return (date.fromisoformat(d) + timedelta(days=n)).isoformat()
def monday(d): return plus(d, -date.fromisoformat(d).weekday())
def day_start(d): return int(datetime.combine(date.fromisoformat(d), datetime.min.time(), TZ).timestamp() * 1000)
def valid_date(d):
    try: return isinstance(d, str) and date.fromisoformat(d).isoformat() == d
    except (ValueError, TypeError): return False
def reason(value):
    if not isinstance(value, str) or not value.strip() or len(value) > 2000: fail('Gerekçe yaz (en fazla 2000 karakter).')
    return value.strip()

def optional_note(value):
    if value is None: return ''
    if not isinstance(value, str) or len(value) > 2000: fail('Açıklama en fazla 2000 karakter olmalı.')
    return value.strip()
def integer(value, low, high): return type(value) is int and low <= value <= high
def user(s, ident):
    result = next((x for x in s['users'] if x['id'] == ident), None)
    if not result: fail('Çalışan bulunamadı.')
    return result
def get_record(s, key, ident): return next((x for x in s[key] if x['id'] == ident), None)
def is_manager(s, u): return u.get('active') is not False and (u['role'] == 'admin' or u['role']=='employee' and s.get('governance', {}).get('representativeId') == u['id'])
def admin(u, s):
    if not is_manager(s, u): fail('Yönetici yetkisi gerekli.', 403)
def public_user(u, s=None): return {k: u.get(k) for k in ['id', 'name', 'username', 'role', 'teamId', 'kind', 'active', 'mustChange']} | {'canManage': is_manager(s, u) if s is not None else u['role'] == 'admin'}
def upgrade(s):
    for key in COLLECTIONS: s.setdefault(key, [])
    s.setdefault('personRules', {})
    s.setdefault('planningExtensions', {})
    s.setdefault('registrationProfiles', {})
    s.setdefault('notificationReads', {})
    s.setdefault('lessonSchedules', {})
    s['rules'].setdefault('checkLessons', False)
    s['rules'].setdefault('requireCompleteWeek', True)
    for key, value in {'partPenalty': 20, 'iskurPenalty': 60, 'qrSeconds': 1800, 'minWorkDays': 2, 'weeklyPlanRequired': True}.items(): s['rules'].setdefault(key, value)
    s.setdefault('governance', {'mainManagerName': 'Osman Şimşek', 'representativeId': None, 'specialPhotoRequired': True})
    for t in s['teams']: t.setdefault('leadId', None)
    for r in s['requests']:
        r.setdefault('assignedTo', default_queue(s)); r.setdefault('progress', 'new'); r.setdefault('history', [])
    for c in s['cases']: c.setdefault('progress', 'new')
    return s
def default_queue(s):
    return 'management'
def initial(legacy=None):
    return upgrade({'version': 2, 'revision': 0, 'rules': {'step': 15, 'changeLimit': 2, 'lateLimit': 3, 'grace': 15, 'penalty': 60, 'deadlineDay': 4, 'deadlineTime': '18:00', 'requireQr': True, 'notifyEntries': False, 'periods': [[525, 750], [810, 1035]]}, 'teams': [{'id': k, 'name': name, 'min': 0, 'max': cap} for k, name, cap in [('office', 'Personel / Ofis', 3), ('technical', 'Teknik ekip', 3), ('tea', 'Çay ocağı', 2), ('inventory', 'Taşınır ekibi', 3)]], 'holidays': [{'id': 'holiday-2026-10-28', 'date': '2026-10-28', 'start': 750, 'end': 1035, 'label': 'Arşivdeki tatil', 'reduce': False}, {'id': 'holiday-2026-10-29', 'date': '2026-10-29', 'start': 525, 'end': 1035, 'label': 'Arşivdeki tatil', 'reduce': False}], 'legacy': legacy, 'qrSecret': uid() + uid(), 'createdAt': now_ms()})
def audit(s, u, action, details): s['audit'].append({'id': uid(), 'at': now_ms(), 'actor': u['id'], 'action': action, 'details': details})
def notice(s, recipient, title, detail=''): s['notifications'].append({'id': uid(), 'at': now_ms(), 'recipient': recipient, 'title': title, 'detail': detail})

def visible_notifications(s,u):
    return [n for n in s['notifications'] if n['recipient'] in ['all',u['id']] or is_manager(s,u) and n['recipient']=='management' or u['role']=='admin' and n['recipient']=='admin' or is_rep(s,u) and n['recipient']=='representative'][-300:]

def penalty_planning(s,u,now=None):
    now=now_ms() if now is None else now
    remaining=totals(s,u,monday(date_at(now)))['remaining']
    attendance_by_shift={a['shiftId']:a for a in s['attendance']}
    reserved=0
    for shift in s['shifts']:
        if shift['userId']!=u['id'] or shift['kind']!='penalty' or shift['status']!='approved':continue
        attendance=attendance_by_shift.get(shift['id'])
        if attendance and attendance.get('approved'):continue
        if attendance and attendance.get('exit'):
            # Completed time awaiting approval counts only for its actual overlap.
            begin=day_start(shift['date'])
            reserved+=max(0,(min(attendance['exit'],begin+shift['end']*60000)-max(attendance['enter'],begin+shift['start']*60000))//60000)
        elif attendance:
            reserved+=max(0,(day_start(shift['date'])+shift['end']*60000-max(attendance['enter'],day_start(shift['date'])+shift['start']*60000))//60000)
        elif shift['date']>date_at(now) or shift['date']==date_at(now) and shift['start']>=minute_at(now):reserved+=shift['end']-shift['start']
    return {'remaining':remaining,'planned':reserved,'unplanned':max(0,remaining-reserved),'requiresQrScan':remaining>0}

def ensure_penalty_planned(s,u,now):
    return  # Debt planning is reminded, never an attendance restriction.
def new_request(s, u, kind, data):
    data['systemSummary']=request_summary(s,u,kind,data)
    r = {'id': uid(), 'userId': u['id'], 'type': kind, 'data': data, 'status': 'pending', 'createdAt': now_ms(), 'assignedTo': default_queue(s), 'progress': 'new', 'history': []}
    s['requests'].append(r)
    if kind != 'special': notice(s,default_queue(s),'Ceza önerisi: onay bekliyor' if kind=='penalty' else 'Yeni talep: '+LABELS[kind],data['systemSummary'])
    notice(s,u['id'],'Ceza önerisi onay bekliyor' if kind=='penalty' else 'Talebin alındı',str(data['minutes'])+' dakika' if kind=='penalty' else LABELS[kind]); audit(s, u, 'request.create', {'id': r['id'], 'type': kind})
    return r

def request_summary(s,u,kind,data):
    clock=lambda value:f'{value//60:02d}:{value%60:02d}'
    slot=lambda x:f"{x['date']} {clock(x['start'])}–{clock(x['end'])} ({'ceza' if x.get('kind')=='penalty' else '+ telafi' if x.get('kind')=='makeup' else 'normal'})"
    lines=[u['name']+' · '+LABELS[kind]]
    if kind in ['weeklyPlan','penaltyPlan','makeupPlan','change','shift','absence']:
        if kind=='absence':lines.append(f"Gelemediği mesai: {data['sourceDate']} {clock(data['absentStart'])}–{clock(data['absentEnd'])} · Eksik {data['minutes']} dk")
        before=data.get('beforeSlots',[]);after=data.get('afterSlots',data.get('slots',[data] if kind=='shift' else []))
        key=lambda x:(x['date'],x['start'],x['end'],x.get('kind','normal'))
        removed=[x for x in before if key(x) not in {key(y) for y in after}]
        added=[x for x in after if key(x) not in {key(y) for y in before}]
        if data.get('week'):lines.append('Hafta: '+data['week'])
        lines.extend('Kaldırıldı: '+slot(x) for x in removed)
        lines.extend('Eklendi: '+slot(x) for x in added)
        lines.append(f"Önceki toplam: {sum(x['end']-x['start'] for x in before)} dk → İstenen toplam: {sum(x['end']-x['start'] for x in after)} dk")
    elif kind in ['completion','correction','penalty']:
        a=get_record(s,'attendance',data.get('attendanceId'))
        if a:
            stamp=lambda value:datetime.fromtimestamp(value/1000,TZ).strftime('%d.%m.%Y %H:%M') if value is not None else 'Çıkış yok'
            lines.extend(['Çalışma günü: '+a['date'],'Giriş: '+stamp(a['enter']),'Çıkış: '+stamp(a.get('exit'))])
            if kind=='correction':lines.extend(['İstenen giriş: '+stamp(data['enter']),'İstenen çıkış: '+stamp(data['exit'])])
        if kind=='penalty':lines.append('Ceza önerisi: '+str(data['minutes'])+' dk · '+data.get('reason',''))
    elif kind=='missingAttendance':
        shift=get_record(s,'shifts',data.get('shiftId'))
        lines.extend(['Çalışma günü: '+shift['date'],'İstenen giriş: '+datetime.fromtimestamp(data['enter']/1000,TZ).strftime('%H:%M'),'İstenen çıkış: '+datetime.fromtimestamp(data['exit']/1000,TZ).strftime('%H:%M')])
    elif kind=='leave':lines.append('İzin günü: '+data['date'])
    elif kind=='appeal':
        penalty=get_record(s,'penalties',data.get('penaltyId'))
        if penalty:lines.append('İtiraz edilen ceza: '+str(penalty['minutes'])+' dk · '+penalty['reason'])
    if data.get('reason') and kind not in ['penalty']:lines.append('Ek not: '+data['reason'])
    return '\n'.join(lines)

def validate_penalty_plan(s,u,b,now,approval=False):
    week=b.get('week');slots=b.get('slots')
    if not valid_date(week) or monday(week)!=week or not isinstance(slots,list) or len(slots)>40:fail('Geçerli hafta ve en fazla 40 ceza aralığı seç.')
    current=[x for x in s['shifts'] if x['userId']==u['id'] and x['kind']=='penalty' and x['status']=='approved' and monday(x['date'])==week]
    fixed=[x for x in current if x['date']<date_at(now) or x['date']==date_at(now) and x['start']<=minute_at(now) or any(a['shiftId']==x['id'] for a in s['attendance'])]
    editable=[x for x in current if x not in fixed];base=sorted(x['id'] for x in editable)
    if approval and base!=sorted(b.get('baseIds',[])):fail('Ceza programı değişti veya mesai başladı. Seçimleri yeniden gönder.',409)
    if editable and change_count(s,u['id'],date_at(now))>=effective_rules(s,u)['changeLimit']:fail('Aylık program değişikliği hakkın doldu.')
    temp=copy.deepcopy(s);temp['shifts']=[x for x in temp['shifts'] if x['id'] not in base];clean=[]
    for item in slots:
        if not isinstance(item,dict) or not valid_date(item.get('date')) or monday(item['date'])!=week:fail('Ceza saatleri seçilen haftada olmalı.')
        item={k:item.get(k) for k in ['date','start','end']}|{'kind':'penalty'}
        validate_shift(temp,u,item,now=now);clean.append(item);add_shift(temp,u,item,u,now)
    if sorted((x['date'],x['start'],x['end']) for x in editable)==sorted((x['date'],x['start'],x['end']) for x in clean):fail('Ceza programında değişiklik yok.')
    snapshot=lambda entries:[{k:x[k] for k in ['date','start','end','kind']} for x in entries]
    return {'week':week,'slots':clean,'baseIds':base,'isChange':bool(editable),'beforeSlots':snapshot(current),'afterSlots':snapshot(fixed+clean),'reason':optional_note(b.get('reason'))}

def validate_makeup_plan(s,u,b,now,approval=False):
    week=b.get('week');slots=b.get('slots')
    if not valid_date(week) or monday(week)!=week or not isinstance(slots,list) or len(slots)>40:fail('Geçerli hafta ve en fazla 40 telafi aralığı seç.')
    current=[x for x in s['shifts'] if x['userId']==u['id'] and x['kind']=='makeup' and x['status']=='approved' and monday(x['date'])==week]
    fixed=[x for x in current if x['date']<date_at(now) or x['date']==date_at(now) and x['start']<=minute_at(now) or any(a['shiftId']==x['id'] for a in s['attendance'])]
    editable=[x for x in current if x not in fixed];base=sorted(x['id'] for x in editable)
    if approval and base!=sorted(b.get('baseIds',[])):fail('Telafi programı değişti veya mesai başladı. Seçimleri yeniden gönder.',409)
    if editable and change_count(s,u['id'],date_at(now))>=effective_rules(s,u)['changeLimit']:fail('Aylık program değişikliği hakkın doldu.')
    temp=copy.deepcopy(s);temp['shifts']=[x for x in temp['shifts'] if x['id'] not in base];clean=[]
    for item in slots:
        if not isinstance(item,dict) or not valid_date(item.get('date')) or monday(item['date'])!=week:fail('Telafi saatleri seçilen haftada olmalı.')
        item={k:item.get(k) for k in ['date','start','end']}|{'kind':'makeup'}
        validate_shift(temp,u,item,now=now,minute_precision=True);clean.append(item);add_shift(temp,u,item,u,now)
    if sorted((x['date'],x['start'],x['end']) for x in editable)==sorted((x['date'],x['start'],x['end']) for x in clean):fail('Telafi programında değişiklik yok.')
    # Recompute capacity with edited shifts removed, before reserving the new choices.
    limit=makeup_planning({**s,'shifts':[x for x in s['shifts'] if x['id'] not in base]},u,now)['unplanned']
    requested=sum(x['end']-x['start'] for x in clean)
    candidates=sorted(movable_makeup(s,u,week,now),key=lambda x:(x['date'],x['start'],x['id']))
    if requested>limit+sum(x['end']-x['start'] for x in candidates): fail('Telafi borcundan fazla saat ekleyemezsin.')
    needed=max(0,requested-limit);moved=[];remaining=[]
    for old in candidates:
        if not needed: break
        take=min(needed,old['end']-old['start']);needed-=take;moved.append(old)
        if old['start']+take<old['end']:
            rest={k:old[k] for k in ['date','start','end','kind','sourceWeek','makeupRequestId'] if k in old}
            rest['start']+=take;remaining.append(rest)
    move_ids=[x['id'] for x in moved]
    if approval and (move_ids!=b.get('makeupMoveIds',[]) or remaining!=b.get('remainingMakeup',[])): fail('Telafi programı değişti. Yeni seçim gönder.',409)
    for item in clean: item['sourceWeek']=week
    snapshot=lambda entries:[{k:x[k] for k in ['date','start','end','kind']} for x in entries]
    return {'makeupMoveIds':move_ids,'remainingMakeup':remaining,'week':week,'slots':clean,'baseIds':base,'isChange':bool(editable or moved),'beforeSlots':snapshot(current+moved),'afterSlots':snapshot(fixed+clean+remaining),'reason':optional_note(b.get('reason'))}

def makeup_balance(s,u,week):
    owed=sum(r['data']['minutes'] for r in s['requests'] if r['userId']==u['id'] and r['type']=='absence' and r['status']=='approved')
    worked=sum(a.get('creditedMinutes',0) for a in s['attendance'] if a['userId']==u['id'] and a['kind']=='makeup' and a.get('approved'))
    planned=sum(x['end']-x['start'] for x in s['shifts'] if x['userId']==u['id'] and x['kind']=='makeup' and x['status']=='approved' and monday(x['date'])==week)
    return balance(owed,worked) | {'plannedThisWeek':planned}

def makeup_planning(s,u,now=None):
    now=now_ms() if now is None else now
    balance=makeup_balance(s,u,monday(date_at(now)))
    attendance_by_shift={a['shiftId']:a for a in s['attendance']}
    reserved=0
    for shift in s['shifts']:
        if shift['userId']!=u['id'] or shift['kind']!='makeup' or shift['status']!='approved':continue
        a=attendance_by_shift.get(shift['id'])
        if a and a.get('approved'):continue
        begin=day_start(shift['date'])
        if a and a.get('exit'):reserved+=max(0,(min(a['exit'],begin+shift['end']*60000)-max(a['enter'],begin+shift['start']*60000))//60000)
        elif a:reserved+=max(0,(begin+shift['end']*60000-max(a['enter'],begin+shift['start']*60000))//60000)
        elif begin+shift['start']*60000>=now:reserved+=shift['end']-shift['start']
    sources=[r['data']['sourceWeek'] for r in s['requests'] if r['userId']==u['id'] and r['type']=='absence' and r['status']=='approved']
    return {'unplanned':max(0,balance['remaining']-reserved),'earliestWeek':min(sources) if sources else None}

def movable_makeup(s,u,week,now):
    return [x for x in s['shifts'] if x['userId']==u['id'] and x['kind']=='makeup' and x['status']=='approved' and monday(x['date'])!=week and day_start(x['date'])+x['start']*60000>now and not any(a['shiftId']==x['id'] for a in s['attendance'])]

def required_makeup(s,u,week,now):
    plan=makeup_planning(s,u,now)
    return plan['unplanned'] if plan['earliestWeek'] and week>=plan['earliestWeek'] else 0

def validate_absence(s,u,b,now,approval=False):
    old=get_record(s,'shifts',b.get('shiftId'))
    if not old or old['userId']!=u['id'] or old['kind']!='normal' or old['status']!='approved':fail('Gelemediğin onaylı normal mesaiyi seç.')
    start,end=b.get('absentStart',old['start']),b.get('absentEnd',old['end'])
    step=s['rules']['step']
    if not integer(start,old['start'],old['end']-1) or not integer(end,start+1,old['end']) or (start-old['start'])%step or (end-old['start'])%step:fail('Eksik mesai aralığını uygun saat adımıyla seç.')
    if not approval and day_start(old['date'])+start*60000-now<12*3600000:fail('Gelemeyeceğin mesai için en az 12 saat önce talep göndermelisin.')
    begin=day_start(old['date']);existing=next((a for a in s['attendance'] if a['shiftId']==old['id']),None)
    if existing and not existing.get('exit'):fail('Önce açık girişin için çıkış yap; sonra gelemediğin aralığı bildir.')
    if existing and existing['enter']<begin+end*60000 and existing['exit']>begin+start*60000:fail('Seçtiğin eksik süre kayıtlı giriş/çıkışla çakışıyor. Önce kayıt düzeltmesi talep et.')
    source_week=monday(old['date']);slots=b.get('makeupSlots')
    if not isinstance(slots,list) or not 1<=len(slots)<=40:fail('Eksik süreni tamamlayacak telafi saatlerini seç.')
    pieces=[dict(date=old['date'],start=a,end=z,kind='normal') for a,z in [(old['start'],start),(end,old['end'])] if z>a]
    temp=copy.deepcopy(s);temp['shifts']=[x for x in temp['shifts'] if x['id']!=old['id']]
    for piece in pieces:add_shift(temp,u,piece,u,now)
    clean=[]
    for entry in slots:
        if not isinstance(entry,dict) or not valid_date(entry.get('date')) or monday(entry['date']) not in [source_week,plus(source_week,7)]:fail('Telafi aynı hafta veya takip eden hafta olmalı.')
        item={k:entry.get(k) for k in ['date','start','end']}|{'kind':'makeup'}
        if item['date']==old['date'] and integer(item.get('start'),0,1440) and integer(item.get('end'),0,1440) and item['start']<end and item['end']>start:fail('Gelemediğin saatleri telafi saati olarak seçemezsin.')
        validate_shift(temp,u,item,now=now);clean.append(item);add_shift(temp,u,item,u,now)
    if sum(x['end']-x['start'] for x in clean)!=end-start:fail(f'Telafi toplamı eksik süreyle aynı, tam {end-start} dakika olmalı.')
    return {'shiftId':old['id'],'sourceWeek':source_week,'sourceDate':old['date'],'absentStart':start,'absentEnd':end,'minutes':end-start,'makeupSlots':clean,'remainingSlots':pieces,'beforeSlots':[{k:old[k] for k in ['date','start','end','kind']}],'afterSlots':pieces+clean,'reason':optional_note(b.get('reason'))}
def validate_makeup_move(old,b):
    if old and old['kind']=='makeup':
        if b.get('cancel') or b.get('end',0)-b.get('start',0)!=old['end']-old['start']:fail('Telafi süresi azaltılamaz veya iptal edilemez. Aynı süreyi başka saate taşı.')
        if not valid_date(b.get('date')) or monday(b['date']) not in [old.get('sourceWeek'),plus(old['sourceWeek'],7)]:fail('Telafi aynı hafta veya takip eden hafta içinde kalmalı.')

def target(s, u, week):
    total = effective_rules(s, u)['weeklyMinutes']
    total -= sum(r['data'].get('reduceMinutes', 0) for r in s['requests'] if r['userId'] == u['id'] and r['type'] == 'leave' and r['status'] == 'approved' and monday(r['data']['date']) == week)
    total -= sum(max(0, min(b, h['end']) - max(a, h['start'])) for h in s['holidays'] if h.get('reduce') and monday(h['date']) == week for a, b in s['rules']['periods'])
    return max(0, total)
def totals(s, u, week):
    shifts = [x for x in s['shifts'] if x['userId'] == u['id'] and x['status'] != 'cancelled' and monday(x['date']) == week]
    at = [x for x in s['attendance'] if x['userId'] == u['id'] and x.get('approved')]
    debt = sum(x['minutes'] for x in s['penalties'] if x['userId'] == u['id'])
    paid = sum(x.get('creditedMinutes', 0) for x in at if x['kind'] == 'penalty')
    makeup=makeup_balance(s,u,week)
    return {'makeupOwed':makeup['owed'], 'makeupWorked':makeup['worked'], 'makeupRemaining':makeup['remaining'], 'makeupPlanned':makeup['plannedThisWeek'], 'target': target(s, u, week), 'planned': sum(x['end'] - x['start'] for x in shifts if x['kind'] == 'normal'), 'worked': sum(x.get('creditedMinutes', 0) for x in at if x['kind'] == 'normal' and monday(x['date']) == week), 'remaining': max(0, debt - paid), 'debt': debt, 'paid': paid}
def change_count(s, ident, day): return sum(r['userId'] == ident and (r['type'] == 'change' or r['type'] in ['weeklyPlan','penaltyPlan','makeupPlan'] and r['data'].get('isChange')) and r['status'] == 'approved' and date_at(r['decidedAt'])[:7] == day[:7] for r in s['requests'])
def late_count(s, ident, day):
    grace = effective_rules(s, user(s, ident))['grace']
    return sum(a['userId'] == ident and a['date'][:7] == day[:7] and a.get('shortDelay', 0 < a['lateMinutes'] <= grace) for a in s['attendance'])

def effective_rules(s, u):
    rules = copy.deepcopy(s['rules'])
    rules.update(weeklyMinutes=1350 if u['kind'] == 'iskur' else 450, shortPenalty=rules['iskurPenalty' if u['kind'] == 'iskur' else 'partPenalty'])
    rules.update(s.get('personRules', {}).get(u['id'], {}))
    if u['kind']=='iskur': rules['weeklyMinutes']=min(1350,rules['weeklyMinutes'])
    # A single penalty amount applies to both exhausted rights and delays over the limit.
    rules['longPenalty'] = rules['shortPenalty']
    return rules

def register_employee(s, b):
    if not any(p['role']=='admin' and p['active'] for p in s['users']): fail('İlk yönetici kurulumu tamamlanmalı.',403)
    first, last = b.get('firstName'), b.get('lastName')
    if any(not isinstance(v,str) or not v.strip() or len(v.strip())>40 for v in [first,last]): fail('Ad ve soyadını gir (her biri en fazla 40 karakter).')
    name=first.strip()+' '+last.strip()
    if len(name)>80: fail('Ad ve soyad toplamı en fazla 80 karakter olmalı.')
    username=b.get('username')
    if not isinstance(username,str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{2,40}',username): fail('Kullanıcı adı 2–40 harf, rakam veya . _ - içermeli.')
    if any(p['username'].lower()==username.lower() for p in s['users']): fail('Bu kullanıcı adı kullanılıyor.',409)
    if b.get('kind') not in ['part','iskur']: fail('Çalışma türünü seç.')
    if not any(t['id']==b.get('teamId') for t in s['teams']): fail('Çalışacağın ekibi seç.')
    minutes=450 if b['kind']=='part' else b.get('weeklyMinutes',1350)
    if not integer(minutes,s['rules']['step']*s['rules']['minWorkDays'],1350) or minutes%s['rules']['step']: fail('Haftalık çalışma süresini uygun dakika adımıyla, en fazla 22,5 saat gir.')
    u={'id':uid(),'username':username.lower(),'name':name,'role':'employee','kind':b['kind'],'teamId':b['teamId'],'active':True,'mustChange':False,'password':encoded_password(b.get('password'))}
    s['users'].append(u)
    s['registrationProfiles'][u['id']]={'firstName':first.strip(),'lastName':last.strip(),'at':now_ms()}
    if u['kind']=='iskur':s['personRules'][u['id']]={'weeklyMinutes':minutes}
    notice(s,u['id'],'Hesabın oluşturuldu','Haftalık programını hazırlayabilirsin.')
    audit(s,u,'user.register',{'kind':u['kind'],'weeklyMinutes':minutes})
    notice(s,'management','Yeni çalışan kayıt oldu',name+' · '+('İŞKUR' if u['kind']=='iskur' else 'Kısmi zamanlı'))
    return u

def save_person_rules(s, u, b):
    admin(u, s); p = user(s, b.get('userId'))
    if p['role'] != 'employee': fail('Kişiye özel çalışma kuralları çalışanlar için düzenlenir.')
    limits = {'weeklyMinutes': (0, 1350 if p['kind']=='iskur' else 2250), 'minWorkDays': (1, 5), 'changeLimit': (0, 20), 'lateLimit': (0, 20), 'grace': (1, 60), 'shortPenalty': (5, 600)}
    overrides = {} if b.get('reset') is True else b.get('overrides')
    if not isinstance(overrides, dict) or any(k not in limits for k in overrides): fail('Kişisel kural alanlarını kontrol et.')
    for k, value in overrides.items():
        if not integer(value, *limits[k]): fail('Kişisel kural değerlerini kontrol et.')
        if k == 'weeklyMinutes' and value % s['rules']['step'] or k in ['shortPenalty','longPenalty'] and value % 5: fail('Haftalık süre seçim adımına, ceza süresi 5 dakikaya uygun olmalı.')
    before = copy.deepcopy(s['personRules'].get(p['id'], {}))
    if overrides: s['personRules'][p['id']] = copy.deepcopy(overrides)
    else: s['personRules'].pop(p['id'], None)
    notice(s,'management','Kişisel çalışma kuralları güncellendi',u['name']+' · '+p['name'])
    audit(s, u, 'user.rules', {'userId': p['id'], 'before': before, 'after': overrides})
    notice(s, p['id'], 'Çalışma kuralların güncellendi', 'Kişisel kurallarını hesabından görebilirsin.')
    return {'ok': True}
def deadline(s, week): return day_start(plus(week, -7 + s['rules']['deadlineDay'])) + sum(int(v) * m for v, m in zip(s['rules']['deadlineTime'].split(':'), [3600000, 60000]))

def selection_deadline(s, u, week):
    extension = s.get('planningExtensions', {}).get(u['id'], {}).get(week, {})
    return max(deadline(s, week), extension.get('until', 0))

def planning_access(s, u, b, now):
    admin(u,s); p=user(s,b.get('userId')); week=b.get('week')
    if p['role']!='employee' or not p['active']: fail('Aktif çalışan seç.')
    if not valid_date(week) or monday(week)!=week or week<monday(date_at(now)): fail('Bu hafta veya gelecek bir hafta seç.')
    entries=s['planningExtensions'].setdefault(p['id'],{})
    if b.get('revoke') is True:
        entries.pop(week,None)
        audit(s,u,'planning.extension.revoke',{'userId':p['id'],'week':week})
        notice(s,p['id'],'Ek seçim süren kaldırıldı',week)
        notice(s,'management','Ek seçim süresi kaldırıldı',p['name']+' · '+week)
        return {'ok':True}
    until=parse_time(b.get('until'))
    if not now<until<=min(now+7*86400000,day_start(plus(week,7))): fail('Ek süre gelecekte, en fazla 7 gün içinde ve çalışma haftası bitmeden olmalı.')
    if until<=deadline(s,week): fail('Ek süre genel son seçim tarihinden sonra olmalı.')
    notice(s,'management','Ek seçim süresi verildi',p['name']+' · '+week)
    entries[week]={'until':until,'grantedBy':u['id'],'at':now}
    audit(s,u,'planning.extension.grant',{'userId':p['id'],'week':week,'until':until})
    notice(s,p['id'],'Haftalık program için ek seçim süresi verildi',week+' haftası · '+datetime.fromtimestamp(until/1000,TZ).strftime('%d.%m.%Y %H:%M'))
    return {'ok':True}
def qr(s, now=None):
    now = now_ms() if now is None else now
    duration = s['rules'].get('qrSeconds', 1800) * 1000
    slot = now // duration
    return {'code': hashlib.sha256(f"{s['qrSecret']}:{slot}".encode()).hexdigest()[:8].upper(), 'expiresAt': (slot + 1) * duration}
def valid_qr(s, value, now): return value == qr(s, now)['code']

def scan_context(s, u, code, now=None):
    if u['role']!='employee': fail('Çalışan hesabınla giriş yapmalısın.',403)
    now=now_ms() if now is None else now
    if not isinstance(code,str) or not valid_qr(s,code.strip().upper(),now): fail('QR kodu geçersiz veya süresi dolmuş. İş yerindeki güncel kodu yeniden okut.')
    opened=next((a for a in s['attendance'] if a['userId']==u['id'] and not a.get('exit')),None)
    meta={'expiresAt':qr(s,now)['expiresAt'],'serverTime':now}
    if opened:
        shift=get_record(s,'shifts',opened['shiftId'])
        return meta | {'mode':'checkout','enter':opened['enter'],'shifts':[dict(id=shift['id'],date=shift['date'],start=shift['start'],end=shift['end'],kind=shift['kind'])]}
    if s['rules'].get('requireCompleteWeek') and not is_manager(s,u) and not weekly_gate(s,u,now)['ready']: fail('Önce bu haftanın normal programını tamamla ve yönetici onayını bekle.')
    ensure_penalty_planned(s,u,now)
    shifts=[dict(id=x['id'],date=x['date'],start=x['start'],end=x['end'],kind=x['kind']) for x in s['shifts'] if x['userId']==u['id'] and x['status']=='approved' and x['date']==date_at(now) and x['start']-30<=minute_at(now)<x['end'] and not any(a['shiftId']==x['id'] for a in s['attendance'])]
    if not shifts: fail('Şu an giriş yapılabilecek onaylı mesain yok. Haftalık programını kontrol et.')
    return meta | {'mode':'checkin','shifts':shifts}
def validate_shift(s, u, x, exclude=None, now=None, minute_precision=False):
    now = now_ms() if now is None else now
    if not valid_date(x.get('date')) or x['date'] < date_at(now): fail('Bugün veya gelecek bir tarih seç.')
    if date.fromisoformat(x['date']).weekday() > 4: fail('Hafta içi bir gün seç.')
    start, end, step = x.get('start'), x.get('end'), 1 if minute_precision or x.get('kind')=='penalty' and penalty_planning(s,u,now)['unplanned']%5 else 5 if x.get('kind') in ['penalty','makeup'] else s['rules']['step']
    if type(start) is not int or type(end) is not int or end <= start or not any(start >= a and end <= b and (start-a) % step == 0 and (end-a) % step == 0 for a, b in s['rules']['periods']): fail('08:45–12:30 veya 13:30–17:15 içinde uygun adımlarla saat seç.')
    if x['date'] == date_at(now) and start < minute_at(now): fail('Geçmiş bir saat seçilemez.')
    if x.get('kind') not in ['normal', 'penalty','makeup']: fail('Çalışma türü geçersiz.')
    if s['rules']['checkLessons'] and any(l['day'] == date.fromisoformat(x['date']).weekday() and l['start'] < end and l['end'] > start for l in s['lessonSchedules'].get(u['id'], [])): fail('Seçtiğin saat ders programınla çakışıyor.')
    if any(h['date'] == x['date'] and h['start'] < end and h['end'] > start for h in s['holidays']): fail('Bu aralık tatil olarak kapalı.')
    if any(r['userId'] == u['id'] and r['type'] == 'leave' and r['status'] == 'approved' and r['data']['date'] == x['date'] for r in s['requests']): fail('Bu gün için onaylı izin var.')
    existing = [y for y in s['shifts'] if y['id'] != exclude and y['status'] != 'cancelled']
    if any(y['userId'] == u['id'] and y['date'] == x['date'] and y['start'] < end and y['end'] > start for y in existing): fail('Kendi programınla çakışıyor.')
    team = next((t for t in s['teams'] if t['id'] == u['teamId']), None)
    if not team: fail('Önce yönetici ekip atamalı.')
    overlapping = [y for y in existing if y['teamId'] == u['teamId'] and y['date'] == x['date'] and y['start'] < end and y['end'] > start]
    # Check actual simultaneous occupancy, including adjacent five-minute penalty shifts.
    for point in {start, *(y['start'] for y in overlapping if y['start'] >= start)}:
        if sum(y['start'] <= point < y['end'] for y in overlapping) >= team['max']: fail('Bu saatte ekibin kişi sınırı dolu.')
    if x['kind'] == 'penalty':
        reserved = penalty_planning({**s,'shifts':existing},u,now)['planned']
        if reserved + end - start > totals(s, u, monday(x['date']))['remaining']: fail('Kalan ceza saatinden fazla seçim yapılamaz.')
def save_lessons(s, u, b, now):
    if not s['rules']['checkLessons']: fail('Ders programı girişi kullanılmıyor. Mesaini derslerine göre kendin seç.')
    lessons = b.get('lessons')
    if not isinstance(lessons, list) or len(lessons) > 50: fail('En fazla 50 ders aralığı gir.')
    clean = []
    for item in lessons:
        if not isinstance(item, dict) or not integer(item.get('day'), 0, 6) or not integer(item.get('start'), 0, 1439) or not integer(item.get('end'), 1, 1440) or item['end'] <= item['start']: fail('Geçerli ders günü ve saati gir.')
        clean.append({k: item[k] for k in ['day', 'start', 'end']})
    for shift in s['shifts']:
        if shift['userId'] == u['id'] and shift['status'] == 'approved' and shift['date'] >= date_at(now) and any(l['day'] == date.fromisoformat(shift['date']).weekday() and l['start'] < shift['end'] and l['end'] > shift['start'] for l in clean): fail('Ders saati onaylı mesainle çakışıyor. Önce haftalık mesaini değiştir veya özel durum talebi bırak.')
    s['lessonSchedules'][u['id']] = clean
    audit(s, u, 'lessons.save', {'count': len(clean)})
    return {'ok': True}

def validate_weekly_plan(s, u, b, now, approval=False):
    rules = effective_rules(s, u)
    week = b.get('week'); slots = b.get('slots')
    if not valid_date(week) or monday(week) != week or not isinstance(slots, list) or len(slots) > 40: fail('Geçerli hafta ve en fazla 40 çalışma aralığı gir.')
    current = [x for x in s['shifts'] if x['userId'] == u['id'] and x['kind'] == 'normal' and x['status'] == 'approved' and monday(x['date']) == week]
    fixed = [x for x in current if x['date'] < date_at(now) or x['date'] == date_at(now) and x['start'] <= minute_at(now) or any(a['shiftId'] == x['id'] for a in s['attendance'])]
    editable = [x for x in current if x not in fixed]
    base = sorted(x['id'] for x in editable)
    if approval and base != sorted(b.get('baseIds', [])): fail('Program bu sırada değişti veya mesai başladı. Yeni haftalık program gönderilmeli.', 409)
    change = bool(current)
    if change and not (s['rules'].get('requireCompleteWeek') and week==monday(date_at(now)) and not weekly_gate(s,u,now)['ready']) and change_count(s, u['id'], date_at(now)) >= rules['changeLimit']: fail('Aylık değişiklik hakkın doldu. Özel durum talebi bırak.')
    temp = copy.deepcopy(s)
    temp['shifts'] = [x for x in temp['shifts'] if x['id'] not in base]
    minute_precision=(required_makeup(s,u,week,now)+sum(x['end']-x['start'] for x in movable_makeup(s,u,week,now)))%rules['step']!=0
    clean = []
    for item in slots:
        if not isinstance(item, dict) or not valid_date(item.get('date')) or monday(item['date']) != week: fail('Tüm çalışma aralıkları seçilen haftada olmalı.')
        item = {k: item.get(k) for k in ['date', 'start', 'end']} | {'kind': 'normal'}
        validate_shift(temp, u, item, now=now, minute_precision=minute_precision)
        clean.append(item); add_shift(temp, u, item, u, now)
    combined = fixed + clean
    extra=0
    moved=[]
    if sum(x['end']-x['start'] for x in combined)>target(s,u,week)+extra:
        extra=required_makeup(s,u,week,now)
        moved=movable_makeup(s,u,week,now)
        extra+=sum(x['end']-x['start'] for x in moved)
    if approval and sorted(x['id'] for x in moved)!=sorted(b.get('makeupMoveIds',[])):fail('Taşınacak telafi programı değişti. Seçimini yeniden gönder.',409)
    if extra and week>plus(monday(date_at(now)),7):fail('Planlanmamış telafini bu hafta veya gelecek hafta tamamlayacak şekilde seçmelisin.')
    expected = target(s, u, week)+extra
    if sum(x['end']-x['start'] for x in combined) != expected: fail(f'Haftalık normal mesai toplamı tam {expected} dakika olmalı. Planlanmamış telafi bu toplamın içindedir; eksik gönderilemez.')
    if expected and len({x['date'] for x in combined}) < rules['minWorkDays']: fail(f"Haftalık program en az {rules['minWorkDays']} ayrı çalışma günü içermeli.")
    if change and sorted((x['date'],x['start'],x['end']) for x in editable) == sorted((x['date'],x['start'],x['end']) for x in clean): fail('Programda değişiklik yok.')
    if extra:
        remaining=extra;split=[]
        for item in reversed(clean):
            minutes=min(remaining,item['end']-item['start']);remaining-=minutes
            if minutes:
                split.append(dict(item,start=item['end']-minutes,kind='makeup',sourceWeek=week))
                if item['end']-minutes>item['start']:split.append(dict(item,end=item['end']-minutes))
            else:split.append(item)
        if remaining:fail('Telafi için yeterli yeni saat eklemelisin.')
        clean=list(reversed(split));combined=fixed+clean
        if len({x['date'] for x in combined if x['kind']=='normal'})<rules['minWorkDays']:fail('Telafi dışında normal mesaini de gereken ayrı günlere dağıtmalısın.')
    for item in clean:
        if item['kind']=='normal' and not any(item['start']>=a and item['end']<=b and (item['start']-a)%rules['step']==0 and (item['end']-a)%rules['step']==0 for a,b in s['rules']['periods']): fail('Dakikalık seçim yalnızca kalan telafi içindir. Normal mesaiyi normal saat adımlarıyla seç.')
    snapshot = lambda items: [{k: x[k] for k in ['date', 'start', 'end', 'kind']} for x in items]
    return {'makeupMoveIds':[x['id'] for x in moved],'requiredMakeup':extra,'week': week, 'slots': clean, 'baseIds': base, 'isChange': change, 'beforeSlots': snapshot(current+moved), 'afterSlots': snapshot(combined), 'reason': optional_note(b.get('reason'))}

def is_rep(s, u): return u.get('active') is not False and s['governance']['representativeId'] == u['id']
def lead_teams(s, u): return [t for t in s['teams'] if t.get('leadId') == u['id'] and u.get('active') is not False]
def can_view_case(s, u, c): return is_manager(s, u) or c['authorId'] == u['id'] or c['kind'] in ['daily', 'external'] and any(t['id'] == c['teamId'] for t in lead_teams(s, u))
def manage_case(s, u, c): return is_manager(s, u)
def needs_photo(c): return bool(c.get('photoRequiredAfter')) and not any(p['uploadedAt'] >= c['photoRequiredAfter'] for p in c['photos'])
def history(c, u, text, now):
    c['history'].append({'id': uid(), 'userId': u['id'], 'name': u['name'], 'at': now, 'text': text}); c['updatedAt'] = now
def managers(c): return 'management'
def create_case(s, u, data, now):
    rep = next((p for p in s['users'] if p['id'] == s['governance']['representativeId'] and p['active'] and p['role'] != 'admin'), None)
    c = {'id': uid(), 'authorId': u['id'], 'authorName': u['name'], 'teamId': u['teamId'], 'date': date_at(now), 'stage': 'representative' if rep else 'admin', 'status': 'open', 'progress': 'new', 'createdAt': now, 'updatedAt': now, 'photos': [], 'history': [], **data}
    if data['kind'] == 'special' and s['governance']['specialPhotoRequired']:
        c.update(photoRequiredAfter=now, photoPrompt='Talebini açıklayan güncel bir fotoğraf çekip yükle.', status='awaiting_photo')
    history(c, u, 'Bildirim oluşturuldu.', now); s['cases'].append(c)
    notice(s, managers(c), {'daily': 'Günlük ekip raporu', 'external': 'Dış görev bildirimi', 'special': 'Özel durum talebi'}[c['kind']], u['name'] + ' · ' + c['title'])
    notice(s, u['id'], 'Bildirimin alındı', 'Güncel fotoğraf yüklemen isteniyor.' if c.get('photoRequiredAfter') else c['title']); audit(s, u, 'case.create', {'caseId': c['id'], 'kind': c['kind'], 'stage': c['stage']})
    return c
def photo_permission(s, u, c):
    if not c or c['authorId'] != u['id']: fail('Yalnızca kendi bildirimin için fotoğraf yükleyebilirsin.', 403)
    if c['status'] == 'resolved': fail('Sonuçlandırılmış konuya fotoğraf yüklenemez.')
    if not c.get('photoRequiredAfter'): fail('Bu konu için fotoğraf istenmemiş.')
    if len(c['photos']) >= 5: fail('Bir konuya en fazla beş fotoğraf yüklenebilir.')
def attach_photo(s, u, case_id, p, now):
    c = get_record(s, 'cases', case_id); photo_permission(s, u, c); c['photos'].append(p)
    c['status'] = 'awaiting_photo' if needs_photo(c) else 'open'; c['progress'] = 'waiting' if needs_photo(c) else 'in_progress'; history(c, u, 'Güncel fotoğraf yüklendi. Sunucu alım saati kaydedildi.', now)
    notice(s,u['id'],'Fotoğrafın yüklendi',c['title']); notice(s, managers(c), 'Fotoğraf yüklendi', c['title']); audit(s, u, 'case.photo.upload', {'caseId': c['id'], 'photoId': p['id']})

def encoded_password(value, profile=None):
    if not isinstance(value, str) or not 1 <= len(value) <= 200: fail('Şifre boş bırakılamaz; en fazla 200 karakter olabilir.')
    from .models import Account
    try: validate_password(value, Account(username=(profile or {}).get('username', ''), first_name=(profile or {}).get('name', '')))
    except ValidationError as exc: fail(' '.join(exc.messages))
    return make_password(value)

def debt_planning_alerts(s,u,now=None):
    now=now_ms() if now is None else now
    rows=debt_history(s,u['id']);alerts=[]
    for kind,plan in [('penalty',penalty_planning(s,u,now)),('makeup',makeup_planning(s,u,now))]:
        unplanned=plan['unplanned']
        if not unplanned: continue
        entries=[r for r in rows if r['kind']==kind]
        positive=sorted([r for r in entries if r['minutes']>0 and r['at']],key=lambda r:r['at'])
        covered=max(0,sum(r['minutes'] for r in entries if r['minutes']>0)-unplanned)
        due=[]
        for row in positive:
            used=min(covered,row['minutes']);covered-=used
            remaining=row['minutes']-used
            deadline=row['at']+14*86400000
            if remaining and now>=row['at']+7*86400000: due.append((deadline,remaining))
        if due: alerts.append(dict(kind=kind,minutes=sum(n for _,n in due),deadline=date_at(min(w for w,_ in due)),dueAt=min(w for w,_ in due),overdue=now>=min(w for w,_ in due)))
    return alerts

def daily_debt_reminder(s,u,now=None):
    now=now_ms() if now is None else now
    day=date_at(now);days=s.setdefault('debtReminderDays',{})
    if days.get(u['id'])==day: return False
    for alert in debt_planning_alerts(s,u,now):
        label='Ceza' if alert['kind']=='penalty' else 'Telafi'
        notice(s,u['id'],label+' saatlerini programa dağıt',str(alert['minutes'])+' dk henüz planlanmadı. Son tarih: '+alert['deadline']+'. Bu hatırlatma işlemlerini engellemez.')
    days[u['id']]=day
    return True

def weekly_gate(s,u,now=None):
    now=now_ms() if now is None else now
    w=monday(date_at(now));t=target(s,u,w)
    shifts=[x for x in s['shifts'] if x['userId']==u['id'] and x['kind']=='normal' and x['status']=='approved' and monday(x['date'])==w]
    minutes=sum(x['end']-x['start'] for x in shifts)
    ready=minutes>=t and (not t or len({x['date'] for x in shifts})>=effective_rules(s,u)['minWorkDays'])
    return dict(week=w,target=t,planned=minutes,ready=ready,pending=any(r['userId']==u['id'] and r['type']=='weeklyPlan' and r['status']=='pending' and r['data']['week']==w for r in s['requests']))

def mutate(s, u, action, b, now=None, qr_verified=False):
    upgrade(s); now = now_ms() if now is None else now; today = date_at(now)
    if not u.get('active', True): fail('Hesap kapalı.',403)
    if u['role']=='kiosk': fail('QR hesabı yalnızca QR ekranını kullanabilir.',403)
    if u.get('mustChange') and action != 'password': fail('Önce geçici şifreni değiştir.',403)
    if s['rules'].get('requireCompleteWeek') and u['role']=='employee' and not is_manager(s,u) and action not in ['password','readNotifications','weeklyPlan','checkout'] and not weekly_gate(s,u,now)['ready'] and not (action in ['penaltyPlan','makeupPlan'] and weekly_gate(s,u,now)['pending']): fail('Önce bu haftanın normal programını tamamla ve yönetici onayını bekle.')
    if s['rules'].get('requireCompleteWeek') and u['role']=='employee' and not is_manager(s,u) and action=='weeklyPlan' and not weekly_gate(s,u,now)['ready'] and b.get('week')!=monday(today): fail('Önce bu haftanın programını tamamla.')
    if action=='managerRecord':
        from .employee_control import save_record
        return save_record(s,u,b,now)
    if action=='readNotifications':
        ids=b.get('ids')
        visible=visible_notifications(s,u);allowed={n['id'] for n in visible}
        if not isinstance(ids,list) or len(ids)>300 or any(not isinstance(ident,str) or ident not in allowed for ident in ids):fail('Bildirimleri yenileyip tekrar dene.')
        seen=set(s['notificationReads'].get(u['id'],[]))|set(ids)
        s['notificationReads'][u['id']]=[n['id'] for n in visible if n['id'] in seen]
        return {'ok':True}
    if action == 'weeklyContinue':
        week=b.get('week')
        if u['role']!='employee' or week!=monday(today):fail('Geçerli çalışma haftasını seç.')
        if any(r['userId']==u['id'] and r['type']=='weeklyPlan' and r['status']=='pending' and r['data']['week']==week for r in s['requests']):fail('Bu haftanın programı zaten onay bekliyor.')
        if any(x['userId']==u['id'] and x['kind']=='normal' and x['status']=='approved' and monday(x['date'])==week for x in s['shifts']):
            if s['rules'].get('requireCompleteWeek') and not weekly_gate(s,u,now)['ready']: fail('Haftalık programın eksik; önce tamamlamalısın.')
            s.setdefault('weeklyConfirmations',{}).setdefault(u['id'],{})[week]=now
            notice(s,'management','Haftalık program teyit edildi',u['name']+' · '+week)
            return {'ok':True}
        previous=[x for x in s['shifts'] if x['userId']==u['id'] and x['kind']=='normal' and x['status']=='approved' and monday(x['date'])==plus(week,-7)]
        slots=[dict(date=plus(x['date'],7),start=x['start'],end=x['end']) for x in previous]
        data=validate_weekly_plan(s,u,dict(week=week,slots=slots),now)
        r=new_request(s,u,'weeklyPlan',data)
        s.setdefault('weeklyConfirmations',{}).setdefault(u['id'],{})[week]=now
        return r
    if action == 'missingAttendance':
        shift=get_record(s,'shifts',b.get('shiftId'))
        if not shift or shift['userId']!=u['id'] or shift['status']!='approved':fail('Kendi onaylı mesaini seç.')
        if any(a['shiftId']==shift['id'] for a in s['attendance']):fail('Mevcut kaydın yanındaki Düzelt seçeneğini kullan.')
        if any(r['type']=='missingAttendance' and r['status']=='pending' and r['data']['shiftId']==shift['id'] for r in s['requests']):fail('Bu mesai için talebin zaten onay bekliyor.')
        enter,exit_=parse_time(b.get('enter')),parse_time(b.get('exit'))
        if exit_<=enter or exit_>now or date_at(enter)!=shift['date'] or date_at(exit_)!=shift['date']:fail('Geçmiş çalışma günü için geçerli giriş ve çıkış seç.')
        return new_request(s,u,'missingAttendance',dict(shiftId=shift['id'],enter=enter,exit=exit_,reason=optional_note(b.get('reason')),systemSummary=shift['date']+' · İstenen giriş '+str(b.get('enter'))+' · İstenen çıkış '+str(b.get('exit'))))
    if action == 'planningAccess': return planning_access(s,u,b,now)
    if action == 'personRules': return save_person_rules(s, u, b)
    if action in ['workStart', 'workEscalate', 'caseEscalate']: fail('İşi üstlenme ve aktarma kaldırıldı. Talepler ortak yönetim listesinden sonuçlandırılır.', 410)
    if action == 'lessons': return save_lessons(s, u, b, now)
    if action == 'absence':
        if any(r['userId']==u['id'] and r['type']=='absence' and r['status']=='pending' and r['data']['shiftId']==b.get('shiftId') for r in s['requests']):fail('Bu mesai için bekleyen telafi talebin var.')
        data=validate_absence(s,u,b,now)
        return new_request(s,u,'absence',data)
    if action == 'penaltyPlan':
        data=validate_penalty_plan(s,u,b,now)
        if any(r['userId']==u['id'] and r['type']=='penaltyPlan' and r['status']=='pending' and r['data']['week']==data['week'] for r in s['requests']):fail('Bu hafta için onay bekleyen ceza programın var.')
        return new_request(s,u,'penaltyPlan',data)
    if action == 'makeupPlan':
        data=validate_makeup_plan(s,u,b,now)
        if any(r['userId']==u['id'] and r['type']=='makeupPlan' and r['status']=='pending' and r['data']['week']==data['week'] for r in s['requests']):fail('Bu hafta için onay bekleyen telafi programın var.')
        return new_request(s,u,'makeupPlan',data)
    if action == 'weeklyPlan':
        data = validate_weekly_plan(s, u, b, now)
        if any(r['userId'] == u['id'] and r['type'] == 'weeklyPlan' and r['status'] == 'pending' and r['data']['week'] == data['week'] for r in s['requests']): fail('Bu hafta için bekleyen programın var. Önce sonuçlanmalı.')
        monday_selection=data['week']==monday(today) and today==monday(today)
        if not data['isChange'] and not monday_selection and not (s['rules'].get('requireCompleteWeek') and data['week']==monday(today) and not weekly_gate(s,u,now)['ready']) and now > selection_deadline(s, u, data['week']): fail('Haftalık seçim süresi doldu. Temsilci veya Osman bu hafta için ek seçim süresi verebilir.')
        if monday_selection:s.setdefault('weeklyConfirmations',{}).setdefault(u['id'],{})[data['week']]=now
        return new_request(s, u, 'weeklyPlan', data)
    if action == 'password':
        if not check_password(b.get('current', ''), u['password']): fail('Mevcut şifre yanlış.')
        u['password'] = encoded_password(b.get('password'), u); u['mustChange'] = False; notice(s,u['id'],'Şifren değiştirildi'); audit(s, u, 'password.change', {}); return {'relogin': True}
    if u.get('mustChange'): fail('Önce geçici şifreni değiştir.', 403)
    if action == 'user':
        admin(u, s)
        if not isinstance(b.get('username'), str) or not re.fullmatch(r'[a-zA-Z0-9_.-]{2,40}', b['username']): fail('Kullanıcı adı 2–40 karakter olmalı.')
        if not isinstance(b.get('name'), str) or not b['name'].strip() or len(b['name']) > 80 or b.get('kind') not in ['part', 'iskur'] or not any(t['id'] == b.get('teamId') for t in s['teams']): fail('Ad, ekip ve çalışan türünü kontrol et.')
        if any(x['username'].lower() == b['username'].lower() and x['id'] != b.get('id') for x in s['users']): fail('Kullanıcı adı kullanılıyor.')
        p = user(s, b['id']) if b.get('id') else None
        if p and p['role'] != 'employee': fail('Bu hesap çalışan düzenleme ekranından değiştirilemez.')
        if p is None:
            p = {'id': uid(), 'role': 'employee', 'active': True, 'password': encoded_password(b.get('password'), b), 'mustChange': True}; s['users'].append(p)
        p.update(name=b['name'].strip(), username=b['username'].lower(), teamId=b['teamId'], kind=b['kind'], active=b.get('active') is not False)
        if b.get('id') and b.get('password'): p.update(password=encoded_password(b['password'], p), mustChange=True)
        for t in s['teams']:
            if t.get('leadId') == p['id'] and (not p['active'] or p['teamId'] != t['id']): t['leadId'] = None
        if s['governance']['representativeId'] == p['id'] and not p['active']:
            s['governance']['representativeId'] = None
            for r in s['requests']:
                if r['status'] == 'pending' and r.get('assignedTo') == 'representative': r['assignedTo'] = 'admin'
            for c in s['cases']:
                if c['stage'] == 'representative' and c['status'] != 'resolved': c['stage'] = 'admin'; history(c, u, 'Temsilci hesabı kapatıldığı için ana yöneticiye yönlendirildi.', now)
        if isinstance(b.get('overrides'),dict):save_person_rules(s,u,{'userId':p['id'],'overrides':b['overrides']})
        if b.get('grantPlanning') is True:
            used=change_count(s,p['id'],today)
            if used>=effective_rules(s,p)['changeLimit']:s['personRules'].setdefault(p['id'],{})['changeLimit']=min(20,used+1)
            for w in [monday(today),plus(monday(today),7)]:
                s['planningExtensions'].setdefault(p['id'],{})[w]={'until':min(now+7*86400000,day_start(plus(w,7))),'grantedBy':u['id'],'at':now}
            notice(s,p['id'],'Program düzenleme hakkı tanındı','Bu hafta ve gelecek haftanın programını düzenleyebilirsin.')
        notice(s,p['id'],'Hesap bilgilerin güncellendi'); notice(s,'management','Çalışan hesabı güncellendi',p['name']); audit(s, u, 'user.save', {'userId': p['id']}); return {'ok': True}
    if action == 'rules':
        admin(u, s)
        for key, low, high in [('step', 15, 225), ('changeLimit', 0, 20), ('lateLimit', 0, 20), ('grace', 1, 60), ('penalty', 15, 600), ('partPenalty', 5, 600), ('iskurPenalty', 5, 600), ('deadlineDay', 0, 6)]:
            if not integer(b.get(key), low, high): fail('Kural değerlerini kontrol et.')
        if b['step'] not in [15, 45, 75, 225] or not re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d', str(b.get('deadlineTime', ''))): fail('Saat adımı veya son seçim saati geçersiz.')
        for key in ['step', 'changeLimit', 'lateLimit', 'grace', 'penalty', 'partPenalty', 'iskurPenalty', 'deadlineDay', 'deadlineTime']: s['rules'][key] = b[key]
        for key in ['requireQr', 'notifyEntries']: s['rules'][key] = bool(b.get(key))
        audit(s, u, 'rules.save', copy.deepcopy(s['rules'])); notice(s, 'all', 'Çalışma kuralları güncellendi'); return {'ok': True}
    if action == 'team':
        admin(u, s)
        if not isinstance(b.get('name'), str) or not b['name'].strip() or len(b['name']) > 80 or not integer(b.get('min'), 0, 100) or not integer(b.get('max'), 1, 100) or b['min'] > b['max']: fail('Ekip adını ve kişi sınırlarını kontrol et.')
        t = get_record(s, 'teams', b.get('id'))
        if t is None: t = {'id': uid(), 'leadId': None}; s['teams'].append(t)
        t.update(name=b['name'].strip(), min=b['min'], max=b['max']); notice(s,'all','Ekip bilgileri güncellendi',t['name']); audit(s, u, 'team.save', copy.deepcopy(t)); return {'ok': True}
    if action == 'holiday':
        admin(u, s)
        if not valid_date(b.get('date')) or b.get('start') not in [525, 810] or b.get('end') not in [750, 1035] or b['end'] <= b['start']: fail('Tatil aralığını kontrol et.')
        if any(h['date'] == b['date'] and h['start'] < b['end'] and h['end'] > b['start'] for h in s['holidays']): fail('Çakışan tatil zaten var.')
        h = {'id': uid(), 'date': b['date'], 'start': b['start'], 'end': b['end'], 'label': reason(b.get('reason')), 'reduce': bool(b.get('reduce'))}; s['holidays'].append(h); audit(s, u, 'holiday.add', h); notice(s, 'all', 'Tatil / kapalı gün eklendi', b['date']); return {'ok': True}
    if action in ['workStart', 'workEscalate', 'workReply', 'workAskInfo']: return work_action(s, u, action, b, now)
    if action=='dailyReport': fail('Günlük ekip raporları kaldırıldı.',410)
    if action in ['leadership', 'dailyReport', 'externalDuty', 'caseReply', 'caseResolve', 'caseDecision', 'caseEscalate', 'casePhotoRequest']: return hierarchy_action(s, u, action, b, now)
    if action == 'shift':
        if b.get('kind')=='makeup':fail('Telafi saatleri Gelemedim / Telafi talebiyle seçilir.')
        if b.get('kind') == 'normal' and s['rules']['weeklyPlanRequired']: fail('Normal mesaini haftalık program ekranından, tüm haftayı tamamlayarak gönder.')
        validate_shift(s, u, b, now=now)
        if b['kind'] == 'normal' and now > selection_deadline(s, u, monday(b['date'])): fail('Haftalık seçim süresi doldu. Temsilci veya Osman ek seçim süresi verebilir.')
        if any(r['userId'] == u['id'] and r['status'] == 'pending' and r['type'] == 'shift' and r['data']['date'] == b['date'] and r['data']['start'] < b['end'] and r['data']['end'] > b['start'] for r in s['requests']): fail('Bu saat için bekleyen talebin var.')
        return new_request(s, u, 'shift', {k: b[k] for k in ['date', 'start', 'end', 'kind']})
    if action == 'change':
        old = get_record(s, 'shifts', b.get('shiftId'))
        validate_makeup_move(old,b)
        if not old or old['userId'] != u['id'] or old['status'] == 'cancelled': fail('Çalışma bulunamadı.')
        if old['kind'] == 'normal' and s['rules']['weeklyPlanRequired']: fail('Normal mesaini haftalık program ekranından değiştir; haftalık toplam korunmalı.')
        if old['date'] < today or old['date'] == today and old['start'] <= minute_at(now) or any(a['shiftId'] == old['id'] for a in s['attendance']): fail('Başlamış çalışma değiştirilemez.')
        if change_count(s, u['id'], today) >= effective_rules(s, u)['changeLimit']: fail('Aylık değişiklik hakkın doldu. Özel durum talebi bırak.')
        if not b.get('cancel'): validate_shift(s, u, {**b, 'kind': old['kind']}, old['id'], now)
        if any(r['status'] == 'pending' and r['type'] == 'change' and r['data']['shiftId'] == old['id'] for r in s['requests']): fail('Bu çalışma için talep bekliyor.')
        before = [{k: old[k] for k in ['date', 'start', 'end', 'kind']}]
        after = [] if b.get('cancel') else [{k: b[k] for k in ['date', 'start', 'end']} | {'kind': old['kind']}]
        return new_request(s, u, 'change', {'shiftId': old['id'], 'cancel': bool(b.get('cancel')), 'date': b.get('date'), 'start': b.get('start'), 'end': b.get('end'), 'kind': old['kind'], 'makeupRequestId':old.get('makeupRequestId'), 'sourceWeek':old.get('sourceWeek'), 'beforeSlots': before, 'afterSlots': after, 'reason': optional_note(b.get('reason'))})
    if action == 'special':
        text = optional_note(b.get('reason')) or 'Özel durum değerlendirme talebi'; r = new_request(s, u, 'special', {'reason': text}); c = create_case(s, u, {'kind': 'special', 'title': 'Özel durum talebi', 'summary': text, 'requestId': r['id']}, now); r['triageCaseId'] = c['id']; return {'ok': True, 'caseId': c['id']}
    if action == 'leave':
        if not valid_date(b.get('date')): fail('İzin tarihi seç.')
        return new_request(s, u, 'leave', {'date': b['date'], 'reason': optional_note(b.get('reason'))})
    if action == 'correction':
        a = get_record(s, 'attendance', b.get('attendanceId'))
        if not a or a['userId'] != u['id']: fail('Giriş bulunamadı. Unutulan giriş için özel durum talebi bırak.')
        enter, exit_ = parse_time(b.get('enter')), parse_time(b.get('exit'))
        if exit_ <= enter or exit_ > now or date_at(enter) != a['date'] or date_at(exit_) != a['date']: fail('Aynı gün için geçmişteki geçerli giriş ve çıkış saatlerini yaz.')
        return new_request(s, u, 'correction', {'attendanceId': a['id'], 'enter': enter, 'exit': exit_, 'reason': optional_note(b.get('reason'))})
    if action == 'appeal':
        p = get_record(s, 'penalties', b.get('penaltyId'))
        if not p or p['userId'] != u['id'] or p['minutes'] <= 0: fail('Ceza bulunamadı.')
        if any(r['type'] == 'appeal' and r['data']['penaltyId'] == p['id'] and r['status'] != 'rejected' for r in s['requests']): fail('Bu ceza için itiraz var.')
        return new_request(s, u, 'appeal', {'penaltyId': p['id'], 'reason': optional_note(b.get('reason'))})
    if action == 'checkin':
        ensure_penalty_planned(s,u,now)
        requires_scan=penalty_planning(s,u,now)['requiresQrScan']
        if requires_scan and not qr_verified:fail('Ceza borcun varken giriş için QR okutmalısın.',403)
        personal = effective_rules(s, u)
        shift = get_record(s, 'shifts', b.get('shiftId'))
        if not shift or shift['userId'] != u['id'] or shift['status'] != 'approved' or shift['date'] != today: fail('Bugün için onaylı çalışma seç.')
        if minute_at(now) < shift['start'] - 30 or minute_at(now) >= shift['end']: fail('Giriş başlangıçtan en erken 30 dakika önce ve bitişten önce yapılabilir.')
        if any(a['shiftId'] == shift['id'] or a['userId'] == u['id'] and not a.get('exit') for a in s['attendance']): fail('Bu çalışma için giriş var veya açık girişin bulunuyor.')
        if (s['rules']['requireQr'] or requires_scan) and not valid_qr(s, str(b.get('code', '')).strip().upper(), now): fail('İş yerindeki güncel QR kodunu okut veya kodu yaz.')
        late = max(0, math.ceil((now - day_start(today) - shift['start'] * 60000) / 60000)); prior = late_count(s, u['id'], today)
        a = {'id': uid(), 'userId': u['id'], 'shiftId': shift['id'], 'date': today, 'kind': shift['kind'], 'enter': now, 'exit': None, 'lateMinutes': late, 'shortDelay': 0 < late <= personal['grace'], 'approved': False}; s['attendance'].append(a); audit(s, u, 'attendance.in', {'attendanceId': a['id'], 'lateMinutes': late})
        a['requiresQrScan']=requires_scan
        notice(s, default_queue(s), 'İşe giriş kaydedildi', u['name'])
        notice(s,u['id'],'İşe girişin kaydedildi',datetime.fromtimestamp(now/1000,TZ).strftime('%d.%m.%Y %H:%M'))
        if late:
            notice(s, default_queue(s), 'Gecikme kaydı', f"{u['name']} · {late} dk")
            if late > personal['grace'] or prior >= personal['lateLimit']:
                minutes = personal['shortPenalty']
                new_request(s, u, 'penalty', {'attendanceId': a['id'], 'minutes': minutes, 'reason': f'{late} dakika gecikme'})
        return {'ok': True, 'lateMinutes': late}
    if action == 'checkout':
        a = next((x for x in s['attendance'] if x['userId'] == u['id'] and not x.get('exit')), None)
        if not a: fail('Açık giriş bulunamadı.')
        requires_scan=a.get('requiresQrScan') or penalty_planning(s,u,now)['requiresQrScan']
        if requires_scan and not qr_verified:fail('Çıkış için QR kodunu yeniden okut.',403)
        if (s['rules']['requireQr'] or requires_scan) and not valid_qr(s, str(b.get('code', '')).strip().upper(), now): fail('Çıkış için iş yerindeki güncel QR kodunu yeniden okut.')
        a.update(exit=now, actualMinutes=max(0, (now-a['enter']) // 60000)); new_request(s, u, 'completion', {'attendanceId': a['id']}); audit(s, u, 'attendance.out', {'attendanceId': a['id']}); notice(s,u['id'],'Çıkışın kaydedildi','Çalışma süren yönetici onayını bekliyor.'); return {'ok': True}
    if action == 'manualPenalty':
        admin(u, s); p = user(s, b.get('userId'))
        if not integer(b.get('minutes'), 15, 60000): fail('Geçerli ceza dakikası gir.')
        entry = {'id': uid(), 'userId': p['id'], 'minutes': b['minutes'], 'reason': reason(b.get('reason')), 'at': now, 'approvedBy': u['id']}; s['penalties'].append(entry); audit(s, u, 'penalty.manual', entry); notice(s,p['id'],'Ceza onaylandı',str(entry['minutes'])+' dakika · '+entry['reason']); notice(s,'management','Ceza eklendi',p['name']+' · '+str(entry['minutes'])+' dakika'); return {'ok': True}
    if action == 'manualAttendance':
        admin(u, s); shift = get_record(s, 'shifts', b.get('shiftId'))
        if not shift or shift['status'] != 'approved': fail('Onaylı çalışma bulunamadı.')
        if any(x['shiftId'] == shift['id'] for x in s['attendance']): fail('Bu çalışma için kayıt zaten var.')
        enter, exit_ = parse_time(b.get('enter')), parse_time(b.get('exit'))
        if exit_ <= enter or exit_ > now or date_at(enter) != shift['date'] or date_at(exit_) != shift['date']: fail('Geçmişteki çalışma günü için geçerli giriş ve çıkış yaz.')
        a = {'id': uid(), 'userId': shift['userId'], 'shiftId': shift['id'], 'date': shift['date'], 'kind': shift['kind'], 'enter': enter, 'exit': exit_, 'lateMinutes': max(0, math.ceil((enter-day_start(shift['date'])-shift['start']*60000)/60000)), 'manualReason': reason(b.get('reason'))}
        credit(a, shift, u); s['attendance'].append(a); audit(s, u, 'attendance.manual', a); notice(s, shift['userId'], 'Yönetici giriş / çıkış kaydı oluşturdu', a['manualReason']); notice(s,'management','Giriş / çıkış kaydı düzeltildi',user(s,shift['userId'])['name']); return {'ok': True}
    if action == 'decision': return decide(s, u, b, now)
    fail('İşlem bulunamadı.', 404)

def parse_time(value):
    try:
        t = datetime.fromisoformat(value)
        if t.tzinfo is None: fail('Saat dilimi belirtilmeli.')
        return int(t.timestamp() * 1000)
    except (ValueError, TypeError): fail('Geçerli tarih ve saat yaz.')
def credit(a, shift, u):
    begin = day_start(a['date']); a.update(actualMinutes=max(0, (a['exit']-a['enter'])//60000), creditedMinutes=max(0, (min(a['exit'], begin+shift['end']*60000)-max(a['enter'], begin+shift['start']*60000))//60000), approved=True, approvedBy=u['id'])
    excluded=sum(max(0,min(a['exit'],begin+end*60000)-max(a['enter'],begin+start*60000))//60000 for start,end in shift.get('excusedIntervals',[]))
    a['creditedMinutes']=max(0,a['creditedMinutes']-excluded)
def add_shift(s, p, d, u, now):
    s['shifts'].append({k: d[k] for k in ['date', 'start', 'end', 'kind']} | {'id': uid(), 'userId': p['id'], 'teamId': p['teamId'], 'status': 'approved', 'approvedBy': u['id'], 'createdAt': now})
    s['shifts'][-1].update({k:d[k] for k in ['makeupRequestId','sourceWeek'] if d.get(k) is not None})
def decide(s, u, b, now):
    admin(u, s); r = get_record(s, 'requests', b.get('id'))
    if not r or r['status'] != 'pending': fail('Talep daha önce sonuçlandırılmış veya bulunamadı.', 409)
    if type(b.get('approve')) is not bool: fail('Onay veya ret seç.')
    p = user(s, r['userId']); d = r['data']; approved = b['approve']; text = optional_note(b.get('reason')); today = date_at(now)
    if approved and (not p['active'] or p['role'] != 'employee'): fail('Kapalı veya çalışan olmayan hesap için talep onaylanamaz.')
    triage = get_record(s, 'cases', r.get('triageCaseId'))
    if triage:
        if approved and needs_photo(triage): fail('İstenen güncel fotoğraf yüklenmeden onay verilemez.')
    if approved:
        if r['type']=='missingAttendance':
            shift=get_record(s,'shifts',d['shiftId'])
            if not shift or shift['status']!='approved' or any(a['shiftId']==shift['id'] for a in s['attendance']):fail('Mesai değişmiş veya giriş kaydı zaten oluşturulmuş.')
            a=dict(id=uid(),userId=p['id'],shiftId=shift['id'],date=shift['date'],kind=shift['kind'],enter=d['enter'],exit=d['exit'],lateMinutes=max(0,math.ceil((d['enter']-day_start(shift['date'])-shift['start']*60000)/60000)),manualReason='Onaylı unutulan giriş / çıkış talebi',requestId=r['id'])
            credit(a,shift,u);s['attendance'].append(a)
        if r['type']=='absence':
            plan=validate_absence(s,p,d,now,approval=True)
            original=get_record(s,'shifts',d['shiftId']);original['status']='cancelled'
            original.setdefault('excusedIntervals',[]).append([plan['absentStart'],plan['absentEnd']])
            for item in plan['remainingSlots']:add_shift(s,p,item,u,now)
            for item in plan['makeupSlots']:
                add_shift(s,p,item,u,now)
                s['shifts'][-1].update(makeupRequestId=r['id'],sourceWeek=plan['sourceWeek'])
        if r['type'] in ['weeklyPlan','penaltyPlan','makeupPlan']:
            validator=validate_makeup_plan if r['type']=='makeupPlan' else validate_penalty_plan if r['type']=='penaltyPlan' else validate_weekly_plan
            plan = validator(s, p, d, now, approval=True)
            d.setdefault('beforeSlots', plan['beforeSlots']); d.setdefault('afterSlots', plan['afterSlots'])
            for shift in s['shifts']:
                if shift['id'] in plan['baseIds']+plan.get('makeupMoveIds',[]): shift['status'] = 'cancelled'
            for item in plan['slots']+plan.get('remainingMakeup',[]): add_shift(s, p, item, u, now)
        if r['type'] == 'shift':
            if d['kind'] == 'normal' and s['rules']['weeklyPlanRequired']: fail('Bu eski tek aralıklı talep yerine çalışan tam haftalık program göndermeli.')
            validate_shift(s, p, d, now=now); add_shift(s, p, d, u, now)
        if r['type'] == 'change':
            if change_count(s, p['id'], today) >= effective_rules(s, p)['changeLimit']: fail('Değişiklik hakkı doldu; özel durum olarak değerlendir.')
            old = get_record(s, 'shifts', d['shiftId'])
            if old and old['kind'] == 'normal' and s['rules']['weeklyPlanRequired']: fail('Bu eski talep yerine çalışan tam haftalık program değişikliği göndermeli.')
            if not old or old['status'] != 'approved' or old['date'] < today or old['date'] == today and old['start'] <= minute_at(now) or any(a['shiftId'] == old['id'] for a in s['attendance']): fail('Çalışma artık değiştirilemez.')
            validate_makeup_move(old,d)
            if not d['cancel']: validate_shift(s, p, d, old['id'], now)
            old['status'] = 'cancelled'
            if not d['cancel']: add_shift(s, p, d, u, now)
        if r['type'] == 'penalty':
            if any(x.get('requestId') == r['id'] for x in s['penalties']): fail('Ceza zaten işlenmiş.')
            s['penalties'].append({'id': uid(), 'userId': p['id'], 'minutes': d['minutes'], 'reason': d['reason'], 'at': now, 'approvedBy': u['id'], 'requestId': r['id']})
        if r['type'] in ['completion', 'correction']:
            a = get_record(s, 'attendance', d['attendanceId'])
            if not a: fail('Giriş bulunamadı.')
            if r['type'] == 'correction': a.setdefault('original', {'enter': a['enter'], 'exit': a.get('exit')}); a.update(enter=d['enter'], exit=d['exit'])
            if not a.get('exit'): fail('Önce çıkış yapılmalı.')
            if a['exit'] > now: fail('Gelecekteki çıkış onaylanamaz.')
            shift = get_record(s, 'shifts', a['shiftId']); credit(a, shift, u)
            for other in s['requests']:
                if other['id'] != r['id'] and other['type'] == 'completion' and other['status'] == 'pending' and other['data']['attendanceId'] == a['id']: other.update(status='superseded', decidedAt=now, decidedBy=u['id'])
        if r['type'] == 'leave':
            maximum = target(s, p, monday(d['date']))
            if not integer(b.get('reduceMinutes'), 0, maximum): fail(f'Zorunlu süreden düşülecek dakika 0–{maximum} olmalı.')
            if any(a['userId'] == p['id'] and a['date'] == d['date'] for a in s['attendance']): fail('Bu günün girişleri var. Önce kayıt düzeltmesi yap.')
            d['reduceMinutes'] = b['reduceMinutes']
            for shift in s['shifts']:
                if shift['userId'] == p['id'] and shift['date'] == d['date'] and shift['status'] == 'approved': shift['status'] = 'cancelled'
        if r['type'] == 'appeal':
            penalty = get_record(s, 'penalties', d['penaltyId'])
            if not penalty: fail('Ceza bulunamadı.')
            s['penalties'].append({'id': uid(), 'userId': p['id'], 'minutes': -penalty['minutes'], 'reason': 'İtiraz kabulü: '+text, 'at': now, 'approvedBy': u['id'], 'reverses': penalty['id']})
        if r['type'] == 'special' and b.get('shift'):
            original = get_record(s, 'shifts', b.get('replaceId'))
            if b.get('replaceId') and (not original or original['userId'] != p['id'] or original['status'] != 'approved'): fail('Değiştirilecek çalışma yok.')
            if original and (original['date'] < today or original['date'] == today and original['start'] <= minute_at(now) or any(a['shiftId'] == original['id'] for a in s['attendance'])): fail('Başlamış çalışma değiştirilemez.')
            validate_shift(s, p, b['shift'], original['id'] if original else None, now)
            if original: original['status'] = 'cancelled'
            add_shift(s, p, b['shift'], u, now)
    r.update(status='approved' if approved else 'rejected', progress='done', decidedAt=now, decidedBy=u['id'], decidedName=u['name'], decisionNote=text)
    r.setdefault('history', []).append({'id': uid(), 'userId': u['id'], 'name': u['name'], 'at': now, 'text': ('Onaylandı' if approved else 'Reddedildi')+(': '+text if text else '')})
    if triage:
        triage.update(status='resolved', progress='done', resolution=text, resolvedAt=now, resolvedBy=u['id']); history(triage, u, ('Onaylandı' if approved else 'Reddedildi')+(': '+text if text else ''), now)
    notice(s,'management','Talep '+('onaylandı' if approved else 'reddedildi'),u['name']+' tarafından sonuçlandırıldı.\n'+r['data'].get('systemSummary',p['name']+' · '+LABELS[r['type']])); audit(s, u, 'request.decision', {'requestId': r['id'], 'approved': approved, 'note': text}); notice(s, p['id'], LABELS[r['type']]+(' onaylandı' if approved else ' reddedildi'), text); return {'ok': True}

def hierarchy_action(s, u, action, b, now):
    if action == 'leadership':
        admin(u, s); rep = user(s, b['representativeId']) if b.get('representativeId') else None
        if rep and (not rep['active'] or rep['role'] != 'employee'): fail('Temsilci aktif çalışanlar arasından seçilmeli.')
        teams = b.get('teams'); seen = set()
        if not isinstance(teams, list) or any(not isinstance(x,dict) or not isinstance(x.get('id'),str) for x in teams) or len(teams) != len(s['teams']) or len({x.get('id') for x in teams}) != len(teams): fail('Her ekibin başını belirt.')
        for t in s['teams']:
            item = next((x for x in teams if x['id'] == t['id']), None)
            if not item: fail('Ekip ataması eksik.')
            if item.get('leadId'):
                lead = user(s, item['leadId'])
                if not lead['active'] or lead['role'] != 'employee' or lead['teamId'] != t['id']: fail('Ekip başı, o ekibin aktif çalışanı olmalı.')
                if rep and rep['id'] == lead['id']: fail('Temsilci ve ekip başı farklı kişiler olmalı.')
                if lead['id'] in seen: fail('Bir kişi birden fazla ekibin başı olamaz.')
                seen.add(lead['id'])
        s['governance'].update(representativeId=rep['id'] if rep else None, specialPhotoRequired=b.get('specialPhotoRequired') is not False, mainManagerName='Osman Şimşek')
        for t in s['teams']: t['leadId'] = next(x for x in teams if x['id'] == t['id']).get('leadId') or None
        if rep:
            for r in s['requests']:
                if r['status'] == 'pending' and not r.get('escalatedAt'): r['assignedTo'] = 'representative'
            for c in s['cases']:
                if c['status'] != 'resolved' and not c.get('escalatedAt'): c['stage'] = 'representative'
        if not rep:
            for r in s['requests']:
                if r['status'] == 'pending' and r.get('assignedTo') == 'representative': r['assignedTo'] = 'admin'
            for c in s['cases']:
                if c['stage'] == 'representative' and c['status'] != 'resolved': c['stage'] = 'admin'; history(c, u, 'Temsilci atanmadığından ana yöneticiye yönlendirildi.', now)
        audit(s, u, 'governance.save', {'representativeId': rep['id'] if rep else None, 'teams': teams}); notice(s, 'all', 'Temsilci ve ekip başları güncellendi'); return {'ok': True}
    if action == 'dailyReport':
        t = next((t for t in lead_teams(s, u) if t['id'] == b.get('teamId')), None)
        if not t: fail('Yalnızca başı olduğun ekip için günlük rapor gönderebilirsin.', 403)
        if any(c['kind'] == 'daily' and c['teamId'] == t['id'] and c['date'] == date_at(now) for c in s['cases']): fail('Bugünün raporu gönderildi. Ek bilgiyi mevcut rapora yaz.')
        if b.get('result') not in ['normal', 'issue', 'support']: fail('Günlük durum seç.')
        c = create_case(s, u, {'kind': 'daily', 'teamId': t['id'], 'title': t['name']+' · '+date_at(now), 'summary': reason(b.get('summary') or ('Günlük işler tamamlandı, sorun yok.' if b['result'] == 'normal' else None)), 'result': b['result'], 'need': str(b.get('need', ''))[:2000]}, now); return {'ok': True, 'caseId': c['id']}
    if action == 'externalDuty':
        if u['role'] == 'admin': fail('Dış görev bildirimi çalışan hesabından gönderilir.')
        source = reason(b.get('source'))[:120]; c = create_case(s, u, {'kind': 'external', 'title': 'Dış görev · '+source, 'source': source, 'sourceRole': b.get('sourceRole', 'other'), 'summary': reason(b.get('summary'))}, now); return {'ok': True, 'caseId': c['id']}
    c = get_record(s, 'cases', b.get('caseId'))
    if not c or not can_view_case(s, u, c): fail('Bildirim bulunamadı.', 404)
    if c['status'] == 'resolved': fail('Bu konu sonuçlandırılmış.')
    text = optional_note(b.get('text')) if action in ['caseResolve', 'caseDecision'] else reason(b.get('text'))
    if action == 'caseReply':
        if not is_manager(s,u) and c.get('progress')!='waiting':fail('Yalnız yönetici bilgi istediğinde yanıt gönderebilirsin.',403)
        if u['id'] != c['authorId'] and not manage_case(s, u, c): fail('Bu konuda açıklama ekleme yetkin yok.', 403)
        history(c, u, text, now); audit(s, u, 'case.reply', {'caseId': c['id']}); notice(s, managers(c) if u['id'] == c['authorId'] else c['authorId'], 'Yeni açıklama', c['title']); return {'ok': True}
    if not manage_case(s, u, c): fail('Bu aşamada işlem yetkin yok.', 403)
    if action == 'casePhotoRequest':
        if len(c['photos']) >= 5: fail('Beş fotoğraf sınırına ulaşıldı.')
        c.update(photoRequiredAfter=now, photoPrompt=text, status='awaiting_photo', progress='waiting'); history(c, u, 'Güncel fotoğraf istendi: '+text, now); notice(s, c['authorId'], 'Güncel fotoğraf isteniyor', text)
    elif action == 'caseEscalate':
        if c['stage'] != 'representative': fail('Bu konu zaten Osman’a aktarılmış.')
        c.update(stage='admin', status='awaiting_photo' if needs_photo(c) else 'open', progress='escalated', escalatedAt=now); history(c, u, 'Osman Şimşek’e aktarıldı: '+text, now); notice(s, 'admin', 'Temsilciden gelen konu', c['title']+' · '+text); notice(s, c['authorId'], 'Konun Osman Şimşek’e aktarıldı', text)
    elif action == 'caseDecision':
        if c.get('requestId'): fail('Bu konu bağlı talebin onay / ret işlemiyle sonuçlandırılmalı.')
        if type(b.get('approve')) is not bool: fail('Onay veya ret seç.')
        approved = b['approve']
        if approved and needs_photo(c): fail('İstenen güncel fotoğraf gelmeden konu onaylanamaz.')
        c.update(status='resolved', progress='done', decision='approved' if approved else 'rejected', resolution=text, resolvedAt=now, resolvedBy=u['id'])
        history(c, u, ('Onaylandı' if approved else 'Reddedildi')+(': '+text if text else ''), now)
        notice(s,'management','Bildirim sonuçlandırıldı',c['title']+' · '+u['name'])
        notice(s, c['authorId'], 'Bildirimin '+('onaylandı' if approved else 'reddedildi'), text)
    elif action == 'caseResolve':
        if needs_photo(c): fail('İstenen güncel fotoğraf gelmeden konu sonuçlandırılamaz.')
        c.update(resolution=text, status='resolved', progress='done', resolvedAt=now, resolvedBy=u['id']); history(c, u, 'Sonuçlandırıldı: '+text, now)
        r = get_record(s, 'requests', c.get('requestId'))
        if r and r['status'] == 'pending': r.update(status='answered', decisionNote='Yönetici yanıtı: '+text+' (Programda değişiklik yapılmadı.)', progress='done', decidedAt=now, decidedBy=u['id'], decidedName=u['name'])
        notice(s,'management','Konu sonuçlandırıldı',c['title']+' · '+u['name'])
        notice(s, c['authorId'], 'Konun sonuçlandırıldı', text)
    else: fail('İşlem bulunamadı.', 404)
    audit(s, u, action, {'caseId': c['id']}); return {'ok': True}

def work_action(s, u, action, b, now):
    kind, ident = b.get('workKind'), b.get('workId')
    if kind not in ['request', 'case']: fail('İş türü geçersiz.')
    item = get_record(s, 'requests' if kind == 'request' else 'cases', ident)
    if not item: fail('İş bulunamadı.', 404)
    owner = item['userId'] if kind == 'request' else item['authorId']
    manager = is_manager(s, u)
    if not manager and u['id'] != owner: fail('Bu işe erişim yetkin yok.', 403)
    if (kind == 'request' and item['status'] != 'pending') or (kind == 'case' and item['status'] == 'resolved'): fail('Bu iş tamamlanmış.')
    linked = get_record(s, 'cases', item.get('triageCaseId')) if kind == 'request' else None
    work = linked or item
    queue_key = 'stage' if kind == 'case' or linked else 'assignedTo'
    text = ''
    if action != 'workReply' and not manager: fail('Yönetici yetkisi gerekli.', 403)
    if action == 'workStart':
        work.update(progress='in_progress', handledBy=u['id']); text = 'İşi üstlendi.'
    elif action == 'workEscalate':
        if work.get(queue_key) == 'admin': fail('İş zaten Osman’a aktarılmış.')
        text = 'Osman Şimşek’e aktarıldı: '+reason(b.get('text'))
        work.update(progress='escalated', escalatedAt=now); work[queue_key] = 'admin'
        notice(s, 'admin', 'Osman’a aktarılan iş', text)
        notice(s, owner, 'Konun Osman Şimşek’e aktarıldı', reason(b.get('text')))
    elif action == 'workAskInfo':
        text = 'Bilgi istendi: '+reason(b.get('text')); work['progress'] = 'waiting'
        notice(s, owner, 'Açıklaman isteniyor', reason(b.get('text')))
    elif action == 'workReply':
        if not manager and work.get('progress')!='waiting':fail('Yalnız yönetici bilgi istediğinde yanıt gönderebilirsin.',403)
        text = reason(b.get('text'))
        if u['id'] == owner and work.get('progress') == 'waiting': work['progress'] = 'in_progress'
        notice(s, work.get(queue_key, default_queue(s)) if u['id'] == owner else owner, 'Yeni açıklama', text)
    else: fail('İşlem bulunamadı.', 404)
    history(work, u, text, now)
    if linked:
        item['assignedTo'] = linked['stage']; item['progress'] = linked['progress']
    audit(s, u, 'work.'+action.removeprefix('work').lower(), {'workKind': kind, 'workId': ident, 'text': text})
    return {'ok': True, 'workKind': kind, 'workId': ident}

def view(s, u, week=None, work_mode=False):
    upgrade(s); week = week or monday(date_at())
    if u['role']=='kiosk': return {'me': public_user(u,s), 'serverTime':now_ms()}
    if not valid_date(week): fail('Hafta geçersiz.')
    work_mode=bool(work_mode and u['role']=='employee' and is_manager(s,u))
    week = monday(week); is_admin = is_manager(s, u) and not work_mode; rep = next((p for p in s['users'] if p['id'] == s['governance']['representativeId'] and p['active']), None)
    governance = copy.deepcopy(s['governance']) | {'representative': {'id': rep['id'], 'name': rep['name']} if rep else None, 'isRepresentative': is_rep(s, u), 'leadTeamIds': [t['id'] for t in lead_teams(s, u)], 'reportStatus': []}
    cases = []
    for c in s['cases']:
        if c['kind'] != 'daily' and can_view_case(s, u, c) and (not work_mode or c['authorId']==u['id']):
            item = copy.deepcopy(c); item['photos'] = [{k: v for k, v in p.items() if k not in ['key', 'file']} for p in c['photos']]; item['needsPhoto'] = needs_photo(c); cases.append(item)
    next_week = plus(monday(date_at()), 7)
    missing = [{'userId': p['id'], 'name': p['name'], **totals(s, p, next_week)} for p in s['users'] if p['active'] and p['role'] == 'employee'] if is_admin else []
    shortages = []
    if is_admin:
        # Each capacity check only visits approved shifts for that team and day.
        shifts_by_team_day = {}
        week_end = plus(week, 4)
        for shift in s['shifts']:
            if shift['status'] == 'approved' and week <= shift['date'] <= week_end:
                shifts_by_team_day.setdefault((shift['teamId'], shift['date']), []).append(shift)
        holidays_by_day = {}
        for holiday in s['holidays']:
            holidays_by_day.setdefault(holiday['date'], []).append(holiday)
        for t in s['teams']:
            if not t['min']: continue
            for d in range(5):
                for a, b in s['rules']['periods']:
                    day = plus(week, d)
                    for m in range(a, b, s['rules']['step']):
                        if any(h['date'] == day and h['start'] <= m < h['end'] for h in holidays_by_day.get(day, [])): continue
                        if sum(x['start'] <= m < x['end'] for x in shifts_by_team_day.get((t['id'], day), [])) < t['min']: shortages.append({'date': day, 'team': t['name'], 'start': a, 'end': b, 'min': t['min']}); break
    own = lambda x: is_admin or x['userId'] == u['id']
    mode_notifications=[n for n in visible_notifications(s,u) if not work_mode or n['recipient'] in ['all',u['id']]]
    read_notifications = set(s['notificationReads'].get(u['id'], []))
    from .today import today_overview
    return {'managementRecords':{'shifts':copy.deepcopy(s['shifts'])} if is_admin else {}, 'viewMode':'work' if work_mode else 'management', 'todayOverview':today_overview(s) if is_admin else None, 'debtPlanningAlerts': debt_planning_alerts(s,u), 'weeklyGate': weekly_gate(s,u), 'normalTargets': {w: target(s,u,w) for w in {monday(r['data']['date']) for r in s['requests'] if r['userId']==u['id'] and r['type']=='leave' and r['status']=='approved'} | {monday(h['date']) for h in s['holidays'] if h.get('reduce')}}, 'debtHistory': {p['id']: debt_history(s,p['id']) for p in s['users'] if p['role']=='employee' and (is_admin or p['id']==u['id'])}, 'makeupPlanning':makeup_planning(s,u), 'weeklyConfirmation':copy.deepcopy(s.get('weeklyConfirmations',{}).get(u['id'],{})), 'makeupBalance':makeup_balance(s,u,week), 'penaltyPlanning':penalty_planning(s,u), 'planningAccess': copy.deepcopy(s['planningExtensions'].get(u['id'], {})), 'planningExtensions': copy.deepcopy(s['planningExtensions']) if is_admin else {}, 'effectiveRules': effective_rules(s, u), 'personRules': copy.deepcopy(s['personRules']) if is_admin else {}, 'employeeTotals': {p['id']: totals(s, p, week) for p in s['users'] if p['role'] == 'employee'} if is_admin else {}, 'lessons': s['lessonSchedules'].get(u['id'], []), 'me': public_user(u, s), 'governance': governance, 'cases': [c for c in cases if c['kind']!='daily'], 'revision': s['revision'], 'serverTime': now_ms(), 'rules': s['rules'], 'teams': s['teams'], 'users': [public_user(p, s) if is_admin or p['id'] == u['id'] else {k: p[k] for k in ['id', 'name', 'teamId', 'kind']} for p in s['users'] if p['role'] != 'kiosk' and (p['active'] or is_admin) and (is_admin or p['role'] != 'admin' or p['id'] == u['id'])], 'shifts': [x for x in s['shifts'] if x['status'] != 'cancelled'], 'attendance': list(filter(own, s['attendance'])), 'requests': list(filter(own, s['requests'])), 'penalties': list(filter(own, s['penalties'])), 'notifications': [dict(n,read=n['id'] in read_notifications) for n in reversed(mode_notifications)], 'unreadNotifications': sum(n['id'] not in read_notifications for n in mode_notifications), 'audit': list(reversed(s['audit'][-300:])) if is_admin else [], 'holidays': s['holidays'], 'summary': totals(s, u, week), 'changesLeft': max(0, effective_rules(s, u)['changeLimit']-change_count(s, u['id'], date_at())), 'lateLeft': max(0, effective_rules(s, u)['lateLimit']-late_count(s, u['id'], date_at())), 'missing': [x for x in missing if x['planned'] < x['target']] if is_admin else [], 'teamShortages': shortages, 'deadline': deadline(s, next_week), 'legacy': s.get('legacy') if is_admin else None}
