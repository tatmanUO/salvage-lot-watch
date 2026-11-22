"""Exact search parity and concurrent-cache behavior for indexed snapshots."""
from concurrent.futures import ThreadPoolExecutor
import time
import unittest
import app
import test_platform as fixtures
from runtime_cache import Cache
from search_indexes import prepare
from vehicle_names import catalog
from inventory import search
from werkzeug.datastructures import MultiDict

class DatabaseOptimizationTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    browser=fixtures.PlatformTests.browser
    def tearDown(self):
        app.lots.database.inventory_metadata.delete_one({'_id':app.lots.name})
        fixtures.PlatformTests.tearDown(self)
    def test_optimized_snapshot_preserves_filters_sort_counts_radius_and_unknowns(self):
        app.lots.insert_many([
            {'_id':'80000005','make':'INCOMPLETE','year':2024},
            {'_id':'80000006','make':'INCOMPLETELY','year':2023},
            {'_id':'80000007','make':'TOYOTA','model_group':'CAMRY','details':{'Vehicle':{'Trim':'INCOMPLETE'}}},
            {'_id':'80000008','make':'TOYOTA','model_group':'CAMRY','price':500,'year':2024,'state':'MA','city':'Unknown','zip':None}])
        queries=['sort=year_desc','sort=price_asc','sort=odometer_asc','make=TOYOTA&sort=year_desc','state=MA&sort=price_asc','zip=01001&radius=0&sort=nearest','zip=01001&radius=0&sort=nearest&reverse=true','zip=01001&radius=10&sort=nearest','zip=01001&radius=10&sort=year_desc','zip=01001&radius=0&sort=nearest&exclude_city=A']
        def results():
            values={}
            for query in queries:
                for page in (1,2):
                    value=self.web.get('/api/lots?'+query+'&page_size=2&page='+str(page)).get_json()
                    values[(query,page)]={'total':value['total'],'items':[(x['lot_number'],x.get('distance_miles')) for x in value['items']],'locations':value['locations']}
            return values
        before=results();count=app.lots.count_documents({});metadata=prepare(app.lots)
        app.lots.database.inventory_metadata.replace_one({'_id':app.lots.name},{'_id':app.lots.name,'published_at':'fixture-version',**metadata},upsert=True)
        self.assertEqual(results(),before)
        self.assertEqual(app.lots.count_documents({}),count)
        self.assertEqual(set(metadata['search_excluded_ids']),{'80000005','80000007'})
        self.assertEqual(app.lots.count_documents({'yard_key':{'$exists':True}}),count)
    def test_sort_index_avoids_full_document_scan_and_details_remain_available(self):
        app.lots.update_one({'_id':'80000001'},{'$set':{'details':{'Vehicle':{'Fixture':'Full details remain'}}}})
        metadata=prepare(app.lots)
        app.lots.database.inventory_metadata.replace_one({'_id':app.lots.name},{'_id':app.lots.name,'published_at':'index-version',**metadata},upsert=True)
        query,_,_=search(MultiDict({'sort':'year_desc'}),identities=catalog(app.lots))
        result=app.lots.database.command('explain',{'find':app.lots.name,'filter':query,'sort':{'year':-1,'_id':1},'limit':2},verbosity='executionStats')
        self.assertLessEqual(result['executionStats']['totalDocsExamined'],2)
        item=self.web.get('/api/lots?sort=year_desc').get_json()['items'][0]
        self.assertNotIn('details',item)
        self.assertIn('details',self.web.get('/api/lots/80000001').get_json())

class RuntimeCacheTests(unittest.TestCase):
    def test_concurrent_requests_build_once_and_failures_do_not_poison_cache(self):
        cache=Cache(2);calls=[]
        def build():calls.append(1);time.sleep(.02);return {'value':42}
        with ThreadPoolExecutor(max_workers=20) as pool:results=list(pool.map(lambda _:cache.get('same',build),range(20)))
        self.assertEqual(calls,[1]);self.assertTrue(all(x=={'value':42} for x in results))
        def fail():raise ValueError('fixture error')
        with self.assertRaises(ValueError):cache.get('failure',fail)
        self.assertEqual(cache.get('failure',lambda:'recovered'),'recovered')
