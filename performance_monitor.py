"""Minute aggregates with optional server-derived account attribution."""
from collections import defaultdict
from datetime import datetime,timedelta,timezone
import hashlib
import math
import os
from queue import Queue,Empty,Full
from threading import Thread,Lock
from time import perf_counter
from flask import g,jsonify,request
from pymongo import UpdateOne
from accounts import now,require_user

BOUNDS=(100,250,500,1000,2000,3000,5000,10000,30000,120000,300000)
KINDS=('server_api','server_page','browser_page','browser_api','search_render')
DEFAULTS=dict(enabled=True,page_avg_ms=3000,api_p95_ms=1000,error_percent=2,min_requests=20)
RETENTION_DAYS=7
_writers={};_writers_lock=Lock()


def initialize(db):
    db.performance_minutes.create_index('expires_at',expireAfterSeconds=0)
    db.performance_minutes.create_index([('kind',1),('minute',1),('route',1)])
    db.performance_health.create_index('expires_at',expireAfterSeconds=0)
    db.performance_user_minutes.create_index('expires_at',expireAfterSeconds=0)
    db.performance_user_minutes.create_index([('owner',1),('kind',1),('minute',1),('route',1)])
    db.performance_user_minutes.create_index([('kind',1),('minute',1),('owner',1)])


def sample(kind,route,method,duration,status,at=None,owner=None):
    if kind not in KINDS or not isinstance(route,str) or len(route)>120 or method not in ('GET','POST','PUT','PATCH','DELETE','HEAD','PAGE'):raise ValueError('Invalid performance category')
    if type(duration) not in (int,float) or not 0<=duration<=300000 or not math.isfinite(duration) or type(status) is not int or not 0<=status<=599:raise ValueError('Invalid performance measurement')
    instant=at or now();minute=instant.replace(second=0,microsecond=0)
    value=dict(kind=kind,route=route,method=method,minute=minute,ms=float(duration),status=status)
    if owner is not None:
        if not isinstance(owner,str) or not 1<=len(owner)<=128:raise ValueError('Invalid account identifier')
        value['owner']=owner
    return value


def store(db,samples):
    buckets={}
    for item in samples:
        for owner in ([None,item['owner']] if item.get('owner') else [None]):
            key=(item['kind'],item['route'],item['method'],item['minute'],owner)
            value=buckets.setdefault(key,dict(count=0,total_ms=0,max_ms=0,errors=0,client_errors=0,histogram=defaultdict(int)))
            value['count']+=1;value['total_ms']+=item['ms'];value['max_ms']=max(value['max_ms'],item['ms'])
            value['errors']+=int(item['status']==0 or item['status']>=500);value['client_errors']+=int(400<=item['status']<500)
            value['histogram'][str(next(bound for bound in BOUNDS if item['ms']<=bound))]+=1
    operations=[];user_operations=[]
    for (kind,route,method,minute,owner),value in buckets.items():
        identifier=hashlib.sha256(repr((kind,route,method,minute,owner)).encode()).hexdigest()
        increments={field:value[field] for field in ('count','total_ms','errors','client_errors')}
        increments.update({'histogram.'+bound:count for bound,count in value['histogram'].items()})
        document=dict(kind=kind,route=route,method=method,minute=minute,expires_at=minute+timedelta(days=RETENTION_DAYS))
        if owner:document['owner']=owner
        (user_operations if owner else operations).append(UpdateOne({'_id':identifier},{'$setOnInsert':document,'$inc':increments,'$max':{'max_ms':value['max_ms']}},upsert=True))
    if operations:db.performance_minutes.bulk_write(operations,ordered=False)
    if user_operations:db.performance_user_minutes.bulk_write(user_operations,ordered=False)


class Writer:
    def __init__(self,db):
        self.db=db;self.queue=Queue(maxsize=10000);self.dropped=0;self.failed=0;self.ready=False
        Thread(target=self.run,daemon=True,name='performance-writer').start()
    def add(self,item):
        try:self.queue.put_nowait(item)
        except Full:self.dropped+=1
    def run(self):
        while True:
            first=self.queue.get();batch=[first]
            # Small bounded batches keep metrics off the request path.
            import time
            time.sleep(.25)
            while len(batch)<1000:
                try:batch.append(self.queue.get_nowait())
                except Empty:break
            try:
                if not self.ready:initialize(self.db);self.ready=True
                store(self.db,batch)
                self.db.performance_health.update_one({'_id':os.getenv('HOSTNAME','local')+':'+str(os.getpid())},{'$set':dict(at=now(),dropped=self.dropped,failed=self.failed,expires_at=now()+timedelta(hours=1))},upsert=True)
            except Exception:
                self.failed+=len(batch)
            finally:
                for _ in batch:self.queue.task_done()


