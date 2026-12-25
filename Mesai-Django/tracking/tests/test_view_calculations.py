from unittest.mock import patch
from django.test import SimpleTestCase
from tracking import domain as d
from .helpers import seeded,NOW

class ViewCalculationTests(SimpleTestCase):
    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_capacity_matches_reference_with_holidays_and_history(self,_):
        s=seeded();week='2026-11-02'
        for t in s['teams']:t['min']=1
        for i in range(80):
            s['shifts'].append(dict(id=f's-{i}',userId='worker',teamId=s['teams'][i%4]['id'],date=d.plus(week,(i%8)-2),start=525+(i%3)*15,end=750,kind='normal',status='cancelled' if i%5==0 else 'approved'))
        s['holidays'] += [dict(id='partial',date=week,start=525,end=570,label='Test',reduce=False),dict(id='full',date=d.plus(week,1),start=525,end=1035,label='Test',reduce=False)]
        expected=[]
        for team in s['teams']:
            for day_offset in range(5):
                for start,end in s['rules']['periods']:
                    day=d.plus(week,day_offset)
                    for minute in range(start,end,s['rules']['step']):
                        if any(h['date']==day and h['start']<=minute<h['end'] for h in s['holidays']):continue
                        count=sum(x['status']=='approved' and x['teamId']==team['id'] and x['date']==day and x['start']<=minute<x['end'] for x in s['shifts'])
                        if count<team['min']:
                            expected.append(dict(date=day,team=team['name'],start=start,end=end,min=team['min']));break
        self.assertEqual(d.view(s,d.user(s,'admin'),week)['teamShortages'],expected)
        self.assertEqual(d.view(s,d.user(s,'worker'),week)['teamShortages'],[])

    @patch('tracking.domain.now_ms',return_value=NOW)
    def test_notification_counts_preserve_visibility_and_read_state(self,_):
        s=seeded();d.notice(s,'worker','Kişisel');d.notice(s,'all','Herkese');d.notice(s,'management','Yönetime')
        own=s['notifications'][0]['id'];s['notificationReads']['worker']=[own,own,'old-id']
        data=d.view(s,d.user(s,'worker'),'2026-11-02')
        self.assertEqual(len(data['notifications']),2);self.assertEqual(data['unreadNotifications'],1)
        self.assertTrue(next(n for n in data['notifications'] if n['id']==own)['read'])
