"""Approximate US ZIP/yard distances; no ZIPs are written to analytics or logs."""
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
import json
import math
import os
import re
import urllib.error
import urllib.request

class LocationError(ValueError):
    def __init__(self, message, status=422): self.status = status; super().__init__(message)

def now(): return datetime.now(timezone.utc)

def haversine(a, b):
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    d = math.sin((lat2-lat1)/2)**2 + math.cos(lat1)*math.cos(lat2)*math.sin((lon2-lon1)/2)**2
    return 3958.7613 * 2 * math.asin(min(1, math.sqrt(d)))

def coordinates(lat, lon):
    try:
        lat, lon = float(lat), float(lon)
        return (lat, lon) if math.isfinite(lat) and math.isfinite(lon) and -90<=lat<=90 and -180<=lon<=180 else None
    except (ValueError, TypeError): return None

def resolve_zip(db, code, *, force=False):
    if not isinstance(code, str) or not re.fullmatch('[0-9]{5}', code):
        raise LocationError('Enter a five-digit US ZIP code, including any leading zeros.')
    cached = db.zip_cache.find_one({'_id': code, 'expires_at': {'$gt': now()}}) if not force else None
    if cached:
        if cached.get('missing'): raise LocationError('That US ZIP code was not found. Check the ZIP and try again.')
        return tuple(cached['coordinates'])
    if os.getenv('ZIP_LOOKUPS_ENABLED','true').lower()=='false':raise LocationError('ZIP lookup is not cached in this test environment.',503)
    try:
        with urllib.request.urlopen('https://api.zippopotam.us/us/' + code, timeout=4) as response:
            data = json.loads(response.read(100000))
        place = data['places'][0]
        point = coordinates(place['latitude'], place['longitude'])
        if point is None: raise ValueError('bad coordinates')
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            db.zip_cache.replace_one({'_id':code}, {'_id':code, 'missing':True, 'expires_at':now()+timedelta(days=1)}, upsert=True)
            raise LocationError('That US ZIP code was not found. Check the ZIP and try again.') from None
        raise LocationError('ZIP lookup is temporarily unavailable. Please retry shortly.', 503) from None
    except Exception:
        raise LocationError('ZIP lookup is temporarily unavailable. Please retry shortly.', 503) from None
    db.zip_cache.replace_one({'_id':code}, {'_id':code, 'coordinates':list(point),'city':str(place.get('place name') or '').upper() or None,'state':str(place.get('state abbreviation') or '').upper() or None, 'expires_at':now()+timedelta(days=90)}, upsert=True)
    return point

YARD_EXPR = {'$ifNull':['$yard_key',{'$ifNull':['$yard_number', {'$concat':[{'$ifNull':['$auction','']}, '|', {'$ifNull':['$zip','']}]}]}]}

def distance_settings(db):
    current=db.settings.find_one({'_id':'distances'})
    if current:return current
    db.settings.update_one({'_id':'distances'},{'$setOnInsert':{'refresh_days':7}},upsert=True)
    return db.settings.find_one({'_id':'distances'})

def distances(lots, db, query, origin_zip, force=False):
    import hashlib
    origin=resolve_zip(db,origin_zip)
    from geo_fast import cached_groups,touch_origin
    touch_origin(db,origin_zip,now())
    groups=cached_groups(lots,query,YARD_EXPR)
    yards={}
    for item in sorted(groups,key=lambda x:(-x['count'],str(x['_id'].get('zip') or ''))):yards.setdefault(item['_id']['yard'],item)
    overrides={x['_id']:x for x in db.yards.find({'_id':{'$in':list(yards)}})}
    cutoff=now()-timedelta(days=distance_settings(db)['refresh_days'])
    cached={x['yard_key']:x for x in db.yard_distances.find({'origin_zip':origin_zip,'yard_key':{'$in':list(yards)},'computed_at':{'$gt':cutoff}})} if not force else {}
    result={};points={};zips=set();fingerprints={};pending={}
    for key,item in yards.items():
        override=overrides.get(key,{})
        point=coordinates(override.get('latitude',item.get('lat')),override.get('longitude',item.get('lon')))
        code=item['_id'].get('zip') or ''
        fingerprint=hashlib.sha256(repr((origin,point,code)).encode()).hexdigest();fingerprints[key]=fingerprint
        if key in cached and cached[key]['geometry_fingerprint']==fingerprint:result[key]=cached[key]['distance_miles'];continue
        pending[key]=item
        if point:points[key]=point
        elif re.fullmatch('[0-9]{5}',code):zips.add(code)
    def lookup(code):
        try:return code,resolve_zip(db,code)
        except LocationError as exc:
            if exc.status==422:return code,None
            raise
    pool=ThreadPoolExecutor(max_workers=4);futures=[pool.submit(lookup,code) for code in sorted(zips)];zip_points={}
    try:
        for future in as_completed(futures):
            code,point=future.result();zip_points[code]=point
    finally:pool.shutdown(wait=True,cancel_futures=True)
    for key,item in pending.items():
        point=points.get(key) or zip_points.get(item['_id'].get('zip'))
        if not point:continue
        distance=haversine(origin,point);result[key]=distance
        identifier=hashlib.sha256((origin_zip+'|'+key).encode()).hexdigest()
        db.yard_distances.replace_one({'_id':identifier},{'_id':identifier,'origin_zip':origin_zip,'yard_key':key,'yard_zip':item['_id'].get('zip'),'distance_miles':distance,'geometry_fingerprint':fingerprints[key],'computed_at':now(),'approximate':key not in points},upsert=True)
    return result,len(yards)-len(result)

