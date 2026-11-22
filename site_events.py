"""Safe administrative events. Never store credentials, topics, raw ZIPs or text."""
from datetime import datetime, timezone
import hashlib
from pymongo.errors import DuplicateKeyError

CATEGORIES={
 'refresh_passed':'Inventory refresh passed',
 'refresh_fault':'Inventory refresh faults and retries',
 'new_account':'New user accounts',
 'account_change':'Admin role and account status changes',
 'settings_change':'Site settings and feed-key changes',
 'delivery_fault':'Notification delivery errors',
 'worker_error':'Background worker and distance-table errors',
 'performance_warning':'Performance warnings',
}

def record(db,kind,title,message,*,source_id,at=None):
    if kind not in CATEGORIES:raise ValueError('Unknown site event category')
    identifier=hashlib.sha256((kind+':'+str(source_id)).encode()).hexdigest()
    try:db.site_events.update_one({'_id':identifier},{'$setOnInsert':{
        'kind':kind,'title':title,'message':message,
        'created_at':at or datetime.now(timezone.utc)}},upsert=True)
    except DuplicateKeyError:pass
    return identifier


def initialize_preferences(db,uid):
    from notifications import preferences
    instant=datetime.now(timezone.utc)
    value=preferences(db,uid)
    missing={key:val for key,val in {
        'site_in_app':True,'site_push':False,'site_categories':list(CATEGORIES),
        'site_in_app_since':instant,'site_push_since':instant}.items() if key not in value}
    if missing:db.notifications.update_one({'_id':uid},{'$set':missing},upsert=True)
    db.site_events.create_index([('created_at',1),('_id',1)])
    return preferences(db,uid)
