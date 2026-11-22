const $ = selector => document.querySelector(selector);
const form = $('#filters'), results = $('#results'), status = $('#status');
const previous = $('#previous'), next = $('#next');
const saveButton = $('#save-button'), openSave = $('#open-save');
function filterKey(control){return control.dataset.filter||control.name;}
function filterField(name){return form.querySelector(`[data-filter="${name}"]`);}
const mobile = matchMedia('(max-width: 760px)');
let page = 1, controller, appliedCriteria = null, loading = false, saving = false;
let stateLabels={}, vehicleTypeLabels={}, titleGroupLabels={}, titleDocumentLabels={},documentStateLabels={},documentTypeLabels={};
function displayChoice(name,value){
 if(name==='engine')return value.replace(/(\d+\.\d+)(\s*L)\b/gi,(_,number,unit)=>String(Number(number))+unit);
 if(name==='run_status' && value==='DEFAULT')return 'NONE';
 if(name==='condition_type')return ({D:'Run & Drive Verified (D)',S:'Engine starts (S)',E:'Enhanced vehicle (E)',N:'Not specified / unverified (N)'})[value]||`Unverified condition (${value})`;
 if(name==='title_state')return documentStateLabels[value]||value;
 if(name==='document_type')return documentTypeLabels[value]||value;
 if(name==='state')return stateLabels[value]||value;
 if(['vehicle_type','exclude_vehicle_type'].includes(name))return vehicleTypeLabels[value]||value;
 if(['title_group','exclude_title_group'].includes(name))return titleGroupLabels[value]||value;
 if(['title_type','exclude_title_type'].includes(name))return titleDocumentLabels[value]?titleDocumentLabels[value]+' ('+value+')':'Other sale document ('+value+')';
 return value;
}
let activeInventory='current';
let editingSearchId=null;
let draftReview=false,draftCanApply=false,draftVersion=0;
let distanceZip='';
try{distanceZip=sessionStorage.getItem('slw.distanceZip')||'';}catch{}
let viewMode = "grid", currentItems = [], restoreScroll = null;
const filterNames = {lot_number:'Lot number',inventory:'Inventory',color:'Color',make_offer:'Make an offer eligible',title_state:'Document state',document_type:'Document type',sale_status:'Sale status',bin_price_changed:'Buy It Now price reduced',bin_change_recent:'Recent price reduction',bin_change_count:'Reduction within',bin_change_period:'Reduction period',bin_change_unit:'Change measure',bin_change_min:'Change',buy_now_recent:'Buy It Now added recently',bin_added_count:'BIN added within',bin_added_period:'BIN added period',added_count:'Added within',added_period:'Added period',reverse:'Reverse order',variant:'Vehicle variant',keys:'Keys',damage:'Primary damage',currency:'Currency',odometer_unit:'Odometer units',current_bid_min:'Bid at least',current_bid_max:'Bid up to',estimated_value_min:'Est. value at least',estimated_value_max:'Est. value up to',price_min_exclusive:'Buy It Now over',price_max_exclusive:'Buy It Now under',current_bid_min_exclusive:'Bid over',current_bid_max_exclusive:'Bid under',estimated_value_min_exclusive:'Est. value over',estimated_value_max_exclusive:'Est. value under',odometer_min_exclusive:'Odometer over',odometer_max_exclusive:'Odometer under',has_sale_date:'Has a sale date',exclude_city:'Excluded cities', state: 'State', city: 'City', zip: 'ZIP', make: 'Make', model: 'Model',
  year_min: 'Year from', year_max: 'Year to', price_min: 'Buy It Now min', price_max: 'Buy It Now max',
  buy_now: 'Buy it Now', wholesale: 'Wholesale only', newly_added: 'New in latest refresh',
  radius: 'Radius (mi)', title_group:'Title type', exclude_title_group:'Exclude title categories', title_type: 'Sale document', condition_type: 'Condition type', odometer_min: 'Odometer min', odometer_max: 'Odometer max',
  vehicle_type: 'Vehicle type', engine: 'Engine', transmission: 'Transmission', fuel: 'Fuel', drive: 'Drive train',
  cylinders: 'Cylinders', auction: 'Auction location', body_style: 'Body style', sale_date_from: 'Sale from', sale_date_to: 'Sale to',
  run_status: 'Run status', exclude_title_type: 'Exclude titles', exclude_vehicle_type: 'Exclude vehicle types', exclude_damage: 'Exclude damage'};
