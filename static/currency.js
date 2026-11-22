/* Display-only currency conversion; source amounts and matching remain unchanged. */
window.Currency=(()=>{
 const select=document.querySelector('#display-currency'),status=document.querySelector('#currency-status');
 let table={rates:{USD:1},dates:{}},selected='USD',owner='guest',generation=0;
 try{selected=localStorage.getItem('slw.currency.guest')||'USD';}catch{}
 function native(value,code,digits=0){try{const country={CAD:'CA',MXN:'MX',AUD:'AU',NZD:'NZ',BRL:'BR',COP:'CO'}[code];return new Intl.NumberFormat('en-US',{style:'currency',currency:code,currencyDisplay:'narrowSymbol',maximumFractionDigits:digits}).formatToParts(value).map(part=>part.type==='currency'&&country&&part.value.includes('$')?country+'$':part.value).join('');}catch{return String(value)+' '+code;}}
 function format(value,source,digits=0){
  if(!/^[A-Z]{3}$/.test(source||''))return Number(value).toLocaleString()+' (currency unknown)';
  if(source===selected)return native(value,source,digits);
  const from=table.rates[source],to=table.rates[selected];
  if(!(from>0&&to>0))return 'Conversion unavailable';
  return native(Number(value)*to/from,selected,digits);
 }
 function announce(){document.querySelector('#selected-currency-code').textContent=selected;status.textContent='Display currency '+selected;select.title='Display currency: '+selected;select.closest('.currency-picker').title='Display currency: '+selected;window.dispatchEvent(new CustomEvent('currencychange'));}
 async function load(){const token=++generation;try{const data=await Site.api('/api/currencies');if(token!==generation)return;table=data;owner=Site.user()?._id||'guest';let local;try{local=localStorage.getItem('slw.currency.'+owner);}catch{}selected=Site.user()?data.selected:local||'USD';select.replaceChildren();for(const item of data.currencies)select.add(new Option(item.code+' — '+item.name,item.code));if(!data.currencies.some(item=>item.code===selected))selected='USD';select.value=selected;announce();}catch{status.textContent='Rates unavailable';}}
 select.addEventListener('change',async()=>{const next=select.value,previous=selected;select.disabled=true;try{if(Site.user())await Site.api('/api/preferences/currency',{method:'PUT',headers:{'Content-Type':'application/json'},body:JSON.stringify({currency:next})});selected=next;try{localStorage.setItem('slw.currency.'+owner,next);}catch{}announce();}catch(e){select.value=previous;status.textContent=e.message;}finally{select.disabled=false;}});
 Site.ready.then(load);window.addEventListener('accountchange',load);window.addEventListener('storage',e=>{if(e.key==='slw.currency.'+owner&&[...select.options].some(o=>o.value===e.newValue)){selected=e.newValue;select.value=selected;announce();}});
 return {format,selected:()=>selected};
})();
