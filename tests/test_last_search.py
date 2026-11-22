"""Account-owned last searches survive sessions and accept only valid parameters."""
import unittest
from urllib.parse import parse_qs
import test_platform as fixtures
import app

class LastSearchTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_account_restores_across_sessions_without_changing_defaults(self):
        web,uid=self.user('lastsearch@example.com');other,oid=self.user('otherlast@example.com')
        query='?make=TESLA&model=MODEL+3&color=RED&sort=price_asc&page=2&page_size=24&view=list&inventory=archived'
        response=web.put('/api/preferences/last-search',json={'url':query});self.assertEqual(response.status_code,200,response.get_json())
        self.assertEqual(parse_qs(response.get_json()['last_search']['url'][1:])['model'],['MODEL 3'])
        fresh=self.browser();signed=fresh.post('/api/auth/signin',json={'email':'lastsearch@example.com','password':fixtures.PASSWORD})
        self.assertEqual(signed.status_code,200);self.assertEqual(signed.get_json()['last_search'],response.get_json()['last_search'])
        self.assertEqual(fresh.get('/api/session').get_json()['last_search'],response.get_json()['last_search'])
        self.assertIsNone(other.get('/api/session').get_json()['last_search'])
        self.assertEqual(self.db.users.find_one({'_id':uid})['preferences'],{})
        reset=web.put('/api/preferences/last-search',json={'url':'?sort=year_desc&view=grid&inventory=current'});self.assertEqual(reset.status_code,200)
        self.assertNotIn('make',self.db.users.find_one({'_id':uid})['last_search']['url'])
    def test_guest_permissions_csrf_and_query_validation(self):
        self.assertEqual(self.browser().put('/api/preferences/last-search',json={'url':'?make=TESLA'}).status_code,401)
        web,uid=self.user('validlast@example.com')
        self.assertEqual(web.put('/api/preferences/last-search',json={'url':'?make=TESLA'},headers={'X-CSRF-Token':'bad'}).status_code,403)
        for value in ['https://example.com','//example.com','?make=TESLA&make=FORD','?junk=x','?page=0','?view=bad','?price_min=bad','?make=TESLA#x']:
            self.assertEqual(web.put('/api/preferences/last-search',json={'url':value}).status_code,400,value)
        self.assertNotIn('last_search',self.db.users.find_one({'_id':uid}))
