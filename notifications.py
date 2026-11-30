"""Account-only watches, durable baselines, unique deliveries, fixed-host phone push."""
from datetime import timedelta
import hashlib
import json
import secrets
import uuid
import urllib.request
from flask import g, jsonify, render_template, request
from pymongo import ReplaceOne, ReturnDocument
from pymongo.errors import DuplicateKeyError
from accounts import now, owner, require_user, preference_values
from geo import iter_matches, LocationError
from refresh_service import cipher, mutex
import pushover

PUSH_MESSAGE='New match on Salvage Lot Watch. Open the app to view it.'
SITE_PUSH_MESSAGE='Site update on Salvage Lot Watch. Open the app to view it.'

def key(search_id,lot_id,channel):return hashlib.sha256(f'{search_id}:{lot_id}:{channel}'.encode()).hexdigest()
def preferences(db,uid):
    return db.notifications.find_one({'_id':uid}) or {'_id':uid,'in_app':True,'push_enabled':False,'topic_version':0}

def public_preferences(db,uid):
    value=preferences(db,uid)
    provider=value.get('push_provider','ntfy')
    topic=cipher().decrypt(value['topic_cipher'].encode()).decode() if provider=='ntfy' and value.get('push_enabled') and value.get('topic_cipher') else None
    return {'in_app':value.get('in_app',True),'push_enabled':value.get('push_enabled',False),'topic':topic,
            'push_provider':provider,'pushover_user_saved':bool(value.get('pushover_user_cipher')),
            'pushover_token_saved':bool(value.get('pushover_token_cipher'))}