const numberFormat = new Intl.NumberFormat('en-US');
const galleryCache=new Map(), photoPositions=new Map();
function galleryFor(id){if(!galleryCache.has(id)){if(galleryCache.size>200)galleryCache.delete(galleryCache.keys().next().value);galleryCache.set(id,Site.api(`/api/lots/${encodeURIComponent(id)}/photos?inventory=${activeInventory}`));}return galleryCache.get(id);}
function paintPhoto(img,photos,unknown=false){
 if(!img.isConnected)return;
 const index=(photoPositions.get(img.dataset.lot)||0)%Math.max(photos.length,1);const photo=photos[index];
 for(const button of img.photoButtons||[])button.disabled=!unknown && photos.length<2;
 if(img.photoCounter){img.photoCounter.hidden=unknown||!photos.length;img.photoCounter.textContent=`${index+1} / ${photos.length}`;}
 const url=(viewMode==='list'?photo?.thumbnail:photo?.standard)||photo?.thumbnail||img.dataset.thumb;
 if(url){img.dataset.fallbackThumb=photo?.thumbnail||img.dataset.thumb;img.dataset.fallbackTried='';img.hidden=false;img.classList.remove('loaded');img.dataset.src=url;img.src=url;}else img.dispatchEvent(new Event('error'));
}
const imageObserver = new IntersectionObserver(entries => {
 for(const entry of entries)if(entry.isIntersecting){
  imageObserver.unobserve(entry.target);const img=entry.target;
  if(viewMode==='list' && img.dataset.thumb && !galleryCache.has(img.dataset.lot))paintPhoto(img,[{thumbnail:img.dataset.thumb}],true);
  else galleryFor(img.dataset.lot).then(data=>{if(data.notice)img.title=data.notice;paintPhoto(img,data.photos||[]);}).catch(()=>paintPhoto(img,[{thumbnail:img.dataset.thumb}]));
 }
}, {rootMargin:'100px'});
const titleCase = value => ['BMW', 'GMC', 'RAM', 'KIA', 'MINI'].includes(value) ? value : (value || '').toLowerCase().replace(/\b\w/g, c => c.toUpperCase());
function money(value, currency) {
  if (!(value > 0)) return null;
  const code = /^[A-Z]{3}$/.test(currency || '') ? currency : null;
  if (!code) return `${numberFormat.format(value)} · currency not supplied`;
  return Currency.format(value,code);
}
function node(tag, className, text) {
  const el = document.createElement(tag);
  if (className) el.className = className;
  if (text !== undefined) el.textContent = text;
  return el;
}
function setForm(criteria) {
  for (const name of Object.keys(filterNames)) {
    const field = filterField(name);
    if(field.tagName==='SELECT' && ['year_min','year_max','radius'].includes(name) && criteria[name] && ![...field.options].some(o=>o.value===String(criteria[name])))field.add(new Option(String(criteria[name]),String(criteria[name])));
    if (field.type === 'checkbox') field.checked = criteria[name] === 'true';
    else field.value = name==='inventory'?(criteria.inventory||activeInventory):name==='radius' ? (criteria.radius ?? (criteria.zip ? '0' : String(Site.preferences().radius))) : criteria[name] || '';
  }
  for(const input of form.querySelectorAll('[data-multi]')) restoreChoice(input,criteria[filterKey(input)]||'');
  if(criteria.buy_now_recent==='true'||criteria.bin_price_changed==='true')filterField('buy_now').checked=true;
  activeInventory=filterField('inventory').value==='archived'?'archived':'current';syncInventorySource();
  syncClearButtons();syncAddedOptions();syncBinAddedOptions();syncPriceChangeOptions();syncInlineReset();
  loadOptions();
}
function syncSave() { saveButton.disabled = openSave.disabled = !appliedCriteria || loading || saving || draftReview;$('#grid-view').disabled=$('#list-view').disabled=loading; }
function drawChips() {
  const container = $('#active-filters'); container.replaceChildren();
  const entries = Object.entries(appliedCriteria || {}).filter(([k, v]) => k!=='inventory' && k in filterNames && v && v !== 'false' && (k!=='radius'||Number(v)>0));
  $('#filter-count').textContent = entries.length || '';
  for (const [key, value] of entries) {
    const text = ['buy_now_recent','reverse','has_sale_date','buy_now','make_offer', 'wholesale', 'newly_added'].includes(key) ? filterNames[key] : `${filterNames[key]}: ${decodeChoices(value).map(v=>displayChoice(key,v)).join(', ')}`;
    const chip = node('button', 'chip', text);
    chip.type = 'button'; chip.setAttribute('aria-label', `Remove ${text}`);
    chip.append(node('span', '', '×'));
    chip.addEventListener('click', () => {
      const criteria = {...appliedCriteria}; delete criteria[key]; if(key==='zip'){delete criteria.radius;resetLocationSort();} setForm(criteria); page = 1; load();
    });
    container.append(chip);
  }
  if (entries.length) {
    const clear = node('button', 'chips-clear', 'Reset all'); clear.type = 'button';
    clear.addEventListener('click', () => { discardDraftForReset(); setForm({}); resetLocationSort(); page = 1; load(); }); container.append(clear);
  } else container.append(node('span', 'filter-empty', 'All inventory · No filters applied'));
}
function placeholder(text) {
  const el = node('div', 'photo-placeholder');
  el.innerHTML = '<svg viewBox="0 0 64 40" aria-hidden="true"><path d="M8 27v-9l8-3 7-9h20l7 9 7 4v8M15 15h34M25 7l-3 8m17-8 4 8M8 27h7m9 0h16m9 0h8M7 21h8m35 0h7"/><circle cx="20" cy="28" r="5"/><circle cx="45" cy="28" r="5"/></svg>';
  el.append(node('span', '', text)); return el;
}
function card(lot) {
  const article = node('article', 'lot-card'); article.dataset.lot = lot.lot_number;article.dataset.noteLot=lot.lot_number;article.dataset.feeContext=JSON.stringify(lot);
  const photo = node('div', 'lot-photo');const photoLink=node('a','photo-open');photoLink.href=`/lots/${encodeURIComponent(lot.lot_number)}?return_to=${encodeURIComponent(searchReturnURL())}&inventory=${activeInventory}`;photoLink.setAttribute('aria-label',`Open vehicle ${lot.lot_number}`);photoLink.addEventListener('click',rememberSearch);photo.append(photoLink);
  const fallback = placeholder(lot.thumbnail_url||lot.gallery_url ? 'Loading photo…' : 'Photo not available'); photoLink.append(fallback);
  const title = [lot.year, titleCase(lot.make), titleCase(lot.model)].filter(Boolean).join(' ') || 'Vehicle';
  if (lot.gallery_url || lot.thumbnail_url && /^https:\/\/cs\.copart\.com\//.test(lot.thumbnail_url)) {
    const img = document.createElement('img'); img.alt = `${title} · Lot ${lot.lot_number}`;
    img.dataset.lot = lot.lot_number;
    img.width = 400; img.height = 300; img.loading = 'lazy'; img.decoding = 'async'; img.referrerPolicy = 'no-referrer'; img.dataset.src = lot.thumbnail_url||''; img.dataset.thumb=lot.thumbnail_url||'';
    img.addEventListener('load', () => { fallback.hidden = true; img.hidden=false; img.classList.add('loaded'); });
    img.addEventListener('error', () => {if(img.dataset.fallbackThumb && img.src!==img.dataset.fallbackThumb && img.dataset.fallbackTried!=='true'){img.dataset.fallbackTried='true';img.src=img.dataset.fallbackThumb;return;} img.hidden=true; fallback.hidden = false; fallback.querySelector('span').textContent = 'Photo not available'; photo.dataset.photoState = 'missing'; });
    photoLink.append(img);
    const count=node('span','photo-counter');count.hidden=true;count.setAttribute('aria-live','polite');img.photoCounter=count;photo.append(count);img.photoButtons=[];
    for(const [delta,symbol,label] of [[-1,'‹','Previous'],[1,'›','Next']]){
      const button=node('button','photo-arrow '+(delta<0?'photo-arrow-left':'photo-arrow-right'),symbol);button.type='button';button.setAttribute('aria-label',`${label} photo of lot ${lot.lot_number}`);img.photoButtons.push(button);
      button.addEventListener('click',async event=>{event.preventDefault();button.disabled=true;try{const data=await galleryFor(lot.lot_number);const photos=data.photos||[];photoPositions.set(lot.lot_number,((photoPositions.get(lot.lot_number)||0)+delta+photos.length)%Math.max(photos.length,1));paintPhoto(img,photos);}catch{paintPhoto(img,[{thumbnail:img.dataset.thumb}]);}finally{}});photo.append(button);
    }
    const enlarge=node('button','enlarge-photo','Enlarge ↗');enlarge.type='button';enlarge.setAttribute('aria-label',`Enlarge photos of lot ${lot.lot_number}`);enlarge.addEventListener('click',()=>openSearchPhotos(lot,enlarge));photo.append(enlarge);
    imageObserver.observe(img);
  }
  if (lot.price > 0) photo.append(node('span', 'photo-badge', 'BUY IT NOW'));
  if (lot.thumbnail_url) photo.append(node('span', 'photo-credit', 'Photo: Copart'));
  const body = node('div', 'card-body'); const heading=node('h3'); const titleLink=node('a','vehicle-title',title); titleLink.href=photoLink.href;titleLink.addEventListener('click',rememberSearch);heading.append(titleLink);const cardHeading=node('div','card-heading');cardHeading.append(heading,LotWatch.button(lot.lot_number));body.append(cardHeading);
  const location = node('p', 'lot-location', [titleCase(lot.city), lot.state].filter(Boolean).join(', ') || 'Location unavailable');
  location.append(node('span', '', '·'), document.createTextNode(`Lot ${lot.lot_number}`));const auctionDate=/^\d{4}-\d{2}-\d{2}$/.test(lot.sale_date||'')?`${Number(lot.sale_date.slice(5,7))}/${Number(lot.sale_date.slice(8,10))}/${lot.sale_date.slice(0,4)}`:'Pending';location.append(node('span','','·'),node('span','auction-date','Auction Date – '+auctionDate)); body.append(location);if(lot.inventory==='archived')body.append(node('p','archived-lot-date',lot.archived_at?'Archived '+new Date(lot.archived_at).toLocaleDateString():'Archived lot'));
  if(lot.distance_miles!=null)body.append(node('p','distance',`${numberFormat.format(Math.round(lot.distance_miles))} miles away`));
  else if(distanceZip||filterField('zip').value)body.append(node('p','distance','Distance unavailable for this yard'));
  const details = node('div', 'vehicle-details');
  if (lot.odometer != null && lot.odometer > 0) {
    const units = lot.country === 'USA' ? 'mi' : 'odometer';
    const label = `${numberFormat.format(lot.odometer)} ${units}${lot.odometer_brand === 'A' ? ' · actual' : ' · unverified'}`;
    details.append(node('span', 'detail-tag', label));
  }
  if (lot.damage) details.append(node('span', 'detail-tag', titleCase(lot.damage)));
  if (lot.run_status && !['DEFAULT', 'UNKNOWN'].includes(lot.run_status)) details.append(node('span', 'detail-tag', lot.run_status));
  if (!details.children.length) details.append(node('span', 'detail-tag', 'Details at source'));
  body.append(details);
  const prices = node('dl', 'pricing');
  for (const [label, value, cls] of [['Reported bid', lot.current_bid, ''], ['Buy It Now', lot.price, 'buy-now']]) {
    const group = node('div'); group.append(node('dt', '', label));
    const formatted = money(value, lot.currency);
    const amount=node('dd',formatted?cls:'price-unavailable');
    if(cls==='buy-now'&&formatted&&Number(lot.bin_initial_price)>Number(value)){
      amount.classList.add('reduced-price');const original=node('del','price-before',money(lot.bin_initial_price,lot.currency));original.setAttribute('aria-label','Initial Buy It Now price: '+original.textContent);
      const current=node('span','price-current',formatted);current.setAttribute('aria-label','Current Buy It Now price: '+formatted);current.dataset.feeAmount=value;current.dataset.feeLabel=label;amount.append(original,current);
    }else{amount.textContent=formatted||'Not listed';if(formatted){amount.dataset.feeAmount=value;amount.dataset.feeLabel=label;}}
    group.append(amount);prices.append(group);
  }
  body.append(prices);
  const footer=node('div','card-footer');
  const estimate = money(lot.estimated_value, lot.currency);
  footer.append(node('p', 'estimated', estimate ? `Est. retail value ${estimate}` : 'Est. retail value not provided'));
  if (lot.listing_url && /^https:\/\/www\.copart\.com\/lot\/[0-9]+$/.test(lot.listing_url)) {
    const link = node('a', 'lot-link', 'View on Copart'); link.href = lot.listing_url; link.target = '_blank'; link.rel = 'noopener noreferrer'; link.setAttribute('aria-label', `View lot ${lot.lot_number} on Copart (opens new tab)`); link.append(node('span', '', '↗')); footer.append(link);
  } else if (lot.gallery_url && /^https:\/\/inventoryv2\.copart\.io\//.test(lot.gallery_url)) {
    const link = node('a', 'lot-link', 'Source photo details'); link.href = lot.gallery_url; link.target = '_blank'; link.rel = 'noopener noreferrer'; footer.append(link);
  } else footer.append(node('p', 'source-unavailable', 'Source listing link not supplied'));
  const estimateNode=footer.querySelector('.estimated');if(lot.estimated_value>0){estimateNode.dataset.feeAmount=lot.estimated_value;estimateNode.dataset.feeLabel='estimated retail value';}body.append(footer);article.append(photo, body); return article;
}
async function load() {
  if(draftReview)return;
  syncSortZip();syncInlineReset();
  if (controller) controller.abort();
  const started=performance.now();
  const current = new AbortController(); controller = current; loading = true; syncSave();
  status.className = 'status sr-only'; status.textContent = 'Loading inventory…';
  imageObserver.disconnect(); results.replaceChildren(); results.setAttribute('aria-busy', 'true');
  for (let i = 0; i < 3; i++) {
    const skeleton = node('div', 'lot-card skeleton'); skeleton.setAttribute('aria-hidden', 'true');
    const body = node('div', 'card-body'); body.append(node('div', 'skeleton-line'), node('div', 'skeleton-line short'), node('div', 'skeleton-line'));
    skeleton.append(node('div', 'lot-photo'), body); results.append(skeleton);
  }
  previous.disabled = next.disabled = true; $('#page').textContent = ''; $('#range').textContent = '';
  const params = filterParams();
  for (const [key, value] of [...params]) if (!value.trim()) params.delete(key);
  if(!params.get('zip')) params.delete('radius');
  if(distanceZip&&!params.get('zip'))params.set('distance_zip',distanceZip);
  params.set('sort',$('#sort').value);
  params.set('page', page); params.set('page_size', $('#page-size').value);
  try {
    const data = await api(`/api/lots?${params}`, {signal: current.signal});
    if (controller !== current) return;
    appliedCriteria = Object.fromEntries(params); delete appliedCriteria.page; delete appliedCriteria.page_size;
    results.replaceChildren();
    currentItems=data.items;
    renderRadiusLocations(data.locations||[]);
    for (const lot of data.items) results.append(card(lot));
    rememberURL();
    if(restoreScroll!=null){const y=restoreScroll;restoreScroll=null;requestAnimationFrame(()=>window.scrollTo(0,y));}
    $('#location-note').textContent=(data.warnings||[]).join(' ');
    $('#result-total').textContent = numberFormat.format(data.total); drawChips();
    status.textContent = data.total ? `${data.total} lots found` : 'No lots match these filters.';
    if (!data.total) status.className = 'status';
    $('#page').textContent = `Page ${page} of ${Math.max(1, data.pages)}`;
    const start = data.items.length ? (page - 1) * data.page_size + 1 : 0;
    $('#range').textContent = `Showing ${numberFormat.format(start)}–${numberFormat.format(start ? start + data.items.length - 1 : 0)} of ${numberFormat.format(data.total)} lots`;
    previous.disabled = page <= 1; next.disabled = page >= data.pages;
    requestAnimationFrame(()=>{if(controller===current)window.PerformanceMonitor?.measure('search_render','/api/lots',performance.now()-started);});
  } catch (error) {
    if (error.name !== 'AbortError' && controller === current) {
      currentItems=[];results.replaceChildren(); status.className = 'status error';
      status.textContent = `Unable to load inventory: ${error.message}. Change filters or press Apply filters to retry.`;
      $('#result-total').textContent = '—';
    }
  } finally {
    if (controller === current) { loading = false; results.setAttribute('aria-busy', 'false'); syncSave(); if (status.classList.contains('error')) { openSave.disabled = saveButton.disabled = true; } }
  }
}
async function api(url, options = {}) { return Site.api(url,options); }

