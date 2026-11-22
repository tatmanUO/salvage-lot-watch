"""Choices follow every other search constraint, with stable spelling groups."""
import unittest,uuid
from datetime import timedelta
import app
from accounts import now
import test_platform as fixtures

class ContextChoicesTests(unittest.TestCase):
    def setUp(self):
        self.old=app.lots,app.saved,app.accounts_db
        self.db=app.client['slw_test_facets_'+uuid.uuid4().hex]
        app.lots=self.db.lots;app.saved=self.db.saved_searches;app.accounts_db=self.db
        app.lots.insert_many([
          dict(_id='1',make='TESLA',model_group='MODEL 3',model='MODEL 3',year=2020,state='OR',city='EUGENE',color='RED',fuel='ELECTRIC',price=3000,make_offer=True,sale_date='2026-12-03',yard_number='A',zip='97401',yard_lat=44.06,yard_lon=-123.08),
          dict(_id='2',make='TESLA',model_group='MODEL Y',model='MODEL Y',year=2022,state='OR',city='PORTLAND',color='BLUE',fuel='ELECTRIC',price=7000,make_offer=False,yard_number='B',zip='97218',yard_lat=45.59,yard_lon=-122.6),
          dict(_id='3',make='TESLA',model_group='MODEL  Y',model='MODEL Y',year=2023,state='CA',city='LOS ANGELES',color='WHITE',fuel='ELECTRIC',price=8000,yard_number='C',zip='90001',yard_lat=34.05,yard_lon=-118.24),
          dict(_id='4',make='FORD',model_group='F150',model='F150',year=2019,state='OR',city='EUGENE',color='RED',fuel='GAS',price=2000,yard_number='A',zip='97401'),
          dict(_id='5',make='TESLA',model_group='INCOMPLETE',model='INCOMPLETE',year=2025,state='OR')])
        self.db.zip_cache.insert_one({'_id':'97401','coordinates':[44.06,-123.08],'expires_at':now()+timedelta(days=1)})
        self.web=fixtures.PlatformTests.browser(self)
    def tearDown(self):
        app.lots,app.saved,app.accounts_db=self.old;app.client.drop_database(self.db.name)
    def choices(self,field,**criteria):
        response=self.web.get('/api/filter-options',query_string={'field':field,**criteria})
        self.assertEqual(response.status_code,200,response.get_json())
        return response.get_json()['options'][field]
    def test_tesla_models_and_all_other_filters_narrow_choices(self):
        self.assertEqual(self.choices('model',make='Tesla'),['MODEL  Y','MODEL 3'])
        self.assertEqual(self.choices('model',make='TESLA',state='OR',price_max='4000'),['MODEL 3'])
        self.assertEqual(self.choices('color',make='TESLA',model='MODEL 3'),['RED'])
        self.assertEqual(self.choices('city',make='TESLA',year_min='2022',state='OR'),['PORTLAND'])
        self.assertEqual(self.choices('fuel',make='TESLA',color='RED'),['ELECTRIC'])
        self.assertEqual(self.choices('model',make='TESLA',buy_now='true',make_offer='true'),['MODEL 3'])
        self.assertEqual(self.choices('model',make='TESLA',sale_date_from='2026-12-03',sale_date_to='2026-12-03'),['MODEL 3'])
    def test_own_facet_stays_expandable_and_canonical_names_are_stable(self):
        self.assertEqual(self.choices('model',make='TESLA',model='MODEL 3'),['MODEL  Y','MODEL 3'])
        self.assertEqual(self.choices('model',make='TESLA',state='CA'),['MODEL  Y'])
        self.assertEqual(self.choices('year',make='TESLA',year_min='2022'),[2023,2022,2020])
        self.assertEqual(self.choices('state',make='TESLA',state='OR',model='MODEL Y'),['CA','OR'])
        self.assertEqual(self.choices('model',make='TESLA',exclude_city='PORTLAND',state='OR'),['MODEL 3'])
    def test_radius_and_archived_inventory_match_search_results(self):
        self.assertEqual(self.choices('model',make='TESLA',zip='97401',radius='50'),['MODEL 3'])
        self.assertEqual(self.choices('model',make='TESLA',zip='97401',radius='0'),['MODEL  Y','MODEL 3'])
        self.db.archived_lots.insert_one(dict(_id='archive',make='TESLA',model_group='MODEL S',model='MODEL S',state='OR'))
        self.assertEqual(self.choices('model',make='TESLA',inventory='archived'),['MODEL S'])
    def test_reject_unknown_repeated_and_invalid_filters(self):
        for args in ({'field':'wrong'},{'field':'model','junk':'x'},{'field':'model','price_max':'bad'},{'field':'model','inventory':'wrong'}):
            self.assertEqual(self.web.get('/api/filter-options',query_string=args).status_code,400)
        self.assertEqual(self.web.get('/api/filter-options?field=model&field=make').status_code,400)
    def test_exact_lot_numbers_and_context_choices_preserve_other_filters(self):
        app.lots.insert_one(dict(_id='00000001',make='FORD',model_group='F150',model='F150',state='OR'))
        response=self.web.get('/api/lots?lot_number=1,00000001').get_json();self.assertEqual({x['lot_number'] for x in response['items']},{'1','00000001'})
        self.assertEqual(self.web.get('/api/lots?lot_number=1,00000001&make=TESLA').get_json()['total'],1)
        self.assertEqual(self.choices('model',lot_number='1'),['MODEL 3'])
        for value in ('abc','1.*','{"$ne":null}'):
            self.assertEqual(self.web.get('/api/lots',query_string={'lot_number':value}).status_code,400)
        saved=self.web.post('/api/saved-searches',json={'name':'Lots','criteria':{'lot_number':'1,00000001'}}).get_json()
        self.assertIn('00000001',saved['criteria']['lot_number'])
        self.db.inventory_metadata.insert_one({'_id':'lots','published_at':'lots-test','search_excluded_ids':['1']})
        self.assertEqual(self.web.get('/api/lots?lot_number=1').get_json()['total'],0)
        self.assertEqual(self.web.get('/api/lots?lot_number=00000001').get_json()['total'],1)
