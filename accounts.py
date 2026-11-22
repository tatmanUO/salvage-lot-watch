"""Opaque server sessions, scrypt passwords, account preferences and safe events."""
from datetime import datetime, timedelta, timezone
from functools import wraps
import hashlib
import os
import re
import secrets
import uuid
from flask import g, jsonify, request
from pymongo.errors import DuplicateKeyError
from pymongo import ReturnDocument
from werkzeug.security import generate_password_hash, check_password_hash

from runtime_cache import Cache
_activity_cache=Cache(4096)
COOKIE = 'slw_session'
def now(): return datetime.now(timezone.utc)
def digest(value): return hashlib.sha256(value.encode()).hexdigest()

def public_user(user):
    if not user: return None
    return {k:user.get(k) for k in ('_id','email','role','active','created_at','last_activity','last_view','last_signin_at')}

def initialize(db):
    db.users.create_index('email',unique=True)
    db.sessions.create_index('expires_at',expireAfterSeconds=0)
    db.auth_limits.create_index('expires_at',expireAfterSeconds=0)
    db.events.create_index([('at',1),('kind',1)])

def session_start(db, uid=None, password_version=0):
    token = secrets.token_urlsafe(32)
    item = {'_id':digest(token),'uid':uid,'guest':'guest:'+uuid.uuid4().hex,
            'created_at':now(),'password_version':password_version,'csrf':secrets.token_urlsafe(32),'expires_at':now()+timedelta(days=7)}
    db.sessions.insert_one(item)
    g.site_session = item; g.session_cookie = token
    return item

def identity(db):
    token = request.cookies.get(COOKIE,'')
    item = db.sessions.find_one({'_id':digest(token),'expires_at':{'$gt':now()}}) if token else None
    g.user = None; g.site_session = item
    if item and item.get('uid'):
        g.user = db.users.find_one({'_id':item['uid'],'active':True})
        if not g.user or g.user.get('password_version',0)!=item.get('password_version',0):
            g.user=None
            db.sessions.delete_one({'_id':item['_id']}); g.site_session = None
    if request.path.startswith('/api/') and request.path!='/api/health' and not g.site_session: session_start(db)
    if not g.user and token and g.site_session and g.site_session['_id']==digest(token) and request.path=='/api/session':g.session_cookie=token
    if g.user:
        def record_activity():
            db.events.update_one({'_id':'active:'+g.user['_id']+':'+now().date().isoformat()},{'$setOnInsert':{'kind':'active','account_id':g.user['_id'],'at':now()}},upsert=True)
            db.users.update_one({'_id':g.user['_id'],'$or':[{'last_activity':{'$lt':now()-timedelta(minutes=1)}},{'last_activity':None}]},{'$set':{'last_activity':now()}})
            return True
        _activity_cache.get((db.name,g.user['_id'],now().date()),record_activity,seconds=60)

def owner(): return g.user['_id'] if g.user else g.site_session['guest']

def require_user(admin=False):
    def decorator(fn):
        @wraps(fn)
        def wrapped(*args,**kwargs):
            if not g.user: return jsonify(error='Sign in to continue.'),401
            if admin and g.user['role']!='admin': return jsonify(error='Administrator access required.'),403
            return fn(*args,**kwargs)
        return wrapped
    return decorator

def event(db, kind):
    if kind not in ('search','detail','saved_search'): return
    db.events.insert_one({'kind':kind,'at':now(),'account_id':g.user['_id'] if g.user else None})

def preference_values(value):
    if not isinstance(value,dict) or set(value)-{'view','zip','radius','sort','page_size'}:
        raise ValueError('Unsupported preferences')
    result = dict(value)
    if 'view' in result and result['view'] not in ('grid','list'): raise ValueError('Choose Grid or List')
    if 'zip' in result and (not isinstance(result['zip'],str) or result['zip'] and not re.fullmatch('[0-9]{5}',result['zip'])): raise ValueError('Default ZIP must contain five digits')
    if 'radius' in result and (type(result['radius']) is not int or not 0<=result['radius']<=3000): raise ValueError('Default radius must be 0–3000 miles')
    if 'sort' in result and result['sort'] not in ('lot','nearest','year_desc','price_asc','sale_date','odometer_asc'): raise ValueError('Invalid default sort')
    if 'page_size' in result and (type(result['page_size']) is not int or result['page_size'] not in (2,12,24,48,100)): raise ValueError('Unsupported page size')
    if result.get('sort')=='nearest' and not result.get('zip'):
        raise ValueError('Set a default ZIP for Nearest sorting')
    return result

def credentials(body):
    if not isinstance(body,dict) or set(body)!={'email','password'}: raise ValueError('Provide email and password')
    email,password=body['email'],body['password']
    if not isinstance(email,str) or len(email)>254 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',email.strip()): raise ValueError('Enter a valid email address')
    password_value(password)
    return email.strip().lower(),password

def password_value(value):
    if not isinstance(value,str) or not 12<=len(value)<=256:raise ValueError('Use a password of 12–256 characters')
    return value

def replace_password(db,user,password,keep_session=None):
    """A version also revokes sign-ins that raced with this password change."""
    password_value(password)
    if check_password_hash(user['password_hash'],password):raise ValueError('Choose a different password')
    updated=db.users.find_one_and_update({'_id':user['_id'],'password_hash':user['password_hash']},{'$set':{'password_hash':generate_password_hash(password,method='scrypt'),'password_changed_at':now()},'$inc':{'password_version':1}},return_document=ReturnDocument.AFTER)
    if not updated:raise ValueError('This account changed. Reload and try again.')
    query={'uid':user['_id']}
    if keep_session:
        query['_id']={'$ne':keep_session}
        db.sessions.update_one({'_id':keep_session,'uid':user['_id']},{'$set':{'password_version':updated['password_version']}})
    db.sessions.delete_many(query)
    return updated