function drawer(open, discard = true) {
  if (!mobile.matches) open = false;
  const panel = $('#filter-panel'); panel.classList.toggle('drawer-visible', open);
  $('#filter-backdrop').hidden = !open; document.body.classList.toggle('drawer-open', open);
  $('#open-filters').setAttribute('aria-expanded', String(open));
  panel.inert = mobile.matches && !open;
  for (const el of document.querySelectorAll('.site-header,.inventory-update,.inventory,.site-footer')) el.inert = open;
  if (open) { panel.setAttribute('role', 'dialog'); panel.setAttribute('aria-modal', 'true'); $('#close-filters').focus(); }
  else { panel.removeAttribute('role'); panel.removeAttribute('aria-modal'); if (discard && appliedCriteria && !draftReview) setForm(appliedCriteria); }
}
function closeDrawer(discard = true) { drawer(false, discard); if (mobile.matches) $('#open-filters').focus(); }
$('#open-filters').addEventListener('click', () => { if(!draftReview)setForm(appliedCriteria || {}); drawer(true); });
$('#close-filters').addEventListener('click', () => closeDrawer());
$('#filter-backdrop').addEventListener('click', () => closeDrawer());
$('#filter-panel').addEventListener('keydown', event => {
  if (!mobile.matches || !$('#filter-panel').classList.contains('drawer-visible')) return;
  if (event.key === 'Escape') { event.preventDefault(); closeDrawer(); }
  if (event.key === 'Tab') {
    const items = [...$('#filter-panel').querySelectorAll('button,input,select,summary')].filter(el => !el.disabled && el.getClientRects().length);
    const first = items[0], last = items.at(-1);
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus(); }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus(); }
  }
});
mobile.addEventListener('change', () => drawer(false)); drawer(false, false);
form.addEventListener('submit', event => { event.preventDefault(); if(draftReview){applySearchDraft();return;} closeDrawer(false); page = 1; load(); });
form.addEventListener('change', event => { if(filterKey(event.target)==='bin_change_unit')filterField('bin_change_min').value='0';if(filterKey(event.target)==='bin_change_recent'&&event.target.checked){filterField('bin_change_count').value='1';filterField('bin_change_period').value='days';}if(filterKey(event.target)==='zip'){distanceZip=event.target.value;rememberDistanceZip();if(!distanceZip){filterField('radius').value='0';resetLocationSort();}} if(filterKey(event.target)==='newly_added' && event.target.checked){filterField('added_count').value='1';filterField('added_period').value='days';}if(filterKey(event.target)==='buy_now' && !event.target.checked){filterField('buy_now_recent').checked=false;filterField('make_offer').checked=false;filterField('bin_price_changed').checked=false;filterField('bin_change_recent').checked=false;}if(filterKey(event.target)==='buy_now_recent' && event.target.checked){filterField('bin_added_count').value='1';filterField('bin_added_period').value='days';}syncAddedOptions();syncBinAddedOptions();syncPriceChangeOptions();syncInlineReset();if (filterKey(event.target) === 'make' && !event.detail?.clearOnly) { filterField('model').value = ''; delete filterField('model').dataset.selections; syncClearButtons(); } loadOptions(); if (!mobile.matches) { page = 1; load(); } });
// Avoid blur-triggered result rendering moving Reset between pointer-down/up.
form.querySelector('button[type=reset]').addEventListener('pointerdown',event=>event.preventDefault());
form.addEventListener('reset', event => { event.preventDefault(); discardDraftForReset(); setForm({}); resetLocationSort(); syncSortZip(); page = 1; load(); });
$('#page-size').addEventListener('change', () => { setForm(appliedCriteria || {}); page = 1; load(); });
previous.addEventListener('click', () => { setForm(appliedCriteria || {}); page--; load(); });
next.addEventListener('click', () => { setForm(appliedCriteria || {}); page++; load(); });
const savedStatus = $('#saved-status'), dialog = $('#save-dialog');
openSave.addEventListener('pointerdown',event=>event.preventDefault());
openSave.addEventListener('click', () => { $('#save-error').textContent = ''; dialog.showModal(); $('#search-name').focus(); });
$('#close-save').addEventListener('click', () => dialog.close()); $('#cancel-save').addEventListener('click', () => dialog.close());
$('#save-search').addEventListener('submit', async event => {
  event.preventDefault(); if (!appliedCriteria || saveButton.disabled) return; saving = true; syncSave();
  try {
    const updating=editingSearchId && $('#edit-existing').checked;
    const item = await api(updating?`/api/saved-searches/${editingSearchId}`:'/api/saved-searches', {method: updating?'PATCH':'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify({name: $('#search-name').value, criteria: appliedCriteria})});
    dialog.close(); savedStatus.replaceChildren(document.createTextNode(`Saved ${item.name||$('#search-name').value}. `)); const link=document.createElement('a');link.href='/saved-searches';link.textContent='Manage saved searches';savedStatus.append(link);openSave.focus();Site.guestNotice();
  } catch (error) { $('#save-error').textContent = `Unable to save: ${error.message}`; }
  finally { saving = false; syncSave(); }
});



const facetRequests=new Map();
function facetParams(target){
 const params=filterParams();for(const [key,value] of [...params])if(!value.trim())params.delete(key);
 for(const key of ['sort','reverse','page','page_size','distance_zip'])params.delete(key);
 if(!params.get('zip'))params.delete('radius');
 params.set('inventory',activeInventory);
 if(target==='year'){params.delete('year_min');params.delete('year_max');}
 else{params.delete(target);params.delete('exclude_'+target);}
 params.set('field',target);params.sort();return params;
}
function applyFacetData(data){
 stateLabels={...stateLabels,...data.state_labels};vehicleTypeLabels={...vehicleTypeLabels,...data.vehicle_type_labels};titleGroupLabels={...titleGroupLabels,...data.title_group_labels};titleDocumentLabels={...titleDocumentLabels,...data.title_document_labels};documentStateLabels={...documentStateLabels,...data.document_state_labels};documentTypeLabels={...documentTypeLabels,...data.document_type_labels};
 for(const [key,values] of Object.entries(data.options)){
  if(key==='year'){for(const name of ['year_min','year_max']){const field=filterField(name),selected=field.value;const years=[...new Set([...values.map(String),...(selected?[selected]:[])])].sort((a,b)=>Number(b)-Number(a));field.replaceChildren(new Option('Any year',''),...years.map(year=>new Option(year,year)));field.value=selected;}continue;}
  const list=document.getElementById('options-'+key);if(!list)continue;list.replaceChildren();list.dataset.loading='false';delete list.dataset.error;
  for(const value of values){const option=new Option(displayChoice(key,value),value);list.append(option);}
 }
 for(const name of ['title_state','document_type','state','vehicle_type','exclude_vehicle_type','title_group','title_type','exclude_title_type','exclude_title_group']){const field=filterField(name);if(field.dataset.selections){const typed=field.dataset.optionQuery;restoreChoice(field,field.dataset.selections);if(typed!==undefined){field.dataset.optionQuery=typed;field.value=typed;}}}
 const focused=document.activeElement;if(focused?.dataset.multi)focused.dispatchEvent(new Event('focus'));if(appliedCriteria)drawChips();
}
async function loadFacet(target){
 if(!target)return;
 const params=facetParams(target),key=params.toString(),previous=facetRequests.get(target);
 if(previous?.key===key&&Date.now()-previous.started<60000)return previous.promise;
 previous?.controller.abort();const controller=new AbortController(),entry={key,controller,promise:null,started:Date.now()};facetRequests.set(target,entry);
 const list=document.getElementById('options-'+target);if(list){list.replaceChildren();list.dataset.loading='true';delete list.dataset.error;}
 entry.promise=(async()=>{try{const data=await api('/api/filter-options?'+params,{signal:controller.signal});if(facetRequests.get(target)!==entry)return;applyFacetData(data);$('#filter-options-status').textContent='';}
 catch(error){if(error.name==='AbortError'||facetRequests.get(target)!==entry)return;facetRequests.delete(target);if(list){list.dataset.loading='false';list.dataset.error='true';}$('#filter-options-status').textContent=error.message||'Suggestions unavailable. Try again.';const focused=document.activeElement;if(focused?.dataset.multi)focused.dispatchEvent(new Event('faceterror'));}})();return entry.promise;
}
function loadOptions(){
 loadFacet('model');loadFacet('year');const input=document.activeElement;if(input?.dataset.facetTarget)loadFacet(input.dataset.facetTarget);
}


function syncClearButtons(){document.querySelectorAll('#filters .clear-field').forEach(button=>{button.hidden=!button.previousElementSibling.value;});}
for(const input of form.querySelectorAll('input:is([type=text],[type=search])')){
  const wrapper=node('div','clearable-field');input.parentNode.insertBefore(wrapper,input);wrapper.append(input);
  const label=filterKey(input)==='zip'?'ZIP code':input.closest('label').firstChild.textContent.trim();
  const button=node('button','clear-field','×');button.type='button';button.setAttribute('aria-label',`Clear ${label}`);button.hidden=!input.value;
  button.addEventListener('click',()=>{input.value='';delete input.dataset.selections;delete input.dataset.retained;renderSelected(input);syncClearButtons();if(filterKey(input)==='make')loadOptions('');input.dispatchEvent(new CustomEvent('change',{bubbles:true,detail:{clearOnly:true}}));input.focus();});
  input.addEventListener('input',syncClearButtons);wrapper.append(button);
}
function syncInventorySource(){for(const value of ['current','archived'])$('#inventory-'+value).setAttribute('aria-pressed',String(activeInventory===value));$('#inventory-scope-note').hidden=activeInventory!=='archived';}
for(const value of ['current','archived'])$('#inventory-'+value).addEventListener('click',()=>{if(activeInventory===value)return;activeInventory=value;filterField('inventory').value=value;syncInventorySource();page=1;galleryCache.clear();loadOptions(filterField('make').value);load();});
function setView(view,remember=false){viewMode=view==='list'?'list':'grid';results.classList.toggle('list-view',viewMode==='list');$('#grid-view').setAttribute('aria-pressed',String(viewMode==='grid'));$('#list-view').setAttribute('aria-pressed',String(viewMode==='list'));imageObserver.disconnect();results.replaceChildren();for(const lot of currentItems)results.append(card(lot));if(remember){Site.rememberView(viewMode);rememberURL();}}
$('#grid-view').addEventListener('click',()=>setView('grid',true));$('#list-view').addEventListener('click',()=>setView('list',true));
$('#reverse-sort').addEventListener('click',()=>{filterField('reverse').value=filterField('reverse').value==='true'?'':'true';page=1;syncSortZip();load();});
function syncSortZip(){
 $('#reverse-sort').setAttribute('aria-pressed',String(filterField('reverse').value==='true'));
 const visible=$('#sort').value==='nearest'||!!(filterField('zip').value&&filterField('radius').value);
 $('#sort-zip-field').hidden=false;
 $('#sort-radius-field').hidden=!visible;
 $('#query-distance').value=filterField('radius').value||'0';
 $('#clear-sort-radius').hidden=!(Number($('#query-distance').value)>0);
 $('#clear-filter-radius').hidden=!(Number(filterField('radius').value)>0);
 if(!(Number(filterField('radius').value)>0)){$('#radius-locations').hidden=true;$('#radius-locations').replaceChildren();}
 $('#query-origin').value=filterField('zip').value||distanceZip;
 $('#clear-sort-zip').hidden=!$('#query-origin').value;
}
$('#sort').addEventListener('change',()=>{
 if($('#sort').value==='nearest' && !filterField('zip').value)filterField('zip').value=distanceZip;
 if($('#sort').value==='nearest' && (!appliedCriteria?.zip||!filterField('radius').value))filterField('radius').value='0';
 syncSortZip();page=1;
 if($('#sort').value==='nearest' && !filterField('zip').value){$('#query-origin').focus();return;}
 load();
});
$('#query-origin').addEventListener('input',()=>{
 distanceZip=$('#query-origin').value;rememberDistanceZip();
 filterField('zip').value=distanceZip;syncClearButtons();
 $('#clear-sort-zip').hidden=!$('#query-origin').value;
});
$('#query-origin').addEventListener('change',()=>{
 const appliedOrigin=appliedCriteria?.zip||appliedCriteria?.distance_zip||'';
 if($('#query-origin').value===appliedOrigin)return;page=1;load();
});
$('#query-origin').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();page=1;load();}});
function syncToolbarRadius(){
 const value=$('#query-distance').value,field=filterField('radius');
 field.value=value||'0';
 $('#clear-sort-radius').hidden=!(Number(value)>0);
 $('#clear-filter-radius').hidden=!(Number(value)>0);
}
$('#clear-sort-radius').addEventListener('click',()=>{$('#query-distance').value='0';filterField('radius').value='0';$('#clear-sort-radius').hidden=true;page=1;load();$('#query-distance').focus();});
$('#query-distance').addEventListener('input',syncToolbarRadius);
$('#clear-filter-radius').addEventListener('click',()=>{$('#clear-sort-radius').click();filterField('radius').focus();});
form.addEventListener('input',event=>{if(filterKey(event.target)==='radius'){$('#query-distance').value=event.target.value||'0';$('#clear-sort-radius').hidden=$('#clear-filter-radius').hidden=!(Number(event.target.value)>0);}if(filterKey(event.target)==='zip'){distanceZip=event.target.value;rememberDistanceZip();$('#query-origin').value=distanceZip;$('#clear-sort-zip').hidden=!distanceZip;}});
$('#query-distance').addEventListener('change',()=>{if(!$('#query-distance').reportValidity())return;syncToolbarRadius();if(filterField('radius').value===appliedCriteria?.radius)return;page=1;load();});
$('#query-distance').addEventListener('keydown',event=>{if(event.key==='Enter'){event.preventDefault();if(!$('#query-distance').reportValidity())return;syncToolbarRadius();page=1;load();}});
function visibleSort(value){return ['nearest','year_desc','price_asc','sale_date','odometer_asc'].includes(value)?value:'year_desc';}
function resetLocationSort(){filterField('reverse').value='';const preferred=Site.preferences().sort;$('#sort').value=preferred && preferred!=='nearest'?visibleSort(preferred):'year_desc';}
$('#clear-sort-zip').addEventListener('click',()=>{
 distanceZip='';rememberDistanceZip();try{sessionStorage.setItem('slw.ipAttempted','yes');}catch{}
 filterField('zip').value='';filterField('radius').value='0';resetLocationSort();syncClearButtons();syncSortZip();page=1;load();$('#sort').focus();
});
function searchReturnURL(){const params=new URLSearchParams(appliedCriteria||location.search);params.set('page',page);params.set('page_size',$('#page-size').value);params.set('view',viewMode);return '/?'+params;}
function rememberURL(){if(!appliedCriteria)return;const url=searchReturnURL();history.replaceState({...history.state,inventorySearch:{url,scroll:scrollY}},'',url);Site.rememberLastSearch(url.slice(1));}
function rememberSearch(){
 const url=searchReturnURL(),state={url:url.slice(1),scroll:scrollY};
 history.replaceState({...history.state,inventorySearch:state},'',url);
 try{sessionStorage.setItem('slw.return',JSON.stringify(state));}catch{}
}
function useDefaults(prefs){setForm({zip:prefs.zip||'',radius:String(prefs.radius)});$('#sort').value=visibleSort(prefs.sort);$('#page-size').value=String(prefs.page_size);viewMode=prefs.view;currentItems=[];setView(viewMode);page=1;load();}
window.addEventListener('accountchange',()=>{const last=Site.lastSearch();if(last){const values=Object.fromEntries(new URLSearchParams(last.url));setView(Site.lastView()||values.view||viewMode);setForm(values);distanceZip=values.distance_zip||values.zip||'';$('#sort').value=visibleSort(values.sort);$('#page-size').value=values.page_size||String(Site.preferences().page_size);page=Math.max(1,Number(values.page)||1);load();}else if(appliedCriteria){Site.rememberView(viewMode);Site.rememberLastSearch(searchReturnURL().slice(1));}else setView(Site.lastView()||viewMode);});
window.addEventListener('applydefaults',event=>useDefaults(event.detail));
Site.ready.then(async()=>{
  const prefs=Site.preferences();const params=new URLSearchParams(location.search);let restored={};
  const returningSearch=!params.size&&Site.lastSearch();if(returningSearch){for(const [key,value] of new URLSearchParams(returningSearch.url))params.set(key,value);distanceZip=params.get('distance_zip')||params.get('zip')||'';}
  if(params.has('distance_zip'))distanceZip=params.get('distance_zip');
  try{restored=JSON.parse(sessionStorage.getItem('slw.return')||'{}');}catch{}
  if(history.state?.inventorySearch){const state=history.state.inventorySearch;restored={...state,url:state.url.startsWith('/?')?state.url.slice(1):state.url};}
  if(params.get('edit_search')){const item=await api('/api/saved-searches/'+encodeURIComponent(params.get('edit_search')));editingSearchId=item.id;$('#edit-existing-row').hidden=false;$('#edit-existing').checked=true;$('#search-name').value=item.name;params.delete('edit_search');params.set('inventory',item.criteria.inventory||'current');for(const [k,v] of Object.entries(item.criteria))params.set(k,v);}
  if(params.size){const values=Object.fromEntries(params);setForm(values);$('#sort').value=visibleSort(values.sort);$('#page-size').value=values.page_size||String(prefs.page_size);page=Math.max(1,Number(values.page)||1);viewMode=Site.lastView()||values.view||prefs.view;if(restored.url===location.search)restoreScroll=restored.scroll;}
  else{setForm({zip:prefs.zip||'',radius:String(prefs.radius)});$('#sort').value=visibleSort(prefs.sort);$('#page-size').value=String(prefs.page_size);viewMode=Site.lastView()||prefs.view;}
  setView(viewMode);load();loadOptions(filterField('make').value);if(!returningSearch&&!location.search)suggestIpZip();
});

