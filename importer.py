"""Validate CSV before writes; lot-number upserts or atomic snapshot publication."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import uuid
from pymongo import ReplaceOne
from database import connect
from inventory import read_csv


def lot_history(item, prior, observed_at, has_baseline):
    """First observation, not the source's historical listing/BIN start date."""
    item['first_seen_at']=(prior or {}).get('first_seen_at') or observed_at
    if not (item.get('price') or 0)>0:item['buy_now_added_at']=None
    elif prior and (prior.get('price') or 0)>0:item['buy_now_added_at']=prior.get('buy_now_added_at')
    else:item['buy_now_added_at']=observed_at if has_baseline else None
    from price_history import derive
    return derive(item,prior,observed_at)


def import_csv(collection, path, *, skip_invalid=False, observed_at=None, track_history=True):
    rows = {}
    stats = {}
    duplicates = 0
    for item in read_csv(path, skip_invalid=skip_invalid, stats=stats):
        duplicates += item['_id'] in rows
        rows[item['_id']] = item
    if skip_invalid and (not rows or stats['rows_skipped'] > stats['rows_read'] * 0.01):
        raise ValueError('Snapshot has no usable lots or more than 1% invalid rows; active inventory preserved')
    price_events=[]
    if track_history:
        observed_at=observed_at or datetime.now(timezone.utc).isoformat()
        has_baseline=collection.count_documents({},limit=1)>0
        ids=list(rows)
        for offset in range(0,len(ids),1000):
            prior={x['_id']:x for x in collection.find({'_id':{'$in':ids[offset:offset+1000]}})}
            for identifier in ids[offset:offset+1000]:
                event=lot_history(rows[identifier],prior.get(identifier),observed_at,has_baseline)
                if event:price_events.append(event)
    from price_history import stage_events,confirm_events
    stage_events(collection,price_events)
    inserted = modified = 0
    batch = []
    for lot, item in rows.items():
        batch.append(ReplaceOne({'_id': lot}, item, upsert=True))
        if len(batch) == 1000:
            result = collection.bulk_write(batch)
            inserted += result.upserted_count
            modified += result.modified_count
            batch = []
    if batch:
        result = collection.bulk_write(batch)
        inserted += result.upserted_count
        modified += result.modified_count
    confirm_events(collection)
    return {**stats, 'duplicate_rows': duplicates,
            'lots_in_file': len(rows), 'inserted': inserted, 'modified': modified,
            'total': collection.count_documents({})}


def publish_snapshot(collection, path, downloaded_at):
    """Build an isolated collection, then atomically rename over active inventory.

    Caller must serialize manual refreshes. Saved searches are independent.
    """
    datetime.fromisoformat(downloaded_at)  # reject invalid provenance before writes
    from lot_archive import recover,prepare as prepare_archive,commit as commit_archive
    recover(collection)
    stage = collection.database['snapshot_' + uuid.uuid4().hex]
    try:
        stats = import_csv(stage, path, skip_invalid=True, track_history=False)
        if not stats['total']:
            raise ValueError('Refusing to publish an empty snapshot')
        if stage.count_documents({'_id': {'$not': {'$regex': '^[0-9]+$'}}}):
            raise ValueError('Snapshot lot numbers must contain only digits')
        previous_metadata = collection.database.inventory_metadata.find_one({'_id': collection.name}) or {}
        has_baseline = previous_metadata.get('source') == 'live' and collection.count_documents({}) > 0
        same_snapshot = previous_metadata.get('downloaded_at') == downloaded_at
        inserted = modified = unchanged = 0
        # Compare in batches, avoiding a second full snapshot in memory.
        cursor = stage.find()
        batch = []
        price_events=[]
        def compare(items):
            old = {d['_id']: d for d in collection.find({'_id': {'$in': [i['_id'] for i in items]}})}
            for item in items:
                prior = old.get(item['_id'])
                history_prior=dict(prior) if prior else None
                if history_prior and not history_prior.get('first_seen_at'):history_prior['first_seen_at']=previous_metadata.get('downloaded_at') or downloaded_at
                event=lot_history(item,history_prior,downloaded_at,has_baseline)
                if event:price_events.append(event)
                item['newly_added'] = (prior.get('newly_added', False) if same_snapshot else False) if prior else has_baseline
            stage.bulk_write([ReplaceOne({'_id': item['_id']}, item) for item in items])
            return (sum(i['_id'] not in old for i in items),
                    sum(i['_id'] in old and i != old[i['_id']] for i in items),
                    sum(i == old.get(i['_id']) for i in items))
        for item in cursor:
            batch.append(item)
            if len(batch) == 1000:
                a, b, c = compare(batch)
                inserted += a; modified += b; unchanged += c
                batch = []
        if batch:
            a, b, c = compare(batch)
            inserted += a; modified += b; unchanged += c
        from search_indexes import prepare
        stats.update(prepare(stage))
        stats.update(inserted=inserted, modified=modified, unchanged=unchanged,
                     downloaded_at=downloaded_at, source='live',
                     published_at=datetime.now(timezone.utc).isoformat())
        # Embed metadata in the collection options via a separate record only
        # after publication; inventory itself is never partially visible.
        from price_history import stage_events,confirm_events
        stage_events(collection,price_events)
        manifest=prepare_archive(collection,stage,stats,has_baseline)
        stage.rename(collection.name, dropTarget=True)
        return commit_archive(collection,manifest)
    finally:
        stage.drop()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('csv', nargs='?', default='data/sample.csv')
    parser.add_argument('--snapshot', action='store_true', help='atomically replace active lots with live snapshot')
    args = parser.parse_args()
    client, lots = connect()
    try:
        if args.snapshot:
            metadata = json.loads(Path(args.csv + '.metadata.json').read_text())
            result = publish_snapshot(lots, args.csv, metadata['downloaded_at'])
        else:
            metadata = lots.database.inventory_metadata.find_one({'_id': lots.name})
            if metadata and metadata.get('source') == 'live':
                raise ValueError('Active inventory is live. Run fixture tests in an isolated database.')
            result = import_csv(lots, args.csv)
        print(json.dumps(result))
    finally:
        client.close()
