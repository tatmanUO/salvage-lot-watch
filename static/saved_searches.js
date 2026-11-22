const $=s=>document.querySelector(s);
let historyPage=1,historyRequest=0;
function node(tag,text,className){const el=document.createElement(tag);el.textContent=text;if(className)el.className=className;return el;}
function link(text,href){const el=node('a',text,'secondary');el.href=href;return el;}
function renderPreviews(root,item,samples,count){
 root.replaceChildren();
 if(!samples.length){root.append(node('p',count?'Photos unavailable for current matches.':'No current matches.','field-hint'));return;}
 for(const sample of samples){
  const title=[sample.year,sample.make,sample.model].filter(Boolean).join(' ')||`Lot ${sample.lot_number}`;
  const location=[sample.city,sample.state].filter(Boolean).join(', ');
  const preview=node('a','','saved-search-preview');preview.href=`/lots/${encodeURIComponent(sample.lot_number)}?return_to=${encodeURIComponent('/?'+new URLSearchParams({inventory:'current',...item.criteria}))}&inventory=${item.criteria.inventory||'current'}`;
  preview.setAttribute('aria-label',`View ${title}${location?' in '+location:''}`);
  const frame=node('span','','saved-preview-image'),fallback=node('span','Photo unavailable','saved-preview-fallback');frame.append(fallback);
  if(sample.thumbnail_url&&/^https:\/\/cs\.copart\.com\//.test(sample.thumbnail_url)){
   const image=document.createElement('img');image.alt=title;image.width=144;image.height=108;image.loading='lazy';image.decoding='async';image.addEventListener('load',()=>fallback.hidden=true);image.addEventListener('error',()=>{image.hidden=true;fallback.hidden=false;});image.src=sample.thumbnail_url;frame.append(image);
  }
  preview.append(frame,node('span',title,'saved-preview-title'));if(location)preview.append(node('span',location,'saved-preview-location'));root.append(preview);
 }
}
async function loadSearches(){
 try{
  const data=await Site.api('/api/saved-searches');const user=Site.user();
  $('#saved-account-note').textContent=user?'Turning on a search starts with current matches as its baseline. Future new matches can alert you. Phone push also requires notification settings.':'Sign in to enable alerts and modify saved searches. Guest searches are temporary and will be lost when the browser session ends. Create an account to keep them.';
  const container=$('#saved-searches');container.replaceChildren();
  for(const item of data.items){
   const card=node('article','','saved-search-card');card.dataset.searchId=item.id;
   const info=node('div','','saved-search-info'),previews=node('div','','saved-search-previews');previews.setAttribute('aria-label','Sample matching vehicles');previews.append(node('p','Loading sample vehicles…','field-hint'));
   info.append(node('h2',item.name));
   const status=node('p','Checking current matches…','field-hint');info.append(status);
   async function loadStatus(){try{const value=await Site.api(`/api/saved-searches/${item.id}/status`);renderPreviews(previews,item,value.samples||[],value.match_count);status.textContent=`${value.match_count.toLocaleString()} current matches · Last checked for alerts: ${value.last_checked_at?new Date(value.last_checked_at).toLocaleString():'Not checked yet'} · ${value.enabled?(value.methods.join(', ')||'No active delivery methods'):'Alerts paused'}`;}catch(e){status.textContent=e.message;previews.replaceChildren(node('p','Sample vehicles unavailable.','field-hint'));}}
   loadStatus();
   const summary=node('p',Object.entries(item.criteria).map(([key,value])=>`${key.replaceAll('_',' ')}: ${value}`).join(' · ')||'All inventory','field-hint');info.append(summary);
   const actions=node('div','','notification-actions');
   actions.append(link('Open results','/?'+new URLSearchParams({inventory:'current',...item.criteria})));
   if(user)actions.append(link('Modify search','/?edit_search='+encodeURIComponent(item.id)));
   const enabled=document.createElement('input');enabled.type='checkbox';enabled.checked=!!item.alerts.enabled;enabled.disabled=!user;
   const label=node('label','','check-label');label.append(enabled,node('span','Search alerts on'));
   const push=document.createElement('input');push.type='checkbox';push.checked=!!item.alerts.push;push.disabled=!user;
   const pushLabel=node('label','','check-label');pushLabel.append(push,node('span','Phone push (ntfy)'));
   async function update(){enabled.disabled=push.disabled=true;$('#saved-status').textContent='Saving alert settings…';
    try{await Site.api(`/api/saved-searches/${item.id}/alerts`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:enabled.checked,push:push.checked})});$('#saved-status').textContent=`Updated ${item.name}`;}
    catch(e){enabled.checked=!!item.alerts.enabled;push.checked=!!item.alerts.push;$('#saved-status').textContent=e.message;}
    finally{loadStatus();item.alerts={enabled:enabled.checked,push:push.checked};enabled.disabled=push.disabled=false;}
   }
   enabled.addEventListener('change',update);push.addEventListener('change',update);
   const remove=node('button','Delete','secondary');remove.addEventListener('click',async()=>{if(!confirm(`Delete saved search “${item.name}”?`))return;remove.disabled=true;try{await Site.api('/api/saved-searches/'+item.id,{method:'DELETE'});$('#saved-status').textContent=`Deleted ${item.name}`;await loadSearches();}catch(e){$('#saved-status').textContent=e.message;remove.disabled=false;}});
   actions.append(remove);const alertOptions=node('div','','saved-search-alert-options');const daily=node('label','','check-label'),dailyInput=document.createElement('input');dailyInput.type='checkbox';dailyInput.checked=!item.auction_muted&&(!!item.daily_auction||data.daily_all);if(data.daily_all)dailyInput.title='Included by account settings. Uncheck to mute this search’s auction notifications.';daily.append(dailyInput,node('span','Daily auction list'));dailyInput.addEventListener('change',async()=>{dailyInput.disabled=true;try{await Site.api('/api/daily-auctions/sources/search/'+item.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:dailyInput.checked})});if(!Site.user())Site.guestNotice();}catch(e){dailyInput.checked=!dailyInput.checked;$('#saved-status').textContent=e.message;}finally{dailyInput.disabled=false;}});alertOptions.append(label,pushLabel,daily);info.append(actions,alertOptions);card.append(info,previews);container.append(card);
  }
  if(data.items.length&&!user)Site.guestNotice();
  if(!data.items.length)container.append(node('p','No saved searches yet. Apply filters on Inventory and choose Save this search.'));
 }catch(e){$('#saved-status').textContent=e.message;}
}
async function loadHistory(){
 const request=++historyRequest;const selected=$('#history-search').value;
 const body=$('#delivery-history');body.replaceChildren();$('#history-previous').disabled=$('#history-next').disabled=true;
 $('#history-search').disabled=!Site.user();
 if(!Site.user()){$('#history-search').replaceChildren(new Option('All searches',''));$('#history-status').textContent='Sign in to view your alert delivery history.';$('#history-page').textContent='';return;}
 try{
  const data=await Site.api('/api/saved-searches/history?'+new URLSearchParams({page:historyPage,search_id:selected}));if(request!==historyRequest)return;
  $('#history-search').replaceChildren(new Option('All searches',''),...(data.searches||[]).map(item=>new Option(item.name,item.id)));$('#history-search').value=selected;
  $('#history-status').textContent=data.total?'':(selected?'No alert deliveries for this search.':'No alerts have been sent for your saved searches yet.');
  for(const item of data.items){const row=document.createElement('tr');row.append(node('td',new Date(item.sent_at||item.time).toLocaleString()),node('td',item.search_name));const lot=document.createElement('td');const a=node('a',item.lot_id);a.href='/lots/'+encodeURIComponent(item.lot_id);lot.append(a);if(item.reason)lot.append(node('p',item.reason,'field-hint'));row.append(lot,node('td',item.method),node('td',item.status==='sent'?'Sent (provider accepted)':item.status));body.append(row);}
  $('#history-page').textContent=`Page ${historyPage} of ${Math.max(1,Math.ceil(data.total/30))}`;$('#history-previous').disabled=historyPage<=1;$('#history-next').disabled=historyPage*30>=data.total;
 }catch(e){$('#history-status').textContent=e.message;}
}
$('#history-search').addEventListener('change',()=>{historyPage=1;loadHistory();});
$('#refresh-history').addEventListener('click',loadHistory);
$('#history-previous').addEventListener('click',()=>{historyPage--;loadHistory();});
$('#history-next').addEventListener('click',()=>{historyPage++;loadHistory();});
function reload(){historyPage=1;$('#history-search').value='';loadSearches();loadHistory();}
window.addEventListener('accountchange',reload);Site.ready.then(reload);
