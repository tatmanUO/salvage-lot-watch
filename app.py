from flask import Flask, jsonify, render_template, request, g
from pymongo.errors import PyMongoError
from database import connect, account_database
from inventory import search

app = Flask(__name__)
client, lots = connect()
accounts_db = account_database(client)
import os
import secrets
import accounts as auth
from geo import LocationError, search_results
from photos import gallery
from lot_archive import collection_for,find_lot
app.config.update(MAX_CONTENT_LENGTH=65536, SECRET_KEY=os.getenv('SESSION_SECRET'),
                  PUBLIC_ORIGIN=os.getenv('PUBLIC_ORIGIN', '').rstrip('/'))

from performance_monitor import register as register_performance
register_performance(app,lambda:accounts_db)

@app.before_request
def load_identity():
    auth.identity(accounts_db)
    if request.path.startswith('/api/') and request.method in ('POST','PUT','PATCH','DELETE'):
        token = request.headers.get('X-CSRF-Token','')
        if not secrets.compare_digest(token, g.site_session['csrf']):
            return jsonify(error='Your session changed. Reload the page and try again.'),403
        origin=request.headers.get('Origin')
        public_origin = app.config.get('PUBLIC_ORIGIN')
        same_origin = origin == request.host_url.rstrip('/')
        # The gateway terminates HTTPS and preserves the original Host.
        public_same_origin = origin == public_origin and public_origin == f'https://{request.host}'
        if origin and not (same_origin or public_same_origin):
            return jsonify(error='Cross-origin changes are not allowed.'),403

@app.after_request
def secure_response(response):
    if getattr(g,'session_cookie',None):
        response.set_cookie(auth.COOKIE,g.session_cookie,httponly=True,samesite='Lax',secure=os.getenv('COOKIE_SECURE')=='true',max_age=7*86400 if g.user else None)
    response.headers['X-Content-Type-Options']='nosniff'
    response.headers['Referrer-Policy']='strict-origin-when-cross-origin'
    response.headers['X-Frame-Options']='DENY'
    response.headers['Content-Security-Policy'] = "default-src 'self'; img-src 'self' https://cs.copart.com data:; style-src 'self'; script-src 'self'; connect-src 'self' https://ipapi.co/json/; object-src 'none'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    if request.path.startswith('/api/') or request.path=='/admin': response.headers['Cache-Control']='no-store'
    if request.path in ('/api/lots','/api/filter-options') and response.status_code==200 and 'gzip' in request.headers.get('Accept-Encoding','').lower():
        import gzip
        payload=response.get_data()
        if len(payload)>1024:
            response.set_data(gzip.compress(payload,compresslevel=4,mtime=0));response.headers['Content-Encoding']='gzip';response.vary.add('Accept-Encoding')
    return response



@app.get('/api/health')
def health():
    try:client.admin.command('ping');return jsonify(status='ok')
    except PyMongoError:return jsonify(status='unavailable'),503

@app.get('/')
def index():
    return render_template('index.html',is_search=True)


@app.get('/saved-searches')
def saved_searches_page():
    return render_template('saved_searches.html')


