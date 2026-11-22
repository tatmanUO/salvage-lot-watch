"""Indexed geographic pages using exact snapshot yard counts and stable lot ties."""
import json
from runtime_cache import Cache

_groups=Cache(256)
_cities=Cache(64)
_origins=Cache(256)

def cached_groups(lots,query,expression):
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    def build():return list(lots.aggregate([{'$match':query},{'$group':{'_id':{'yard':expression,'zip':'$zip'},'count':{'$sum':1},'lat':{'$first':'$yard_lat'},'lon':{'$first':'$yard_lon'}}}]))
    if not metadata.get('published_at'):return build()
    return _groups.get((lots.full_name,metadata['published_at'],metadata.get('search_optimized_at'),json.dumps(query,sort_keys=True,default=str)),build,seconds=600)

def touch_origin(db,code,instant):
    def save():db.distance_origins.update_one({'_id':code},{'$set':{'last_used':instant}},upsert=True);return True
    return _origins.get((db.name,code),save,seconds=60)

def nearest_page(lots,query,args,page,size,projection,values,missing,groups):
    radius=int(args.get('radius') or 0);reverse=args.get('reverse')=='true'
    counts={}
    for group in groups:
        yard=group['_id']['yard'];counts[yard]=counts.get(yard,0)+group['count']
    buckets={}
    for yard,count in counts.items():
        distance=values.get(yard)
        if radius and (distance is None or distance>radius):continue
        buckets.setdefault(distance,[]).append(yard)
    ordering=sorted((distance for distance in buckets if distance is not None),reverse=reverse)
    if None in buckets:ordering.append(None)
    total=sum(counts[yard] for keys in buckets.values() for yard in keys);offset=(page-1)*size;items=[]
    for distance in ordering:
        keys=buckets[distance];count=sum(counts[yard] for yard in keys)
        if offset>=count:offset-=count;continue
        criteria={'$and':[query,{'yard_key':{'$in':keys}}]}
        found=list(lots.find(criteria,projection).sort('_id',-1 if reverse else 1).skip(offset).limit(size-len(items)))
        for item in found:item['distance_miles']=distance
        items.extend(found);offset=0
        if len(items)>=size:break
    return items,total,['Some yards have no usable location coordinates.'] if missing else []

def city_locations(lots,query,args,expression,values):
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    def build():return list(lots.aggregate([{'$match':query},{'$group':{'_id':{'yard':expression,'city':'$city','state':'$state'},'lots':{'$sum':1}}}]))
    key=(lots.full_name,metadata.get('published_at'),metadata.get('search_optimized_at'),json.dumps(query,sort_keys=True,default=str))
    groups=_cities.get(key,build,seconds=600) if metadata.get('published_at') else build()
    radius=int(args.get('radius') or 0);cities={}
    for group in groups:
        place=group['_id'];distance=values.get(place['yard'])
        if not place.get('city') or distance is None or (radius and distance>radius):continue
        city=cities.setdefault((place['city'],place.get('state')),dict(city=place['city'],state=place.get('state'),distance_miles=distance,lots=0))
        city['distance_miles']=min(city['distance_miles'],distance);city['lots']+=group['lots']
    result=sorted(cities.values(),key=lambda item:(item['distance_miles'],item['city'],item.get('state') or ''))
    return [{**item,'distance_miles':round(item['distance_miles'],1)} for item in result]
