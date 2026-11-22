"""Refresh attempts and admin notifications with stubbed feeds/providers."""
import unittest,uuid
from datetime import datetime,timedelta,timezone
from unittest.mock import patch
import app
from refresh_service import tick,control,set_key,queue_refresh,settings,MIN_INTERVAL
from site_events import record,initialize_preferences
from notifications import evaluate_site_events,dispatch
from werkzeug.security import generate_password_hash

class RefreshHistoryTests(unittest.TestCase):
 def setUp(self):
  self.db=app.client['slw_test_history_'+uuid.uuid4().hex];self.old=app.accounts_db;app.accounts_db=self.db
  self.admin=self.user('admin');self.other=self.user('user')
  self.web=self.web_for(self.admin)
 def tearDown(self):app.accounts_db=self.old;app.client.drop_database(self.db.name)
 def user(self,role):
  uid=uuid.uuid4().hex;self.db.users.insert_one({'_id':uid,'email':uid+'@example.test','role':role,'active':True,'created_at':datetime.now(timezone.utc),'password_hash':generate_password_hash('Fixture-password-987!')});return uid
 def web_for(self,uid):
  w=app.app.test_client();w.environ_base['HTTP_X_CSRF_TOKEN']=w.get('/api/session').json['csrf'];session=self.db.sessions.find_one({'csrf':w.environ_base['HTTP_X_CSRF_TOKEN']});self.db.sessions.update_one({'_id':session['_id']},{'$set':{'uid':uid}});return w
 def test_one_retry_then_stop_and_keep_last_success(self):
  set_key(self.db,'fixture-secret');start=datetime.now(timezone.utc).replace(microsecond=0);calls=[]
  self.db.refresh_control.insert_one({'_id':'inventory','pending':True,'job_id':'chain','last_success':start-timedelta(days=1)})
  def fail():
   calls.append(True);raise RuntimeError('https://secret.invalid/?authKey=DO_NOT_LOG')
  self.assertTrue(tick(self.db,fail,clock=lambda:start));first=self.db.refresh_runs.find_one({'attempt':1})
  self.assertEqual(first['status'],'failed');self.assertEqual(control(self.db)['retry_at'],start+timedelta(minutes=MIN_INTERVAL))
  self.assertFalse(tick(self.db,fail,clock=lambda:start+timedelta(minutes=MIN_INTERVAL-1)))
  self.assertTrue(tick(self.db,fail,clock=lambda:start+timedelta(minutes=MIN_INTERVAL)))
  self.assertEqual(self.db.refresh_runs.count_documents({}),2);self.assertIsNone(control(self.db)['retry_at'])
  self.assertFalse(tick(self.db,fail,clock=lambda:start+timedelta(days=1)));self.assertEqual(len(calls),2)
  self.assertEqual(control(self.db)['last_success'],start-timedelta(days=1))
  self.assertNotIn('DO_NOT_LOG',str(list(self.db.refresh_runs.find())))
  self.assertEqual(self.db.site_events.count_documents({'kind':'refresh_fault'}),2)
 def test_retry_recovers_and_records_running_before_runner(self):
  set_key(self.db,'fixture-secret');start=datetime.now(timezone.utc).replace(microsecond=0)
  self.db.refresh_control.insert_one({'_id':'inventory','pending':True,'job_id':'recovery'})
  def fail():raise ValueError('bad csv')
  tick(self.db,fail,clock=lambda:start)
  def success():
   self.assertEqual(self.db.refresh_runs.count_documents({'status':'running','attempt':2}),1);return {'total':7}
  tick(self.db,success,clock=lambda:start+timedelta(minutes=MIN_INTERVAL))
  self.assertEqual(self.db.refresh_runs.find_one({'attempt':2})['status'],'passed');self.assertIsNone(control(self.db)['retry_at'])
  self.assertEqual(control(self.db)['last_success'],start+timedelta(minutes=MIN_INTERVAL))
 def test_manual_refresh_accelerates_pending_retry(self):
  set_key(self.db,'fixture-secret');start=datetime.now(timezone.utc).replace(microsecond=0)
  self.db.refresh_control.insert_one({'_id':'inventory','pending':True,'job_id':'manual-retry'})
  def fail():raise ValueError('bad csv')
  self.assertTrue(tick(self.db,fail,clock=lambda:start))
  early=start+timedelta(seconds=10)
  self.assertFalse(tick(self.db,fail,clock=lambda:early))
  with patch('refresh_service.now',return_value=early):
   queued=self.web.post('/api/admin/refresh')
   self.assertEqual(queued.status_code,202)
   self.assertEqual(queued.json['queued'],'manual-retry')
   self.assertEqual(self.web.post('/api/admin/refresh').status_code,409)
   self.assertTrue(tick(self.db,lambda:{'total':7},clock=lambda:early))
   self.assertEqual(self.web.post('/api/admin/refresh').status_code,409)
  self.assertEqual(self.db.refresh_runs.count_documents({'job_id':'manual-retry'}),2)
  self.assertEqual(self.db.refresh_runs.find_one({'attempt':2})['status'],'passed')
  self.assertIsNone(control(self.db)['retry_at'])
 def test_manual_refresh_after_second_failure_starts_new_chain(self):
  set_key(self.db,'fixture-secret');start=datetime.now(timezone.utc).replace(microsecond=0)
  self.db.refresh_control.insert_one({'_id':'inventory','pending':True,'job_id':'failed-chain'})
  def fail():raise ValueError('bad csv')
  self.assertTrue(tick(self.db,fail,clock=lambda:start))
  retry=start+timedelta(minutes=MIN_INTERVAL)
  self.assertTrue(tick(self.db,fail,clock=lambda:retry))
  early=retry+timedelta(seconds=10)
  with patch('refresh_service.now',return_value=early):
   job=queue_refresh(self.db)
   self.assertNotEqual(job,'failed-chain')
   self.assertTrue(tick(self.db,lambda:{'total':7},clock=lambda:early))
  self.assertEqual(self.db.refresh_runs.find_one({'job_id':job})['attempt'],1)
 def test_independent_channels_categories_role_isolation_and_dedup(self):
  self.assertEqual(self.web.put('/api/admin/notification-settings',json={'in_app':False,'push':True,'categories':['refresh_fault']}).status_code,200)
  prefs=self.db.notifications.find_one({'_id':self.admin});self.assertFalse(prefs['site_in_app']);self.assertTrue(prefs['site_push'])
  record(self.db,'refresh_passed','Passed','safe details',source_id='ignore')
  record(self.db,'refresh_fault','Fault','One retry scheduled',source_id='fault')
  evaluate_site_events(self.db);evaluate_site_events(self.db)
  self.assertEqual(self.db.alerts.count_documents({}),0);self.assertEqual(self.db.deliveries.count_documents({'owner':self.admin}),1)
  sent=[];dispatch(self.db,app.saved,sender=lambda topic:sent.append(True));self.assertEqual(sent,[True])
  self.assertEqual(self.web.put('/api/admin/notification-settings',json={'in_app':True,'push':False,'categories':['new_account']}).status_code,200)
  record(self.db,'new_account','New account','Review Users',source_id='new')
  evaluate_site_events(self.db);evaluate_site_events(self.db)
  self.assertEqual(self.db.alerts.count_documents({'owner':self.admin}),1)
  self.assertEqual(self.web.get('/api/alerts').json['unread'],1)
  other=self.web_for(self.other);self.assertEqual(other.get('/api/admin/notification-settings').status_code,403);self.assertEqual(other.get('/api/alerts').json['total'],0)
  self.assertEqual(self.web.put('/api/admin/notification-settings',json={'in_app':True,'push':False,'categories':['secrets']}).status_code,400)
 def test_site_delivery_failure_does_not_recurse_and_demotion_cancels(self):
  self.web.put('/api/admin/notification-settings',json={'in_app':True,'push':True,'categories':['delivery_fault']})
  record(self.db,'delivery_fault','Provider fault','Review queue',source_id='provider')
  evaluate_site_events(self.db)
  def fail(topic):raise RuntimeError('secret topic must not enter logs')
  dispatch(self.db,app.saved,sender=fail)
  self.assertEqual(self.db.alerts.count_documents({}),1);self.assertEqual(self.db.site_events.count_documents({}),1)
  self.db.users.update_one({'_id':self.admin},{'$set':{'role':'user'}})
  self.assertEqual(self.web.get('/api/alerts').json['total'],0)
  job=self.db.deliveries.find_one();self.db.deliveries.update_one({'_id':job['_id']},{'$set':{'status':'queued'}})
  dispatch(self.db,app.saved,sender=lambda topic:self.fail('Demoted admin got push'))
  self.assertEqual(self.db.deliveries.find_one()['status'],'cancelled')
