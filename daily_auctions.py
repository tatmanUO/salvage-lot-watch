"""Owner-selected auction calendar and idempotent local-morning digests."""
from datetime import date, timedelta
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError, available_timezones
from flask import g, jsonify, render_template, request
from accounts import now, owner, require_user
from refresh_service import mutex

DEFAULTS=dict(enabled=False,time='07:00',timezone='America/Los_Angeles',timezone_auto=True,zip='',in_app=True,push=False,reminders=False,lead_minutes=30,watch_all=False,search_all=False)

def zip_timezone(db,code):
    from geo import resolve_zip
    from tzfpy import get_tz
    lat,lon=resolve_zip(db,code)
    zone=get_tz(lon,lat)
    ZoneInfo(zone)
    return zone

def settings(db,uid,user=None,code=None):
    value={**DEFAULTS,**(db.daily_auction_settings.find_one({'_id':uid}) or {})}
    code=(user or {}).get('preferences',{}).get('zip') or code or value.get('zip')
    value['timezone_source']='manual' if not value['timezone_auto'] else 'fallback'
    if value['timezone_auto'] and code:
        try:value['timezone']=zip_timezone(db,code);value['timezone_source']='zip';value['zip']=code
        except (ValueError,ZoneInfoNotFoundError):pass
    return {k:v for k,v in value.items() if k!='_id'}

def schedule(lots,db,saved,uid,start,end):
    result={};warnings=[]
    muted=set(db.lot_watches.distinct('lot_id',{'owner':uid,'auction_muted':True}))
    def add(lot,source):
        if lot['_id'] in muted:return
        day=lot.get('sale_date')
        if not isinstance(day,str) or not start<=day<=end:return
        identifier=lot['_id']
        if identifier not in result:
            result[identifier]={k:lot.get(k) for k in ('year','make','model','city','state','auction','price','currency','sale_date','sale_status','thumbnail_url','listing_url','title_group','vehicle_type','country')}
            details=(lot.get('details') or {}).get('Auction',lot.get('details') or {})
            result[identifier].update(lot_id=identifier,sources=[],sale_time=details.get('Sale time (HHMM)'),sale_timezone=details.get('Time Zone'))
        if source not in result[identifier]['sources']:result[identifier]['sources'].append(source)
    config=db.daily_auction_settings.find_one({'_id':uid}) or {}
    watch_query={'owner':uid,'auction_muted':{'$ne':True},**({} if config.get('watch_all') else {'daily_auction':True})}
    search_query={'owner':uid,'auction_muted':{'$ne':True},**({} if config.get('search_all') else {'daily_auction':True})}
    watches=list(db.lot_watches.find(watch_query,{'lot_id':1}))
    for lot in lots.find({'_id':{'$in':[x['lot_id'] for x in watches]},'sale_date':{'$gte':start,'$lte':end}}):add(lot,'Watchlist')
    from geo import iter_matches,LocationError
    for search in saved.find(search_query):
        criteria=search['criteria'].copy()
        if criteria.get('inventory')=='archived':continue
        criteria['sale_date_from']=max(start,criteria.get('sale_date_from') or start)
        criteria['sale_date_to']=min(end,criteria.get('sale_date_to') or end)
        if criteria['sale_date_from']>criteria['sale_date_to']:continue
        try:
            for lot in iter_matches(lots,db,criteria):add(lot,search['name'])
        except LocationError:warnings.append('Could not check '+search['name']+'. Its location lookup is unavailable; try again shortly.')
    return sorted(result.values(),key=lambda x:(x['sale_date'],str(x.get('auction') or ''),x['lot_id'])),warnings

def line(item):
    parts=[' '.join(str(item.get(k) or '') for k in ('year','make','model')).strip(),', '.join(str(item.get(k) or '') for k in ('city','state')).strip(', '),'Lot '+item['lot_id']]
    if item.get('sale_time'):parts.append(str(item['sale_time'])+' '+str(item.get('sale_timezone') or 'yard time'))
    if item.get('price',0) and item['price']>0:parts.append(f"Buy It Now {item['price']:,.0f} {item.get('currency') or 'USD'}")
    return ' · '.join(x for x in parts if x)

