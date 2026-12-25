from django.test import TestCase, override_settings
from tracking import domain as d
from .helpers import seeded, NOW, FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class SimpleDecisionTests(TestCase):
    def setUp(self):
        self.s=seeded();self.worker=d.user(self.s,'worker');self.rep=d.user(self.s,'representative');self.admin=d.user(self.s,'admin')

    def test_both_managers_can_decide_without_comment(self):
        for manager,approved in [(self.admin,True),(self.rep,False)]:
            r=d.mutate(self.s,self.worker,'leave',dict(date='2026-11-02',reason='İzin.'),NOW)
            d.mutate(self.s,manager,'decision',dict(id=r['id'],approve=approved,reduceMinutes=0),NOW+1000)
            self.assertEqual(r['status'],'approved' if approved else 'rejected')
            self.assertEqual(r['decisionNote'],'')
            self.assertEqual(r['decidedBy'],manager['id'])
            self.assertEqual(r['history'][-1]['text'],'Onaylandı' if approved else 'Reddedildi')

    def test_optional_comment_is_preserved_and_limited(self):
        r=d.mutate(self.s,self.worker,'leave',dict(date='2026-11-02',reason='İzin.'),NOW)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=False,reason='x'*2001),NOW)
        d.mutate(self.s,self.rep,'decision',dict(id=r['id'],approve=False,reason='  Yarın uygun.  '),NOW)
        self.assertEqual(r['decisionNote'],'Yarın uygun.')

    def test_shared_notifications_and_worker_cannot_decide(self):
        r=d.mutate(self.s,self.worker,'leave',dict(date='2026-11-02',reason='İzin.'),NOW)
        self.assertEqual(r['assignedTo'],'management')
        for manager in [self.rep,self.admin]:
            self.assertTrue(any(n['recipient']=='management' and n['title'].startswith('Yeni talep') for n in d.view(self.s,manager)['notifications']))
        self.assertFalse(any(n['recipient']=='management' for n in d.view(self.s,d.user(self.s,'other'))['notifications']))
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'decision',dict(id=r['id'],approve=True),NOW)

    def test_removed_actions_rejected_for_every_role(self):
        for u in [self.worker,self.rep,self.admin]:
            for action in ['workStart','workEscalate','caseEscalate']:
                with self.assertRaises(d.DomainError) as caught:d.mutate(self.s,u,action,{},NOW)
                self.assertEqual(caught.exception.status,410)

    def test_case_can_close_without_note_but_photo_still_required(self):
        result={'caseId':d.create_case(self.s,d.user(self.s,'lead'),dict(kind='external',title='Deneme',summary='Deneme'),NOW)['id']}
        d.mutate(self.s,self.rep,'caseResolve',dict(caseId=result['caseId']),NOW+1000)
        self.assertEqual(d.get_record(self.s,'cases',result['caseId'])['status'],'resolved')
        result=d.mutate(self.s,self.worker,'special',dict(reason='Talep.'),NOW)
        r=d.get_record(self.s,'cases',result['caseId'])
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.admin,'decision',dict(id=r['requestId'],approve=True),NOW)
