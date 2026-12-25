"""Native employee-management edits, using the existing scheduling and credit rules."""
import copy
import math
from datetime import datetime
from . import domain as d


def save_record(state,actor,body,now):
    d.admin(actor,state)
    collection=body.get('collection')
    if not isinstance(collection,str) or collection not in ['shifts','attendance','penalties']:d.fail('Kayıt türü geçersiz.')
    person=d.user(state,body.get('userId'))
    if person['role']!='employee':d.fail('Çalışan hesabı seç.')
    ident=body.get('id')
    if ident is not None and (not isinstance(ident,str) or not ident):d.fail('Kayıt kimliği geçersiz.')
    old=d.get_record(state,collection,ident) if ident else None
    if ident and (old is None or old['userId']!=person['id']):d.fail('Bu çalışana ait kayıt bulunamadı.',404)
    if old is not None and (not isinstance(body.get('expected'),dict) or body['expected']!=old):d.fail('Bu kayıt başka bir işlemde değişti. Kapatıp yeniden aç.',409)
    data=body.get('values')
    if not isinstance(data,dict):d.fail('Düzenleme bilgileri geçersiz.')
    before=copy.deepcopy(old)
    item=copy.deepcopy(old) if old is not None else dict(id=d.uid(),userId=person['id'])
    if collection=='shifts':
        if not d.valid_date(data.get('date')) or data.get('kind') not in ['normal','penalty','makeup'] or data.get('status') not in ['approved','cancelled']:d.fail('Gün, tür ve durumu kontrol et.')
        if not d.integer(data.get('start'),0,1439) or not d.integer(data.get('end'),1,1440) or data['end']<=data['start']:d.fail('Başlangıç ve bitiş saatini kontrol et.')
        if any(a['shiftId']==item['id'] for a in state['attendance']):d.fail('Giriş kaydı bulunan mesai için giriş / çıkış düzeltmesini kullan.')
        item.update(teamId=person['teamId'],date=data['date'],start=data['start'],end=data['end'],kind=data['kind'],status=data['status'])
        if item['status']=='approved':
            # Managers can correct historical records; normal working-hour rules still apply.
            d.validate_shift(state,person,item,exclude=item['id'],now=d.day_start(item['date']),minute_precision=item['kind']=='makeup')
            if item['kind']=='makeup':
                temporary={**state,'shifts':[s for s in state['shifts'] if s['id']!=item['id']]}
                if item['end']-item['start']>d.makeup_planning(temporary,person,now)['unplanned']:d.fail('Telafi borcundan fazla saat yazılamaz.')
                item.setdefault('sourceWeek',d.monday(item['date']))
            item['approvedBy']=actor['id']
        item.setdefault('createdAt',now)
    elif collection=='attendance':
        shift=d.get_record(state,'shifts',data.get('shiftId'))
        if not shift or shift['userId']!=person['id'] or shift['status']!='approved':d.fail('Çalışanın onaylı mesaisini seç.')
        if old and old['shiftId']!=shift['id']:d.fail('Mevcut giriş kaydının mesaisi değiştirilemez.')
        if any(a['id']!=item['id'] and a['shiftId']==shift['id'] for a in state['attendance']):d.fail('Bu mesainin giriş kaydı zaten var.',409)
        enter=d.parse_time(data.get('enter'));exit_=d.parse_time(data['exit']) if data.get('exit') else None
        if type(data.get('approved')) is not bool:d.fail('Çalışma onayını seç.')
        if enter>now or d.date_at(enter)!=shift['date'] or exit_ is not None and (exit_<enter or exit_>now or d.date_at(exit_)!=shift['date']):d.fail('Giriş / çıkış mesai gününde ve geçmişte olmalı.')
        if exit_ is None and any(a['id']!=item['id'] and a['userId']==person['id'] and not a.get('exit') for a in state['attendance']):d.fail('Çalışanın açık giriş kaydı var.')
        if old:item.setdefault('original',dict(enter=old['enter'],exit=old.get('exit')))
        item.update(shiftId=shift['id'],date=shift['date'],kind=shift['kind'],enter=enter,exit=exit_,approved=data['approved'],lateMinutes=max(0,math.ceil((enter-d.day_start(shift['date'])-shift['start']*60000)/60000)),manualReason='Çalışan yönetiminden düzenlendi')
        item['shortDelay']=0<item['lateMinutes']<=d.effective_rules(state,person)['grace']
        if item['approved']:
            if exit_ is None:d.fail('Onay için çıkış saatini de gir.')
            d.credit(item,shift,actor)
        else:item.update(creditedMinutes=0,approvedBy=None)
    else:
        minutes=data.get('minutes')
        if not d.integer(minutes,-60000,60000) or not minutes:d.fail('Ceza veya düzeltme süresi sıfırdan farklı, en fazla 60000 dakika olmalı.')
        item.update(minutes=minutes,reason=d.reason(data.get('reason')),approvedBy=actor['id'])
        item.setdefault('at',now)
    item.update(updatedAt=now,updatedBy=actor['id'])
    if old is not None:old.clear();old.update(item)
    else:state[collection].append(item)
    labels={'shifts':'Çalışma programı','attendance':'Giriş / çıkış','penalties':'Ceza kaydı'}
    def summary(record):
        if record is None:return 'Yeni kayıt'
        if collection=='shifts':return f"{record['date']} {record['start']//60:02d}:{record['start']%60:02d}–{record['end']//60:02d}:{record['end']%60:02d} · { {'normal':'Normal mesai','penalty':'Ceza','makeup':'Telafi'}.get(record['kind'],record['kind'])} · {'Onaylı' if record['status']=='approved' else 'İptal'}"
        if collection=='penalties':return f"{record['minutes']} dk · {record['reason']}"
        stamp=lambda value:datetime.fromtimestamp(value/1000,d.TZ).strftime('%d.%m.%Y %H:%M') if value is not None else 'Yok'
        return f"{record['date']} · Giriş: {stamp(record['enter'])} · Çıkış: {stamp(record.get('exit'))} · {'Onaylı' if record['approved'] else 'Onay bekliyor'}"
    detail=f"{person['name']} · {actor['name']} düzenledi.\nÖnce: {summary(before)}\nYeni: {summary(item)}"
    d.audit(state,actor,'management.'+collection,dict(userId=person['id'],id=item['id'],before=before,after=copy.deepcopy(item)))
    d.notice(state,person['id'],labels[collection]+' yönetici tarafından güncellendi',detail)
    d.notice(state,'management',labels[collection]+' düzenlendi',detail)
    return dict(ok=True,id=item['id'])