// Chrome may ignore autocomplete="off" on address-like fields. These are
// inventory criteria, never shipping addresses or stored account credentials.
for(const input of form.querySelectorAll('input:is([type=text],[type=search])')){
 input.setAttribute('autocomplete','off');
 input.setAttribute('data-lpignore','true');
 input.setAttribute('data-1p-ignore','true');
 input.setAttribute('data-form-type','other');
 input.setAttribute('autocorrect','off');
 input.setAttribute('autocapitalize','off');
 input.setAttribute('spellcheck','false');
}

function spellingKey(value){return value.normalize('NFKC').toUpperCase().replace(/[\s\-‐‑–—]+/g,'');}
function spellingDistance(left,right){
 let previous=Array.from({length:right.length+1},(_,i)=>i),older;
 for(let i=1;i<=left.length;i++){const row=[i];for(let j=1;j<=right.length;j++){
  row[j]=Math.min(row[j-1]+1,previous[j]+1,previous[j-1]+(left[i-1]===right[j-1]?0:1));
  if(i>1&&j>1&&left[i-1]===right[j-2]&&left[i-2]===right[j-1])row[j]=Math.min(row[j],older[j-2]+1);
 }older=previous;previous=row;}return previous[right.length];
}
function spellingSuggestions(query,names){
 const key=spellingKey(query);if(key.length<4)return [];
 return names.map(name=>({name,distance:spellingDistance(key,spellingKey(name))})).filter(item=>item.distance<=(key.length>=7?2:1)).sort((a,b)=>a.distance-b.distance||a.name.localeCompare(b.name)).slice(0,5).map(item=>item.name);
}
const multiNames=new Set(['color','title_state','document_type','sale_status','damage','currency','title_group','exclude_city','exclude_title_group','state','make','model','city','auction','title_type','condition_type','run_status','vehicle_type','body_style','engine','transmission','fuel','drive','cylinders','exclude_title_type','exclude_vehicle_type','exclude_damage']);
function decodeChoices(value){try{if(value.trim().startsWith('[')){const data=JSON.parse(value);if(Array.isArray(data))return data;}}catch{}return value.split(',').map(v=>v.trim()).filter(Boolean);}
function restoreChoice(input,value){delete input.dataset.optionQuery;delete input.dataset.retained;const values=decodeChoices(value);input.value=values.map(v=>displayChoice(filterKey(input),v)).join(', ');if(values.length)input.dataset.selections=JSON.stringify(values);else delete input.dataset.selections;renderSelected(input);}
function filterParams(){
 const params=new URLSearchParams();
 for(const control of form.elements){
  if(!control.name||control.disabled||!['INPUT','SELECT','TEXTAREA'].includes(control.tagName))continue;
  if(['checkbox','radio'].includes(control.type)&&!control.checked)continue;
  const name=filterKey(control);
  if(control.dataset.selections){const values=JSON.parse(control.dataset.selections);params.set(name,values.length>1||values.some(v=>v.includes(','))?JSON.stringify(values):values[0]||'');}
  else params.set(name,control.value);
 }
 return params;
}
function renderSelected(input){const container=input.parentElement.querySelector('.selected-options');if(!container)return;container.replaceChildren();const values=input.dataset.selections?JSON.parse(input.dataset.selections):input.dataset.retained?JSON.parse(input.dataset.retained):[];if(!values.length)return;for(const value of values){const button=node('button','selected-option',(displayChoice(filterKey(input),value))+' ×');button.type='button';button.setAttribute('aria-label',`Remove ${value} from ${filterNames[filterKey(input)]}`);button.addEventListener('click',()=>{const next=values.filter(v=>v!==value);restoreChoice(input,JSON.stringify(next));input.dispatchEvent(new CustomEvent('change',{bubbles:true,detail:{clearOnly:true}}));if(filterKey(input)==='make')loadOptions(input.value);syncClearButtons();});container.append(button);}}
for(const input of form.querySelectorAll('input:is([type=text],[type=search])')){
 if(!multiNames.has(filterKey(input)))continue;
 input.dataset.multi='true';const target=filterKey(input)==='exclude_city'?'city':filterKey(input)==='exclude_title_group'?'title_group':filterKey(input)==='exclude_title_type'?'title_type':filterKey(input)==='exclude_vehicle_type'?'vehicle_type':filterKey(input)==='exclude_damage'?'damage':filterKey(input);
 input.dataset.facetTarget=target;let list=document.getElementById('options-'+target);if(!list){list=node('datalist');list.id='options-'+target;form.append(list);}
 input.removeAttribute('list');input.setAttribute('role','combobox');input.setAttribute('aria-autocomplete','list');input.setAttribute('aria-expanded','false');
 const popup=node('div','multi-options');popup.id='choices-'+filterKey(input);popup.hidden=true;popup.setAttribute('role','listbox');popup.setAttribute('aria-multiselectable','true');popup.setAttribute('aria-label',filterNames[filterKey(input)]+' choices');input.setAttribute('aria-controls',popup.id);
 const selected=node('div','selected-options');input.parentElement.append(popup,selected);let active=-1;
 const close=()=>{popup.hidden=true;input.setAttribute('aria-expanded','false');input.removeAttribute('aria-activedescendant');};
 const render=()=>{
  const values=input.dataset.selections?JSON.parse(input.dataset.selections):input.dataset.retained?JSON.parse(input.dataset.retained):[];const names=[...list.options].map(o=>o.value);const query=(input.dataset.optionQuery??(input.dataset.selections?'':input.value.split(',').at(-1))).trim().toUpperCase();
  if(list.dataset.loading==='true'){popup.replaceChildren(node('p','field-hint','Loading matching choices…'));popup.hidden=false;input.setAttribute('aria-expanded','true');return;}
  if(list.dataset.error==='true'){popup.replaceChildren(node('p','field-hint','Choices unavailable. Focus this field to retry.'));popup.hidden=false;input.setAttribute('aria-expanded','true');return;}
  let matches=names.filter(v=>!query||(v+' '+displayChoice(filterKey(input),v)).toUpperCase().includes(query)).slice(0,50);if(!query)matches=[...new Set([...values.filter(v=>names.includes(v)),...matches])].slice(0,50);popup.replaceChildren();active=-1;
  if(!matches.length&&['make','model'].includes(filterKey(input))){matches=spellingSuggestions(query,names);if(matches.length)popup.append(node('p','field-hint','Did you mean… Choose a suggestion to apply it.'));}
  for(const [i,value] of matches.entries()){
   const chosen=values.some(v=>v.toUpperCase()===value.toUpperCase());const option=node('button','multi-option',(chosen?'☑ ':'☐ ')+(displayChoice(filterKey(input),value)));option.type='button';option.id=popup.id+'-'+i;option.tabIndex=-1;option.setAttribute('role','option');option.setAttribute('aria-label',displayChoice(filterKey(input),value));option.setAttribute('aria-selected',String(chosen));
   option.addEventListener('mousedown',event=>event.preventDefault());option.addEventListener('click',()=>{const valid=values;const next=chosen?valid.filter(v=>v.toUpperCase()!==value.toUpperCase()):[...valid,value];if(next.length>20)return;const typedQuery=input.dataset.optionQuery;restoreChoice(input,JSON.stringify(next));if(typedQuery!==undefined){input.dataset.optionQuery=typedQuery;input.value=typedQuery;}syncClearButtons();input.dispatchEvent(new CustomEvent('change',{bubbles:true,detail:{clearOnly:true}}));if(filterKey(input)==='make')loadOptions(next.join(','));render();input.focus();});popup.append(option);
  }
  if(!matches.length)popup.append(node('p','field-hint','No suggestions. You can enter an exact source value.'));
  else if(names.length>50)popup.append(node('p','field-hint','Type to narrow options. Choose up to 20.'));
  popup.hidden=false;input.setAttribute('aria-expanded','true');
 };
 input.addEventListener('focus',()=>{loadFacet(target);render();});input.addEventListener('faceterror',render);input.addEventListener('input',()=>{input.dataset.optionQuery=input.value;if(input.dataset.selections)input.dataset.retained=input.dataset.selections;delete input.dataset.selections;renderSelected(input);render();});input.addEventListener('blur',()=>setTimeout(()=>{if(document.activeElement!==input){close();delete input.dataset.optionQuery;if(input.dataset.selections)input.value=JSON.parse(input.dataset.selections).map(v=>displayChoice(filterKey(input),v)).join(', ');}},100));
 input.addEventListener('keydown',event=>{if(event.key==='Escape'){close();event.stopPropagation();}if(event.key==='ArrowDown'||event.key==='ArrowUp'){event.preventDefault();if(popup.hidden)render();const options=[...popup.querySelectorAll('[role=option]')];if(!options.length)return;active=(active+(event.key==='ArrowDown'?1:-1)+options.length)%options.length;options.forEach((o,i)=>o.classList.toggle('active-option',i===active));input.setAttribute('aria-activedescendant',options[active].id);options[active].scrollIntoView({block:'nearest'});}if(event.key==='Enter'&&active>=0&&!popup.hidden){event.preventDefault();popup.querySelectorAll('[role=option]')[active]?.click();}});
}

