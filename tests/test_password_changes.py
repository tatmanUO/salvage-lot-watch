"""Password authorization, session revocation and secret-free audit records."""
import unittest
from werkzeug.security import check_password_hash
import test_platform as fixtures
import app

NEW='New-fixture-passphrase-82!'
class PasswordTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user

    def signin(self,email,password):
        web=self.browser();response=web.post('/api/auth/signin',json={'email':email,'password':password})
        if response.status_code==200:web.environ_base['HTTP_X_CSRF_TOKEN']=response.get_json()['csrf']
        return web,response

    def test_own_password_requires_current_password_revokes_other_sessions(self):
        web,uid=self.user('selfpassword@example.com');other,_=self.signin('selfpassword@example.com',fixtures.PASSWORD)
        self.assertEqual(web.put('/api/account/password',json={'current_password':'wrong','new_password':NEW}).status_code,400)
        self.assertEqual(other.get('/api/alerts').status_code,200)
        self.assertEqual(web.put('/api/account/password',json={'current_password':fixtures.PASSWORD,'new_password':NEW}).status_code,200)
        self.assertEqual(web.get('/api/alerts').status_code,200)
        self.assertEqual(other.get('/api/session').get_json()['user'],None)
        self.assertEqual(other.get('/api/alerts').status_code,401)
        self.assertEqual(self.signin('selfpassword@example.com',fixtures.PASSWORD)[1].status_code,401)
        self.assertEqual(self.signin('selfpassword@example.com',NEW)[1].status_code,200)
        self.assertTrue(check_password_hash(self.db.users.find_one({'_id':uid})['password_hash'],NEW))
        self.assertNotIn(NEW,str(list(self.db.audit.find())))

    def test_admin_reset_permissions_validation_and_session_revocation(self):
        admin,aid=self.user('passwordadmin@example.com',admin=True);web,uid=self.user('target@example.com')
        url='/api/admin/users/'+uid+'/password'
        self.assertEqual(web.put(url,json={'password':NEW}).status_code,403)
        self.assertEqual(self.browser().put(url,json={'password':NEW}).status_code,401)
        self.assertEqual(admin.put(url,json={'password':'short'}).status_code,400)
        self.assertEqual(admin.put('/api/admin/users/missing/password',json={'password':NEW}).status_code,404)
        self.assertEqual(admin.put(url,json={'password':NEW}).status_code,200)
        self.assertEqual(web.get('/api/alerts').status_code,401)
        self.assertEqual(admin.get('/api/admin/users').status_code,200)
        self.assertEqual(self.signin('target@example.com',NEW)[1].status_code,200)
        self.assertEqual(self.db.audit.count_documents({'action':'account_password_reset','target':uid}),1)
        self.assertNotIn(NEW,str(list(self.db.audit.find())))
        self.assertNotIn('password_hash',str(admin.get('/api/admin/users').get_json()))

    def test_admin_can_reset_self_without_locking_out_current_session(self):
        admin,uid=self.user('selfadmin@example.com',admin=True);other,_=self.signin('selfadmin@example.com',fixtures.PASSWORD)
        self.assertEqual(admin.put('/api/admin/users/'+uid+'/password',json={'password':NEW}).status_code,200)
        self.assertEqual(admin.get('/api/admin/users').status_code,200)
        self.assertEqual(other.get('/api/admin/users').status_code,401)

    def test_stale_session_version_and_bad_requests(self):
        web,uid=self.user('stalepassword@example.com')
        for body in ({},{'current_password':None,'new_password':NEW},{'current_password':fixtures.PASSWORD,'new_password':'short'},{'current_password':fixtures.PASSWORD,'new_password':NEW,'uid':'someone'}):
            self.assertEqual(web.put('/api/account/password',json=body).status_code,400)
        self.assertEqual(web.put('/api/account/password',json={'current_password':fixtures.PASSWORD,'new_password':fixtures.PASSWORD}).status_code,409)
        self.assertEqual(web.put('/api/account/password',json={'current_password':fixtures.PASSWORD,'new_password':NEW},headers={'X-CSRF-Token':'wrong'}).status_code,403)
        # Models a sign-in using an old password check that finished after reset.
        self.db.users.update_one({'_id':uid},{'$set':{'password_version':3}})
        self.assertEqual(web.get('/api/session').get_json()['user'],None)
        self.assertEqual(web.get('/api/alerts').status_code,401)
