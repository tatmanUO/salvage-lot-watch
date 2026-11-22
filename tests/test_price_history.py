"""Observed history, atomic publication, repeated imports and item API."""
import csv
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch
import app
from importer import publish_snapshot
from price_history import derive
from scripts.seed_price_history import seed

class PriceObservationTests(unittest.TestCase):
 def test_currency_and_availability_are_not_price_reductions(self):
  prior={'_id':'1','price':4000,'currency':'USD'}
  for after,currency,kind in [(0,'USD','became_unavailable'),(3000,'CAD','currency_change')]:
   item={'_id':'1','price':after,'currency':currency}
   event=derive(item,prior,'2026-11-11T00:00:00+00:00')
   self.assertEqual(event['kind'],kind)
   self.assertIsNone(item['bin_price_change_amount'])
   self.assertNotIn('amount',event)
  item={'_id':'1','price':4000,'currency':'USD'}
  self.assertEqual(derive(item,None,'2026-11-11T00:00:00+00:00')['kind'],'first_observation')
  same=dict(item);self.assertIsNone(derive(same,item,'2026-11-12T00:00:00+00:00'))

class PriceHistoryIntegrationTests(unittest.TestCase):
 def setUp(self):
  self.old=app.lots,app.saved,app.accounts_db
  self.db=app.client['slw_test_price_history_'+uuid.uuid4().hex]
  app.lots=self.db.lots;app.saved=self.db.saved_searches;app.accounts_db=self.db
  self.web=app.app.test_client();self.directory=tempfile.TemporaryDirectory();self.path=Path(self.directory.name)/'snapshot.csv'
 def tearDown(self):
  self.directory.cleanup();app.client.drop_database(self.db.name)
  app.lots,app.saved,app.accounts_db=self.old
 def publish(self,price,day,currency='USD'):
  with self.path.open('w',newline='') as output:
   writer=csv.writer(output);writer.writerow(['Lot number','Buy-It-Now Price','Location state','Currency Code'])
   writer.writerow(['100',price,'OR',currency])
  return publish_snapshot(app.lots,self.path,f'2026-11-{day:02d}T00:00:00+00:00')
 def test_timeline_repeat_pagination_and_failed_publication(self):
  self.publish(4000,1);self.publish(3000,2);self.publish(0,3);self.publish(2500,4);self.publish(2500,5,'CAD');self.publish(2400,6,'CAD')
  response=self.web.get('/api/lots/100/price-history');self.assertEqual(response.status_code,200)
  result=response.json;self.assertEqual(result['total'],6)
  self.assertEqual([item['kind'] for item in result['items']],['first_observation','price_change','became_unavailable','became_available','currency_change','price_change'])
  self.assertEqual([item['after'] for item in result['items']],[4000,3000,0,2500,2500,2400])
  self.assertEqual(result['items'][-1]['currency'],'CAD')
  self.assertEqual(self.publish(2400,6,'CAD')['modified'],0)
  self.assertEqual(self.web.get('/api/lots/100/price-history').json['total'],6)
  with patch.object(type(app.lots),'rename',side_effect=RuntimeError('fixture failed rename')):
   with self.assertRaises(RuntimeError):self.publish(2000,7,'CAD')
  self.assertEqual(app.lots.find_one({'_id':'100'})['price'],2400)
  self.assertEqual(self.web.get('/api/lots/100/price-history').json['total'],6)
  self.assertEqual(self.db.lot_price_history.count_documents({'published':False}),1)
  self.publish(2000,7,'CAD')
  self.assertEqual(self.web.get('/api/lots/100/price-history').json['total'],7)
  for page in ['0','bad','-1']:
   self.assertEqual(self.web.get('/api/lots/100/price-history?page='+page).status_code,400)
  self.assertEqual(self.web.get('/api/lots/100/price-history?page=2').json['items'],[])
  self.assertEqual(self.web.get('/api/lots/no-lot/price-history').status_code,404)
 def test_seed_records_known_snapshot_only_once(self):
  app.lots.insert_one({'_id':'100','price':4000,'currency':'USD'})
  self.db.inventory_metadata.insert_one({'_id':'lots','downloaded_at':'2026-11-01T00:00:00+00:00'})
  self.assertEqual(seed(app.lots),1);self.assertEqual(seed(app.lots),0)
  item=self.web.get('/api/lots/100/price-history').json['items'][0]
  self.assertEqual(item['observed_at'],'2026-11-01T00:00:00+00:00')
  self.assertEqual(item['kind'],'first_observation');self.assertEqual(item['after'],4000)
  self.assertIsNone(item['before'])
