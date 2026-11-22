const $=s=>document.querySelector(s);
const lotId=document.body.dataset.lot;
function lotAPI(suffix='',params={}){const query=new URLSearchParams(params);if(document.body.dataset.inventory==='archived')query.set('inventory','archived');return `/api/lots/${encodeURIComponent(lotId)}${suffix}`+(query.size?'?'+query:'');}
let vehicle,photos=[],position=0;
function restoreSearchLink(){
 let previous=new URLSearchParams(location.search).get('return_to');
 if(!previous){try{const state=JSON.parse(sessionStorage.getItem('slw.return')||'{}');if(state.url?.startsWith('?'))previous='/'+state.url;}catch{}}
 if(!previous)return;
 try{const url=new URL(previous,location.origin);if(url.origin!==location.origin||!['/','/daily-auctions'].includes(url.pathname))return;if(url.pathname==='/daily-auctions'){$('#back-search').textContent='← Daily auction list';$('#back-search').href=url.pathname;return;}$('#back-search').href=url.pathname+url.search;const inventory=document.querySelector('.site-header nav a');if(inventory)inventory.href=url.pathname+url.search;}catch{}
}
restoreSearchLink();
function element(tag,text){const el=document.createElement(tag);el.textContent=text;return el;}
function row(dl,label,value){const group=document.createElement('div');group.append(element('dt',label),element('dd',value??'Not provided'));dl.append(group);}
function money(value){if(!(value>0))return 'Not listed';return Currency.format(value,vehicle.currency||'USD');}
function fillVehicle(lot){
  vehicle=lot;document.body.dataset.feeContext=JSON.stringify(lot);const name=[lot.year,lot.make,lot.model].filter(Boolean).join(' ')||'Vehicle';
  $('#vehicle-name').textContent=name;document.title=name+' · Salvage Lot Watch';
  $('#key-auction').textContent=[`Lot ${lot.lot_number}`,lot.auction,lot.sale_date?`Sale ${lot.sale_date}`:'Sale date not scheduled',[lot.city,lot.state].filter(Boolean).join(', ')].filter(Boolean).join(' · ');
  if(/^https:\/\/www\.copart\.com\/lot\/[0-9]+$/.test(lot.listing_url||'')){$('#source-link').href=lot.listing_url;$('#source-link').hidden=false;$('#explore-copart').href=lot.listing_url;$('#explore-copart').hidden=false;}
  const summary=$('#vehicle-summary');summary.replaceChildren();$('#vehicle-information').replaceChildren();$('#vehicle-sections').replaceChildren();row(summary,'Reported bid',money(lot.current_bid));row(summary,'Buy It Now',money(lot.price));row(summary,'Estimated retail value',money(lot.estimated_value));if(lot.price>0){const price=summary.children[1].querySelector('dd');price.dataset.feeAmount=lot.price;price.dataset.feeLabel='Buy It Now';}row(summary,'Odometer',lot.odometer==null?'Not provided':new Intl.NumberFormat('en-US').format(lot.odometer)+(lot.country==='USA'?' miles':' (source units)'));row(summary,'Condition',lot.run_status==='DEFAULT'?'NONE':lot.run_status||lot.condition_label);row(summary,'Primary damage',lot.damage);row(summary,'Title type',lot.title_label||lot.title_type);row(summary,'Yard',lot.auction);row(summary,'Location',[lot.city,lot.state,lot.zip].filter(Boolean).join(', '));
  const labels={'High Bid =non-vix,Sealed=Vix':'High bid / sealed value (source)','Est. Retail Value':'Estimated retail value','Repair cost':'Estimated repair cost (source)','Sale Date M/D/CY':'Sale date','Create Date/Time':'Source creation timestamp (not listing age)','Has Keys-Yes or No':'Keys','Lot Cond. Code':'Condition code','Sale time (HHMM)':'Sale time','Item#':'Auction item number','Model Group':'Model family','Model Detail':'Model description','Drive':'Drivetrain','Cylinder':'Cylinders','Runs/Drives':'Run status','Damage Description':'Primary damage','Secondary Damage':'Secondary damage','Odometer Brand':'Odometer verification','Time Zone':'Auction time zone','Currency Code':'Currency','AutoGrade':'Source condition grade','Grid/Row':'Yard grid / row','Sale Status':'Auction sale status','Sale Light':'Auction sale light','Make-an-Offer Eligible':'Make an Offer eligible','Offsite Address1':'Offsite address','Location ZIP':'Yard ZIP / postal code','Sale Title State':'Document issuing state','Sale Title Type':'Sale document','Last Updated Time':'Source last updated','Create Date/Time':'Source created'};
  const groups=lot.details||{Vehicle:{Year:lot.year,Make:lot.make,Model:lot.model},Auction:{'Lot number':lot.lot_number,Yard:lot.auction}};
  const topicOrder=['Vehicle','Condition and damage','Title','Auction','Pricing','Yard','Source metadata'];
  const fieldOrder=['VIN','Year','Make','Model Group','Model Detail','Trim','Vehicle Type','Body Style','Color','Engine','Cylinders','Transmission','Drive','Fuel Type','Odometer','Odometer Brand','Has Keys-Yes or No','Damage Description','Secondary Damage','Runs/Drives','Lot Cond. Code','Sale Title Type','Sale Title State','Lot number','Yard name','Sale Date M/D/CY','Day of Week','Sale time (HHMM)','Time Zone'];
  const rank=(items,key)=>items.includes(key)?items.indexOf(key):items.length;
  for(const [title,values] of Object.entries(groups).sort(([a],[b])=>rank(topicOrder,a)-rank(topicOrder,b))){
    if(!Object.keys(values).length)continue;
    const section=document.createElement('details');section.className='vehicle-information-section';section.id='info-'+title.toLowerCase().replace(/[^a-z]+/g,'-');section.open=title!=='Source metadata';
    const summary=document.createElement('summary');summary.append(element('h3',title),element('span',`${Object.keys(values).length} fields`));section.append(summary);const dl=document.createElement('dl');
    const jump=element('a',title);jump.href='#'+section.id;jump.addEventListener('click',()=>section.open=true);$('#vehicle-sections').append(jump);
    for(const [label,raw] of Object.entries(values).sort(([a],[b])=>rank(fieldOrder,a)-rank(fieldOrder,b))){let value=raw;if(label==='Sale Date M/D/CY')value=lot.sale_date||'Not scheduled';if(label==='Odometer' && Number.isFinite(Number(raw)))value=new Intl.NumberFormat('en-US').format(Number(raw))+(lot.country==='USA'?' miles':' (source units)');if(label==='Odometer Brand')value=({A:'Actual',N:'Not actual',E:'Exempt'})[raw]||raw;if(['Wholesale','Rentals','Make-an-Offer Eligible'].includes(label))value=({Y:'Yes',N:'No'})[raw]||raw;if(label==='Engine' && typeof raw==='string')value=raw.replace(/(\d+\.\d+)(\s*L)\b/gi,(_,number,unit)=>String(Number(number))+unit);if(label==='Runs/Drives' && raw==='DEFAULT')value='NONE';if(label==='Lot Cond. Code')value=lot.condition_label||raw;if(['Buy-It-Now Price','High Bid =non-vix,Sealed=Vix','Est. Retail Value','Repair cost'].includes(label) && Number.isFinite(Number(raw)))value=Number(raw)>0?money(Number(raw)):'Not listed / zero in source';if(label==='Has Keys-Yes or No')value=({YES:'Yes — source reports keys present',NO:'No — source reports no keys',EXM:'Exempt / unverified'})[raw]||raw;if(label==='Vehicle Type')value=lot.vehicle_type_label||raw;if(label==='Sale Title Type')value=lot.title_label||raw;row(dl,labels[label]||label,value);}
    section.append(dl);$('#vehicle-information').append(section);
  }
}
const resetPhotoZoom=PhotoZoom.reset;
const detailPhotoPreload=PhotoPreload.create();
for(const id of ['main-photo','high-photo'])PhotoZoom.attach($('#'+id));
function loadImage(img,url,fallbacks=[],placeholder){
  resetPhotoZoom(img);
  if(img.id==='high-photo')img.onload=()=>{if($('#photo-viewer').open)detailPhotoPreload.start(photos,position);};
  img.hidden=false;if(placeholder)placeholder.hidden=true;
  const next=[url,...fallbacks].filter((v,i,a)=>v&&a.indexOf(v)===i);
  img.onerror=()=>{if(next.length){img.src=next.shift();$('#photo-notice').textContent='A source photo size is unavailable; showing the best available size.';}else{img.hidden=true;if(placeholder){placeholder.hidden=false;placeholder.textContent='Photo unavailable';}}};
  if(next.length)img.src=next.shift();else img.onerror();
}
function show(index){
  if(!photos.length)return;position=(index+photos.length)%photos.length;const photo=photos[position];
  loadImage($('#main-photo'),photo.standard,[photo.thumbnail],$('#photo-placeholder'));$('#main-photo').alt=`${$('#vehicle-name').textContent}, photo ${position+1}`;
  $('#photo-position').textContent=`${position+1} / ${photos.length}`;
  document.querySelectorAll('#photo-thumbnails button').forEach((button,i)=>button.setAttribute('aria-current',String(i===position)));
  if($('#photo-viewer').open)showHigh();
}
function showHigh(){const photo=photos[position];loadImage($('#high-photo'),photo.high,[photo.standard,photo.thumbnail],$('#high-placeholder'));$('#high-photo').alt=`${$('#vehicle-name').textContent}, photo ${position+1}`;$('#viewer-position').textContent=`Photo ${position+1} of ${photos.length} · Copart`;}
for(const id of ['photo-previous','viewer-previous'])$('#'+id).addEventListener('click',()=>show(position-1));
for(const id of ['photo-next','viewer-next'])$('#'+id).addEventListener('click',()=>show(position+1));
$('#fullscreen-photo').addEventListener('click',()=>{$('#photo-viewer').showModal();showHigh();$('#photo-viewer').requestFullscreen?.().catch(()=>{});});
$('#viewer-close').addEventListener('click',()=>$('#photo-viewer').close());
$('#photo-viewer').addEventListener('close',()=>{detailPhotoPreload.clear();$('#high-photo').removeAttribute('src');if(document.fullscreenElement)document.exitFullscreen?.().catch(()=>{});$('#fullscreen-photo').focus();});
function keyboard(event){if(event.key==='ArrowLeft'){event.preventDefault();show(position-1);}if(event.key==='ArrowRight'){event.preventDefault();show(position+1);}}
$('#photo-gallery').addEventListener('keydown',keyboard);$('#photo-viewer').addEventListener('keydown',keyboard);
(async()=>{
  try{const lot=await Site.api(lotAPI());fillVehicle(lot);if(lot.inventory==='archived'){const notice=$('#archive-notice');notice.hidden=false;notice.textContent='Archived vehicle · Removed '+(lot.archived_at?new Date(lot.archived_at).toLocaleString():'on an earlier refresh')+'. Prices and details reflect the last recorded inventory.';}const data=await Site.api(lotAPI('/photos'));photos=data.photos||[];$('#photo-notice').textContent=data.notice||'';
    for(const [i,photo] of photos.entries()){const button=document.createElement('button');button.setAttribute('aria-label',`View photo ${i+1}`);const img=document.createElement('img');img.src=photo.thumbnail;img.alt='';img.loading='lazy';img.onerror=()=>{img.remove();button.textContent=String(i+1);};button.append(img);button.addEventListener('click',()=>show(i));$('#photo-thumbnails').append(button);}
    for(const id of ['photo-previous','photo-next','fullscreen-photo'])$('#'+id).disabled=!photos.length;
    if(photos.length)show(0);else $('#photo-placeholder').textContent='No photos available';
  }catch(e){$('#detail-error').textContent=e.message;$('#photo-placeholder').textContent='Photos unavailable';}
})();

