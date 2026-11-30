const $=s=>document.querySelector(s);
function el(tag,text){const node=document.createElement(tag);node.textContent=text;return node;}
function date(value){return value?new Date(value).toLocaleString():'Not scheduled';}
function message(error){$('#admin-message').textContent=error.message||String(error);}
function dlRow(dl,label,value){const row=el('div','');row.append(el('dt',label),el('dd',value));dl.append(row);}
let nonPassingRuns=false,overviewVersion=0;
async function overview(){
 const version=++overviewVersion;
 try{const params=new URLSearchParams(new FormData($('#metric-range')));if(nonPassingRuns)params.set('outcome','non_passing');const data=await Site.api('/api/admin/overview?'+params);if(version!==overviewVersion)return;
  const cards=$('#metric-cards');cards.replaceChildren();
  for(const [label,value] of [['Inventory lots',data.inventory_count],['Search requests',data.metrics.search||0],['Vehicle detail views',data.metrics.detail||0],['Searches saved',data.metrics.saved_search||0],['Active accounts',data.metrics.active_accounts||0]]){const card=el('article','');card.append(el('p',label),el('strong',new Intl.NumberFormat('en-US').format(value)));cards.append(card);}
  const dl=$('#refresh-status');dl.replaceChildren();dlRow(dl,'Last successful import',data.control.last_success?date(data.control.last_success):data.snapshot.published_at?date(data.snapshot.published_at):'No successful import yet');dlRow(dl,'Snapshot downloaded',date(data.snapshot.downloaded_at));dlRow(dl,'Next scheduled run',date(data.control.next_run));dlRow(dl,'Automatic retry',data.control.retry_at?date(data.control.retry_at):'None pending');dlRow(dl,'Worker status',data.control.running_until&&new Date(data.control.running_until)>new Date()?'Running':data.control.pending?'Queued':'Idle');
  const runs=$('#recent-runs');runs.replaceChildren();if(!data.runs.length)runs.textContent=nonPassingRuns?'No non-passing attempts found.':'No scheduled or manual worker runs yet.';
  if(data.runs.length){const scroll=el('div','');scroll.className='table-scroll';const table=el('table','');table.className='refresh-history-table';const head=el('thead',''),headers=el('tr','');for(const title of ['Started','Completed','Source','Attempt','Outcome','Details / retry'])headers.append(el('th',title));head.append(headers);table.append(head);const body=el('tbody','');
  for(const run of data.runs){const row=el('tr','');const status=run.status||(run.success?'passed':'failed');const outcome=el('td',status==='passed'?'Passed':status==='running'?'Running':'Fault');outcome.className='run-status '+status;
   const counts=run.report?`Read ${run.report.rows_read??'—'} · inserted ${run.report.inserted??'—'} · updated ${run.report.modified??'—'} · removed ${run.report.removed??'—'} · skipped ${run.report.rows_skipped??'—'}`:'';
   const detail=status==='failed'?`${({FeedDownloadError:'Feed download failed',FeedImportError:'CSV validation or import failed',WorkerInterrupted:'Worker interrupted'})[run.error_code]||run.error_code||'Unknown fault'}${run.fault_details?.http_status?' (HTTP '+run.fault_details.http_status+')':''} · ${run.retry_at?(run.retry_run_id?'Retry was started':'Retry scheduled '+date(run.retry_at)):run.attempt===2?'Retry faulted; no further retry':'No retry recorded'}`:status==='running'?'Background worker is processing inventory':counts||'Completed';
   row.append(el('td',date(run.started_at)),el('td',run.completed_at?date(run.completed_at):'In progress'),el('td',run.trigger||'Previous run'),el('td',String(run.attempt||1)+' / 2'),outcome,el('td',detail));body.append(row);}
   table.append(body);scroll.append(table);runs.append(scroll);}

  $('#unclaimed-count').textContent=`${data.unclaimed_searches} existing local searches have no owner.`;$('#claim-searches').disabled=!data.unclaimed_searches;
 }catch(e){message(e);}
}
let usersPage=1,usersVersion=0,usersController=null,usersTimer=null;
async function users(){
 const version=++usersVersion;usersController?.abort();const controller=new AbortController();usersController=controller;
 $('#users-status').textContent='Searching users…';$('#users-body').setAttribute('aria-busy','true');
 try{
  const data=await Site.api('/api/admin/users?'+new URLSearchParams({email:$('#user-search').value.trim(),page:usersPage}),{signal:controller.signal});if(version!==usersVersion)return;
  const body=$('#users-body');body.replaceChildren();
  $('#users-status').textContent=`${data.total} matching user${data.total===1?'':'s'}`;
  for(const user of data.items){
   const tr=el('tr','');tr.append(el('td',user.email));const role=el('select','');role.setAttribute('aria-label',`Role for ${user.email}`);
   for(const value of ['user','admin']){const option=el('option',value);option.value=value;role.append(option);}role.value=user.role;const roleCell=el('td','');roleCell.append(role);
   const active=el('input','');active.type='checkbox';active.checked=user.active;active.setAttribute('aria-label',`Active status for ${user.email}`);const activeCell=el('td','');activeCell.append(active);
   tr.append(roleCell,activeCell,el('td',date(user.created_at)),el('td',user.last_activity?date(user.last_activity):'Never'));
   const usage=el('td',''),m=user.metrics||{};usage.append(el('strong',m.recently_active?'Active recently':m.last_active_at?'Last active '+date(m.last_active_at):'Activity timing not recorded'),el('p',`${activityDuration(m.active_seconds||0)} active · ${m.visits||0} visits`),el('p',`${m.searches||0} searches · ${m.detail_views||0} vehicle views`));tr.append(usage);
   const save=el('button','Save');save.className='secondary';save.addEventListener('click',async()=>{save.disabled=true;try{await Site.api('/api/admin/users/'+user._id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({role:role.value,active:active.checked})});$('#admin-message').textContent='Account updated.';await users();}catch(e){message(e);}finally{save.disabled=false;}});
   const remove=el('button','Delete');remove.className='secondary delete-user';remove.setAttribute('aria-label',`Delete user ${user.email}`);remove.disabled=user._id===Site.user()?._id;
   remove.addEventListener('click',async()=>{if(!confirm(`Delete ${user.email}? This permanently removes their account, saved searches, watchlist, and alerts.`))return;remove.disabled=save.disabled=true;try{await Site.api('/api/admin/users/'+user._id,{method:'DELETE'});$('#admin-message').textContent=`Deleted ${user.email}.`;if(data.items.length===1&&usersPage>1)usersPage--;await users();}catch(e){message(e);remove.disabled=save.disabled=false;}});
   const cell=el('td','');cell.className='user-actions';const password=el('button','Change password');password.className='secondary';password.setAttribute('aria-label',`Change password for ${user.email}`);password.addEventListener('click',()=>openPasswordReset(user));const activity=el('button','Activity');activity.className='secondary';activity.setAttribute('aria-label',`Activity for ${user.email}`);activity.addEventListener('click',()=>openUserActivity(user));cell.append(save,password,activity,remove);tr.append(cell);body.append(tr);
  }
  $('#users-previous').disabled=usersPage<=1;$('#users-next').disabled=usersPage*data.page_size>=data.total;$('#users-page').textContent=`Page ${usersPage} of ${Math.max(1,Math.ceil(data.total/data.page_size))}`;
 }catch(e){if(e.name!=='AbortError'&&version===usersVersion){message(e);$('#users-status').textContent=e.message;}}
 finally{if(version===usersVersion)$('#users-body').removeAttribute('aria-busy');}
}
$('#user-search').addEventListener('input',()=>{clearTimeout(usersTimer);usersVersion++;usersController?.abort();usersPage=1;$('#users-status').textContent='Searching users…';usersTimer=setTimeout(users,180);});
$('#users-previous').addEventListener('click',()=>{usersPage--;users();});$('#users-next').addEventListener('click',()=>{usersPage++;users();});
$('#open-create-user').addEventListener('click',()=>{$('#create-user-status').textContent='';$('#create-user-dialog').showModal();$('#create-user-email').focus();});
$('#close-create-user').addEventListener('click',()=>$('#create-user-dialog').close());
$('#create-user-form').addEventListener('submit',async event=>{
 event.preventDefault();const form=event.target,button=form.querySelector('button');button.disabled=true;$('#create-user-status').textContent='Creating user…';
 try{const result=await Site.api('/api/admin/users',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:$('#create-user-email').value,password:$('#create-user-password').value,role:$('#create-user-role').value,active:$('#create-user-active').checked})});form.reset();$('#create-user-dialog').close();$('#admin-message').textContent=`Created ${result.user.email}.`;$('#user-search').value=result.user.email;usersPage=1;await users();}
 catch(e){$('#create-user-status').textContent=e.message;}finally{button.disabled=false;}
});
async function settings(){try{const data=await Site.api('/api/admin/settings');const form=$('#refresh-settings');for(const [key,value] of Object.entries(data.refresh)){const field=form.elements.namedItem(key);if(field.type==='checkbox')field.checked=value;else{field.value=value;field.min=data.minimum_interval;field.max=10080;}}$('#random-range').hidden=!form.elements.randomize.checked;$('#feed-rate').textContent=`Minimum ${data.minimum_interval} minutes between attempts, including manual refreshes. Confirm your feed agreement before changing the deployment minimum.`;$('#key-status').textContent=data.key_configured?'Key configured · ••••••••':'No key configured';}catch(e){message(e);}}
for(const name of ['overview','users','activity','settings','performance'])$('#tab-'+name).addEventListener('click',()=>{for(const other of ['overview','users','activity','settings','performance']){$('#'+other).hidden=other!==name;$('#tab-'+other).setAttribute('aria-selected',String(other===name));}({overview,users,activity:()=>loadVisits(1),settings,performance:()=>window.AdminPerformance.load()}[name])();});
$('#metric-range').addEventListener('submit',e=>{e.preventDefault();overview();});
$('#refresh-settings').elements.randomize.addEventListener('change',()=>{$('#random-range').hidden=!$('#refresh-settings').elements.randomize.checked;});
$('#refresh-settings').addEventListener('submit',async e=>{e.preventDefault();const form=e.target;const data={enabled:form.elements.enabled.checked,randomize:form.elements.randomize.checked};for(const key of ['interval_minutes','minimum_minutes','maximum_minutes'])data[key]=Number(form.elements[key].value);try{await Site.api('/api/admin/settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});$('#admin-message').textContent='Refresh settings saved.';}catch(error){message(error);}});
$('#feed-key-form').addEventListener('submit',async e=>{e.preventDefault();const input=$('#feed-api-key');try{await Site.api('/api/admin/feed-key',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({api_key:input.value})});input.value='';$('#key-status').textContent='Key configured · ••••••••';$('#admin-message').textContent='Feed key replaced.';}catch(error){input.value='';message(error);}});
async function requestRefresh(){
 const buttons=[$('#manual-refresh'),$('#schedule-refresh-now')];buttons.forEach(button=>button.disabled=true);
 $('#schedule-refresh-status').textContent='Requesting refresh…';
 try{await Site.api('/api/admin/refresh',{method:'POST'});const text='Refresh queued for the background worker. View progress in Overview.';$('#admin-message').textContent=text;$('#schedule-refresh-status').textContent=text;overview();}
 catch(error){message(error);$('#schedule-refresh-status').textContent=error.message;}
 finally{buttons.forEach(button=>button.disabled=false);}
}
$('#manual-refresh').addEventListener('click',requestRefresh);
$('#schedule-refresh-now').addEventListener('click',requestRefresh);
$('#claim-searches').addEventListener('click',async()=>{try{const data=await Site.api('/api/admin/claim-local-searches',{method:'POST'});$('#admin-message').textContent=`Claimed ${data.claimed} local searches.`;overview();}catch(e){message(e);}});
const today=new Date(),week=new Date(Date.now()-7*86400000);$('#metric-range').elements.from.value=week.toISOString().slice(0,10);$('#metric-range').elements.to.value=today.toISOString().slice(0,10);
Site.ready.then(()=>{overview();settings();});

async function distanceSettings(){try{const data=await Site.api('/api/admin/distance-settings');$('#distance-refresh-days').value=data.refresh_days;$('#distance-table-status').textContent=`${data.rows} stored distances · Last rebuild: ${date(data.status.last_completed)} · Next: ${date(data.status.next_run)}`;}catch(e){message(e);}}
$('#distance-settings').addEventListener('submit',async event=>{event.preventDefault();try{await Site.api('/api/admin/distance-settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({refresh_days:Number($('#distance-refresh-days').value)})});$('#admin-message').textContent='Distance table interval saved.';distanceSettings();}catch(e){message(e);}});
$('#rebuild-distances').addEventListener('click',async()=>{try{await Site.api('/api/admin/distance-table/rebuild',{method:'POST'});$('#admin-message').textContent='Distance table rebuild queued for the worker.';}catch(e){message(e);}});
Site.ready.then(distanceSettings);

async function siteNotificationSettings(){try{
 const data=await Site.api('/api/admin/notification-settings');$('#site-notifications-in-app').checked=data.in_app;$('#site-notifications-push').checked=data.push;
 const container=$('#site-notification-categories');container.replaceChildren();
 for(const [key,label] of Object.entries(data.available_categories)){
  const row=el('label','');row.className='check-label';const input=el('input','');input.type='checkbox';input.value=key;input.checked=data.categories.includes(key);input.name='site_category';row.append(input,el('span',label));container.append(row);
 }
}catch(error){$('#site-notifications-status').textContent=error.message;}}
$('#site-notifications-form').addEventListener('submit',async event=>{
 event.preventDefault();const button=event.target.querySelector('button');button.disabled=true;
 try{const categories=[...$('#site-notification-categories').querySelectorAll('input:checked')].map(input=>input.value);
 await Site.api('/api/admin/notification-settings',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({in_app:$('#site-notifications-in-app').checked,push:$('#site-notifications-push').checked,categories})});
 $('#site-notifications-status').textContent='Site notification preferences saved. Use account Settings to subscribe your phone; changes apply to future events.';
 }catch(error){$('#site-notifications-status').textContent=error.message;}finally{button.disabled=false;}
});
Site.ready.then(siteNotificationSettings);
setInterval(()=>{if(!document.hidden&&!$('#overview').hidden)overview();},15000);

async function archiveSettings(){try{const data=await Site.api('/api/admin/archive');const list=$('#archive-status');list.replaceChildren();dlRow(list,'Removed lots retained',data.archived_lots.toLocaleString());dlRow(list,'Prior removal records',data.historical_versions.toLocaleString());dlRow(list,'Oldest removal',data.oldest_removed_at?date(data.oldest_removed_at):'No archived lots yet');dlRow(list,'Last retention cleanup',data.cleanup.checked_at?date(data.cleanup.checked_at):'Not run yet');$('#archive-keep-forever').checked=data.retention.forever;$('#archive-retention-count').value=data.retention.count;$('#archive-retention-period').value=data.retention.period;syncArchiveRetention();}catch(e){$('#archive-retention-status').textContent=e.message;}}
function syncArchiveRetention(){const disabled=$('#archive-keep-forever').checked;$('#archive-retention-count').disabled=disabled;$('#archive-retention-period').disabled=disabled;}
$('#archive-keep-forever').addEventListener('change',syncArchiveRetention);
$('#archive-retention-form').addEventListener('submit',async event=>{event.preventDefault();const button=event.target.querySelector('button');button.disabled=true;try{await Site.api('/api/admin/archive',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({forever:$('#archive-keep-forever').checked,count:Number($('#archive-retention-count').value),period:$('#archive-retention-period').value})});$('#archive-retention-status').textContent='Retention saved. Cleanup runs in the background.';await archiveSettings();}catch(e){$('#archive-retention-status').textContent=e.message;}finally{button.disabled=false;}});
Site.ready.then(archiveSettings);

let passwordResetUser=null;
function openPasswordReset(user){passwordResetUser=user;$('#reset-password-form').reset();$('#reset-password-email').textContent=user.email;$('#reset-password-status').textContent='';$('#reset-password-dialog').showModal();$('#reset-password-new').focus();}
$('#close-reset-password').addEventListener('click',()=>$('#reset-password-dialog').close());
$('#reset-password-dialog').addEventListener('close',()=>{$('#reset-password-form').reset();passwordResetUser=null;});
$('#reset-password-form').addEventListener('submit',async event=>{
 event.preventDefault();const target=passwordResetUser;if(!target)return;const button=event.target.querySelector('button'),status=$('#reset-password-status');
 if($('#reset-password-new').value!==$('#reset-password-confirm').value){status.textContent='New passwords do not match.';return;}
 button.disabled=true;status.textContent='Changing password…';
 try{await Site.api('/api/admin/users/'+encodeURIComponent(target._id)+'/password',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({password:$('#reset-password-new').value})});$('#reset-password-dialog').close();$('#admin-message').textContent=`Password changed for ${target.email}. Other sessions were signed out.`;}
 catch(e){status.textContent=e.message;}finally{button.disabled=false;}
});

$('#refresh-outcome-filter').addEventListener('click',()=>{nonPassingRuns=!nonPassingRuns;$('#refresh-outcome-filter').setAttribute('aria-pressed',String(nonPassingRuns));$('#refresh-outcome-filter').textContent=nonPassingRuns?'Show all outcomes':'Show non-passing outcomes';overview();});

let activityUser=null,activityVersion=0;
function activityDuration(seconds){if(seconds===null||seconds===undefined)return '—';seconds=Math.round(seconds);return seconds>=3600?`${Math.floor(seconds/3600)}h ${Math.floor(seconds%3600/60)}m`:seconds>=60?`${Math.floor(seconds/60)}m ${seconds%60}s`:`${seconds}s`;}
function openUserActivity(user){activityUser=user;$('#user-activity-email').textContent=user.email;$('#user-activity-dialog').showModal();loadUserActivity();}
async function loadUserActivity(){if(!activityUser)return;const version=++activityVersion;$('#user-activity-status').textContent='Loading user activity…';$('#user-activity-cards').replaceChildren();$('#user-activity-days').replaceChildren();$('#user-activity-visits').replaceChildren();try{
 const data=await Site.api('/api/admin/users/'+encodeURIComponent(activityUser._id)+'/activity?days='+$('#user-activity-period').value);if(version!==activityVersion)return;const m=data.metrics;
 const values=[['Active time',activityDuration(m.active_seconds)],['Visits',m.visits],['Average active time / visit',activityDuration(m.average_visit_seconds)],['Active days',m.active_days],['Search requests',m.searches],['Vehicle views',m.detail_views],['Watched vehicles',m.watched_vehicles],['Saved searches',m.saved_searches],['Unread alerts',m.unread_alerts],['Unexpired login sessions',m.login_sessions]];
 for(const [label,value] of values){const card=el('article','');card.append(el('p',label),el('strong',value));$('#user-activity-cards').append(card);}
 for(const row of data.daily){const tr=el('tr','');tr.append(el('td',row.day),el('td',activityDuration(row.active_seconds)),el('td',row.visits));$('#user-activity-days').append(tr);}
 for(const row of data.visits){const tr=el('tr','');tr.append(el('td',date(row.started_at)),el('td',date(row.last_active_at)),el('td',activityDuration(row.active_seconds)),el('td',activityDuration((new Date(row.last_active_at)-new Date(row.started_at))/1000)));$('#user-activity-visits').append(tr);}
 $('#user-activity-status').textContent=(data.tracking_started_at?'Activity timing available from '+date(data.tracking_started_at)+'. ':'Timing starts with this update; older session durations are unavailable. ')+(data.user.last_signin_at?'Last sign-in: '+date(data.user.last_signin_at)+'. ':'')+(data.daily.length?'':'No foreground activity recorded for this period.');
 }catch(e){if(version===activityVersion)$('#user-activity-status').textContent=e.message;}}
$('#close-user-activity').addEventListener('click',()=>$('#user-activity-dialog').close());$('#user-activity-dialog').addEventListener('close',()=>{activityUser=null;activityVersion++;});$('#user-activity-period').addEventListener('change',loadUserActivity);

$('#user-activity-refresh').addEventListener('click',loadUserActivity);

let visitPage=1, visitVersion=0;
async function loadVisits(page) {
 const version=++visitVersion, status=$('#visit-status'), rows=$('#visit-rows');
 const previous=$('#visit-previous'), next=$('#visit-next');
 previous.disabled=next.disabled=true;
 rows.replaceChildren();
 status.textContent='Loading visits…';
 const params=new URLSearchParams(new FormData($('#visit-filters')));
 params.set('page',page);
 try {
  const data=await Site.api('/api/admin/activity?'+params);
  if(version!==visitVersion)return;
  visitPage=data.page;
  for(const visit of data.visits) {
   const tr=el('tr','');
   const address=visit.ip?visit.ip+' · '+visit.ip_source:'—';
   for(const value of [visit.email||'—',address,date(visit.started_at),date(visit.last_active_at),
     activityDuration(visit.elapsed_seconds),activityDuration(visit.active_seconds),visit.recent?'Recent activity':'Idle'])
    tr.append(el('td',value));
   rows.append(tr);
  }
  status.textContent=data.visits.length?'Page '+visitPage:'No visits match these filters.';
  previous.disabled=visitPage<=1;
  next.disabled=!data.has_next;
 } catch(error) {
  if(version===visitVersion){status.textContent=error.message;previous.disabled=visitPage<=1;}
 }
}
$('#visit-filters').addEventListener('submit',event=>{event.preventDefault();loadVisits(1);});
$('#visit-previous').addEventListener('click',()=>loadVisits(visitPage-1));
$('#visit-next').addEventListener('click',()=>loadVisits(visitPage+1));
