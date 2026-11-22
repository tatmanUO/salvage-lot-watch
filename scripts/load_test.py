"""Guarded authenticated HTTP load test. Run only against an isolated test account DB.

The web process must use ACCOUNT_DB=slw_test_load_* and expose its test port only
inside Docker. Inventory is read-only. No photo/feed/ZIP providers are exercised.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import gzip
import hashlib
import json
import math
import random
import secrets
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from accounts import now,initialize
from account_indexes import install
from database import connect,account_database

parser=argparse.ArgumentParser();parser.add_argument('--database',required=True);parser.add_argument('--url',default='http://127.0.0.1:8002');parser.add_argument('--seed',action='store_true');parser.add_argument('--fixture',default='/tmp/slw-load-fixture.json');parser.add_argument('--levels',default='25,100,300');parser.add_argument('--seconds',type=int,default=30);parser.add_argument('--output',default='/tmp/slw-load-results.json');parser.add_argument('--cleanup',action='store_true');args=parser.parse_args()
if not args.database.startswith('slw_test_load_'):raise SystemExit('Load tests require an isolated slw_test_load_* account database')
client,lots=connect();db=client[args.database]
if args.cleanup:
    client.drop_database(db.name);Path(args.fixture).unlink(missing_ok=True);print('Isolated load-test account data removed; inventory untouched.');raise SystemExit()
if args.seed:
    if db.users.count_documents({}):raise SystemExit('Choose a fresh test database; refusing to overwrite users')
    initialize(db);install(db);tokens=[];users=[];sessions=[]
    for index in range(1000):
        uid=f'load-user-{index:04d}';token=secrets.token_urlsafe(32);tokens.append(token)
        users.append(dict(_id=uid,email=f'load-{index:04d}@example.invalid',role='user',active=True,created_at=now(),last_activity=None,preferences={},password_hash='unused-load-fixture-no-password-login'))
        sessions.append(dict(_id=hashlib.sha256(token.encode()).hexdigest(),uid=uid,guest='guest:load-'+uid,csrf=secrets.token_urlsafe(32),expires_at=now()+timedelta(hours=2)))
    db.users.insert_many(users);db.sessions.insert_many(sessions)
    source=account_database(client)
    for name in ('zip_cache','yards','yard_distances'):
        records=list(source[name].find({} if name!='yard_distances' else {'origin_zip':'97401'}))
        if records:db[name].insert_many(records)
    identifiers=[x['_id'] for x in lots.find({},{'_id':1}).limit(100)]
    Path(args.fixture).write_text(json.dumps(dict(tokens=tokens,lot_ids=identifiers)));Path(args.fixture).chmod(0o600)
    print('Created 1,000 isolated accounts and sessions; copied disposable geographic caches. Inventory untouched.');raise SystemExit()
fixture=json.loads(Path(args.fixture).read_text());tokens=fixture['tokens'];ids=fixture['lot_ids'];session_map={item['uid']:item['csrf'] for item in db.sessions.find({},{'uid':1,'csrf':1})};csrf_tokens=[session_map[f'load-user-{index:04d}'] for index in range(1000)];levels=[int(value) for value in args.levels.split(',')]
if any(not 1<=value<=1000 for value in levels) or not 5<=args.seconds<=600:raise SystemExit('Invalid load levels or duration')

def request(path,index,body=None):
    start=time.perf_counter();error=False;size=0;status=0
    try:
        headers={'Cookie':'slw_session='+tokens[index],'Accept-Encoding':'gzip'}
        if body is not None:headers.update({'Content-Type':'application/json','X-CSRF-Token':csrf_tokens[index]})
        req=urllib.request.Request(args.url+path,data=json.dumps(body).encode() if body is not None else None,headers=headers)
        with urllib.request.urlopen(req,timeout=30) as response:
            raw=response.read();size=len(raw);status=response.status
            if response.headers.get('Content-Encoding')=='gzip':raw=gzip.decompress(raw)
            if raw:
                value=json.loads(raw)
                if not isinstance(value,dict) or value.get('error'):error=True
    except urllib.error.HTTPError as exc:status=exc.code;error=True
    except Exception:error=True
    return dict(ms=round((time.perf_counter()-start)*1000,2),error=error,status=status,bytes=size)

cases=[('newest','/api/lots?sort=year_desc&page_size=24'),('price','/api/lots?sort=price_asc&page_size=24'),('oregon','/api/lots?state=OR&sort=year_desc&page_size=24'),('nearest_all','/api/lots?zip=97401&radius=0&sort=nearest&page_size=24'),('nearest_250','/api/lots?zip=97401&radius=250&sort=nearest&page_size=24'),('toyota','/api/lots?make=TOYOTA&sort=year_desc&page_size=24'),('bin_budget','/api/lots?buy_now=true&price_max=10000&sort=price_asc&page_size=24')]
# Prime the same normal endpoint caches a browsing session uses; no remote APIs.
for index in range(16):
    _,path=cases[index%len(cases)];request(path,index)
for index in range(4):request('/api/filter-options',index)
report=dict(registered_accounts=db.users.count_documents({}),inventory_lots=lots.count_documents({}),seconds_per_level=args.seconds,scenario='Authenticated browsing every 3–7 seconds plus alert polling every 15 seconds and anonymous timing batches every 10 seconds; HTTP API only, no external images/providers',levels=[])
for users in levels:
    start=time.perf_counter();deadline=start+args.seconds
    def run(index):
        rng=random.Random(index+users);next_action=start+rng.uniform(0,2);next_poll=start+rng.uniform(0,15);next_flush=start+rng.uniform(0,10);observed=[];pending=[]
        while time.perf_counter()<deadline:
            instant=time.perf_counter()
            if instant>=next_poll:
                result=request('/api/alert-popups',index);observed.append(dict(case='alert_poll',**result));pending.append(dict(kind='browser_api',route='/api/alert-popups',method='GET',ms=result['ms'],status=result['status']));next_poll=time.perf_counter()+15
            if instant>=next_action:
                value=rng.random()
                if value<.60:
                    name,path=cases[rng.randrange(len(cases))]
                    if rng.random()<.25:
                        name='varied_filters';path=f'/api/lots?state={rng.choice(["OR","CA","WA","TX","FL"])}&year_min={rng.randrange(2000,2024)}&price_max={rng.randrange(2000,25000,500)}&sort=year_desc&page_size=24'
                elif value<.82:name='detail';path='/api/lots/'+ids[rng.randrange(len(ids))]
                elif value<.94:name='options';path='/api/filter-options'+('?make=TOYOTA' if rng.random()<.5 else '')
                else:name='watchlist';path='/api/watchlist'
                result=request(path,index);observed.append(dict(case=name,**result));route='/api/lots/<lot_id>' if name=='detail' else path.split('?')[0];pending.append(dict(kind='browser_api',route=route,method='GET',ms=result['ms'],status=result['status']));next_action=time.perf_counter()+rng.uniform(3,7)
            if instant>=next_flush and pending:
                observed.append(dict(case='telemetry_flush',**request('/api/performance/browser',index,body={'samples':pending[:20]})));pending=pending[20:];next_flush=time.perf_counter()+10
            time.sleep(.05)
        return observed
    with ThreadPoolExecutor(max_workers=users) as pool:observed=[item for batch in pool.map(run,range(users)) for item in batch]
    elapsed=time.perf_counter()-start
    def summary(values):
        times=sorted(x['ms'] for x in values)
        def percentile(p):return times[min(len(times)-1,math.ceil(len(times)*p)-1)] if times else None
        return dict(requests=len(values),errors=sum(x['error'] for x in values),avg_ms=round(sum(times)/len(times),2) if times else None,p50_ms=percentile(.5),p95_ms=percentile(.95),p99_ms=percentile(.99),max_ms=max(times) if times else None)
    result=dict(active_users=users,elapsed_s=round(elapsed,2),requests_per_second=round(len(observed)/elapsed,2),**summary(observed),cases={name:summary([item for item in observed if item['case']==name]) for name in sorted({item['case'] for item in observed})})
    report['levels'].append(result);Path(args.output).write_text(json.dumps(report,indent=2));print(json.dumps({key:value for key,value in result.items() if key!='cases'}),flush=True)
# A simultaneous arrival burst is distinct from users who pause between actions.
start=time.perf_counter()
with ThreadPoolExecutor(max_workers=300) as pool:burst=list(pool.map(lambda index:request(cases[index%len(cases)][1],index),range(300)))
report['burst_300']=dict(elapsed_s=round(time.perf_counter()-start,2),**summary(burst));Path(args.output).write_text(json.dumps(report,indent=2));print('Simultaneous 300-request burst:',json.dumps(report['burst_300']),flush=True)
client.close()
