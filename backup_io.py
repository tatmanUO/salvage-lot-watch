"""Restricted backup archives and isolated mongorestore checks; no Docker socket."""
from contextlib import contextmanager
from datetime import datetime,timezone
from pathlib import Path
import base64,fcntl,gzip,hashlib,json,os,re,shutil,subprocess,tarfile,tempfile,time
from urllib.parse import urlsplit,urlunsplit
from bson import BSON,json_util
from pymongo import MongoClient
from cryptography.hazmat.primitives.ciphers import Cipher,algorithms,modes

class BackupFault(RuntimeError):pass
ROOT=Path(os.getenv('BACKUP_ROOT','/backups'))
HISTORY=re.compile(r'(?:history|observations|provenance)',re.I)

def root():ROOT.mkdir(parents=True,exist_ok=True,mode=0o700);os.chmod(ROOT,0o700);return ROOT

def sha(path):
 digest=hashlib.sha256()
 with open(path,'rb') as stream:
  for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
 return digest.hexdigest()

def catalog():
 path=root()/'catalog.json';return json.loads(path.read_text()) if path.exists() else []
def save_catalog(items):
 path=root()/'catalog.tmp';path.write_text(json.dumps(items,indent=2));os.chmod(path,0o600);path.replace(root()/'catalog.json')

@contextmanager
def exclusive():
 with (root()/'.operation.lock').open('a') as handle:
  try:fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
  except BlockingIOError:raise BackupFault('Another backup operation is running') from None
  try:yield
  finally:fcntl.flock(handle,fcntl.LOCK_UN)

def tool(arguments,timeout=900):
 try:
  result=subprocess.run(arguments,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,timeout=timeout)
  if result.returncode:raise BackupFault(arguments[0]+' failed (exit '+str(result.returncode)+')')
 except subprocess.TimeoutExpired:raise BackupFault(arguments[0]+' exceeded its time limit') from None

@contextmanager
def config_file(uri):
 # Database-tool config keeps URI credentials out of process arguments/logs.
 with tempfile.TemporaryDirectory() as folder:
  path=Path(folder)/'tools.json';path.write_text(json.dumps({'uri':uri}));os.chmod(path,0o600);yield path

def base_uri(uri):
 parts=urlsplit(uri);return urlunsplit((parts.scheme,parts.netloc,'/',parts.query,''))

def fingerprint(doc):return hashlib.sha256(json_util.dumps(doc,sort_keys=True,json_options=json_util.CANONICAL_JSON_OPTIONS).encode()).hexdigest()

def collection_manifest(collection):
 return {'count':collection.count_documents({}),'samples':[{'id':json_util.dumps(doc['_id']),'sha256':fingerprint(doc)} for doc in collection.find().sort('_id',1).limit(3)]}

@contextmanager
def frozen(client):
 marker=root()/'.mongo-write-lock.json'
 if client.admin.command('currentOp').get('fsyncLock'):raise BackupFault('MongoDB already has a maintenance lock')
 marker.write_text(json.dumps({'created_at':datetime.now(timezone.utc).isoformat()}));os.chmod(marker,0o600)
 try:
  client.admin.command('fsync',lock=True)
  yield
 finally:
  try:client.admin.command('fsyncUnlock')
  finally:marker.unlink(missing_ok=True)

def recover_lock(client):
 marker=root()/'.mongo-write-lock.json'
 if marker.exists():
  if client.admin.command('currentOp').get('fsyncLock'):client.admin.command('fsyncUnlock')
  marker.unlink(missing_ok=True)


