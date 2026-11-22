"""Lazy, indexed filter choices scoped by every other selected search filter."""
import time
from werkzeug.datastructures import MultiDict
from inventory import OPTION_FIELDS,EXCLUSIONS,search
from vehicle_names import catalog,canonical
from runtime_cache import Cache

_cache=Cache(512)

def options_for(lots,db,args):
    if len(args.getlist('field'))!=1:raise ValueError('Choose one suggestion field')
    field=args['field']
    if field not in OPTION_FIELDS and field!='year':raise ValueError('Unknown suggestion field')
    criteria=MultiDict((key,value) for key,values in args.lists() if key!='field' for value in values)
    identities=catalog(lots)
    # Validate the complete request before omitting a facet's own selection.
    search(criteria,identities=identities)
    if field=='year':
        for key in ('year_min','year_max'):criteria.poplist(key)
    else:
        criteria.poplist(field)
        for key,source in EXCLUSIONS.items():
            if source==OPTION_FIELDS[field]:criteria.poplist(key)
    query,_,_=search(criteria,identities=identities)
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    relative=any(criteria.get(key)=='true' for key in ('newly_added','buy_now_recent','bin_change_recent'))
    key=(lots.full_name,db.name,metadata.get('published_at'),metadata.get('search_optimized_at'),field,tuple(sorted(criteria.items())),int(time.time()//60) if relative else 0)
    def build():
        source='year' if field=='year' else OPTION_FIELDS[field]
        from geo import matching_pipeline
        if criteria.get('zip') and float(criteria.get('radius') or 0)>0:
            pipeline,_=matching_pipeline(lots,db,query,criteria)
            values=[row['_id'] for row in lots.aggregate(pipeline+[{'$group':{'_id':'$'+source}}],allowDiskUse=True)]
        else:values=lots.distinct(source,query)
        if field=='year':return sorted((v for v in values if isinstance(v,int) and not isinstance(v,bool) and 1886<=v<=2100),reverse=True)
        values={v for v in values if isinstance(v,str) and v.strip()}
        if field in ('make','model'):values={canonical(value,identities[field]) for value in values}
        if field=='cylinders':return sorted(values,key=lambda v:(not v.isdigit(),int(v) if v.isdigit() else 0,v))
        return sorted(values)
    return {field:_cache.get(key,build,seconds=60 if relative else 300) if metadata.get('published_at') else build()}
