"""Indexes and exact, snapshot-derived exclusions; never change source records."""
from datetime import datetime,timezone
from pymongo import IndexModel

EXCLUDED_FIELDS=('make','model','model_group','details.Vehicle.Trim')
EXCLUDED={'$or':[{field:{'$regex':r'\bINCOMPLETE\b','$options':'i'}} for field in EXCLUDED_FIELDS]}
YARD_KEY={'$ifNull':['$yard_number',{'$concat':[{'$ifNull':['$auction','']},'|',{'$ifNull':['$zip','']}]}]}
INDEXES=[ [('state',1),('_id',1)], [('make',1),('year',1),('_id',1)],
          [('make',1),('model_group',1),('_id',1)], [('zip',1),('_id',1)],
          [('sale_date',1),('_id',1)], [('year',-1),('_id',1)],
          [('price',1),('_id',1)], [('odometer',1),('_id',1)],
          [('make',1),('year',-1),('_id',1)], [('state',1),('year',-1),('_id',1)], [('state',1),('price',1),('_id',1)],
          [('yard_key',1),('_id',1)], [('first_seen_at',1),('_id',1)],[('bin_price_changed_at',1),('_id',1)] ]

def prepare(collection):
    collection.update_many({'yard_key':{'$exists':False}},[{'$set':{'yard_key':YARD_KEY}}])
    collection.create_indexes([IndexModel(fields) for fields in INDEXES])
    excluded=[row['_id'] for row in collection.find(EXCLUDED,{'_id':1}).limit(1001)]
    result={'search_optimized_at':datetime.now(timezone.utc).isoformat(),'yard_key_version':1}
    # Keep unusually dirty feeds correct without an unbounded metadata document.
    if len(excluded)<=1000:
        result.update(search_excluded_ids=excluded,searchable_count=collection.count_documents({})-len(excluded))
    return result
