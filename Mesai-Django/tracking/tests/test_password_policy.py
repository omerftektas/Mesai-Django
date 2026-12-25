import json
from django.test import TestCase
from django.contrib.auth.hashers import check_password
from tracking import domain as d
from tracking.repository import locked_state,save_state
from .helpers import seed_database

class SimplePasswordTests(TestCase):
    def test_short_numeric_password_allowed_but_empty_rejected(self):
        hashed=d.encoded_password('1234',{'name':'Ali','username':'ali'})
        self.assertTrue(check_password('1234',hashed))
        self.assertNotEqual(hashed,'1234')
        self.assertTrue(check_password('x',d.encoded_password('x')))
        for value in ['',None,'x'*201]:
            with self.assertRaises(d.DomainError):d.encoded_password(value)

    def test_short_password_logs_in_and_auth_stays_required(self):
        seed_database()
        with locked_state() as(site,s):
            d.user(s,'worker')['password']=d.encoded_password('1234')
            save_state(site,s)
        self.assertEqual(self.client.get('/api/state').status_code,401)
        r=self.client.post('/api/login',json.dumps({'username':'worker','password':'1234'}),content_type='application/json',HTTP_X_MESAI_REQUEST='1')
        self.assertEqual(r.status_code,200)
        self.assertEqual(self.client.get('/api/state').json()['me']['id'],'worker')