form.addEventListener('change',event=>{
 const input=event.target;if(!input.dataset.multi||!input.dataset.retained)return;
 const retained=JSON.parse(input.dataset.retained),typed=decodeChoices(input.value);
 const dataList=document.getElementById('options-'+(filterKey(input).startsWith('exclude_')?filterKey(input).slice(8):filterKey(input)));
 const options=dataList?[...dataList.options].map(o=>o.value):[];
 const added=typed.map(v=>options.find(o=>o.toUpperCase()===v.toUpperCase()||displayChoice(filterKey(input),o).toUpperCase()===v.toUpperCase())||v);
 restoreChoice(input,JSON.stringify([...new Set([...retained,...added])]));syncClearButtons();
},true);

function renderRadiusLocations(locations){
 const region=$('#radius-locations');region.replaceChildren();const origin=filterField('zip').value;
 const geographic=origin&&Number(filterField('radius').value)>0;region.hidden=!geographic;if(!geographic)return;
 if(region.hidden)return;
 region.append(node('h2','',Number(filterField('radius').value)>0?'Locations in your radius':'Locations by distance'));
 region.append(node('p','radius-origin',`Your location · ZIP ${origin}`));
 const selected=filterField('city').dataset.selections?JSON.parse(filterField('city').dataset.selections):decodeChoices(filterField('city').value||'');
 const excluded=filterField('exclude_city').dataset.selections?JSON.parse(filterField('exclude_city').dataset.selections):decodeChoices(filterField('exclude_city').value||'');
 function applyCities(included,hidden){
  if(included.length>20||hidden.length>20){$('#location-note').textContent='Choose up to 20 included or excluded cities.';return;}
  restoreChoice(filterField('city'),JSON.stringify(included));restoreChoice(filterField('exclude_city'),JSON.stringify(hidden));syncClearButtons();page=1;load();
 }
 const draw=items=>{const list=node('div','radius-city-list');for(const item of items){
   const city=item.city.toUpperCase(),off=excluded.includes(city),chosen=selected.includes(city);
   const chip=node('span','radius-city'+(off?' excluded':'')+(chosen?' selected':''));
   const choose=node('button','radius-city-select',`${item.city}, ${item.state} · ${item.is_origin?'Your location':item.distance_miles==null?'Origin city':Math.round(item.distance_miles)+' miles'}`);choose.type='button';choose.setAttribute('aria-label',`Show only ${item.city}, ${item.state}`);choose.setAttribute('aria-pressed',String(chosen));
   choose.addEventListener('click',()=>applyCities(chosen?selected.filter(c=>c!==city):[...selected,city],excluded.filter(c=>c!==city)));
   const hide=node('button','radius-city-hide',off?'+':'×');hide.type='button';hide.setAttribute('aria-label',`${off?'Include':'Exclude'} ${item.city}, ${item.state}`);
   hide.addEventListener('click',()=>applyCities(selected.filter(c=>c!==city),off?excluded.filter(c=>c!==city):[...excluded,city]));
   chip.append(choose,hide);list.append(chip);
 }return list;};
 region.append(draw(locations.slice(0,6)));
 if(locations.length>6){const more=node('details');more.append(node('summary','',`More locations (${locations.length-6})`),draw(locations.slice(6)));region.append(more);}
}

