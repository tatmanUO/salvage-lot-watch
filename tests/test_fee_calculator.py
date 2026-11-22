import unittest
from decimal import Decimal
import app
import test_platform as fixtures
from fee_calculator import calculate,DATA,DEFAULTS,ACCOUNT_DEFAULTS,cents_fee

class FeeMathTests(unittest.TestCase):
    def quote(self,**options):return calculate({'price':'3000','country':'USA','currency':'USD',**options})
    def test_verified_public_nonsecure_and_alternate_buyer_schedules(self):
        self.assertEqual(self.quote()['total'],4055)
        self.assertEqual(self.quote(payment='secure')['total'],3880)
        self.assertEqual(self.quote(buyer='licensed_preferred')['total'],3915)
        self.assertEqual(self.quote(title='clean')['total'],3973)
        self.assertEqual(self.quote(financing=True,tax='100',transport='500',broker='50')['total'],4774)
    def test_percentage_bands_and_all_table_boundaries(self):
        self.assertEqual(self.quote(price='16000',payment='secure')['fees'][0]['amount'],1200)
        self.assertEqual(self.quote(price='16000',vehicle='heavy',payment='secure')['fees'][0]['amount'],2400)
        self.assertEqual(len(DATA['schedules']),36)
        for rows in DATA['schedules'].values():
            for row in rows:
                self.assertGreaterEqual(cents_fee(Decimal(row['min_cents'])/100,rows),0)
                if row['max_cents'] is not None:self.assertGreaterEqual(cents_fee(Decimal(row['max_cents'])/100,rows),0)
        for options in ({'price':'NaN'},{'price':'-1'},{'price':'1.234'},{'country':'CAN'},{'currency':'CAD'},{'vehicle':'crashedtoys'},{'payment':'unknown'}):
            with self.assertRaises(ValueError):self.quote(**options)

class FeeAccountTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_nonsecure_default_and_private_saved_preferences(self):
        guest=self.browser();self.assertEqual(guest.get('/api/fee-settings').get_json()['settings']['payment'],'non_secure');self.assertEqual(guest.put('/api/fee-settings',json=DEFAULTS).status_code,401)
        web,uid=self.user('fees@example.test');other,oid=self.user('otherfees@example.test')
        values={**ACCOUNT_DEFAULTS,'payment':'secure','buyer':'licensed_preferred'};self.assertEqual(web.put('/api/fee-settings',json=values).status_code,200)
        self.assertEqual(web.get('/api/fee-settings').get_json()['settings'],values);self.assertEqual(other.get('/api/fee-settings').get_json()['settings'],ACCOUNT_DEFAULTS)
        response=guest.post('/api/fee-estimate',json={'price':'3000','country':'USA','currency':'USD'});self.assertEqual(response.status_code,200);self.assertEqual(response.get_json()['total'],4055)

    def test_account_cost_adjustments_validate_and_remain_private(self):
        web,uid=self.user('adjustments@example.test');other,oid=self.user('separate@example.test')
        values={**ACCOUNT_DEFAULTS,'tax':'100.25','transport':'500','broker':'20','financing':True,'title_mode':'clean','vehicle_mode':'heavy'}
        self.assertEqual(web.put('/api/fee-settings',json=values).status_code,200)
        self.assertEqual(web.get('/api/fee-settings').get_json()['settings'],values)
        self.assertEqual(other.get('/api/fee-settings').get_json()['settings'],ACCOUNT_DEFAULTS)
        for key,value in [('tax','-1'),('transport','NaN'),('financing','yes'),('title_mode','unknown')]:
            self.assertEqual(web.put('/api/fee-settings',json={**values,key:value}).status_code,400)
        self.assertEqual(web.get('/api/fee-settings').get_json()['settings'],values)
