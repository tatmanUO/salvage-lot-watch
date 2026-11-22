"""Snapshot-aware, bounded reference cache; never persist user search text."""
from threading import Lock
import time

_cache={}
_lock=Lock()


def reference_data(lots):
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    key=(lots.full_name,metadata.get('published_at'))
    with _lock:
        cached=_cache.get(key)
        if cached and (metadata.get('published_at') or time.monotonic()-cached[0]<300):return cached[1]
        models=list(lots.aggregate([
            {'$group':{'_id':{'make':'$make','model':'$model_group'}}},
            {'$sort':{'_id.make':1,'_id.model':1}},{'$limit':30000}]))
        places=list(lots.aggregate([
            {'$group':{'_id':{'city':'$city','state':'$state','zip':'$zip'}}},
            {'$sort':{'_id.city':1,'_id.state':1,'_id.zip':1}},{'$limit':5000}]))
        from vehicle_names import catalog,name_key
        names=catalog(lots)
        canonical_names={field:{name_key(name):name for name in groups} for field,groups in names.items()}
        grouped_models={}
        for row in models:
            make=row['_id'].get('make');model=row['_id'].get('model')
            if not make or not model:continue
            pair=(canonical_names['make'].get(name_key(make),make),canonical_names['model'].get(name_key(model),model))
            grouped_models.setdefault(pair,set()).add(model)
        result={'makes':sorted(names['make']),
                'make_aliases':{raw:name for name,variants in names['make'].items() for raw in variants},
                'models':[{'make':make,'model':model,'aliases':sorted(variants)} for (make,model),variants in sorted(grouped_models.items())],
                'locations':[x['_id'] for x in places if x['_id'].get('city') and x['_id'].get('state')],
                'yards':sorted(v for v in lots.distinct('auction') if isinstance(v,str) and v)}
        from inventory import OPTION_FIELDS
        result['options']={key:sorted(value for value in lots.distinct(field) if isinstance(value,str) and value) for key,field in OPTION_FIELDS.items()}
        # Common punctuation/spelling aliases. Canonical values remain feed codes.
        aliases={'F150':['f 150'],'F250':['f 250'],'F350':['f 350'], 'MODEL 3':['model three'], 'MODEL X':['modelx']}
        for item in result['models']:item['aliases']=list(dict.fromkeys(item.get('aliases',[])+aliases.get(item['model'],[])))
        if len(_cache)>4:_cache.clear()
        _cache[key]=(time.monotonic(),result)
        return result
