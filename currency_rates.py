"""Shared reference-rate cache. Conversion never modifies inventory or alert matching."""
from datetime import date,timedelta
import json
import math
from urllib.request import urlopen,Request
from flask import g,jsonify,request
from accounts import now,require_user
from refresh_service import mutex

CURRENCIES=[('USD','US dollar'),('CAD','Canadian dollar'),('MXN','Mexican peso'),('EUR','Euro'),('GBP','British pound'),('CHF','Swiss franc'),('PLN','Polish zloty'),('UAH','Ukrainian hryvnia'),('GEL','Georgian lari'),('AED','UAE dirham'),('SAR','Saudi riyal'),('JPY','Japanese yen'),('KRW','South Korean won'),('CNY','Chinese yuan'),('INR','Indian rupee'),('AUD','Australian dollar'),('NZD','New Zealand dollar'),('BRL','Brazilian real'),('COP','Colombian peso'),('NGN','Nigerian naira')]
CODES={code for code,_ in CURRENCIES}
URL='https://api.frankfurter.dev/v2/rates?base=USD&quotes='+','.join(code for code,_ in CURRENCIES if code!='USD')

def settings(db):
    return {'interval_minutes':60,**(db.currency_settings.find_one({'_id':'reference'}) or {})}

def fetch_rates():
    with urlopen(Request(URL,headers={'Accept':'application/json','User-Agent':'SalvageLotWatch/1.0'}),timeout=15) as response:
        rows=json.loads(response.read(1000000))
    rates={'USD':1};dates={}
    if not isinstance(rows,list):raise ValueError('Invalid rate table')
    for row in rows:
        if row.get('base')!='USD' or row.get('quote') not in CODES:continue
        value=row.get('rate');day=date.fromisoformat(row['date'])
        if isinstance(value,bool) or not isinstance(value,(int,float)) or not math.isfinite(value) or value<=0 or day>now().date():raise ValueError('Invalid reference rate')
        rates[row['quote']]=value;dates[row['quote']]=day.isoformat()
    if set(rates)!=CODES:raise ValueError('Incomplete rate table')
    return rates,dates

def refresh(db,fetcher=fetch_rates):
    config=settings(db);instant=now()
    if config.get('next_attempt_at') and config['next_attempt_at']>instant:return False
    with mutex(db,'currency-rates',seconds=60) as token:
        if not token:return False
        config=settings(db)
        if config.get('next_attempt_at') and config['next_attempt_at']>instant:return False
        db.currency_settings.update_one({'_id':'reference'},{'$set':{'last_attempt_at':instant,'next_attempt_at':instant+timedelta(minutes=config['interval_minutes'])}},upsert=True)
        try:
            rates,dates=fetcher()
            db.currency_tables.replace_one({'_id':'latest'},{'_id':'latest','rates':rates,'dates':dates,'fetched_at':now()},upsert=True)
            db.currency_settings.update_one({'_id':'reference'},{'$set':{'last_success_at':now(),'error':None}})
            return True
        except Exception:
            db.currency_settings.update_one({'_id':'reference'},{'$set':{'error':'Frankfurter could not provide a complete rate table. Last successful rates are retained.','next_attempt_at':instant+timedelta(minutes=min(15,config['interval_minutes']))}})
            return False

def public_table(db):
    table=db.currency_tables.find_one({'_id':'latest'},{'_id':0}) or {'rates':{'USD':1},'dates':{},'fetched_at':None}
    return {**table,'currencies':[{'code':code,'name':name} for code,name in CURRENCIES],'selected':(g.user or {}).get('display_currency','USD'),'provider':'Frankfurter','documentation':'https://frankfurter.dev/','error':settings(db).get('error')}

def register(app,db_getter):
    @app.get('/api/currencies')
    def currencies():return jsonify(public_table(db_getter()))

    @app.put('/api/preferences/currency')
    @require_user()
    def save_currency():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'currency'} or not isinstance(body['currency'],str) or body['currency'] not in CODES:return jsonify(error='Choose a supported currency'),400
        db_getter().users.update_one({'_id':g.user['_id']},{'$set':{'display_currency':body['currency']}})
        return jsonify(currency=body['currency'])

    @app.get('/api/admin/currencies')
    @require_user(admin=True)
    def currency_status():
        config=settings(db_getter());config.pop('_id',None)
        return jsonify(settings=config,table=public_table(db_getter()),endpoint=URL)

    @app.put('/api/admin/currencies')
    @require_user(admin=True)
    def currency_settings():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'interval_minutes'} or type(body['interval_minutes']) is not int or not 15<=body['interval_minutes']<=10080:return jsonify(error='Choose an interval from 15 to 10,080 minutes'),400
        db=db_getter();config=settings(db)
        next_attempt=max(now(),(config.get('last_attempt_at') or now())+timedelta(minutes=body['interval_minutes']))
        db.currency_settings.update_one({'_id':'reference'},{'$set':{**body,'next_attempt_at':next_attempt}},upsert=True)
        db.audit.insert_one({'at':now(),'actor':g.user['_id'],'action':'currency_refresh_settings','changes':body})
        return jsonify(interval_minutes=body['interval_minutes'])
