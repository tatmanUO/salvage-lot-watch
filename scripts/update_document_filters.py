"""Derive new searchable fields from stored source data; no feed requests."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import connect
from document_types import document_type
from pymongo import UpdateOne


def backfill(lots):
    changed=0;batch=[]
    for lot in lots.find({}, {'title_type':1,'title_state':1,'color':1,'make_offer':1,'document_type':1,'details.Vehicle.Color':1,'details.Pricing.Make-an-Offer Eligible':1}):
        raw_color=lot.get('details',{}).get('Vehicle',{}).get('Color')
        color=raw_color.strip().upper() if isinstance(raw_color,str) and raw_color.strip().lower() not in ('','nan','none') else None
        raw_offer=lot.get('details',{}).get('Pricing',{}).get('Make-an-Offer Eligible')
        offer={'Y':True,'YES':True,'N':False,'NO':False}.get(str(raw_offer or '').strip().upper())
        values={'document_type':document_type(lot.get('title_type'),lot.get('title_state')),
                'color':color,'make_offer':offer}
        if any(k not in lot or lot[k]!=v for k,v in values.items()):batch.append(UpdateOne({'_id':lot['_id']},{'$set':values}))
        if len(batch)>=1000:changed+=lots.bulk_write(batch).modified_count;batch=[]
    if batch:changed+=lots.bulk_write(batch).modified_count
    return changed


if __name__=='__main__':
    client,lots=connect()
    try:print({'lots_updated':backfill(lots)})
    finally:client.close()
