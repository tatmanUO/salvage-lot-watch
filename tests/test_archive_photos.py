import unittest,json,hashlib
from datetime import timedelta
from unittest.mock import patch
import app
import test_platform as fixtures
from accounts import now
from photos import gallery,preserve

class ArchivedPhotoTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_expired_cache_recovered_and_persistent_gallery_survives_ttl(self):
        url='https://inventoryv2.copart.io/v1/lotImages/80000001';lot={'_id':'80000001','gallery_url':url,'archived_at':now()}
        photos=[{'thumbnail':f'https://cs.copart.com/{i}_thb.jpg','standard':f'https://cs.copart.com/{i}_ful.jpg','high':f'https://cs.copart.com/{i}_hrs.jpg'} for i in (1,2)]
        key=hashlib.sha256(url.encode()).hexdigest();self.db.photo_cache.insert_one({'_id':key,'photos':photos,'expires_at':now()-timedelta(days=1)})
        with patch('photos.urllib.request.build_opener') as network:
            self.assertEqual(gallery(self.db,lot)['photos'],photos);self.db.photo_cache.delete_many({});self.assertEqual(gallery(self.db,lot)['photos'],photos);network.assert_not_called()
        lot['photo_manifest']={'photos':photos};self.db.photo_manifests.delete_many({})
        self.assertEqual(gallery(self.db,lot)['photos'],photos)
    def test_unrecoverable_gallery_is_honest_and_safe(self):
        lot={'_id':'80000001','gallery_url':'https://inventoryv2.copart.io/v1/lotImages/80000001','thumbnail_url':'https://cs.copart.com/thumb.jpg','archived_at':now()}
        with patch('photos.urllib.request.build_opener',side_effect=RuntimeError('404')):result=gallery(self.db,lot)
        self.assertEqual(len(result['photos']),1);self.assertIn('thumbnail',result['notice']);self.assertEqual(self.db.photo_manifests.count_documents({}),0)
