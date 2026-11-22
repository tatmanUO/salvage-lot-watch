"""Destructive only inside an explicitly named slw_test_* database."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import connect,account_database
from accounts import now
from importer import import_csv
from datetime import timedelta
import hashlib
import argparse

parser=argparse.ArgumentParser();parser.add_argument('--expanded',action='store_true');args=parser.parse_args()
client,lots=connect();db=account_database(client)
if not lots.database.name.startswith('slw_test_') or not db.name.startswith('slw_test_'):raise SystemExit('Fixture seeding requires dedicated slw_test_* databases')
lots.drop();lots.database.saved_searches.drop();client.drop_database(db.name)
import_csv(lots,'data/filter-sample.csv' if args.expanded else 'data/sample.csv')
if args.expanded:
    extra=lots.find_one({'_id':'70000001'});extra.update(_id='70000005',make='TESLA',model='MODEL 3',model_group='MODEL 3',city='EUGENE',zip='97401',auction='OR - EUGENE');lots.insert_one(extra)
    extra=dict(extra);extra.update(_id='70000006',make='HONDA',model='CIVIC',model_group='CIVIC',state='AB',country='CAN',city='EDMONTON',zip=None,auction='AB - EDMONTON');lots.insert_one(extra)
for lot in lots.find():
    identifier=lot['_id'];url='https://inventoryv2.copart.io/v1/lotImages/'+identifier
    lots.update_one({'_id':identifier},{'$set':{'gallery_url':url,'thumbnail_url':f'https://cs.copart.com/fixture/{identifier}_1_thb.jpg','country':lot.get('country') or 'USA','listing_url':'https://www.copart.com/lot/'+identifier}})
    photos=[{role:f'https://cs.copart.com/fixture/{identifier}_{i}_{suffix}.jpg' for role,suffix in [('thumbnail','thb'),('standard','ful'),('high','hrs')]} for i in (1,2)]
    db.photo_cache.insert_one({'_id':hashlib.sha256(url.encode()).hexdigest(),'photos':photos,'expires_at':now()+timedelta(days=1)})
for code,point in {'97218':(45.59,-122.6),'98101':(47.61,-122.33),'97401':(44.06,-123.08),'01001':(42.06,-72.62)}.items():db.zip_cache.insert_one({'_id':code,'coordinates':list(point),'expires_at':now()+timedelta(days=1)})
db.zip_cache.insert_one({'_id':'00000','missing':True,'expires_at':now()+timedelta(days=1)})
lots.database.inventory_metadata.replace_one({'_id':'lots'},{'_id':'lots','source':'synthetic','published_at':now().isoformat()},upsert=True)
print('Dedicated browser fixture ready:',lots.count_documents({}))
client.close()
