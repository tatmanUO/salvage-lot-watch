/* Opaque server sessions; default preferences are separate from search state. */
window.Site = (() => {
  const defaults={view:'grid',zip:'',radius:0,sort:'year_desc',page_size:12};
  let state={user:null,csrf:null,preferences:{}};let viewWrites=Promise.resolve(),searchWrites=Promise.resolve();
  function viewKey(){return 'slw.lastView.'+(state.user?state.user._id:'guest');}
  function lastView(){let local;try{local=localStorage.getItem(viewKey());}catch{}const value=state.user?.last_view||local;return ['grid','list'].includes(value)?value:null;}
  function rememberView(view){if(!['grid','list'].includes(view))return;try{localStorage.setItem(viewKey(),view);}catch{}if(state.user){const uid=state.user._id;state.user.last_view=view;viewWrites=viewWrites.catch(()=>{}).then(()=>{if(state.user?._id===uid)return api('/api/preferences/last-view',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({view})});});}}
  function searchKey(){return 'slw.lastSearch.'+(state.user?state.user._id:'guest');}
  function lastSearch(){let local;try{local=JSON.parse(localStorage.getItem(searchKey())||'null');}catch{}const remote=state.last_search;const valid=value=>value&&typeof value.url==='string'&&value.url.startsWith('?');return valid(local)&&(!valid(remote)||Date.parse(local.updated_at)>=Date.parse(remote.updated_at))?local:valid(remote)?remote:null;}
  function rememberLastSearch(url){
   if(typeof url!=='string'||!url.startsWith('?'))return;let existing;try{existing=JSON.parse(localStorage.getItem(searchKey())||'null');}catch{}if(existing?.url===url)return;
   const value={url,updated_at:new Date().toISOString()},key=searchKey(),uid=state.user?._id;
   try{localStorage.setItem(key,JSON.stringify(value));}catch{}
   if(uid)searchWrites=searchWrites.catch(()=>{}).then(async()=>{if(state.user?._id!==uid)return;const data=await api('/api/preferences/last-search',{method:'PUT',keepalive:true,headers:{'Content-Type':'application/json'},body:JSON.stringify({url})});let current;try{current=JSON.parse(localStorage.getItem(key)||'null');}catch{}if(current?.url===url){state.last_search=data.last_search;try{localStorage.setItem(key,JSON.stringify(data.last_search));}catch{}}}).catch(()=>{});
  }
  function guestPrefs(){try{return JSON.parse(sessionStorage.getItem('slw.preferences')||'{}');}catch{return {};}}
  const api=async(url,options={})=>{
    const mutation=options.method && options.method!=='GET';
    await ready;
    const headers={...(options.headers||{})};
    if(mutation) headers['X-CSRF-Token']=state.csrf;
    const started=performance.now();
    let response;
    try{response=await fetch(url,{...options,headers});}
    catch(error){if(error.name!=='AbortError')window.PerformanceMonitor?.measure('browser_api','unmatched',performance.now()-started,0,options.method||'GET');throw error;}
    const report=()=>window.PerformanceMonitor?.measure('browser_api',response.headers.get('X-Route-Pattern')||'unmatched',performance.now()-started,response.status,options.method||'GET');
    if(response.status===204){report();return null;}
    let data;try{data=await response.json();}catch{report();throw new Error('The server returned an unreadable response.');}
    report();
    if(!response.ok)throw new Error(data.error||'Request failed');
    if(data.preferences && !data.csrf)state.preferences=data.preferences;
    if(data.csrf){state=data;render();window.dispatchEvent(new CustomEvent('accountchange'));}
    return data;
  };
  const fragment=document.createElement('div');
  fragment.innerHTML=`<dialog id="account-dialog" aria-labelledby="account-heading"><div class="dialog-heading"><h2 id="account-heading">Your account</h2><button class="icon-button" data-close="account-dialog" aria-label="Close account">×</button></div><div id="signed-in" hidden><p id="account-email"></p><p>Your searches are private to your account.</p><p><a href="/settings" class="primary">Settings</a> <a href="/alerts" class="secondary">Alerts</a></p><button id="signout" class="secondary">Sign out</button></div><form id="auth-form"><div class="tab-buttons"><button type="button" id="signin-tab" aria-pressed="true">Sign in</button><button type="button" id="signup-tab" aria-pressed="false">Create account</button></div><label>Email<input id="auth-email" type="email" autocomplete="email" maxlength="254" required></label><label>Password<input id="auth-password" type="password" autocomplete="current-password" minlength="12" maxlength="256" required></label><p class="field-hint">Use at least 12 characters. This local app does not send verification or reset emails.</p><button id="auth-submit" class="primary">Sign in</button></form><p id="auth-error" role="alert"></p><button id="preferences-open" class="text-button">Search preferences</button></dialog>
  <dialog id="preferences-dialog" aria-labelledby="preferences-heading"><div class="dialog-heading"><h2 id="preferences-heading">Search defaults</h2><button class="icon-button" data-close="preferences-dialog" aria-label="Close preferences">×</button></div><p>Defaults start new searches. They don’t change your currently applied filters.</p><form id="preferences-form"><label>View<select name="view"><option value="grid">Grid</option><option value="list">List</option></select></label><label>Default ZIP<input name="zip" type="text" maxlength="5" pattern="[0-9]{5}" inputmode="numeric" placeholder="Optional"></label><label>Default radius (miles)<input name="radius" type="number" min="0" max="3000" required></label><label>Default sort<select name="sort"><option value="nearest">Nearest</option><option value="year_desc" selected>Year: newest first</option><option value="price_asc">Buy It Now: low to high</option><option value="sale_date">Auction date: soonest first</option><option value="odometer_asc">Odometer: lowest</option></select></label><label>Results per page<select name="page_size"><option>2</option><option>12</option><option>24</option><option>48</option><option>100</option></select></label><button class="primary">Save defaults</button><button id="use-defaults" class="secondary" type="button">Start a new search with defaults</button></form><p id="preferences-status" role="status"></p></dialog>`;
  const menu=document.createElement('nav');menu.id='account-menu';menu.className='account-dropdown';menu.hidden=true;menu.setAttribute('aria-label','Account menu');
  menu.innerHTML=`<p id="account-menu-email"></p><a href="/settings">Settings</a><a href="/auction-notifications">Auction notifications</a><a href="/saved-searches">Saved searches</a><a href="/alerts">Alerts</a><button id="account-menu-preferences" type="button">Search preferences</button><button id="account-menu-signout" type="button">Sign out</button><p id="account-menu-status" role="status"></p>`;
  fragment.append(menu);document.body.append(fragment);
  const $=s=>document.querySelector(s);
  let mode='signin';
  function render(){
    if(state.user)document.querySelector('#guest-save-notice')?.remove();
    const user=state.user;const trigger=$('#account-trigger');if(trigger){trigger.textContent=user?'Account ▾':'Sign in';trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-controls',user?'account-menu':'account-dialog');trigger.setAttribute('aria-haspopup',user?'true':'dialog');}menu.hidden=true;$('#account-menu-email').textContent=user?.email||'';
    const alerts=$('#alerts-link');if(alerts)alerts.hidden=!user;if(user)updateUnread();
    const admin=$('#admin-link');if(admin)admin.hidden=!(user&&user.role==='admin');
    $('#signed-in').hidden=!user;$('#auth-form').hidden=!!user;$('#account-email').textContent=user?.email||'';
  }
  async function updateUnread(){try{const response=await fetch('/api/alerts');if(response.ok){const data=await response.json();const count=$('#alerts-count');if(count)count.textContent=data.unread;}}catch{}}
  window.addEventListener('alertschange',updateUnread);
  function preferences(){const prefs={...defaults,...(state.user?state.preferences:guestPrefs())};if(prefs.sort==='lot')prefs.sort='year_desc';return prefs;}
  const ready=fetch('/api/session').then(async r=>{if(!r.ok)throw new Error('Account service unavailable');state=await r.json();render();return state;}).catch(e=>{ $('#auth-error').textContent=e.message;return state;});
  function closeAccountMenu(focus=false){menu.hidden=true;$('#account-trigger')?.setAttribute('aria-expanded','false');if(focus)$('#account-trigger')?.focus();}
  function openAccountMenu(){
    const trigger=$('#account-trigger'),rect=trigger.getBoundingClientRect();menu.hidden=false;
    const width=menu.getBoundingClientRect().width;menu.style.left=Math.max(10,Math.min(rect.right-width,innerWidth-width-10))+'px';menu.style.top=(rect.bottom+8)+'px';trigger.setAttribute('aria-expanded','true');
  }
  $('#account-trigger')?.addEventListener('click',()=>{if(!state.user){$('#account-dialog').showModal();return;}if(menu.hidden)openAccountMenu();else closeAccountMenu();});
  $('#account-trigger')?.addEventListener('keydown',event=>{if(state.user&&event.key==='ArrowDown'){event.preventDefault();openAccountMenu();menu.querySelector('a,button').focus();}});
  menu.addEventListener('keydown',event=>{const items=[...menu.querySelectorAll('a,button')];if(event.key==='Escape'){event.preventDefault();closeAccountMenu(true);}if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){event.preventDefault();let index=items.indexOf(document.activeElement);index=event.key==='Home'?0:event.key==='End'?items.length-1:(index+(event.key==='ArrowDown'?1:-1)+items.length)%items.length;items[index].focus();}});
  document.addEventListener('pointerdown',event=>{if(!menu.contains(event.target)&&!$('#account-trigger')?.contains(event.target))closeAccountMenu();});
  document.addEventListener('keydown',event=>{if(event.key==='Escape'&&!menu.hidden)closeAccountMenu(true);});
  window.addEventListener('resize',()=>closeAccountMenu());
  $('#account-menu-preferences').addEventListener('click',()=>{closeAccountMenu();$('#preferences-open').click();});
  $('#account-menu-signout').addEventListener('click',async()=>{const button=$('#account-menu-signout');button.disabled=true;$('#account-menu-status').textContent='';try{await api('/api/auth/signout',{method:'POST'});closeAccountMenu();}catch(error){$('#account-menu-status').textContent=error.message;}finally{button.disabled=false;}});
  document.querySelectorAll('[data-close]').forEach(button=>button.addEventListener('click',()=>document.getElementById(button.dataset.close).close()));
  for(const action of ['signin','signup'])$('#'+action+'-tab').addEventListener('click',()=>{
    mode=action;$('#auth-submit').textContent=action==='signup'?'Create account':'Sign in';
    $('#auth-password').autocomplete=action==='signup'?'new-password':'current-password';
    $('#signin-tab').setAttribute('aria-pressed',String(action==='signin'));$('#signup-tab').setAttribute('aria-pressed',String(action==='signup'));
  });
  $('#auth-form').addEventListener('submit',async event=>{
    event.preventDefault();$('#auth-submit').disabled=true;$('#auth-error').textContent='';
    try{await api('/api/auth/'+mode,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:$('#auth-email').value,password:$('#auth-password').value})});$('#auth-password').value='';$('#account-dialog').close();}
    catch(e){$('#auth-error').textContent=e.message;}finally{$('#auth-submit').disabled=false;}
  });
  $('#signout').addEventListener('click',async()=>{try{await api('/api/auth/signout',{method:'POST'});$('#account-dialog').close();}catch(e){$('#auth-error').textContent=e.message;}});
  $('#preferences-open').addEventListener('click',()=>{const values=preferences();for(const [k,v] of Object.entries(values))$('#preferences-form').elements.namedItem(k).value=v;$('#account-dialog').close();$('#preferences-dialog').showModal();});
  $('#preferences-form').addEventListener('submit',async event=>{
    event.preventDefault();const values=Object.fromEntries(new FormData(event.target));for(const k of ['radius','page_size'])values[k]=Number(values[k]);
    if(values.sort==='nearest'&&!values.zip){$('#preferences-status').textContent='Set a default ZIP for Nearest sorting.';return;}
    try{if(state.user){await api('/api/preferences',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});state.preferences=values;}else sessionStorage.setItem('slw.preferences',JSON.stringify(values));$('#preferences-status').textContent=state.user?'Defaults saved to your account.':'Defaults saved for this browser session.';}
    catch(e){$('#preferences-status').textContent=e.message;}
  });
  $('#use-defaults').addEventListener('click',()=>{$('#preferences-dialog').close();window.dispatchEvent(new CustomEvent('applydefaults',{detail:preferences()}));if(location.pathname!=='/'){const values=preferences();location.href='/?'+new URLSearchParams({inventory:'current',zip:values.zip||'',radius:String(values.radius),sort:values.sort,page_size:String(values.page_size),view:values.view});}});
  function createAccount(){document.querySelector('#save-dialog')?.close();$('#signup-tab').click();if(!$('#account-dialog').open)$('#account-dialog').showModal();$('#auth-email').focus();}
  function guestNotice(){if(state.user)return;let notice=document.querySelector('#guest-save-notice');if(!notice){notice=document.createElement('aside');notice.id='guest-save-notice';notice.className='guest-save-notice';notice.setAttribute('role','status');const text=document.createElement('span');text.textContent='Saved for this browser session only. Create an account before closing your browser to keep your watchlist and saved searches and receive alerts.';const signup=document.createElement('button');signup.type='button';signup.className='primary';signup.textContent='Create account & keep these';signup.addEventListener('click',createAccount);const signin=document.createElement('button');signin.className='text-button';signin.textContent='Sign in';signin.addEventListener('click',()=>{$('#signin-tab').click();if(!$('#account-dialog').open)$('#account-dialog').showModal();});notice.append(text,signup,signin);document.querySelector('main')?.prepend(notice);}notice.hidden=false;}
  return {api,ready,preferences,lastView,rememberView,lastSearch,rememberLastSearch,guestNotice,createAccount,user:()=>state.user};
})();