def refresh_distance_table(lots,db,saved):
    from refresh_service import mutex
    config=distance_settings(db);status=db.distance_control.find_one({'_id':'table'}) or {}
    if not status.get('requested') and status.get('next_run') and status['next_run']>now():return False
    with mutex(db,'distance-table-refresh',seconds=900) as token:
        if not token:return False
        origins=set(db.distance_origins.distinct('_id'))
        origins.update(u['preferences']['zip'] for u in db.users.find({'preferences.zip':{'$regex':'^[0-9]{5}$'}}))
        origins.update(s['criteria']['zip'] for s in saved.find({'criteria.zip':{'$regex':'^[0-9]{5}$'}}))
        failed=0
        for code in sorted(origins):
            try:distances(lots,db,{},code,force=True)
            except LocationError:failed+=1
        if failed:
            from site_events import record
            record(db,'worker_error','Distance table rebuild had faults',str(failed)+' origin lookups failed. Existing inventory and cached distances remain available.',source_id='distance:'+now().isoformat())
        instant=now();db.distance_control.replace_one({'_id':'table'},{'_id':'table','requested':False,'last_completed':instant,'next_run':instant+timedelta(days=config['refresh_days']),'origins':len(origins),'failed_origins':failed},upsert=True)
        return True


def matching_pipeline(lots,db,query,args):
    sort=args.get('sort','lot')
    geo=bool(args.get('zip') and ((float(args.get('radius') or 0)>0) or sort=='nearest'))
    if not geo:return [{'$match':query}],[]
    values,missing=distances(lots,db,query,args['zip'])
    radius=float(args['radius']) if args.get('radius') and float(args['radius'])>0 else None
    if radius is not None:values={k:v for k,v in values.items() if v<=radius}
    warnings=['Some yards have no usable location coordinates.'] if missing else []
    if not values and radius is not None:return [{'$match':{'_id':{'$in':[]}}}],warnings
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    indexed=metadata.get('yard_key_version')==1
    initial={'$and':[query,{'yard_key':{'$in':list(values)}}]} if indexed and radius is not None else query
    pipeline=[{'$match':initial},{'$set':{'_distance_yard':YARD_EXPR}}]
    if radius is not None and not indexed:pipeline.append({'$match':{'_distance_yard':{'$in':list(values)}}})
    distance={'$switch':{'branches':[{'case':{'$eq':['$_distance_yard',k]},'then':v} for k,v in values.items()],'default':None}} if values else None
    pipeline += [{'$set':{'distance_miles':distance}},
                 {'$set':{'_distance_unknown':{'$cond':[{'$eq':['$distance_miles',None]},1,0]}}},
                 {'$unset':'_distance_yard'}]
    return pipeline,warnings

def iter_matches(lots,db,criteria):
    from inventory import search
    from werkzeug.datastructures import MultiDict
    from vehicle_names import catalog
    from lot_archive import collection_for
    lots=collection_for(lots,criteria)
    args=MultiDict(criteria);query,_,_=search(args,identities=catalog(lots))
    pipeline,_=matching_pipeline(lots,db,query,args)
    return lots.aggregate(pipeline+[{'$project':{'_id':1,'year':1,'make':1,'model':1,'auction':1,'bin_price_event_id':1,'bin_price_changed_at':1,'city':1,'state':1,'price':1,'currency':1,'bin_price_before':1,'bin_price_change_amount':1,'bin_price_change_percent':1,'archive_event_id':1,'archived_at':1,'sale_date':1,'thumbnail_url':1,'sale_status':1,'listing_url':1,'country':1,'vehicle_type':1,'title_group':1,'details.Auction.Sale time (HHMM)':1,'details.Auction.Time Zone':1}}],allowDiskUse=True)

SCHEDULED_AUCTION = {'sale_date': {'$type': 'string', '$ne': ''}}


def auction_date_page(lots, query, projection, order, offset, size):
    """Keep pending auctions last using the existing date index."""
    scheduled = {'$and': [query, SCHEDULED_AUCTION]}
    rows = list(lots.find(scheduled, projection).sort(order).skip(offset).limit(size))
    if len(rows) < size:
        pending = {'$and': [query, {'$nor': [SCHEDULED_AUCTION]}]}
        pending_offset = max(0, offset - lots.count_documents(scheduled)) if offset and not rows else 0
        rows.extend(lots.find(pending, projection).sort(order).skip(pending_offset).limit(size - len(rows)))
    return rows