PhotoZoom.attach($('#search-high-photo'));
const searchPhotoPreload=PhotoPreload.create();
let searchViewerPhotos=[],searchViewerPosition=0,searchViewerTrigger=null,searchViewerRequest=0;
function showSearchPhoto(index){
 if(!searchViewerPhotos.length)return;
 searchViewerPosition=(index+searchViewerPhotos.length)%searchViewerPhotos.length;
 const photo=searchViewerPhotos[searchViewerPosition],img=$('#search-high-photo'),message=$('#search-photo-placeholder');
 PhotoZoom.reset(img);
 const sources=[...new Set([photo.high,photo.standard,photo.thumbnail].filter(Boolean))];
 img.hidden=true;message.hidden=false;message.textContent='Loading photo…';
 img.alt=`${$('#search-viewer-heading').textContent}, photo ${searchViewerPosition+1}`;
 img.onload=()=>{img.hidden=false;message.hidden=true;if($('#photo-viewer').open)searchPhotoPreload.start(searchViewerPhotos,searchViewerPosition);};
 img.onerror=()=>{if(sources.length){$('#search-photo-notice').textContent='Requested size unavailable; showing the best available source photo.';img.src=sources.shift();}else{img.hidden=true;message.hidden=false;message.textContent='Photo unavailable';}};
 $('#search-viewer-position').textContent=`Photo ${searchViewerPosition+1} of ${searchViewerPhotos.length} · Photos: Copart`;
 if(sources.length)img.src=sources.shift();else img.onerror();
 for(const id of ['search-viewer-previous','search-viewer-next'])$('#'+id).disabled=searchViewerPhotos.length<2;
}
async function openSearchPhotos(lot,trigger){
 const request=++searchViewerRequest;searchViewerTrigger=trigger;searchViewerPhotos=[];
 $('#search-viewer-heading').textContent=[lot.year,lot.make,lot.model,`· Lot ${lot.lot_number}`].filter(Boolean).join(' ');
 $('#search-viewer-position').textContent='';$('#search-photo-notice').textContent='';$('#search-high-photo').hidden=true;
 $('#search-photo-placeholder').hidden=false;$('#search-photo-placeholder').textContent='Loading photos…';
 for(const id of ['search-viewer-previous','search-viewer-next'])$('#'+id).disabled=true;
 $('#photo-viewer').showModal();
 try{const data=await galleryFor(lot.lot_number);if(request!==searchViewerRequest||!$('#photo-viewer').open)return;
  searchViewerPhotos=data.photos||[];$('#search-photo-notice').textContent=data.notice||'';
  if(searchViewerPhotos.length)showSearchPhoto(photoPositions.get(lot.lot_number)||0);else $('#search-photo-placeholder').textContent='No photos available';
 }catch{$('#search-photo-placeholder').textContent='Photos unavailable. Close and try again.';}
}
$('#search-viewer-previous').addEventListener('click',()=>showSearchPhoto(searchViewerPosition-1));
$('#search-viewer-next').addEventListener('click',()=>showSearchPhoto(searchViewerPosition+1));
$('#search-viewer-close').addEventListener('click',()=>$('#photo-viewer').close());
$('#photo-viewer').addEventListener('keydown',event=>{if(event.key==='ArrowLeft'||event.key==='ArrowRight'){event.preventDefault();showSearchPhoto(searchViewerPosition+(event.key==='ArrowLeft'?-1:1));}});
$('#photo-viewer').addEventListener('close',()=>{searchViewerRequest++;searchPhotoPreload.clear();const img=$('#search-high-photo');img.onload=img.onerror=null;PhotoZoom.reset(img);img.removeAttribute('src');searchViewerPhotos=[];searchViewerTrigger?.focus();});

