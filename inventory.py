"""CSV boundary and reusable search validation; no exporter imports or network calls."""
import csv
import re
from decimal import Decimal, InvalidOperation

HEADERS = {'lot_number': 'Lot number', 'price': 'Buy-It-Now Price',
           'state': 'Location state', 'year': 'Year', 'make': 'Make',
           'model': 'Model Detail', 'city': 'Location city',
           'updated': 'Last Updated Time', 'thumbnail_url': 'Image Thumbnail',
           'gallery_url': 'Image URL', 'current_bid': 'High Bid =non-vix,Sealed=Vix',
           'estimated_value': 'Est. Retail Value', 'currency': 'Currency Code',
           'damage': 'Damage Description', 'odometer': 'Odometer',
           'odometer_brand': 'Odometer Brand', 'fuel': 'Fuel Type',
           'run_status': 'Runs/Drives', 'country': 'Location country',
           'title_type': 'Sale Title Type', 'title_state':'Sale Title State', 'condition_type': 'Lot Cond. Code',
           'zip': 'Location ZIP', 'vehicle_type': 'Vehicle Type',
           'model_group': 'Model Group', 'engine': 'Engine',
           'transmission': 'Transmission', 'drive': 'Drive', 'cylinders': 'Cylinders',
           'auction': 'Yard name', 'body_style': 'Body Style',
           'sale_date': 'Sale Date M/D/CY', 'sale_status':'Sale Status', 'color':'Color', 'make_offer':'Make-an-Offer Eligible', 'wholesale': 'Wholesale',
           'source_created': 'Create Date/Time', 'yard_number':'Yard number',
           'yard_lat':'Latitude', 'yard_lon':'Longitude'}

# Public filter keys map only to known scalar fields, never client operators.
EXACT_FILTERS = {key: key for key in ('state', 'make', 'title_type', 'condition_type',
    'vehicle_type', 'engine', 'transmission', 'fuel', 'drive', 'cylinders',
    'auction', 'city', 'body_style', 'run_status', 'sale_status','color','title_state','document_type')}
EXACT_FILTERS['model'] = 'model_group'
EXACT_FILTERS['title_group'] = 'title_group'
EXACT_FILTERS['damage'] = 'damage'
EXACT_FILTERS['currency'] = 'currency'
EXCLUSIONS = {'exclude_title_type': 'title_type', 'exclude_vehicle_type': 'vehicle_type',
              'exclude_damage': 'damage', 'exclude_title_group':'title_group', 'exclude_city':'city'}
OPTION_FIELDS = {**EXACT_FILTERS, 'damage': 'damage'}


def sale_date(value):
    from datetime import datetime
    if not value or value == '0':
        return None
    try:
        return datetime.strptime(value, '%Y%m%d').date().isoformat()
    except ValueError:
        return None



def clean(value):
    value = (value or '').strip()
    return None if value.lower() in ('', 'nan', 'none') else value


def number(value, integer=False):
    value = clean(value)
    if value is None:
        return None
    try:
        parsed = Decimal(value.replace('$', '').replace(',', ''))
        if not parsed.is_finite() or parsed < 0 or parsed > 10**9:
            raise ValueError('number outside supported range')
        if integer and parsed != parsed.to_integral_value():
            raise ValueError('expected integer')
        return int(parsed) if integer else float(parsed)
    except InvalidOperation as exc:
        raise ValueError('invalid number') from exc


def photo_url(value):
    """Use the original feed thumbnail; no gallery fetching, proxy or resizing."""
    from urllib.parse import urlsplit
    if not value:
        return None
    url = value if '://' in value else 'https://' + value.lstrip('/')
    parsed = urlsplit(url)
    if (parsed.scheme != 'https' or parsed.hostname != 'cs.copart.com'
            or parsed.username or parsed.password or not parsed.path.lower().endswith(('.jpg', '.jpeg', '.png', '.webp'))):
        return None
    return url


def gallery_url(value):
    from urllib.parse import urlsplit, urlunsplit
    if not value:return None
    parsed=urlsplit(value.strip())
    if parsed.scheme not in ('http','https') or parsed.hostname!='inventoryv2.copart.io' or parsed.username or parsed.password:return None
    if not parsed.path.startswith('/v1/lotImages/'):return None
    return urlunsplit(('https',parsed.netloc,parsed.path,parsed.query,''))


