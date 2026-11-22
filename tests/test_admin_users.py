"""Admin-only user CRUD, literal live email filtering, and account cleanup."""
import unittest
import test_platform as fixtures
import app

class AdminUserTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user

    def test_create_user_and_never_return_or_audit_password(self):
        admin,uid=self.user('admincreate@example.com',admin=True)
        response=admin.post('/api/admin/users',json={'email':' New.User@Example.com ','password':fixtures.PASSWORD,'role':'user','active':True})
        self.assertEqual(response.status_code,201,response.get_json())
        user=response.get_json()['user'];self.assertEqual(user['email'],'new.user@example.com')
        self.assertNotIn('password',str(user));self.assertNotIn(fixtures.PASSWORD,str(list(self.db.audit.find())))
        self.assertNotEqual(self.db.users.find_one({'_id':user['_id']})['password_hash'],fixtures.PASSWORD)
        self.assertEqual(admin.get('/api/session').get_json()['user']['_id'],uid)
        self.assertEqual(admin.post('/api/admin/users',json={'email':'new.user@example.com','password':fixtures.PASSWORD}).status_code,409)
        self.assertEqual(admin.post('/api/admin/users',json={'email':'bad','password':'short'}).status_code,400)
        self.assertEqual(admin.post('/api/admin/users',json={'email':'good@example.com','password':fixtures.PASSWORD,'role':'root'}).status_code,400)

    def test_admin_permissions_and_search_validation(self):
        regular,_=self.user('regular@example.com')
        self.assertEqual(regular.post('/api/admin/users',json={}).status_code,403)
        self.assertEqual(regular.delete('/api/admin/users/anything').status_code,403)
        self.assertEqual(self.browser().get('/api/admin/users').status_code,401)
        admin,_=self.user('lookupadmin@example.com',admin=True)
        self.user('alice+tag@example.com');self.user('bob@example.net')
        result=admin.get('/api/admin/users',query_string={'email':'ALICE+TAG'}).get_json()
        self.assertEqual(result['total'],1);self.assertEqual(result['items'][0]['email'],'alice+tag@example.com')
        self.assertEqual(admin.get('/api/admin/users',query_string={'email':'.*'}).get_json()['total'],0)
        self.assertEqual(admin.get('/api/admin/users?page=0').status_code,400)
        self.assertEqual(admin.get('/api/admin/users?email=a&email=b').status_code,400)

    def test_delete_owned_resources_and_invalidate_sessions(self):
        admin,_=self.user('deleteadmin@example.com',admin=True);web,uid=self.user('deleteme@example.com')
        sid=fixtures.PlatformTests.watch(self,web)
        web.post('/api/watchlist',json={'lot_id':'80000001'})
        self.db.alerts.insert_one({'_id':'delete-alert','owner':uid})
        self.db.deliveries.insert_one({'_id':'delete-delivery','owner':uid})
        self.db.alert_popup_batches.insert_one({'_id':'delete-popup','owner':uid})
        self.db.notifications.insert_one({'_id':uid})
        self.assertEqual(admin.delete('/api/admin/users/'+uid).status_code,204)
        self.assertIsNone(self.db.users.find_one({'_id':uid}))
        self.assertEqual(app.saved.count_documents({'owner':uid}),0)
        self.assertEqual(self.db.watch_matches.count_documents({'search_id':sid}),0)
        for name in ('lot_watches','alerts','deliveries','alert_popup_batches'):
            self.assertEqual(self.db[name].count_documents({'owner':uid}),0)
        self.assertEqual(self.db.sessions.count_documents({'uid':uid}),0)
        self.assertIsNone(self.db.notifications.find_one({'_id':uid}))
        self.assertEqual(web.get('/api/alerts').status_code,401)
        self.assertEqual(admin.delete('/api/admin/users/'+uid).status_code,404)
        self.assertEqual(self.db.audit.count_documents({'action':'account_delete','target':uid}),1)

    def test_last_admin_and_self_delete_protected(self):
        admin,uid=self.user('lastadmin@example.com',admin=True)
        self.assertEqual(admin.delete('/api/admin/users/'+uid).status_code,409)
        other,oid=self.user('otheradmin@example.com',admin=True)
        self.assertEqual(admin.delete('/api/admin/users/'+uid).status_code,409)
        self.assertEqual(admin.delete('/api/admin/users/'+oid).status_code,204)
        self.assertEqual(other.get('/api/admin/users').status_code,401)
        self.assertEqual(admin.delete('/api/admin/users/'+uid).status_code,409)

    def test_non_passing_history_filter_queries_beyond_first_fifty_runs(self):
        from datetime import timedelta
        from accounts import now
        admin,uid=self.user('outcomes@example.test',admin=True);instant=now()
        self.db.refresh_runs.insert_many([{'started_at':instant-timedelta(minutes=index),'status':'passed','success':True} for index in range(55)])
        self.db.refresh_runs.insert_many([{'started_at':instant-timedelta(minutes=60),'status':'failed','success':False},{'started_at':instant-timedelta(minutes=61),'success':False},{'started_at':instant-timedelta(minutes=62),'success':True},{'started_at':instant,'status':'running'}])
        data=admin.get('/api/admin/overview?outcome=non_passing').get_json();self.assertEqual(len(data['runs']),3);self.assertTrue(all(run.get('status')!='passed' and run.get('success') is not True for run in data['runs']))
        self.assertEqual(len(admin.get('/api/admin/overview').get_json()['runs']),50)
        self.assertEqual(admin.get('/api/admin/overview?outcome=bad').status_code,400)