function updateDraftApply(){const allowed=draftCanApply||$('#draft-ack').checked;$('#apply-draft').disabled=!allowed;}
function applySearchDraft(){
 if(!draftCanApply&&!$('#draft-ack').checked){$('#draft-status').textContent='Review the unresolved restrictions before applying the draft.';return;}
 draftReview=false;$('#search-draft').hidden=true;$('#draft-status').textContent='Applying your edited structured filters…';closeDrawer(false);page=1;load();
}
$('#describe-form').addEventListener('submit',async event=>{
 event.preventDefault();const version=++draftVersion;$('#build-search').disabled=true;$('#draft-status').textContent='Building draft…';
 try{
  const draft=await api('/api/search-draft',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:$('#search-description').value,inventory:activeInventory})});
  if(version!==draftVersion)return;
  // Stop an older result request before entering review mode.
  controller?.abort();loading=false;results.setAttribute('aria-busy','false');
  draftReview=true;draftCanApply=draft.ready;setForm(draft.filters);$('#sort').value=visibleSort(draft.filters.sort);syncSortZip();
  $('#draft-interpretations').replaceChildren(...draft.interpretations.map(text=>node('li','',text)));
  const issues=$('#draft-issues');issues.replaceChildren();
  for(const issue of draft.unresolved)issues.append(node('p','draft-warning',`${issue.phrase}: ${issue.message}${issue.options?' Options: '+issue.options.join('; '):''}`));
  for(const issue of draft.conflicts)issues.append(node('p','draft-warning','Conflict: '+issue));
  $('#draft-ack-row').hidden=draft.ready;$('#draft-ack').checked=false;updateDraftApply();
  $('#search-draft').hidden=false;$('#draft-status').textContent=draft.ready?'Draft ready. Review or edit the filters, then choose Search.':'Needs a decision. Revise the sentence and rebuild, or explicitly review the edited filters.';
  previous.disabled=next.disabled=true;syncSave();
 }catch(error){$('#draft-status').textContent=error.message;}finally{$('#build-search').disabled=false;}
});
$('#draft-ack').addEventListener('change',updateDraftApply);
$('#apply-draft').addEventListener('click',applySearchDraft);
$('#edit-draft-filters').addEventListener('click',()=>{if(mobile.matches)drawer(true);else $('#filters').scrollIntoView({behavior:'smooth',block:'start'});});
$('#cancel-draft').addEventListener('click',()=>{draftReview=false;$('#search-draft').hidden=true;$('#draft-status').textContent='Draft discarded.';setForm(appliedCriteria||{});$('#sort').value=visibleSort(appliedCriteria?.sort);load();});