def read_csv(path, *, skip_invalid=False, stats=None):
    stats = stats if stats is not None else {}
    stats.update(rows_read=0, rows_skipped=0)
    with open(path, newline='', encoding='utf-8-sig') as source:
        reader = csv.DictReader(source)
        required = {HEADERS[k] for k in ('lot_number', 'price', 'state')}
        if not required.issubset(reader.fieldnames or []):
            raise ValueError('Missing required CSV headers: ' + ', '.join(sorted(required)))
        if len(set(reader.fieldnames)) != len(reader.fieldnames):
            raise ValueError('Duplicate CSV headers')
        for line, row in enumerate(reader, 2):
            stats['rows_read'] += 1
            try:
                if None in row or any(v is None for v in row.values()):
                    raise ValueError('wrong column count')
                item = {key: clean(row.get(header)) for key, header in HEADERS.items()}
                if not item['lot_number'] or (skip_invalid and not re.fullmatch('[0-9]+', item['lot_number'])):
                    raise ValueError('missing or invalid lot number')
                item['price'] = number(item['price'])
                item['year'] = number(item['year'], integer=True)
                for field in ('current_bid', 'estimated_value', 'odometer'):
                    try:
                        item[field] = number(item[field])
                    except ValueError:
                        item[field] = None  # sealed bids and nonnumeric optional context
                from locations import title_group
                item['title_group']=title_group(item['title_type'],item['title_state'])
                from document_types import document_type
                item['title_type']=(item['title_type'] or '').upper() or None
                item['title_state']=(item['title_state'] or '').upper() or None
                item['document_type']=document_type(item['title_type'],item['title_state'])
                item['make_offer']={'Y':True,'YES':True,'N':False,'NO':False}.get((item['make_offer'] or '').upper())
                item['details'] = detail_sections(row)
                item['thumbnail_url'] = photo_url(item['thumbnail_url'])
                item['gallery_url'] = gallery_url(item['gallery_url'])
                lot_id = item['lot_number']
                item['listing_url'] = ('https://www.copart.com/lot/' + lot_id
                    if item['country'] == 'USA' and lot_id.isdigit() else None)
                if (row.get('Transmission') or '').strip().upper() == 'NONE':
                    item['transmission'] = 'NONE'  # legitimate no-transmission category
                item['sale_date'] = sale_date(item['sale_date'])
                item['wholesale'] = {'Y': True, 'N': False}.get((item['wholesale'] or '').upper())
                raw_zip = item['zip'] or ''
                item['zip'] = raw_zip[:5] if re.fullmatch(r'[0-9]{5}(?:[ -][0-9]{4})?', raw_zip) else None
                item['model_group'] = item['model_group'] or item['model']
                for key in set(EXACT_FILTERS.values()) | {'damage'}:
                    if item[key]:
                        item[key] = item[key].upper()
                # MongoDB stores _id first; stable order makes reimports no-ops.
                item['yard_key']=item.get('yard_number') or (item.get('auction') or '')+'|'+(item.get('zip') or '')
                lot_number = item.pop('lot_number')
                yield {'_id': lot_number, **item}
            except ValueError as exc:
                if not skip_invalid:
                    raise ValueError(f'CSV row {line}: {exc}') from exc
                stats['rows_skipped'] += 1
                reasons = stats.setdefault('skip_reasons', {})
                reasons[str(exc)] = reasons.get(str(exc), 0) + 1


def choices(value):
    import json
    if not isinstance(value,str):raise ValueError('Choices must be text')
    if value.strip().startswith('['):
        try:values=json.loads(value)
        except ValueError as exc:raise ValueError('Invalid multiple-choice value') from exc
        if not isinstance(values,list):raise ValueError('Choices must be a list')
    else:values=value.split(',')
    if not 1<=len(values)<=20 or any(not isinstance(v,str) or not v.strip() or len(v.strip())>120 or any(ord(c)<32 for c in v) for v in values):
        raise ValueError('Choose up to 20 nonempty options')
    return list(dict.fromkeys(v.strip().upper() for v in values))


