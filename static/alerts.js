const $=s=>document.querySelector(s);
let page=1,items=[],selected=new Set(),allSelected=false,excluded=new Set(),selectedBefore=null,selectionTotal=0,total=0,unreadCount=0,currentBefore=null,loading=false,deleting=false,loadVersion=0,loadController;
function node(tag,text){const element=document.createElement(tag);if(text)element.textContent=text;return element;}
function clearSelection(){selected.clear();excluded.clear();allSelected=false;selectedBefore=null;selectionTotal=0;}
function includedInSnapshot(item){const received=item.received_at||item.matched_at;if(typeof received==='string'&&received.endsWith('+00:00')&&selectedBefore?.endsWith('+00:00'))return received<=selectedBefore;return !received||new Date(received).getTime()<=new Date(selectedBefore).getTime();}
function isSelected(item){return selected.has(item.id)||(allSelected&&includedInSnapshot(item)&&!excluded.has(item.id));}
function syncSelection(){
 const all=$('#alerts-select-all'),count=allSelected?Math.max(0,selectionTotal-excluded.size)+selected.size:selected.size;
 all.checked=total>0&&count===total;all.indeterminate=count>0&&!all.checked;all.disabled=loading||deleting||!total;
 $('#alerts-selected-count').textContent=`${count} selected`;$('#delete-alerts').disabled=loading||deleting||!count;
 $('#read-all').disabled=loading||deleting||!unreadCount;$('#alerts-previous').disabled=loading||deleting||page<=1;$('#alerts-next').disabled=loading||deleting||page*30>=total;
 for(const card of $('#alerts-inbox').children){const item=items.find(item=>item.id===card.dataset.alertId),checked=item&&isSelected(item);card.classList.toggle('is-selected',checked);const box=card.querySelector('.alert-select');box.checked=!!checked;box.disabled=loading||deleting;}
}
async function load(feedback=''){
 const version=++loadVersion;loadController?.abort();loadController=new AbortController();loading=true;syncSelection();
 try{
  const data=await Site.api('/api/alerts?page='+page,{signal:loadController.signal});if(version!==loadVersion)return;
  if(page>1&&page>Math.max(1,Math.ceil(data.total/30))){page=Math.max(1,Math.ceil(data.total/30));return load(feedback);}
  items=data.items;total=data.total;unreadCount=data.unread;currentBefore=data.selection_before||new Date().toISOString();
  $('#inbox-unread').textContent=`(${data.unread} unread)`;const inbox=$('#alerts-inbox');inbox.replaceChildren();
  $('#alerts-status').textContent=feedback||(data.total?'':'No alerts yet. Future saved-search and watchlist updates will appear here.');
  for(const alert of items){
   const card=node('article');card.className='alert-card'+(alert.read_at?'':' unread');card.dataset.alertId=alert.id;
   const selectLabel=node('label');selectLabel.className='alert-select-label';const checkbox=node('input');checkbox.type='checkbox';checkbox.className='alert-select';checkbox.setAttribute('aria-label',`Select alert for ${alert.vehicle}`);checkbox.addEventListener('change',()=>{if(allSelected&&includedInSnapshot(alert)){if(checkbox.checked)excluded.delete(alert.id);else excluded.add(alert.id);}else{if(checkbox.checked)selected.add(alert.id);else selected.delete(alert.id);}syncSelection();});selectLabel.append(checkbox);
   const content=node('div');content.className='alert-content';const title=node('h2'),link=node('a',alert.vehicle);link.href=['daily_auction','auction_reminder'].includes(alert.kind)?'/daily-auctions':alert.kind==='site'?'/admin':alert.kind==='lot_watch'?'/watchlist':'/lots/'+encodeURIComponent(alert.lot_id);title.append(link);
   const details=node('p',['site','daily_auction','auction_reminder'].includes(alert.kind)?[alert.message,new Date(alert.matched_at).toLocaleString()].join(' · '):[alert.reason,alert.yard,alert.kind==='lot_watch'?'Watchlist':`Search: ${alert.search_name}`,new Date(alert.matched_at).toLocaleString()].filter(Boolean).join(' · '));
   let vehiclePrice=null;if(alert.price>0){const formatted=Currency.format(alert.price,alert.currency||'USD');const price=node('p','Buy It Now '+formatted);price.dataset.feeAmount=alert.price;price.dataset.feeLabel='Buy It Now';price.dataset.feeCurrency=alert.currency||'';price.dataset.feeContext=JSON.stringify(alert);vehiclePrice=price;}
   const push=node('p',alert.push_status?'Push: '+alert.push_status:'In-app alert');push.className='field-hint';
   const read=node('button',alert.read_at?'Read':'Mark as read');read.className='secondary';read.disabled=!!alert.read_at;
   read.addEventListener('click',async()=>{read.disabled=true;try{await Site.api('/api/alerts/'+alert.id,{method:'PATCH'});await load();window.dispatchEvent(new CustomEvent('alertschange'));}catch(e){$('#alerts-status').textContent=e.message;read.disabled=false;}});
   content.append(title,details,...(vehiclePrice?[vehiclePrice]:[]),push,read);card.append(selectLabel,content);inbox.append(card);
  }
  $('#read-all').disabled=!data.unread;$('#alerts-previous').disabled=page<=1;$('#alerts-next').disabled=page*30>=data.total;$('#alerts-page').textContent=`Page ${page} of ${Math.max(1,Math.ceil(data.total/30))}`;
 }catch(e){if(e.name!=='AbortError'&&version===loadVersion)$('#alerts-status').textContent=e.message;}
 finally{if(version===loadVersion){loading=false;syncSelection();}}
}
$('#alerts-select-all').addEventListener('change',event=>{clearSelection();if(event.target.checked){allSelected=true;selectedBefore=currentBefore;selectionTotal=total;}syncSelection();});
$('#delete-alerts').addEventListener('click',async()=>{
 const ids=[...selected];if((!allSelected&&!ids.length)||deleting)return;
 const body=allSelected?{all:true,before:selectedBefore,except_ids:[...excluded],include_ids:ids}:{ids};
 deleting=true;syncSelection();$('#alerts-status').textContent='Deleting selected alerts…';
 try{const result=await Site.api('/api/alerts',{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});clearSelection();await load(`${result.deleted} alert${result.deleted===1?'':'s'} deleted.`);window.dispatchEvent(new CustomEvent('alertschange'));}
 catch(e){$('#alerts-status').textContent=e.message;}finally{deleting=false;syncSelection();}
});
$('#read-all').addEventListener('click',async()=>{try{await Site.api('/api/alerts/read-all',{method:'POST'});await load();window.dispatchEvent(new CustomEvent('alertschange'));}catch(e){$('#alerts-status').textContent=e.message;}});
$('#alerts-previous').addEventListener('click',()=>{page--;load();});$('#alerts-next').addEventListener('click',()=>{page++;load();});
window.addEventListener('accountchange',()=>{clearSelection();items=[];total=0;unreadCount=0;$('#alerts-inbox').replaceChildren();page=1;load();});Site.ready.then(()=>load());

window.addEventListener('currencychange',()=>load());
