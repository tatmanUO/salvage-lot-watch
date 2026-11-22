"""Observed BIN prices, availability and same-currency changes; no inferred dates."""
from decimal import Decimal
import hashlib

FIELDS=('bin_price_changed_at','bin_price_before','bin_price_change_amount','bin_price_change_magnitude',
        'bin_price_change_percent','bin_price_change_percent_magnitude','bin_price_event_id')


def derive(item,prior,observed_at):
    has_prior=bool(prior);prior=prior or {}
    before=prior.get('price') or 0;after=item.get('price') or 0
    same_currency=prior.get('currency')==item.get('currency')
    comparable=before>0 and after>0 and same_currency
    for field in FIELDS:item[field]=prior.get(field) if comparable else None
    item['bin_price_observation_id']=prior.get('bin_price_observation_id')
    changed=comparable and before!=after
    if has_prior and before==after and same_currency and item['bin_price_observation_id']:return None
    kind=('price_change' if changed else 'currency_change' if has_prior and before>0 and after>0 and not same_currency
          else 'became_available' if has_prior and before<=0<after
          else 'became_unavailable' if has_prior and before>0>=after else 'first_observation')
    identifier=hashlib.sha256(f'{item["_id"]}:{observed_at}:{before}:{after}:{item.get("currency")}:{kind}'.encode()).hexdigest()
    item['bin_price_observation_id']=identifier
    event={'_id':identifier,'lot_id':item['_id'],'observed_at':observed_at,
           'before':before if kind!='first_observation' else None,'after':after,
           'currency':item.get('currency'),'before_currency':prior.get('currency'),
           'kind':kind,'published':False}
    if changed:
        change=Decimal(str(after))-Decimal(str(before));percent=change/Decimal(str(before))*100
        item.update(bin_price_changed_at=observed_at,bin_price_before=before,
                    bin_price_change_amount=float(change),bin_price_change_magnitude=float(abs(change)),
                    bin_price_change_percent=float(percent),bin_price_change_percent_magnitude=float(abs(percent)),bin_price_event_id=identifier)
        event.update(amount=float(change),percent=float(percent))
    return event


def stage_events(collection,events):
    if collection.name!='lots' or not events:return
    from pymongo import UpdateOne
    history=collection.database.lot_price_history
    history.create_index([('lot_id',1),('published',1),('observed_at',-1),('_id',1)])
    history.create_index('published')
    history.bulk_write([UpdateOne({'_id':event['_id']},{'$setOnInsert':event},upsert=True) for event in events])


def confirm_events(collection):
    if collection.name!='lots':return
    from pymongo import UpdateOne
    history=collection.database.lot_price_history
    batch=[]
    def confirm(events):
        current={lot['_id']:lot for lot in collection.find({'_id':{'$in':[event['lot_id'] for event in events]}},
                {'bin_price_observation_id':1,'bin_price_event_id':1})}
        updates=[]
        for event in events:
            lot=current.get(event['lot_id'],{})
            if event['_id'] in (lot.get('bin_price_observation_id'),lot.get('bin_price_event_id')):
                updates.append(UpdateOne({'_id':event['_id']},{'$set':{'published':True}}))
        if updates:history.bulk_write(updates)
    for event in history.find({'published':False}):
        batch.append(event)
        if len(batch)==1000:confirm(batch);batch=[]
    if batch:confirm(batch)


def add_initial_prices(lots,items):
    """One bounded page-level lookup, never a separate history request per card."""
    candidates=[item for item in items if (item.get('price') or 0)>0 and item.get('bin_price_changed_at')]
    if not candidates:return
    pipeline=[{'$match':{'lot_id':{'$in':[item['_id'] for item in candidates]},'published':True,'after':{'$gt':0}}},
              {'$sort':{'lot_id':1,'observed_at':1,'_id':1}},
              {'$group':{'_id':'$lot_id','event':{'$first':'$$ROOT'}}}]
    first={row['_id']:row['event'] for row in lots.database.lot_price_history.aggregate(pipeline)}
    for item in candidates:
        event=first.get(item['_id'])
        if not event or event.get('currency')!=item.get('currency'):continue
        initial=event.get('before') if (event.get('before') or 0)>0 and event.get('before_currency')==event.get('currency') else event['after']
        if initial>item['price']:item['bin_initial_price']=initial