def relative_cutoff(count,period,clock=None):
    from datetime import datetime,timedelta,timezone
    from zoneinfo import ZoneInfo
    from calendar import monthrange
    instant=(clock or datetime.now(timezone.utc)).astimezone(ZoneInfo('America/Los_Angeles'))
    amount=int(count)
    if period in ('minutes','hours'):
        return (instant.astimezone(timezone.utc)-timedelta(**{period:amount})).isoformat()
    if period=='months':
        index=instant.year*12+instant.month-1-amount;year,month=divmod(index,12);month+=1
        cutoff=instant.replace(year=year,month=month,day=min(instant.day,monthrange(year,month)[1]))
    else:cutoff=instant-timedelta(days=amount*(7 if period=='weeks' else 1))
    return cutoff.astimezone(timezone.utc).isoformat()


def search(args, *, clock=None, identities=None):
    from datetime import date
    allowed = set(EXACT_FILTERS) | set(EXCLUSIONS) | {
        'lot_number','inventory','distance_zip', 'reverse', 'variant', 'keys', 'odometer_unit', 'radius', 'sort', 'year_min', 'year_max', 'price_min', 'price_max', 'odometer_min', 'odometer_max',
        'current_bid_min', 'current_bid_max', 'estimated_value_min', 'estimated_value_max',
        'price_min_exclusive','price_max_exclusive','current_bid_min_exclusive','current_bid_max_exclusive',
        'estimated_value_min_exclusive','estimated_value_max_exclusive','odometer_min_exclusive','odometer_max_exclusive',
        'bin_price_changed','bin_change_recent','bin_change_count','bin_change_period','bin_change_direction','bin_change_unit','bin_change_min','bin_change_max','bin_added_count','bin_added_period','buy_now_recent','added_count','added_period','has_sale_date', 'buy_now', 'make_offer', 'wholesale', 'newly_added', 'zip', 'sale_date_from', 'sale_date_to', 'page', 'page_size'}
    if set(args) - allowed or any(len(args.getlist(k)) != 1 for k in args):
        raise ValueError('Unknown or repeated parameter')
    if args.get('inventory','current') not in ('current','archived'):raise ValueError('Choose current or archived inventory')
    query = {}
    for key, field in EXACT_FILTERS.items():
        value = args.get(key, '').strip()
        if value:
            selected=choices(value)
            if identities and key in ('make','model'):
                from vehicle_names import expand
                selected=expand(selected,identities.get(key,{}))
            if key=='state' and any(not re.fullmatch('[A-Z]{2}',v) for v in selected):raise ValueError('Invalid state')
            query[field]=selected[0] if len(selected)==1 else {'$in':selected}
    for key, field in EXCLUSIONS.items():
        value=args.get(key,'').strip()
        if value:
            excluded={'$nin':choices(value)}
            if field in query:
                if isinstance(query[field],dict):excluded.update(query[field])
                else:excluded['$eq']=query[field]
            query[field]=excluded
    lot_number=args.get('lot_number','').strip()
    if lot_number:
        selected=choices(lot_number)
        if any(not re.fullmatch('[0-9]{1,20}',value) for value in selected):raise ValueError('Enter lot numbers using digits, separated by commas')
        query['_id']={'$in':selected}
    variant=args.get('variant','').strip()
    if variant:
        from vehicle_variants import VARIANTS
        selected=choices(variant)
        if any(v not in VARIANTS for v in selected):raise ValueError('Unknown vehicle variant')
        query.setdefault('$and',[]).append({'$or':[VARIANTS[v][1] for v in selected]})
    keys=args.get('keys','')
    if keys not in ('','present','absent','unknown'):raise ValueError('Invalid keys filter')
    if keys:query['details.Vehicle.Has Keys-Yes or No']={'present':'YES','absent':'NO','unknown':{'$nin':['YES','NO']}}[keys]
    unit=args.get('odometer_unit','')
    if unit not in ('','miles'):raise ValueError('Only US odometer miles are supported')
    if unit:query['country']='USA'
    for field in ('year', 'price', 'odometer', 'current_bid', 'estimated_value'):
        bounds = {}
        for suffix, operator in (('min', '$gte'), ('max', '$lte'), ('min_exclusive','$gt'), ('max_exclusive','$lt')):
            value = args.get(f'{field}_{suffix}', '').strip()
            if value:
                bounds[operator] = number(value, integer=field == 'year')
                if bounds[operator] is None:
                    raise ValueError(f'Invalid {field}')
        lows=[bounds[k] for k in ('$gte','$gt') if k in bounds]; highs=[bounds[k] for k in ('$lte','$lt') if k in bounds]
        if lows and highs and (max(lows)>min(highs) or max(lows)==min(highs) and ('$gt' in bounds or '$lt' in bounds)):
            raise ValueError(f'{field} minimum exceeds maximum')
        if bounds:
            query[field] = bounds
    for key in ('has_sale_date', 'buy_now', 'make_offer', 'wholesale', 'newly_added'):
        value = args.get(key, '')
        if value not in ('', 'true', 'false'):
            raise ValueError(f'{key} must be true or false')
        if value == 'true':
            if key == 'has_sale_date':query['sale_date']={'$type':'string','$ne':''}
            elif key == 'buy_now': query.setdefault('price', {})['$gt'] = 0
            elif key!='newly_added' or not args.get('added_period'): query[key] = True
    count=args.get('added_count','').strip();period=args.get('added_period','').strip()
    if count or period:
        if args.get('newly_added')!='true' or period not in ('minutes','hours','days','weeks','months') or not re.fullmatch('[0-9]{1,4}',count) or not 1<=int(count)<=3650:
            raise ValueError('Choose Newly added, a count of 1–3650, and minutes, hours, days, weeks or months')
        query['first_seen_at']={'$gte':relative_cutoff(count,period,clock)}
    recent=args.get('buy_now_recent','');bin_count=args.get('bin_added_count','').strip();bin_period=args.get('bin_added_period','').strip()
    if recent not in ('','true','false'):raise ValueError('buy_now_recent must be true or false')
    if recent=='true' or bin_count or bin_period:
        if recent!='true' or bin_period not in ('days','weeks','months') or not re.fullmatch('[0-9]{1,4}',bin_count) or not 1<=int(bin_count)<=3650:
            raise ValueError('Choose recent Buy It Now, a count of 1–3650, and days, weeks or months')
        query['buy_now_added_at']={'$gte':relative_cutoff(bin_count,bin_period,clock)}
        query.setdefault('price',{})['$gt']=0
    changed=args.get('bin_price_changed','')
    # Legacy time fields are inert unless the new explicit time-limit switch is on.
    change_keys=('bin_change_unit','bin_change_min')
    if changed not in ('','true','false'):raise ValueError('bin_price_changed must be true or false')
    if changed=='true' or any(args.get(key) for key in change_keys):
        if changed!='true':raise ValueError('Choose Buy It Now price reduced')
        unit=args.get('bin_change_unit','percent')
        if unit not in ('amount','percent'):raise ValueError('Invalid price-change measure')
        threshold=number(args.get('bin_change_min') or '0')
        if threshold is None:raise ValueError('Enter a valid change threshold')
        query.setdefault('price',{})['$gt']=0
        query['bin_price_change_amount']={'$lt':0}
        query['bin_price_change_percent_magnitude' if unit=='percent' else 'bin_price_change_magnitude']={'$gte':threshold}
    change_recent=args.get('bin_change_recent','')
    if change_recent not in ('','true','false'):raise ValueError('bin_change_recent must be true or false')
    if change_recent=='true':
        count=args.get('bin_change_count','').strip();period=args.get('bin_change_period','').strip()
        if changed!='true' or period not in ('minutes','hours','days','weeks') or not re.fullmatch('[0-9]{1,4}',count) or not 1<=int(count)<=3650:raise ValueError('Choose Price reduced, a count of 1–3650, and minutes, hours, days or weeks')
        query['bin_price_changed_at']={'$gte':relative_cutoff(count,period,clock)}
    distance_zip=args.get('distance_zip','').strip()
    if distance_zip and not re.fullmatch('[0-9]{5}',distance_zip):raise ValueError('Distance ZIP must contain five digits')
    zip_code = args.get('zip', '').strip()
    sort = args.get('sort', 'lot')
    if sort not in ('lot','nearest','year_desc','price_asc','sale_date','odometer_asc'):
        raise ValueError('Invalid sort order')
    if args.get('reverse','') not in ('','true','false'):raise ValueError('reverse must be true or false')
    radius = args.get('radius','').strip()
    if radius and (not re.fullmatch('[0-9]{1,4}',radius) or not 0<=int(radius)<=3000):
        raise ValueError('Radius must be 0–3000 miles (0 means no limit)')
    if (radius or sort=='nearest') and not zip_code:
        raise ValueError('Enter a ZIP code to use a radius or Nearest sort')
    if zip_code:
        if not re.fullmatch('[0-9]{5}', zip_code):
            raise ValueError('ZIP code must contain exactly five digits; distance search is not available')
        if not radius and sort!='nearest': query['zip'] = zip_code
    bounds = {}
    for key, operator in (('sale_date_from', '$gte'), ('sale_date_to', '$lte')):
        value = args.get(key, '').strip()
        if value:
            if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}', value):
                raise ValueError('Sale dates must use YYYY-MM-DD')
            try: date.fromisoformat(value)
            except ValueError as exc: raise ValueError('Invalid sale date') from exc
            bounds[operator] = value
    if len(bounds) == 2 and bounds['$gte'] > bounds['$lte']:
        raise ValueError('Sale start date exceeds end date')
    if bounds: query.setdefault('sale_date',{}).update(bounds)
    def positive(key, default, maximum):
        value = args.get(key, str(default))
        if not re.fullmatch(r'[0-9]{1,7}', value) or not 1 <= int(value) <= maximum:
            raise ValueError(f'{key} must be between 1 and {maximum}')
        return int(value)
    if identities is not None and '_excluded_ids' in identities:
        if identities['_excluded_ids']:query.setdefault('_id',{})['$nin']=identities['_excluded_ids']
    else:
        query['$nor'] = [{field:{'$regex':r'\bINCOMPLETE\b','$options':'i'}}
                         for field in ('make','model','model_group','details.Vehicle.Trim')]
    return query, positive('page', 1, 1000000), positive('page_size', 20, 100)


