"""Validated last-search parameters; no expiration or destructive account side effects."""
from datetime import datetime,timezone
from urllib.parse import parse_qsl,urlencode
from werkzeug.datastructures import MultiDict
from inventory import search

def validate(value):
    if not isinstance(value,str) or len(value)>12000 or not value.startswith('?') or '#' in value:raise ValueError('Provide a local search query')
    pairs=parse_qsl(value[1:],keep_blank_values=True,max_num_fields=100)
    args=MultiDict(pairs)
    if any(len(args.getlist(key))!=1 for key in args):raise ValueError('Repeated search parameters are not allowed')
    view=args.pop('view',None)
    if view is not None and view not in ('list','grid'):raise ValueError('Choose list or grid view')
    search(args)
    if view:args['view']=view
    return {'url':'?'+urlencode(sorted(args.items())),'updated_at':datetime.now(timezone.utc).isoformat()}
