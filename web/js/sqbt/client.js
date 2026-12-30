// Calculations stay off the interface thread and receive only the current part selection.
window.studioCard=(()=>{
 let worker,sequence=0,idle;
 const pending=new Map();
 function stop(){
   worker?.terminate();worker=null;
   for(const job of pending.values()){clearTimeout(job.timer);job.resolve({ok:false,error:"Card unavailable. Try the edit again."})}
   pending.clear();
 }
 function start(){
   worker=new Worker("/js/sqbt/worker.js");
   worker.onerror=stop;
   worker.onmessage=({data:{id,card}})=>{
     const job=pending.get(id);
     if(!job)return;
     clearTimeout(job.timer);pending.delete(id);job.resolve(card);
     if(!pending.size)idle=setTimeout(stop,120000);
   };
 }
 return async body=>{
   const input=await window.StudioAPI.api("/api/bl4/card-input",{body});
   if(!input.ok)return input;
   clearTimeout(idle);
   if(!worker)start();
   const id=++sequence;
   return new Promise(resolve=>{
     pending.set(id,{resolve,timer:setTimeout(stop,15000)});
     worker.postMessage({id,input});
   });
 };
})();