function discardDraftForReset(){draftReview=false;$('#search-draft').hidden=true;$('#draft-status').textContent='';}

function rememberDistanceZip(){try{sessionStorage.setItem('slw.distanceZip',distanceZip);}catch{}}
async function suggestIpZip(){
 if(distanceZip||filterField('zip').value)return;
 try{if(sessionStorage.getItem('slw.ipAttempted'))return;sessionStorage.setItem('slw.ipAttempted','yes');}catch{}
 const abort=new AbortController();const timeout=setTimeout(()=>abort.abort(),5000);
 try{
  const response=await fetch('https://ipapi.co/json/',{signal:abort.signal,credentials:'omit',referrerPolicy:'no-referrer',redirect:'error'});
  if(!response.ok)throw new Error('lookup');const data=await response.json();
  if(data.error||(data.country_code!=='US'&&data.country!=='US')||!/^\d{5}$/.test(data.postal||''))throw new Error('postal');
  // Never overwrite a ZIP typed or restored while the provider was responding.
  if(distanceZip||filterField('zip').value||$('#query-origin').value)return;
  distanceZip=data.postal;rememberDistanceZip();syncSortZip();
  const note=$('#ip-location-note');note.replaceChildren(document.createTextNode('Approximate ZIP suggested from your public IP by '));const link=node('a','','ipapi.co');link.href='https://ipapi.co';link.target='_blank';link.rel='noopener noreferrer';note.append(link,document.createTextNode('. Edit ZIP to correct it. This adds distances without limiting the search radius.'));
  load();
 }catch{if(!distanceZip&&!filterField('zip').value)$('#ip-location-note').textContent='Automatic ZIP suggestion unavailable. Enter a US ZIP beside Sort to show vehicle distances.';}
 finally{clearTimeout(timeout);}
}

function syncAddedOptions(){
 const enabled=filterField('newly_added').checked;$('#newly-added-options').hidden=!enabled;
 filterField('added_period').disabled=!enabled;
 filterField('added_count').disabled=!enabled||!filterField('added_period').value;
 if(!filterField('added_period').value)filterField('added_count').value='';
 else if(enabled&&!filterField('added_count').value)filterField('added_count').value='1';
}

function syncBinAddedOptions(){
 const available=filterField('buy_now').checked;$('#buy-now-options').hidden=!(available||filterField('make_offer').checked);filterField('buy_now_recent').disabled=!available;
 const enabled=available&&filterField('buy_now_recent').checked;$('#bin-added-options').hidden=!enabled;
 for(const name of ['bin_added_count','bin_added_period'])filterField(name).disabled=!enabled;
 if(enabled){if(!filterField('bin_added_count').value)filterField('bin_added_count').value='1';if(!filterField('bin_added_period').value)filterField('bin_added_period').value='days';}
}
$('#reset-filters-inline').addEventListener('pointerdown',event=>event.preventDefault());
$('#reset-filters-inline').addEventListener('click',()=>form.reset());

$('#search-description').addEventListener('input',()=>{$('#clear-description').hidden=!$('#search-description').value;});
$('#clear-description').addEventListener('click',()=>{draftVersion++;$('#search-description').value='';$('#clear-description').hidden=true;$('#build-search').disabled=false;$('#draft-status').textContent='Description cleared.';$('#search-description').focus();});
$('#search-description').addEventListener('keydown',event=>{
 if(event.key==='Enter'&&!event.shiftKey&&!event.isComposing){event.preventDefault();if(!$('#build-search').disabled)$('#describe-form').requestSubmit();}
});

function syncPriceChangeOptions(){
 const available=filterField('buy_now').checked;filterField('bin_price_changed').disabled=!available;
 const enabled=available&&filterField('bin_price_changed').checked;$('#bin-change-options').hidden=!enabled;
 for(const key of ['bin_change_unit','bin_change_min','bin_change_recent'])filterField(key).disabled=!enabled;
 const recent=enabled&&filterField('bin_change_recent').checked;$('#bin-change-time-options').hidden=!recent;for(const key of ['bin_change_count','bin_change_period'])filterField(key).disabled=!recent;
 if(recent){if(!filterField('bin_change_count').value)filterField('bin_change_count').value='1';if(!filterField('bin_change_period').value)filterField('bin_change_period').value='days';}
 if(enabled){if(!filterField('bin_change_unit').value)filterField('bin_change_unit').value='percent';if(!filterField('bin_change_min').value)filterField('bin_change_min').value='0';}
}

function syncInlineReset(){
 const params=filterParams();
 const ignored=new Set(['inventory','sort','reverse','page','page_size','view','distance_zip']);
 const selected=[...params].some(([key,value])=>!ignored.has(key)&&value.trim()&&value!=='false'&&(key!=='radius'||(params.get('zip')&&Number(value)>0)));
 $('#reset-filters-inline').hidden=!selected;
}
form.addEventListener('input',()=>queueMicrotask(syncInlineReset));

for(const name of ['year_min','year_max'])filterField(name).addEventListener('focus',()=>loadFacet('year'));

window.addEventListener('currencychange',()=>setView(viewMode));
