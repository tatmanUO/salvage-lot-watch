"""Independent worker with an optional legacy endpoint override."""
import argparse
import ast
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import time
import urllib.parse
import urllib.request
from database import connect, account_database
from importer import publish_snapshot
from refresh_service import get_key, queue_refresh, tick, settings


DEFAULT_FEED_URL = "https://inventory.copart.io/FTPLSTDM/salesdata.cgi"

def original_url(path=None):
    tree=ast.parse(Path(path or os.getenv('COPART_EXPORTER_PATH','/run/copart.py')).read_text())
    for entry in tree.body:
        if isinstance(entry,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='SALES_DATA_URL' for t in entry.targets):
            return ast.literal_eval(entry.value)
    raise ValueError('Original exporter SALES_DATA_URL is missing')


def feed_url():
    exporter_path = os.getenv("COPART_EXPORTER_PATH")
    return original_url(exporter_path) if exporter_path else DEFAULT_FEED_URL


class FeedDownloadError(RuntimeError):pass
class FeedImportError(RuntimeError):pass

def refresh(client, lots):
    db=account_database(client); original=urllib.parse.urlsplit(feed_url())
    key=get_key(db)
    if not key: raise ValueError('Feed key is not configured')
    query=dict(urllib.parse.parse_qsl(original.query)); query['authKey']=key
    url=urllib.parse.urlunsplit((original.scheme,original.netloc,original.path,urllib.parse.urlencode(query),''))
    if original.scheme!='https' or original.hostname!='inventory.copart.io': raise ValueError('Unexpected authorized feed host')
    path=Path(os.getenv('CSV_PATH','/data/copart/salesdata.csv'));path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_suffix('.csv.tmp')
    request=urllib.request.Request(url,headers={'User-Agent':'Mozilla/5.0','Accept':'text/csv,*/*'})
    # Suppress network exception messages: they can contain the configured key.
    stage='download'
    try:
        with urllib.request.urlopen(request,timeout=180) as response, temporary.open('wb') as target:
            first=response.read(10000)
            if len(first)<10000 or b'<html' in first[:300].lower() or b'<!doctype html' in first[:300].lower(): raise ValueError('Unreadable feed response')
            target.write(first)
            while True:
                chunk=response.read(1024*1024)
                if not chunk: break
                target.write(chunk)
        downloaded=datetime.now(timezone.utc).isoformat()
        # Validate/stage this temporary file; active inventory swaps only on success.
        stage='import'
        report=publish_snapshot(lots,temporary,downloaded)
        try:
            temporary.replace(path)
            Path(str(path)+'.metadata.json').write_text(json.dumps({'downloaded_at':downloaded,'csv':str(path)}))
        except OSError:report['archive_warning']='Local archive could not be updated; inventory was published successfully.'
        return report
    except Exception as exc:
        error=(FeedDownloadError if stage=='download' else FeedImportError)('Refresh failed; active inventory retained where staging failed')
        if isinstance(getattr(exc,'code',None),int):error.http_status=exc.code
        raise error from None

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--request',action='store_true');args=parser.parse_args()
    client,lots=connect();db=account_database(client)
    if args.request:
        try: print(json.dumps({'queued':queue_refresh(db)}))
        except ValueError as exc: print(str(exc));raise SystemExit(1)
    else:
        settings(db)
        while True:
            try:
                from lot_archive import recover,cleanup
                recover(lots)
                tick(db,lambda:refresh(client,lots))
                cleanup(lots,db)
                from currency_rates import refresh as refresh_currencies
                refresh_currencies(db)
                from notifications import cycle
                cycle(lots,db,lots.database.saved_searches)
                from geo import refresh_distance_table
                refresh_distance_table(lots,db,lots.database.saved_searches)
            except Exception:
                print('Refresh worker iteration failed; retrying safely.',flush=True)
                try:
                    from site_events import record
                    record(db,'worker_error','Background worker error','A background iteration failed. The worker will continue; review refresh history.',source_id='iteration:'+str(int(time.time()//300)))
                except Exception:pass
            time.sleep(5)
