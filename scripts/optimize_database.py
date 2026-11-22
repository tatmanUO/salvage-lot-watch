"""Idempotently optimize the current snapshot; never download or remove inventory."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import connect,account_database
from refresh_service import mutex,control
from accounts import now
from search_indexes import prepare
from account_indexes import install

client,lots=connect();db=account_database(client)
with mutex(db,'refresh-queue',seconds=900) as token:
    if not token:raise SystemExit('A refresh is being queued; retry optimization shortly.')
    current=control(db)
    if current.get('running_until') and current['running_until']>now():raise SystemExit('An inventory refresh is active; retry optimization after completion.')
    before=lots.database.inventory_metadata.find_one({'_id':lots.name}) or {}
    metadata=prepare(lots)
    result=lots.database.inventory_metadata.update_one({'_id':lots.name,'published_at':before.get('published_at')},{'$set':metadata})
    if not result.matched_count:raise SystemExit('Snapshot changed while indexing; retry for the published snapshot.')
    lots.database.saved_searches.create_index([('owner',1),('created_at',-1),('_id',1)])
    lots.database.saved_searches.create_index([('owner',1),('daily_auction',1)])
    lots.database.lot_price_history.create_index([('lot_id',1),('published',1),('observed_at',1),('_id',1)])
    install(db)
    print('Search and account indexes installed; snapshot metadata updated. Inventory and history preserved.')
client.close()
