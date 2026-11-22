"""Search cards compare the earliest published positive BIN with the current price."""
import unittest
import uuid
import app
import test_platform as fixtures
from price_history import add_initial_prices

class CardPriceTests(unittest.TestCase):
    def setUp(self):
        self.original=app.lots,app.saved,app.accounts_db
        self.name='slw_test_card_prices_'+uuid.uuid4().hex
        self.db=app.client[self.name];app.lots=self.db.lots;app.saved=self.db.saved_searches;app.accounts_db=self.db
        self.web=fixtures.PlatformTests.browser(self)
    def tearDown(self):
        app.lots,app.saved,app.accounts_db=self.original
        app.client.drop_database(self.name)
    def test_first_price_not_penultimate_price_and_unpublished_ignored(self):
        app.lots.insert_one({'_id':'1','year':2020,'make':'TOYOTA','model':'SUPRA','currency':'USD','price':3000,'bin_price_before':3500,'bin_price_changed_at':'2026-11-12'})
        for index,amount in enumerate([9000,4000,3500,3000]):
            self.db.lot_price_history.insert_one({'_id':str(index),'lot_id':'1','after':amount,'currency':'USD','observed_at':f'2026-11-{index+1:02d}','published':index>0})
        response=self.web.get('/api/lots');self.assertEqual(response.status_code,200,response.get_json())
        item=response.get_json()['items'][0];self.assertEqual(item['bin_initial_price'],4000);self.assertEqual(item['price'],3000)
    def test_no_false_reduction_currency_mismatch_missing_history_or_missing_bin(self):
        items=[{'_id':str(i),'price':price,'currency':currency,'bin_price_changed_at':'2026-11-12'} for i,(price,currency) in enumerate([(4500,'USD'),(3000,'CAD'),(None,'USD'),(1000,'USD')])]
        for item in items[:3]:self.db.lot_price_history.insert_one({'lot_id':item['_id'],'after':4000,'currency':'USD','observed_at':'2026-11-01','published':True})
        add_initial_prices(app.lots,items)
        self.assertTrue(all('bin_initial_price' not in item for item in items))
