import unittest
import app
import test_platform as fixtures

class VehicleNoteTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_private_notes_survive_inventory_changes_and_can_be_deleted(self):
        web,uid=self.user('notes@example.test');other,oid=self.user('othernotes@example.test',admin=True);url='/api/vehicle-notes/80000001'
        self.assertEqual(self.browser().get(url).status_code,401)
        self.assertEqual(web.put(url,json={'text':'Inspect airbags\n<script>private</script>'}).status_code,200)
        self.assertEqual(other.get(url).get_json()['text'],'');self.assertEqual(other.get('/api/vehicle-notes?lots=80000001').get_json()['items'],[])
        self.assertEqual(web.get('/api/vehicle-notes?lots=80000001').get_json()['items'][0]['lot_id'],'80000001')
        self.assertNotIn('Inspect',str(web.get('/api/vehicle-notes?lots=80000001').get_json()))
        app.lots.delete_one({'_id':'80000001'});self.assertEqual(web.get(url).get_json()['text'],'Inspect airbags\n<script>private</script>')
        self.assertEqual(web.put(url,json={'text':'Still private'}).status_code,200);self.assertEqual(other.delete(url).status_code,204);self.assertEqual(web.get(url).get_json()['text'],'Still private')
        web.delete(url);self.assertEqual(web.get(url).get_json()['text'],'')
    def test_validation_and_no_implicit_guest_or_unknown_lot_records(self):
        web,uid=self.user('validnote@example.test')
        for body in ({'text':'x'*10001},{'text':3},{'text':'ok','owner':'other'}):self.assertEqual(web.put('/api/vehicle-notes/80000001',json=body).status_code,400)
        self.assertEqual(web.put('/api/vehicle-notes/missing',json={'text':'hello'}).status_code,404)
        self.assertEqual(web.put('/api/vehicle-notes/80000001',json={'text':'hello'},headers={'X-CSRF-Token':'bad'}).status_code,403)
        web.put('/api/vehicle-notes/80000001',json={'text':'hello'});web.put('/api/vehicle-notes/80000001',json={'text':'  '});self.assertEqual(self.db.vehicle_notes.count_documents({}),0)
