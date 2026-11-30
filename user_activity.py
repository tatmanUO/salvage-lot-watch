"""Approximate foreground engagement, separate from seven-day login cookies."""
from datetime import timedelta
from ipaddress import IPv6Address, ip_address
from hmac import compare_digest
import math
import os
import re
import uuid
from flask import g,jsonify,request
from accounts import now,require_user
from pymongo import ReturnDocument


def initialize(db):
    db.settings.update_one({'_id':'user_activity_tracking'},{'$setOnInsert':{'started_at':now()}},upsert=True)
    db.user_visits.create_index([('owner',1),('started_at',-1)])
    db.user_visits.create_index([('last_active_at',-1),('_id',-1)])
    db.user_visit_ips.create_index('expires_at',expireAfterSeconds=0)
    db.user_visits.create_index([('owner',1),('last_active_at',-1)])
    db.user_activity_days.create_index([('owner',1),('day',1)],unique=True)
    db.events.create_index([('account_id',1),('at',1),('kind',1)])


def visit_address():
    key = os.getenv('LOT_GATEWAY_KEY', '')
    verified = bool(key and compare_digest(
        request.headers.get('X-Lot-Gateway-Key', '').encode(), key.encode()))
    address = request.headers.get('X-Lot-Client-IP') if verified else request.remote_addr
    try:
        parsed = ip_address(address)
    except ValueError:
        return None
    if isinstance(parsed, IPv6Address) and parsed.ipv4_mapped:
        parsed = parsed.ipv4_mapped
    return {'ip': str(parsed), 'ip_source': 'Gateway' if verified else 'Direct peer'}


def heartbeat(db,session,uid,seconds,instant=None,address=None):
    instant=instant or now()
    for _ in range(3):
        current=db.sessions.find_one({'_id':session['_id'],'uid':uid,'expires_at':{'$gt':instant}})
        if not current:return
        previous=current.get('usage_at');gap=(instant-previous).total_seconds() if previous else None
        if gap is not None and gap<5:return
        fresh=gap is None or gap>=1800 or not current.get('usage_visit')
        visit=uuid.uuid4().hex if fresh else current['usage_visit']
        claim=db.sessions.update_one({'_id':session['_id'],'uid':uid,'usage_at':previous},{'$set':{'usage_at':instant,'usage_visit':visit}})
        if not claim.modified_count:continue
        elapsed=round(min(seconds,gap,45),3) if not fresh and gap<=90 else 0
        db.user_visits.update_one({'_id':visit},{'$setOnInsert':{'owner':uid,'started_at':instant},'$set':{'last_active_at':instant},'$inc':{'active_seconds':elapsed}},upsert=True)
        if address:
            db.user_visit_ips.update_one({'_id':visit}, {
                '$setOnInsert': {'owner':uid},
                '$set': {**address, 'expires_at':instant+timedelta(days=90)},
            }, upsert=True)
        db.user_activity_days.update_one({'owner':uid,'day':instant.date().isoformat()},{'$inc':{'active_seconds':elapsed,'visits':int(fresh)},'$set':{'last_active_at':instant}},upsert=True)
        return


def metrics(db,saved,uids,days=30,instant=None):
    instant=instant or now();start=(instant-timedelta(days=days-1)).replace(hour=0,minute=0,second=0,microsecond=0)
    result={uid:dict(active_seconds=0,visits=0,average_visit_seconds=None,active_days=0,searches=0,detail_views=0,watched_vehicles=0,saved_searches=0,unread_alerts=0,login_sessions=0,last_active_at=None,recently_active=False) for uid in uids}
    if not uids:return result
    for row in db.user_activity_days.aggregate([{'$match':{'owner':{'$in':uids},'day':{'$gte':start.date().isoformat()}}},{'$group':{'_id':'$owner','seconds':{'$sum':'$active_seconds'},'visits':{'$sum':'$visits'},'days':{'$sum':{'$cond':[{'$gt':['$active_seconds',0]},1,0]}}}}]):
        result[row['_id']].update(active_seconds=round(row['seconds']),visits=row['visits'],active_days=row['days'])
    for row in db.user_visits.aggregate([{'$match':{'owner':{'$in':uids}}},{'$group':{'_id':'$owner','last':{'$max':'$last_active_at'}}}]):
        result[row['_id']].update(last_active_at=row['last'],recently_active=bool(row['last'] and instant-row['last']<=timedelta(seconds=90)))
    for row in db.user_visits.aggregate([{'$match':{'owner':{'$in':uids},'started_at':{'$gte':start}}},{'$group':{'_id':'$owner','average':{'$avg':'$active_seconds'}}}]):result[row['_id']]['average_visit_seconds']=round(row['average'])
    for row in db.events.aggregate([{'$match':{'account_id':{'$in':uids},'at':{'$gte':start},'kind':{'$in':['search','detail']}}},{'$group':{'_id':{'owner':'$account_id','kind':'$kind'},'count':{'$sum':1}}}]):result[row['_id']['owner']]['searches' if row['_id']['kind']=='search' else 'detail_views']=row['count']
    for collection,field,query,owner_key in [(db.lot_watches,'watched_vehicles',{},'owner'),(saved,'saved_searches',{},'owner'),(db.alerts,'unread_alerts',{'read_at':None,'deleted_at':None},'owner'),(db.sessions,'login_sessions',{'expires_at':{'$gt':instant}},'uid')]:
        for row in collection.aggregate([{'$match':{owner_key:{'$in':uids},**query}},{'$group':{'_id':'$'+owner_key,'count':{'$sum':1}}}]):result[row['_id']][field]=row['count']
    return result


