"""Shared refresh queue/lease, encrypted feed key and validated scheduling."""
from contextlib import contextmanager
from datetime import timedelta
import os
import random
import secrets
from cryptography.fernet import Fernet
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError
from accounts import now

MIN_INTERVAL = max(15,int(os.getenv('FEED_MIN_INTERVAL_MINUTES','15')))
DEFAULT = {'enabled':False,'interval_minutes':MIN_INTERVAL,'randomize':False,'minimum_minutes':MIN_INTERVAL,'maximum_minutes':max(30,MIN_INTERVAL)}

def settings(db):
    db.settings.update_one({'_id':'refresh'},{'$setOnInsert':DEFAULT},upsert=True)
    return {k:v for k,v in db.settings.find_one({'_id':'refresh'}).items() if k!='_id'}

def validate_settings(value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULT): raise ValueError('Provide all refresh settings')
    if type(value['enabled']) is not bool or type(value['randomize']) is not bool: raise ValueError('Use boolean refresh switches')
    for key in ('interval_minutes','minimum_minutes','maximum_minutes'):
        if type(value[key]) is not int or not MIN_INTERVAL<=value[key]<=10080: raise ValueError(f'Intervals must be {MIN_INTERVAL}–10080 minutes')
    if value['minimum_minutes']>value['maximum_minutes']: raise ValueError('Minimum interval exceeds maximum')
    return value

def next_time(config, completed, rng=None):
    minutes = (rng or random.SystemRandom()).randint(config['minimum_minutes'],config['maximum_minutes']) if config['randomize'] else config['interval_minutes']
    return completed+timedelta(minutes=minutes)

def cipher():
    key=os.getenv('FEED_ENCRYPTION_KEY')
    if not key: raise ValueError('Deployment FEED_ENCRYPTION_KEY is required')
    return Fernet(key.encode())

def set_key(db, value):
    if not isinstance(value,str) or not 1<=len(value.strip())<=512 or any(ord(c)<33 for c in value.strip()): raise ValueError('Enter a valid feed API key')
    encrypted=cipher().encrypt(value.strip().encode()).decode()
    db.settings.replace_one({'_id':'feed_secret'},{'_id':'feed_secret','encrypted_key':encrypted},upsert=True)

def get_key(db):
    item=db.settings.find_one({'_id':'feed_secret'})
    return cipher().decrypt(item['encrypted_key'].encode()).decode() if item else None

def key_configured(db): return db.settings.count_documents({'_id':'feed_secret','encrypted_key':{'$type':'string'}},limit=1)>0

@contextmanager
def mutex(db, name, seconds=60):
    try: db.locks.update_one({'_id':name},{'$setOnInsert':{'until':now()-timedelta(seconds=1)}},upsert=True)
    except DuplicateKeyError: pass
    token=secrets.token_hex(24)
    lock=db.locks.find_one_and_update({'_id':name,'until':{'$lt':now()}},{'$set':{'until':now()+timedelta(seconds=seconds),'token':token}},return_document=ReturnDocument.AFTER)
    try: yield token if lock else None
    finally:
        if lock: db.locks.update_one({'_id':name,'token':token},{'$set':{'until':now()-timedelta(seconds=1)}})

def control(db): return db.refresh_control.find_one({'_id':'inventory'}) or {}

def queue_refresh(db):
    if not key_configured(db): raise ValueError('Configure the feed API key before refreshing')
    with mutex(db,'refresh-queue') as token:
        if not token: raise ValueError('Refresh controls are busy; retry shortly')
        current=control(db)
        instant = now()
        if current.get('pending') or current.get('running_until', instant) > instant:
            raise ValueError('A refresh is already queued or running')
        last_started = current.get('last_started')
        retry_now = bool(last_started and db.refresh_runs.find_one({
            'job_id': current.get('job_id'),
            'attempt': current.get('attempt'),
            'started_at': last_started,
            'status': 'failed',
        }, {'_id': 1}))
        if current.get('retry_at') and not retry_now:
            raise ValueError('An automatic retry is already scheduled; check refresh history for its time')
        if last_started and last_started + timedelta(minutes=MIN_INTERVAL) > instant and not retry_now:
            raise ValueError(f'Wait at least {MIN_INTERVAL} minutes between feed attempts')
        job = current.get('retry_job_id') or secrets.token_hex(16)
        db.refresh_control.update_one({'_id':'inventory'},{'$set':{
            'pending': True, 'retry_now': retry_now, 'job_id': job, 'requested_at': instant,
        }},upsert=True)
        return job