let priceHistoryPage=1;
function historyMoney(value,currency){
 if(!(value>0))return 'Unavailable';
 if(!currency)return new Intl.NumberFormat('en-US').format(value)+' (currency not supplied)';
 return Currency.format(value,currency,2);
}
async function loadPriceHistory(){
 $('#price-history-previous').disabled=$('#price-history-next').disabled=true;
 try{
  const data=await Site.api(lotAPI('/price-history',{page:priceHistoryPage}));
  const rows=$('#price-history-rows');rows.replaceChildren();
  for(const [index,item] of data.items.entries()){
   const row=document.createElement('tr');let change;
   if(item.kind==='first_observation')change='First recorded observation';
   else if(item.kind==='became_available')change='Became available';
   else if(item.kind==='became_unavailable')change='No longer available';
   else if(item.kind==='currency_change')change='Currency changed from '+(item.before_currency||'unspecified');
   else if(Number.isFinite(item.amount))change=(item.amount<0?'Reduced':'Increased')+' from '+historyMoney(item.before,item.before_currency||item.currency)+(Number.isFinite(item.percent)?` (${Math.abs(item.percent).toFixed(1)}%)`:'');
   else change='Observed price';
   const price=element('td',historyMoney(item.after,item.currency));
   if((data.page-1)*data.page_size+index===data.total-1){const latest=element('strong',price.textContent);price.replaceChildren(latest);}
   if(item.after>0){price.dataset.feeAmount=item.after;price.dataset.feeLabel='Buy It Now';price.dataset.feeCurrency=item.currency||'';}
   row.append(element('td',new Date(item.observed_at).toLocaleString()),price,element('td',change));rows.append(row);
  }
  $('#price-history-status').textContent=data.total?'':'No historical observations recorded yet.';
  $('#price-history-page').textContent=`Page ${priceHistoryPage} of ${Math.max(1,Math.ceil(data.total/data.page_size))}`;
  $('#price-history-previous').disabled=priceHistoryPage<=1;$('#price-history-next').disabled=priceHistoryPage*data.page_size>=data.total;
 }catch(error){$('#price-history-status').textContent=error.message;}
}
$('#price-history-previous').addEventListener('click',()=>{priceHistoryPage--;loadPriceHistory();});
$('#price-history-next').addEventListener('click',()=>{priceHistoryPage++;loadPriceHistory();});
Site.ready.then(loadPriceHistory);

window.addEventListener('currencychange',()=>{if(vehicle)fillVehicle(vehicle);loadPriceHistory();});
