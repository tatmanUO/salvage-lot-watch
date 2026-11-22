"""Automatic spelling groups, near misses and snapshot evolution."""
import unittest
import uuid
import app
from geo import iter_matches
from vehicle_names import name_key,group_names,catalog
from notifications import baseline,evaluate
from search_parser import parse_search

class NameGroupingTests(unittest.TestCase):
 def test_only_spacing_hyphens_merge(self):
  grouped=group_names({'SKI DOO':1,'SKI-DOO':4,'SKIDOO':2,'SUPRA':3,'GR SUPRA':2,'SOUL':2,'SOUL !':1,'BOAT/TRLR':1,'BOAT&TRLR':1})
  self.assertEqual(grouped['SKI DOO'],['SKI DOO','SKI-DOO','SKIDOO'])
  self.assertIn('SUPRA',grouped);self.assertIn('GR SUPRA',grouped)
  self.assertIn('SOUL !',grouped);self.assertIn('BOAT/TRLR',grouped);self.assertIn('BOAT&TRLR',grouped)
  self.assertEqual(name_key('MX - Z'),'MXZ')

class NameGroupingIntegrationTests(unittest.TestCase):
 def setUp(self):
  self.old=app.lots,app.saved,app.accounts_db
  self.db=app.client['slw_test_names_'+uuid.uuid4().hex]
  app.lots=self.db.lots;app.saved=self.db.saved_searches;app.accounts_db=self.db
  app.lots.insert_many([
   {'_id':'1','make':'SKI DOO','model_group':'MX Z','model':'MX Z'},
   {'_id':'2','make':'SKI-DOO','model_group':'MX-Z','model':'MX-Z'},
   {'_id':'3','make':'SKIDOO','model_group':'MXZ','model':'MXZ'},
   {'_id':'4','make':'TOYOTA','model_group':'SUPRA','model':'SUPRA'},
   {'_id':'5','make':'TOYOTA','model_group':'GR SUPRA','model':'GR SUPRA'}])
  self.web=app.app.test_client();self.web.environ_base['HTTP_X_CSRF_TOKEN']=self.web.get('/api/session').json['csrf']
 def tearDown(self):
  app.client.drop_database(self.db.name);app.lots,app.saved,app.accounts_db=self.old
 def test_manual_saved_text_and_alert_matching_share_groups(self):
  for spelling in ['SKI DOO','SKI-DOO','SKIDOO']:
   result=self.web.get('/api/lots',query_string={'make':spelling}).json
   self.assertEqual(result['total'],3)
  options=self.web.get('/api/filter-options').json['options']
  self.assertEqual([name for name in options['make'] if name_key(name)=='SKIDOO'],['SKI DOO'])
  options=self.web.get('/api/filter-options?make=SKI+DOO').json['options']
  self.assertEqual(len(options['model']),1)
  model=options['model'][0]
  self.assertEqual(self.web.get('/api/lots',query_string={'make':'SKI DOO','model':model}).json['total'],3)
  saved=self.web.post('/api/saved-searches',json={'name':'Aliases','criteria':{'make':'SKIDOO','model':'MX-Z'}}).json
  restored=self.web.get('/api/saved-searches/'+saved['id']).json['criteria']
  self.assertEqual({lot['_id'] for lot in iter_matches(app.lots,self.db,restored)},{'1','2','3'})
  draft=self.web.post('/api/search-draft',json={'text':'Skidoo MXZ'}).json
  self.assertTrue(draft['ready'],draft)
  self.assertEqual(self.web.get('/api/lots',query_string=draft['filters']).json['total'],3)
  for model in ['SUPRA','GR SUPRA']:
   self.assertEqual(self.web.get('/api/lots',query_string={'make':'TOYOTA','model':model}).json['total'],1)
 def test_new_snapshot_adds_new_spellings_and_models_automatically(self):
  catalog(app.lots)
  app.lots.insert_many([{'_id':'6','make':'SKI--DOO','model_group':'NEW-X','model':'NEW-X'},
                       {'_id':'7','make':'SKI DOO','model_group':'NEW X','model':'NEW X'}])
  self.db.inventory_metadata.replace_one({'_id':'lots'},{'_id':'lots','published_at':'new-snapshot'},upsert=True)
  self.assertEqual(self.web.get('/api/lots?make=SKIDOO').json['total'],5)
  self.assertEqual(self.web.get('/api/lots?make=SKIDOO&model=NEW-X').json['total'],2)
  options=self.web.get('/api/filter-options?make=SKI+DOO').json['options']['model']
  self.assertEqual(len([name for name in options if name_key(name)=='NEWX']),1)
 def test_future_alias_alert_and_typo_is_reviewed(self):
  uid='name-fixture-owner';self.db.users.insert_one({'_id':uid,'active':True})
  item={'_id':'watch','owner':uid,'name':'Ski Doo','criteria':{'make':'SKIDOO'}};app.saved.insert_one(item)
  baseline(app.lots,self.db,app.saved,item,item['criteria'],True,False)
  app.lots.insert_one({'_id':'8','make':'SKI--DOO','model_group':'MX Z','model':'MX Z'})
  self.db.inventory_metadata.insert_one({'_id':'lots','published_at':'next'})
  evaluate(app.lots,self.db,app.saved)
  self.assertEqual(self.db.alerts.count_documents({'owner':uid}),1)
  self.assertEqual(self.db.alerts.find_one({'owner':uid})['lot_id'],'8')
  result=parse_search('Toytoa Supra',{'makes':['TOYOTA'],'models':[{'make':'TOYOTA','model':'SUPRA'}]})
  self.assertFalse(result['ready'],result)
  self.assertTrue(any('TOYOTA' in item.get('options',[]) for item in result['unresolved']),result)
