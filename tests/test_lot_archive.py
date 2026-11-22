"""Full-record archives, failed-publication recovery, returning lots, retention."""
import csv
from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import uuid
import app
import test_platform as fixtures
from importer import publish_snapshot
from lot_archive import archived_collection,recover,cleanup

class ArchiveTests(unittest.TestCase):
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def setUp(self):
        self.original=app.lots,app.saved,app.accounts_db
        self.db=app.client['slw_test_archive_'+uuid.uuid4().hex]
        app.lots=self.db.lots;app.saved=self.db.saved_searches;app.accounts_db=self.db
        self.web=self.browser();self.directory=tempfile.TemporaryDirectory();self.path=Path(self.directory.name)/'snapshot.csv'
    def tearDown(self):
        app.client.drop_database(self.db.name);app.lots,app.saved,app.accounts_db=self.original;self.directory.cleanup()
    def publish(self,ids,day,price200=2500):
        with self.path.open('w',newline='') as output:
            writer=csv.writer(output);writer.writerow(['Lot number','Buy-It-Now Price','Currency Code','Location state','Location city','Location country','Year','Make','Model Detail','VIN','Damage Description','Secondary Damage','Special Note','Image Thumbnail'])
            for identifier in ids:writer.writerow([identifier,4000 if identifier=='100' else price200,'USD','OR','EUGENE','USA',2020,'TOYOTA','SUPRA','VIN-FIXTURE-'+identifier,'FRONT END','SIDE','Complete fixture source note','https://cs.copart.com/fixture/'+identifier+'.jpg'])
        return publish_snapshot(app.lots,self.path,f'2026-11-{day:02d}T00:00:00+00:00')
    def test_complete_record_history_removed_count_and_archived_search(self):
        first=self.publish(['100','200'],1);self.assertEqual(first['removed'],0)
        original=app.lots.find_one({'_id':'200'})
        report=self.publish(['100'],2);self.assertEqual(report['removed'],1);self.assertEqual(report['archived'],1)
        archived=archived_collection(app.lots).find_one({'_id':'200'})
        for key,value in original.items():self.assertEqual(archived[key],value,key)
        self.assertTrue(archived['archived_at']);self.assertTrue(archived['last_seen_at'])
        self.assertEqual(self.web.get('/api/lots').json['total'],1)
        result=self.web.get('/api/lots?inventory=archived').json
        self.assertEqual(result['total'],1);self.assertEqual(result['items'][0]['lot_number'],'200')
        self.assertEqual(result['items'][0]['inventory'],'archived')
        self.assertEqual(self.web.get('/api/lots/200').json['details'],original['details'])
        self.assertEqual(self.web.get('/lots/200').status_code,200)
        self.assertEqual(self.web.get('/api/lots/200/price-history').json['total'],1)
        self.assertEqual(self.web.get('/api/filter-options?inventory=archived').json['options']['make'],['TOYOTA'])
        repeated=self.publish(['100'],2);self.assertEqual(repeated['removed'],0)
        self.assertEqual(archived_collection(app.lots).count_documents({}),1)
    def test_returning_and_removed_again_preserves_prior_full_record(self):
        self.publish(['100','200'],1);self.publish(['100'],2)
        original=archived_collection(app.lots).find_one({'_id':'200'})
        self.publish(['100','200'],3,price200=2300)
        self.assertEqual(archived_collection(app.lots).count_documents({}),0)
        version=self.db.lot_archive_versions.find_one({'lot_id':'200'});self.assertEqual(version['record'],original)
        self.assertEqual(self.web.get('/api/lots/200').json['price'],2300)
        self.assertEqual(self.web.get('/api/lots/200?inventory=archived').json['price'],2500)
        self.publish(['100'],4)
        latest=archived_collection(app.lots).find_one({'_id':'200'})
        self.assertEqual(latest['price'],2300);self.assertNotEqual(latest['archive_event_id'],original['archive_event_id'])
        self.assertEqual(self.db.lot_archive_versions.find_one({'lot_id':'200'})['record'],original)
    def test_failed_swap_never_publishes_archives(self):
        self.publish(['100','200'],1)
        with patch.object(type(app.lots),'rename',side_effect=RuntimeError('fixture swap failure')):
            with self.assertRaises(RuntimeError):self.publish(['100'],2)
        self.assertEqual(app.lots.count_documents({}),2);self.assertEqual(archived_collection(app.lots).count_documents({}),0)
        recover(app.lots);self.assertEqual(self.db.lot_archive_pending.count_documents({}),0)
        self.publish(['100'],2);self.assertEqual(archived_collection(app.lots).count_documents({}),1)
    def test_interrupted_commit_recovers_old_records_after_atomic_swap(self):
        self.publish(['100','200'],1);original=app.lots.find_one({'_id':'200'})
        with patch('lot_archive.commit',side_effect=RuntimeError('fixture interrupted commit')):
            with self.assertRaises(RuntimeError):self.publish(['100'],2)
        self.assertEqual(app.lots.count_documents({}),1);self.assertEqual(self.db.lot_archive_pending.count_documents({}),1)
        recover(app.lots);recover(app.lots)
        archived=archived_collection(app.lots).find_one({'_id':'200'})
        for key,value in original.items():self.assertEqual(archived[key],value)
        self.assertEqual(self.db.lot_archive_pending.count_documents({}),0)
        self.assertEqual(self.db.inventory_metadata.find_one({'_id':'lots'})['removed'],1)
    def test_retention_keeps_indefinitely_then_purges_expired_absent_lot_history(self):
        self.publish(['100','200'],1);self.publish(['100'],2)
        future=datetime(2026,12,10,tzinfo=timezone.utc)
        self.assertEqual(cleanup(app.lots,self.db,force=True,clock=future),0)
        self.assertEqual(archived_collection(app.lots).count_documents({}),1)
        self.db.settings.insert_one({'_id':'archive_retention','forever':False,'count':7,'period':'days'})
        self.assertEqual(cleanup(app.lots,self.db,force=True,clock=datetime(2026,11,3,tzinfo=timezone.utc)),0)
        self.assertEqual(cleanup(app.lots,self.db,force=True,clock=future),1)
        self.assertEqual(archived_collection(app.lots).count_documents({}),0)
        self.assertEqual(self.db.lot_price_history.count_documents({'lot_id':'200'}),0)
        self.assertGreater(self.db.lot_price_history.count_documents({'lot_id':'100'}),0)
    def test_expired_prior_archive_never_deletes_active_lot_history(self):
        self.publish(['100','200'],1);self.publish(['100'],2);self.publish(['100','200'],3)
        self.db.settings.insert_one({'_id':'archive_retention','forever':False,'count':1,'period':'days'})
        cleanup(app.lots,self.db,force=True,clock=datetime(2026,12,10,tzinfo=timezone.utc))
        self.assertEqual(self.db.lot_archive_versions.count_documents({'lot_id':'200'}),0)
        self.assertGreater(self.db.lot_price_history.count_documents({'lot_id':'200'}),0)
    def test_archive_policy_is_admin_only(self):
        self.assertEqual(self.web.get('/api/admin/archive').status_code,401)
        regular,_=self.user('archive-user@example.com');self.assertEqual(regular.get('/api/admin/archive').status_code,403)
        admin,_=self.user('archive-admin@example.com',admin=True)
        self.assertTrue(admin.get('/api/admin/archive').json['retention']['forever'])
        policy={'forever':False,'count':6,'period':'months'}
        self.assertEqual(admin.put('/api/admin/archive',json=policy).status_code,200)
        self.assertEqual(admin.get('/api/admin/archive').json['retention'],policy)
        self.assertEqual(admin.put('/api/admin/archive',json={**policy,'count':0}).status_code,400)
    def test_archival_freezes_full_gallery_manifest(self):
        from photos import preserve
        from unittest.mock import patch
        self.publish(['100','200'],1)
        url='https://inventoryv2.copart.io/v1/lotImages/200'
        photos=[{'thumbnail':f'https://cs.copart.com/{i}_thb.jpg','standard':f'https://cs.copart.com/{i}_ful.jpg','high':f'https://cs.copart.com/{i}_hrs.jpg'} for i in (1,2)]
        app.lots.update_one({'_id':'200'},{'$set':{'gallery_url':url}});preserve(self.db,{'_id':'200'},url,{'photos':photos})
        self.publish(['100'],2)
        archived=archived_collection(app.lots).find_one({'_id':'200'});self.assertEqual(archived['photo_manifest']['photos'],photos)
        self.db.photo_manifests.delete_many({})
        with patch('photos.urllib.request.build_opener') as remote:
            result=self.web.get('/api/lots/200/photos?inventory=archived').get_json();self.assertEqual(result['photos'],photos);remote.assert_not_called()
