const $=s=>document.querySelector(s);let current;
function el(tag,text){const node=document.createElement(tag);node.textContent=text;return node;}
function message(error){$('#settings-message').textContent=error.message||error;}
const providerForm=$('#push-provider-form');
function showProviderFields(){
 const ntfy=providerForm.elements.provider.value==='ntfy';
 $('#pushover-fields').hidden=ntfy;
 const activeNtfy=current?.push_enabled&&current.push_provider==='ntfy'&&ntfy;
 $('#ntfy-privacy').hidden=!ntfy;
 $('#push-setup').hidden=!activeNtfy;
}
function renderNotifications(value){
 current=value;
 $('#in-app-enabled').checked=value.in_app;
 $('#push-enabled').checked=value.push_enabled;
 providerForm.elements.provider.value=value.push_provider;
 $('#pushover-key-status').textContent=(value.pushover_user_saved?'User key saved. ':'')+(value.pushover_token_saved?'Application token saved. ':'')+
   'Leave saved keys blank to keep them.';
 $('#test-push').hidden=!value.push_enabled;
 $('#ntfy-topic').value=value.topic||'';
 showProviderFields();
}
providerForm.elements.provider.addEventListener('change',showProviderFields);
providerForm.addEventListener('submit',async event=>{
 event.preventDefault();
 const {provider,user,token}=Object.fromEntries(new FormData(providerForm));
 const button=providerForm.querySelector('button');
 button.disabled=true;
 try{
   const payload=provider==='pushover'?{provider,user:user.trim(),token:token.trim()}:{provider};
   const data=await Site.api('/api/settings/notifications/provider',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
   renderNotifications(data.notifications);
   $('#push-status').textContent='Phone push enabled with '+providerForm.elements.provider.selectedOptions[0].textContent+'.';
 }catch(error){$('#push-status').textContent=error.message;}
 finally{button.disabled=false;}
});
async function update(values){const data=await Site.api('/api/settings/notifications',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(values)});renderNotifications(data.notifications);}
async function load(){try{const data=await Site.api('/api/settings');const prefs={...Site.preferences(),...data.preferences};if(prefs.sort==='lot')prefs.sort='year_desc';for(const [key,value] of Object.entries(prefs))$('#account-preferences').elements[key].value=value;renderNotifications(data.notifications);const container=$('#watch-settings');container.replaceChildren();
 for(const search of data.searches){const row=el('article','');row.className='watch-row';const name=el('strong',search.name);const enabled=el('input','');enabled.type='checkbox';enabled.checked=search.alerts.enabled;enabled.setAttribute('aria-label',`In-app watch for ${search.name}`);const enabledLabel=el('label','');enabledLabel.className='check-label';enabledLabel.append(enabled,el('span','Watch enabled'));const push=el('input','');push.type='checkbox';push.checked=search.alerts.push;push.setAttribute('aria-label',`Push for ${search.name}`);const pushLabel=el('label','');pushLabel.className='check-label';pushLabel.append(push,el('span','Push too'));const save=el('button','Save alerts');save.className='secondary';const open=el('a','Edit search');open.href='/?edit_search='+encodeURIComponent(search.id);open.className='text-button';save.addEventListener('click',async()=>{save.disabled=true;message('Capturing current matches as the baseline…');try{await Site.api(`/api/saved-searches/${search.id}/alerts`,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify({enabled:enabled.checked,push:push.checked})});message('Alert settings saved. Current matches are the baseline.');}catch(e){message(e);}finally{save.disabled=false;}});row.append(name,enabledLabel,pushLabel,save,open);container.append(row);}
 if(!data.searches.length)container.textContent='Save a search from inventory to create an alert watch.';
 }catch(e){message(e);}}
$('#account-preferences').addEventListener('submit',async event=>{event.preventDefault();const prefs=Object.fromEntries(new FormData(event.target));for(const key of ['radius','page_size'])prefs[key]=Number(prefs[key]);try{await Site.api('/api/preferences',{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(prefs)});message('Search defaults saved to your account.');}catch(e){message(e);}});
$('#in-app-enabled').addEventListener('change',async()=>{try{await update({in_app:$('#in-app-enabled').checked});}catch(e){message(e);$('#in-app-enabled').checked=current.in_app;}});
$('#push-enabled').addEventListener('change',async()=>{try{await update({push_enabled:$('#push-enabled').checked});$('#push-status').textContent=current.push_enabled?'Phone push enabled. Use Send test push to check delivery.':'Push disabled.';}catch(e){message(e);$('#push-enabled').checked=current.push_enabled;}});
$('#copy-topic').addEventListener('click',async()=>{try{await navigator.clipboard.writeText($('#ntfy-topic').value);$('#push-status').textContent='Topic copied.';}catch{$('#ntfy-topic').focus();$('#ntfy-topic').select();$('#push-status').textContent='Select and copy the topic above.';}});
$('#rotate-topic').addEventListener('click',async()=>{try{const data=await Site.api('/api/settings/notifications/rotate',{method:'POST'});renderNotifications(data.notifications);$('#push-status').textContent='Topic rotated. Subscribe to this new topic and remove the old subscription in ntfy.';}catch(e){message(e);}});
$('#disable-push').addEventListener('click',async()=>{try{await update({push_enabled:false});$('#push-status').textContent='Push disabled. In-app alert preferences are unchanged.';}catch(e){message(e);}});
$('#test-push').addEventListener('click',async()=>{$('#test-push').disabled=true;try{const data=await Site.api('/api/settings/notifications/test',{method:'POST'});$('#push-status').textContent='Test push queued for the notification worker.';for(let i=0;i<15;i++){await new Promise(resolve=>setTimeout(resolve,1500));const job=await Site.api('/api/settings/notifications/delivery/'+data.queued);if(job.status==='sent'){$('#push-status').textContent='The provider accepted the test push. Check your phone.';break;}if(['failed','cancelled'].includes(job.status)){$('#push-status').textContent='Push delivery '+job.status+'. Your in-app alerts remain available.';break;}}}catch(e){$('#push-status').textContent=e.message;}finally{$('#test-push').disabled=false;}});
Site.ready.then(load);

$('#change-password-form').addEventListener('submit',async event=>{
 event.preventDefault();const form=event.target,button=form.querySelector('button'),status=$('#password-status');
 if($('#new-password').value!==$('#confirm-password').value){status.textContent='New passwords do not match.';return;}
 button.disabled=true;status.textContent='Changing password…';
 try{await Site.api('/api/account/password',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({current_password:$('#current-password').value,new_password:$('#new-password').value})});form.reset();status.textContent='Password changed. Your other sessions have been signed out.';}
 catch(e){status.textContent=e.message;}finally{button.disabled=false;}
});
