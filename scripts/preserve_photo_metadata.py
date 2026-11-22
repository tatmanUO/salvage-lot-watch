"""Recover available gallery URL sets from the existing cache; never download images."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import connect,account_database
from lot_archive import archived_collection
from photos import preserve,valid_photos
from inventory import gallery_url
import hashlib

client,lots=connect();db=account_database(client)
cache={item['_id']:item for item in db.photo_cache.find({}) if valid_photos(item.get('photos'))}
lots.database.photo_manifests.create_index('gallery_url');lots.database.photo_manifests.create_index('lot_id')
recovered=0;archives=0
for source in (lots,archived_collection(lots)):
    for lot in source.find({'gallery_url':{'$type':'string'}},{'gallery_url':1,'archived_at':1,'archive_event_id':1}):
        url=gallery_url(lot.get('gallery_url'))
        if not url:continue
        saved=cache.get(hashlib.sha256(url.encode()).hexdigest())
        if not saved:continue
        preserve(lots.database,lot,url,saved,insert_only=True);recovered+=1
        if lot.get('archived_at'):
            source.update_one({'_id':lot['_id'],'archive_event_id':lot.get('archive_event_id'),'photo_manifest':{'$exists':False}},{'$set':{'photo_manifest':{'photos':valid_photos(saved['photos']),'notice':saved.get('notice')}}});archives+=1
print({'gallery_sets_preserved':recovered,'archived_galleries_recovered':archives,'image_bytes_downloaded':0})
client.close()
