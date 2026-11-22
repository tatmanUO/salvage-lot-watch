"""Local bootstrap; passwords are read from stdin/getpass, never command arguments."""
import argparse
import getpass
import sys
import uuid
from database import connect, account_database
from accounts import credentials, initialize, now
from werkzeug.security import generate_password_hash
from refresh_service import set_key

if __name__=='__main__':
    parser=argparse.ArgumentParser();sub=parser.add_subparsers(dest='command',required=True)
    admin=sub.add_parser('create-admin');admin.add_argument('email');admin.add_argument('--password-stdin',action='store_true');admin.add_argument('--claim-local-searches',action='store_true')
    feed=sub.add_parser('import-feed-config');feed.add_argument('path',nargs='?',default='/run/copart.py')
    args=parser.parse_args();client,lots=connect();db=account_database(client);initialize(db)
    if args.command=='create-admin':
        password=sys.stdin.readline().rstrip('\n') if args.password_stdin else getpass.getpass('New admin password (12+ characters): ')
        email,password=credentials({'email':args.email,'password':password})
        if db.users.find_one({'email':email}): raise SystemExit('Account already exists; use the admin panel to manage it.')
        identifier=uuid.uuid4().hex
        db.users.insert_one({'_id':identifier,'email':email,'password_hash':generate_password_hash(password,method='scrypt'),'role':'admin','active':True,'created_at':now(),'last_activity':None,'preferences':{}})
        if args.claim_local_searches: lots.database.saved_searches.update_many({'owner':{'$exists':False}},{'$set':{'owner':identifier}})
        print('Admin account created. Password stored only as a hash.')
    else:
        from refresh_worker import original_url
        from urllib.parse import parse_qs,urlsplit
        key=parse_qs(urlsplit(original_url(args.path)).query).get('authKey',[None])[0]
        if not key:raise SystemExit('Original exporter has no authKey in SALES_DATA_URL.')
        if db.settings.find_one({'_id':'feed_secret'}):print('Existing encrypted feed key preserved.')
        else:set_key(db,key);print('Original authorized key imported and encrypted; value withheld.')
    client.close()
