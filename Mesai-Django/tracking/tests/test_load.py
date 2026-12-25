"""Application-level concurrent load; not a replacement for testing the rented VPS."""
import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from unittest import skipUnless
from unittest.mock import patch
from django.db import connection, connections
from django.test import Client, TransactionTestCase, override_settings
from tracking import domain as d
from tracking.models import Account
from tracking.repository import locked_state, save_state
from .helpers import seeded, NOW, FAST_HASHERS


@skipUnless(connection.vendor=='postgresql','Yük testi gerçek PostgreSQL bağlantılarıyla çalışır.')
@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class ApplicationLoadTests(TransactionTestCase):
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_twenty_concurrent_panels_with_thirty_accounts(self,_):
        s=seeded(); template=s['users'][-1]
        for i in range(25):
            s['users'].append(template|{'id':f'load-{i}','username':f'load-{i}','name':f'Deneme {i}'})
        for t in s['teams']:t['max']=100
        for index,u in enumerate(p for p in s['users'] if p['role']=='employee'):
            for week in range(12):
                day=d.plus('2026-08-03',week*7)
                for offset in [0,1]:
                    s['shifts'].append(dict(id=f'load-shift-{index}-{week}-{offset}',userId=u['id'],teamId=u['teamId'],date=d.plus(day,offset),start=525,end=750,kind='normal',status='approved'))
                s['requests'].append(dict(id=f'load-request-{index}-{week}',userId=u['id'],type='leave',data={'date':day,'reduceMinutes':0},status='rejected',createdAt=NOW-1000,decidedAt=NOW,assignedTo='management',history=[]))
        for i in range(3000):d.audit(s,s['users'][0],'test.history',{'index':i})
        with locked_state() as(site,_state):save_state(site,s,snapshot=False)
        clients=[]
        for u in s['users'][:20]:
            client=Client();client.force_login(Account.objects.get(pk=u['id']));clients.append(client)
        def exercise(client):
            try:
                full_times=[];small_times=[];sizes=[]
                for _ in range(2):
                    begin=time.perf_counter();full=client.get('/api/state',{'week':'2026-11-02'});full_times.append(time.perf_counter()-begin)
                    if full.status_code!=200:raise AssertionError(full.status_code)
                    token=full.json()['syncToken']
                    for _ in range(3):
                        begin=time.perf_counter();r=client.get('/api/state',{'week':'2026-11-02','since':token});small_times.append(time.perf_counter()-begin)
                        if r.status_code!=200 or not r.json().get('unchanged'):raise AssertionError(r.content[:100])
                        sizes.append(len(r.content))
                return full_times,small_times,sizes
            finally:connections.close_all()
        begin=time.perf_counter()
        with ThreadPoolExecutor(max_workers=20) as executor:results=list(executor.map(exercise,clients))
        full=[v for result in results for v in result[0]];small=[v for result in results for v in result[1]]
        def stats(values):return {'median_ms':round(statistics.median(values)*1000,1),'p95_ms':round(sorted(values)[int(len(values)*.95)-1]*1000,1),'max_ms':round(max(values)*1000,1)}
        print('MESAI_LOAD_RESULT '+json.dumps({'accounts':30,'parallel_clients':20,'historical_shifts':len(s['shifts']),'historical_requests':len(s['requests']),'audit_events':3000,'requests':len(full)+len(small),'errors':0,'full_state':stats(full),'unchanged_poll':stats(small),'unchanged_max_bytes':max(v for result in results for v in result[2]),'elapsed_s':round(time.perf_counter()-begin,2)}))
        self.assertEqual(len(full),40);self.assertEqual(len(small),120)
