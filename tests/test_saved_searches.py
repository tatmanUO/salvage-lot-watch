import tempfile
from pathlib import Path
import unittest
import uuid
from werkzeug.datastructures import MultiDict
import app
from importer import import_csv, publish_snapshot
from inventory import search


class SavedSearchTests(unittest.TestCase):
    def setUp(self):
        self.original_accounts = app.accounts_db
        app.accounts_db = app.client["test_accounts_" + uuid.uuid4().hex]
        db = app.client.get_default_database()
        self.original = app.lots, app.saved
        suffix = uuid.uuid4().hex
        app.lots = db['test_lots_' + suffix]
        app.saved = db['test_saved_' + suffix]
        self.web = app.app.test_client()
        self.web.environ_base["HTTP_X_CSRF_TOKEN"] = self.web.get("/api/session").get_json()["csrf"]
        import_csv(app.lots, 'data/sample.csv')

    def tearDown(self):
        app.client.drop_database(app.accounts_db.name)
        app.accounts_db = self.original_accounts
        app.lots.database.inventory_metadata.delete_one({'_id': app.lots.name})
        app.lots.drop(); app.saved.drop()
        app.lots, app.saved = self.original

    def test_saved_rule_queries_current_inventory_and_deletion(self):
        response = self.web.post('/api/saved-searches', json={
            'name': ' Oregon BIN ', 'criteria': {'state': 'or', 'buy_now': 'true', 'page': '2', 'page_size': '1'}})
        self.assertEqual(response.status_code, 201)
        item = response.get_json()
        self.assertEqual(item['criteria'], {'state': 'OR', 'buy_now': 'true'})
        query, _, _ = search(MultiDict(item['criteria']))
        self.assertEqual(app.lots.count_documents(query), 2)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'extra.csv'
            path.write_text('Lot number,Buy-It-Now Price,Location state\n99999999,1200,OR\n')
            import_csv(app.lots, path)
        fresh = app.app.test_client()
        fresh.set_cookie("slw_session", self.web.get_cookie("slw_session").value)
        fresh.environ_base["HTTP_X_CSRF_TOKEN"] = self.web.environ_base["HTTP_X_CSRF_TOKEN"]
        self.assertEqual(fresh.get('/api/saved-searches').get_json()['items'][0]['id'], item['id'])
        reopened = fresh.get('/api/saved-searches/' + item['id']).get_json()
        result = fresh.get('/api/lots', query_string=reopened['criteria']).get_json()
        self.assertEqual((result['total'], result['page']), (3, 1))
        self.assertEqual(fresh.delete('/api/saved-searches/' + item['id']).status_code, 204)
        self.assertEqual(app.app.test_client().get('/api/saved-searches').get_json()['items'], [])
        self.assertEqual(fresh.get('/api/saved-searches/' + item['id']).status_code, 404)
        self.assertEqual(fresh.delete('/api/saved-searches/' + item['id']).status_code, 404)

    def test_validation(self):
        cases = [None, {}, {'name': '', 'criteria': {}}, {'name': 'a'*101, 'criteria': {}},
                 {'name': 'bad', 'criteria': {'price_min': '9', 'price_max': '1'}},
                 {'name': 'bad', 'criteria': {'$where': 'x'}},
                 {'name': 'bad', 'criteria': {'state': {'$ne': ''}}},
                 {'name': 'bad', 'criteria': {'year_min': 'NaN'}},
                 {'name': 'bad', 'criteria': {'buy_now': True}}]
        for body in cases:
            with self.subTest(body=body):
                self.assertEqual(self.web.post('/api/saved-searches', json=body).status_code, 400)
        self.assertEqual(app.saved.count_documents({}), 0)

    def test_snapshot_publication_and_failure(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'snapshot.csv'
            path.write_text('Lot number,Buy-It-Now Price,Location state\n12345678,1200,OR\n')
            report = publish_snapshot(app.lots, path, '2026-11-11T00:00:00+00:00')
            self.assertEqual((report['rows_read'], report['rows_skipped'], report['total']), (1, 0, 1))
            self.assertEqual(app.lots.count_documents({'_id': '00010001'}), 0)
            self.assertEqual(publish_snapshot(app.lots, path, report['downloaded_at'])['unchanged'], 1)
            path.write_text('Lot number,Buy-It-Now Price,Location state\n,1200,OR\n')
            with self.assertRaises(ValueError): publish_snapshot(app.lots, path, report['downloaded_at'])
            self.assertEqual(app.lots.count_documents({'_id': '12345678'}), 1)
            self.assertEqual(self.web.get('/api/snapshot').get_json()['source'], 'live')
            valid = ''.join(f'{30000000+i},1200,OR\n' for i in range(100))
            path.write_text('Lot number,Buy-It-Now Price,Location state\n' + valid + ',1200,OR\n')
            report = publish_snapshot(app.lots, path, report['downloaded_at'])
            self.assertEqual((report['rows_read'], report['rows_skipped'], report['total']), (101, 1, 100))
            path.write_text(path.read_text() + ',1200,OR\n')
            with self.assertRaises(ValueError): publish_snapshot(app.lots, path, report['downloaded_at'])
            self.assertEqual(app.lots.count_documents({}), 100)