def rotate(db,uid):
    topic='slw-'+secrets.token_urlsafe(36)
    db.notifications.update_one({'_id':uid},{'$set':{'topic_cipher':cipher().encrypt(topic.encode()).decode(),'push_enabled':True},'$inc':{'topic_version':1}},upsert=True)
    db.deliveries.update_many({'owner':uid,'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})

def match_identity(criteria,lot):
    identifier=lot['_id']+(':archive:'+str(lot.get('archive_event_id','legacy')) if criteria.get('inventory')=='archived' else '')
    if criteria.get('bin_price_changed')=='true':
        return identifier+':'+str(lot.get('bin_price_event_id') or lot.get('bin_price_changed_at') or 'legacy')
    return identifier

def baseline(lots,db,saved,item,criteria,enabled,push):
    """Compute baseline now, but never send or enqueue notifications here."""
    with mutex(db,'watch:'+item['_id'],seconds=300) as token:
        if not token:raise ValueError('This search is being evaluated. Retry shortly.')
        version=uuid.uuid4().hex
        if enabled:
            batch=[]
            try:
                for lot in iter_matches(lots,db,criteria):
                    batch.append(ReplaceOne({'_id':key(item['_id'],match_identity(criteria,lot),version)}, {'_id':key(item['_id'],match_identity(criteria,lot),version),'search_id':item['_id'],'version':version,'lot_id':lot['_id'],'match_id':match_identity(criteria,lot)},upsert=True))
                    if len(batch)==1000:db.watch_matches.bulk_write(batch);batch=[]
                if batch:db.watch_matches.bulk_write(batch)
            except Exception:
                db.watch_matches.delete_many({'search_id':item['_id'],'version':version});raise
        count=db.watch_matches.count_documents({'search_id':item['_id'],'version':version}) if enabled else None
        if enabled:saved.update_one({'_id':item['_id'],'owner':item['owner']},{'$set':{'last_checked_at':now(),'last_match_count':count}})
        config={'enabled':enabled,'push':push,'version':version,'baseline_at':now()}
        result=saved.update_one({'_id':item['_id'],'owner':item['owner']},{'$set':{'criteria':criteria,'alerts':config}})
        if not result.matched_count: db.watch_matches.delete_many({'search_id':item['_id'],'version':version});raise ValueError('Saved search no longer exists')
        db.deliveries.update_many({'search_id':item['_id'],'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})
        db.watch_matches.delete_many({'search_id':item['_id'],'version':{'$ne':version}})
        return config

def insert_unique(collection,item):
    if collection.name=='alerts':item.setdefault('received_at',now())
    try:collection.insert_one(item);return True
    except DuplicateKeyError:return False

def complete_popup_batch(db,batch_id):
    # Publish only after evaluation completes, so polling never splits a refresh.
    for uid in db.alerts.distinct('owner',{'batch_id':batch_id}):
        db.alert_popup_batches.update_one({'_id':key(batch_id,uid,'popup')},{'$setOnInsert':{
            'owner':uid,'batch_id':batch_id,'created_at':now(),'dismissed_at':None}},upsert=True)

def evaluate(lots,db,saved,batch_id=None):
    """Called by the worker after publication, never by inventory import or HTTP."""
    batch_id=batch_id or uuid.uuid4().hex
    for search in saved.find({'alerts.enabled':True}):
        uid=search.get('owner')
        if not uid or uid.startswith('guest:') or not db.users.find_one({'_id':uid,'active':True}):continue
        with mutex(db,'watch:'+search['_id'],seconds=300) as token:
            if not token:continue
            version=search['alerts']['version'];prefs=preferences(db,uid)
            seen=set(x.get('match_id',x['lot_id']) for x in db.watch_matches.find({'search_id':search['_id'],'version':version},{'lot_id':1,'match_id':1}))
            count=0
            for lot in iter_matches(lots,db,search['criteria']):
                count+=1
                lot_id=lot['_id'];match_id=match_identity(search['criteria'],lot)
                if match_id in seen:continue
                match_time=now()
                if prefs.get('in_app',True):
                    insert_unique(db.alerts,{'_id':key(search['_id'],match_id,'in_app'),'owner':uid,'search_id':search['_id'],'lot_id':lot_id,
                        'reason':('Qualifying Buy It Now price reduction matched your filters' if search['criteria'].get('bin_price_changed')=='true' else 'Vehicle entered the saved search results since its alert baseline'),'batch_id':batch_id,**{field:lot.get(field) for field in ('year','make','model','city','state','price','currency','bin_price_before','bin_price_change_amount','bin_price_change_percent')},
                        'vehicle':' '.join(str(lot.get(k) or '') for k in ('year','make','model')).strip() or 'Vehicle',
                        'push_delivery_id':key(search['_id'],match_id,'push'),'yard':lot.get('auction'),'search_name':search['name'],'matched_at':match_time,'read_at':None})
                if prefs.get('push_enabled') and search['alerts'].get('push'):
                    insert_unique(db.deliveries,{'_id':key(search['_id'],match_id,'push'),'owner':uid,'search_id':search['_id'],'lot_id':lot_id,'kind':'match','search_name':search['name'],'reason':('Qualifying Buy It Now price reduction matched your filters' if search['criteria'].get('bin_price_changed')=='true' else 'Vehicle entered the saved search results since its alert baseline'),
                        'status':'queued','attempts':0,'created_at':match_time,'topic_version':prefs.get('topic_version',0)})
                insert_unique(db.watch_matches,{'_id':key(search['_id'],match_id,version),'search_id':search['_id'],'version':version,'lot_id':lot_id,'match_id':match_id})

            saved.update_one({'_id':search['_id'],'owner':uid},{'$set':{'last_checked_at':now(),'last_match_count':count}})
    from lot_watches import evaluate as evaluate_lot_watches
    evaluate_lot_watches(lots,db,batch_id)
    complete_popup_batch(db,batch_id)

def send_ntfy(topic,message=PUSH_MESSAGE):
    # No redirects: a provider response cannot move delivery to another host.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self,*args,**kwargs):return None
    if not topic.startswith('slw-') or any(c not in 'abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-_' for c in topic):raise ValueError('Invalid topic')
    request=urllib.request.Request('https://ntfy.sh/'+topic,data=message.encode(),method='POST',headers={'Content-Type':'text/plain; charset=utf-8','Title':'Salvage Lot Watch'})
    with urllib.request.build_opener(NoRedirect()).open(request,timeout=10) as response:
        if not 200<=response.status<300:raise RuntimeError('Provider rejected delivery')

def dispatch(db,saved,sender=send_ntfy):
    instant=now()
    query={'$or':[{'status':'queued'},{'status':'failed','attempts':{'$lt':3},'retry_at':{'$lte':instant}},{'status':'sending','locked_until':{'$lt':instant}}]}
    for candidate in db.deliveries.find(query).sort('created_at',1).limit(50):
        token=secrets.token_hex(16)
        job=db.deliveries.find_one_and_update({'_id':candidate['_id'],**query},{'$set':{'status':'sending','locked_until':now()+timedelta(seconds=60),'token':token},'$inc':{'attempts':1}},return_document=ReturnDocument.AFTER)
        if not job:continue
        prefs=preferences(db,job['owner'])
        search=saved.find_one({'_id':job.get('search_id'),'owner':job['owner'],'alerts.enabled':True,'alerts.push':True}) if job['kind']=='match' else True
        if job['kind']=='lot_watch':
            watch=db.lot_watches.find_one({'_id':job.get('watch_id'),'owner':job['owner'],'options.enabled':True,'options.push':True})
            search=watch and any(watch['options'].get(k) for k in job.get('trigger_types',[]))
        if job['kind'] in ('daily_auction','auction_reminder'):
            daily=db.daily_auction_settings.find_one({'_id':job['owner']}) or {}
            search=daily.get('enabled' if job['kind']=='daily_auction' else 'reminders') and daily.get('push')
            if job['kind']=='auction_reminder' and job.get('expires_at') and job['expires_at']<=now():search=False
        active=db.users.find_one({'_id':job['owner'],'active':True})
        site_allowed=job['kind']!='site' or bool(active and active.get('role')=='admin' and prefs.get('site_push') and job.get('site_event_kind') in prefs.get('site_categories',[]))
        if not active or not search or not site_allowed or not prefs.get('push_enabled') or job['topic_version']!=prefs.get('topic_version'):
            db.deliveries.update_one({'_id':job['_id'],'token':token},{'$set':{'status':'cancelled'},'$unset':{'token':''}});continue
        try:
            if prefs.get('push_provider')=='pushover':
                user=cipher().decrypt(prefs['pushover_user_cipher'].encode()).decode()
                app_token=cipher().decrypt(prefs['pushover_token_cipher'].encode()).decode()
                message=job.get('message') or {
                    'site':SITE_PUSH_MESSAGE,
                    'lot_watch':'A watched vehicle changed. Open Salvage Lot Watch to view it.',
                    'test':'This is a test notification from Salvage Lot Watch.',
                }.get(job['kind'],PUSH_MESSAGE)
                pushover.send(app_token,user,'Salvage Lot Watch',message)
            else:
                topic=cipher().decrypt(prefs['topic_cipher'].encode()).decode()
                if job['kind'] in ('daily_auction','auction_reminder'):sender(topic,job['message'])
                elif job['kind']=='site' and sender is send_ntfy:sender(topic,SITE_PUSH_MESSAGE)
                elif job['kind']=='lot_watch' and sender is send_ntfy:sender(topic,'A watched vehicle changed. Open Salvage Lot Watch to view it.')
                else:sender(topic)
            update={'status':'sent','sent_at':now(),'error_code':None,'provider':prefs.get('push_provider','ntfy')}
        except Exception as exc:
            update={'status':'failed','error_code':type(exc).__name__,'retry_at':now()+timedelta(minutes=min(30,5**(job['attempts']-1)))}
        db.deliveries.update_one({'_id':job['_id'],'token':token},{'$set':update,'$unset':{'token':''}})
        if update['status']=='failed' and job['attempts']>=3 and job['kind']!='site':
            from site_events import record
            record(db,'delivery_fault','Notification delivery fault','A phone notification could not be delivered after its retries. In-app alerts remain available.',source_id=job['_id'])

def cycle(lots,db,saved):
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    fingerprint=str(metadata.get('published_at',''))+':'+str(lots.count_documents({}))
    with mutex(db,'notification-evaluation',seconds=300) as token:
        if token:
            previous=db.notification_control.find_one({'_id':'inventory'}) or {}
            if previous.get('fingerprint')!=fingerprint:
                evaluate(lots,db,saved,batch_id=hashlib.sha256(fingerprint.encode()).hexdigest())
                db.notification_control.replace_one({'_id':'inventory'},{'_id':'inventory','fingerprint':fingerprint,'evaluated_at':now()},upsert=True)
    from daily_auctions import evaluate as evaluate_daily
    evaluate_daily(lots,db,saved)
    from auction_reminders import evaluate as evaluate_auction_reminders
    evaluate_auction_reminders(lots,db,saved)
    from performance_monitor import evaluate_warnings
    evaluate_warnings(db)
    evaluate_site_events(db)
    dispatch(db,saved)

def register(app,db_getter,lots_getter,saved_getter):
    @app.get('/settings')
    @require_user()
    def settings_page():return render_template('settings.html')

    @app.get('/alerts')
    @require_user()
    def alerts_page():return render_template('alerts.html')

    @app.get('/api/settings')
    @require_user()
    def settings_api():
        searches=[{'id':s['_id'],'name':s['name'],'alerts':s.get('alerts',{'enabled':False,'push':False})} for s in saved_getter().find({'owner':g.user['_id']})]
        return jsonify(preferences=g.user.get('preferences',{}),notifications=public_preferences(db_getter(),g.user['_id']),searches=searches)

    @app.patch('/api/settings/notifications')
    @require_user()
    def update_notifications():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or not body or set(body)-{'in_app','push_enabled'} or any(type(v) is not bool for v in body.values()):return jsonify(error='Provide boolean notification switches'),400
        db=db_getter();uid=g.user['_id']
        prefs=preferences(db,uid)
        if body.get('push_enabled') and prefs.get('push_provider','ntfy')=='ntfy' and not prefs.get('topic_cipher'):rotate(db,uid)
        db.notifications.update_one({'_id':uid},{'$set':body},upsert=True)
        if body.get('push_enabled') is False:db.deliveries.update_many({'owner':uid,'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})
        return jsonify(notifications=public_preferences(db,uid))

    @app.put('/api/settings/notifications/provider')
    @require_user()
    def change_provider():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)-{'provider','user','token'} or body.get('provider') not in ('ntfy','pushover'):
            return jsonify(error='Choose ntfy or Pushover.'),400
        db=db_getter();uid=g.user['_id'];prefs=preferences(db,uid)
        provider=body['provider']
        fields={}
        if provider=='pushover':
            for field in ('user','token'):
                supplied=body.get(field,'')
                key=f'pushover_{field}_cipher'
                if supplied:
                    if not pushover.valid_key(supplied):
                        return jsonify(error='Pushover keys must be 30 letters or digits.'),400
                    fields[key]=cipher().encrypt(supplied.encode()).decode()
                elif not prefs.get(key):
                    return jsonify(error='Enter both a Pushover user key and an application API token.'),400
        elif not prefs.get('topic_cipher'):
            fields['topic_cipher']=cipher().encrypt(('slw-'+secrets.token_urlsafe(36)).encode()).decode()
        db.notifications.update_one({'_id':uid},{
            '$set':{**fields,'push_provider':provider,'push_enabled':True},'$inc':{'topic_version':1}
        },upsert=True)
        return jsonify(notifications=public_preferences(db,uid))

    @app.post('/api/settings/notifications/rotate')
    @require_user()
    def rotate_topic():
        db=db_getter();uid=g.user['_id']
        prefs=preferences(db,uid)
        if not prefs.get('push_enabled') or prefs.get('push_provider','ntfy')!='ntfy':return jsonify(error='Enable ntfy before rotating the topic'),400
        rotate(db,uid);return jsonify(notifications=public_preferences(db,uid))

    @app.post('/api/settings/notifications/test')
    @require_user()
    def test_push():
        db=db_getter();uid=g.user['_id'];prefs=preferences(db,uid)
        if not prefs.get('push_enabled'):return jsonify(error='Enable push first'),400
        claimed=db.notifications.find_one_and_update({'_id':uid,'$or':[{'last_test':{'$lt':now()-timedelta(seconds=60)}},{'last_test':{'$exists':False}}]},{'$set':{'last_test':now()}})
        if not claimed:return jsonify(error='Wait 60 seconds between test pushes'),429
        job=uuid.uuid4().hex
        db.deliveries.insert_one({'_id':job,'owner':uid,'kind':'test','status':'queued','attempts':0,'created_at':now(),'topic_version':prefs.get('topic_version',0)})
        return jsonify(queued=job),202

    @app.get('/api/settings/notifications/delivery/<job_id>')
    @require_user()
    def delivery_status(job_id):
        item=db_getter().deliveries.find_one({'_id':job_id,'owner':g.user['_id']},{'_id':0,'status':1,'error_code':1,'attempts':1})
        return (jsonify(item),200) if item else (jsonify(error='Delivery not found'),404)

    @app.patch('/api/saved-searches/<search_id>/alerts')
    @require_user()
    def search_alerts(search_id):
        db=db_getter();saved=saved_getter();item=saved.find_one({'_id':search_id,'owner':g.user['_id']})
        if not item:return jsonify(error='Saved search not found'),404
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'enabled','push'} or any(type(v) is not bool for v in body.values()):return jsonify(error='Provide enabled and push switches'),400
        if body['push'] and not preferences(db,g.user['_id']).get('push_enabled'):return jsonify(error='Opt into push in Settings first'),400
        try:config=baseline(lots_getter(),db,saved,item,item['criteria'],body['enabled'],body['push'])
        except LocationError as exc:return jsonify(error=str(exc)),exc.status
        except ValueError as exc:return jsonify(error=str(exc)),409
        return jsonify(alerts=config)

    @app.patch('/api/saved-searches/<search_id>')
    @require_user()
    def edit_search(search_id):
        from inventory import saved_criteria
        saved=saved_getter();item=saved.find_one({'_id':search_id,'owner':g.user['_id']})
        if not item:return jsonify(error='Saved search not found'),404
        body=request.get_json(silent=True)
        try:
            if not isinstance(body,dict) or set(body)!={'name','criteria'} or not isinstance(body['name'],str) or not 1<=len(body['name'].strip())<=100:raise ValueError('Provide name and validated criteria')
            criteria=saved_criteria(body['criteria'])
            if item.get('alerts',{}).get('enabled'):baseline(lots_getter(),db_getter(),saved,item,criteria,True,item['alerts'].get('push',False))
            else:saved.update_one({'_id':search_id,'owner':g.user['_id']},{'$set':{'criteria':criteria}})
            saved.update_one({'_id':search_id,'owner':g.user['_id']},{'$set':{'name':body['name'].strip()}})
        except LocationError as exc:return jsonify(error=str(exc)),exc.status
        except ValueError as exc:return jsonify(error=str(exc)),400
        return jsonify(updated=True)

    @app.get('/api/alert-popups')
    @require_user()
    def alert_popups():
        db=db_getter();uid=g.user['_id'];batches=[]
        for batch in db.alert_popup_batches.find({'owner':uid,'dismissed_at':None}).sort([('created_at',1),('_id',1)]).limit(10):
            query={'owner':uid,'batch_id':batch['batch_id'],'deleted_at':None,'_id':{'$nin':batch.get('dismissed_alert_ids',[])}}
            if g.user.get('role')!='admin':query['kind']={'$ne':'site'}
            items=[]
            for item in db.alerts.find(query).sort([('matched_at',1),('_id',1)]):
                item['id']=item.pop('_id');item.pop('owner',None)
                if item.get('received_at'):item['received_at']=item['received_at'].isoformat(timespec='microseconds')
                items.append(item)
            if items:batches.append({'id':batch['_id'],'items':items,'grouped':db.alerts.count_documents({k:v for k,v in query.items() if k not in ('_id','deleted_at')})>3,'created_at':batch['created_at']})
        unread={'owner':uid,'read_at':None,'deleted_at':None}
        if g.user.get('role')!='admin':unread['kind']={'$ne':'site'}
        return jsonify(batches=batches,unread=db.alerts.count_documents(unread))

    @app.patch('/api/alert-popups/<batch_id>/items/<alert_id>')
    @require_user()
    def dismiss_popup_item(batch_id,alert_id):
        db=db_getter();uid=g.user['_id']
        batch=db.alert_popup_batches.find_one({'_id':batch_id,'owner':uid})
        query={'_id':alert_id,'owner':uid,'deleted_at':None,'batch_id':batch.get('batch_id') if batch else None}
        if g.user.get('role')!='admin':query['kind']={'$ne':'site'}
        if not batch or not db.alerts.find_one(query):return jsonify(error='Notification not found'),404
        updated=db.alert_popup_batches.find_one_and_update({'_id':batch_id,'owner':uid},{'$addToSet':{'dismissed_alert_ids':alert_id}},return_document=ReturnDocument.AFTER)
        if not db.alerts.find_one({'owner':uid,'batch_id':batch['batch_id'],'deleted_at':None,'_id':{'$nin':updated.get('dismissed_alert_ids',[])}}):
            db.alert_popup_batches.update_one({'_id':batch_id,'owner':uid},{'$set':{'dismissed_at':now()}})
        return jsonify(dismissed=True)

    @app.patch('/api/alert-popups/<batch_id>')
    @require_user()
    def dismiss_alert_popup(batch_id):
        result=db_getter().alert_popup_batches.update_one({'_id':batch_id,'owner':g.user['_id']},{'$set':{'dismissed_at':now()}})
        return (jsonify(dismissed=True),200) if result.matched_count else (jsonify(error='Notification not found'),404)

    @app.get('/api/alerts')
    @require_user()
    def list_alerts():
        db=db_getter();uid=g.user['_id']
        try:page=int(request.args.get('page','1'));assert 1<=page<=100000
        except (ValueError,AssertionError):return jsonify(error='Invalid alert page'),400
        query={'owner':uid,'deleted_at':None}
        if g.user.get('role')!='admin':query['kind']={'$ne':'site'}
        items=[]
        for item in db.alerts.find(query).sort([('matched_at',-1),('_id',1)]).skip((page-1)*30).limit(30):
            item['id']=item.pop('_id');item.pop('owner',None)
            if item.get('received_at'):item['received_at']=item['received_at'].isoformat(timespec='microseconds')
            items.append(item)
        delivery_ids={item['id']:item.get('push_delivery_id') or key(item.get('search_id',''),item.get('lot_id',''),'push') for item in items}
        jobs={job['_id']:job.get('status') for job in db.deliveries.find({'_id':{'$in':list(delivery_ids.values())},'owner':uid},{'status':1})}
        for item in items:item['push_status']=jobs.get(delivery_ids[item['id']])
        return jsonify(items=items,unread=db.alerts.count_documents({**query,'read_at':None}),total=db.alerts.count_documents(query),page=page,selection_before=now().isoformat(timespec='microseconds'))

    @app.delete('/api/alerts')
    @require_user()
    def delete_alerts():
        from datetime import datetime
        body=request.get_json(silent=True);db=db_getter();uid=g.user['_id']
        def valid_ids(values,minimum=0):return isinstance(values,list) and minimum<=len(values)<=500 and all(isinstance(value,str) and 1<=len(value)<=128 and all(ord(c)>=32 for c in value) for value in values)
        base={'owner':uid}
        if g.user.get('role')!='admin':base['kind']={'$ne':'site'}
        all_mode=isinstance(body,dict) and body.get('all') is True
        if all_mode:
            try:
                if set(body)-{'all','before','except_ids','include_ids'} or not isinstance(body.get('before'),str):raise ValueError()
                cutoff=datetime.fromisoformat(body['before'])
                if cutoff.tzinfo is None or cutoff>now()+timedelta(minutes=1):raise ValueError()
                excluded=body.get('except_ids',[]);included=body.get('include_ids',[])
                if not valid_ids(excluded) or not valid_ids(included):raise ValueError()
            except (ValueError,TypeError):return jsonify(error='Provide a valid all-alert selection'),400
            query={**base,'_id':{'$nin':excluded},'$or':[
                {'received_at':{'$lte':cutoff}},
                {'received_at':{'$exists':False},'matched_at':{'$lte':cutoff}},
                {'_id':{'$in':included}}]}
            owned=[]
        else:
            if not isinstance(body,dict) or set(body)!={'ids'} or not valid_ids(body['ids'],1):return jsonify(error='Select between 1 and 500 alerts'),400
            ids=list(dict.fromkeys(body['ids']));query={**base,'_id':{'$in':ids}}
            owned=list(db.alerts.find(query,{'batch_id':1}))
            if len(owned)!=len(ids):return jsonify(error='One or more alerts were not found'),404
        # Keep event IDs so retries cannot recreate deleted notifications.
        result=db.alerts.update_many({**query,'deleted_at':None},{'$set':{'deleted_at':now()}})
        if all_mode:
            remaining=db.alerts.distinct('batch_id',{'owner':uid,'deleted_at':None})
            db.alert_popup_batches.update_many({'owner':uid,'dismissed_at':None,'batch_id':{'$nin':remaining}},{'$set':{'dismissed_at':now()}})
        else:
            for batch_id in {item.get('batch_id') for item in owned if item.get('batch_id')}:
                if not db.alerts.find_one({'owner':uid,'batch_id':batch_id,'deleted_at':None}):
                    db.alert_popup_batches.update_many({'owner':uid,'batch_id':batch_id},{'$set':{'dismissed_at':now()}})
        return jsonify(deleted=result.modified_count)

    @app.get('/api/saved-searches/history')
    @require_user()
    def search_delivery_history():
        db=db_getter();uid=g.user['_id']
        try:
            page=int(request.args.get('page','1'))
            if not 1<=page<=100000:raise ValueError()
        except ValueError:return jsonify(error='Invalid history page'),400
        if set(request.args)-{'page','search_id'} or any(len(request.args.getlist(k))!=1 for k in request.args):return jsonify(error='Invalid history filters'),400
        selected=request.args.get('search_id','').strip()
        if len(selected)>120 or any(ord(c)<32 for c in selected):return jsonify(error='Invalid search'),400
        selected_match=[{'$match':{'search_id':selected}}] if selected else []
        # Merge both channels, including push-only matches, inside MongoDB.
        pipeline=[{'$match':{'owner':uid,'kind':{'$ne':'site'},'search_id':{'$exists':True}}},
            {'$project':{'_id':0,'search_id':1,'search_name':1,'lot_id':1,'reason':1,'time':'$matched_at',
                         'method':{'$literal':'In-app'},'status':{'$literal':'Delivered'}}},
            {'$unionWith':{'coll':'deliveries','pipeline':[
                {'$match':{'owner':uid,'kind':'match'}},
                {'$project':{'_id':0,'search_id':1,'search_name':1,'lot_id':1,'reason':1,'time':'$created_at','sent_at':1,
                             'method':{'$cond':[{'$eq':['$provider','pushover']},'Pushover','ntfy push']},'status':1,'attempts':1}}]}},
            {'$sort':{'time':-1,'search_id':1,'lot_id':1,'method':1}},
            {'$facet':{'items':selected_match+[{'$skip':(page-1)*30},{'$limit':30}], 'count':selected_match+[{'$count':'total'}],
                       'searches':[{'$group':{'_id':'$search_id','name':{'$max':'$search_name'}}}]}}]
        result=next(db.alerts.aggregate(pipeline))
        names={s['_id']:s['name'] for s in saved_getter().find({'owner':uid},{'name':1})}
        for item in result['items']:
            item['search_name']=item.get('search_name') or names.get(item['search_id'],'Deleted search')
        searches={x['_id']:names.get(x['_id']) or x.get('name') or 'Deleted search' for x in result['searches']}
        searches.update(names)
        return jsonify(searches=[{'id':identifier,'name':name} for identifier,name in sorted(searches.items(),key=lambda x:(x[1].lower(),x[0]))],items=result['items'],total=result['count'][0]['total'] if result['count'] else 0,page=page)

    @app.patch('/api/alerts/<alert_id>')
    @require_user()
    def read_alert(alert_id):
        query={'_id':alert_id,'owner':g.user['_id'],'deleted_at':None}
        if g.user.get('role')!='admin':query['kind']={'$ne':'site'}
        result=db_getter().alerts.update_one(query,{'$set':{'read_at':now()}})
        return (jsonify(read=True),200) if result.matched_count else (jsonify(error='Alert not found'),404)

    @app.post('/api/alerts/read-all')
    @require_user()
    def read_all():
        query={'owner':g.user['_id'],'read_at':None,'deleted_at':None}
        if g.user.get('role')!='admin':query['kind']={'$ne':'site'}
        db_getter().alerts.update_many(query,{'$set':{'read_at':now()}})
        return jsonify(read=True)


def evaluate_site_events(db):
    """Worker-only fanout. Unique event/account/channel keys make reruns safe."""
    from site_events import initialize_preferences
    for user in db.users.find({'role':'admin','active':True}):
        uid=user['_id'];prefs=initialize_preferences(db,uid)
        for channel,enabled,since in [
            ('in_app',prefs['site_in_app'],prefs['site_in_app_since']),
            ('push',prefs['site_push'] and prefs.get('push_enabled'),prefs['site_push_since'])]:
            if not enabled:continue
            for event in db.site_events.find({'created_at':{'$gte':since},'kind':{'$in':prefs['site_categories']}}):
                search_id='site:'+str(event['_id']);lot_id=uid
                if channel=='in_app':
                    insert_unique(db.alerts,{'_id':key(search_id,lot_id,'in_app'),
                        'owner':uid,'batch_id':'site:'+str(event['_id']),'kind':'site','site_event_kind':event['kind'],
                        'search_id':search_id,'lot_id':lot_id,'vehicle':event['title'],
                        'message':event['message'],'search_name':'Site notification',
                        'yard':None,'matched_at':event['created_at'],'read_at':None})
                    complete_popup_batch(db,'site:'+str(event['_id']))
                else:
                    insert_unique(db.deliveries,{'_id':key(search_id,lot_id,'push'),
                        'owner':uid,'kind':'site','site_event_kind':event['kind'],
                        'search_id':search_id,'lot_id':lot_id,'status':'queued','attempts':0,
                        'created_at':event['created_at'],'topic_version':prefs.get('topic_version',0)})
