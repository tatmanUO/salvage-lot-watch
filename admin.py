from datetime import datetime, time, timedelta, timezone
from flask import g, jsonify, render_template, request
from accounts import now, public_user, require_user, credentials, initialize, password_value, replace_password
import re
import uuid
from pymongo.errors import DuplicateKeyError
from werkzeug.security import generate_password_hash
from refresh_service import settings, validate_settings, set_key, key_configured, queue_refresh, control, mutex, MIN_INTERVAL, next_time


def register(app,db_getter,lots_getter,saved_getter):
    def audit(action,target,changes):
        result=db_getter().audit.insert_one({'at':now(),'actor':g.user['_id'],'action':action,'target':target,'changes':changes})
        from site_events import record
        record(db_getter(),'account_change' if action in ('account_update','account_create','account_delete','account_password_reset') else 'settings_change',
               'Administrator changed accounts' if action in ('account_update','account_create','account_delete','account_password_reset') else 'Site settings updated',
               {'account_create':'An administrator created a user account. Review Users.','account_delete':'An administrator deleted a user account.','account_update':'An account role or active status changed. Review Users.', 'feed_key_replaced':'The inventory feed key was replaced. Secret values are never included.', 'manual_refresh':'An administrator requested an inventory refresh.', 'refresh_settings':'The inventory refresh schedule changed.', 'distance_table_interval':'The yard-distance rebuild interval changed.', 'distance_table_rebuild':'A yard-distance table rebuild was requested.'}.get(action,'An administrative setting changed. Review the admin panel.'),source_id=str(result.inserted_id))

    @app.get('/admin')
    @require_user(admin=True)
    def panel(): return render_template('admin.html')

    @app.get('/api/admin/overview')
    @require_user(admin=True)
    def overview():
        try:
            start=datetime.fromisoformat(request.args.get('from', (now()-timedelta(days=7)).date().isoformat())).replace(tzinfo=timezone.utc)
            end=datetime.fromisoformat(request.args.get('to',now().date().isoformat())).replace(tzinfo=timezone.utc)+timedelta(days=1)
            if start>=end or end-start>timedelta(days=367): raise ValueError()
        except ValueError: return jsonify(error='Choose a valid date range of at most 366 days'),400
        db=db_getter();lots=lots_getter()
        metrics={item['_id']:item['count'] for item in db.events.aggregate([{'$match':{'at':{'$gte':start,'$lt':end}}},{'$group':{'_id':'$kind','count':{'$sum':1}}}])}
        metrics['active_accounts']=len(db.events.distinct('account_id',{'kind':'active','at':{'$gte':start,'$lt':end}}))
        meta=lots.database.inventory_metadata.find_one({'_id':lots.name},{'_id':0}) or {}
        outcome=request.args.get('outcome','all')
        if outcome not in ('all','non_passing') or len(request.args.getlist('outcome'))>1:return jsonify(error='Choose all or non-passing outcomes'),400
        run_query={} if outcome=='all' else {'$or':[{'status':{'$exists':True,'$ne':'passed'}},{'status':{'$exists':False},'success':{'$ne':True}}]}
        runs=list(db.refresh_runs.find(run_query, {'_id':0,'job_id':1,'attempt':1,'trigger':1,'status':1,'started_at':1,'completed_at':1,'success':1,'error_code':1,'fault_details':1,'retry_at':1,'retry_run_id':1,'report.rows_read':1,'report.rows_skipped':1,'report.inserted':1,'report.modified':1,'report.removed':1,'report.total':1}).sort([('started_at',-1),('_id',-1)]).limit(50))
        status=control(db);status.pop('running_token',None);status.pop('running_run_id',None);status.pop('_id',None)
        return jsonify(inventory_count=lots.count_documents({}),snapshot=meta,control=status,runs=runs,metrics=metrics,unclaimed_searches=saved_getter().count_documents({'owner':{'$exists':False}}))

    @app.get('/api/admin/users')
    @require_user(admin=True)
    def users():
        if set(request.args)-{'email','page'} or any(len(request.args.getlist(k))!=1 for k in request.args):return jsonify(error='Invalid user search'),400
        email=request.args.get('email','').strip()
        try:
            page=int(request.args.get('page','1'))
            if not 1<=page<=100000 or len(email)>254 or any(ord(c)<32 for c in email):raise ValueError()
        except ValueError:return jsonify(error='Provide a valid email search and page'),400
        query={'email':{'$regex':re.escape(email),'$options':'i'}} if email else {}
        users=db_getter().users
        items=[public_user(u) for u in users.find(query).sort([('created_at',-1),('_id',1)]).skip((page-1)*50).limit(50)]
        from user_activity import metrics
        usage=metrics(db_getter(),saved_getter(),[item['_id'] for item in items])
        for item in items:item['metrics']=usage[item['_id']]
        return jsonify(items=items,total=users.count_documents(query),page=page,page_size=50)

    @app.post('/api/admin/users')
    @require_user(admin=True)
    def create_user():
        body=request.get_json(silent=True)
        try:
            if not isinstance(body,dict) or set(body)-{'email','password','role','active'}:raise ValueError('Provide email, password, role and active status')
            email,password=credentials({k:body.get(k) for k in ('email','password')})
            role=body.get('role','user');active=body.get('active',True)
            if role not in ('user','admin') or type(active) is not bool:raise ValueError('Provide a valid role and active status')
        except ValueError as exc:return jsonify(error=str(exc)),400
        db=db_getter();initialize(db)
        user={'_id':uuid.uuid4().hex,'email':email,'password_hash':generate_password_hash(password,method='scrypt'),'role':role,'active':active,'created_at':now(),'last_activity':None,'preferences':{}}
        try:db.users.insert_one(user)
        except DuplicateKeyError:return jsonify(error='An account already exists for that email.'),409
        audit('account_create',user['_id'],{'role':role,'active':active})
        return jsonify(user=public_user(user)),201

    @app.put('/api/admin/users/<user_id>/password')
    @require_user(admin=True)
    def reset_user_password(user_id):
        body=request.get_json(silent=True)
        try:
            if not isinstance(body,dict) or set(body)!={'password'}:raise ValueError('Provide a new password')
            password_value(body['password'])
        except ValueError as exc:return jsonify(error=str(exc)),400
        db=db_getter();user=db.users.find_one({'_id':user_id})
        if not user:return jsonify(error='Account not found'),404
        try:replace_password(db,user,body['password'],g.site_session['_id'] if user_id==g.user['_id'] else None)
        except ValueError as exc:return jsonify(error=str(exc)),409
        audit('account_password_reset',user_id,{'other_sessions_revoked':True})
        return jsonify(changed=True)

    @app.delete('/api/admin/users/<user_id>')
    @require_user(admin=True)
    def delete_user(user_id):
        db=db_getter()
        with mutex(db,'admin-role-changes') as token:
            if not token:return jsonify(error='User controls busy; retry'),409
            user=db.users.find_one({'_id':user_id})
            if not user:return jsonify(error='Account not found'),404
            if user['active'] and user['role']=='admin' and db.users.count_documents({'active':True,'role':'admin'})<=1:return jsonify(error='The last active administrator cannot be deleted'),409
            if user_id==g.user['_id']:return jsonify(error='You cannot delete your own account from Admin'),409
            db.users.update_one({'_id':user_id},{'$set':{'active':False}})
            db.sessions.delete_many({'uid':user_id})
            saved=saved_getter();search_ids=[x['_id'] for x in saved.find({'owner':user_id},{'_id':1})]
            db.watch_matches.delete_many({'search_id':{'$in':search_ids}})
            saved.delete_many({'owner':user_id})
            for name in ('lot_watches','alerts','alert_popup_batches','deliveries','daily_auction_runs','user_visits','user_visit_ips','user_activity_days','performance_user_minutes','vehicle_notes','auction_reminder_events','auction_reminder_batches'):db[name].delete_many({'owner':user_id})
            db.notifications.delete_one({'_id':user_id})
            db.daily_auction_settings.delete_one({'_id':user_id})
            db.users.delete_one({'_id':user_id})
            audit('account_delete',user_id,{'deleted':True})
        return '',204

    @app.patch('/api/admin/users/<user_id>')
    @require_user(admin=True)
    def update_user(user_id):
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or not body or set(body)-{'role','active'} or ('role' in body and body['role'] not in ('admin','user')) or ('active' in body and type(body['active']) is not bool): return jsonify(error='Provide a valid role or active status'),400
        db=db_getter()
        with mutex(db,'admin-role-changes') as token:
            if not token: return jsonify(error='User controls busy; retry'),409
            old=db.users.find_one({'_id':user_id})
            if not old:return jsonify(error='Account not found'),404
            new={**old,**body}
            if old['active'] and old['role']=='admin' and (not new['active'] or new['role']!='admin') and db.users.count_documents({'active':True,'role':'admin'})<=1: return jsonify(error='The last active administrator cannot be removed or deactivated'),409
            db.users.update_one({'_id':user_id},{'$set':body})
            audit('account_update',user_id,body)
        return jsonify(user=public_user(new))

    @app.get('/api/admin/settings')
    @require_user(admin=True)
    def get_settings(): return jsonify(refresh=settings(db_getter()),key_configured=key_configured(db_getter()),minimum_interval=MIN_INTERVAL)

    @app.put('/api/admin/settings')
    @require_user(admin=True)
    def put_settings():
        try: value=validate_settings(request.get_json(silent=True))
        except ValueError as exc:return jsonify(error=str(exc)),400
        db=db_getter()
        with mutex(db,'refresh-queue') as token:
            if not token:return jsonify(error='Refresh settings busy; retry'),409
            db.settings.replace_one({'_id':'refresh'},{'_id':'refresh',**value},upsert=True)
            current=control(db);earliest=max(now(),current.get('last_completed') or now())
            db.refresh_control.update_one({'_id':'inventory'},{'$set':{'next_run':next_time(value,earliest) if value['enabled'] else None}},upsert=True)
            audit('refresh_settings','refresh',value)
        return jsonify(refresh=value)

    @app.put('/api/admin/feed-key')
    @require_user(admin=True)
    def feed_key():
        body=request.get_json(silent=True)
        try:
            if not isinstance(body,dict) or set(body)!={'api_key'}:raise ValueError('Provide api_key')
            set_key(db_getter(),body['api_key'])
        except ValueError as exc:return jsonify(error=str(exc)),400
        audit('feed_key_replaced','feed_secret',{'configured':True})
        return jsonify(key_configured=True)

    @app.post('/api/admin/refresh')
    @require_user(admin=True)
    def manual():
        try: job=queue_refresh(db_getter())
        except ValueError as exc:return jsonify(error=str(exc)),409
        audit('manual_refresh','refresh',{'queued':True})
        return jsonify(queued=job),202

    @app.get('/api/admin/notification-settings')
    @require_user(admin=True)
    def get_site_notifications():
        from site_events import CATEGORIES, initialize_preferences
        value=initialize_preferences(db_getter(),g.user['_id'])
        return jsonify(in_app=value['site_in_app'],push=value['site_push'],categories=value['site_categories'],available_categories=CATEGORIES,phone_configured=bool(value.get('push_enabled')))

    @app.put('/api/admin/notification-settings')
    @require_user(admin=True)
    def put_site_notifications():
        from site_events import CATEGORIES, initialize_preferences
        from notifications import rotate
        body=request.get_json(silent=True)
        if (not isinstance(body,dict) or set(body)!={'in_app','push','categories'}
            or type(body['in_app']) is not bool or type(body['push']) is not bool
            or not isinstance(body['categories'],list) or len(body['categories'])>len(CATEGORIES)
            or any(not isinstance(v,str) or v not in CATEGORIES for v in body['categories'])):
            return jsonify(error='Choose valid notification channels and categories'),400
        db=db_getter();uid=g.user['_id'];old=initialize_preferences(db,uid)
        update={'site_in_app':body['in_app'],'site_push':body['push'],'site_categories':list(dict.fromkeys(body['categories']))}
        if body['in_app']!=old['site_in_app']:update['site_in_app_since']=now()
        if body['push']!=old['site_push']:update['site_push_since']=now()
        if set(body['categories'])-set(old['site_categories']):
            update['site_in_app_since']=update['site_push_since']=now()
        if body['push']:
            if not old.get('topic_cipher'):rotate(db,uid)
            update['push_enabled']=True
        db.notifications.update_one({'_id':uid},{'$set':update},upsert=True)
        # Turning off this category/channel cancels only site deliveries.
        db.deliveries.update_many({'owner':uid,'kind':'site','status':{'$in':['queued','failed']},
            **({'site_event_kind':{'$nin':body['categories']}} if body['push'] else {})},
            {'$set':{'status':'cancelled'}})
        return jsonify(saved=True,in_app=body['in_app'],push=body['push'],categories=update['site_categories'])

    @app.get('/api/admin/distance-settings')
    @require_user(admin=True)
    def get_distance_settings():
        from geo import distance_settings
        db=db_getter();config=distance_settings(db);status=db.distance_control.find_one({'_id':'table'},{'_id':0}) or {}
        return jsonify(refresh_days=config['refresh_days'],rows=db.yard_distances.count_documents({}),status=status)

    @app.put('/api/admin/distance-settings')
    @require_user(admin=True)
    def put_distance_settings():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'refresh_days'} or type(body['refresh_days']) is not int or not 1<=body['refresh_days']<=3650:return jsonify(error='Choose a refresh interval of 1–3650 days'),400
        db=db_getter();db.settings.update_one({'_id':'distances'},{'$set':body},upsert=True)
        current=db.distance_control.find_one({'_id':'table'}) or {}
        db.distance_control.update_one({'_id':'table'},{'$set':{'next_run':(current.get('last_completed') or now())+timedelta(days=body['refresh_days'])}},upsert=True)
        audit('distance_table_interval','distances',body)
        return jsonify(refresh_days=body['refresh_days'])

    @app.post('/api/admin/distance-table/rebuild')
    @require_user(admin=True)
    def rebuild_distances():
        db_getter().distance_control.update_one({'_id':'table'},{'$set':{'requested':True}},upsert=True)
        audit('distance_table_rebuild','distances',{'requested':True})
        return jsonify(queued=True),202

    @app.post('/api/admin/claim-local-searches')
    @require_user(admin=True)
    def claim():
        result=saved_getter().update_many({'owner':{'$exists':False}},{'$set':{'owner':g.user['_id']}})
        audit('claim_local_searches',g.user['_id'],{'count':result.modified_count})
        return jsonify(claimed=result.modified_count)

