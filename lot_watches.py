"""Individual vehicle watches, based only on published inventory observations."""
import hashlib
from flask import g, jsonify, render_template, request
from accounts import now, owner
from refresh_service import mutex

DEFAULTS = dict(enabled=True, status=True, availability=True, price=True, push=False)
FIELDS = ('title_group','vehicle_type','year','make','model','city','state','auction','thumbnail_url','listing_url','gallery_url','odometer','odometer_brand','country','damage','secondary_damage','run_status','condition_type','current_bid','estimated_value','price','currency')

def state(lot):
    if lot is None:return {'listed':False}
    return dict(listed=True, **{k:lot.get(k) for k in ('sale_status','run_status','condition_type','price','currency')})

def changes(before,after):
    events=[]
    if before.get('listed')!=after.get('listed'):
        events.append(('status','Vehicle is listed again' if after.get('listed') else 'Vehicle is no longer in the inventory'))
    if not before.get('listed') or not after.get('listed'):return events
    for field,label in [('sale_status','Sale status'),('run_status','Run status'),('condition_type','Condition')]:
        if before.get(field)!=after.get(field):events.append(('status',f"{label}: {before.get(field) or 'Unknown'} → {after.get(field) or 'Unknown'}"))
    old,new=before.get('price') or 0,after.get('price') or 0
    if old<=0<new:events.append(('availability',f"Buy It Now available: {new:,.0f} {after.get('currency') or ''}".strip()))
    elif old>0 and new<=0:events.append(('availability','Buy It Now is no longer available'))
    elif old>0 and new>0 and (old!=new or before.get('currency')!=after.get('currency')):
        events.append(('price',f"Buy It Now: {old:,.0f} {before.get('currency') or ''} → {new:,.0f} {after.get('currency') or ''}".strip()))
    return events

def public(item):
    return {**{k:v for k,v in item.items() if k not in ('_id','owner')},'id':item['_id']}

def evaluate(lots,db,batch_id):
    from notifications import key, preferences, insert_unique
    for candidate in db.lot_watches.find({'owner':{'$not':{'$regex':'^guest:'}}}):
        with mutex(db,'lot-watch:'+candidate['_id'],seconds=300) as token:
            if not token:raise RuntimeError('Vehicle watch is busy; retry evaluation')
            watch=db.lot_watches.find_one({'_id':candidate['_id']})
            if not watch or watch.get('batch_id')==batch_id:continue
            lot=lots.find_one({'_id':watch['lot_id']});current=state(lot)
            observed_changes=changes(watch['state'],current)
            checked_at=now()
            selected=[text for kind,text in observed_changes if watch['options'].get(kind)]
            prefs=preferences(db,watch['owner'])
            if selected and watch['options']['enabled'] and db.users.find_one({'_id':watch['owner'],'active':True}):
                event=key(watch['_id'],batch_id,'event');push_id=key(event,'watch','push')
                vehicle={k:(lot or watch.get('vehicle',{})).get(k) for k in FIELDS}
                reason='; '.join(selected)
                shared=dict(owner=watch['owner'],watch_id=watch['_id'],lot_id=watch['lot_id'],kind='lot_watch',reason=reason,trigger_types=[k for k,t in observed_changes if watch['options'].get(k)])
                if prefs.get('in_app',True):
                    insert_unique(db.alerts,dict(_id=event,**shared,**{k:v for k,v in vehicle.items() if k not in ('price','currency')},price=current.get('price'),currency=current.get('currency'),vehicle=' '.join(str(vehicle.get(k) or '') for k in ('year','make','model')).strip() or 'Vehicle',search_name='Watchlist',batch_id=batch_id,push_delivery_id=push_id,matched_at=now(),read_at=None))
                if watch['options']['push'] and prefs.get('push_enabled'):
                    insert_unique(db.deliveries,dict(_id=push_id,**shared,status='queued',attempts=0,created_at=now(),topic_version=prefs.get('topic_version',0)))
            update=dict(state=current,last_checked_at=checked_at,batch_id=batch_id)
            if observed_changes:
                update['last_change']={'observed_at':checked_at,'before':watch['state'],'after':current}
            if lot:update['vehicle']={k:lot.get(k) for k in FIELDS}
            db.lot_watches.update_one({'_id':watch['_id']},{'$set':update})

