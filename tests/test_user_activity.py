import unittest
from datetime import timedelta
import app
import test_platform as fixtures
from accounts import now
from user_activity import heartbeat,metrics,initialize

class ActivityTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_idle_gaps_multitab_throttle_and_daily_totals(self):
        web,uid=self.user('engagement@example.test');session=self.db.sessions.find_one({'uid':uid});instant=now()
        heartbeat(self.db,session,uid,0,instant);heartbeat(self.db,session,uid,30,instant+timedelta(seconds=30));heartbeat(self.db,session,uid,30,instant+timedelta(seconds=31))
        heartbeat(self.db,session,uid,30,instant+timedelta(minutes=5));heartbeat(self.db,session,uid,30,instant+timedelta(minutes=36));heartbeat(self.db,session,uid,30,instant+timedelta(minutes=36,seconds=30))
        result=metrics(self.db,app.saved,[uid],instant=instant+timedelta(minutes=37))[uid]
        self.assertEqual(result['active_seconds'],60);self.assertEqual(result['visits'],2);self.assertEqual(result['average_visit_seconds'],30);self.assertTrue(result['recently_active'])
    def test_private_admin_metrics_and_validated_heartbeat(self):
        web,uid=self.user('trackuser@example.test');admin,aid=self.user('trackadmin@example.test',admin=True);initialize(self.db)
        self.assertEqual(web.post('/api/activity/heartbeat',json={'active_seconds':0}).status_code,204)
        self.assertEqual(web.get('/api/admin/users/'+uid+'/activity').status_code,403)
        self.assertEqual(self.browser().post('/api/activity/heartbeat',json={'active_seconds':1}).status_code,401)
        for value in (-1,46,True,'30',10**400):
            self.assertEqual(web.post('/api/activity/heartbeat',json={'active_seconds':value}).status_code,400)
        data=admin.get('/api/admin/users/'+uid+'/activity').get_json();self.assertEqual(data['metrics']['visits'],1);self.assertEqual(len(data['visits']),1);self.assertNotIn('csrf',str(data));self.assertNotIn('password',str(data));self.assertNotIn('usage_visit',str(data))
        self.assertEqual(admin.get('/api/admin/users/'+uid+'/activity?days=8').status_code,400)
        self.assertEqual(admin.get('/api/admin/users?email=trackuser').get_json()['items'][0]['metrics']['visits'],1)

    def test_activity_tab_reports_verified_address_and_visit_length(self):
        from unittest.mock import patch

        user, uid = self.user('visits@example.test')
        admin, _ = self.user('visitadmin@example.test', admin=True)
        initialize(self.db)
        headers = {'X-Lot-Client-IP': '203.0.113.30', 'X-Lot-Gateway-Key': 'wrong'}
        with patch.dict('os.environ', {'LOT_GATEWAY_KEY': 'test-gateway-key'}):
            self.assertEqual(user.post('/api/activity/heartbeat', json={'active_seconds': 0}, headers=headers).status_code, 204)
            visit = self.db.user_visits.find_one({'owner': uid})
            self.assertEqual(self.db.user_visit_ips.find_one({'_id': visit['_id']})['ip_source'], 'Direct peer')
            self.db.sessions.update_one({'uid': uid}, {'$set': {'usage_at': now()-timedelta(seconds=30)}})
            headers['X-Lot-Gateway-Key'] = 'test-gateway-key'
            self.assertEqual(user.post('/api/activity/heartbeat', json={'active_seconds': 20}, headers=headers).status_code, 204)

        self.assertEqual(user.get('/api/admin/activity').status_code, 403)
        data = admin.get('/api/admin/activity?email=visits%40example.test').get_json()
        self.assertEqual(len(data['visits']), 1)
        row = data['visits'][0]
        self.assertEqual((row['email'], row['ip'], row['ip_source'], row['active_seconds']),
                         ('visits@example.test', '203.0.113.30', 'Gateway', 20))
        self.assertTrue(row['recent'])
        self.assertNotIn('_id', row)
