"""Record the current snapshot as a baseline, without guessing earlier prices."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from datetime import datetime,timezone
from database import connect
from price_history import derive,stage_events,confirm_events
from pymongo import UpdateOne


def seed(lots):
    metadata=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    observed_at=metadata.get('downloaded_at') or datetime.now(timezone.utc).isoformat()
    events=[];updates=[];total=0
    def publish():
        stage_events(lots,events)
        if updates:lots.bulk_write(updates)
    for lot in lots.find({'bin_price_observation_id':{'$in':[None,'']}}):
        item=dict(lot);event=derive(item,lot,observed_at)
        if event:
            events.append(event);updates.append(UpdateOne({'_id':lot['_id'],'bin_price_observation_id':{'$in':[None,'']}},{'$set':{'bin_price_observation_id':item['bin_price_observation_id']}}));total+=1
        if len(events)>=1000:publish();events=[];updates=[]
    if events:publish()
    confirm_events(lots)
    return total

if __name__=='__main__':
    client,lots=connect()
    try:print({'baseline_observations':seed(lots)})
    finally:client.close()
