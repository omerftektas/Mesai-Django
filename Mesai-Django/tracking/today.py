"""Today's approved shifts, reported absence, and actual attendance."""
from . import domain as d

def today_overview(state, now=None):
    now=d.now_ms() if now is None else now
    today=d.date_at(now);minute=d.minute_at(now)
    users={u['id']:u for u in state['users'] if u['active'] and u['role']=='employee'}
    attendance={a['shiftId']:a for a in state['attendance']}
    rows=[]
    for shift in sorted(state['shifts'],key=lambda x:(x['date'],x['start'])):
        if shift['date']!=today or shift['status']!='approved' or shift['userId'] not in users: continue
        person=users[shift['userId']];a=attendance.get(shift['id'])
        leave=any(r['userId']==person['id'] and r['type']=='leave' and r['status']=='approved' and r['data']['date']==today for r in state['requests'])
        status='excused' if leave else 'left' if a and a.get('exit') else 'inside' if a else 'expected' if minute<shift['start'] else 'missing'
        rows.append(dict(shiftId=shift['id'],userId=person['id'],name=person['name'],teamId=shift['teamId'],start=shift['start'],end=shift['end'],kind=shift['kind'],status=status,enter=a.get('enter') if a else None,exit=a.get('exit') if a else None,lateMinutes=a.get('lateMinutes',0) if a else 0))
    # Approved leave/absence remains visible even if its original shift was cancelled.
    for r in state['requests']:
        if r['userId'] not in users or r['status']!='approved' or r['type'] not in ['leave','absence']: continue
        data=r['data'];day=data.get('sourceDate') if r['type']=='absence' else data.get('date')
        if day!=today: continue
        person=users[r['userId']]
        if r['type']=='leave' and any(x['userId']==person['id'] and x['status']=='excused' for x in rows):continue
        rows.append(dict(userId=person['id'],name=person['name'],teamId=person['teamId'],start=data.get('absentStart'),end=data.get('absentEnd'),kind='absence',status='excused',enter=None,exit=None,lateMinutes=0))
    counts={key:len({x['userId'] for x in rows if x['status']==key}) for key in ['expected','missing','inside','left','excused']}
    counts['late']=len({x['userId'] for x in rows if x['lateMinutes']>0})
    return dict(date=today,rows=rows,counts=counts)