@app.get('/api/lots')
def inventory():
    try:
        source=collection_for(lots,request.args)
        from vehicle_names import catalog
        query, page, size = search(request.args,identities=catalog(source))
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    try:
        projection={field:1 for field in ('_id',*__import__('inventory').HEADERS,'listing_url','document_type','title_group','newly_added','first_seen_at','buy_now_added_at','bin_price_changed_at','bin_price_event_id','bin_price_before','bin_price_change_amount','bin_price_change_percent','yard_key','distance_miles','archived_at','last_seen_at','archive_event_id')}
        items, total, warnings = search_results(source, accounts_db, query, request.args, page, size,projection=projection)
        from price_history import add_initial_prices
        add_initial_prices(source,items)
        from locations import vehicle_type_label
        for item in items:
            item["vehicle_type_label"]=vehicle_type_label(item["vehicle_type"]) if item.get("vehicle_type") else None
            item['lot_number'] = item.pop('_id')
            item['inventory']=request.args.get('inventory','current')
        from geo import radius_locations
        locations=radius_locations(source,accounts_db,query,request.args)
        auth.event(accounts_db,'search')
        return jsonify(locations=locations,items=items, total=total, page=page, page_size=size, warnings=warnings,
                       pages=(total + size - 1) // size)
    except LocationError as exc:
        return jsonify(error=str(exc)),exc.status
    except PyMongoError:
        app.logger.error('Inventory database unavailable')
        return jsonify(error='Inventory unavailable. Please try again.'), 503


saved = client.get_default_database().saved_searches


@app.errorhandler(PyMongoError)
def database_error(error):
    app.logger.error('Database request failed')
    return jsonify(error='Database unavailable. Please try again.'), 503


def saved_json(item):
    return {'id': item['_id'], 'name': item['name'], 'criteria': item['criteria'],
            'created_at': item['created_at'], 'daily_auction':item.get('daily_auction',False),'auction_muted':item.get('auction_muted',False), 'alerts': {k: item.get('alerts', {}).get(k, False) for k in ('enabled', 'push')}}


@app.get('/api/saved-searches')
def list_searches():
    return jsonify(items=[saved_json(x) for x in saved.find({'owner':auth.owner()}).sort([('created_at', -1), ('_id', 1)])],daily_all=bool((accounts_db.daily_auction_settings.find_one({'_id':auth.owner()}) or {}).get('search_all')))


@app.post('/api/saved-searches')
def create_search():
    from datetime import datetime, timezone
    import uuid
    from inventory import saved_criteria
    body = request.get_json(silent=True)
    try:
        if not isinstance(body, dict) or set(body) != {'name', 'criteria'}:
            raise ValueError('Provide name and criteria')
        name = body['name']
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100:
            raise ValueError('Name must contain 1–100 characters')
        criteria = saved_criteria(body['criteria'])
    except ValueError as exc:
        return jsonify(error=str(exc)), 400
    item = {'_id': uuid.uuid4().hex, 'name': name.strip(), 'criteria': criteria,
            'created_at': datetime.now(timezone.utc).isoformat()}
    item['owner']=auth.owner()
    if not g.user:
        item['expires_at']=g.site_session['expires_at']
        saved.create_index('expires_at',expireAfterSeconds=0)
    saved.insert_one(item)
    auth.event(accounts_db,'saved_search')
    return jsonify(saved_json(item)), 201, {'Location': '/api/saved-searches/' + item['_id']}


@app.get('/api/saved-searches/<search_id>')
def get_search(search_id):
    item = saved.find_one({'_id': search_id,'owner':auth.owner()})
    if item is None:
        return jsonify(error='Saved search not found'), 404
    return jsonify(saved_json(item))


@app.delete('/api/saved-searches/<search_id>')
def delete_search(search_id):
    if not saved.delete_one({'_id': search_id,'owner':auth.owner()}).deleted_count:
        return jsonify(error='Saved search not found'), 404
    return '', 204


@app.get('/api/snapshot')
def snapshot_info():
    item = lots.database.inventory_metadata.find_one({'_id': lots.name}, {'_id': 0})
    return jsonify(item or {'source': 'synthetic', 'downloaded_at': None})


from runtime_cache import Cache
_filter_cache = Cache(128)
_label_cache = Cache(16)


@app.get('/api/filter-options')
def filter_options():
    """Offer actual source values; model choices can be narrowed by make."""
    if 'field' in request.args:
        from filter_facets import options_for
        try:
            source=collection_for(lots,request.args)
            options=options_for(source,accounts_db,request.args)
        except LocationError as exc:return jsonify(error=str(exc)),exc.status
        except ValueError as exc:return jsonify(error=str(exc)),400
        metadata=source.database.inventory_metadata.find_one({'_id':source.name}) or {}
        def labels():return dict(state_labels=state_option_labels(),vehicle_type_labels=vehicle_option_labels(),title_group_labels=title_group_labels(),title_document_labels=title_document_labels(source),**document_option_labels(source))
        value=_label_cache.get((source.full_name,metadata['published_at']),labels,seconds=3600) if metadata.get('published_at') else labels()
        return jsonify(options=options,**value)
    from inventory import OPTION_FIELDS, choices
    import time
    if set(request.args) - {'make','title_state','inventory'} or any(len(request.args.getlist(k)) != 1 for k in request.args):
        return jsonify(error='Only single make and title_state parameters are supported'), 400
    if request.args.get('inventory','current') not in ('current','archived'):return jsonify(error='Choose current or archived inventory'),400
    source=collection_for(lots,request.args)
    make = request.args.get('make', '').strip().upper()
    document_state=request.args.get('title_state','').strip().upper()
    try:
        make_values=choices(make) if make else []
        document_states=choices(document_state) if document_state else []
    except ValueError as exc:return jsonify(error=str(exc)),400
    metadata = source.database.inventory_metadata.find_one({'_id': source.name}) or {}
    key = (source.full_name, metadata.get('published_at'), make, document_state)
    def build_options():
        fields = {'model':'model_group','document_type':'document_type'} if make else OPTION_FIELDS
        from vehicle_names import catalog,expand,group_names
        identities=catalog(source)
        match = {'make': {'$in':expand(make_values,identities['make'])}} if make else {}
        options = {name: sorted(v for v in source.distinct(field, {**match,**({'title_state':{'$in':document_states}} if name=='document_type' and document_states else {})}) if isinstance(v, str) and v)
                   for name, field in fields.items()}
        if 'make' in options:options['make']=sorted(identities['make'])
        if 'model' in options:
            raw_counts=source.aggregate([{'$match':match},{'$group':{'_id':'$model_group','count':{'$sum':1}}}])
            options['model']=sorted(group_names({row['_id']:row['count'] for row in raw_counts if isinstance(row['_id'],str)}))
        if 'cylinders' in options:
            options['cylinders'].sort(key=lambda v: (not v.isdigit(), int(v) if v.isdigit() else 0, v))
        options['year'] = sorted({v for v in source.distinct('year')
                                  if isinstance(v, int) and not isinstance(v, bool) and 1886 <= v <= 2100}, reverse=True)
        return options
    options=_filter_cache.get(key,build_options,seconds=300)
    def build_labels():return dict(state_labels=state_option_labels(),vehicle_type_labels=vehicle_option_labels(),title_group_labels=title_group_labels(),title_document_labels=title_document_labels(source),**document_option_labels(source))
    labels=_label_cache.get((source.full_name,metadata['published_at']),build_labels,seconds=3600) if metadata.get('published_at') else build_labels()
    return jsonify(options=options,**labels)


@app.get('/api/lots/<lot_id>/price-history')
def lot_price_history(lot_id):
    if not find_lot(lots,lot_id,request.args.get('inventory','current'))[0]:return jsonify(error='Lot not found'),404
    try:
        page=int(request.args.get('page','1'))
        if set(request.args)-{'page','inventory'} or len(request.args.getlist('page'))>1 or not 1<=page<=100000:raise ValueError()
    except ValueError:return jsonify(error='Invalid price-history page'),400
    history=lots.database.lot_price_history
    query={'lot_id':lot_id,'published':True}
    items=[]
    for event in history.find(query).sort([('observed_at',1),('_id',1)]).skip((page-1)*25).limit(25):
        event['id']=event.pop('_id');event.pop('published',None);items.append(event)
    return jsonify(items=items,total=history.count_documents(query),page=page,page_size=25)


@app.get('/lots/<lot_id>')
def detail_page(lot_id):
    item,source=find_lot(lots,lot_id,request.args.get('inventory','current'))
    if not item:return render_template('not_found.html'),404
    return render_template('detail.html',lot_id=lot_id,inventory_source=source)

@app.get('/api/lots/<lot_id>')
def lot_detail(lot_id):
    item,source=find_lot(lots,lot_id,request.args.get('inventory','current'))
    if not item:return jsonify(error='Vehicle not found'),404
    item['inventory']=source
    item['lot_number']=item.pop('_id')
    from locations import condition_label
    item['condition_label']=condition_label(item.get('condition_type'))
    from locations import vehicle_type_label
    item['vehicle_type_label']=vehicle_type_label(item['vehicle_type']) if item.get('vehicle_type') else None
    from locations import title_label
    item['title_label']=title_label(item.get('title_type'),item.get('title_state'))
    auth.event(accounts_db,'detail')
    return jsonify(item)

@app.get('/api/lots/<lot_id>/photos')
def lot_photos(lot_id):
    item,_=find_lot(lots,lot_id,request.args.get('inventory','current'))
    if not item:return jsonify(error='Vehicle not found'),404
    return jsonify(gallery(accounts_db,item,storage=lots.database))

auth.register_routes(app,lambda:accounts_db,lambda:saved)
from admin import register as register_admin
register_admin(app,lambda:accounts_db,lambda:lots,lambda:saved)

from notifications import register as register_notifications
register_notifications(app,lambda:accounts_db,lambda:lots,lambda:saved)


def state_option_labels():
    from locations import state_label
    rows=lots.aggregate([{'$group':{'_id':{'state':'$state','country':'$country'},'count':{'$sum':1}}},{'$sort':{'count':-1}}])
    labels={}
    for row in rows:
        code=row['_id'].get('state')
        if code and code not in labels:labels[code]=state_label(code,row['_id'].get('country'))
    return labels


def vehicle_option_labels():
    from locations import VEHICLE_TYPES
    return VEHICLE_TYPES


def title_group_labels():
    from locations import TITLE_GROUPS
    return TITLE_GROUPS

def title_document_labels(collection=None):
    if collection is None:collection=lots
    from locations import document_labels
    pairs=collection.aggregate([{'$group':{'_id':{'code':'$title_type','state':'$title_state'}}}])
    return document_labels((x['_id'].get('code'),x['_id'].get('state')) for x in pairs)


def document_option_labels(collection=None):
    if collection is None:collection=lots
    from document_types import document_state_label,document_label
    return {'document_state_labels':{v:document_state_label(v) for v in collection.distinct('title_state') if isinstance(v,str) and v},
            'document_type_labels':{v:document_label(v) for v in collection.distinct('document_type') if isinstance(v,str) and v}}


@app.post('/api/search-draft')
def search_draft():
    """Interpret only; does not run inventory queries, save text, or send alerts."""
    from search_parser import parse_search
    from parser_reference import reference_data
    from geo import resolve_zip
    body=request.get_json(silent=True)
    if not isinstance(body,dict) or set(body)-{'text','inventory'} or 'text' not in body or body.get('inventory','current') not in ('current','archived'):return jsonify(error='Provide a text description'),400
    try:
        draft=parse_search(body['text'],reference_data(collection_for(lots,body)))
    except ValueError as exc:return jsonify(error=str(exc)),400
    if draft['filters'].get('zip') and (draft['filters'].get('radius') or draft['filters'].get('sort')=='nearest'):
        try:resolve_zip(accounts_db,draft['filters']['zip'])
        except LocationError as exc:
            draft['unresolved'].append({'phrase':'ZIP origin','message':str(exc)})
            draft['ready']=False
    return jsonify(draft)

from lot_watches import register as register_lot_watches
register_lot_watches(app,lambda:accounts_db,lambda:lots)

@app.get('/api/saved-searches/<search_id>/status')
def saved_search_status(search_id):
    from werkzeug.datastructures import MultiDict
    from vehicle_names import catalog
    import notifications
    item=saved.find_one({'_id':search_id,'owner':auth.owner()})
    if not item:return jsonify(error='Saved search not found'),404
    source=collection_for(lots,item['criteria'])
    args=MultiDict(item['criteria']);query,_,_=search(args,identities=catalog(source))
    projection={field:1 for field in ('_id','year','make','model','city','state','thumbnail_url','yard_number','auction','zip')}
    previews,count,_=search_results(source,accounts_db,query,args,1,3,projection=projection)
    samples=[{'lot_number':lot['_id'],**{field:lot.get(field) for field in ('year','make','model','city','state','thumbnail_url')}} for lot in previews]
    config=item.get('alerts',{});prefs=notifications.preferences(accounts_db,item['owner'])
    methods=[]
    if g.user and config.get('enabled'):
        if prefs.get('in_app',True):methods.append('In-app')
        if config.get('push') and prefs.get('push_enabled'):methods.append('Phone push')
    return jsonify(match_count=count,samples=samples,counted_at=auth.now(),last_checked_at=item.get('last_checked_at'),methods=methods,enabled=bool(config.get('enabled')))

from lot_archive import register as register_archive
register_archive(app,lambda:accounts_db,lambda:lots)

from daily_auctions import register as register_daily_auctions
register_daily_auctions(app,lambda:accounts_db,lambda:lots,lambda:saved)

from user_activity import register as register_user_activity
register_user_activity(app,lambda:accounts_db,lambda:saved)

from vehicle_notes import register as register_vehicle_notes
register_vehicle_notes(app,lambda:accounts_db,lambda:lots)

from fee_calculator import register as register_fee_calculator
register_fee_calculator(app,lambda:accounts_db)

from currency_rates import register as register_currencies
register_currencies(app,lambda:accounts_db)
