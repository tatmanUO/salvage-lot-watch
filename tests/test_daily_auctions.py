"""Daily calendar, owner isolation, ZIP time zones and durable digests."""
from datetime import datetime, timezone, timedelta
import unittest
from unittest.mock import patch
import test_platform as fixtures
import app
from accounts import now
from daily_auctions import evaluate, schedule, zip_timezone
from notifications import dispatch,rotate

class DailyAuctionTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user

    def select(self,web,lot='80000001'):
        watch=web.post('/api/watchlist',json={'lot_id':lot}).get_json()
        response=web.patch('/api/daily-auctions/sources/watch/'+watch['id'],json={'enabled':True})
        self.assertEqual(response.status_code,200,response.get_json())
        return watch

    def config(self,web,**changes):
        value=dict(enabled=True,timezone_auto=False,timezone='America/Los_Angeles',time='07:00',in_app=True,push=False)
        return web.put('/api/daily-auctions/settings',json={**value,**changes})

    def test_week_deduplicates_and_updates_with_inventory(self):
        web,uid=self.user('daily@example.com');self.select(web)
        other,oid=self.user('otherdaily@example.com');self.select(other,'80000002')
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-12'}})
        app.lots.update_one({'_id':'80000002'},{'$set':{'sale_date':'2026-11-18'}})
        sid=web.post('/api/saved-searches',json={'name':'My cars','criteria':{}}).get_json()['id']
        self.assertEqual(web.patch('/api/daily-auctions/sources/search/'+sid,json={'enabled':True}).status_code,200)
        data=web.get('/api/daily-auctions?start=2026-11-12').get_json()
        self.assertEqual([x['lot_id'] for x in data['items']],['80000001','80000002'])
        self.assertEqual(data['items'][0]['sources'],['Watchlist','My cars'])
        self.assertEqual(data['end'],'2026-11-18')
        self.assertEqual(web.get('/api/saved-searches').get_json()['items'][0]['daily_auction'],True)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-20'}})
        self.assertEqual(len(web.get('/api/daily-auctions?start=2026-11-12').get_json()['items']),1)
        self.assertEqual(other.patch('/api/daily-auctions/sources/search/'+sid,json={'enabled':False}).status_code,404)
        self.assertEqual(web.get('/api/daily-auctions?start=bad').status_code,400)

    def test_guest_selections_migrate_but_delivery_requires_account(self):
        web=self.browser();watch=self.select(web)
        self.assertEqual(self.config(web).status_code,401)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-12'}})
        self.assertEqual(len(web.get('/api/daily-auctions?start=2026-11-12').get_json()['items']),1)
        web,uid=self.user('guestdaily@example.com',web=web)
        item=self.db.lot_watches.find_one({'owner':uid});self.assertTrue(item['daily_auction']);self.assertNotIn('expires_at',item)
        self.assertEqual(web.get('/daily-auctions').status_code,200)

    def test_zip_timezone_and_manual_override(self):
        for code,point,zone in [('97401',(44.06,-123.08),'America/Los_Angeles'),('10001',(40.75,-73.99),'America/New_York'),('85001',(33.45,-112.07),'America/Phoenix'),('96801',(21.3,-157.86),'Pacific/Honolulu')]:
            self.db.zip_cache.replace_one({'_id':code},{'_id':code,'coordinates':point,'expires_at':now()+timedelta(days=1)},upsert=True)
            self.assertEqual(zip_timezone(self.db,code),zone)
        web,uid=self.user('tz@example.com')
        self.assertEqual(self.config(web,timezone_auto=True,zip='10001').status_code,200)
        self.assertEqual(web.get('/api/daily-auctions').get_json()['settings']['timezone'],'America/New_York')
        self.assertEqual(self.config(web,timezone_auto=False,timezone='Pacific/Honolulu').status_code,200)
        self.assertEqual(web.get('/api/daily-auctions?zip=10001').get_json()['settings']['timezone'],'Pacific/Honolulu')
        for changes in ({'time':'12:00'},{'time':'bad'},{'timezone':'bad'},{'enabled':'yes'},{'push':True},{'in_app':False}):
            self.assertEqual(self.config(web,**changes).status_code,400,changes)

    def test_digest_once_per_local_day_even_after_retries(self):
        web,uid=self.user('morning@example.com');self.select(web);self.config(web)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-12','price':None}})
        before=datetime(2026,11,12,14,59,tzinfo=timezone.utc);morning=before+timedelta(minutes=1)
        evaluate(app.lots,self.db,app.saved,before);self.assertEqual(self.db.alerts.count_documents({}),0)
        evaluate(app.lots,self.db,app.saved,morning);evaluate(app.lots,self.db,app.saved,morning)
        alert=self.db.alerts.find_one({});self.assertEqual(alert['kind'],'daily_auction');self.assertIn('80000001',alert['message']);self.assertNotIn('Buy It Now',alert['message'])
        self.assertEqual(self.db.alerts.count_documents({}),1);self.assertEqual(len(web.get('/api/alert-popups').get_json()['batches']),1)
        web.delete('/api/alerts',json={'ids':[alert['_id']]});evaluate(app.lots,self.db,app.saved,morning)
        self.assertEqual(self.db.alerts.count_documents({'deleted_at':None}),0)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-13'}})
        evaluate(app.lots,self.db,app.saved,morning+timedelta(days=1));self.assertEqual(self.db.alerts.count_documents({'deleted_at':None}),1)

    def test_phone_list_and_disable_cancels_queue(self):
        web,uid=self.user('dailyphone@example.com');rotate(self.db,uid);self.select(web);self.config(web,push=True)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-12'}})
        evaluate(app.lots,self.db,app.saved,datetime(2026,11,12,15,tzinfo=timezone.utc))
        sender=unittest.mock.Mock();dispatch(self.db,app.saved,sender=sender)
        self.assertEqual(sender.call_count,1);self.assertIn('80000001',sender.call_args.args[1]);self.assertEqual(self.db.deliveries.find_one({})['status'],'sent')
        self.config(web,enabled=False,push=True)
        self.db.deliveries.update_many({},{'$set':{'status':'queued'}});sender.reset_mock();dispatch(self.db,app.saved,sender=sender)
        sender.assert_not_called();self.assertEqual(self.db.deliveries.find_one({})['status'],'cancelled')

    def test_archived_and_missing_dates_excluded_search_bounds_preserved(self):
        web,uid=self.user('dates@example.com');self.select(web)
        sid=web.post('/api/saved-searches',json={'name':'Archived','criteria':{'inventory':'archived'}}).get_json()['id']
        self.assertEqual(web.patch('/api/daily-auctions/sources/search/'+sid,json={'enabled':True}).status_code,400)
        sid=web.post('/api/saved-searches',json={'name':'Future','criteria':{'sale_date_from':'2026-11-15'}}).get_json()['id']
        web.patch('/api/daily-auctions/sources/search/'+sid,json={'enabled':True})
        app.lots.update_one({'_id':'80000002'},{'$set':{'sale_date':'2026-11-12'}})
        self.assertEqual(web.get('/api/daily-auctions?start=2026-11-12').get_json()['items'],[])

    def test_long_phone_list_includes_every_vehicle_and_retry_keeps_snapshot(self):
        web,uid=self.user('manydaily@example.com');rotate(self.db,uid)
        sid=web.post('/api/saved-searches',json={'name':'All auction cars','criteria':{}}).get_json()['id']
        web.patch('/api/daily-auctions/sources/search/'+sid,json={'enabled':True});self.config(web,push=True)
        app.lots.insert_many([{'_id':str(91000000+i),'year':2020,'make':'TOYOTA','model':'LONG MODEL NAME','city':'EUGENE','state':'OR','sale_date':'2026-11-12','price':1000,'currency':'USD'} for i in range(100)])
        instant=datetime(2026,11,12,15,tzinfo=timezone.utc)
        with patch('notifications.complete_popup_batch',side_effect=RuntimeError('Simulated interruption')):
            with self.assertRaises(RuntimeError):evaluate(app.lots,self.db,app.saved,instant)
        # A retry finishes the same digest even if the source inventory changed.
        app.lots.delete_one({'_id':'91000000'});evaluate(app.lots,self.db,app.saved,instant)
        jobs=list(self.db.deliveries.find({}).sort('_id',1));self.assertGreater(len(jobs),1)
        combined='\n'.join(x['message'] for x in jobs)
        for i in range(100):self.assertIn(str(91000000+i),combined)
        self.assertTrue(all(len(x['message'].encode())<=3000 for x in jobs))
        self.assertEqual(self.db.alerts.count_documents({}),1)
        evaluate(app.lots,self.db,app.saved,instant);self.assertEqual(self.db.deliveries.count_documents({}),len(jobs))

    def test_dst_and_noon_cutoff_empty_days_and_global_opt_out(self):
        web,uid=self.user('dstdaily@example.com');self.select(web);self.config(web)
        # In July Pacific 07:00 is UTC 14:00, rather than UTC 15:00 in November.
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-07-12'}})
        evaluate(app.lots,self.db,app.saved,datetime(2026,7,12,13,59,tzinfo=timezone.utc));self.assertEqual(self.db.alerts.count_documents({}),0)
        evaluate(app.lots,self.db,app.saved,datetime(2026,7,12,14,tzinfo=timezone.utc));self.assertEqual(self.db.alerts.count_documents({}),1)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-07-13'}})
        evaluate(app.lots,self.db,app.saved,datetime(2026,7,13,19,tzinfo=timezone.utc));self.assertEqual(self.db.alerts.count_documents({}),1)
        web.patch('/api/settings/notifications',json={'in_app':False})
        evaluate(app.lots,self.db,app.saved,datetime(2026,7,13,14,tzinfo=timezone.utc));self.assertEqual(self.db.alerts.count_documents({}),1)
        evaluate(app.lots,self.db,app.saved,datetime(2026,7,14,14,tzinfo=timezone.utc));self.assertEqual(self.db.alerts.count_documents({}),1)

    def test_bulk_watch_selection_is_owner_scoped_and_preserves_alert_options(self):
        web,uid=self.user('bulkcalendar@example.com');other,oid=self.user('otherbulkcalendar@example.com')
        a=web.post('/api/watchlist',json={'lot_id':'80000001'}).get_json();b=web.post('/api/watchlist',json={'lot_id':'80000002'}).get_json();foreign=other.post('/api/watchlist',json={'lot_id':'80000003'}).get_json()
        url='/api/daily-auctions/sources/watch'
        self.assertEqual(web.patch(url,json={'ids':[a['id'],foreign['id']],'enabled':True}).status_code,404)
        self.assertFalse(self.db.lot_watches.find_one({'_id':a['id']}).get('daily_auction',False))
        result=web.patch(url,json={'ids':[a['id'],b['id']],'enabled':True});self.assertEqual(result.status_code,200);self.assertEqual(result.get_json()['updated'],2)
        self.assertEqual(self.db.lot_watches.count_documents({'owner':uid,'daily_auction':True}),2)
        self.assertEqual(self.db.lot_watches.find_one({'_id':a['id']})['options'],a['options'])
        self.assertFalse(self.db.lot_watches.find_one({'_id':foreign['id']}).get('daily_auction',False))
        self.assertEqual(web.patch(url,json={'ids':[],'enabled':True}).status_code,400)

    def test_calendar_contains_copart_link_and_auction_details_from_both_sources(self):
        web,uid=self.user('dailycard@example.com');self.select(web)
        app.lots.update_one({'_id':'80000001'},{'$set':{'sale_date':'2026-11-12','sale_status':'ON MINIMUM BID','listing_url':'https://www.copart.com/lot/80000001','details.Auction.Sale time (HHMM)':'1000','details.Auction.Time Zone':'PST'}})
        sid=web.post('/api/saved-searches',json={'name':'Daily cars','criteria':{}}).get_json()['id'];web.patch('/api/daily-auctions/sources/search/'+sid,json={'enabled':True})
        item=web.get('/api/daily-auctions?start=2026-11-12').get_json()['items'][0]
        self.assertEqual(item['listing_url'],'https://www.copart.com/lot/80000001');self.assertEqual(item['sale_time'],'1000');self.assertEqual(item['sale_timezone'],'PST')
        self.assertEqual(item['sale_status'],'ON MINIMUM BID');self.assertEqual(len(item['sources']),2)
        self.db.lot_watches.delete_many({'owner':uid})
        item=web.get('/api/daily-auctions?start=2026-11-12').get_json()['items'][0]
        self.assertEqual(item['listing_url'],'https://www.copart.com/lot/80000001');self.assertEqual(item['sale_time'],'1000')

    def test_briefing_is_private_counts_unread_and_only_recent_watch_changes(self):
        from datetime import timedelta
        from accounts import now
        web,uid=self.user('briefing@example.test');other,oid=self.user('otherbriefing@example.test');watch=self.select(web)
        self.db.lot_watches.update_one({'_id':watch['id']},{'$set':{'last_change':{'observed_at':now(),'before':{'price':4000},'after':{'price':3000}}}})
        self.db.alerts.insert_many([{'_id':'brief-a','owner':uid,'read_at':None},{'_id':'brief-b','owner':uid,'read_at':None,'deleted_at':now()},{'_id':'brief-c','owner':oid,'read_at':None}])
        data=web.get('/api/daily-auctions/briefing').get_json();self.assertEqual(data['unread_alerts'],1);self.assertEqual(data['changes_total'],1)
        self.assertEqual(other.get('/api/daily-auctions/briefing').get_json()['changes_total'],0)
        self.assertEqual(self.browser().get('/api/daily-auctions/briefing').status_code,401)
        self.db.lot_watches.update_one({'_id':watch['id']},{'$set':{'last_change.observed_at':now()-timedelta(days=8)}});self.assertEqual(web.get('/api/daily-auctions/briefing').get_json()['changes_total'],0)
