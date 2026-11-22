/* Anonymous timings only: route templates and durations, never URL queries/data. */
(()=>{
 const pageRoute=document.currentScript?.dataset.route||'unmatched';let pending=[],flushing=false;
 function measure(kind,route,ms,status=200,method='GET'){
  if((route==='/api/performance/browser'||route==='/api/activity/heartbeat'||route.startsWith('/api/admin/performance'))||!Number.isFinite(ms)||ms<0||ms>300000)return;
  if(pending.length<200)pending.push({kind,route,method,ms:Math.round(ms),status});
 }
 async function flush(){if(flushing||!pending.length||!window.Site)return;flushing=true;const batch=pending.splice(0,20);try{await Site.api('/api/performance/browser',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({samples:batch}),keepalive:true});}catch{/* Metrics are best effort and must never block the app. */}finally{flushing=false;}}
 window.PerformanceMonitor={measure};window.addEventListener('accountchange',()=>{pending=[];});
 window.addEventListener('load',()=>{setTimeout(()=>{const navigation=performance.getEntriesByType('navigation')[0];if(navigation)measure('browser_page',pageRoute,navigation.loadEventEnd||performance.now(),200,'PAGE');flush();},0);},{once:true});
 window.addEventListener('pagehide',flush);document.addEventListener('visibilitychange',()=>{if(document.hidden)flush();});setInterval(flush,10000);
})();
