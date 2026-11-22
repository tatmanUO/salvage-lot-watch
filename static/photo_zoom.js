/* Shared click-centered 200%, 300%, 400%, original-size photo zoom. */
window.PhotoZoom=(()=>{
 const states=new WeakMap();
 function reset(img){states.set(img,{step:0,scale:1,x:0,y:0});img.style.transform='';img.style.transformOrigin='0 0';img.style.cursor='zoom-in';img.title='Click to zoom to 200%';}
 function attach(img){
  if(states.has(img))return;
  reset(img);img.draggable=false;
  img.addEventListener('click',event=>{
   if(!img.naturalWidth)return;
   const previous=states.get(img),step=(previous.step+1)%4;
   if(!step){reset(img);return;}
   const scale=[1,2,3,4][step],rect=img.getBoundingClientRect();
   const localX=(event.clientX-rect.left)/previous.scale,localY=(event.clientY-rect.top)/previous.scale;
   const x=previous.x+(previous.scale-scale)*localX,y=previous.y+(previous.scale-scale)*localY;
   states.set(img,{step,scale,x,y});img.style.transform=`translate(${x}px, ${y}px) scale(${scale})`;
   img.style.cursor=step===3?'zoom-out':'zoom-in';img.title=step===3?'Click to restore original size':`Click to zoom to ${[1,2,3,4][step+1]*100}%`;
  });
 }
 return {attach,reset};
})();

/* Warm only an opened gallery, after its visible image has loaded. */
window.PhotoPreload={create(){
 let signature='',generation=0,queue=[],active=new Set(),seen=new Set();
 function clear(){generation++;signature='';queue=[];seen.clear();for(const image of active){image.onload=image.onerror=null;}active.clear();}
 function start(photos,position=0){
  const identity=photos.map(photo=>photo.high||photo.standard||photo.thumbnail||'').join('|');if(signature===identity)return;
  clear();signature=identity;const token=generation;
  queue=photos.filter((_,index)=>index!==position).map(photo=>[...new Set([photo.high,photo.standard,photo.thumbnail].filter(Boolean))]);
  function pump(){
   if(token!==generation)return;
   while(active.size<3&&queue.length){
    const sources=queue.shift();let url=sources.shift();while(url&&seen.has(url))url=sources.shift();if(!url)continue;
    const image=new Image();image.decoding='async';image.fetchPriority='low';active.add(image);seen.add(url);
    const finish=()=>{active.delete(image);image.onload=image.onerror=null;if(token===generation)pump();};
    image.onload=finish;image.onerror=()=>{if(token===generation&&sources.length)queue.unshift(sources);finish();};image.src=url;
   }
  }
  pump();
 }
 return {start,clear};
}};