def evaluate(lots,db,saved,instant=None):
    from notifications import insert_unique,key,preferences,complete_popup_batch
    instant=instant or now()
    for config in db.daily_auction_settings.find({'enabled':True}):
        uid=config['_id'];user=db.users.find_one({'_id':uid,'active':True})
        if not user:continue
        config=settings(db,uid,user);local=instant.astimezone(ZoneInfo(config['timezone']));day=local.date().isoformat()
        if local.strftime('%H:%M')<config['time'] or local.hour>=12:continue
        run=key(uid,day,'daily-auction')
        if db.daily_auction_runs.find_one({'_id':run,'completed':True}):continue
        with mutex(db,'daily-auction:'+uid,seconds=300) as token:
            if not token or db.daily_auction_runs.find_one({'_id':run,'completed':True}):continue
            prepared=db.daily_auction_runs.find_one({'_id':run})
            if prepared:
                count=prepared['count'];text=prepared['message']
            else:
                items,warnings=schedule(lots,db,saved,uid,day,day)
                if warnings:continue # Retry rather than send an incomplete digest.
                count=len(items)
                text=f"Daily auction list · {day} · {len(items)} vehicles\n"+'\n'.join(line(x) for x in items)
                db.daily_auction_runs.insert_one({'_id':run,'owner':uid,'day':day,'count':count,'message':text,'prepared_at':instant,'completed':False})
            if count:
                prefs=preferences(db,uid)
                if config['in_app'] and prefs.get('in_app',True):
                    insert_unique(db.alerts,dict(_id=run,owner=uid,kind='daily_auction',vehicle=f"Today's auction list: {count} vehicles",message=text,reason='Daily auction list',search_name='Daily auction list',batch_id=run,matched_at=instant,read_at=None))
                    complete_popup_batch(db,run)
                common=dict(owner=uid,kind='daily_auction',status='queued',attempts=0,created_at=instant,topic_version=prefs.get('topic_version',0))
                if config['push'] and prefs.get('push_enabled'):
                    chunks=[];chunk=''
                    for row in text.splitlines():
                        if len((chunk+'\n'+row).encode())>3000:chunks.append(chunk);chunk=''
                        chunk+=(('\n' if chunk else '')+row)
                    if chunk:chunks.append(chunk)
                    for i,message in enumerate(chunks):insert_unique(db.deliveries,dict(_id=key(run,str(i),'push'),**common,message=message))
            db.daily_auction_runs.update_one({'_id':run},{'$set':{'owner':uid,'day':day,'completed':True,'count':count,'completed_at':instant}},upsert=True)

def briefing(db,uid,is_admin=False):
    since=now()-timedelta(days=7)
    query={'owner':uid,'last_change.observed_at':{'$gte':since}}
    changes=[]
    for watch in db.lot_watches.find(query).sort([('last_change.observed_at',-1),('_id',1)]).limit(3):
        changes.append({'lot_id':watch['lot_id'],'vehicle':{key:watch.get('vehicle',{}).get(key) for key in ('year','make','model','city','state')},'change':watch['last_change']})
    unread={'owner':uid,'read_at':None,'deleted_at':None}
    if not is_admin:unread['kind']={'$ne':'site'}
    return {'unread_alerts':db.alerts.count_documents(unread),'changes':changes,'changes_total':db.lot_watches.count_documents(query),'since':since}

