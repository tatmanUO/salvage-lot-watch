"""Pure, table-driven grammar contracts, independent of Mongo or a network."""
import json
import unittest
from datetime import datetime, timezone
from search_parser import parse_search
from inventory import saved_criteria, search

REF={'makes':['SUBARU','TESLA','FORD','TOYOTA'], 'models':[
 {'make':'TESLA','model':'MODEL X','aliases':['modelx']},
 {'make':'TOYOTA','model':'TACOMA'}, {'make':'SUBARU','model':'WRX'},
 {'make':'SUBARU','model':'IMPREZA'}, {'make':'FORD','model':'F150','aliases':['f 150']}],
 'locations':[{'city':'EUGENE','state':'OR','zip':'97402'},
 {'city':'SPRINGFIELD','state':'OR','zip':'97477'}, {'city':'SPRINGFIELD','state':'MO','zip':'65801'}],
 'yards':['OR - EUGENE']}
CLOCK=datetime(2026,11,12,2,tzinfo=timezone.utc)  # Still Nov 11 in Oregon.

class ParserTests(unittest.TestCase):
 def parse(self,text):return parse_search(text,REF,now=CLOCK)
 def test_table(self):
  cases=[
   ('Find me 2002 to 2003 Subaru WRX cars in Eugene, Oregon that have a Buy It Now',
    {'variant':'SUBARU_WRX','make':'SUBARU','year_min':'2002','year_max':'2003','city':'EUGENE','state':'OR','vehicle_type':'V','buy_now':'true'}, True),
   ('2017–2020 Tesla Model X within 250 miles of 97405, rear damage only, keys present, Buy It Now under $8k',
    {'model':'MODEL X','make':'TESLA','year_min':'2017','year_max':'2020','radius':'250','zip':'97405','damage':'REAR END','keys':'present','buy_now':'true','price_max_exclusive':'8000'}, True),
   ('F-150 Lightning within 100 miles of 02108, under 50,000 miles, closest first',
    {'variant':'FORD_F150_LIGHTNING','make':'FORD','radius':'100','zip':'02108','odometer_unit':'miles','odometer_max_exclusive':'50000','sort':'nearest'}, True),
   ('2018 or newer Toyota Tacoma in OR or WA, no flood damage',
    {'model':'TACOMA','make':'TOYOTA','year_min':'2018','state':json.dumps(['OR','WA']),'exclude_damage':'WATER/FLOOD'},True),
   ('Buy it now tesla within 250 miles of 97401',{'make':'TESLA','radius':'250','zip':'97401','buy_now':'true'},True),
   ('Tesla in Eugene, OR with a sale date',{'make':'TESLA','city':'EUGENE','state':'OR','has_sale_date':'true'},True),
   ('Tesla Buy It Now added recently',{'make':'TESLA','buy_now_recent':'true','bin_added_count':'1','bin_added_period':'days'},True),
   ('Tesla newly added',{'make':'TESLA','newly_added':'true','added_count':'1','added_period':'days'},True),
   ('Tesla Buy it Now added in the last week',{'make':'TESLA','buy_now_recent':'true','bin_added_count':'1','bin_added_period':'weeks'},True),
   ('Tesla reverse order',{'make':'TESLA','reverse':'true'},True),
   ('Tesla 4 cylinders wholesale only',{'make':'TESLA','cylinders':'4','wholesale':'true'},True),
   ('Tesla Buy It Now price dropped by $500',{'make':'TESLA','bin_price_changed':'true','bin_change_min':'500','bin_change_unit':'amount'},True),
   ('Tesla Buy It Now price increased by 10%',{'make':'TESLA'},False),
   ('Subaru WRX in Springfield',{'variant':'SUBARU_WRX','make':'SUBARU'},False),
   ('Tesla under $8k',{'make':'TESLA'},False),
   ('Buy It Now under $8k or current bid under $5k',{'price_max_exclusive':'8000','buy_now':'true','current_bid_max_exclusive':'5000'},False),
   ('keys present and no keys',{'keys':'present'},False),
   ('Tesla with leather seats',{'make':'TESLA'},False),
   ('Subaru WRX STI',{'variant':'SUBARU_WRX_STI','make':'SUBARU'},True),
   ('rear or side damage',{'damage':json.dumps(['REAR END','SIDE'])},True),
   ('keys present or rear damage',{'keys':'present','damage':'REAR END'},False),
   ('keys unknown',{'keys':'unknown'},True),
   ('Buy It Now up to $8,000',{'price_max':'8000','buy_now':'true'},True),
   ('current bid at least 8k',{'current_bid_min':'8000'},True),
   ('estimated retail value between 8k and 12k',{'estimated_value_min':'8000','estimated_value_max':'12000'},True),
   ('under 50000 km',{},False),
   ('auction tomorrow',{'sale_date_from':'2026-11-12','sale_date_to':'2026-11-12'},True),
   ('auction today',{'sale_date_from':'2026-11-11','sale_date_to':'2026-11-11'},True),
   ('auction on 2026-11-14',{'sale_date_from':'2026-11-14','sale_date_to':'2026-11-14'},True),
   ('after 2018 Toyota',{'make':'TOYOTA','year_min':'2019'},True),
   ('within 100 miles of Eugene, Oregon',{'radius':'100','zip':'97402'},True),
   ('Toyota or Tesla',{'make':json.dumps(['TOYOTA','TESLA'])},True),
   ('Buy It Now between 1999 and 2000',{'price_min':'1999','price_max':'2000','buy_now':'true'},True),
   ('in ZIP 01001',{'zip':'01001'},True),
   ('newly added in the last 3 months',{'newly_added':'true','added_count':'3','added_period':'months'},True),
   ('Buy It Now added in the last 1 day',{'buy_now_recent':'true','bin_added_count':'1','bin_added_period':'days'},True),
   ('lowest mileage first',{'sort':'odometer_asc'},True),
  ]
  for text,expected,ready in cases:
   with self.subTest(text=text):
    draft=self.parse(text);self.assertEqual(draft['filters'],expected,draft)
    self.assertEqual(draft['ready'],ready,draft)
    if not ready:self.assertTrue(draft['unresolved'] or draft['conflicts'])
    self.assertEqual(saved_criteria(draft['filters']),draft['filters'])
 def test_radius_is_visible_in_interpretation(self):
  result=self.parse('Buy it now tesla within 250 miles of 97401')
  self.assertTrue(any('250 miles' in text for text in result['interpretations']))

 def test_invalid_and_unknown(self):
  for value in [None,{},'', 'x'*1201,'hello\x00']:
   with self.subTest(value=str(value)[:20]),self.assertRaises(ValueError):self.parse(value)
  self.assertFalse(self.parse('warp drive with invisible paint')['ready'])
  self.assertFalse(self.parse('2003 to 2002 Subaru')['ready'])
  self.assertFalse(self.parse('buy it now between 9000 and 8000')['ready'])
 def test_ambiguous_and_leading_zero(self):
  result=self.parse('Subaru WRX in Springfield')
  self.assertEqual(result['unresolved'][0]['options'],['SPRINGFIELD, MO','SPRINGFIELD, OR'])
  self.assertEqual(self.parse('within 10 miles of 01001')['filters']['zip'],'01001')
 def test_incomplete_policy_and_strict_bounds(self):
  class Args(dict):
   def getlist(self,k):return [self[k]]
  query,_,_=search(Args(price_max_exclusive='8000',buy_now='true',has_sale_date='true',exclude_city='EUGENE'))
  self.assertEqual(query['price'],{'$lt':8000,'$gt':0})
  self.assertEqual(query['city'],{'$nin':['EUGENE']})
  self.assertIn('$nor',query)
  self.assertEqual(query['sale_date'],{'$type':'string','$ne':''})

if __name__=='__main__':unittest.main()
