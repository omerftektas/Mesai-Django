import copy
from django.test import TestCase,override_settings
from tracking import domain as d
from tracking.repository import locked_state,save_state
from .helpers import seeded,seed_database,at,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class PlanningAccessTests(TestCase):
    def setUp(self):
        self.s=seeded();self.s['rules']['weeklyPlanRequired']=True
        self.worker=d.user(self.s,'worker');self.rep=d.user(self.s,'representative')
        self.now=at('2026-10-30','20:00')
        self.plan={'week':'2026-11-02','slots':[{'date':'2026-11-02','start':525,'end':750},{'date':'2026-11-03','start':810,'end':1035}]}
        self.grant={'userId':'worker','week':'2026-11-02','until':'2026-10-31T20:00:00+03:00'}

    def test_change_allowance_does_not_silently_disable_deadline(self):
        d.mutate(self.s,self.rep,'personRules',{'userId':'worker','overrides':{'changeLimit':5}},self.now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',self.plan,self.now)

    def test_both_managers_can_open_only_selected_person_and_week(self):
        for who in ['admin','representative']:
            s=copy.deepcopy(self.s)
            d.mutate(s,d.user(s,who),'planningAccess',self.grant,self.now)
            r=d.mutate(s,d.user(s,'worker'),'weeklyPlan',self.plan,self.now)
            self.assertEqual(r['status'],'pending');self.assertFalse(s['shifts'])
            with self.assertRaises(d.DomainError):d.mutate(s,d.user(s,'other'),'weeklyPlan',self.plan,self.now)
            self.assertEqual(d.selection_deadline(s,d.user(s,'worker'),'2026-11-09'),d.deadline(s,'2026-11-09'))

    def test_extension_expires_and_can_be_revoked(self):
        d.mutate(self.s,self.rep,'planningAccess',self.grant,self.now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',self.plan,at('2026-10-31','20:01'))
        d.mutate(self.s,self.rep,'planningAccess',{'userId':'worker','week':'2026-11-02','revoke':True},self.now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',self.plan,self.now)

    def test_grant_does_not_bypass_hours_capacity_or_manager_approval(self):
        d.mutate(self.s,self.rep,'planningAccess',self.grant,self.now)
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'weeklyPlan',self.plan|{'slots':self.plan['slots'][:1]},self.now)
        r=d.mutate(self.s,self.worker,'weeklyPlan',self.plan,self.now)
        d.mutate(self.s,self.rep,'decision',{'id':r['id'],'approve':True},at('2026-10-31','21:00'))
        self.assertEqual(len(self.s['shifts']),2)

    def test_permissions_and_invalid_expirations(self):
        with self.assertRaises(d.DomainError):d.mutate(self.s,self.worker,'planningAccess',self.grant,self.now)
        for data in [self.grant|{'until':'2026-10-30T19:00:00+03:00'},self.grant|{'until':'2026-11-10T20:00:00+03:00'},self.grant|{'week':'2026-11-03'}]:
            with self.assertRaises(d.DomainError):d.mutate(self.s,self.rep,'planningAccess',data,self.now)

    def test_persistence_and_privacy(self):
        seed_database()
        with locked_state() as(site,s):d.mutate(s,d.user(s,'representative'),'planningAccess',self.grant,self.now);save_state(site,s)
        with locked_state() as(_,s):
            self.assertEqual(d.selection_deadline(s,d.user(s,'worker'),'2026-11-02'),at('2026-10-31','20:00'))
            self.assertIn('2026-11-02',d.view(s,d.user(s,'worker'))['planningAccess'])
            self.assertEqual(d.view(s,d.user(s,'other'))['planningAccess'],{})
            self.assertEqual(d.view(s,d.user(s,'worker'))['planningExtensions'],{})
            self.assertIn('worker',d.view(s,d.user(s,'representative'))['planningExtensions'])
