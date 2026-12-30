// Studio weapon fitting. Treat the edited part as a constraint, not a suggestion.
// A plan is local to one serial section. Manual mode never calls this function.
window.planWeaponFit=function(index,source,selected=-1,added=false){

 const {order,parts,rules}=index;
 const changes=[],warnings=new Set(),multi=new Set(["body_acc","scope_acc","barrel_acc"]);
 const pretty=s=>s.replace(/^(part_|comp_)/,"").replaceAll("_"," ").replace(/\bacc\b/g,"accessory").replace(/\b\w/g,c=>c.toUpperCase());
 const label=p=>pretty(p.k);
 const slot=s=>s==="inv_comp"?"Rarity":pretty(s);
 const set=source.map((token,i)=>({token,p:parts[token],pinned:i===selected}));
 const keep=()=>({tokens:source.slice(),changes:[],warnings:[...warnings]});
 if(!set.length)return keep();
 if(set.length>96||set.some(n=>!n.p)){
   warnings.add("Custom, grouped or extended section. Kept the manual layout.");
   return keep();
 }
 const rank=p=>order.includes(p.s)?order.indexOf(p.s):order.length;
 const tagged=(p,tags)=>(p.add||[]).some(t=>tags.includes(t));
 const all=Object.entries(parts).filter(([,p])=>p.st==="Active").map(([token,p])=>({token,p}));
 const bySlot=s=>set.filter(n=>n.p.s===s);
 const layout=()=>rules[bySlot("inv_comp")[0]?.p.k]||{};
 const allowed=(p,rule)=>!rule?.parts?.length||rule.parts.includes(p.k);
 const hasProvider=p=>!p.dep?.length||set.some(n=>tagged(n.p,p.dep));
 const pin=set[selected];
 // An assisted Add to a single slot behaves like a replacement. Existing stacks are preserved.
 if(added&&pin&&!multi.has(pin.p.s)){
   const old=bySlot(pin.p.s).filter(n=>n!==pin);
   if(old.length===1){
     set.splice(set.indexOf(old[0]),1);
     changes.push("Replaced "+label(old[0].p)+" with "+label(pin.p));
   }
 }
 function install(candidate,why,replace=null){
   if(!candidate||set.length>=96)return false;
   if(!multi.has(candidate.p.s)){
     const occupants=bySlot(candidate.p.s);
     if(occupants.length>1)return false;
     replace=occupants[0];
   }
   if(replace?.pinned||replace?.token===candidate.token)return false;
   const n={...candidate,pinned:true};
   if(replace){
     set[set.indexOf(replace)]=n;
     changes.push(label(replace.p)+" → "+label(n.p)+" · "+why);
   }else{
     set.push(n);
     changes.push("Added "+label(n.p)+" · "+why);
   }
   return true;
 }
 function repair(n){
   const dep=n.p.dep||[];
   if(!dep.length)return;
   // Prefer a specific match to a generic unique tag for a newly selected barrel.
   const preferred=dep.find(t=>t.startsWith("uni_"));
   const exact=preferred&&n===pin&&all.some(x=>tagged(x.p,[preferred]));
   const need=exact?[preferred]:dep;
   if(set.some(x=>tagged(x.p,need)))return;
   const choices=all.filter(x=>x.p!==n.p&&tagged(x.p,need)&&!set.some(a=>a.token===x.token));
   const score=x=>{
     const p=x.p;
     const specific=(p.add||[]).some(t=>t!=="unique"&&need.includes(t));
     return (specific?100:0)+(hasProvider(p)?16:0)+(allowed(p,layout()[p.s])?8:0)+
       (bySlot(p.s).length?0:4)-(p.excl||[]).filter(t=>set.some(a=>tagged(a.p,[t]))).length;
   };
   choices.sort((a,b)=>score(b)-score(a));
   for(const x of choices){
     if(x.p.s==="inv_comp"&&need.length===1&&need[0]==="unique"&&choices.length>1)break;
     if(install(x,"supports "+label(n.p)))return;
   }
 }
 if(pin)repair(pin);
 for(const n of [...set])if(set.includes(n)&&!hasProvider(n.p))repair(n);
 // Apply the composition's slot requirements. Never fabricate duplicate parts to meet a minimum.
 const spec=layout();
 const slotNames=[...new Set([...order,...Object.keys(spec)])];
 for(const s of slotNames){
   const rule=spec[s]||{};
   const minimum=Math.max(rule.min||0,["body","barrel","magazine"].includes(s)?1:0);
   const candidates=()=>all.filter(n=>n.p.s===s&&allowed(n.p,rule)&&hasProvider(n.p)&&
     !set.some(x=>x.token===n.token)&&!(n.p.excl||[]).some(t=>set.some(x=>rank(x.p)<=rank(n.p)&&tagged(x.p,[t]))));
   const occupants=bySlot(s);
   for(const old of occupants){
     if(old.pinned||(allowed(old.p,rule)&&hasProvider(old.p))||(!multi.has(s)&&occupants.length>1))continue;
     install(candidates()[0],"matched "+slot(s),old);
   }
   for(let count=bySlot(s).length;count<minimum;count++){
     let best=candidates()[0];
     // A minimum accessory count can require a host that is currently absent.
     if(!best){
       const dependents=all.filter(n=>n.p.s===s&&allowed(n.p,rule)&&n.p.dep?.length&&!set.some(x=>x.token===n.token));
       for(const n of dependents){
         const host=all.find(x=>x.p.s!==s&&x.p.s!=="inv_comp"&&
           !bySlot(x.p.s).length&&tagged(x.p,n.p.dep)&&allowed(x.p,spec[x.p.s])&&
           hasProvider(x.p)&&!(n.p.excl||[]).some(t=>tagged(x.p,[t])));
         if(!host)continue;
         if(install(host,"supports "+slot(s)))best=candidates()[0];
         if(best)break;
       }
     }
     if(!install(best,"required "+slot(s)))break;
   }
   const final=bySlot(s);
   if(final.length<minimum)warnings.add(slot(s)+" · "+final.length+" of "+minimum+" required. No distinct match left.");
   if(final.length>(rule.max??(multi.has(s)?Infinity:1)))warnings.add("Extra "+slot(s)+" parts retained.");
   if(final.some(x=>!allowed(x.p,rule)))warnings.add("Check "+slot(s)+" against this rarity.");
 }
 for(const n of set)if(!hasProvider(n.p))warnings.add("Missing support for "+label(n.p));
 // Stable topological sort with slot order as tie-breaker. A component that excludes a
 // tag must come before its producer. Do not guess when constraints form a cycle.
 const edges=new Map(set.map(n=>[n,new Set()]));
 for(const n of set){
   const provider=set.find(x=>x!==n&&tagged(x.p,n.p.dep||[]));
   if(provider)edges.get(n).add(provider);
   for(const x of set)if(x!==n&&tagged(x.p,n.p.excl||[]))edges.get(x).add(n);
 }
 const ordered=[];
 while(edges.size){
   const ready=[...edges.keys()].filter(n=>!edges.get(n).size).sort((a,b)=>rank(a.p)-rank(b.p));
   if(!ready.length){warnings.add("Conflicting order rules. Kept the manual layout.");return keep()}
   const next=ready[0];ordered.push(next.token);edges.delete(next);
   for(const deps of edges.values())deps.delete(next);
 }
 if(ordered.some((v,i)=>v!==set[i].token))changes.push("Ordered parts by slot and dependency");
 return {tokens:ordered,changes,warnings:[...warnings]};
};
