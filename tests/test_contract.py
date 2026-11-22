import unittest
import tempfile
from pathlib import Path
from inventory import read_csv, number, search

class Args(dict):
    def getlist(self, key):
        return [self[key]]

class ContractTests(unittest.TestCase):
    def test_photo_and_price_context(self):
        from inventory import photo_url, gallery_url
        self.assertIsNone(photo_url('https://inventoryv2.copart.io/v1/lotImages/123'))
        self.assertIsNone(photo_url('javascript:alert(1)'))
        self.assertEqual(gallery_url('http://inventoryv2.copart.io/v1/lotImages/123?country=USA'),'https://inventoryv2.copart.io/v1/lotImages/123?country=USA')
        self.assertIsNone(gallery_url('http://evil.example/v1/lotImages/123'))
        self.assertIsNone(photo_url('https://cs.copart.com.attacker.test/photo.jpg'))
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'photo.csv'
            # Write quoting with csv.writer: the feed bid header contains a comma.
            import csv
            with path.open('w', newline='') as source:
                writer = csv.writer(source)
                writer.writerow(['Lot number', 'Buy-It-Now Price', 'Location state', 'Image Thumbnail', 'Image URL', 'High Bid =non-vix,Sealed=Vix', 'Est. Retail Value', 'Location country'])
                writer.writerow(['12345678', '1000', 'OR', 'cs.copart.com/photo.jpg', 'https://inventoryv2.copart.io/v1/lotImages/12345678', 'Sealed', '3200', 'USA'])
            item = next(read_csv(path))
            self.assertEqual(item['thumbnail_url'], 'https://cs.copart.com/photo.jpg')
            self.assertIsNone(item['current_bid'])
            self.assertEqual(item['price'], 1000)
            self.assertEqual(item['estimated_value'], 3200)
            self.assertEqual(item['listing_url'], 'https://www.copart.com/lot/12345678')

    def test_fixture(self):
        rows = list(read_csv('data/sample.csv'))
        self.assertEqual(len(rows), 6)
        self.assertEqual(rows[0]['_id'], '00010001')
        self.assertEqual(rows[0]['price'], 2500)
        self.assertIsNone(rows[2]['price'])
        self.assertIsNone(rows[4]['year'])

    def test_numbers(self):
        self.assertEqual(number('$1,200'), 1200)
        for value in ('NaN', 'Infinity', '-1', 'oops'):
            if value == 'NaN':
                self.assertIsNone(number(value))
            else:
                with self.assertRaises(ValueError): number(value)

    def test_search(self):
        query, page, size = search(Args(state='or', buy_now='true', price_max='5000'))
        self.assertIn('$nor',query)
        query.pop('$nor')
        self.assertEqual(query, {'state': 'OR', 'price': {'$lte': 5000, '$gt': 0}})
        self.assertEqual((page, size), (1, 20))

    def test_reject_bad_search(self):
        for args in ({'page': '0'}, {'page_size': '101'}, {'state': '$ne'},
                     {'year_min': '2.5'}, {'price_min': '9', 'price_max': '1'},
                     {'buy_now': 'yes'}, {'price_min': 'Infinity'}, {'$where': 'x'}):
            with self.subTest(args=args), self.assertRaises(ValueError): search(Args(args))

if __name__ == '__main__': unittest.main()