def saved_criteria(value):
    """Use the exact inventory validator; never persist pagination or operators."""
    class FilterArgs(dict):
        def getlist(self,key):return [self[key]]
    if not isinstance(value, dict) or any(not isinstance(v, str) for v in value.values()):
        raise ValueError('criteria must be an object of string filter values')
    search(FilterArgs(value))
    criteria = {k: v.strip() for k, v in value.items()
                if k not in ('page','page_size','distance_zip','bin_change_direction','bin_change_max') and (k not in ('bin_change_count','bin_change_period') or value.get('bin_change_recent')=='true') and v.strip()}
    import json
    for key in set(EXACT_FILTERS) | set(EXCLUSIONS) | {'lot_number'}:
        if key in criteria:
            values=choices(criteria[key])
            criteria[key]=json.dumps(values,ensure_ascii=False) if len(values)>1 or any(',' in v for v in values) else values[0]
    return criteria


DETAIL_SECTIONS = {
 'Vehicle': ['VIN','Vehicle Type','Year','Make','Model Group','Model Detail','Trim','Body Style','Color','Engine','Cylinders','Transmission','Drive','Fuel Type','Odometer','Odometer Brand','Has Keys-Yes or No'],
 'Condition and damage':['Damage Description','Secondary Damage','Runs/Drives','Lot Cond. Code','AutoGrade','Announcements','Special Note'],
 'Title':['Sale Title State','Sale Title Type'],
 'Auction':['Lot number','Yard number','Yard name','Sale Date M/D/CY','Day of Week','Sale time (HHMM)','Time Zone','Item#','Sale Status','Sale Light','Grid/Row'],
 'Pricing':['High Bid =non-vix,Sealed=Vix','Buy-It-Now Price','Est. Retail Value','Repair cost','Currency Code','Make-an-Offer Eligible','Wholesale','Rentals','Seller Name'],
 'Yard':['Location city','Location state','Location ZIP','Location country','Offsite Address1','Offsite State','Offsite City','Offsite Zip'],
 'Source metadata':['Last Updated Time','Create Date/Time']}

def detail_sections(row):
    return {group:{label:clean(row.get(label)) for label in fields if clean(row.get(label)) is not None}
            for group,fields in DETAIL_SECTIONS.items()}