def record(db,item,asynchronous=True):
    if not asynchronous:store(db,[item]);return
    key=(id(db.client),db.name)
    with _writers_lock:
        writer=_writers.get(key)
        if writer is None:writer=_writers[key]=Writer(db)
    writer.add(item)


def settings(db):
    value=db.settings.find_one({'_id':'performance'}) or {}
    return {key:value.get(key,default) for key,default in DEFAULTS.items()}


def group_fields():
    return dict(count={'$sum':'$count'},total_ms={'$sum':'$total_ms'},max_ms={'$max':'$max_ms'},errors={'$sum':'$errors'},client_errors={'$sum':'$client_errors'},**{'h'+str(bound):{'$sum':'$histogram.'+str(bound)} for bound in BOUNDS})


def summarize(item):
    count=item.get('count',0);target=math.ceil(count*.95);seen=0;p95=0
    for bound in BOUNDS:
        seen+=item.get('h'+str(bound),0)
        if seen>=target:p95=min(bound,item.get('max_ms',bound));break
    return dict(count=count,avg_ms=round(item.get('total_ms',0)/count,1) if count else None,p95_ms=round(p95,1) if count else None,max_ms=round(item.get('max_ms',0),1),errors=item.get('errors',0),client_errors=item.get('client_errors',0),error_percent=round(100*item.get('errors',0)/count,2) if count else 0)