def create_archive(client,inventory_db,account_db,config,identifier):
 root();uri=base_uri(os.environ['MONGO_URI'])
 manifest={'version':1,'created_at':datetime.now(timezone.utc).isoformat(),'collections':{},'parts':[], 'scope':{'inventory':config['include_inventory'],'history':config['include_history']}}
 with tempfile.TemporaryDirectory(dir=root(),prefix='.staging-') as folder,config_file(uri) as cfg:
  folder=Path(folder)
  with frozen(client):
   databases=[account_db,inventory_db]
   for name in filter(None,os.getenv('BACKUP_HISTORY_DATABASES','').split(',')):
    if config['include_history'] and name not in databases:databases.append(name)
   for index,database in enumerate(databases):
    names=client[database].list_collection_names();excluded=[]
    for name in names:
     if name.startswith('system.') or name.startswith('snapshot_'):excluded.append(name)
     elif database==inventory_db and name=='lots' and not config['include_inventory']:excluded.append(name)
     elif database!=account_db and HISTORY.search(name) and not config['include_history']:excluded.append(name)
    filename=f'db-{index}.archive.gz'
    command=['mongodump','--config='+str(cfg),'--db='+database,'--archive='+str(folder/filename),'--gzip','--numParallelCollections=2']
    command+=['--excludeCollection='+name for name in excluded]
    tool(command)
    for name in names:
     if name not in excluded:manifest['collections'][database+'.'+name]=collection_manifest(client[database][name])
    manifest['parts'].append({'file':filename,'database':database,'sha256':sha(folder/filename),'kind':'archive'})
   # Preserve irreplaceable observation dates even when full current lots are omitted.
   if not config['include_inventory'] and config['include_history']:
    fields={'_id':1,'price':1,'currency':1,'first_seen_at':1,'buy_now_added_at':1,
            'bin_price_changed_at':1,'bin_price_before':1,'bin_price_change_amount':1,
            'bin_price_change_magnitude':1,'bin_price_change_percent':1,'bin_price_change_percent_magnitude':1,'bin_price_event_id':1}
    rows={doc['_id']:doc for doc in client[inventory_db].lot_provenance.find()}
    rows.update({doc['_id']:doc for doc in client[inventory_db].lots.find({},fields)})
    name='lot-provenance.bson.gz'
    with gzip.open(folder/name,'wb') as stream:
     for key in sorted(rows,key=str):stream.write(BSON.encode(rows[key]))
    manifest['parts'].append({'file':name,'database':inventory_db,'collection':'lot_provenance','kind':'bson','sha256':sha(folder/name)})
    manifest['collections'][inventory_db+'.lot_provenance']={'count':len(rows),'samples':[{'id':json_util.dumps(doc['_id']),'sha256':fingerprint(doc)} for doc in sorted(rows.values(),key=lambda d:str(d['_id']))[:3]]}
  # Writes are unblocked before packaging, restore checks and off-machine copies.
  (folder/'manifest.json').write_text(json.dumps(manifest));final=root()/(identifier+'.tar.gz');temporary=root()/(identifier+'.partial')
  with tarfile.open(temporary,'w:gz',compresslevel=1) as archive:
   for path in folder.iterdir():archive.add(path,arcname=path.name,recursive=False)
  os.chmod(temporary,0o600);temporary.replace(final)
 return {'id':identifier,'file':final.name,'created_at':manifest['created_at'],'size':final.stat().st_size,'sha256':sha(final),'verified':False,'scope':manifest['scope']}

@contextmanager
def unpack(path):
 with tempfile.TemporaryDirectory(prefix='slw-restore-') as folder:
  folder=Path(folder)
  with tarfile.open(path,'r:gz') as archive:
   members=archive.getmembers()
   if len(members)>50 or any(not item.isfile() or Path(item.name).name!=item.name or item.size>100*1024**3 for item in members):raise BackupFault('Invalid archive members')
   for member in members:
    with archive.extractfile(member) as source,(folder/member.name).open('wb') as target:shutil.copyfileobj(source,target)
  manifest=json.loads((folder/'manifest.json').read_text())
  if manifest.get('version')!=1:raise BackupFault('Unsupported backup format')
  for part in manifest['parts']:
   if Path(part['file']).name!=part['file'] or sha(folder/part['file'])!=part['sha256']:raise BackupFault('Archive checksum mismatch')
  yield folder,manifest


def restore_parts(folder,manifest,uri,require_empty=True):
 target=MongoClient(uri,serverSelectionTimeoutMS=5000,tz_aware=True)
 if require_empty:
  for database in {part['database'] for part in manifest['parts']}:
   if any(target[database][name].count_documents({},limit=1) for name in target[database].list_collection_names()):
    raise BackupFault('Restore target is not empty; no data was changed')
 with config_file(uri) as cfg:
  for part in manifest['parts']:
   command=['mongorestore','--config='+str(cfg),'--gzip','--stopOnError']
   if part['kind']=='archive':command+=['--archive='+str(folder/part['file'])]
   else:command+=['--db='+part['database'],'--collection='+part['collection'],'--drop',str(folder/part['file'])]
   tool(command)
 return target


