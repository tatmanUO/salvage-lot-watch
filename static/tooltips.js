/* Shared field help. Visual help appears only after one second of mouse hover. */
(()=>{
 const help={
 make:'Choose one or more manufacturers. Multiple choices match any selected make.',
 model:'Choose one or more model families. Equivalent spacing and hyphen spellings are grouped automatically. Select a spelling suggestion to correct a typo.',
 variant:'Reviewed vehicle identities spanning model descriptions and trims. WRX includes STI; WRX STI restricts to STI trims. F-150 Lightning excludes the older SVT Lightning.',
 year_min:'Oldest model year to include. This year is included in the results.',year_max:'Newest model year to include. This year is included in the results.',
 state:'Filter by the auction yard’s state or province, not the state that issued its title. Multiple choices match any selected state.',
 city:'Match exact auction yard cities. Choose several cities to include any of them.',
 zip:'Five-digit US ZIP code. Leading zeros are preserved. With a radius or Nearest sort it is the approximate distance origin; otherwise it matches the yard ZIP exactly.',
 radius:'Maximum approximate straight-line distance in miles, from 1 to 3,000. Distances use yard coordinates or ZIP centers, not driving routes. Radius searches cross state lines unless you also select a state.',
 auction:'Match an exact source yard name. A city may contain more than one auction yard.',
 title_group:'Broad title category from reviewed source document codes and issuing states. Unknown combinations remain unclassified. Verify the source document before bidding.',
 title_type:'Exact source sale-document code. Meanings can differ by issuing state. Labels list verified categories and states; unverified states are explicitly marked.',
 condition_type:'D: Run & Drive Verified. S: engine starts. E: enhancement program. N: unspecified in this snapshot. These are source observations, not a guarantee of current operation.',
 run_status:'Operational status reported by the feed. NONE displays the original DEFAULT value; it means no specific report, not that the vehicle cannot run.',
 keys:'Present requires source YES; absent requires NO. Unknown includes missing or other source values such as EXM. Unknown does not mean no keys.',
 damage:'Primary source damage category. Multiple categories match any selected one. Secondary damage is not filtered.',
 odometer_min:'Minimum reported odometer reading, including this value. Choose Miles to restrict to US lots. Readings may be unverified.',
 odometer_max:'Maximum reported odometer reading, including this value. Choose Miles to restrict to US lots. Readings may be unverified.',
 odometer_unit:'Miles restricts results to US lots. Source units includes all countries without conversion; the feed may have exceptional units in its notes.',
 vehicle_type:'Source vehicle category with readable labels. Automobiles includes cars, SUVs and pickups; use Body style to narrow the shape.',
 body_style:'Exact source body style, such as sedan, coupe, SUV or pickup. Missing styles do not match a selected value.',
 engine:'Exact source engine descriptor. Trailing decimal zeros are hidden for readability; filtering still uses the original value.',
 transmission:'Exact source transmission category. NONE is a legitimate source category for vehicles without a transmission.',
 fuel:'Fuel category supplied by the source, such as gas, diesel, electric or hybrid.',drive:'Source drivetrain category, such as front-wheel, rear-wheel or all-wheel drive.',
 cylinders:'Engine cylinder count. Numeric choices are sorted lowest to highest; nonnumeric source codes remain at the end.',
 buy_now_recent:'Only currently available Buy It Now lots whose availability was first observed within the selected period. Existing availability dates are unknown until a transition is observed.',bin_added_count:'Number of days, weeks or calendar months since Buy It Now availability was observed, from 1 to 3,650.',bin_added_period:'Choose days, weeks or calendar months. Price changes while Buy It Now stays available do not reset its availability date.',
 buy_now:'Only lots with a Buy-It-Now Price greater than zero. A reported bid or estimated value does not indicate Buy It Now availability.',
 wholesale:'Only lots explicitly marked wholesale by the source feed.',newly_added:'Filter by when this app first saw a lot. Select a number and minutes, hours, days, weeks or calendar months. The initial snapshot establishes the baseline; this is not the source listing creation date.',added_count:'How many minutes, hours, days, weeks or calendar months to look back, from 1 to 3,650. The cutoff is inclusive.',added_period:'Minutes and hours use elapsed time. Days and weeks use the app’s Pacific timezone. Months are calendar months, with month-end dates clamped. Saved searches keep this relative period.',
 has_sale_date:'Exclude undated lots without requiring a date range. Combine with From and To to narrow scheduled auction dates.',
 sale_date_from:'Earliest auction date to include, inclusive. Lots without a scheduled date are excluded.',sale_date_to:'Latest auction date to include, inclusive. Lots without a scheduled date are excluded.',
 price_min:'Minimum Buy It Now price, inclusive. Amounts use the lot’s listed currency; no currency conversion.',price_max:'Maximum Buy It Now price, inclusive. This is a fixed-price filter, not the current bid.',
 currency:'Only lots whose listed currency matches this source code, such as USD or CAD. No currency conversion is performed.',
 exclude_city:'Exclude every yard with these city names, including a same-named city in another state. Radius chips show excluded cities so you can restore them.',
 exclude_damage:'Exclude exact primary damage categories. Missing or different damage values remain included.',
 exclude_title_group:'Exclude reviewed broad title categories. Unclassified documents remain included unless separately excluded.',exclude_title_type:'Exclude these exact raw document codes across issuing states.',exclude_vehicle_type:'Exclude these exact source vehicle categories.',
 sort:'Choose the result order. Nearest needs a ZIP origin. Reverse order flips the selected order; sorting alone does not require a vehicle attribute to be present.',
 reverse:'Reverse the selected result order, including the lot-number tie-breaker. Returns to page one.',
 page_size:'Number of lots displayed per page. Only photos for displayed results are requested.',
 view:'Grid uses standard-definition images; List uses compact thumbnails. Both layouts contain the same results and vehicle fields.',
 email:'Your sign-in email. Account preferences, alerts and saved searches are private to the signed-in account.',password:'Use a unique password of at least 12 characters. Passwords are stored only as salted hashes.',
 name:'Name this saved search so you can reopen its structured filters against the current inventory.'
 };
 for(const field of ['price','current_bid','estimated_value','odometer']){
  const subject={price:'Buy It Now price',current_bid:'reported current bid',estimated_value:'estimated retail value',odometer:'reported odometer'}[field];
  for(const [suffix,bound] of [['min','at least (inclusive)'],['max','up to (inclusive)'],['min_exclusive','over (exclusive)'],['max_exclusive','under (exclusive)']]){
   const key=field+'_'+suffix;
   if(!help[key])help[key]=`Filter ${subject}: ${bound}. ${field==='odometer'?'Check source units and odometer verification.':'Amounts use each lot’s listed currency, not a currency conversion.'}`;
  }
 }
 Object.assign(help,{enabled:'Enable scheduled inventory refreshes in the separate worker. Disabling leaves manual refresh available.',interval_minutes:'Fixed delay in minutes after each refresh completes. The server enforces the feed minimum of 15 minutes.',randomize:'Choose a fresh random interval after each completed refresh, within the validated minimum and maximum.',minimum_minutes:'Smallest randomized delay in minutes. Must respect the feed’s allowed minimum refresh rate.',maximum_minutes:'Largest randomized delay in minutes. Must be at least the minimum interval.',from:'First date in the selected analytics range, inclusive.',to:'Last date in the selected analytics range, inclusive.'});
 const special={
 'distance-refresh-days':'Number of days before cached yard distances are rebuilt. Existing known ZIP origins are precomputed; new origins are cached when first searched.',
 'feed-api-key':'Replace the authorized feed API key. The value stays server-side and is encrypted at rest. Existing secret values are never returned.',
 'sort':help.sort,'query-origin':help.zip,'query-distance':help.radius,'page-size':help.page_size,
 'search-description':'Describe supported vehicle, location, price and condition criteria. Press Enter or Build search to create an editable draft; Shift+Enter adds a line break. The draft does not run until you choose Search. Unresolved restrictions require a decision.',
 'reverse-sort':help.reverse,'ntfy-topic':'Your account’s random ntfy topic. Anonymous topics are public: anyone who knows it can read or publish to it. Do not share it.',
 'in-app-enabled':'Enable private in-app alerts for new matches in your alert-enabled saved searches.',
 'push-enabled':'Opt into phone pushes using your selected provider. Enable push for individual saved searches separately; vehicle and account details remain inside this app.'
 };
 const tooltip=document.createElement('div');tooltip.id='field-help-tooltip';tooltip.className='field-help-tooltip';tooltip.role='tooltip';tooltip.hidden=true;document.body.append(tooltip);
 let timer,target,oldDescription;
 function hide(){clearTimeout(timer);if(target){if(oldDescription===null)target.removeAttribute('aria-describedby');else target.setAttribute('aria-describedby',oldDescription);}target=null;tooltip.hidden=true;}
 function content(field){return special[field.id]||help[field.dataset.filter||field.name]||field.dataset.help;}
 function show(field){
  const text=content(field);if(!text)return;hide();target=field;oldDescription=field.getAttribute('aria-describedby');field.setAttribute('aria-describedby',[oldDescription,tooltip.id].filter(Boolean).join(' '));
  tooltip.textContent=text;tooltip.hidden=false;const rect=field.getBoundingClientRect(),box=tooltip.getBoundingClientRect();
  const left=Math.max(10,Math.min(rect.left,innerWidth-box.width-10));
  const popup=document.getElementById(field.getAttribute('aria-controls'));
  const dropdown=popup&&!popup.hidden?popup.getBoundingClientRect():null;
  const above={left,top:rect.top-box.height-10},below={left,top:rect.bottom+10};
  const right={left:(dropdown?.right||rect.right)+10,top:Math.max(10,Math.min(rect.top,innerHeight-box.height-10))};
  const sideLeft={left:(dropdown?.left||rect.left)-box.width-10,top:right.top};
  const opensBelow=dropdown?dropdown.top>=rect.top:rect.top<innerHeight/2;
  const candidates=dropdown?(opensBelow?[above,right,sideLeft,below]:[below,right,sideLeft,above]):field.tagName==='SELECT'?[right,sideLeft,above,below]:[below,above,right,sideLeft];
  const fits=point=>point.left>=8&&point.top>=8&&point.left+box.width<=innerWidth-8&&point.top+box.height<=innerHeight-8;
  const overlaps=point=>dropdown&&point.left<dropdown.right&&point.left+box.width>dropdown.left&&point.top<dropdown.bottom&&point.top+box.height>dropdown.top;
  const chosen=candidates.find(point=>fits(point)&&!overlaps(point));
  if(!chosen){tooltip.hidden=true;return;} // A tiny viewport must not obscure choices.
  tooltip.style.left=chosen.left+'px';tooltip.style.top=chosen.top+'px';
 }
 function fieldFor(node){return node.closest?.('input,select,textarea,[data-help],#reverse-sort');}
 document.addEventListener('pointerover',event=>{const field=fieldFor(event.target);if(!field||field.contains(event.relatedTarget)||!content(field))return;hide();timer=setTimeout(()=>show(field),1000);});
 document.addEventListener('pointerout',event=>{const field=fieldFor(event.target);if(field&&!field.contains(event.relatedTarget))hide();});
 document.addEventListener('focusin',event=>{const field=fieldFor(event.target);const text=field&&content(field);if(text)field.setAttribute('aria-description',text);});
 document.addEventListener('keydown',event=>{if(event.key==='Escape')hide();});
 window.addEventListener('scroll',hide,true);window.addEventListener('resize',hide);
})();