def throttle(db, email):
    # Not analytics: only a salted hash and attempt count, expiring in 15 minutes.
    bucket = int(now().timestamp()//900)
    key = digest(os.getenv('SESSION_SECRET','local')+(request.remote_addr or '')+str(bucket))
    item=db.auth_limits.find_one_and_update({'_id':key},{'$inc':{'attempts':1},'$set':{'expires_at':now()+timedelta(minutes=20)}},upsert=True,return_document=True)
    return item['attempts']<=30

def register_routes(app, db_getter, saved_getter):
    @app.get('/api/session')
    def session_info():
        return jsonify(user=public_user(g.user),csrf=g.site_session['csrf'],preferences=(g.user or {}).get('preferences',{}),last_search=(g.user or {}).get('last_search'))

    @app.post('/api/auth/<action>')
    def authentication(action):
        db = db_getter()
        if action=='signout':
            db.sessions.delete_one({'_id':g.site_session['_id']}); session_start(db)
            return jsonify(user=None,csrf=g.site_session['csrf'],preferences={})
        if action not in ('signup','signin'): return jsonify(error='Unknown account action'),404
        try: email,password=credentials(request.get_json(silent=True))
        except ValueError as exc: return jsonify(error=str(exc)),400
        if not throttle(db,email): return jsonify(error='Too many attempts. Please wait 15 minutes.'),429
        initialize(db)
        if action=='signup':
            user={'_id':uuid.uuid4().hex,'email':email,'password_hash':generate_password_hash(password,method='scrypt'),
                  'role':'user','active':True,'created_at':now(),'last_activity':now(),'preferences':{}}
            try: db.users.insert_one(user)
            except DuplicateKeyError: return jsonify(error='An account already exists for that email.'),409
            from site_events import record
            record(db,'new_account','New account registered','A new user account was created. Review Users in the admin panel.',source_id=user['_id'])
        else:
            user=db.users.find_one({'email':email})
            valid=check_password_hash(user['password_hash'] if user else generate_password_hash('unused-password'),password)
            if not user or not valid or not user.get('active'): return jsonify(error='Invalid sign-in details or inactive account.'),401
        signin_at=now();db.users.update_one({'_id':user['_id']},{'$set':{'last_signin_at':signin_at}});user['last_signin_at']=signin_at
        guest=g.site_session['guest']; db.sessions.delete_one({'_id':g.site_session['_id']})
        session_start(db,user['_id'],user.get('password_version',0)); g.user=user
        saved_getter().update_many({'owner':guest},{'$set':{'owner':user['_id']},'$unset':{'expires_at':''}})
        # Merge temporary watches into the account without replacing existing choices.
        for watch in db.lot_watches.find({'owner':guest}):
            identifier=digest(user['_id']+':'+watch['lot_id'])
            values={k:v for k,v in watch.items() if k not in ('_id','expires_at')};values['owner']=user['_id']
            db.lot_watches.update_one({'_id':identifier},{'$setOnInsert':values},upsert=True)
            if watch.get('daily_auction'):db.lot_watches.update_one({'_id':identifier},{'$set':{'daily_auction':True}})
            db.lot_watches.delete_one({'_id':watch['_id'],'owner':guest})
        return jsonify(user=public_user(user),csrf=g.site_session['csrf'],preferences=user.get('preferences',{}),last_search=user.get('last_search')),201 if action=='signup' else 200

    @app.put('/api/account/password')
    @require_user()
    def change_own_password():
        body=request.get_json(silent=True)
        try:
            if not isinstance(body,dict) or set(body)!={'current_password','new_password'}:raise ValueError('Provide your current and new passwords')
            if not isinstance(body['current_password'],str) or not 1<=len(body['current_password'])<=256:raise ValueError('Enter your current password')
            password_value(body['new_password'])
        except ValueError as exc:return jsonify(error=str(exc)),400
        db=db_getter()
        if not throttle(db,g.user['email']):return jsonify(error='Too many attempts. Please wait 15 minutes.'),429
        if not check_password_hash(g.user['password_hash'],body['current_password']):return jsonify(error='Current password is incorrect'),400
        try:replace_password(db,g.user,body['new_password'],g.site_session['_id'])
        except ValueError as exc:return jsonify(error=str(exc)),409
        db.audit.insert_one({'at':now(),'actor':g.user['_id'],'action':'password_change','target':g.user['_id'],'changes':{'other_sessions_revoked':True}})
        return jsonify(changed=True)

    @app.put('/api/preferences/last-search')
    @require_user()
    def remember_last_search():
        from search_state import validate
        body=request.get_json(silent=True)
        try:
            if not isinstance(body,dict) or set(body)!={'url'}:raise ValueError('Provide search parameters')
            state=validate(body['url'])
        except ValueError as exc:return jsonify(error=str(exc)),400
        db_getter().users.update_one({'_id':g.user['_id']},{'$set':{'last_search':state}})
        return jsonify(last_search=state)

    @app.patch('/api/preferences/last-view')
    @require_user()
    def remember_view():
        body=request.get_json(silent=True)
        if not isinstance(body,dict) or set(body)!={'view'} or body['view'] not in ('grid','list'):
            return jsonify(error='Choose grid or list view'),400
        db_getter().users.update_one({'_id':g.user['_id']},{'$set':{'last_view':body['view']}})
        return jsonify(last_view=body['view'])

    @app.patch('/api/preferences')
    @require_user()
    def preferences():
        try: values=preference_values(request.get_json(silent=True))
        except ValueError as exc: return jsonify(error=str(exc)),400
        db_getter().users.update_one({'_id':g.user['_id']},{'$set':{'preferences':values}})
        return jsonify(preferences=values)