def search_results(lots, db, query, args, page, size, projection=None):
    sort=args.get('sort','lot')
    sorts={'lot':[('_id',1)],'nearest':[('_distance_unknown',1),('distance_miles',1),('_id',1)],'year_desc':[('year',-1),('_id',1)],'price_asc':[('price',1),('_id',1)],'sale_date':[('sale_date',1),('_id',1)],'odometer_asc':[('odometer',1),('_id',1)]}
    if args.get('reverse')=='true':sorts={key:[(field,direction if field=='_distance_unknown' else -direction) for field,direction in values] for key,values in sorts.items()}
    geo=bool(args.get('zip') and ((float(args.get('radius') or 0)>0) or sort=='nearest'))
    if not geo:
        metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
        excluded=metadata.get('search_excluded_ids')
        global_query={'_id':{'$nin':excluded}} if excluded else {}
        total=metadata['searchable_count'] if excluded is not None and query==global_query and 'searchable_count' in metadata else lots.count_documents(query)
        offset = (page - 1) * size
        if sort == 'sale_date':
            items = auction_date_page(lots, query, projection, sorts[sort], offset, size)
        else:
            items = list(lots.find(query, projection).sort(sorts[sort]).skip(offset).limit(size))
        warnings = []
        origin=args.get('distance_zip') or args.get('zip')
        if origin and items:
            try:values,missing=distances(lots,db,(query if args.get('zip') and args.get('radius')=='0' else {'_id':{'$in':[item['_id'] for item in items]}}),origin)
            except LocationError as exc:
                values={};missing=len(items);warnings.append(str(exc))
            for item in items:
                yard=item.get('yard_number') or (item.get('auction') or '')+'|'+(item.get('zip') or '')
                item['distance_miles']=values.get(yard)
            if missing:warnings.append('Some yards have no usable location coordinates; their distance is unavailable.')
        return items,total,warnings
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    if sort=='nearest' and metadata.get('yard_key_version')==1:
        from geo_fast import nearest_page,cached_groups
        values,missing=distances(lots,db,query,args['zip'])
        return nearest_page(lots,query,args,page,size,projection,values,missing,cached_groups(lots,query,YARD_EXPR))
    pipeline,warnings=matching_pipeline(lots,db,query,args)
    order = dict(sorts[sort])
    if sort == 'sale_date':
        pipeline.append({'$set': {'_auction_pending': {'$cond': [
            {'$and': [{'$eq': [{'$type': '$sale_date'}, 'string']}, {'$ne': ['$sale_date', '']}]},
            0, 1,
        ]}}})
        order = {'_auction_pending': 1, **order}
    pipeline.append({'$facet':{'items':[{'$sort':order},{'$skip':(page-1)*size},{'$limit':size}]+([{'$project':projection}] if projection else []), 'count':[{'$count':'total'}]}})
    data=next(lots.aggregate(pipeline,allowDiskUse=True))
    for item in data['items']:
        item.pop('_distance_unknown', None)
        item.pop('_auction_pending', None)
    return data['items'],data['count'][0]['total'] if data['count'] else 0,warnings


def radius_locations(lots, db, query, args):
    """Candidate cities before exclusions, using the same yard distances/radius."""
    if not args.get('zip') or float(args.get('radius') or 0)<=0:
        return []
    # The location picker describes the radius, independently of vehicle filters
    # or current city selections. Otherwise a selected/excluded city disappears.
    base={key:query[key] for key in ('state','$nor','_id') if key in query}
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    if metadata.get('yard_key_version')==1:
        from geo_fast import city_locations
        values,_=distances(lots,db,base,args['zip'])
        result=city_locations(lots,base,args,YARD_EXPR,values)
    else:
        pipeline,_=matching_pipeline(lots,db,base,args)
        pipeline += [{'$group':{'_id':{'city':'$city','state':'$state'},'distance_miles':{'$min':'$distance_miles'},'lots':{'$sum':1}}},
                     {'$sort':{'distance_miles':1,'_id.city':1,'_id.state':1}}]
        result=[{'city':x['_id']['city'],'state':x['_id']['state'],'distance_miles':round(x['distance_miles'],1),'lots':x['lots']}
                for x in lots.aggregate(pipeline) if x['_id'].get('city') and x.get('distance_miles') is not None]
    origin=db.zip_cache.find_one({'_id':args['zip']}) or {}
    if origin.get('city') and origin.get('state'):
        matching=next((item for item in result if item['city'].upper()==origin['city'].upper() and item['state']==origin['state']),None)
        if matching:matching['is_origin']=True
        else:result.insert(0,{'city':origin['city'].upper(),'state':origin['state'],'distance_miles':None,'lots':0,'is_origin':True})
        result.sort(key=lambda item:0 if item.get('is_origin') else 1)
    return result