def aggregate(db,kind,start,end,interval=300,route=None,owner=None):
    match={'kind':kind,'minute':{'$gte':start,'$lt':end}}
    if route:match['route']=route
    fields=group_fields()
    collection=db.performance_user_minutes if owner else db.performance_minutes
    if owner:match['owner']=owner
    result=next(collection.aggregate([{'$match':match},{'$facet':{
        'summary':[{'$group':{'_id':None,**fields}}],
        'series':[{'$group':{'_id':{'$dateTrunc':{'date':'$minute','unit':'minute','binSize':interval//60}},**fields}},{'$sort':{'_id':1}}],
        'routes':[{'$group':{'_id':'$route',**fields}},{'$sort':{'total_ms':-1}},{'$limit':25}]}}]),{})
    return dict(summary=summarize((result.get('summary') or [{}])[0]),series=[dict(at=item['_id'].isoformat(),**summarize(item)) for item in result.get('series',[])],routes=[dict(route=item['_id'],**summarize(item)) for item in result.get('routes',[])])


def evaluate_warnings(db):
    instant=now();control=db.performance_control.find_one({'_id':'warnings'}) or {}
    if control.get('checked_at') and instant-control['checked_at']<timedelta(minutes=1):return
    from refresh_service import mutex
    with mutex(db,'performance-warnings',seconds=60) as token:
        if not token:return
        config=settings(db)
        if not config['enabled']:
            db.performance_warnings.update_many({},{'$set':{'active':False,'consecutive':0}})
            db.performance_control.update_one({'_id':'warnings'},{'$set':{'checked_at':instant}},upsert=True);return
        start=instant.replace(second=0,microsecond=0)-timedelta(minutes=5)
        server=aggregate(db,'server_api',start,instant)['summary'];browser=aggregate(db,'browser_api',start,instant)['summary'];pages=aggregate(db,'browser_page',start,instant)['summary'];results=aggregate(db,'search_render',start,instant)['summary']
        api=browser if browser['count']>=config['min_requests'] else server
        rules=[('api_latency','API p95 latency',api,'p95_ms',config['api_p95_ms']),('page_latency','Average page load',pages,'avg_ms',config['page_avg_ms']),('results_latency','Average search results load',results,'avg_ms',config['page_avg_ms']),('server_errors','Server error rate',server,'error_percent',config['error_percent'])]
        from site_events import record as site_record
        for identifier,label,summary,field,threshold in rules:
            previous=db.performance_warnings.find_one({'_id':identifier}) or {}
            enough=summary['count']>=config['min_requests'];bad=enough and (summary[field] or 0)>threshold
            consecutive=previous.get('consecutive',0)+1 if bad else 0
            active=bad and (previous.get('active',False) or consecutive>=2)
            update=dict(label=label,active=bool(active),consecutive=consecutive,value=summary[field],threshold=threshold,count=summary['count'],checked_at=instant,unit='%' if field=='error_percent' else 'ms',enough_samples=enough)
            if active and not previous.get('active'):
                update['started_at']=instant
                site_record(db,'performance_warning','Site performance warning',f'{label} exceeded its configured threshold. Review Admin → Performance.',source_id=identifier+':'+instant.isoformat())
            db.performance_warnings.update_one({'_id':identifier},{'$set':update},upsert=True)
        db.performance_control.update_one({'_id':'warnings'},{'$set':{'checked_at':instant}},upsert=True)


def register(app,db_getter):
    @app.before_request
    def begin_timing():g.performance_started=perf_counter()

    @app.after_request
    def finish_timing(response):
        route=request.url_rule.rule if request.url_rule else 'unmatched'
        response.headers['X-Route-Pattern']=route
        # The shipped server is Gunicorn. Unit-test clients do not start writers.
        if request.environ.get('SERVER_SOFTWARE','').lower().startswith('gunicorn') and not app.testing and request.endpoint!='static' and not request.path.startswith('/api/admin/performance') and request.path not in ('/api/performance/browser','/api/health','/api/activity/heartbeat'):
            duration=(perf_counter()-g.get('performance_started',perf_counter()))*1000
            try:record(db_getter(),sample('server_api' if request.path.startswith('/api/') else 'server_page',route,request.method,min(duration,300000),response.status_code,owner=(g.get('user') or {}).get('_id')))
            except Exception:pass
        return response

    @app.post('/api/performance/browser')
    def browser_samples():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'samples'} or not isinstance(body['samples'],list) or not 1<=len(body['samples'])<=20:return jsonify(error='Provide 1–20 performance samples'),400
        routes={rule.rule for rule in app.url_map.iter_rules()}|{'unmatched'};pending=[]
        try:
            for value in body['samples']:
                if not isinstance(value,dict) or set(value)!={'kind','route','method','ms','status'} or value['kind'] not in ('browser_page','browser_api','search_render') or value['route'] not in routes or value['route']=='/api/performance/browser':raise ValueError('Invalid browser sample')
                pending.append(sample(value['kind'],value['route'],value['method'],value['ms'],value['status'],owner=(g.get('user') or {}).get('_id')))
        except (ValueError,TypeError) as exc:return jsonify(error='Invalid browser measurements'),400
        asynchronous=request.environ.get('SERVER_SOFTWARE','').lower().startswith('gunicorn') and not app.testing
        for item in pending:record(db_getter(),item,asynchronous)
        return '',204

    @app.get('/api/admin/performance')
    @require_user(admin=True)
    def performance_data():
        instant=now()
        try:
            if set(request.args)-{'from','to','interval','kind','route','users'} or any(len(request.args.getlist(k))!=1 for k in request.args):raise ValueError()
            start=datetime.fromisoformat(request.args.get('from',(instant-timedelta(hours=6)).isoformat()));end=datetime.fromisoformat(request.args.get('to',instant.isoformat()))
            interval=int(request.args.get('interval','300'));kind=request.args.get('kind','server_api');route=request.args.get('route') or None
            if start.tzinfo is None or end.tzinfo is None or not start<end or end-start>timedelta(days=RETENTION_DAYS) or interval not in (60,300,900,3600,86400) or (end-start).total_seconds()/interval>1500 or kind not in KINDS or (route and route not in {rule.rule for rule in app.url_map.iter_rules()}|{'unmatched'}):raise ValueError()
        except (ValueError,TypeError):return jsonify(error='Choose a valid time range up to 7 days and an appropriate interval'),400
        db=db_getter();user_ids=list(dict.fromkeys(request.args.get('users','').split(','))) if request.args.get('users') else []
        if len(user_ids)>10 or any(not value or len(value)>128 for value in user_ids):return jsonify(error='Select up to 10 users'),400
        users={user['_id']:user for user in db.users.find({'_id':{'$in':user_ids}},{'email':1})}
        if len(users)!=len(user_ids):return jsonify(error='One or more selected users no longer exist'),400
        result=aggregate(db,kind,start,end,interval,route)
        result['users']=[dict(id=uid,email=users[uid]['email'],**aggregate(db,kind,start,end,interval,route,owner=uid)) for uid in user_ids]
        refresh_query={'$or':[{'started_at':{'$gte':start,'$lt':end}},{'started_at':{'$lt':start},'completed_at':{'$gte':start}},{'started_at':{'$lt':start},'completed_at':None,'status':'running'}]}
        result['refreshes']=[dict(id=str(run['_id']),**{key:run.get(key) for key in ('started_at','completed_at','status','success','trigger')}) for run in db.refresh_runs.find(refresh_query,{'started_at':1,'completed_at':1,'status':1,'success':1,'trigger':1}).sort('started_at',1).limit(500)]
        result.update(kind=kind,interval=interval,settings=settings(db),warnings=[{k:v for k,v in item.items() if k!='_id'} for item in db.performance_warnings.find()],retention_days=RETENTION_DAYS,p95_estimated=True)
        health=list(db.performance_health.find({'at':{'$gte':instant-timedelta(minutes=5)}}))
        result['collection_health']={'dropped':sum(x.get('dropped',0) for x in health),'failed':sum(x.get('failed',0) for x in health)}
        return jsonify(result)

    @app.get('/api/admin/performance/users')
    @require_user(admin=True)
    def performance_users():
        import re
        try:
            if set(request.args)-{'from','to','email'} or any(len(request.args.getlist(k))!=1 for k in request.args):raise ValueError()
            instant=now();start=datetime.fromisoformat(request.args.get('from',(instant-timedelta(hours=6)).isoformat()));end=datetime.fromisoformat(request.args.get('to',instant.isoformat()))
            text=request.args.get('email','').strip()
            if not start.tzinfo or not end.tzinfo or not start<end or end-start>timedelta(days=7) or len(text)>254:raise ValueError()
        except ValueError:return jsonify(error='Choose a valid range up to 7 days and email search'),400
        db=db_getter();match={'kind':'server_api','minute':{'$gte':start,'$lt':end}}
        if text:
            users=list(db.users.find({'email':{'$regex':re.escape(text),'$options':'i'}},{'email':1}).sort('email',1).limit(20));ids=[u['_id'] for u in users];match['owner']={'$in':ids}
            counts={row['_id']:row['count'] for row in db.performance_user_minutes.aggregate([{'$match':match},{'$group':{'_id':'$owner','count':{'$sum':'$count'}}}])}
        else:
            ranked=list(db.performance_user_minutes.aggregate([{'$match':match},{'$group':{'_id':'$owner','count':{'$sum':'$count'}}},{'$lookup':{'from':'users','localField':'_id','foreignField':'_id','as':'user'}},{'$unwind':'$user'},{'$sort':{'count':-1,'_id':1}},{'$limit':10}]))
            users=[{'_id':row['_id'],'email':row['user']['email']} for row in ranked];counts={row['_id']:row['count'] for row in ranked}
        return jsonify(items=[{'id':u['_id'],'email':u['email'],'requests':counts.get(u['_id'],0)} for u in users],ranking='Server API requests in the selected period')

    @app.put('/api/admin/performance/settings')
    @require_user(admin=True)
    def update_performance_settings():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!=set(DEFAULTS) or type(body.get('enabled')) is not bool or type(body.get('min_requests')) is not int or not 5<=body['min_requests']<=10000:return jsonify(error='Provide warning thresholds and a minimum sample count'),400
        for field,low,high in [('page_avg_ms',100,120000),('api_p95_ms',100,120000),('error_percent',.1,100)]:
            if type(body[field]) not in (int,float) or not math.isfinite(body[field]) or not low<=body[field]<=high:return jsonify(error='Warning thresholds are out of range'),400
        db=db_getter();db.settings.update_one({'_id':'performance'},{'$set':body},upsert=True)
        db.audit.insert_one({'at':now(),'actor':g.user['_id'],'action':'performance_settings','target':'performance','changes':body})
        return jsonify(settings=body)
