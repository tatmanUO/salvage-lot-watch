/* Durable, account-scoped popup batches; dismissing leaves inbox alerts unread. */
(()=>{
 const region=document.createElement('aside');region.id='alert-popups';region.setAttribute('aria-label','New notifications');document.body.append(region);
 let owner=null,busy=false,generation=0;const displayed=new Set();
 function node(tag,text,cls){const el=document.createElement(tag);if(text)el.textContent=text;if(cls)el.className=cls;return el;}
 function price(item){if(!(item.price>0))return '';return 'BIN '+Currency.format(item.price,item.currency||'USD');}
 function vehicleLine(item){
  const location=[item.city,item.state].filter(Boolean).join(', ')||item.yard||'Location unavailable';
  const parts=[item.vehicle||[item.year,item.make,item.model].filter(Boolean).join(' '),location,price(item),`Lot ${item.lot_id}`];
  if(item.bin_price_change_amount<0){const reduction=Math.abs(item.bin_price_change_percent);parts.push(`Reduced ${Number.isFinite(reduction)?reduction.toFixed(1)+'%':'in price'}`);}
  if(item.reason)parts.push(item.reason);
  if(item.search_name)parts.push('Search: '+item.search_name);
  return parts.filter(Boolean).join(' · ');
 }
 function show(batch){
  const grouped=batch.grouped??batch.items.length>3;
  const groups=grouped?[batch.items]:batch.items.map(item=>[item]);
  for(const items of groups)showCard(batch,items,!grouped);
 }
 function showCard(batch,items,individual){
  const popupId=individual?batch.id+':'+items[0].id:batch.id;
  const previous=[...region.children].find(card=>card.dataset.popupId===popupId),signature=items.map(item=>item.id).join(',');
  if(displayed.has(popupId)&&(!previous||previous.dataset.itemIds===signature))return;
  previous?.remove();displayed.add(popupId);
  const card=node('section',null,'alert-popup');card.dataset.batchId=batch.id;card.dataset.popupId=popupId;card.dataset.itemIds=signature;
  const heading=node('div',null,'alert-popup-heading');
  const title=node('h2',individual?'New alert':`${items.length} new alerts from an inventory update`);
  const close=node('button','×','icon-button');close.type='button';close.setAttribute('aria-label','Dismiss notification');
  const feedback=node('p',null,'field-hint');feedback.setAttribute('role','status');
  close.addEventListener('click',async()=>{close.disabled=true;try{await Site.api('/api/alert-popups/'+batch.id+(individual?'/items/'+encodeURIComponent(items[0].id):''),{method:'PATCH'});card.remove();}catch(e){feedback.textContent=e.message;close.disabled=false;}});
  heading.append(title,close);card.append(heading);
  const announcement=node('p',`${items.length} new notification${items.length===1?'':'s'}.`,'sr-only');announcement.setAttribute('role','status');card.append(announcement);
  const list=node('ul',null,individual?'alert-popup-items':'alert-popup-lines');
  for(const item of items){
   const row=node('li');const a=node('a',['site','daily_auction','auction_reminder'].includes(item.kind)?[item.vehicle,item.message].filter(Boolean).join(' · '):vehicleLine(item));a.href=['daily_auction','auction_reminder'].includes(item.kind)?'/daily-auctions':item.kind==='site'?'/admin':item.kind==='lot_watch'?'/watchlist':'/lots/'+encodeURIComponent(item.lot_id);row.append(a);const amount=price(item);if(amount&&!['site','daily_auction','auction_reminder'].includes(item.kind)){a.textContent=a.textContent.replace(' · '+amount,'');const value=node('span',amount);value.dataset.feeAmount=item.price;value.dataset.feeLabel='Buy It Now';value.dataset.feeCurrency=item.currency||'';value.dataset.feeContext=JSON.stringify(item);row.append(document.createTextNode(' · '),value);}list.append(row);
  }
  card.append(list);const inbox=node('a','View all alerts','text-button');inbox.href='/alerts';card.append(inbox,feedback);region.append(card);
 }
 window.addEventListener('currencychange',()=>{displayed.clear();region.replaceChildren();poll();});
 async function poll(){
  const user=Site.user();if(!user||document.hidden||busy)return;
  const current=String(user._id);const token=generation;busy=true;
  try{const data=await Site.api('/api/alert-popups');if(token!==generation||String(Site.user()?._id)!==current)return;const count=document.querySelector('#alerts-count');if(count)count.textContent=data.unread;
   for(const batch of data.batches)show(batch);
   const pending=new Set(data.batches.flatMap(b=>(b.grouped??b.items.length>3)?[b.id]:b.items.map(item=>b.id+':'+item.id)));for(const card of [...region.children])if(!pending.has(card.dataset.popupId)){displayed.delete(card.dataset.popupId);card.remove();}
  }catch{/* The inbox remains available; try again on the next poll. */}finally{busy=false;}
 }
 function accountChanged(){const next=Site.user()?._id||null;if(owner!==next){owner=next;generation++;region.replaceChildren();displayed.clear();}poll();}
 window.addEventListener('alertschange',poll);window.addEventListener('accountchange',accountChanged);document.addEventListener('visibilitychange',poll);
 Site.ready.then(accountChanged);setInterval(poll,15000);
})();