def register(app,db_getter,saved_getter):
    @app.post('/api/activity/heartbeat')
    @require_user()
    def activity_heartbeat():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'active_seconds'} or type(body['active_seconds']) not in (int,float) or not 0<=body['active_seconds']<=45 or not math.isfinite(body['active_seconds']):return jsonify(error='Provide 0–45 active seconds'),400
        heartbeat(db_getter(),g.site_session,g.user['_id'],body['active_seconds'],address=visit_address())
        return '',204

    @app.get('/api/admin/activity')
    @require_user(admin=True)
    def recent_activity():
        try:
            if set(request.args)-{'days','page','email'} or any(len(request.args.getlist(key)) != 1 for key in request.args):
                raise ValueError
            days = int(request.args.get('days','7'))
            page = int(request.args.get('page','1'))
            email = request.args.get('email','').strip()
            if days not in (1,7,30,90) or not 1 <= page <= 1000 or len(email) > 254:
                raise ValueError
        except ValueError:
            return jsonify(error='Invalid activity filters.'),400
        db = db_getter()
        instant = now()
        query = {'last_active_at': {'$gte':instant-timedelta(days=days)}}
        if email:
            query['owner'] = {'$in': db.users.distinct('_id', {'email': {'$regex':re.escape(email.casefold())}})}
        rows = list(db.user_visits.find(query).sort([('last_active_at',-1),('_id',-1)]).skip((page-1)*50).limit(51))
        visits = rows[:50]
        users = {row['_id']:row['email'] for row in db.users.find({'_id':{'$in':list({v['owner'] for v in visits})}},{'email':1})}
        addresses = {row['_id']:row for row in db.user_visit_ips.find({
            '_id':{'$in':[v['_id'] for v in visits]},'expires_at':{'$gt':instant},
        }, {'ip':1,'ip_source':1})}
        return jsonify(page=page,has_next=len(rows)>50 and page<1000,visits=[{
            'email':users.get(v['owner']), 'started_at':v['started_at'],
            'last_active_at':v['last_active_at'], 'active_seconds':round(v.get('active_seconds',0)),
            'elapsed_seconds':round((v['last_active_at']-v['started_at']).total_seconds()),
            'ip':addresses.get(v['_id'],{}).get('ip'), 'ip_source':addresses.get(v['_id'],{}).get('ip_source'),
            'recent':instant-v['last_active_at']<=timedelta(seconds=90),
        } for v in visits])

    @app.get('/api/admin/users/<user_id>/activity')
    @require_user(admin=True)
    def user_activity(user_id):
        from accounts import public_user
        db=db_getter();user=db.users.find_one({'_id':user_id})
        if not user:return jsonify(error='Account not found'),404
        try:
            days=int(request.args.get('days','30'))
            if set(request.args)-{'days'} or len(request.args.getlist('days'))>1 or days not in (7,30,90):raise ValueError()
        except ValueError:return jsonify(error='Choose 7, 30 or 90 days'),400
        start=(now()-timedelta(days=days-1)).replace(hour=0,minute=0,second=0,microsecond=0)
        visits=[{k:row.get(k) for k in ('started_at','last_active_at','active_seconds')} for row in db.user_visits.find({'owner':user_id,'started_at':{'$gte':start}}).sort('started_at',-1).limit(30)]
        daily=[{k:row.get(k) for k in ('day','active_seconds','visits')} for row in db.user_activity_days.find({'owner':user_id,'day':{'$gte':start.date().isoformat()}}).sort('day',1)]
        tracking=db.settings.find_one({'_id':'user_activity_tracking'}) or {}
        return jsonify(user=public_user(user),metrics=metrics(db,saved_getter(),[user_id],days)[user_id],visits=visits,daily=daily,days=days,tracking_started_at=tracking.get('started_at'))