def verify_record(record):
 path=root()/record['file']
 if sha(path)!=record['sha256']:raise BackupFault('Backup checksum mismatch')
 with tempfile.TemporaryDirectory(prefix='slw-check-db-') as dbpath,unpack(path) as (folder,manifest):
  process=subprocess.Popen(['mongod','--dbpath',dbpath,'--bind_ip','127.0.0.1','--port','37017','--nounixsocket','--wiredTigerCacheSizeGB','0.25','--setParameter','ttlMonitorEnabled=false'],stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
  uri='mongodb://127.0.0.1:37017/'
  scratch=MongoClient(uri,serverSelectionTimeoutMS=250,tz_aware=True)
  try:
   for _ in range(80):
    try:scratch.admin.command('ping');break
    except Exception:
     if process.poll() is not None:raise BackupFault('Temporary restore instance failed to start')
     time.sleep(.25)
   else:raise BackupFault('Temporary restore instance timed out')
   restored=restore_parts(folder,manifest,uri)
   checked=[]
   for namespace,expected in manifest['collections'].items():
    database,name=namespace.split('.',1);collection=restored[database][name]
    if collection.count_documents({})!=expected['count']:raise BackupFault('Restore count mismatch: '+namespace)
    for sample in expected['samples']:
     doc=collection.find_one({'_id':json_util.loads(sample['id'])})
     if doc is None or fingerprint(doc)!=sample['sha256']:raise BackupFault('Restore sample mismatch: '+namespace)
    checked.append({'namespace':namespace,'count':expected['count'],'samples':len(expected['samples'])})
   restored.close();return checked
  finally:
   scratch.close();process.terminate()
   try:process.wait(timeout=15)
   except subprocess.TimeoutExpired:process.kill();process.wait()


def encrypt_copy(record):
 if os.getenv('BACKUP_COPY_CONFIGURED')!='true':raise BackupFault('No host copy destination is configured')
 try:key=base64.urlsafe_b64decode(os.environ['BACKUP_ENCRYPTION_KEY'])
 except Exception:raise BackupFault('Backup encryption key is unavailable') from None
 if len(key)!=32:raise BackupFault('Backup encryption key must contain 32 bytes')
 destination=Path(os.getenv('BACKUP_COPY_ROOT','/offsite'));destination.mkdir(parents=True,exist_ok=True,mode=0o700)
 source=root()/record['file'];temporary=destination/(record['file']+'.partial');final=destination/(record['file']+'.slw.enc')
 nonce=os.urandom(12);encryptor=Cipher(algorithms.AES(key),modes.GCM(nonce)).encryptor()
 with source.open('rb') as src,temporary.open('wb') as dst:
  os.chmod(temporary,0o600);dst.write(b'SLWBACKUP1\n'+nonce)
  for chunk in iter(lambda:src.read(1024*1024),b''):dst.write(encryptor.update(chunk))
  dst.write(encryptor.finalize());dst.write(encryptor.tag)
 temporary.replace(final);return {'file':final.name,'size':final.stat().st_size,'sha256':sha(final)}


def decrypt_copy(source,target):
 key=base64.urlsafe_b64decode(os.environ['BACKUP_ENCRYPTION_KEY']);source=Path(source);target=Path(target)
 temporary=target.with_suffix(target.suffix+'.partial')
 try:
  with source.open('rb') as src,temporary.open('wb') as dst:
   os.chmod(temporary,0o600)
   if src.read(11)!=b'SLWBACKUP1\n':raise BackupFault('Unknown encrypted format')
   nonce=src.read(12);src.seek(-16,2);end=src.tell();tag=src.read(16);src.seek(23)
   decryptor=Cipher(algorithms.AES(key),modes.GCM(nonce,tag)).decryptor()
   while src.tell()<end:dst.write(decryptor.update(src.read(min(1024*1024,end-src.tell()))))
   dst.write(decryptor.finalize())
  temporary.replace(target)
 except Exception:
  temporary.unlink(missing_ok=True);raise BackupFault('Encrypted copy authentication failed') from None
