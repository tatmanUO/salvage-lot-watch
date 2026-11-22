import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import Mock
import app
import test_platform as fixtures
from auction_reminders import evaluate,auction_start
from notifications import rotate,dispatch

class AuctionReminderTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def configure(self,web,**values):
        return web.put('/api/auction-notifications',json={'enabled':False,'reminders':True,'lead_minutes':30,'watch_all':True,'search_all':False,'timezone_auto':False,'timezone':'UTC','in_app':True,'push':False,**values})
    def test_all_watch_scope_grouping_deduplication_and_no_stale_push(self):
        web,uid=self.user('reminders@example.test');rotate(self.db,uid)
        for identifier in ('80000001','80000002'):
            web.post('/api/watchlist',json={'lot_id':identifier});app.lots.update_one({'_id':identifier},{'$set':{'sale_date':'2026-11-14','details.Auction.Sale time (HHMM)':'1000','details.Auction.Time Zone':'UTC'}})
        self.assertEqual(self.configure(web,push=True).status_code,200)
        self.assertTrue(web.get('/api/watchlist').get_json()['daily_all'])
        self.assertEqual(len(web.get('/api/daily-auctions?start=2026-11-14').get_json()['items']),2)
        instant=datetime(2026,11,14,9,30,tzinfo=timezone.utc)
        evaluate(app.lots,self.db,app.saved,instant);evaluate(app.lots,self.db,app.saved,instant+timedelta(minutes=1))
        self.assertEqual(self.db.alerts.count_documents({'kind':'auction_reminder'}),1);self.assertEqual(self.db.auction_reminder_events.count_documents({}),2)
        alert=self.db.alerts.find_one({});self.assertIn('2 vehicles',alert['vehicle']);self.assertIn('80000001',alert['message']);self.assertIn('80000002',alert['message'])
        self.assertEqual(self.db.deliveries.count_documents({'kind':'auction_reminder'}),1)
        sender=Mock()
        from unittest.mock import patch
        with patch('notifications.now',return_value=instant+timedelta(hours=1)):dispatch(self.db,app.saved,sender=sender)
        sender.assert_not_called();self.assertEqual(self.db.deliveries.find_one({})['status'],'cancelled')
    def test_saved_search_scope_owner_and_unknown_times(self):
        web,uid=self.user('searchreminders@example.test');other,oid=self.user('otherreminders@example.test')
        web.post('/api/saved-searches',json={'name':'Tesla','criteria':{'make':'TESLA'}})
        self.configure(web,watch_all=False,search_all=True)
        app.lots.update_one({'_id':'80000002'},{'$set':{'sale_date':'2026-11-14','details.Auction.Sale time (HHMM)':'1000','details.Auction.Time Zone':'UTC'}})
        self.assertEqual(len(web.get('/api/daily-auctions?start=2026-11-14').get_json()['items']),1);self.assertEqual(other.get('/api/daily-auctions?start=2026-11-14').get_json()['items'],[])
        evaluate(app.lots,self.db,app.saved,datetime(2026,11,14,9,30,tzinfo=timezone.utc));self.assertEqual(self.db.alerts.count_documents({'owner':uid}),1);self.assertEqual(self.db.alerts.count_documents({'owner':oid}),0)
        self.assertIsNone(auction_start({'sale_date':'2026-11-14','sale_time':'1000'}))
        self.assertIsNone(auction_start({'sale_date':'2026-11-14','sale_time':'2500','sale_timezone':'UTC'}))
        self.assertEqual(auction_start({'sale_date':'2026-11-14','sale_time':'1000','sale_timezone':'PST'}).hour,18)
        self.assertIsNone(auction_start({'sale_date':'2026-11-01','sale_time':'0130','sale_timezone':'EST'}))
        self.assertEqual(self.configure(web,lead_minutes=0).status_code,400)

    def test_global_scope_respects_muted_vehicle_and_bulk_alert_removal(self):
        web,uid=self.user('mutedauction@example.test')
        watches=[]
        for identifier in ('80000001','80000002'):
            watches.append(web.post('/api/watchlist',json={'lot_id':identifier}).get_json())
            app.lots.update_one({'_id':identifier},{'$set':{'sale_date':'2026-11-14'}})
        web.post('/api/saved-searches',json={'name':'All','criteria':{}})
        self.configure(web,search_all=True)
        self.assertEqual(len(web.get('/api/daily-auctions?start=2026-11-14').get_json()['items']),2)
        web.patch('/api/watchlist/alerts',json={'ids':[watches[0]['id']]})
        items=web.get('/api/daily-auctions?start=2026-11-14').get_json()['items'];self.assertEqual([item['lot_id'] for item in items],['80000002'])
        web.patch('/api/daily-auctions/sources/watch/'+watches[0]['id'],json={'enabled':True})
        self.assertEqual(len(web.get('/api/daily-auctions?start=2026-11-14').get_json()['items']),2)
