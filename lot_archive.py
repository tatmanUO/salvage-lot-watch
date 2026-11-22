"""Durable removed-lot records, recoverable publication, and explicit retention."""
from datetime import datetime,timedelta,timezone
import hashlib
import uuid
from pymongo import ReplaceOne
from accounts import now

DEFAULT_RETENTION={'forever':True,'count':90,'period':'days'}

def archived_collection(lots):
    return lots.database['archived_lots' if lots.name=='lots' else lots.name+'_archive']

def collection_for(lots,criteria):
    return archived_collection(lots) if criteria.get('inventory')=='archived' else lots

def find_lot(lots,identifier,inventory='current'):
    archive=archived_collection(lots)
    if inventory=='archived':
        item=archive.find_one({'_id':identifier})
        if item:return item,'archived'
        version=lots.database.lot_archive_versions.find_one({'inventory_collection':lots.name,'lot_id':identifier},sort=[('archived_at',-1),('_id',1)])
        if version:return version['record'],'archived'
    current=lots.find_one({'_id':identifier})
    if current:return current,'current'
    item=archive.find_one({'_id':identifier})
    return (item,'archived') if item else (None,None)

def collection_uuid(collection):
    item=next(collection.database.list_collections(filter={'name':collection.name}),None)
    return item.get('info',{}).get('uuid') if item else None

def prepare(lots,stage,stats,has_baseline):
    identifier=uuid.uuid4().hex;database=lots.database
    instant=datetime.fromisoformat(stats['downloaded_at']).astimezone(timezone.utc)
    old_metadata=database.inventory_metadata.find_one({'_id':lots.name}) or {}
    removed=0;batch=[]
    if has_baseline:
        database.photo_manifests.create_index('gallery_url')
        pipeline=[{'$lookup':{'from':stage.name,'localField':'_id','foreignField':'_id','as':'_next_snapshot_matches'}},{'$match':{'_next_snapshot_matches':{'$size':0}}},{'$unset':'_next_snapshot_matches'}]
        pipeline.append({'$lookup':{'from':'photo_manifests','localField':'gallery_url','foreignField':'gallery_url','as':'_saved_photo_galleries'}})
        for record in lots.aggregate(pipeline,allowDiskUse=True):
            galleries=record.pop('_saved_photo_galleries',[])
            if galleries:
                from photos import valid_photos
                best=max(galleries,key=lambda gallery:len(gallery.get('photos',[])))
                images=valid_photos(best.get('photos'))
                if images:record['photo_manifest']={'photos':images,'notice':best.get('notice')}
            event=hashlib.sha256((identifier+':'+record['_id']).encode()).hexdigest()
            saved={**record,'archived_at':instant,'last_seen_at':old_metadata.get('downloaded_at'),'archive_event_id':event}
            batch.append(ReplaceOne({'_id':event},{'_id':event,'publication_id':identifier,'lot_id':record['_id'],'record':saved},upsert=True));removed+=1
            if len(batch)>=500:database.lot_archive_pending.bulk_write(batch);batch=[]
        if batch:database.lot_archive_pending.bulk_write(batch)
    stats['removed']=removed;stats['archived']=removed
    manifest={'_id':identifier,'inventory_collection':lots.name,'stage_name':stage.name,'stage_uuid':collection_uuid(stage),'created_at':now(),'status':'prepared','stats':dict(stats)}
    database.lot_archive_publications.create_index([('inventory_collection',1),('status',1),('created_at',1)])
    database.lot_archive_publications.insert_one(manifest)
    return manifest

def retain_version(database,inventory_name,record,returned_at=None):
    event=record.get('archive_event_id') or hashlib.sha256((inventory_name+':'+record['_id']+':'+str(record.get('archived_at'))).encode()).hexdigest()
    document={'_id':event,'inventory_collection':inventory_name,'lot_id':record['_id'],'archived_at':record.get('archived_at'),'record':record}
    if returned_at:document['returned_at']=returned_at
    database.lot_archive_versions.update_one({'_id':event},{'$setOnInsert':document},upsert=True)

def refresh_metadata(lots):
    from search_indexes import prepare as optimize
    archive=archived_collection(lots);metadata=optimize(archive)
    archive.create_index([('archived_at',1),('_id',1)])
    metadata.update(source='archive',published_at=now().isoformat(),total=archive.count_documents({}))
    lots.database.inventory_metadata.replace_one({'_id':archive.name},{'_id':archive.name,**metadata},upsert=True)

