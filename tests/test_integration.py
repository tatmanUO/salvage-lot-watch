"""Real MongoDB and Flask tests; isolated collection, no inventory deletion."""
import tempfile
import unittest
import uuid
from pathlib import Path
import app
from importer import import_csv

class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.original_accounts = app.accounts_db
        app.accounts_db = app.client["test_accounts_" + uuid.uuid4().hex]
        self.original = app.lots
        self.lots = app.client.get_default_database()['test_' + uuid.uuid4().hex]
        app.lots = self.lots
        self.web = app.app.test_client()
        self.web.environ_base["HTTP_X_CSRF_TOKEN"] = self.web.get("/api/session").get_json()["csrf"]

    def tearDown(self):
        app.client.drop_database(app.accounts_db.name)
        app.accounts_db = self.original_accounts
        self.lots.drop()
        app.lots = self.original

    def test_import_api_and_update(self):
        self.assertEqual(import_csv(self.lots, 'data/sample.csv')['inserted'], 6)
        repeat = import_csv(self.lots, 'data/sample.csv')
        self.assertEqual((repeat['inserted'], repeat['modified'], repeat['total']), (0, 0, 6))
        first = self.web.get('/api/lots?page_size=2').get_json()
        second = self.web.get('/api/lots?page_size=2&page=2').get_json()
        self.assertEqual((first['total'], first['pages']), (6, 3))
        self.assertTrue(set(x['lot_number'] for x in first['items']).isdisjoint(x['lot_number'] for x in second['items']))
        filtered = self.web.get('/api/lots?state=or&buy_now=true&price_max=3000').get_json()
        self.assertEqual([x['lot_number'] for x in filtered['items']], ['00010001'])
        self.assertEqual(self.web.get('/api/lots?make=HONDA&year_min=2021').get_json()['total'], 1)
        self.assertEqual(self.web.get('/api/lots?state=ZZ').get_json()['items'], [])
        self.assertEqual(self.web.get('/api/lots?page=99').get_json()['items'], [])
        for query in ('page=0', 'state=OR&state=WA', 'unknown=x', 'price_max=nan'):
            self.assertEqual(self.web.get('/api/lots?' + query).status_code, 400)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'update.csv'
            path.write_text('Lot number,Buy-It-Now Price,Location state\n00010001,999,OR\n')
            import_csv(self.lots, path)
        self.assertEqual(self.lots.count_documents({}), 6)
        self.assertEqual(self.lots.find_one({'_id': '00010001'})['price'], 999)
        self.assertEqual(self.web.get('/').status_code, 200)

    def test_auction_date_sorts_scheduled_before_pending_across_pages(self):
        self.lots.insert_many([
            {'_id': '00010001', 'sale_date': None},
            {'_id': '00010002', 'sale_date': '2026-12-02'},
            {'_id': '00010003', 'sale_date': ''},
            {'_id': '00010004', 'sale_date': '2026-11-25'},
            {'_id': '00010005'},
        ])
        for reverse, scheduled in [('false', ['00010004', '00010002']),
                                   ('true', ['00010002', '00010004'])]:
            with self.subTest(reverse=reverse):
                items = []
                for page in range(1, 4):
                    response = self.web.get(f'/api/lots?sort=sale_date&reverse={reverse}&page_size=2&page={page}')
                    self.assertEqual(response.status_code, 200)
                    items.extend(row['lot_number'] for row in response.get_json()['items'])
                self.assertEqual(items[:2], scheduled)
                self.assertCountEqual(items[2:], ['00010001', '00010003', '00010005'])
