"""Minute-based balances shared by summaries and debt history."""
def balance(owed, worked):
    return {'owed': owed, 'worked': worked, 'remaining': max(0, owed-worked)}


def debt_history(state, person_id):
    rows = []
    requests_by_id = {r['id']:r for r in state['requests']}
    names = {u['id']: u['name'] for u in state['users']}
    for penalty in state['penalties']:
        if penalty['userId'] != person_id: continue
        request = requests_by_id.get(penalty.get('requestId'), {})
        rows.append(dict(id='penalty:'+penalty['id'], kind='penalty', minutes=penalty['minutes'],
            at=request.get('decidedAt', penalty.get('at', penalty.get('createdAt', 0))),
            detail=penalty.get('reason', request.get('data', {}).get('reason', 'Ceza kaydı')),
            approvedBy=names.get(request.get('decidedBy', penalty.get('approvedBy')), 'Eski kayıt')))
    for request in state['requests']:
        if request['userId'] != person_id or request['type'] != 'absence' or request['status'] != 'approved': continue
        rows.append(dict(id='absence:'+request['id'], kind='makeup', minutes=request['data']['minutes'],
            at=request.get('decidedAt', request['createdAt']),
            detail=request['data'].get('sourceDate', '')+' · Gelinemeyen mesai',
            approvedBy=names.get(request.get('decidedBy'), 'Eski kayıt')))
    for entry in state['attendance']:
        if entry['userId'] != person_id or not entry.get('approved') or entry['kind'] not in ['penalty','makeup']: continue
        rows.append(dict(id='credit:'+entry['id'], kind=entry['kind'], minutes=-entry.get('creditedMinutes', 0),
            at=entry.get('exit') or entry['enter'], detail=entry['date']+' · Onaylanan çalışma',
            approvedBy=names.get(entry.get('approvedBy'), 'Eski kayıt')))
    # Historical entries without timestamps remain visible; never invent an approval date.
    return sorted(rows, key=lambda row: (row['at'], row['id']), reverse=True)
