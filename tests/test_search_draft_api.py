"""Mongo-backed drafts use the same matching, saved criteria and alert rules."""
import unittest,uuid
from unittest.mock import patch
from datetime import timedelta
import app
from geo import now,iter_matches
from search_parser import parse_search

class DraftAPITests(unittest.TestCase):
 def setUp(self):
  self.old=app.lots,app.saved,app.accounts_db
  self.db=app.client['slw_test_draft_'+uuid.uuid4().hex]
  app.lots=self.db.lots;app.saved=self.db.saved_searches;app.accounts_db=self.db
  self.web=app.app.test_client();self.web.environ_base['HTTP_X_CSRF_TOKEN']=self.web.get('/api/session').json['csrf']
  base={'make':'SUBARU','year':2002,'model_group':'IMPREZA','model':'IMPREZA','city':'EUGENE','state':'OR','zip':'97402','country':'USA','vehicle_type':'V','price':4000,'damage':'REAR END','sale_date':'2026-11-15','yard_number':'1','details':{'Vehicle':{'Trim':'WRX','Has Keys-Yes or No':'YES'}}}
  rows=[{'_id':'1',**base},{'_id':'2',**base,'details':{'Vehicle':{'Trim':'2.5I','Has Keys-Yes or No':'NO'}}}, {'_id':'3',**base,'details':{'Vehicle':{'Trim':'WRX STI'}}}, {'_id':'4',**base,'price':0}, {'_id':'5',**base,'model':'INCOMPLETE'}, {'_id':'6',**base,'details':{'Vehicle':{'Trim':'INCOMPLETE'}}}]
  app.lots.insert_many(rows)
  self.db.zip_cache.insert_one({'_id':'97402','coordinates':[44.05,-123.1],'expires_at':now()+timedelta(days=1)})
  self.db.zip_cache.insert_one({'_id':'00000','missing':True,'expires_at':now()+timedelta(days=1)})
 def tearDown(self):
  app.client.drop_database(self.db.name);app.lots,app.saved,app.accounts_db=self.old
 def draft(self,text):
  response=self.web.post('/api/search-draft',json={'text':text});self.assertEqual(response.status_code,200,response.json);return response.json
 def test_wrx_manual_saved_and_alert_parity(self):
  draft=self.draft('Find me 2002 to 2003 Subaru WRX cars in Eugene, Oregon that have a Buy It Now')
  self.assertTrue(draft['ready'],draft)
  criteria=draft['filters'];result=self.web.get('/api/lots',query_string=criteria).json
  self.assertEqual({x['lot_number'] for x in result['items']},{'1','3'})
  saved=self.web.post('/api/saved-searches',json={'name':'WRX draft','criteria':criteria});self.assertEqual(saved.status_code,201)
  reopened=self.web.get('/api/saved-searches/'+saved.json['id']).json
  manual=self.web.get('/api/lots',query_string=reopened['criteria']).json
  self.assertEqual(result['items'],manual['items'])
  self.assertEqual({x['_id'] for x in iter_matches(app.lots,self.db,criteria)},{'1','3'})
  self.assertNotIn('text',reopened)
 def test_new_filters_draft_manual_saved_and_alert_parity(self):
  app.lots.update_many({}, {'$set':{'color':'WHITE','sale_status':'ON APPROVAL','title_state':'ON','document_type':'PERMIT SALVAGE','make_offer':False,'odometer':60000}})
  app.lots.update_one({'_id':'1'},{'$set':{'color':'BLACK','sale_status':'PURE SALE','title_state':'OR','document_type':'CERTIFICATE OF TITLE','make_offer':True,'odometer':40000}})
  draft=self.draft('black Subaru WRX with make an offer eligible, pure sale, document state Oregon, document type Certificate Of Title, under 50k miles, Buy It Now up to $5000')
  self.assertTrue(draft['ready'],draft)
  result=self.web.get('/api/lots',query_string=draft['filters']).json
  self.assertEqual({x['lot_number'] for x in result['items']},{'1'})
  saved=self.web.post('/api/saved-searches',json={'name':'Complete natural draft','criteria':draft['filters']})
  self.assertEqual(saved.status_code,201)
  restored=self.web.get('/api/saved-searches/'+saved.json['id']).json['criteria']
  self.assertEqual({x['_id'] for x in iter_matches(app.lots,self.db,restored)},{'1'})

 def test_zero_result_is_valid_and_keys_unknown_not_present(self):
  draft=self.draft('2003 Subaru WRX in Eugene, Oregon with Buy It Now')
  self.assertTrue(draft['ready']);self.assertEqual(self.web.get('/api/lots',query_string=draft['filters']).json['total'],0)
  unknown=self.web.get('/api/lots?keys=unknown').json
  self.assertEqual({x['lot_number'] for x in unknown['items']},{'3'})
  present=self.web.get('/api/lots?keys=present&buy_now=true&price_max_exclusive=4000').json
  self.assertEqual(present['total'],0) # Price exactly 4000 excluded, unlike up to.
 def test_location_service_failure_and_input_validation(self):
  from geo import LocationError
  with patch('geo.resolve_zip',side_effect=LocationError('ZIP lookup is temporarily unavailable.',503)):
   draft=self.draft('Subaru within 100 miles of 97402');self.assertFalse(draft['ready']);self.assertIn('temporarily',draft['unresolved'][0]['message'])
  self.assertFalse(self.draft('Subaru within 100 miles of 00000')['ready'])
  for body in [{},{'text':None},{'text':'x'*1201},{'text':'Tesla','filters':{}}]:
   self.assertEqual(self.web.post('/api/search-draft',json=body).status_code,400)
  self.assertEqual(app.app.test_client().post('/api/search-draft',json={'text':'Tesla'}).status_code,403)
 def test_radius_locations_exclusion_and_saved_parity(self):
  app.lots.insert_one({'_id':'7','city':'PORTLAND','state':'OR','zip':'97402','yard_number':'2','make':'TOYOTA'})
  response=self.web.get('/api/lots?zip=97402&radius=100&sort=nearest&exclude_city=EUGENE').json
  self.assertEqual(response['total'],1)
  self.assertEqual({x['city'] for x in response['locations']},{'EUGENE','PORTLAND'})
  self.assertEqual({x['_id'] for x in iter_matches(app.lots,self.db,{'zip':'97402','radius':'100','exclude_city':'EUGENE'})},{'7'})
 def test_radius_city_picker_survives_include_exclude_and_other_filters(self):
  app.lots.insert_one({'_id':'7','city':'PORTLAND','state':'OR','zip':'97402','yard_number':'2','make':'TOYOTA','model_group':'SUPRA'})
  query={'zip':'97402','radius':'250','sort':'nearest','city':'EUGENE'}
  result=self.web.get('/api/lots',query_string=query).json
  self.assertEqual({x['city'] for x in result['locations']},{'EUGENE','PORTLAND'})
  self.assertTrue(all(x['city']=='EUGENE' for x in result['items']))
  result=self.web.get('/api/lots',query_string={**query,'city':'EUGENE,PORTLAND'}).json
  self.assertIn('PORTLAND',{x['city'] for x in result['items']})
  result=self.web.get('/api/lots',query_string={**query,'city':'','exclude_city':'EUGENE','make':'TOYOTA'}).json
  self.assertEqual({x['city'] for x in result['locations']},{'EUGENE','PORTLAND'})
  self.assertEqual({x['city'] for x in result['items']},{'PORTLAND'})
  self.assertEqual({x['_id'] for x in iter_matches(app.lots,self.db,{**query,'city':'PORTLAND'})},{'7'})

 def test_radius_origin_remains_visible_without_matching_yards(self):
  self.db.zip_cache.update_one({'_id':'97402'},{'$set':{'city':'EUGENE','state':'OR'}})
  result=self.web.get('/api/lots?zip=97402&radius=250&sort=nearest&state=WA').json
  self.assertEqual(result['total'],0)
  self.assertEqual(result['locations'][0]['city'],'EUGENE')
  self.assertTrue(result['locations'][0]['is_origin'])
  self.assertEqual(result['locations'][0]['lots'],0)

 def test_variant_sti_and_lightning_boundaries(self):
  self.assertEqual({x['lot_number'] for x in self.web.get('/api/lots?variant=SUBARU_WRX_STI').json['items']},{'3'})
  app.lots.insert_many([{'_id':'8','make':'FORD','model_group':'F150','model':'F150','details':{'Vehicle':{'Trim':'LIGHTNING XLT'}}}, {'_id':'9','make':'FORD','model_group':'F150','model':'F150','details':{'Vehicle':{'Trim':'SVT LIGHTNING'}}}])
  self.assertEqual({x['lot_number'] for x in self.web.get('/api/lots?variant=FORD_F150_LIGHTNING').json['items']},{'8'})

 def test_reverse_order_and_document_labels(self):
  forward=self.web.get('/api/lots?sort=lot&page_size=100').json
  backward=self.web.get('/api/lots?sort=lot&reverse=true&page_size=100').json
  self.assertEqual([x['lot_number'] for x in backward['items']],list(reversed([x['lot_number'] for x in forward['items']])))
  self.assertEqual(forward['total'],backward['total'])
  self.assertEqual(self.web.get('/api/lots?reverse=oops').status_code,400)
  saved=self.web.post('/api/saved-searches',json={'name':'Reverse','criteria':{'reverse':'true'}})
  self.assertEqual(saved.json['criteria'],{'reverse':'true'})
  from locations import document_labels,title_group
  labels=document_labels([('RS','MN'),('RS','ZZ'),('DV','CA'),('BP','WI')])
  self.assertIn('Salvage title',labels['RS']);self.assertIn('Unverified',labels['RS'])
  self.assertEqual(title_group('DV','CA'),'CLEAN TITLE')
  self.assertEqual(title_group('DV','ZZ'),'OTHER / UNCLASSIFIED')
  self.assertEqual(title_group('BP','WI'),'NON-REPAIRABLE')

 def test_display_distance_does_not_filter_or_persist(self):
  plain=self.web.get('/api/lots').json
  located=self.web.get('/api/lots?distance_zip=97402').json
  self.assertEqual(located['total'],plain['total'])
  self.assertEqual([x['lot_number'] for x in located['items']],[x['lot_number'] for x in plain['items']])
  self.assertTrue(all(x['distance_miles']==0 for x in located['items']))
  saved=self.web.post('/api/saved-searches',json={'name':'Display origin','criteria':{'distance_zip':'97402','make':'SUBARU'}})
  self.assertEqual(saved.json['criteria'],{'make':'SUBARU'})
  self.assertEqual(self.web.get('/api/lots?distance_zip=1234').status_code,400)
  with patch('geo.resolve_zip',side_effect=__import__('geo').LocationError('Lookup unavailable',503)):
   result=self.web.get('/api/lots?distance_zip=97402')
   self.assertEqual(result.status_code,200)
   self.assertEqual(result.json['total'],plain['total']);self.assertTrue(result.json['warnings'])
