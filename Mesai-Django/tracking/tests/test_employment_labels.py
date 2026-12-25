from django.test import TestCase,override_settings
from tracking.models import Account
from tracking.repository import locked_state,save_state
from .helpers import seed_database,FAST_HASHERS

@override_settings(PASSWORD_HASHERS=FAST_HASHERS)
class EmploymentLabelTests(TestCase):
    def setUp(self):seed_database()
    def test_shared_table_employment_type_visible_without_private_fields(self):
        with locked_state() as(site,s):
            next(u for u in s['users'] if u['id']=='other')['kind']='iskur';save_state(site,s)
        self.client.force_login(Account.objects.get(pk='worker'))
        users=self.client.get('/api/state').json()['users']
        other=next(u for u in users if u['id']=='other')
        self.assertEqual(other['kind'],'iskur')
        self.assertEqual(set(other),{'id','name','teamId','kind'})
    def test_manager_receives_employment_types(self):
        self.client.force_login(Account.objects.get(pk='admin'))
        users=self.client.get('/api/state').json()['users']
        self.assertTrue(all(u['kind'] in ['part','iskur'] for u in users))
