"""Decimal-based estimates from the checked-in, sourced Copart US fee bands."""
from decimal import Decimal,InvalidOperation,ROUND_HALF_UP
import json
from pathlib import Path
from flask import g,jsonify,request
from accounts import require_user

DATA=json.loads((Path(__file__).parent/'data/copart-fees-us.json').read_text())
DEFAULTS={'buyer':'public','payment':'non_secure','bid':'prebid','title_delivery':'usps'}
ACCOUNT_DEFAULTS={**DEFAULTS,'title_mode':'auto','vehicle_mode':'auto','tax':'0','transport':'0','broker':'0','financing':False}
CHOICES={'buyer':('public','licensed_standard','licensed_preferred'),'payment':('secure','non_secure'),'bid':('prebid','live'),'title_delivery':('usps','fedex','pickup','none')}

def validate_preferences(value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULTS) or any(value[key] not in choices for key,choices in CHOICES.items()):raise ValueError('Choose valid buyer, payment, bidding and title-delivery options')
    return value.copy()

def validate_account_preferences(value):
    if not isinstance(value,dict) or set(value)-set(ACCOUNT_DEFAULTS) or not set(DEFAULTS)<=set(value):raise ValueError('Choose valid fee calculator settings')
    result={**ACCOUNT_DEFAULTS,**value}
    validate_preferences({key:result[key] for key in DEFAULTS})
    if result['title_mode'] not in ('auto','clean','non_clean') or result['vehicle_mode'] not in ('auto','standard','heavy'):raise ValueError('Choose valid title and vehicle categories')
    if type(result['financing']) is not bool:raise ValueError('Choose whether affiliated financing applies')
    for key in ('tax','transport','broker'):result[key]=str(amount(result[key]))
    return result

def amount(value):
    if isinstance(value,bool) or not isinstance(value,(str,int,float)) or len(str(value))>32:raise ValueError('Enter a valid purchase amount')
    try:result=Decimal(str(value))
    except InvalidOperation:raise ValueError('Enter a valid purchase amount') from None
    if not result.is_finite() or not 0<=result<=1000000000 or result.as_tuple().exponent < -2:raise ValueError('Use a nonnegative amount with up to two decimals')
    return result

def cents_fee(price,rows):
    cents=int(price*100)
    row=next((row for row in rows if row['min_cents']<=cents and (row['max_cents'] is None or cents<=row['max_cents'])),None)
    if row is None:raise ValueError('No verified fee band for this price')
    return (price*Decimal(row['rate'])).quantize(Decimal('.01'),rounding=ROUND_HALF_UP) if row['rate'] is not None else Decimal(row['flat_cents'])/100

def calculate(body):
    if not isinstance(body,dict) or set(body)-{'price','buyer','payment','bid','title_delivery','title','vehicle','country','currency','tax','transport','broker','financing'}:raise ValueError('Provide valid fee calculator options')
    settings=validate_preferences({key:body.get(key,default) for key,default in DEFAULTS.items()})
    if body.get('country')!='USA' or body.get('currency')!='USD':raise ValueError('This verified calculator currently covers U.S. lots priced in USD only')
    title=body.get('title','non_clean');vehicle=body.get('vehicle','standard')
    if title not in ('clean','non_clean') or vehicle not in ('standard','heavy'):raise ValueError('Choose clean/non-clean title and standard/heavy vehicle. CrashedToys has a separate schedule.')
    if type(body.get('financing',False)) is not bool:raise ValueError('Choose whether affiliated financing applies')
    price=amount(body.get('price'));buyer=settings['buyer'];payment=settings['payment'];bid=settings['bid']
    buyer_fee=cents_fee(price,DATA['schedules'][':'.join([buyer,title,vehicle,payment])]);virtual=cents_fee(price,DATA['schedules'][':'.join([buyer,title,bid])])
    fees=[('Buyer fee',buyer_fee),('Virtual bid fee',virtual),('Gate fee',Decimal(DATA['gate_cents'][title])/100),('Environmental fee',Decimal(DATA['environmental_cents'])/100),('Title delivery / handling (one title)',Decimal(DATA['title_cents'][settings['title_delivery']])/100)]
    if body.get('financing'):fees.append(('Copart-affiliated financing fee',Decimal('69')))
    extras=[('Sales tax (entered by you)',amount(body.get('tax',0))),('Transport (entered by you)',amount(body.get('transport',0))),('Broker / other fees (entered by you)',amount(body.get('broker',0)))]
    total_fees=sum((v for _,v in fees),Decimal(0));total_extras=sum((v for _,v in extras),Decimal(0));source=next(row for row in DATA['sources'] if row['buyer']==buyer)
    return {'price':float(price),'fees':[{'label':label,'amount':float(value)} for label,value in fees],'extras':[{'label':label,'amount':float(value)} for label,value in extras if value], 'fee_total':float(total_fees),'subtotal':float(price+total_fees),'total':float(price+total_fees+total_extras),'verified_at':DATA['verified_at'],'source':source['url'],'currency':'USD','settings':settings}

def register(app,db_getter):
    @app.get('/api/fee-settings')
    def fee_settings():return jsonify(settings={**ACCOUNT_DEFAULTS,**((g.user or {}).get('fee_preferences') or {})},account=bool(g.user))
    @app.put('/api/fee-settings')
    @require_user()
    def save_fee_settings():
        try:value=validate_account_preferences(request.get_json(silent=True))
        except (ValueError,TypeError):return jsonify(error='Choose valid fee calculator settings'),400
        db_getter().users.update_one({'_id':g.user['_id']},{'$set':{'fee_preferences':value}})
        return jsonify(settings=value)
    @app.post('/api/fee-estimate')
    def fee_estimate():
        try:return jsonify(calculate(request.get_json(silent=True)))
        except (ValueError,TypeError,InvalidOperation) as exc:return jsonify(error=str(exc)),400