def _recover_interrupted(db, current, instant):
    """An expired worker lease is a recorded fault, never an invisible run."""
    run_id=current.get('running_run_id')
    if not run_id:return current
    run=db.refresh_runs.find_one({'_id':run_id,'status':'running'})
    if run:
        retry_at=max(instant,run['started_at']+timedelta(minutes=MIN_INTERVAL)) if run.get('attempt',1)==1 else None
        db.refresh_runs.update_one({'_id':run_id},{'$set':{
            'status':'failed','success':False,'completed_at':instant,
            'error_code':'WorkerInterrupted','retry_at':retry_at}})
        from site_events import record
        record(db,'refresh_fault','Inventory refresh interrupted','The worker stopped before completion. '+('One retry is scheduled.' if retry_at else 'The retry also faulted; review refresh history.'),source_id=run_id,at=instant)
        db.refresh_control.update_one({'_id':'inventory'},{'$set':{
            'retry_at':retry_at,'retry_job_id':run['job_id'] if retry_at else None,
            'last_completed':instant},'$unset':{'running_run_id':'','running_token':''}})
    return control(db)


def tick(db, runner, clock=now, rng=None):
    """One durable attempt, with at most one rate-limited retry per refresh.

    Inject runner/clock/RNG for checks. Neither a request nor a test needs a feed
    call. Recurring scheduled jobs are separate chains from this one retry.
    """
    instant=clock();config=settings(db)
    with mutex(db,'refresh-queue') as queue_token:
        if not queue_token:return False
        current=control(db)
        if current.get('running_until',instant-timedelta(seconds=1))>instant:return False
        current=_recover_interrupted(db,current,instant)
        retry_now = current.get('pending') and current.get('retry_now')
        retry_due=bool(current.get('retry_at') and (retry_now or current['retry_at']<=instant) and key_configured(db))
        due=(config['enabled'] and key_configured(db) and not current.get('retry_at')
             and (current.get('next_run') is None or current['next_run']<=instant))
        if not current.get('pending') and not retry_due and not due:return False
        if current.get('last_started') and current['last_started']+timedelta(minutes=MIN_INTERVAL)>instant and not retry_now:return False
        trigger='retry' if retry_due else 'manual' if current.get('pending') else 'scheduled'
        attempt=2 if retry_due else 1
        job=(current.get('retry_job_id') if retry_due else current.get('job_id') if current.get('pending') else None) or secrets.token_hex(16)
        token=secrets.token_hex(24);run_id=secrets.token_hex(16)
        db.refresh_runs.insert_one({'_id':run_id,'job_id':job,'attempt':attempt,
            'trigger':trigger,'status':'running','started_at':instant,
            'completed_at':None,'success':None,'error_code':None,'retry_at':None})
        if retry_due:db.refresh_runs.update_one({'job_id':job,'attempt':1},{'$set':{'retry_run_id':run_id}})
        db.refresh_control.update_one({'_id':'inventory'},{'$set':{
            'pending':False,'retry_now':False,'running_token':token,'running_run_id':run_id,
            'running_until':instant+timedelta(minutes=15),'last_started':instant,
            'job_id':job,'attempt':attempt,'retry_at':None,'retry_job_id':None}},upsert=True)
    import threading
    stop=threading.Event()
    def heartbeat():
        while not stop.wait(20):
            db.refresh_control.update_one({'_id':'inventory','running_token':token},
                {'$set':{'running_until':clock()+timedelta(minutes=15)}})
    thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
    report=None;error=None;fault_details={}
    try:report=runner()
    except Exception as exc:
        error=type(exc).__name__  # no exception messages/URLs
        if isinstance(getattr(exc,'http_status',None),int) and 100<=exc.http_status<=599:fault_details['http_status']=exc.http_status
    finally:stop.set();thread.join(timeout=1)
    completed=clock();config=settings(db)
    retry_at=max(completed,instant+timedelta(minutes=MIN_INTERVAL)) if error and attempt==1 else None
    db.refresh_runs.update_one({'_id':run_id},{'$set':{
        'completed_at':completed,'status':'failed' if error else 'passed',
        'success':error is None,'error_code':error,'fault_details':fault_details,'report':report if error is None else None,
        'retry_at':retry_at}})
    from site_events import record
    record(db,'refresh_fault' if error else 'refresh_passed',
           'Inventory refresh fault' if error else 'Inventory refresh passed',
           ('Attempt '+str(attempt)+' faulted. '+('One automatic retry is scheduled.' if retry_at else 'No further automatic retry for this run.')) if error else 'Attempt '+str(attempt)+' completed successfully. Review import counts in Overview.',
           source_id=run_id,at=completed)
    db.refresh_control.update_one({'_id':'inventory','running_token':token},{'$set':{
        'running_until':completed,'last_completed':completed,
        'next_run':next_time(config,completed,rng) if config['enabled'] else None,
        'last_success':completed if error is None else current.get('last_success'),
        'retry_at':retry_at,'retry_job_id':job if retry_at else None},
        '$unset':{'running_token':'','running_run_id':''}})
    return True
