"""Account-wide auction-start reminders with grouped, recoverable deliveries."""
from datetime import datetime,timedelta,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
import re
from pymongo import UpdateOne,ReturnDocument
from accounts import now
from refresh_service import mutex


def auction_start(item):
    day=item.get('sale_date');clock=str(item.get('sale_time') or '').strip().zfill(4);zone=str(item.get('sale_timezone') or '').strip()
    if not day or not re.fullmatch('[0-9]{4}',clock):return None
    aliases={'PST':'America/Los_Angeles','PDT':'America/Los_Angeles','PT':'America/Los_Angeles','MST':'America/Phoenix' if item.get('state')=='AZ' else 'America/Denver','MDT':'America/Denver','MT':'America/Denver','CST':'America/Regina' if item.get('state')=='SK' else 'America/Chicago','CDT':'America/Chicago','CT':'America/Chicago','EST':'America/New_York','EDT':'America/New_York','ET':'America/New_York','AKST':'America/Anchorage','AKDT':'America/Anchorage','HST':'Pacific/Honolulu','AST':'America/Halifax','ADT':'America/Halifax','UTC':'UTC','GMT':'UTC'}
    try:
        value=datetime.fromisoformat(day).replace(hour=int(clock[:2]),minute=int(clock[2:]),tzinfo=ZoneInfo(aliases.get(zone.upper(),zone)))
        # Refuse nonexistent DST wall-clock times rather than invent a start time.
        if value.astimezone(timezone.utc).astimezone(value.tzinfo).replace(tzinfo=None)!=value.replace(tzinfo=None):return None
        if value.replace(fold=0).utcoffset()!=value.replace(fold=1).utcoffset():return None
        return value.astimezone(timezone.utc)
    except (ValueError,ZoneInfoNotFoundError):return None


def publish(db,config,batch,instant):
    from notifications import insert_unique,key,preferences,complete_popup_batch
    if batch['expires_at']<=instant:
        db.auction_reminder_batches.update_one({'_id':batch['_id']},{'$set':{'completed':True,'expired':True}});return
    uid=batch['owner'];prefs=preferences(db,uid)
    if config['in_app'] and prefs.get('in_app',True):
        insert_unique(db.alerts,dict(_id=batch['_id'],owner=uid,kind='auction_reminder',vehicle=batch['title'],message=batch['message'],reason='Auction starting soon',search_name='Auction reminders',matched_at=instant,read_at=None,batch_id=batch['_id']))
        complete_popup_batch(db,batch['_id'])
    if config['push'] and prefs.get('push_enabled'):
        message=batch['title']+'\nOpen Daily auction list for the full vehicle list and auction times.'
        insert_unique(db.deliveries,dict(_id=key(batch['_id'],'summary','reminder-push'),owner=uid,kind='auction_reminder',message=message,expires_at=batch['expires_at'],status='queued',attempts=0,created_at=instant,topic_version=prefs.get('topic_version',0)))
    db.auction_reminder_events.bulk_write([UpdateOne({'_id':identifier},{'$set':{'owner':uid,'notified_at':instant,'expires_at':batch['expires_at']+timedelta(days=7)}},upsert=True) for identifier in batch['events']])
    db.auction_reminder_batches.update_one({'_id':batch['_id']},{'$set':{'completed':True,'completed_at':instant}})
    db.daily_auction_settings.update_one({'_id':uid},{'$set':{'last_reminder_sent_at':instant}})


def evaluate(lots,db,saved,instant=None):
    from daily_auctions import settings,schedule,line
    from notifications import key
    instant=instant or now();due_query={'reminders':True,'$or':[{'reminder_check_after':{'$lte':instant}},{'reminder_check_after':None}]}
    for candidate in db.daily_auction_settings.find(due_query):
        uid=candidate['_id'];user=db.users.find_one({'_id':uid,'active':True})
        if not user:continue
        with mutex(db,'auction-reminders:'+uid,seconds=120) as token:
            if not token:continue
            claimed=db.daily_auction_settings.find_one_and_update({'_id':uid,**due_query},{'$set':{'reminder_check_after':instant+timedelta(seconds=60)}},return_document=ReturnDocument.AFTER)
            if not claimed:continue
            config=settings(db,uid,user)
            prepared=db.auction_reminder_batches.find_one({'owner':uid,'completed':False},sort=[('created_at',1)])
            if prepared:publish(db,config,prepared,instant);continue
            items,warnings=schedule(lots,db,saved,uid,(instant-timedelta(days=1)).date().isoformat(),(instant+timedelta(days=2)).date().isoformat())
            if warnings:continue
            lead=timedelta(minutes=config['lead_minutes']);due=[]
            for item in items:
                start=auction_start(item)
                if start and instant<start<=instant+lead:
                    identifier=key(uid,item['lot_id']+':'+start.isoformat(),'auction-reminder');due.append((identifier,item,start))
            if not due:continue
            seen=set(db.auction_reminder_events.distinct('_id',{'_id':{'$in':[identifier for identifier,_,_ in due]},'notified_at':{'$exists':True}}));due=[entry for entry in due if entry[0] not in seen]
            if not due:continue
            earliest=min(entry[2] for entry in due);last=config.get('last_reminder_sent_at');grouping=timedelta(minutes=min(15,config['lead_minutes']//2))
            if last and instant-last<grouping and earliest-instant>timedelta(minutes=2):continue
            due.sort(key=lambda entry:(entry[2],entry[1].get('auction') or '',entry[1]['lot_id']))
            identifier=key(uid,','.join(entry[0] for entry in due),'reminder-batch');auctions=len({(item.get('auction'),start) for _,item,start in due});title=f'{auctions} auction'+('s' if auctions!=1 else '')+f' starting soon · {len(due)} vehicle'+('s' if len(due)!=1 else '')
            message=title+'\n'+'\n'.join(line(item)+' · '+str(item.get('sale_time') or '')+' '+str(item.get('sale_timezone') or '') for _,item,_ in due)
            batch=dict(_id=identifier,owner=uid,events=[entry[0] for entry in due],title=title,message=message,created_at=instant,expires_at=earliest,completed=False)
            db.auction_reminder_batches.update_one({'_id':identifier},{'$setOnInsert':batch},upsert=True)
            publish(db,config,db.auction_reminder_batches.find_one({'_id':identifier}),instant)
