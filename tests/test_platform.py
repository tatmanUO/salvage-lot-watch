"""Real MongoDB isolation; all remote ZIP/photo/push and refresh calls stubbed."""
from datetime import timedelta
import hashlib
import json
import unittest
from unittest.mock import patch, MagicMock
import urllib.error
import uuid
import app
import accounts
from geo import haversine, resolve_zip, LocationError
from importer import import_csv
from notifications import evaluate,dispatch,preferences as notification_preferences, PUSH_MESSAGE
from refresh_service import settings,next_time,tick,set_key,get_key,queue_refresh,control,mutex
from photos import gallery
from locations import state_label,vehicle_type_label,title_group

PASSWORD='Fixture-only-password-46!'

class PlatformTests(unittest.TestCase):
    def setUp(self):
        self.original=app.lots,app.saved,app.accounts_db
        suffix=uuid.uuid4().hex
        app.lots=app.client.get_default_database()['platform_lots_'+suffix]
        app.saved=app.client.get_default_database()['platform_saved_'+suffix]
        app.accounts_db=app.client['platform_accounts_'+suffix]
        self.db=app.accounts_db
        for code,point in {'01001':(42.06,-72.62),'01002':(42.08,-72.62),'01003':(42.12,-72.62),'01460':(42.57,-71.58)}.items():
            self.db.zip_cache.insert_one({'_id':code,'coordinates':list(point),'expires_at':accounts.now()+timedelta(days=1)})
        app.lots.insert_many([
            {'_id':'80000001','year':2020,'make':'TOYOTA','model':'CAMRY','model_group':'CAMRY','state':'MA','city':'A','zip':'01002','yard_number':'A','auction':'Test yard A','price':1000},
            {'_id':'80000002','year':2021,'make':'TESLA','model':'MODEL 3','model_group':'MODEL 3','state':'MA','city':'A','zip':'01002','yard_number':'A','auction':'Test yard A','price':2000},
            {'_id':'80000003','year':2022,'make':'TOYOTA','model':'CAMRY','model_group':'CAMRY','state':'CT','city':'B','zip':'01003','yard_number':'B','auction':'Test yard B','price':3000},
            {'_id':'80000004','year':2019,'make':'HONDA','model':'CIVIC','model_group':'CIVIC','state':'MA','city':'C','zip':'01460','yard_number':'C','auction':'Test yard C','price':4000}])
        self.web=self.browser()

    def tearDown(self):
        app.lots.drop();app.saved.drop();app.client.drop_database(self.db.name)
        app.lots,app.saved,app.accounts_db=self.original

    def browser(self):
        web=app.app.test_client();web.environ_base['HTTP_X_CSRF_TOKEN']=web.get('/api/session').get_json()['csrf'];return web

    def user(self,email,admin=False,web=None):
        web=web or self.browser()
        response=web.post('/api/auth/signup',json={'email':email,'password':PASSWORD})
        self.assertEqual(response.status_code,201,response.get_json());body=response.get_json();web.environ_base['HTTP_X_CSRF_TOKEN']=body['csrf']
        uid=body['user']['_id']
        if admin:self.db.users.update_one({'_id':uid},{'$set':{'role':'admin'}})
        return web,uid

    def watch(self,web,criteria=None,push=False):
        result=web.post('/api/saved-searches',json={'name':'Fixture watch','criteria':criteria or {'make':'TOYOTA'}})
        self.assertEqual(result.status_code,201);sid=result.get_json()['id']
        result=web.patch('/api/saved-searches/'+sid+'/alerts',json={'enabled':True,'push':push})
        self.assertEqual(result.status_code,200,result.get_json());return sid

    def test_popup_batches_group_refresh_and_keep_private_snapshot(self):
        web,uid=self.user('popup-owner@example.com')
        other,other_uid=self.user('popup-other@example.com')
        sid=self.watch(web,{'make':'MAZDA'})
        app.lots.insert_many([{'_id':str(90000000+i),'year':2020+i,'make':'MAZDA','model':'MX-5',
            'city':'EUGENE','state':'OR','price':3000+i,'currency':'USD'} for i in range(4)])
        evaluate(app.lots,self.db,app.saved,batch_id='fixture-refresh')
        data=web.get('/api/alert-popups').get_json()
        self.assertEqual(len(data['batches']),1)
        batch=data['batches'][0];self.assertEqual(len(batch['items']),4)
        self.assertEqual(batch['items'][0]['city'],'EUGENE')
        self.assertEqual(batch['items'][0]['price'],3000)
        self.assertEqual(batch['items'][0]['currency'],'USD')
        self.assertEqual(other.get('/api/alert-popups').get_json()['batches'],[])
        self.assertEqual(other.patch('/api/alert-popups/'+batch['id']).status_code,404)
        evaluate(app.lots,self.db,app.saved,batch_id='fixture-refresh')
        self.assertEqual(self.db.alert_popup_batches.count_documents({'owner':uid}),1)
        self.assertEqual(web.patch('/api/alert-popups/'+batch['id']).status_code,200)
        self.assertEqual(web.get('/api/alert-popups').get_json()['batches'],[])
        self.assertEqual(self.db.alerts.count_documents({'owner':uid,'read_at':None}),4)
        self.assertEqual(self.browser().get('/api/alert-popups').status_code,401)
        app.lots.update_many({'make':'MAZDA'},{'$set':{'price':9999}})
        self.assertEqual(self.db.alerts.find_one({'owner':uid})['price'],3000)

    def test_price_reduction_threshold_and_repeat_event_alerts(self):
        from price_history import derive
        web,uid=self.user('price-reductions@example.com')
        criteria={'bin_price_changed':'true','bin_change_unit':'amount','bin_change_min':'500'}
        sid=self.watch(web,criteria)
        def change(before,after,event):
            lot=self.original_lot.copy();lot['price']=after
            derive(lot,{'price':before,'currency':'USD'},event)
            app.lots.replace_one({'_id':lot['_id']},lot)
        self.original_lot=app.lots.find_one({'_id':'80000001'});self.original_lot['currency']='USD'
        change(4000,3000,'2026-01-01T00:00:00+00:00')
        evaluate(app.lots,self.db,app.saved);evaluate(app.lots,self.db,app.saved)
        self.assertEqual(self.db.alerts.count_documents({'search_id':sid}),1)
        change(3000,2400,'2026-01-02T00:00:00+00:00')
        evaluate(app.lots,self.db,app.saved)
        self.assertEqual(self.db.alerts.count_documents({'search_id':sid}),2)
        change(2400,3000,'2026-01-03T00:00:00+00:00')
        evaluate(app.lots,self.db,app.saved)
        self.assertEqual(self.db.alerts.count_documents({'search_id':sid}),2)
        change(3000,2900,'2026-01-04T00:00:00+00:00')
        evaluate(app.lots,self.db,app.saved)
        self.assertEqual(self.db.alerts.count_documents({'search_id':sid}),2)

    def test_last_used_view_is_account_scoped_and_preserves_defaults(self):
        web,uid=self.user('last-view@example.com')
        other,other_uid=self.user('other-view@example.com')
        self.db.users.update_one({'_id':uid},{'$set':{'preferences':{'sort':'year_desc','page_size':24}}})
        self.assertEqual(web.patch('/api/preferences/last-view',json={'view':'list'}).status_code,200)
        session=web.get('/api/session').get_json()
        self.assertEqual(session['user']['last_view'],'list')
        self.assertEqual(session['preferences'],{'sort':'year_desc','page_size':24})
        self.assertIsNone(other.get('/api/session').get_json()['user']['last_view'])
        self.assertEqual(web.patch('/api/preferences/last-view',json={'view':'grid'}).status_code,200)
        self.assertEqual(web.get('/api/session').get_json()['user']['last_view'],'grid')
        self.assertEqual(web.patch('/api/preferences/last-view',json={'view':'invalid'}).status_code,400)
        self.assertEqual(self.browser().patch('/api/preferences/last-view',json={'view':'list'}).status_code,401)

    def test_saved_search_page_and_private_channel_history(self):
        web,uid=self.user('history@example.com')
        other,other_uid=self.user('other-history@example.com')
        sid=self.watch(web)
        self.assertEqual(web.get('/saved-searches').status_code,200)
        self.assertNotIn(b'id="saved-panel"',web.get('/').data)
        self.assertTrue(web.get('/api/saved-searches').get_json()['items'][0]['alerts']['enabled'])
        instant=accounts.now()
        self.db.alerts.insert_many([
            {'_id':'history-own','owner':uid,'search_id':sid,'lot_id':'80000001','matched_at':instant,'search_name':'Fixture watch'},
            {'_id':'history-other','owner':other_uid,'search_id':'private','lot_id':'999','matched_at':instant}])
        self.db.deliveries.insert_many([
            {'_id':'push-own','owner':uid,'kind':'match','search_id':sid,'lot_id':'80000002','created_at':instant,'status':'sent','sent_at':instant},
            {'_id':'push-other','owner':other_uid,'kind':'match','search_id':'private','lot_id':'999','created_at':instant,'status':'sent'}])
        result=web.get('/api/saved-searches/history').get_json()
        self.assertEqual(result['total'],2)
        self.assertEqual({x['method'] for x in result['items']},{'In-app','ntfy push'})
        self.assertTrue(all(x['search_id']==sid for x in result['items']))
        second=web.post('/api/saved-searches',json={'name':'Other own search','criteria':{'make':'HONDA'}}).get_json()['id']
        self.db.deliveries.insert_one({'_id':'push-second','owner':uid,'kind':'match','search_id':second,'lot_id':'80000004','created_at':instant,'status':'failed'})
        selected=web.get('/api/saved-searches/history',query_string={'search_id':sid}).get_json()
        self.assertEqual(selected['total'],2);self.assertTrue(all(x['search_id']==sid for x in selected['items']))
        self.assertEqual({x['id'] for x in selected['searches']},{sid,second})
        self.assertEqual(web.get('/api/saved-searches/history',query_string={'search_id':'private'}).get_json()['total'],0)
        self.assertEqual(web.get('/api/saved-searches/history',query_string={'search_id':sid,'page':2}).get_json()['items'],[])
        self.assertEqual(web.get('/api/saved-searches/history?page=0').status_code,400)
        self.assertEqual(self.browser().get('/api/saved-searches/history').status_code,401)

    def test_radius_before_count_pagination_and_once_per_yard(self):
        with patch('geo.haversine',wraps=haversine) as distance:
            data=self.web.get('/api/lots?zip=01001&radius=10&sort=nearest&page_size=1&page=2').get_json()
            self.assertEqual(data['total'],3);self.assertEqual(data['items'][0]['lot_number'],'80000002');self.assertEqual(distance.call_count,3)
        data=self.web.get('/api/lots?zip=01001&radius=10&state=MA').get_json();self.assertEqual(data['total'],2)
        data=self.web.get('/api/lots?zip=01001&radius=100&sort=nearest').get_json();self.assertEqual(data['total'],4)
        self.assertEqual([i['lot_number'] for i in data['items']],['80000001','80000002','80000003','80000004'])
        self.db.yards.insert_one({'_id':'C','latitude':42.06,'longitude':-72.62})
        self.assertEqual(self.web.get('/api/lots?zip=01001&radius=1&sort=nearest').get_json()['items'][0]['lot_number'],'80000004')

    def test_distance_table_reuse_and_admin_day_interval(self):
        from geo import distances,refresh_distance_table
        distances(app.lots,self.db,{},'01001')
        self.assertEqual(self.db.yard_distances.count_documents({'origin_zip':'01001'}),3)
        with patch('geo.haversine',wraps=haversine) as calculate:
            distances(app.lots,self.db,{},'01001')
            self.assertEqual(calculate.call_count,0)
        admin,_=self.user('distance-admin@example.test',True)
        self.assertEqual(admin.put('/api/admin/distance-settings',json={'refresh_days':0}).status_code,400)
        self.assertEqual(admin.put('/api/admin/distance-settings',json={'refresh_days':3}).status_code,200)
        self.assertEqual(admin.post('/api/admin/distance-table/rebuild').status_code,202)
        self.assertTrue(refresh_distance_table(app.lots,self.db,app.saved))
        info=admin.get('/api/admin/distance-settings').get_json()
        self.assertEqual((info['refresh_days'],info['rows']),(3,3))
        self.assertFalse(refresh_distance_table(app.lots,self.db,app.saved))

    def test_zip_unknown_service_failure_and_cache(self):
        with patch('geo.urllib.request.urlopen',side_effect=urllib.error.HTTPError('fixed',404,'missing',{},None)) as request:
            for _ in range(2):self.assertEqual(self.web.get('/api/lots?zip=00000&radius=10').status_code,422)
            self.assertEqual(request.call_count,1)
        with patch('geo.urllib.request.urlopen',side_effect=TimeoutError):self.assertEqual(self.web.get('/api/lots?zip=99999&radius=10').status_code,503)
        self.assertEqual(resolve_zip(self.db,'01001'),(42.06,-72.62))
        self.assertEqual(self.web.get('/api/lots?sort=nearest').status_code,400)

    def test_multiple_choices_labels_and_title_state_safety(self):
        response=self.web.get('/api/lots',query_string={'make':json.dumps(['Tesla','Toyota']),'state':'MA,CT'})
        self.assertEqual(response.get_json()['total'],3)
        self.assertEqual(self.web.get('/api/lots?make=TESLA,TOYOTA&exclude_vehicle_type=K').status_code,200)
        self.assertEqual(state_label('OR','USA'),'OR - Oregon');self.assertEqual(state_label('AB','CAN'),'AB - Alberta - Canada')
        self.assertIn('Motorcycles',vehicle_type_label('C'));self.assertIn('unclassified',vehicle_type_label('H'))
        self.assertEqual(title_group('CD','FL'),'NON-REPAIRABLE');self.assertEqual(title_group('CD','AL'),'OTHER / UNCLASSIFIED')
        self.assertEqual(self.web.get('/api/lots',query_string={'make':json.dumps([{'$ne':''}])}).status_code,400)

    def test_password_sessions_preferences_and_saved_ownership(self):
        a,uid=self.user('a@example.test');b,_=self.user('b@example.test')
        stored=self.db.users.find_one({'_id':uid});self.assertTrue(stored['password_hash'].startswith('scrypt:'));self.assertNotIn(PASSWORD,stored['password_hash'])
        prefs={'view':'list','zip':'01001','radius':50,'sort':'nearest','page_size':24}
        self.assertEqual(a.patch('/api/preferences',json=prefs).status_code,200)
        other=self.browser();result=other.post('/api/auth/signin',json={'email':'a@example.test','password':PASSWORD});self.assertEqual(result.status_code,200);other.environ_base['HTTP_X_CSRF_TOKEN']=result.get_json()['csrf'];self.assertEqual(other.get('/api/session').get_json()['preferences'],prefs)
        sid=a.post('/api/saved-searches',json={'name':'Private','criteria':{'zip':'01001','radius':'50','make':'TESLA,TOYOTA'}}).get_json()['id']
        self.assertEqual(len(other.get('/api/saved-searches').get_json()['items']),1)
        self.assertEqual(b.get('/api/saved-searches/'+sid).status_code,404);self.assertEqual(b.delete('/api/saved-searches/'+sid).status_code,404)
        raw_cookie=a.get_cookie('slw_session').value;self.assertIsNotNone(self.db.sessions.find_one({'_id':accounts.digest(raw_cookie)}));self.assertIsNone(self.db.sessions.find_one({'_id':raw_cookie}))
        a.post('/api/auth/signout');self.assertIsNone(self.db.sessions.find_one({'_id':accounts.digest(raw_cookie)}))

    def test_csrf_and_admin_last_account_protection(self):
        guest=app.app.test_client();self.assertEqual(guest.post('/api/auth/signup',json={'email':'evil@example.test','password':PASSWORD}).status_code,403)
        user,uid=self.user('user@example.test');self.assertEqual(user.get('/api/admin/users').status_code,403)
        admin,aid=self.user('admin@example.test',True)
        self.assertEqual(admin.patch('/api/admin/users/'+aid,json={'active':False}).status_code,409)
        self.assertEqual(admin.patch('/api/admin/users/'+aid,json={'role':'user'}).status_code,409)
        self.assertEqual(admin.patch('/api/admin/users/'+uid,json={'role':'admin'}).status_code,200)
        self.assertEqual(admin.patch('/api/admin/users/'+aid,json={'active':False}).status_code,200)
        self.assertEqual(admin.get('/api/admin/users').status_code,401)
        self.assertEqual(self.db.audit.count_documents({}),2)

    def test_schedule_fixed_random_failure_lock_and_encryption(self):
        config=settings(self.db);set_key(self.db,'fixture-api-key');self.assertEqual(get_key(self.db),'fixture-api-key')
        self.assertNotIn('fixture-api-key',str(self.db.settings.find_one({'_id':'feed_secret'})))
        instant=accounts.now().replace(microsecond=0);config.update(enabled=True,interval_minutes=30);self.db.settings.replace_one({'_id':'refresh'},{'_id':'refresh',**config})
        with mutex(self.db,'refresh-queue') as token:self.assertFalse(tick(self.db,lambda:self.fail('overlapping runner')))
        called=[];self.assertTrue(tick(self.db,lambda:called.append(True) or {'total':4},clock=lambda:instant));self.assertEqual(len(called),1)
        self.assertEqual(control(self.db)['next_run'],instant+timedelta(minutes=30))
        self.assertFalse(tick(self.db,lambda:self.fail('early run'),clock=lambda:instant+timedelta(minutes=2)))
        config.update(randomize=True,minimum_minutes=20,maximum_minutes=40);self.db.settings.replace_one({'_id':'refresh'},{'_id':'refresh',**config})
        later=instant+timedelta(minutes=31)
        class RNG:
            def randint(self,a,b):self_args=(a,b);return 27
        def failed():raise RuntimeError('secret URL must not enter run records')
        self.assertTrue(tick(self.db,failed,clock=lambda:later,rng=RNG()))
        self.assertEqual(control(self.db)['next_run'],later+timedelta(minutes=27));self.assertEqual(self.db.refresh_runs.count_documents({'success':False}),1)
        self.assertNotIn('secret URL',str(list(self.db.refresh_runs.find())))
        self.assertEqual(app.lots.count_documents({}),4)

    def test_admin_settings_and_secret_never_returned(self):
        admin,_=self.user('admin@example.test',True)
        self.assertEqual(admin.put('/api/admin/feed-key',json={'api_key':'fixture-secret-key'}).status_code,200)
        data=admin.get('/api/admin/settings').get_json();self.assertTrue(data['key_configured']);self.assertNotIn('fixture-secret-key',json.dumps(data));self.assertNotIn('fixture-secret-key',str(list(self.db.audit.find())))
        config=settings(self.db);config['interval_minutes']=1;self.assertEqual(admin.put('/api/admin/settings',json=config).status_code,400)
        config['interval_minutes']=30;config.update(randomize=True,minimum_minutes=40,maximum_minutes=20);self.assertEqual(admin.put('/api/admin/settings',json=config).status_code,400)
        config.update(minimum_minutes=20,maximum_minutes=40);self.assertEqual(admin.put('/api/admin/settings',json=config).status_code,200)

    def test_photo_sizes_and_video_exclusion(self):
        payload={'lotImages':[{'sequence':1,'link':[{'url':'https://cs.copart.com/test_thb.jpg','isThumbNail':True},{'url':'https://cs.copart.com/test_ful.jpg'},{'url':'https://cs.copart.com/test_hrs.jpg','isHdImage':True}]},{'sequence':90,'link':[{'url':'https://cs.copart.com/test.mp4','isEngineSound':True}]}]}
        with patch('photos.urllib.request.build_opener') as opener:
            opener.return_value.open.return_value.__enter__.return_value.read.return_value=json.dumps(payload).encode()
            data=gallery(self.db,{'gallery_url':'https://inventoryv2.copart.io/v1/lotImages/80000001','thumbnail_url':'https://cs.copart.com/test_thb.jpg'})
        self.assertEqual(len(data['photos']),1);self.assertTrue(data['photos'][0]['standard'].endswith('_ful.jpg'));self.assertTrue(data['photos'][0]['high'].endswith('_hrs.jpg'))

    def test_alert_baseline_new_match_rerun_and_isolation(self):
        a,uid=self.user('alerts-a@example.test');b,_=self.user('alerts-b@example.test')
        self.assertEqual(a.patch('/api/settings/notifications',json={'push_enabled':True}).status_code,200)
        sid=self.watch(a,{'make':'TOYOTA','zip':'01001','radius':'10'},True)
        evaluate(app.lots,self.db,app.saved);self.assertEqual(self.db.alerts.count_documents({}),0)
        source=app.lots.find_one({'_id':'80000001'});source['_id']='80000005';app.lots.insert_one(source)
        near_miss=dict(source);near_miss['_id']='80000006';near_miss['make']='HONDA';app.lots.insert_one(near_miss)
        evaluate(app.lots,self.db,app.saved);evaluate(app.lots,self.db,app.saved)
        self.assertEqual(self.db.alerts.count_documents({}),1);self.assertEqual(self.db.deliveries.count_documents({'status':'queued'}),1)
        payload=a.get('/api/alerts').get_json();self.assertEqual(payload['unread'],1);alert=payload['items'][0]
        self.assertEqual(alert['lot_id'],'80000005');self.assertEqual(b.get('/api/alerts').get_json()['items'],[])
        self.assertEqual(b.patch('/api/alerts/'+alert['id']).status_code,404)
        self.assertEqual(b.patch('/api/saved-searches/'+sid+'/alerts',json={'enabled':False,'push':False}).status_code,404)
        a.patch('/api/alerts/'+alert['id']);self.assertEqual(a.get('/api/alerts').get_json()['unread'],0)
        a.post('/api/alerts/read-all');self.assertEqual(a.get('/api/alerts').get_json()['unread'],0)

    def test_push_rotation_optout_rate_limit_and_failure(self):
        a,uid=self.user('push@example.test');b,_=self.user('other@example.test')
        self.assertFalse(a.get('/api/settings').get_json()['notifications']['push_enabled'])
        old=a.patch('/api/settings/notifications',json={'push_enabled':True}).get_json()['notifications']['topic'];self.assertGreater(len(old),40)
        self.assertIsNone(b.get('/api/settings').get_json()['notifications']['topic']);self.assertNotIn(old,str(self.db.notifications.find_one({'_id':uid})))
        response=a.post('/api/settings/notifications/test');self.assertEqual(response.status_code,202);job=response.get_json()['queued'];self.assertEqual(a.post('/api/settings/notifications/test').status_code,429)
        a.post('/api/settings/notifications/rotate');self.assertNotEqual(a.get('/api/settings').get_json()['notifications']['topic'],old)
        calls=[];dispatch(self.db,app.saved,lambda topic:calls.append(topic));self.assertEqual(calls,[]);self.assertEqual(self.db.deliveries.find_one({'_id':job})['status'],'cancelled')
        sid=self.watch(a,push=True);new=app.lots.find_one({'_id':'80000001'});new['_id']='80000007';app.lots.insert_one(new);evaluate(app.lots,self.db,app.saved)
        def fail(topic):raise RuntimeError('topic must not be logged '+topic)
        dispatch(self.db,app.saved,fail);self.assertEqual(self.db.alerts.count_documents({}),1);self.assertEqual(self.db.deliveries.count_documents({'status':'failed'}),1)
        self.assertNotIn(old,str(list(self.db.deliveries.find())))
        a.patch('/api/settings/notifications',json={'push_enabled':False});self.assertEqual(self.db.deliveries.count_documents({'status':'failed'}),0);self.assertEqual(self.db.alerts.count_documents({}),1)

    def test_criteria_change_resets_baseline_and_settings_require_account(self):
        for url in ('/api/settings','/api/alerts','/settings','/alerts'):self.assertEqual(self.web.get(url).status_code,401)
        a,uid=self.user('edit@example.test');sid=self.watch(a)
        response=a.patch('/api/saved-searches/'+sid,json={'name':'Updated watch','criteria':{'make':'HONDA'}});self.assertEqual(response.status_code,200)
        evaluate(app.lots,self.db,app.saved);self.assertEqual(self.db.alerts.count_documents({}),0)
        new=app.lots.find_one({'_id':'80000004'});new['_id']='80000008';app.lots.insert_one(new);evaluate(app.lots,self.db,app.saved)
        self.assertEqual(self.db.alerts.count_documents({}),1)
        values={'view':'list','zip':'01001','radius':25,'sort':'nearest','page_size':24};a.patch('/api/preferences',json=values)
        self.assertEqual(a.get('/api/settings').get_json()['preferences'],values)

    def test_analytics_contains_no_query_zip_or_credentials(self):
        a,uid=self.user('metrics@example.test',True);a.get('/api/lots?make=TOYOTA&zip=01002');a.get('/api/lots/80000001');a.post('/api/saved-searches',json={'name':'Private text','criteria':{'make':'TOYOTA'}})
        events=list(self.db.events.find());encoded=str(events)
        for secret in ('01002','TOYOTA','Private text',PASSWORD,'metrics@example.test'):self.assertNotIn(secret,encoded)
        data=a.get('/api/admin/overview').get_json();self.assertEqual(data['metrics']['search'],1);self.assertEqual(data['metrics']['detail'],1);self.assertEqual(data['metrics']['saved_search'],1);self.assertEqual(data['metrics']['active_accounts'],1)
