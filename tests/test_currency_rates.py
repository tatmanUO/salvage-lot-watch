from datetime import timedelta
from unittest.mock import patch,MagicMock
import json
import app
import unittest
import test_platform as fixtures
from accounts import now
from currency_rates import CURRENCIES,refresh,fetch_rates

class CurrencyTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_currency_preferences_are_private_and_admin_interval_is_validated(self):
        user,uid=self.user('currency@example.test');other,oid=self.user('othercurrency@example.test')
        self.assertEqual(len(user.get('/api/currencies').get_json()['currencies']),20)
        self.assertEqual(user.put('/api/preferences/currency',json={'currency':'EUR'}).status_code,200)
        self.assertEqual(user.get('/api/currencies').get_json()['selected'],'EUR')
        self.assertEqual(other.get('/api/currencies').get_json()['selected'],'USD')
        self.assertEqual(self.web.put('/api/preferences/currency',json={'currency':'CAD'}).status_code,401)
        self.assertEqual(user.get('/api/admin/currencies').status_code,403)
        self.db.users.update_one({'_id':uid},{'$set':{'role':'admin'}})
        for value in (True,14,10081,60.5):self.assertEqual(user.put('/api/admin/currencies',json={'interval_minutes':value}).status_code,400)
        self.assertEqual(user.put('/api/admin/currencies',json={'interval_minutes':120}).status_code,200)
        self.assertEqual(user.get('/api/admin/currencies').get_json()['settings']['interval_minutes'],120)
        self.assertEqual(user.put('/api/preferences/currency',json={'currency':['EUR']}).status_code,400)

    def test_shared_cache_schedule_and_failed_update_preserve_last_good_rates(self):
        rates={code:1.5 for code,_ in CURRENCIES};rates['USD']=1
        dates={code:now().date().isoformat() for code,_ in CURRENCIES if code!='USD'}
        fetch=MagicMock(return_value=(rates,dates))
        self.assertTrue(refresh(self.db,fetch));self.assertFalse(refresh(self.db,fetch));self.assertEqual(fetch.call_count,1)
        self.db.currency_settings.update_one({'_id':'reference'},{'$set':{'next_attempt_at':now()-timedelta(seconds=1)}})
        self.assertFalse(refresh(self.db,MagicMock(side_effect=TimeoutError)))
        self.assertEqual(self.db.currency_tables.find_one({'_id':'latest'})['rates'],rates)
        self.assertIn('retained',self.db.currency_settings.find_one({'_id':'reference'})['error'])

    def test_source_validation_rejects_incomplete_or_invalid_rates(self):
        rows=[{'base':'USD','quote':code,'rate':1.5,'date':now().date().isoformat()} for code,_ in CURRENCIES if code!='USD']
        with patch('currency_rates.urlopen') as open_url:
            response=open_url.return_value.__enter__.return_value
            response.read.return_value=json.dumps(rows).encode();rates,dates=fetch_rates();self.assertEqual(len(rates),20)
            response.read.return_value=json.dumps(rows[:-1]).encode()
            with self.assertRaises(ValueError):fetch_rates()
            rows[0]['rate']=-1;response.read.return_value=json.dumps(rows).encode()
            with self.assertRaises(ValueError):fetch_rates()