def register(app,db_getter,lots_getter):
    @app.get('/watchlist')
    def watchlist_page():return render_template('watchlist.html')

    @app.get('/api/watchlist')
    def list_watches():
        from notifications import public_preferences
        db=db_getter()
        items=list(db.lot_watches.find({'owner':owner()}).sort('created_at',-1))
        current={lot['_id']:lot for lot in lots_getter().find({'_id':{'$in':[x['lot_id'] for x in items]}},{field:1 for field in (*FIELDS,'sale_status')})} if items else {}
        for item in items:
            lot=current.get(item['lot_id'])
            if lot:item['vehicle']={**item.get('vehicle',{}),**{k:lot.get(k) for k in FIELDS}}
            item['current']=state(lot)
        return jsonify(items=[public(x) for x in items],daily_all=bool((db.daily_auction_settings.find_one({'_id':owner()}) or {}).get('watch_all')),notifications=public_preferences(db,owner()) if g.user else {'in_app':False,'push_enabled':False})

    @app.delete('/api/watchlist')
    def delete_watches():
        from contextlib import ExitStack
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'ids'} or not isinstance(body['ids'],list) or not 1<=len(body['ids'])<=200 or any(not isinstance(value,str) or not 1<=len(value)<=128 for value in body['ids']):return jsonify(error='Select between 1 and 200 watches per request'),400
        ids=sorted(set(body['ids']));db=db_getter();query={'_id':{'$in':ids},'owner':owner()}
        if db.lot_watches.count_documents(query)!=len(ids):return jsonify(error='One or more watches were not found'),404
        with ExitStack() as locks:
            for identifier in ids:
                if not locks.enter_context(mutex(db,'lot-watch:'+identifier,seconds=300)):return jsonify(error='A watched vehicle is being checked. Try again shortly.'),409
            result=db.lot_watches.delete_many(query)
            db.deliveries.update_many({'owner':owner(),'watch_id':{'$in':ids},'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})
        return jsonify(deleted=result.deleted_count)

    @app.patch('/api/watchlist/alerts')
    def disable_watch_alerts():
        from contextlib import ExitStack
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'ids'} or not isinstance(body['ids'],list) or not 1<=len(body['ids'])<=200 or any(not isinstance(value,str) or not 1<=len(value)<=128 for value in body['ids']):return jsonify(error='Select between 1 and 200 watches per request'),400
        ids=sorted(set(body['ids']));db=db_getter();query={'_id':{'$in':ids},'owner':owner()}
        if db.lot_watches.count_documents(query)!=len(ids):return jsonify(error='One or more watches were not found'),404
        with ExitStack() as locks:
            for identifier in ids:
                if not locks.enter_context(mutex(db,'lot-watch:'+identifier,seconds=300)):return jsonify(error='A watched vehicle is being checked. Try again shortly.'),409
            result=db.lot_watches.update_many(query,{'$set':{'options':{key:False for key in DEFAULTS},'daily_auction':False,'auction_muted':True}})
            db.deliveries.update_many({'owner':owner(),'watch_id':{'$in':ids},'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})
        return jsonify(updated=result.matched_count)

    @app.post('/api/watchlist')
    def add_watch():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'lot_id'} or not isinstance(body['lot_id'],str) or not 1<=len(body['lot_id'])<=80:return jsonify(error='Provide a lot number'),400
        lot=lots_getter().find_one({'_id':body['lot_id']})
        if not lot:return jsonify(error='Vehicle is no longer in the inventory'),404
        uid=owner();identifier=hashlib.sha256((uid+':'+body['lot_id']).encode()).hexdigest();db=db_getter()
        item=dict(owner=uid,lot_id=body['lot_id'],options=DEFAULTS.copy(),state=state(lot),vehicle={k:lot.get(k) for k in FIELDS},created_at=now(),last_checked_at=now())
        if not g.user:
            item['expires_at']=g.site_session['expires_at']
            db.lot_watches.create_index('expires_at',expireAfterSeconds=0)
        db.lot_watches.update_one({'_id':identifier},{'$setOnInsert':item},upsert=True)
        return jsonify(public(db.lot_watches.find_one({'_id':identifier}))),201

    @app.route('/api/watchlist/<identifier>',methods=['PATCH','DELETE'])
    def modify_watch(identifier):
        db=db_getter();query={'_id':identifier,'owner':owner()}
        with mutex(db,'lot-watch:'+identifier,seconds=300) as token:
            if not token:return jsonify(error='Vehicle is being checked. Try again shortly.'),409
            if not db.lot_watches.find_one(query):return jsonify(error='Watch not found'),404
            if request.method=='DELETE':
                db.lot_watches.delete_one(query)
            else:
                body=request.get_json(silent=True)
                if not isinstance(body,dict) or not body or set(body)-set(DEFAULTS) or any(type(v) is not bool for v in body.values()):return jsonify(error='Provide alert checkboxes'),400
                from notifications import preferences
                if body.get('push') and not g.user:return jsonify(error='Create an account to receive alerts'),400
                if body.get('push') and not preferences(db,owner()).get('push_enabled'):return jsonify(error='Enable phone push in Settings first'),400
                db.lot_watches.update_one(query,{'$set':{'options.'+k:v for k,v in body.items()}})
            db.deliveries.update_many({'watch_id':identifier,'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})
        return ('',204) if request.method=='DELETE' else jsonify(public(db.lot_watches.find_one(query)))
