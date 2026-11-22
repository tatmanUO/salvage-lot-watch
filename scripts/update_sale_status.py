"""Backfill the searchable sale status from existing source details; no feed call."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from database import connect


def backfill(lots):
    value={'$toUpper':{'$trim':{'input':{'$ifNull':['$details.Auction.Sale Status','']}}}}
    return lots.update_many({'sale_status':{'$exists':False}},[
        {'$set':{'sale_status':{'$let':{'vars':{'status':value},'in':{
            '$cond':[{'$in':['$$status',['','NAN','NONE']]},None,'$$status']}}}}}]).modified_count


if __name__=='__main__':
    client,lots=connect()
    try:print({'lots_backfilled':backfill(lots)})
    finally:client.close()