def register(app,db_getter,lots_getter,saved_getter):
    @app.get('/daily-auctions')
    def daily_page():return render_template('daily_auctions.html')

    @app.get('/api/daily-auctions')
    def daily_list():
        db=db_getter();config=settings(db,owner(),g.user,request.args.get('zip'))
        try:start=date.fromisoformat(request.args.get('start') or now().astimezone(ZoneInfo(config['timezone'])).date().isoformat())
        except ValueError:return jsonify(error='Enter a valid start date'),400
        end=start+timedelta(days=6)
        items,warnings=schedule(lots_getter(),db,saved_getter(),owner(),start.isoformat(),end.isoformat())
        from notifications import preferences
        return jsonify(briefing=briefing(db,owner(),g.user.get('role')=='admin') if g.user else None,settings=config,start=start.isoformat(),end=end.isoformat(),items=items,warnings=warnings,timezones=sorted(available_timezones()),phone_enabled=bool(g.user and preferences(db,owner()).get('push_enabled',False)),account=bool(g.user),sources={'watches':db.lot_watches.count_documents({'owner':owner(),'auction_muted':{'$ne':True},**({} if config.get('watch_all') else {'daily_auction':True})}),'searches':saved_getter().count_documents({'owner':owner(),'auction_muted':{'$ne':True},**({} if config.get('search_all') else {'daily_auction':True})})})

    @app.get('/auction-notifications')
    @require_user()
    def auction_notifications_page():return render_template('auction_notifications.html')

    @app.get('/api/auction-notifications')
    @require_user()
    def auction_notification_settings():
        from notifications import preferences
        config=settings(db_getter(),owner(),g.user,request.args.get('zip'))
        return jsonify(settings=config,timezones=sorted(available_timezones()),phone_enabled=preferences(db_getter(),owner()).get('push_enabled',False))

    @app.get('/api/daily-auctions/briefing')
    @require_user()
    def daily_briefing():return jsonify(briefing(db_getter(),owner(),g.user.get('role')=='admin'))

    @app.put('/api/auction-notifications')
    @app.put('/api/daily-auctions/settings')
    @require_user()
    def daily_settings():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or not body or set(body)-set(DEFAULTS):return jsonify(error='Provide daily auction delivery settings'),400
        config={**settings(db_getter(),owner(),g.user),**body}
        if any(type(config[k]) is not bool for k in ('enabled','timezone_auto','in_app','push','reminders','watch_all','search_all')) or not isinstance(config['time'],str) or not re.fullmatch(r'(0[0-9]|1[01]):[0-5][0-9]',config['time']):return jsonify(error='Choose a morning time before noon and valid delivery switches'),400
        try:ZoneInfo(config['timezone'])
        except (ValueError,TypeError,ZoneInfoNotFoundError):return jsonify(error='Choose a valid time zone'),400
        from notifications import preferences
        if config['push'] and not preferences(db_getter(),owner()).get('push_enabled'):return jsonify(error='Set up phone push in Settings first'),400
        if (config['enabled'] or config['reminders']) and not any(config[k] for k in ('in_app','push')):return jsonify(error='Select at least one delivery method'),400
        if not isinstance(config.get('zip'),str) or (config['zip'] and not re.fullmatch('[0-9]{5}',config['zip'])):return jsonify(error='ZIP must contain five digits'),400
        if config['timezone_auto']:
            try:
                config['timezone']=zip_timezone(db_getter(),g.user.get('preferences',{}).get('zip') or config.get('zip'))
            except (ValueError,ZoneInfoNotFoundError):return jsonify(error='Set your ZIP code or choose a manual time zone'),400
        if type(config['lead_minutes']) is not int or not 1<=config['lead_minutes']<=1440:return jsonify(error='Choose a reminder lead time of 1–1440 minutes'),400
        value={k:config[k] for k in DEFAULTS}
        db_getter().daily_auction_settings.update_one({'_id':owner()},{'$set':value},upsert=True)
        db_getter().deliveries.update_many({'owner':owner(),'kind':{'$in':['daily_auction','auction_reminder']},'status':{'$in':['queued','failed']}},{'$set':{'status':'cancelled'}})
        return jsonify(settings=value)

    @app.patch('/api/daily-auctions/sources/watch')
    def daily_watch_bulk():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'ids','enabled'} or type(body['enabled']) is not bool or not isinstance(body['ids'],list) or not 1<=len(body['ids'])<=200 or any(not isinstance(value,str) or not 1<=len(value)<=128 for value in body['ids']):return jsonify(error='Select between 1 and 200 watched vehicles per request'),400
        ids=list(set(body['ids']));query={'_id':{'$in':ids},'owner':owner()};collection=db_getter().lot_watches
        if collection.count_documents(query)!=len(ids):return jsonify(error='One or more watches were not found'),404
        result=collection.update_many(query,{'$set':{'daily_auction':body['enabled'],'auction_muted':not body['enabled']}})
        return jsonify(updated=result.matched_count,enabled=body['enabled'])

    @app.patch('/api/daily-auctions/sources/<kind>/<identifier>')
    def daily_source(kind,identifier):
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'enabled'} or type(body['enabled']) is not bool:return jsonify(error='Provide an enabled checkbox'),400
        collection=db_getter().lot_watches if kind=='watch' else saved_getter() if kind=='search' else None
        if collection is None:return jsonify(error='Unknown source type'),404
        query={'_id':identifier,'owner':owner()};item=collection.find_one(query)
        if not item:return jsonify(error='Source not found'),404
        if kind=='search' and body['enabled'] and item['criteria'].get('inventory')=='archived':return jsonify(error='Archived searches cannot supply upcoming auctions'),400
        collection.update_one(query,{'$set':{'daily_auction':body['enabled'],'auction_muted':not body['enabled']}})
        return jsonify(enabled=body['enabled'])
