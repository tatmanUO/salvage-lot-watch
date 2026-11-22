import unittest,uuid,csv,tempfile
from pathlib import Path
from datetime import datetime,timezone
import app
from importer import import_csv,publish_snapshot
from inventory import search,relative_cutoff

class Args(dict):
 def getlist(self,key):return [self[key]]

class InventoryHistoryTests(unittest.TestCase):
 def test_relative_timeframes_and_validation(self):
  clock=datetime(2026,3,31,19,tzinfo=timezone.utc)
  self.assertEqual(relative_cutoff('1','months',clock),'2026-02-28T20:00:00+00:00')
  q,_,_=search(Args(newly_added='true',added_count='3',added_period='weeks'),clock=clock)
  self.assertIn('first_seen_at',q);self.assertNotIn('newly_added',q)
  q,_,_=search(Args(buy_now_recent='true',bin_added_count='1',bin_added_period='days'),clock=clock)
  self.assertEqual(q['price']['$gt'],0);self.assertIn('buy_now_added_at',q)
  for args in [Args(added_count='1',added_period='days'),Args(newly_added='true',added_count='0',added_period='days'),Args(buy_now_recent='true'),Args(buy_now_recent='true',bin_added_count='1',bin_added_period='years')]:
   with self.assertRaises(ValueError):search(args)
 def test_newly_added_minutes_hours_and_saved_windows(self):
  from inventory import saved_criteria
  clock=datetime(2026,11,1,10,30,tzinfo=timezone.utc)
  for period,count,expected in [('minutes','30','2026-11-01T10:00:00+00:00'),('hours','2','2026-11-01T08:30:00+00:00')]:
   criteria={'newly_added':'true','added_count':count,'added_period':period}
   q,_,_=search(Args(criteria),clock=clock)
   self.assertEqual(q['first_seen_at'],{'$gte':expected})
   self.assertEqual(saved_criteria(criteria),criteria)
 def test_reduction_threshold_defaults_and_no_time_limit(self):
  from price_history import derive
  from inventory import saved_criteria
  lot={'_id':'1','price':3000,'currency':'USD'}
  derive(lot,{'price':4000,'currency':'USD'},'2020-01-01T00:00:00+00:00')
  self.assertEqual(lot['bin_price_change_magnitude'],1000)
  self.assertEqual(lot['bin_price_change_percent_magnitude'],25)
  for unit,default in [('amount',0),('percent',0)]:
   q,_,_=search(Args(bin_price_changed='true',bin_change_unit=unit))
   field='bin_price_change_magnitude' if unit=='amount' else 'bin_price_change_percent_magnitude'
   self.assertEqual(q[field],{'$gte':default});self.assertEqual(q['bin_price_change_amount'],{'$lt':0})
   self.assertNotIn('bin_price_changed_at',q)
  for unit,threshold in [('amount','500'),('percent','10')]:
   q,_,_=search(Args(bin_price_changed='true',bin_change_unit=unit,bin_change_min=threshold))
   field='bin_price_change_magnitude' if unit=='amount' else 'bin_price_change_percent_magnitude'
   self.assertGreaterEqual(lot[field],q[field]['$gte'])
  normalized=saved_criteria({'bin_price_changed':'true','bin_change_period':'days','bin_change_count':'1','bin_change_max':'10','bin_change_direction':'any'})
  self.assertEqual(normalized,{'bin_price_changed':'true'})
  for value in ['-1','NaN','inf']:
   with self.assertRaises(ValueError):search(Args(bin_price_changed='true',bin_change_min=value))
 def test_bin_transition_price_change_repeat_remove_and_return(self):
  db=app.client['slw_test_bin_'+uuid.uuid4().hex];lots=db.lots
  try:
   with tempfile.TemporaryDirectory() as directory:
    path=Path(directory)/'snapshot.csv'
    def write(price,extra=False):
     with path.open('w',newline='') as f:
      w=csv.writer(f);w.writerow(['Lot number','Buy-It-Now Price','Location state']);w.writerow(['100',price,'OR'])
      if extra:w.writerow(['101',3000,'OR'])
    write(0);publish_snapshot(lots,path,'2026-01-01T00:00:00+00:00')
    self.assertIsNone(lots.find_one({'_id':'100'})['buy_now_added_at'])
    write(8000);publish_snapshot(lots,path,'2026-01-02T00:00:00+00:00')
    self.assertEqual(lots.find_one({'_id':'100'})['buy_now_added_at'],'2026-01-02T00:00:00+00:00')
    write(7000,True);publish_snapshot(lots,path,'2026-01-03T00:00:00+00:00')
    self.assertEqual(lots.find_one({'_id':'100'})['buy_now_added_at'],'2026-01-02T00:00:00+00:00')
    self.assertEqual(lots.find_one({'_id':'101'})['buy_now_added_at'],'2026-01-03T00:00:00+00:00')
    repeat=publish_snapshot(lots,path,'2026-01-03T00:00:00+00:00');self.assertEqual(repeat['modified'],0)
    write(0);publish_snapshot(lots,path,'2026-01-04T00:00:00+00:00');self.assertIsNone(lots.find_one()['buy_now_added_at'])
    write(6000);publish_snapshot(lots,path,'2026-01-05T00:00:00+00:00');self.assertEqual(lots.find_one()['buy_now_added_at'],'2026-01-05T00:00:00+00:00')
  finally:app.client.drop_database(db.name)

class OptionalPriceWindowTests(unittest.TestCase):
 def test_optional_reduction_window_and_default_all_reductions(self):
  from inventory import saved_criteria
  clock=datetime(2026,11,12,12,tzinfo=timezone.utc)
  for period,count in [('minutes','30'),('hours','2'),('days','1'),('weeks','2')]:
   criteria={'bin_price_changed':'true','bin_change_recent':'true','bin_change_count':count,'bin_change_period':period}
   query,_,_=search(Args(criteria),clock=clock)
   self.assertIn('bin_price_changed_at',query);self.assertEqual(query['bin_price_change_percent_magnitude'],{'$gte':0})
   self.assertEqual(saved_criteria(criteria),criteria)
  query,_,_=search(Args(bin_price_changed='true'),clock=clock);self.assertNotIn('bin_price_changed_at',query)
  for criteria in ({'bin_change_recent':'true','bin_change_count':'1','bin_change_period':'days'},{'bin_price_changed':'true','bin_change_recent':'true','bin_change_count':'0','bin_change_period':'days'}):
   with self.assertRaises(ValueError):search(Args(criteria),clock=clock)
