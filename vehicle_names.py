"""Snapshot-derived make/model spellings. Never fuzzy-merge distinct identities."""
import re
import time
import unicodedata
from threading import Lock

_cache={}
_lock=Lock()
PREFERRED={'SKIDOO':'SKI DOO','SEADOO':'SEA DOO'}

def name_key(value):
    # Only spacing/hyphens vary. Keep !, &, /, digits and trim words significant.
    return re.sub(r'[\s\-‐‑–—]+','',unicodedata.normalize('NFKC',value).upper())


def group_names(counts):
    groups={}
    for name,count in counts.items():
        if isinstance(name,str) and name.strip():groups.setdefault(name_key(name),{})[name]=count
    result={}
    for key,names in groups.items():
        preferred=PREFERRED.get(key)
        canonical=preferred if preferred in names else min(names,key=lambda value:(-names[value],value))
        result[canonical]=sorted(names)
    return result


def catalog(lots):
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    cache_key=(lots.full_name,metadata.get('published_at'),metadata.get('search_optimized_at'))
    with _lock:
        cached=_cache.get(cache_key)
        if cached and (metadata.get('published_at') or time.monotonic()-cached[0]<60):return cached[1]
        result={}
        for field,source in [('make','make'),('model','model_group')]:
            rows=lots.aggregate([{'$group':{'_id':'$'+source,'count':{'$sum':1}}}])
            result[field]=group_names({row['_id']:row['count'] for row in rows if isinstance(row['_id'],str)})
        if 'search_excluded_ids' in metadata:result['_excluded_ids']=metadata['search_excluded_ids']
        if len(_cache)>8:_cache.clear()
        _cache[cache_key]=(time.monotonic(),result)
        return result


def expand(values,groups):
    aliases={name_key(name):variants for name,variants in groups.items()}
    return list(dict.fromkeys(raw for value in values for raw in aliases.get(name_key(value),[value])))


def canonical(value,groups):
    names={name_key(name):name for name in groups}
    return names.get(name_key(value),value)