def commit(lots,manifest):
    """The old source records are durable before the atomic inventory swap."""
    from price_history import confirm_events
    database=lots.database;archive=archived_collection(lots)
    if collection_uuid(lots)!=manifest['stage_uuid']:raise ValueError('Archive commit does not match the published inventory')
    database.lot_archive_pending.create_index('publication_id')
    database.lot_archive_versions.create_index([('inventory_collection',1),('lot_id',1),('archived_at',-1)])
    for pending in database.lot_archive_pending.find({'publication_id':manifest['_id']}):
        previous=archive.find_one({'_id':pending['lot_id']})
        if previous and previous.get('archive_event_id')!=pending['_id']:retain_version(database,lots.name,previous)
        archive.replace_one({'_id':pending['lot_id']},pending['record'],upsert=True)
    # Keep prior removed records when a lot returns to the live inventory.
    returned=0
    pipeline=[{'$lookup':{'from':lots.name,'localField':'_id','foreignField':'_id','as':'_current_match'}},{'$match':{'_current_match':{'$ne':[]}}},{'$unset':'_current_match'}]
    for record in archive.aggregate(pipeline,allowDiskUse=True):
        retain_version(database,lots.name,record,returned_at=manifest['stats']['downloaded_at'])
        archive.delete_one({'_id':record['_id'],'archive_event_id':record.get('archive_event_id')});returned+=1
    confirm_events(lots)
    refresh_metadata(lots)
    stats={**manifest['stats'],'returned':returned}
    database.inventory_metadata.replace_one({'_id':lots.name},{'_id':lots.name,**stats},upsert=True)
    database.lot_archive_publications.update_one({'_id':manifest['_id']},{'$set':{'status':'committed','completed_at':now(),'stats':stats}})
    database.lot_archive_pending.delete_many({'publication_id':manifest['_id']})
    return stats

def recover(lots):
    database=lots.database
    pending=list(database.lot_archive_publications.find({'inventory_collection':lots.name,'status':'prepared'}).sort('created_at',1))
    if not pending:return
    current_uuid=collection_uuid(lots)
    for manifest in pending:
        if current_uuid==manifest['stage_uuid']:commit(lots,manifest)
        elif collection_uuid(database[manifest['stage_name']]) is None or manifest['created_at']<now()-timedelta(minutes=30):
            database.lot_archive_publications.update_one({'_id':manifest['_id']},{'$set':{'status':'aborted','completed_at':now()}})
            database.lot_archive_pending.delete_many({'publication_id':manifest['_id']})

def policy(db):
    stored=db.settings.find_one({'_id':'archive_retention'}) or {}
    return {key:stored.get(key,value) for key,value in DEFAULT_RETENTION.items()}

def validate_policy(value):
    if not isinstance(value,dict) or set(value)!=set(DEFAULT_RETENTION) or type(value['forever']) is not bool or type(value['count']) is not int or not 1<=value['count']<=3650 or value['period'] not in ('days','weeks','months'):raise ValueError('Choose indefinite retention or 1–3650 days, weeks or months')
    return value

def cleanup(lots,db,force=False,clock=None):
    instant=clock or now();status=db.archive_control.find_one({'_id':'retention'}) or {}
    if not force and not status.get('requested') and status.get('checked_at') and instant-status['checked_at']<timedelta(hours=1):return 0
    config=policy(db);deleted=0
    if not config['forever']:
        from inventory import relative_cutoff
        cutoff=datetime.fromisoformat(relative_cutoff(config['count'],config['period'],instant))
        archive=archived_collection(lots);versions=lots.database.lot_archive_versions
        expired=[item['_id'] for item in archive.find({'archived_at':{'$lt':cutoff}},{'_id':1})]
        expired.extend(versions.distinct('lot_id',{'inventory_collection':lots.name,'archived_at':{'$lt':cutoff}}))
        deleted=archive.delete_many({'archived_at':{'$lt':cutoff}}).deleted_count
        versions.delete_many({'inventory_collection':lots.name,'archived_at':{'$lt':cutoff}})
        for offset in range(0,len(expired),500):
            candidates=list(set(expired[offset:offset+500]));preserved=set(lots.distinct('_id',{'_id':{'$in':candidates}}))
            preserved.update(archive.distinct('_id',{'_id':{'$in':candidates}}));preserved.update(versions.distinct('lot_id',{'inventory_collection':lots.name,'lot_id':{'$in':candidates}}))
            purge=[identifier for identifier in candidates if identifier not in preserved]
            if purge:
                lots.database.lot_price_history.delete_many({'lot_id':{'$in':purge}})
                lots.database.photo_manifests.delete_many({'lot_id':{'$in':purge}})
        if deleted:refresh_metadata(lots)
    db.archive_control.update_one({'_id':'retention'},{'$set':{'checked_at':instant,'requested':False,'last_removed':deleted}},upsert=True)
    return deleted

def register(app,db_getter,lots_getter):
    from flask import g,jsonify,request
    from accounts import require_user
    @app.get('/api/admin/archive')
    @require_user(admin=True)
    def archive_settings():
        lots=lots_getter();db=db_getter();archive=archived_collection(lots)
        oldest=archive.find_one({}, {'archived_at':1},sort=[('archived_at',1),('_id',1)])
        return jsonify(retention=policy(db),archived_lots=archive.count_documents({}),historical_versions=lots.database.lot_archive_versions.count_documents({'inventory_collection':lots.name}),oldest_removed_at=oldest.get('archived_at') if oldest else None,cleanup=db.archive_control.find_one({'_id':'retention'},{'_id':0}) or {})
    @app.put('/api/admin/archive')
    @require_user(admin=True)
    def save_archive_settings():
        try:config=validate_policy(request.get_json(silent=True))
        except ValueError as exc:return jsonify(error=str(exc)),400
        db=db_getter();db.settings.update_one({'_id':'archive_retention'},{'$set':config},upsert=True)
        db.archive_control.update_one({'_id':'retention'},{'$set':{'requested':True}},upsert=True)
        db.audit.insert_one({'at':now(),'actor':g.user['_id'],'action':'archive_retention','target':'archives','changes':config})
        return jsonify(retention=config)
