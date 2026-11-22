/* Foreground interaction only; no keystrokes, coordinates, URLs or search text. */
(()=>{
 let interacted=performance.now(),tick=performance.now(),pending=0,busy=false,uid=null,lastSend=0;
 const touch=()=>{interacted=performance.now();};
 for(const event of ['pointerdown','keydown','scroll','touchstart'])window.addEventListener(event,touch,{passive:true,capture:true});
 function sample(){const time=performance.now(),elapsed=Math.min(30,Math.max(0,(time-tick)/1000));if(!document.hidden&&document.hasFocus()&&time-interacted<120000)pending=Math.min(45,pending+elapsed);tick=time;}
 async function send(force=false){sample();const user=window.Site?.user();if(!user||busy||(!force&&(!pending||performance.now()-lastSend<28000)))return;busy=true;const seconds=pending;pending=0;lastSend=performance.now();try{await Site.api('/api/activity/heartbeat',{method:'POST',keepalive:force,headers:{'Content-Type':'application/json'},body:JSON.stringify({active_seconds:seconds})});}catch{}finally{busy=false;}}
 function account(){const next=Site.user()?._id||null;if(next!==uid){uid=next;pending=0;tick=interacted=performance.now();lastSend=0;if(uid)send(true);}}
 Site.ready.then(account);window.addEventListener('accountchange',account);setInterval(()=>send(),15000);window.addEventListener('pagehide',()=>send(true));document.addEventListener('visibilitychange',()=>{if(document.hidden)send(true);else{tick=interacted=performance.now();send(true);}});
})();
