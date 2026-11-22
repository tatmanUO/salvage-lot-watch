import csv
from pathlib import Path
import tempfile
import unittest
import uuid
import app
from importer import import_csv, publish_snapshot


class ExtendedFilterTests(unittest.TestCase):
    def setUp(self):
        self.original_accounts = app.accounts_db
        app.accounts_db = app.client["test_accounts_" + uuid.uuid4().hex]
        self.original = app.lots, app.saved
        self.inventory_db=app.client['slw_test_extended_'+uuid.uuid4().hex]
        app.lots, app.saved = self.inventory_db.lots,self.inventory_db.saved_searches
        import_csv(app.lots, 'data/filter-sample.csv')
        self.web = app.app.test_client()
        self.web.environ_base["HTTP_X_CSRF_TOKEN"] = self.web.get("/api/session").get_json()["csrf"]

    def tearDown(self):
        app.client.drop_database(app.accounts_db.name)
        app.accounts_db = self.original_accounts
        app.lots.database.inventory_metadata.delete_one({'_id': app.lots.name})
        app.client.drop_database(self.inventory_db.name)
        app.lots, app.saved = self.original

    def query(self, criteria):
        response = self.web.get('/api/lots', query_string=criteria)
        self.assertEqual(response.status_code, 200, response.get_json())
        return response.get_json()

    def test_all_parameters_and_saved_restore(self):
        criteria = dict(state='or', city='portland', zip='97218', make='toyota', model='camry',
            title_type='SC', condition_type='D', vehicle_type='V', engine='2.5L 4',
            transmission='automatic', fuel='gas', drive='front wheel drive', cylinders='4',
            auction='or - portland north', body_style='sedan', sale_date_from='2026-11-12',
            sale_date_to='2026-11-12', wholesale='true', odometer_min='10000', odometer_max='60000',
            year_min='2020', year_max='2020', buy_now='true', price_max='3000')
        self.assertEqual([x['lot_number'] for x in self.query(criteria)['items']], ['70000001'])
        saved = self.web.post('/api/saved-searches', json={'name': 'Complete filter test', 'criteria': criteria})
        self.assertEqual(saved.status_code, 201)
        restored = self.web.get('/api/saved-searches/' + saved.get_json()['id']).get_json()['criteria']
        self.assertEqual(self.query(restored)['total'], 1)
        options = self.web.get('/api/filter-options?make=TOYOTA').get_json()['options']
        self.assertEqual(options['model'], ['CAMRY'])
        options = self.web.get('/api/filter-options').get_json()['options']
        self.assertEqual(options['title_type'], ['BS', 'CT', 'SC'])

    def test_exclusions_and_missing_values(self):
        self.assertEqual(self.query({'exclude_title_type': 'BS,CT'})['total'], 1)
        self.assertEqual(self.query({'exclude_vehicle_type': 'K', 'exclude_damage': 'FLOOD'})['total'], 2)
        self.assertEqual(self.query({'title_type': 'CT', 'exclude_title_type': 'CT'})['total'], 0)
        self.assertEqual(self.query({'sale_date_from': '2026-11-12'})['total'], 2)
        self.assertEqual(self.query({'wholesale': 'true'})['total'], 2)
        self.assertEqual(self.query({'odometer_max': '30000'})['total'], 1)
        self.assertEqual(self.query({'newly_added': 'true'})['total'], 0)

    def test_sale_status_import_backfill_multiselect_and_saved_search(self):
        from scripts.update_sale_status import backfill
        from inventory import read_csv
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'status.csv'
            with path.open('w',newline='') as target:
                writer=csv.writer(target);writer.writerow(['Lot number','Buy-It-Now Price','Location state','Sale Status'])
                writer.writerow(['999','2000','OR','Pure Sale'])
            lot=next(read_csv(path));self.assertEqual(lot['sale_status'],'PURE SALE')
            self.assertEqual(lot['details']['Auction']['Sale Status'],'Pure Sale')
        app.lots.update_one({'_id':'70000001'},{'$set':{'details.Auction.Sale Status':'Pure Sale'}})
        app.lots.update_one({'_id':'70000002'},{'$set':{'details.Auction.Sale Status':'On Approval'}})
        app.lots.update_many({}, {'$unset':{'sale_status':''}})
        self.assertEqual(backfill(app.lots),app.lots.count_documents({}))
        self.assertEqual(backfill(app.lots),0)
        self.assertEqual(self.query({'sale_status':'pure sale'})['total'],1)
        self.assertEqual(self.query({'sale_status':'PURE SALE,ON APPROVAL'})['total'],2)
        self.assertEqual(self.query({'sale_status':'PURE SALE','state':'WA'})['total'],0)
        self.assertEqual(self.query({'sale_status':'UNKNOWN'})['total'],0)
        choices=self.web.get('/api/filter-options').get_json()['options']['sale_status']
        self.assertEqual(choices,['ON APPROVAL','PURE SALE'])
        result=self.web.post('/api/saved-searches',json={'name':'Sale status','criteria':{'sale_status':'PURE SALE,ON APPROVAL'}})
        self.assertEqual(result.status_code,201)
        restored=self.web.get('/api/saved-searches/'+result.get_json()['id']).get_json()['criteria']
        self.assertEqual(self.query(restored)['total'],2)

    def test_document_color_and_offer_filters(self):
        from scripts.update_document_filters import backfill
        from document_types import document_type,document_state_label
        from inventory import read_csv
        self.assertEqual(document_state_label('OR'),'OR - Oregon')
        self.assertEqual(document_state_label('ON'),'ON - Ontario - Canada')
        self.assertEqual(document_type('SC','OR'),'SALVAGE TITLE CERTIFICATE')
        self.assertEqual(document_type('SC','CA'),'SALVAGE CERTIFICATE')
        self.assertIn('UNVERIFIED',document_type('ZZ','OR'))
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'documents.csv'
            with path.open('w',newline='') as target:
                writer=csv.writer(target);writer.writerow(['Lot number','Buy-It-Now Price','Location state','Sale Title State','Sale Title Type','Color','Make-an-Offer Eligible'])
                writer.writerow(['998','2000','CA','OR','SC','Blue','Y'])
                writer.writerow(['999','3000','NY','ON','ST','Red','N'])
            rows=list(read_csv(path))
            self.assertEqual(rows[0]['color'],'BLUE');self.assertTrue(rows[0]['make_offer'])
            self.assertEqual(rows[0]['document_type'],'SALVAGE TITLE CERTIFICATE')
            app.lots.insert_many(rows)
        self.assertEqual(self.query({'title_state':'OR','color':'BLUE','make_offer':'true'})['total'],1)
        self.assertEqual(self.query({'title_state':'ON','document_type':'PERMIT SALVAGE'})['total'],1)
        self.assertEqual(self.query({'title_state':'OR','document_type':'PERMIT SALVAGE'})['total'],0)
        self.assertEqual(self.query({'color':'RED,BLUE','title_state':'OR,ON'})['total'],2)
        self.assertEqual(self.query({'make_offer':'true','title_state':'ON'})['total'],0)
        app.lots.update_one({'_id':'998'},{'$unset':{'document_type':'','color':'','make_offer':''}})
        self.assertGreater(backfill(app.lots),0)
        self.assertEqual(backfill(app.lots),0)
        self.assertEqual(self.query({'title_state':'OR','color':'BLUE','make_offer':'true'})['total'],1)
        options=self.web.get('/api/filter-options?title_state=ON').get_json()
        self.assertEqual(options['options']['document_type'],['PERMIT SALVAGE'])
        self.assertEqual(options['document_state_labels']['ON'],'ON - Ontario - Canada')
        criteria={'title_state':'OR','color':'BLUE','make_offer':'true','document_type':'SALVAGE TITLE CERTIFICATE'}
        result=self.web.post('/api/saved-searches',json={'name':'Documents color offer','criteria':criteria})
        self.assertEqual(result.status_code,201)
        restored=self.web.get('/api/saved-searches/'+result.get_json()['id']).get_json()['criteria']
        self.assertEqual(self.query(restored)['total'],1)
        self.assertEqual(self.web.get('/api/lots?make_offer=yes').status_code,400)

    def test_bad_filters(self):
        for criteria in ({'zip': '972'}, {'zip': '97218 1234'}, {'radius': '50'},
            {'anyone_can_bid': 'true'}, {'sale_date_from': '2026-02-30'},
            {'sale_date_from': '2026-11-13', 'sale_date_to': '2026-11-12'},
            {'odometer_min': '-1'}, {'odometer_min': '10', 'odometer_max': '9'},
            {'wholesale': 'Y'}, {'newly_added': 'yes'}, {'exclude_damage': ','},
            {'exclude_damage': ','.join(['BURN']*21)}, {'engine': 'x'*121}):
            with self.subTest(criteria=criteria):
                self.assertEqual(self.web.get('/api/lots', query_string=criteria).status_code, 400)
                self.assertEqual(self.web.post('/api/saved-searches', json={'name': 'bad', 'criteria': criteria}).status_code, 400)

    def test_newly_added_baseline_repeat_and_next_snapshot(self):
        publish_snapshot(app.lots, 'data/filter-sample.csv', '2026-11-11T12:00:00+00:00')
        self.assertEqual(self.query({'newly_added': 'true'})['total'], 0)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'next.csv'
            with open('data/filter-sample.csv', newline='') as source:
                rows = list(csv.reader(source))
            new = list(rows[1]); new[0] = '70000005'; rows.append(new)
            with path.open('w', newline='') as target: csv.writer(target).writerows(rows)
            report = publish_snapshot(app.lots, path, '2026-11-12T12:00:00+00:00')
            self.assertEqual(self.query({'newly_added': 'true'})['total'], 1)
            self.assertEqual(report['inserted'], 1)
            repeated = publish_snapshot(app.lots, path, '2026-11-12T12:00:00+00:00')
            self.assertEqual(repeated['modified'], 0)
            self.assertEqual(self.query({'newly_added': 'true'})['total'], 1)
            publish_snapshot(app.lots, path, '2026-11-13T12:00:00+00:00')
            self.assertEqual(self.query({'newly_added': 'true'})['total'], 0)
