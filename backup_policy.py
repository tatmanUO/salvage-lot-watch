"""Runtime backup settings, timezone schedules, retention and queue controls."""
from datetime import datetime,timedelta,time,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
import os,re,uuid
from refresh_service import mutex

DEFAULT={'enabled':True,'schedule':'interval','interval_minutes':1440,'daily_time':'03:00','timezone':'America/Los_Angeles',
 'daily_copies':7,'weekly_copies':4,'include_inventory':True,'include_history':True,
 'check_interval_hours':24,'copy_enabled':False,'copy_schedule':'every_backup','copy_interval_hours':24,
 'retry_minutes':15,'retry_limit':3,'stale_hours':48}

def now():return datetime.now(timezone.utc)
def settings(db):
 db.settings.update_one({'_id':'backups'},{'$setOnInsert':DEFAULT},upsert=True)
 return {key:db.settings.find_one({'_id':'backups'}).get(key,value) for key,value in DEFAULT.items()}

def validate(value):
 if not isinstance(value,dict) or set(value)!=set(DEFAULT):raise ValueError('Provide all backup settings')
 for key in ('enabled','include_inventory','include_history','copy_enabled'):
  if type(value[key]) is not bool:raise ValueError('Use boolean backup switches')
 limits={'interval_minutes':(5,43200),'daily_copies':(1,365),'weekly_copies':(0,104),'check_interval_hours':(1,8760),
         'copy_interval_hours':(1,8760),'retry_minutes':(1,1440),'retry_limit':(0,10),'stale_hours':(1,8760)}
 for key,(low,high) in limits.items():
  if type(value[key]) is not int or not low<=value[key]<=high:raise ValueError(f'{key} must be {low}–{high}')
 if value['schedule'] not in ('interval','daily') or value['copy_schedule'] not in ('every_backup','interval'):raise ValueError('Invalid backup schedule')
 if not isinstance(value['daily_time'],str) or not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',value['daily_time']):raise ValueError('Use a daily time in HH:MM format')
 try:ZoneInfo(value['timezone'])
 except (ZoneInfoNotFoundError,ValueError,TypeError):raise ValueError('Choose an IANA timezone such as America/Los_Angeles') from None
 if value['copy_enabled'] and os.getenv('BACKUP_COPY_CONFIGURED')!='true':raise ValueError('A host copy destination must be configured before enabling copying')
 return value

def next_run(config,instant):
 if not config['enabled']:return None
 if config['schedule']=='interval':return instant+timedelta(minutes=config['interval_minutes'])
 zone=ZoneInfo(config['timezone']);local=instant.astimezone(zone);hour,minute=map(int,config['daily_time'].split(':'))
 for offset in range(3):
  candidate=datetime.combine(local.date()+timedelta(days=offset),time(hour,minute),tzinfo=zone).replace(fold=0).astimezone(timezone.utc)
  if candidate>instant:return candidate
 raise ValueError('Could not calculate the next backup time')

def retention_ids(records,config):
 """Latest per calendar day/week; last verified copy always survives."""
 valid=sorted((r for r in records if not r.get('deleted')),key=lambda r:r['created_at'],reverse=True)
 keep=set();days=set();weeks=set();zone=ZoneInfo(config['timezone'])
 for record in valid:
  stamp=datetime.fromisoformat(record['created_at']).astimezone(zone);day=stamp.date();week=stamp.isocalendar()[:2]
  if day not in days and len(days)<config['daily_copies']:keep.add(record['id']);days.add(day)
  if week not in weeks and len(weeks)<config['weekly_copies']:keep.add(record['id']);weeks.add(week)
 verified=next((r for r in valid if r.get('verified')),None)
 if verified:keep.add(verified['id'])
 return keep

def queue(db,kind='backup'):
 if kind not in ('backup','check','copy'):raise ValueError('Invalid backup operation')
 with mutex(db,'backup-controls') as token:
  if not token:raise ValueError('Backup controls are busy')
  state=db.backup_control.find_one({'_id':'service'}) or {}
  if state.get('running') or state.get('pending'):raise ValueError('A backup operation is already queued or running')
  db.backup_control.update_one({'_id':'service'},{'$set':{'pending':kind,'requested_at':now(),'request_id':uuid.uuid4().hex}},upsert=True)
 return True

def status(db):
 config=settings(db);state=db.backup_control.find_one({'_id':'service'},{'_id':0}) or {}
 stamp=state.get('last_success');stale=not stamp or now()-stamp>timedelta(hours=config['stale_hours'])
 return {'settings':config,'status':state,'stale':stale,'copy_configured':os.getenv('BACKUP_COPY_CONFIGURED')=='true',
         'runs':list(db.backup_runs.find({}, {'_id':0}).sort('started_at',-1).limit(30))}
