"""Watch transitions and authorization against isolated Mongo fixtures."""
import test_platform as fixtures
import unittest
from unittest.mock import patch
import app
from notifications import evaluate, dispatch
from lot_watches import changes, state

class LotWatchTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def add(self,web,lot='80000001'):
        result=web.post('/api/watchlist',json={'lot_id':lot})
        self.assertEqual(result.status_code,201,result.get_json())
        return result.get_json()

    def test_baseline_changes_and_idempotency(self):
        web,uid=self.user('watch@example.com');watch=self.add(web)
        self.assertEqual(self.add(web)['id'],watch['id'])
        evaluate(app.lots,self.db,app.saved,'a');self.assertEqual(self.db.alerts.count_documents({}),0)
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':1200,'sale_status':'On Approval'}})
        evaluate(app.lots,self.db,app.saved,'b');evaluate(app.lots,self.db,app.saved,'b')
        alerts=list(self.db.alerts.find({}));self.assertEqual(len(alerts),1)
        self.assertIn('Sale status',alerts[0]['reason']);self.assertIn('1,200',alerts[0]['reason'])
        self.assertEqual(web.get('/api/alerts').status_code,200)
        self.assertEqual(len(web.get('/api/alert-popups').get_json()['batches']),1)
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':1000}})
        evaluate(app.lots,self.db,app.saved,'c');self.assertEqual(self.db.alerts.count_documents({}),2)

    def test_owner_and_options(self):
        web,uid=self.user('watchowner@example.com');other,_=self.user('otherwatch@example.com');watch=self.add(web);url='/api/watchlist/'+watch['id']
        self.assertEqual(other.get('/api/watchlist').get_json()['items'],[])
        self.assertEqual(other.patch(url,json={'enabled':False}).status_code,404)
        self.assertEqual(other.delete(url).status_code,404)
        self.assertEqual(self.browser().post('/api/watchlist',json={'lot_id':'80000001'}).status_code,201)
        self.assertEqual(web.patch(url,json={'price':'yes'}).status_code,400)
        self.assertEqual(web.patch(url,json={'push':True}).status_code,400)
        web.patch(url,json={'price':False})
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':900}})
        evaluate(app.lots,self.db,app.saved,'a');self.assertEqual(self.db.alerts.count_documents({}),0)
        web.patch(url,json={'enabled':False})
        app.lots.delete_one({'_id':'80000001'});evaluate(app.lots,self.db,app.saved,'b')
        self.assertEqual(self.db.alerts.count_documents({}),0)
        self.assertFalse(web.get('/api/watchlist').get_json()['items'][0]['state']['listed'])
        web.patch(url,json={'enabled':True});evaluate(app.lots,self.db,app.saved,'c')
        self.assertEqual(self.db.alerts.count_documents({}),0)
        self.assertEqual(web.delete(url).status_code,204)

    def test_availability_and_disappearance(self):
        web,uid=self.user('availablewatch@example.com')
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':None}});self.add(web)
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':3000}});evaluate(app.lots,self.db,app.saved,'a')
        self.assertIn('available',self.db.alerts.find_one({})['reason'])
        app.lots.delete_one({'_id':'80000001'});evaluate(app.lots,self.db,app.saved,'b')
        self.assertEqual(self.db.alerts.count_documents({}),2)
        app.lots.insert_one({'_id':'80000001','price':3000});evaluate(app.lots,self.db,app.saved,'c')
        self.assertEqual(self.db.alerts.count_documents({}),3)
        self.assertEqual(changes(state({'price':1,'currency':'USD'}),state({'price':1,'currency':'CAD'}))[0][0],'price')

    def test_push_only_cancel_and_global_preferences(self):
        web,uid=self.user('pushwatch@example.com');watch=self.add(web)
        web.patch('/api/settings/notifications',json={'push_enabled':True,'in_app':False})
        web.patch('/api/watchlist/'+watch['id'],json={'push':True})
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':700}});evaluate(app.lots,self.db,app.saved,'a')
        self.assertEqual(self.db.alerts.count_documents({}),0);self.assertEqual(self.db.deliveries.count_documents({'status':'queued'}),1)
        web.delete('/api/watchlist/'+watch['id'])
        sender=patch('notifications.send_ntfy').start()
        try:dispatch(self.db,app.saved,sender=sender);sender.assert_not_called()
        finally:patch.stopall()

    def test_saved_search_status_is_owner_scoped_and_monitor_time_is_durable(self):
        web,uid=self.user('status@example.com');other,_=self.user('statusother@example.com')
        sid=fixtures.PlatformTests.watch(self,web)
        url='/api/saved-searches/'+sid+'/status'
        data=web.get(url).get_json()
        self.assertEqual(data['match_count'],2);self.assertEqual(data['methods'],['In-app'])
        self.assertTrue(data['last_checked_at']);self.assertEqual(other.get(url).status_code,404)
        checked=data['last_checked_at']
        app.lots.insert_one({'_id':'90000001','make':'TOYOTA','year':2023})
        self.assertEqual(web.get(url).get_json()['match_count'],3)
        self.assertEqual(web.get(url).get_json()['last_checked_at'],checked)
        evaluate(app.lots,self.db,app.saved,'status-refresh')
        self.assertTrue(self.db.alerts.find_one({'owner':uid})['reason'])
        self.assertEqual(app.saved.find_one({'_id':sid})['last_match_count'],3)

    def test_guest_session_and_signup_transfer(self):
        guest=self.browser();other=self.browser()
        cookie=guest.get('/api/session').headers.get('Set-Cookie','')
        self.assertNotIn('Max-Age',cookie);self.assertNotIn('Expires=',cookie)
        watch=self.add(guest)
        search=guest.post('/api/saved-searches',json={'name':'Temporary','criteria':{'make':'TOYOTA'}}).get_json()
        self.assertEqual(other.get('/api/watchlist').get_json()['items'],[])
        self.assertEqual(other.delete('/api/watchlist/'+watch['id']).status_code,404)
        self.assertTrue(self.db.lot_watches.find_one({'_id':watch['id']}).get('expires_at'))
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':100}})
        evaluate(app.lots,self.db,app.saved,'guest-change');self.assertEqual(self.db.alerts.count_documents({}),0)
        guest,uid=self.user('guesttransfer@example.com',web=guest)
        items=guest.get('/api/watchlist').get_json()['items'];self.assertEqual(len(items),1)
        self.assertEqual(items[0]['lot_id'],watch['lot_id']);self.assertNotIn('expires_at',items[0])
        self.assertEqual(self.add(guest)['id'],items[0]['id'])
        self.assertEqual(self.db.lot_watches.count_documents({'owner':uid}),1)
        self.assertEqual(guest.get('/api/saved-searches').get_json()['items'][0]['id'],search['id'])
        self.assertNotIn('expires_at',app.saved.find_one({'_id':search['id']}))
        evaluate(app.lots,self.db,app.saved,'account-change');self.assertEqual(self.db.alerts.count_documents({'owner':uid}),1)

    def test_individual_popup_dismissal_does_not_dismiss_siblings(self):
        web,uid=self.user('dismisswatch@example.com');other,_=self.user('otherdismiss@example.com')
        self.add(web,'80000001');self.add(web,'80000002');self.add(web,'80000003')
        app.lots.update_many({},{'$set':{'sale_status':'On Approval'}})
        evaluate(app.lots,self.db,app.saved,'three-alerts')
        batch=web.get('/api/alert-popups').get_json()['batches'][0]
        self.assertEqual(len(batch['items']),3);self.assertFalse(batch['grouped'])
        url='/api/alert-popups/'+batch['id']+'/items/'+batch['items'][0]['id']
        self.assertEqual(other.patch(url).status_code,404)
        self.assertEqual(web.patch(url).status_code,200)
        remaining=web.get('/api/alert-popups').get_json()['batches'][0]
        self.assertEqual(len(remaining['items']),2)
        self.assertEqual(self.db.alerts.count_documents({'owner':uid,'read_at':None}),3)
        for item in remaining['items']:web.patch('/api/alert-popups/'+batch['id']+'/items/'+item['id'])
        self.assertEqual(web.get('/api/alert-popups').get_json()['batches'],[])

    def test_last_change_records_before_after_even_with_alerts_paused(self):
        web,uid=self.user('lastchange@example.com');other,_=self.user('lastchangeother@example.com')
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':4000,'currency':'USD','sale_status':'PURE SALE'}})
        watch=self.add(web);self.assertNotIn('last_change',watch)
        web.patch('/api/watchlist/'+watch['id'],json={'enabled':False,'price':False,'status':False})
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':3000,'sale_status':'ON APPROVAL'}})
        evaluate(app.lots,self.db,app.saved,'last-change-snapshot')
        data=web.get('/api/watchlist').get_json()['items'][0];change=data['last_change']
        self.assertEqual(change['before']['price'],4000);self.assertEqual(change['after']['price'],3000)
        self.assertEqual(change['before']['sale_status'],'PURE SALE');self.assertEqual(change['after']['sale_status'],'ON APPROVAL')
        self.assertTrue(change['observed_at']);self.assertEqual(self.db.alerts.count_documents({'owner':uid}),0)
        self.assertEqual(other.get('/api/watchlist').get_json()['items'],[])
        # Retries and later unchanged snapshots preserve the last real change.
        evaluate(app.lots,self.db,app.saved,'last-change-snapshot')
        evaluate(app.lots,self.db,app.saved,'later-unchanged-snapshot')
        self.assertEqual(web.get('/api/watchlist').get_json()['items'][0]['last_change'],change)

    def test_last_change_tracks_availability_currency_and_disappearance(self):
        web,uid=self.user('lastchangeavailability@example.com');watch=self.add(web)
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':None}})
        evaluate(app.lots,self.db,app.saved,'price-removed')
        change=web.get('/api/watchlist').get_json()['items'][0]['last_change']
        self.assertEqual(change['before']['price'],1000);self.assertIsNone(change['after']['price'])
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':2500,'currency':'USD'}})
        evaluate(app.lots,self.db,app.saved,'price-added')
        app.lots.update_one({'_id':'80000001'},{'$set':{'currency':'CAD'}})
        evaluate(app.lots,self.db,app.saved,'currency-change')
        change=web.get('/api/watchlist').get_json()['items'][0]['last_change']
        self.assertEqual(change['before']['price'],2500);self.assertEqual(change['after']['price'],2500)
        self.assertEqual(change['before']['currency'],'USD');self.assertEqual(change['after']['currency'],'CAD')
        app.lots.delete_one({'_id':'80000001'});evaluate(app.lots,self.db,app.saved,'no-longer-listed')
        change=web.get('/api/watchlist').get_json()['items'][0]['last_change']
        self.assertTrue(change['before']['listed']);self.assertFalse(change['after']['listed'])
        app.lots.insert_one({'_id':'80000001','price':2000});evaluate(app.lots,self.db,app.saved,'listed-again')
        change=web.get('/api/watchlist').get_json()['items'][0]['last_change']
        self.assertFalse(change['before']['listed']);self.assertTrue(change['after']['listed'])

    def test_saved_search_samples_match_filters_sort_and_owner(self):
        web,uid=self.user('previewowner@example.com');other,_=self.user('previewother@example.com')
        for n,price in enumerate((900,800,700,600)):
            app.lots.insert_one({'_id':str(90000010+n),'make':'TOYOTA','model':'CAMRY','model_group':'CAMRY','year':2020,'state':'MA','price':price,'thumbnail_url':f'https://cs.copart.com/fixture/{n}.jpg','source_fields':{'Fixture':'not a preview field'}})
        criteria={'make':'TOYOTA','state':'MA','sort':'price_asc'}
        saved=web.post('/api/saved-searches',json={'name':'Preview search','criteria':criteria}).get_json()
        url='/api/saved-searches/'+saved['id']+'/status';data=web.get(url).get_json()
        self.assertEqual(data['match_count'],5)
        self.assertEqual([x['lot_number'] for x in data['samples']],['90000013','90000012','90000011'])
        self.assertTrue(data['samples'][0]['thumbnail_url']);self.assertNotIn('source_fields',data['samples'][0])
        self.assertEqual(other.get(url).status_code,404)
        self.assertNotIn('last_checked_at',app.saved.find_one({'_id':saved['id']}))
        empty=web.post('/api/saved-searches',json={'name':'No matches','criteria':{'make':'MAZDA'}}).get_json()
        data=web.get('/api/saved-searches/'+empty['id']+'/status').get_json()
        self.assertEqual(data['match_count'],0);self.assertEqual(data['samples'],[])

    def test_saved_search_samples_share_radius_matching(self):
        web,uid=self.user('previewradius@example.com')
        criteria={'make':'TOYOTA','zip':'01001','radius':'5','sort':'nearest'}
        saved=web.post('/api/saved-searches',json={'name':'Nearby previews','criteria':criteria}).get_json()
        data=web.get('/api/saved-searches/'+saved['id']+'/status').get_json()
        inventory=web.get('/api/lots',query_string={**criteria,'page_size':'12'}).get_json()
        self.assertEqual(data['match_count'],inventory['total'])
        self.assertEqual([x['lot_number'] for x in data['samples']],[x['lot_number'] for x in inventory['items'][:3]])

    def test_selected_alert_deletion_is_private_and_updates_popups_and_unread(self):
        web,uid=self.user('deletealerts@example.com');other,oid=self.user('otherdeletealerts@example.com')
        self.add(web,'80000001');self.add(web,'80000002');self.add(other,'80000001')
        app.lots.update_many({},{'$set':{'sale_status':'ON APPROVAL'}})
        evaluate(app.lots,self.db,app.saved,'delete-alert-batch')
        alerts=web.get('/api/alerts').get_json()['items'];foreign=other.get('/api/alerts').get_json()['items'][0]['id']
        self.assertEqual(web.delete('/api/alerts',json={'ids':[alerts[0]['id'],foreign]}).status_code,404)
        self.assertEqual(web.get('/api/alerts').get_json()['total'],2)
        response=web.delete('/api/alerts',json={'ids':[alerts[0]['id']]})
        self.assertEqual(response.status_code,200);self.assertEqual(response.get_json()['deleted'],1)
        data=web.get('/api/alerts').get_json();self.assertEqual(data['total'],1);self.assertEqual(data['unread'],1)
        popups=web.get('/api/alert-popups').get_json();self.assertEqual(len(popups['batches'][0]['items']),1)
        self.assertEqual(popups['unread'],1);self.assertEqual(other.get('/api/alerts').get_json()['total'],1)
        self.assertEqual(web.delete('/api/alerts',json={'ids':[alerts[0]['id']]}).get_json()['deleted'],0)
        self.assertEqual(web.patch('/api/alerts/'+alerts[0]['id']).status_code,404)
        web.delete('/api/alerts',json={'ids':[alerts[1]['id']]})
        self.assertEqual(web.get('/api/alerts').get_json()['total'],0)
        self.assertEqual(web.get('/api/alert-popups').get_json()['batches'],[])
        evaluate(app.lots,self.db,app.saved,'delete-alert-batch')
        self.assertEqual(web.get('/api/alerts').get_json()['total'],0)

    def test_alert_delete_validation_and_account_requirement(self):
        web,uid=self.user('deletevalidation@example.com')
        self.assertEqual(self.browser().delete('/api/alerts',json={'ids':['id']}).status_code,401)
        for body in ({},{'ids':[]},{'ids':'id'},{'ids':[{}]},{'ids':['']},{'ids':['a']*501},{'ids':['a'],'owner':'other'}):
            self.assertEqual(web.delete('/api/alerts',json=body).status_code,400,body)
        self.assertEqual(web.delete('/api/alerts',json={'ids':['missing']}).status_code,404)

    def test_deleted_site_alert_does_not_reappear_on_worker_retry(self):
        from notifications import evaluate_site_events
        from site_events import record
        web,uid=self.user('deletesitealert@example.com',admin=True)
        evaluate_site_events(self.db)
        record(self.db,'worker_error','Fixture fault','Fixture details',source_id='delete-site-fixture')
        evaluate_site_events(self.db)
        alerts=web.get('/api/alerts').get_json()['items'];self.assertTrue(alerts)
        ids=[x['id'] for x in alerts]
        web.delete('/api/alerts',json={'ids':ids})
        evaluate_site_events(self.db)
        self.assertEqual(web.get('/api/alerts').get_json()['total'],0)

    def test_zero_distance_limit_keeps_far_and_unknown_distance_vehicles(self):
        app.lots.insert_one({'_id':'80000005','year':2024,'make':'TOYOTA','model':'CAMRY','model_group':'CAMRY','city':'UNKNOWN','state':'CA','zip':None})
        for radius in ('0',''):
            data=self.web.get('/api/lots',query_string={'zip':'01001','radius':radius,'sort':'nearest','page_size':'12'}).get_json()
            self.assertEqual(data['total'],5,data)
            self.assertEqual(data['items'][-1]['lot_number'],'80000005')
            self.assertIsNone(data['items'][-1]['distance_miles'])
            self.assertEqual([x['lot_number'] for x in data['items'][:4]],['80000001','80000002','80000003','80000004'])
        data=self.web.get('/api/lots?zip=01001&radius=0&sort=nearest&reverse=true').get_json()
        self.assertEqual(data['total'],5);self.assertEqual(data['items'][-1]['lot_number'],'80000005')
        bounded=self.web.get('/api/lots?zip=01001&radius=10&sort=nearest').get_json()
        self.assertEqual(bounded['total'],3)
        self.assertNotIn('80000005',[x['lot_number'] for x in bounded['items']])

    def test_zero_distance_limit_when_all_locations_are_unknown_and_saved(self):
        app.lots.update_many({},{'$unset':{'yard_number':'','auction':'','zip':''}})
        data=self.web.get('/api/lots?zip=01001&radius=0&sort=nearest').get_json()
        self.assertEqual(data['total'],4,data)
        web,uid=self.user('unlimiteddistance@example.com')
        response=web.patch('/api/preferences',json={'sort':'nearest','zip':'01001','radius':0})
        self.assertEqual(response.status_code,200,response.get_json())
        sid=fixtures.PlatformTests.watch(self,web,{'zip':'01001','radius':'0','sort':'nearest'})
        self.assertEqual(app.saved.find_one({'_id':sid})['last_match_count'],4)
        data=web.get('/api/saved-searches/'+sid+'/status').get_json()
        self.assertEqual(data['match_count'],4);self.assertEqual(len(data['samples']),3)
        self.assertEqual(web.get('/api/lots?zip=01001&radius=-1&sort=nearest').status_code,400)
        self.assertEqual(web.get('/api/lots?zip=01001&radius=3001&sort=nearest').status_code,400)

    def test_watchlist_bulk_delete_is_owned_and_cancels_pending_push(self):
        web,uid=self.user('bulk-watch@example.com');other,oid=self.user('other-bulk-watch@example.com')
        a=self.add(web,'80000001');b=self.add(web,'80000002');foreign=self.add(other,'80000003')
        self.db.deliveries.insert_one({'_id':'bulk-fixture-push','owner':uid,'watch_id':a['id'],'status':'queued'})
        self.assertEqual(web.delete('/api/watchlist',json={'ids':[a['id'],foreign['id']]}).status_code,404)
        self.assertEqual(web.get('/api/watchlist').json['items'].__len__(),2)
        result=web.delete('/api/watchlist',json={'ids':[a['id'],b['id']]})
        self.assertEqual(result.status_code,200);self.assertEqual(result.json['deleted'],2)
        self.assertEqual(web.get('/api/watchlist').json['items'],[])
        self.assertEqual(len(other.get('/api/watchlist').json['items']),1)
        self.assertEqual(self.db.deliveries.find_one({'_id':'bulk-fixture-push'})['status'],'cancelled')
        guest=self.browser();watch=self.add(guest);self.assertEqual(guest.delete('/api/watchlist',json={'ids':[watch['id']]}).json['deleted'],1)

    def test_select_all_alerts_spans_pages_with_exclusions_and_new_alert_protection(self):
        from accounts import now
        from datetime import datetime,timedelta
        web,uid=self.user('all-alerts@example.com');other,oid=self.user('other-all-alerts@example.com')
        old=now()-timedelta(hours=1)
        self.db.alerts.insert_many([{'_id':f'bulk-alert-{i:03d}','owner':uid,'lot_id':str(i),'search_id':'fixture','vehicle':'Fixture','matched_at':old,'received_at':old,'read_at':None} for i in range(70)])
        self.db.alerts.insert_one({'_id':'foreign-bulk-alert','owner':oid,'lot_id':'other','search_id':'fixture','matched_at':old,'received_at':old,'read_at':None})
        data=web.get('/api/alerts').json;self.assertEqual(len(data['items']),30);self.assertEqual(data['total'],70)
        received=datetime.fromisoformat(data['selection_before'])+timedelta(seconds=1)
        self.db.alerts.insert_one({'_id':'after-selection','owner':uid,'lot_id':'new','search_id':'fixture','vehicle':'New','matched_at':old,'received_at':received,'read_at':None})
        body={'all':True,'before':data['selection_before'],'except_ids':['bulk-alert-050'],'include_ids':[]}
        result=web.delete('/api/alerts',json=body)
        self.assertEqual(result.status_code,200,result.json);self.assertEqual(result.json['deleted'],69)
        self.assertEqual({x['id'] for x in web.get('/api/alerts').json['items']},{'bulk-alert-050','after-selection'})
        self.assertEqual(other.get('/api/alerts').json['total'],1)
        body['include_ids']=['after-selection'];self.assertEqual(web.delete('/api/alerts',json=body).json['deleted'],1)
        self.assertEqual(web.get('/api/alerts').json['total'],1)

    def test_remove_all_alert_options_keeps_selected_vehicles_and_cancels_push(self):
        web,uid=self.user('clearwatch@example.com');other,oid=self.user('clearother@example.com')
        a=self.add(web);b=self.add(web,'80000002');foreign=self.add(other,'80000003')
        self.db.lot_watches.update_many({'owner':uid},{'$set':{'daily_auction':True}})
        self.db.deliveries.insert_one({'_id':'queued-clear-watch','owner':uid,'watch_id':a['id'],'status':'queued'})
        url='/api/watchlist/alerts'
        self.assertEqual(web.patch(url,json={'ids':[a['id'],foreign['id']]}).status_code,404)
        self.assertTrue(self.db.lot_watches.find_one({'_id':a['id']})['options']['enabled'])
        response=web.patch(url,json={'ids':[a['id']]});self.assertEqual(response.status_code,200)
        updated=self.db.lot_watches.find_one({'_id':a['id']});self.assertFalse(any(updated['options'].values()));self.assertFalse(updated['daily_auction'])
        self.assertEqual(self.db.lot_watches.count_documents({'owner':uid}),2)
        self.assertTrue(self.db.lot_watches.find_one({'_id':b['id']})['options']['enabled'])
        self.assertTrue(self.db.lot_watches.find_one({'_id':foreign['id']})['options']['enabled'])
        self.assertEqual(self.db.deliveries.find_one({'_id':'queued-clear-watch'})['status'],'cancelled')
        app.lots.update_one({'_id':'80000001'},{'$set':{'price':500,'sale_status':'Sold'}})
        evaluate(app.lots,self.db,app.saved,'cleared')
        self.assertEqual(self.db.alerts.count_documents({'watch_id':a['id']}),0)
        self.assertEqual(web.patch(url,json={'ids':[]}).status_code,400)
