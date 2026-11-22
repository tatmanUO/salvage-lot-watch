"""Anonymous aggregates, admin access, validation, and stable warning transitions."""
from datetime import timedelta
from unittest.mock import patch
import unittest
import app
import test_platform as fixtures
from performance_monitor import sample,store,aggregate,evaluate_warnings,DEFAULTS
from accounts import now

class PerformanceTests(unittest.TestCase):
    setUp=fixtures.PlatformTests.setUp
    tearDown=fixtures.PlatformTests.tearDown
    browser=fixtures.PlatformTests.browser
    user=fixtures.PlatformTests.user
    def test_exact_averages_error_rates_and_bucketed_p95(self):
        instant=now().replace(second=0,microsecond=0)
        store(self.db,[sample('server_api','/api/lots','GET',ms,status,instant) for ms,status in [(100,200),(200,200),(2000,500)]])
        result=aggregate(self.db,'server_api',instant,instant+timedelta(minutes=1),60)
        self.assertEqual(result['summary']['count'],3);self.assertEqual(result['summary']['avg_ms'],766.7)
        self.assertEqual(result['summary']['p95_ms'],2000);self.assertEqual(result['summary']['errors'],1)
        self.assertEqual(result['summary']['error_percent'],33.33)
        self.assertEqual(len(result['series']),1);self.assertEqual(result['routes'][0]['route'],'/api/lots')
        document=self.db.performance_minutes.find_one()
        self.assertNotIn('owner',document);self.assertNotIn('email',document);self.assertNotIn('url',document)
    def test_browser_samples_are_validated_and_admin_graph_is_private(self):
        guest=self.browser()
        measurement={'kind':'browser_page','route':'/','method':'PAGE','ms':321,'status':200}
        self.assertEqual(guest.post('/api/performance/browser',json={'samples':[measurement]}).status_code,204)
        self.assertEqual(self.db.performance_minutes.find_one()['count'],1)
        self.assertEqual(guest.post('/api/performance/browser',json={'samples':[{**measurement,'route':'/?zip=97401'}]}).status_code,400)
        self.assertEqual(guest.post('/api/performance/browser',json={'samples':[{**measurement,'email':'secret@example.com'}]}).status_code,400)
        self.assertEqual(guest.post('/api/performance/browser',json={'samples':[{**measurement,'ms':-1}]}).status_code,400)
        self.assertEqual(guest.get('/api/admin/performance').status_code,401)
        web,uid=self.user('performanceuser@example.com')
        self.assertEqual(web.get('/api/admin/performance').status_code,403)
        admin,uid=self.user('performanceadmin@example.com',admin=True)
        value=admin.get('/api/admin/performance?kind=browser_page').get_json()
        self.assertEqual(value['summary']['count'],1);self.assertEqual(value['summary']['avg_ms'],321)
        self.assertEqual(admin.get('/api/admin/performance?interval=2').status_code,400)
        self.assertEqual(admin.get('/api/admin/performance?from=2020-01-01&to=2026-01-01').status_code,400)
        self.assertEqual(admin.put('/api/admin/performance/settings',json=DEFAULTS).status_code,200)
        self.assertEqual(admin.put('/api/admin/performance/settings',json={**DEFAULTS,'error_percent':-1}).status_code,400)
    def test_warnings_require_repeated_bad_checks_and_recover(self):
        instant=now().replace(second=0,microsecond=0)
        store(self.db,[sample('server_api','/api/lots','GET',2000,500 if i==0 else 200,instant) for i in range(20)])
        with patch('performance_monitor.now',return_value=instant+timedelta(seconds=1)):evaluate_warnings(self.db)
        self.assertEqual(self.db.performance_warnings.count_documents({'active':True}),0)
        with patch('performance_monitor.now',return_value=instant+timedelta(seconds=62)):evaluate_warnings(self.db)
        self.assertEqual(self.db.performance_warnings.count_documents({'active':True}),2)
        count=self.db.site_events.count_documents({'kind':'performance_warning'})
        with patch('performance_monitor.now',return_value=instant+timedelta(seconds=123)):evaluate_warnings(self.db)
        self.assertEqual(self.db.site_events.count_documents({'kind':'performance_warning'}),count)
        self.db.performance_minutes.delete_many({})
        store(self.db,[sample('server_api','/api/lots','GET',20,200,instant+timedelta(minutes=3)) for _ in range(20)])
        with patch('performance_monitor.now',return_value=instant+timedelta(seconds=184)):evaluate_warnings(self.db)
        self.assertEqual(self.db.performance_warnings.count_documents({'active':True}),0)
    def test_per_user_timings_top_ten_search_and_refresh_markers(self):
        admin,aid=self.user('comparisonadmin@example.test',admin=True);web,uid=self.user('person+special@example.test');instant=now().replace(second=0,microsecond=0)
        store(self.db,[sample('server_api','/api/lots','GET',100,200,instant,owner=uid),sample('server_api','/api/lots','GET',500,200,instant,owner=aid)])
        self.assertEqual(aggregate(self.db,'server_api',instant,instant+timedelta(minutes=1))['summary']['count'],2)
        self.assertEqual(aggregate(self.db,'server_api',instant,instant+timedelta(minutes=1),owner=uid)['summary']['avg_ms'],100)
        self.db.refresh_runs.insert_one({'started_at':instant-timedelta(minutes=1),'completed_at':instant+timedelta(minutes=1),'status':'passed'})
        result=admin.get('/api/admin/performance',query_string={'from':instant.isoformat(),'to':(instant+timedelta(minutes=2)).isoformat(),'users':uid}).get_json()
        self.assertEqual(result['users'][0]['email'],'person+special@example.test');self.assertEqual(result['users'][0]['summary']['avg_ms'],100);self.assertEqual(len(result['refreshes']),1)
        top=admin.get('/api/admin/performance/users').get_json()['items'];self.assertEqual({row['id'] for row in top},{uid,aid})
        self.assertEqual(admin.get('/api/admin/performance/users?email=%2Bspecial').get_json()['items'][0]['id'],uid)
        self.assertEqual(admin.get('/api/admin/performance/users?email=.*').get_json()['items'],[])
        self.assertEqual(web.get('/api/admin/performance/users').status_code,403)
        self.assertEqual(admin.get('/api/admin/performance?users=unknown').status_code,400)
        measurement={'kind':'browser_api','route':'/api/lots','method':'GET','ms':234,'status':200}
        self.assertEqual(web.post('/api/performance/browser',json={'samples':[measurement]}).status_code,204)
        self.assertEqual(self.db.performance_user_minutes.find_one({'owner':uid,'kind':'browser_api'})['total_ms'],234)
