/* Shared watch controls for result cards, detail pages and the watchlist. */
(()=>{
 let watches=new Map(),generation=0,selectedWatches=new Set(),deletingWatches=false,addingDaily=false,clearingAlerts=false;
 const buttons=new Set();
 const el=(tag,text)=>{const n=document.createElement(tag);if(text)n.textContent=text;return n;};
 function paint(){for(const b of buttons){if(!b.isConnected){buttons.delete(b);continue;}const watched=watches.has(b.dataset.watchLot);b.textContent=watched?'Watching ✓':'Watch';b.setAttribute('aria-pressed',String(watched));}}
 async function refresh(){const token=++generation;watches.clear();paint();try{const data=await Site.api('/api/watchlist');if(token!==generation)return;watches=new Map(data.items.map(x=>[x.lot_id,x]));const existing=new Set(data.items.map(item=>item.id));selectedWatches=new Set([...selectedWatches].filter(id=>existing.has(id)));paint();render(data);syncWatchSelection();}catch(e){const status=document.querySelector('#watchlist-status');if(status)status.textContent=e.message;}}
 function button(lot){const b=el('button','Watch');b.type='button';b.className='secondary watch-button';b.dataset.watchLot=String(lot);b.setAttribute('aria-label','Watch vehicle '+lot);buttons.add(b);b.addEventListener('click',async()=>{b.disabled=true;try{const item=watches.get(String(lot));if(item)await Site.api('/api/watchlist/'+item.id,{method:'DELETE'});else await Site.api('/api/watchlist',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({lot_id:String(lot)})});await refresh();if(!item)Site.guestNotice();}catch(e){window.alert(e.message);}finally{b.disabled=false;}});queueMicrotask(paint);return b;}
 function lastChange(item){
  const section=el('section');section.className='watch-last-change';section.setAttribute('aria-label','Last vehicle change');
  const change=item.last_change;
  if(!change){section.classList.add('watch-last-change-empty');section.append(el('p','Last change: No changes recorded yet.'));return section;}
  const heading=el('div');heading.className='watch-last-change-heading';heading.append(el('h4','Last change'));
  const instant=new Date(change.observed_at),time=el('time','Observed '+instant.toLocaleString());if(!Number.isNaN(instant.valueOf()))time.dateTime=instant.toISOString();heading.append(time);section.append(heading);
  const before=change.before||{},after=change.after||{},list=el('ul');
  function line(label,previous,current){const row=el('li');row.append(el('span',label+': '),el('span',previous),document.createTextNode(' → '),el('strong',current));list.append(row);}
  function price(value,currency){if(!(value>0))return 'Unavailable';return Currency.format(value,currency,2);}
  function status(value,field){if(!value)return 'Unknown';if(field==='run_status'&&value==='DEFAULT')return 'NONE';if(field==='condition_type')return ({D:'Run & Drive (D)',S:'Engine starts (S)',E:'Enhancement program (E)',N:'Unspecified (N)'})[value]||value;return value;}
  if(before.listed!==after.listed)line('Inventory',before.listed?'Listed':'Not listed',after.listed?'Listed':'Not listed');
  else if(before.listed&&after.listed){
   for(const [field,label] of [['sale_status','Sale status'],['run_status','Run status'],['condition_type','Condition']])if(before[field]!==after[field])line(label,status(before[field],field),status(after[field],field));
   if((before.price>0||after.price>0)&&(before.price!==after.price||before.currency!==after.currency))line('Buy It Now',price(before.price,before.currency),price(after.price,after.currency));
  }
  section.append(list);return section;
 }
 function render(data){const root=document.querySelector('#watchlist-items');if(!root)return;root.replaceChildren();const status=document.querySelector('#watchlist-status');status.textContent=watches.size?`${watches.size} watched vehicles`:'Your watchlist is empty. Use Watch on a search result or vehicle page.';
 if(!data)return;
 if(!Site.user()&&watches.size)Site.guestNotice();
 for(const item of watches.values()){
 const v=item.vehicle||{},current=item.current||item.state,card=el('article');card.className='lot-card watch-card';card.dataset.noteLot=item.lot_id;card.dataset.feeContext=JSON.stringify(item.vehicle||{});
 const photo=el('div');photo.className='lot-photo';const open=el(current.listed?'a':'div');open.className='photo-open';if(current.listed)open.href='/lots/'+encodeURIComponent(item.lot_id);
 const missing=el('span','Photo unavailable');missing.className='field-hint';open.append(missing);
 if(v.thumbnail_url&&/^https:\/\/cs\.copart\.com\//.test(v.thumbnail_url)){const image=el('img');image.alt=[v.year,v.make,v.model].filter(Boolean).join(' ');image.loading='lazy';image.decoding='async';image.width=144;image.height=108;image.addEventListener('load',()=>{missing.hidden=true;image.classList.add('loaded');});image.addEventListener('error',()=>{image.hidden=true;missing.hidden=false;});image.src=v.thumbnail_url;open.append(image);}
 photo.append(open);const selectLabel=el('label');selectLabel.className='watch-select-label';const select=el('input');select.type='checkbox';select.className='watch-select';select.setAttribute('aria-label',`Select watched vehicle ${item.lot_id}`);select.checked=selectedWatches.has(item.id);select.disabled=deletingWatches;select.addEventListener('change',()=>{if(select.checked)selectedWatches.add(item.id);else selectedWatches.delete(item.id);syncWatchSelection();});selectLabel.append(select);card.dataset.watchId=item.id;card.append(selectLabel,photo);const body=el('div');body.className='card-body';const heading=el('h3'),title=el(current.listed?'a':'span',[v.year,v.make,v.model].filter(Boolean).join(' ')||'Vehicle');title.className='vehicle-title';if(current.listed)title.href='/lots/'+encodeURIComponent(item.lot_id);heading.append(title);const headingRow=el('div');headingRow.className='card-heading';headingRow.append(heading);body.append(headingRow);
 const location=el('p',[[v.city,v.state].filter(Boolean).join(', ')||v.auction,`Lot ${item.lot_id}`].filter(Boolean).join(' · '));location.className='lot-location';body.append(location);
 const details=el('div');details.className='vehicle-details';
 for(const text of [current.listed?(current.sale_status||'Listed'):'No longer in inventory',v.odometer>0?`${Number(v.odometer).toLocaleString()} ${v.country==='USA'?'mi':'odometer'}`:'',v.damage,current.run_status||v.run_status]){if(text){const tag=el('span',text);tag.className='detail-tag';details.append(tag);}}body.append(details);
 const money=value=>value>0?Currency.format(value,current.currency||v.currency||'USD'):'Not listed';
 const prices=el('dl');prices.className='pricing';for(const [label,value] of [['Reported bid',v.current_bid],[current.listed?'Buy It Now':'Last known Buy It Now',current.listed?current.price:v.price]]){const group=el('div');group.append(el('dt',label));const amount=el('dd',money(value));if(value>0){amount.dataset.feeAmount=value;amount.dataset.feeLabel=label;}if(label.includes('Buy It Now')&&value>0)amount.className='buy-now';group.append(amount);prices.append(group);}body.append(prices);
 const footer=el('div');footer.className='card-footer';if(v.estimated_value>0){const estimate=el('p','Est. retail value '+money(v.estimated_value));estimate.className='estimated';estimate.dataset.feeAmount=v.estimated_value;estimate.dataset.feeLabel='estimated retail value';footer.append(estimate);}
 if(v.listing_url&&/^https:\/\/www\.copart\.com\/lot\/[0-9]+$/.test(v.listing_url)){const source=el('a','View on Copart ↗');source.className='lot-link';source.href=v.listing_url;source.target='_blank';source.rel='noopener noreferrer';footer.append(source);}body.append(footer);
 body.append(lastChange(item));
 const meta=el('div');meta.className='watch-meta';const checked=el('span','Checked '+new Date(item.last_checked_at).toLocaleString());meta.append(checked);
 const controls=el('div');controls.className='watch-options';const feedback=el('p');feedback.setAttribute('role','status');
 for(const [key,label] of Object.entries({enabled:'Alerts on',status:'Status changes',availability:'Buy It Now availability',price:'Buy It Now price',push:'Phone push'})){
 const wrap=el('label'),input=el('input');input.type='checkbox';input.checked=!!item.options[key];input.disabled=key==='push'&&!data.notifications.push_enabled;wrap.append(input,document.createTextNode(' '+label));controls.append(wrap);
 input.addEventListener('change',async()=>{input.disabled=true;try{await Site.api('/api/watchlist/'+item.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({[key]:input.checked})});feedback.textContent='Saved';}catch(e){input.checked=!input.checked;feedback.textContent=e.message;}finally{input.disabled=false;}});
 }
 const dailyLabel=el('label'),dailyInput=el('input');dailyInput.type='checkbox';dailyInput.checked=!item.auction_muted&&(!!item.daily_auction||data.daily_all);if(data.daily_all)dailyInput.title='Included by account settings. Uncheck to mute this vehicle’s auction notifications.';dailyLabel.append(dailyInput,document.createTextNode(' Daily auction list'));controls.append(dailyLabel);dailyInput.addEventListener('change',async()=>{dailyInput.disabled=true;try{await Site.api('/api/daily-auctions/sources/watch/'+item.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:dailyInput.checked})});if(!Site.user())Site.guestNotice();feedback.textContent='Saved';}catch(e){dailyInput.checked=!dailyInput.checked;feedback.textContent=e.message;}finally{dailyInput.disabled=false;}});
 body.append(controls);meta.append(el('span',Site.user()?(data.notifications.in_app?'In-app on':'In-app off'):'Temporary watch · Account required for alerts'));
 if(Site.user()&&!data.notifications.push_enabled){const settings=el('a','Phone setup');settings.href='/settings';meta.append(settings);}
 feedback.className='watch-feedback';meta.append(feedback);body.append(meta);card.append(body);root.append(card);

 }}
 function syncWatchSelection(){
  const all=document.querySelector('#watchlist-select-all');if(!all)return;const count=selectedWatches.size;
  all.checked=watches.size>0&&count===watches.size;all.indeterminate=count>0&&count<watches.size;all.disabled=deletingWatches||addingDaily||clearingAlerts||!watches.size;
  document.querySelector('#watchlist-selected-count').textContent=`${count} selected`;document.querySelector('#delete-watches').disabled=deletingWatches||addingDaily||clearingAlerts||!count;document.querySelector('#daily-add-selected').disabled=deletingWatches||addingDaily||clearingAlerts||!count;document.querySelector('#remove-watch-alerts').disabled=deletingWatches||addingDaily||clearingAlerts||!count;
  for(const card of document.querySelectorAll('.watch-card')){const checked=selectedWatches.has(card.dataset.watchId);card.classList.toggle('is-selected',checked);const input=card.querySelector('.watch-select');input.checked=checked;input.disabled=deletingWatches||addingDaily||clearingAlerts;}
 }
 document.querySelector('#watchlist-select-all')?.addEventListener('change',event=>{selectedWatches=event.target.checked?new Set([...watches.values()].map(item=>item.id)):new Set();syncWatchSelection();});
 document.querySelector('#delete-watches')?.addEventListener('click',async()=>{
  if(deletingWatches||addingDaily||clearingAlerts||!selectedWatches.size)return;deletingWatches=true;syncWatchSelection();let deleted=0,error='';const ids=[...selectedWatches];
  try{for(let offset=0;offset<ids.length;offset+=200){const batch=ids.slice(offset,offset+200),result=await Site.api('/api/watchlist',{method:'DELETE',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids:batch})});deleted+=result.deleted;batch.forEach(id=>selectedWatches.delete(id));}}
  catch(e){error=e.message;}finally{deletingWatches=false;await refresh();syncWatchSelection();document.querySelector('#watchlist-status').textContent=error?`${deleted} watches deleted. ${error}`:`${deleted} watch${deleted===1?'':'es'} deleted.`;}
 });
 document.querySelector('#daily-add-selected')?.addEventListener('click',async()=>{
  if(deletingWatches||addingDaily||clearingAlerts||!selectedWatches.size)return;addingDaily=true;syncWatchSelection();const ids=[...selectedWatches];let added=0,error='';
  try{for(let offset=0;offset<ids.length;offset+=200){const batch=ids.slice(offset,offset+200);await Site.api('/api/daily-auctions/sources/watch',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids:batch,enabled:true})});added+=batch.length;}if(!Site.user())Site.guestNotice();}
  catch(e){error=e.message;}finally{addingDaily=false;await refresh();syncWatchSelection();document.querySelector('#watchlist-status').textContent=`${added} watched vehicle${added===1?'':'s'} added to daily auction list.${error?' '+error:''}`;}
 });
 document.querySelector('#remove-watch-alerts')?.addEventListener('click',async()=>{
  if(deletingWatches||addingDaily||clearingAlerts||!selectedWatches.size)return;clearingAlerts=true;syncWatchSelection();const ids=[...selectedWatches];let updated=0,error='';
  try{for(let offset=0;offset<ids.length;offset+=200){const batch=ids.slice(offset,offset+200);await Site.api('/api/watchlist/alerts',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({ids:batch})});updated+=batch.length;}}
  catch(e){error=e.message;}finally{clearingAlerts=false;await refresh();syncWatchSelection();document.querySelector('#watchlist-status').textContent=`Alerts turned off for ${updated} watched vehicle${updated===1?'':'s'}.${error?' '+error:''}`;}
 });
 window.LotWatch={button,refresh};window.addEventListener('currencychange',refresh);
 Site.ready.then(()=>{const target=document.querySelector('#watch-lot');if(target)target.replaceWith(button(document.body.dataset.lot));refresh();});window.addEventListener('accountchange',()=>{selectedWatches.clear();refresh();});
})();
