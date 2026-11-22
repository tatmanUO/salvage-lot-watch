"""Indexes for owner-scoped reads, queues and disposable caches."""
from pymongo import IndexModel

def install(db):
    indexes={
      'vehicle_notes':[[('owner',1),('lot_id',1)]],
      'sessions':[[('uid',1)]],
      'alerts':[[('owner',1),('deleted_at',1),('matched_at',-1),('_id',1)],[('owner',1),('deleted_at',1),('read_at',1)],[('owner',1),('batch_id',1),('deleted_at',1),('matched_at',1),('_id',1)]],
      'alert_popup_batches':[[('owner',1),('dismissed_at',1),('created_at',1),('_id',1)]],
      'watch_matches':[[('search_id',1),('version',1),('lot_id',1)]],
      'lot_watches':[[('owner',1),('created_at',-1)],[('owner',1),('daily_auction',1)],[('owner',1),('last_change.observed_at',-1)]],
      'daily_auction_settings':[[('enabled',1)],[('reminders',1),('reminder_check_after',1)]],
      'auction_reminder_batches':[[('owner',1),('completed',1),('created_at',1)]],
      'daily_auction_runs':[[('owner',1),('day',-1)]],
      'deliveries':[[('status',1),('created_at',1)],[('status',1),('retry_at',1)],[('owner',1),('search_id',1),('created_at',-1)]],
      'site_events':[[('created_at',1),('_id',1)]],
      'yard_distances':[[('origin_zip',1),('yard_key',1),('computed_at',1)]],
    }
    for collection,fields in indexes.items():db[collection].create_indexes([IndexModel(spec) for spec in fields])
    db.auction_reminder_events.create_index('expires_at',expireAfterSeconds=0)
    db.auction_reminder_batches.create_index('expires_at',expireAfterSeconds=7*86400)
    for collection in ('photo_cache','zip_cache'):db[collection].create_index('expires_at',expireAfterSeconds=0)
    from performance_monitor import initialize
    initialize(db)
    from user_activity import initialize as initialize_activity
    initialize_activity(db)
