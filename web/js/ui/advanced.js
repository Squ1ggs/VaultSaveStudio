(()=>{
"use strict";
const node=(tag,text="",css="")=>{const x=document.createElement(tag);x.textContent=text;x.className=css;return x};
const button=(name,fn,css="ghost")=>Object.assign(node("button",name,"btn "+css),{type:"button",onclick:fn});
const input=(type,label)=>{const x=node("input","","input");x.type=type;x.setAttribute("aria-label",label);return x};
const select=label=>{const x=node("select","","input");x.setAttribute("aria-label",label);return x};
window.studioParts4=({model,fieldHost,guidedHost:host,form,fields})=>{
 const g=model.guided,opts=model.fields[0].options,lookup=new Map(opts.map(o=>[o.value,o]));
 const meta=t=>lookup.get(t)||lookup.get(t.replace("{"+g.family+":","{"));
 const level=input("number","Item level"),slot=select("Part slot"),part=select("Choose a part"),section=select("Part section");
 const query=input("search","Find part or stat"), detail=node("div","","vss-effects"),list=node("div","","vss-installed"),notice=node("p","","muted tiny");
 const controls=node("div","","vss-flex"),tools=node("div","","vss-flex"),raw=fields[0].input;
 const observed=input("checkbox","Library matches only"),flag=node("label","Library matches only");
 flag.prepend(observed);observed.checked=opts.some(o=>o.seen);
 level.min=1;level.max=Math.max(g.cap,g.level);level.required=true;level.style.maxWidth="95px";
 query.placeholder="Damage, reload, part name or ID";
 let groups,active=null,manual=false;
 const effects=o=>(o?.effects||[]).filter(([,op,v])=>v!==0 && !(op==="mul" && v===1)).sort((a,b)=>Number(/damage|reload|accuracy|fire_rate|critical|capacity/i.test(b[0]))-Number(/damage|reload|accuracy|fire_rate|critical|capacity/i.test(a[0]))).map(([k,op,v])=>k.replaceAll("_"," ")+" "+({mul:"×",add:"+"}[op]||op+" ")+Number(v.toPrecision(5)));
 const dialog=form.closest("dialog"),panel=dialog.querySelector(".gear-preview");
 dialog.classList.add("has-gear-preview");panel.classList.remove("hidden");
 const card=panel.querySelector("#bl1GearPreviewCard"),status=panel.querySelector("[role=status]");
 card.className="";card.replaceChildren();
 panel.querySelector("h3").textContent="Live weapon card";
 const assisted=!!model.fit;
 const toolbar=node("div","","fit-toolbar"),switcher=node("div","","fit-switch");
 const explanation=node("p","","fit-caption"),report=node("details","","fit-report");
 const stack=[];
 let auto=false;
 dialog.classList.add("studio-four");
 dialog.addEventListener("close",()=>dialog.classList.remove("studio-four"),{once:true});
 const manualBtn=button("Manual",()=>setMode(false)),assistBtn=button("Auto-fit",()=>setMode(true));
 const matchBtn=button("Fit section",()=>{
   const s=+section.value;
   const plan=window.planWeaponFit(model.fit,groups[s]);
   if(groups[s].join()!==plan.tokens.join()){remember();groups[s]=plan.tokens}
   clear();summarize(plan);update();
 });
 const undo=button("Undo part edit",()=>{
   if(!stack.length)return;
   groups=stack.pop();undo.disabled=!stack.length;
   clear();report.hidden=true;update()
 });
 function remember(){stack.push(groups.map(a=>a.slice()));if(stack.length>30)stack.shift();undo.disabled=false}
 function setMode(enable){
   auto=enable && assisted;
   manualBtn.setAttribute("aria-pressed",String(!auto));
   assistBtn.setAttribute("aria-pressed",String(auto));
   matchBtn.hidden=!auto;
   report.hidden=true;
   explanation.textContent=auto?"Add or replace to match required parts and order. Occupied slots can change. Fit section checks the current build.":"Keep hybrids and stacked parts. Use the arrows to set the order.";
   refreshCard();
 }
 function summarize(plan,trial=false){
   if(!plan){report.hidden=true;return}
   report.hidden=false;
   const title=(trial?"Preview":"Auto-fit")+" · "+plan.changes.length+(plan.changes.length===1?" change":" changes")+(plan.warnings.length?" · "+plan.warnings.length+" to check":"");
   report.replaceChildren(node("summary",title));
   for(const text of plan.warnings)report.append(node("p",text,"fit-warning"));
   for(const text of plan.changes)report.append(node("p",text));
   if(!plan.changes.length&&!plan.warnings.length)report.append(node("p","No missing dependencies found."));
   report.open=!!plan.warnings.length;
 }
 switcher.append(manualBtn,assistBtn);toolbar.append(switcher,matchBtn,undo);
 const request=edit=>window.studioCard({code:model.code,edit});
 const original=request().catch(()=>null);
 let seq=0,timer;
 function refreshCard(){
   const ticket=++seq;
   clearTimeout(timer);
   status.textContent="Calculating…";
   card.replaceChildren();
   timer=setTimeout(async()=>{
     try{
       const trial=!manual && active && part.value && groups[active[0]][active[1]]!==part.value;
       const draft=groups.map(a=>a.slice());
       if(trial){
         draft[active[0]][active[1]]=part.value;
         if(auto){
           const plan=window.planWeaponFit(model.fit,draft[active[0]],active[1]);
           draft[active[0]]=plan.tokens;
           summarize(plan,true);
         }
       }else if(active)report.hidden=true;
       const edit=manual?{values:[raw.value]}:{guided:{level:Number(level.value),parts:draft}};
       const [base,result]=await Promise.all([original,request(edit)]);
       if(ticket!==seq||!dialog.open)return;
       if(!result.ok)throw Error(result.error);
       const rows=result.stats||[],prior=new Map(base?.stats||[]);
       const table=node("dl","","gear-preview-stats");
       status.textContent=trial?"Preview only · Choose Replace part to keep this swap":"Estimated stats before skills and buffs";
       card.append(node("strong",result.name||"Custom item","gear-preview-name"),table);
       for(const [key,value] of rows){
         const line=node("div","","gear-preview-stat"),v=node("dd"),old=prior.get(key);
         if(old && old!==value)v.append(node("s",old,"muted tiny"));
         v.append(node("strong",value,old!==value?"gear-preview-delta":""));
         line.append(node("dt",key),v);table.append(line);
       }
       if(!rows.some(([k])=>k==="Damage"))card.append(node("p","No direct weapon damage available for this build.","muted tiny"));
       if(result.issues.length){
         card.append(node("h4","Compatibility checks"));
         for(const i of result.issues)card.append(node("p",i.severity+" · "+i.text,"tiny fit-warning"));
       }
       card.append(node("p","Estimated with Squ1ggs Boosting Tools. Strikethrough shows original values. Custom rolls may differ in game.","muted tiny"));
     }catch(e){if(ticket===seq)status.textContent=e.message}
   },130);
 }
 dialog.addEventListener("close",()=>{seq++;clearTimeout(timer)},{once:true});
 level.addEventListener("input",refreshCard);
 raw.oninput=refreshCard;
 const update=()=>{refreshCard();form.dispatchEvent(new Event("input"))};
 const mode=button("Advanced · Edit code",()=>{
   if(!manual){raw.value=decoded();manual=true}else{
    if(raw.value!==decoded() && !confirm("Discard manual code changes and return to the part selections?"))return;
    manual=false;
   }
   showMode();update();
 });
 function showMode(){
   fieldHost.classList.toggle("hidden",!manual);
   if(manual)report.hidden=true;
   host.hidden=manual;host.classList.toggle("hidden",manual);
   level.disabled=manual;
   mode.textContent=manual?"Back to part selections":"Advanced · Edit code";
 }
 function decoded(){
   let i=0;
   const text=model.fields[0].value.replace(/^(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*,\s*)\d+/,(_,s)=>s+level.value);
   if(!text.includes("{"))return text.replace(/\|\s*$/,()=>groups[0].join(" ")+" |");
   return text.replace(/\{[^}]*\}(?:\s+\{[^}]*\})*/g,()=>groups[i++].join(" "));
 }
 function preview(){
   if(active)refreshCard();
   const o=meta(part.value);detail.replaceChildren();
   if(!o){detail.textContent="No matches. Change the slot or search, or clear Library matches only.";add.disabled=true;return}
   detail.append(node("strong",o.label+" "+o.value),node("div",o.path,"tiny muted"));
   const stats=effects(o);
   if(active){
    const old=meta(groups[active[0]][active[1]]);
    detail.append(node("div","Current · "+(effects(old).join(" · ")||"No stat data"),"tiny muted"));
   }
   detail.append(node("div",stats.length?stats.join("  ·  "):"No local stat modifiers recorded.","tiny"));
   const a=groups[+section.value], count=a.filter(t=>meta(t)?.slot===o.slot).length;
   const notes=[];
   if(!o.seen)notes.push("Unverified for this family");
   if(!active && a.includes(o.value))notes.push("Duplicate part");
   if(!active && o.limit && count>=o.limit)notes.push("Exceeds the observed slot count");
   if(o.rank==null)notes.push("No ordering data. Adds at the end");
   if(active && meta(a[active[1]])?.slot!==o.slot)notes.push("Different slot type");
   if(auto&&!active&&groups[+section.value].some(t=>model.fit.parts[t]?.s===model.fit.parts[part.value]?.s)&&
      !["body_acc","barrel_acc","scope_acc"].includes(model.fit.parts[part.value]?.s)){
      notice.textContent="Auto-fit may replace the occupied slot. Choose Manual to stack parts.";
   }else notice.textContent=notes.length?"Check compatibility · "+notes.join(" · "):"Order follows family examples. Use Save as new item to keep the original.";
   add.disabled=false;
 }
 function filter(){
   const terms=query.value.trim().toLowerCase().split(/\s+/);
   const matches=opts.filter(o=>(!observed.checked||o.seen)&&(!slot.value||slot.value===o.slot)&&(!query.value||terms.every(t=>[o.label,o.path,o.value,...effects(o)].join(" ").toLowerCase().includes(t))));
   part.replaceChildren(...matches.map(o=>new Option(o.label+" "+o.value,o.value)));preview()
 }
 function draw(){
   list.replaceChildren();
   groups.forEach((a,s)=>{
    if(groups.length>1)list.append(node("h4","Section "+(s+1)));
    a.forEach((t,i)=>{
     const row=node("div","","vss-piece"+(active?.[0]===s&&active[1]===i?" selected":"")),o=meta(t);
     const info=node("div");info.append(node("strong",(i+1)+". "+(o?.label||"Grouped or unknown part")+" "+t),node("div",effects(o).join(" · "),"tiny muted"));
     const packed=t.match(/^\{(\d+):\[([\d ]+)\]\}$/);
     if(packed){
       const family=packed[1],ids=packed[2].trim().split(/\s+/);
       ids.forEach((id,n)=>{
         const pick=select("Grouped part "+(n+1));
         const choices=opts.filter(x=>x.value.startsWith("{"+family+":") || (Number(family)===g.family && /^\{\d+\}$/.test(x.value)));
         const token=Number(family)===g.family?"{"+id+"}":"{"+family+":"+id+"}";
         const original=meta(token);
         pick.add(new Option(original?.label||"Keep "+token,id));
         for(const x of choices){
           const next=x.value.match(/(\d+)\}$/)?.[1];
           if(next && next!==id && (!original || original.slot===x.slot))pick.add(new Option(x.label+" "+next,next));
         }
         pick.onchange=()=>{remember();report.hidden=true;ids[n]=pick.value;a[i]="{"+family+":["+ids.join(" ")+"]}";clear();update()};
         const drop=button("Remove "+id,()=>{
           remember();report.hidden=true;
           const keep=ids.filter((_,index)=>index!==n);
           if(!keep.length)a.splice(i,1);
           else a[i]="{"+family+":["+keep.join(" ")+"]}";
           clear();update();
         });
         drop.title="Remove just this part from the group. The other parts stay in order.";
         info.append(pick,drop);
       });
     }
     const swap=button("Replace",()=>{active=[s,i];section.value=s;slot.value=o?.slot||"";query.value="";draw();filter();if([...part.options].some(x=>x.value===t))part.value=t;preview();part.focus()});
     const remove=button("Remove",()=>{remember();a.splice(i,1);report.hidden=true;clear();update()});
     const actions=node("div","","piece-actions");
     if(assisted){
       for(const step of [-1,1]){
         const move=button(step<0?"↑":"↓",()=>{
           remember();
           [a[i],a[i+step]]=[a[i+step],a[i]];
           report.hidden=true;clear();update();
         });
         move.title=step<0?"Move part up":"Move part down";
         move.setAttribute("aria-label",move.title+" "+(i+1));
         move.disabled=i+step<0||i+step>=a.length;
         actions.append(move)
       }
     }
     swap.hidden=!!packed;swap.disabled=!o;
     remove.title=packed?"Remove this entire group from the draft.":"Remove this part from the draft.";
     if(packed)remove.textContent="Remove group";
     actions.append(swap,remove);row.append(info,actions);list.append(row);
    })
   });
   add.textContent=active?"Replace part":"Add part";cancel.hidden=!active;section.disabled=!!active;
 }
 function clear(){active=null;draw();preview()}
 const cancel=button("Cancel replacement",()=>{report.hidden=true;clear();refreshCard()});
 const add=button("Add part",()=>{
   const o=meta(part.value);if(!o)return;
   const s=+section.value,a=groups[s];
   remember();
   let selected=active?.[1];
   if(active)a[selected]=o.value;
   else{
    let pos=a.length,score=Infinity;
    if(o.rank!=null)for(let i=0;i<=a.length;i++){
     const cost=a.reduce((n,t,j)=>{const rank=meta(t)?.rank;return n+Number(rank!=null&&(j<i?rank>o.rank:rank<o.rank))},0);
     if(cost<=score){score=cost;pos=i}
    }
    selected=pos;a.splice(pos,0,o.value);
   }
   if(auto){
     const plan=window.planWeaponFit(model.fit,a,selected,!active);
     groups[s]=plan.tokens;summarize(plan)
   }else report.hidden=true;
   clear();update();
 },"cyan");
 g.parts.forEach((_,i)=>section.add(new Option("Section "+(i+1),i)));section.hidden=g.parts.length<2;
 slot.add(new Option("All slots",""));[...new Set(opts.map(o=>o.slot))].sort().forEach(s=>slot.add(new Option(s,s)));
 slot.onchange=query.oninput=observed.onchange=filter;part.onchange=section.onchange=preview;
 controls.append(node("strong","Level"),level,section,flag);
 tools.append(slot,query); const actions=node("div","","vss-flex");actions.append(add,cancel,notice);
 if(assisted)host.append(toolbar,explanation);
 host.append(controls,tools,part,actions,report,detail,node("h3","Installed parts"),list);
 fieldHost.before(mode);mode.classList.add("part-modes");
 function reset(){stack.length=0;undo.disabled=true;report.hidden=true;groups=g.parts.map(a=>a.slice());level.value=g.level;manual=false;active=null;showMode();draw();filter();refreshCard()}
 reset();setMode(false);
 return {reset,read:()=>manual?{values:[raw.value]}:{guided:{level:Number(level.value),parts:groups}}}
};
window.studioCollections=async ctx=>{
 const path=await ctx.ensureWorking();
 if(!path || ctx.state.kind==="profile")return;
 const body={game:ctx.state.game,path,user_id:ctx.getUserId(),collections:true};
 const dialog=node("dialog","","parts-dialog vss-raw");dialog.setAttribute("aria-label","Advanced collections");
 const title=node("div","","vss-flex"),tools=node("div","","vss-flex"),content=node("div","","vss-records"),foot=node("div","","vss-flex");
 const kinds=select("Collection"),search=input("search","Find entry"),info=node("div","Reading collections…","tiny muted"),error=node("p","","ws-alert");
 const exit=button("Close",()=>{if(!busy)dialog.close()});
 title.append(node("h2","Advanced · Collections"),exit);search.placeholder="Search entries by asset or value";
 const add=button("Add entry",()=>edit(null,false),"cyan"),prev=button("Previous",()=>{page--;draw()}),next=button("Next",()=>{page++;draw()});
 tools.append(kinds,search,add);foot.append(prev,next,info);
 dialog.append(title,node("p","One change per undo step. Use valid assets for this game. Removing progression records can break quests.","muted tiny"),tools,content,error,foot);
 document.body.append(dialog);
 let page=0,revision,data,busy=false,editing=false;
 function fail(e){error.hidden=false;error.textContent=e.message||String(e)}
 function draw(){
   editing=false;error.hidden=true;tools.hidden=false;foot.replaceChildren(prev,next,info);
   const spec=data[kinds.value],query=search.value.trim().toLowerCase();
   const results=spec.rows.map((row,i)=>({row,i})).filter(({row})=>Object.values(row).join(" ").toLowerCase().includes(query));
   const pages=Math.max(1,Math.ceil(results.length/35));page=Math.min(page,pages-1);
   prev.disabled=!page;next.disabled=page>=pages-1;
   info.textContent=results.length+" matching entries · Page "+(page+1)+" / "+pages;
   content.replaceChildren();content.scrollTop=0;
   if(!results.length)content.append(node("p","No matching entries. Use Add entry to create one.","muted"));
   for(const {row,i} of results.slice(35*page,35*page+35)){
     const item=node("div","","vss-piece"),desc=node("div");
     desc.append(node("strong","["+i+"] "+row.asset),node("div",Object.entries(row).slice(1).map(([k,v])=>k.replaceAll("_"," ")+" "+v).join(" · "),"tiny muted"));
     const remove=button("Remove",()=>edit(i,true));
     if(row.asset===spec.tracked){remove.disabled=true;remove.title="Change the tracked mission or current station first."}
     item.append(desc,button("Duplicate",()=>edit(i,false)),remove);content.append(item);
   }
 }
 function edit(index,remove){
   editing=true;tools.hidden=true;error.hidden=true;content.replaceChildren();content.scrollTop=0;
   const list=kinds.value,spec=data[list],values=index===null?spec.defaults:spec.rows[index];
   content.append(node("h3",(remove?"Remove entry":index===null?"Add entry":"Duplicate entry")+" · "+list));
   const form=node("div","","form-grid"),controls={};
   for(const [k,v] of Object.entries(values)){
     const label=node("label",k==="asset"?"Asset ID":k.replaceAll("_"," "));
     let ctl=input("text",k);
     if(k==="asset" && spec.choices.length && !remove){
       ctl=select(k);ctl.add(new Option("Choose a mission",""));
       for(const asset of spec.choices)ctl.add(new Option(asset,asset))
     }else if(typeof v==="boolean"){
       ctl=select(k);ctl.add(new Option("True","true"));ctl.add(new Option("False","false"))
     }
     if(k==="asset")label.style.gridColumn="1 / -1";
     ctl.value=String(v);ctl.disabled=remove;controls[k]=ctl;label.append(ctl);form.append(label)
   }
   content.append(form,node("p",remove?"Review the entry above. This removes it from the working copy only.":list.startsWith("Missions")?"Choose a different mission. New entries start without objective progress.":index===null?"Check every value before adding.":"Choose a new identity. Copied records can carry progress from the original.","muted tiny"));
   const commit=button(remove?"Confirm removal":"Add to working copy",async()=>{
    if(busy)return;
    if(body.game!==ctx.state.game||path!==ctx.state.working){fail("Reopen the current character.");return}
    const operation={list,index,action:remove?"remove":"add",values:Object.fromEntries(Object.entries(controls).map(([k,v])=>[k,v.value]))};
    busy=true;dialog.inert=true;commit.textContent="Validating…";error.hidden=true;
    try{
     const res=await ctx.runWrite(async()=>{
       const r=await ctx.api("/api/advanced/fields",{body:{...body,operation,revision}});
       if(r.ok){ctx.recordChanges(r,r.changes);await ctx.refreshInspect(path);ctx.status("Collection updated")}
       return r
     });
     if(!res?.ok)fail(res?.error||"Cannot apply this change.");
     else{search.value=remove?"":operation.values.asset;page=0;await load(list);info.textContent="Saved · "+info.textContent}
    }finally{busy=false;dialog.inert=false;commit.textContent=remove?"Confirm removal":"Add to working copy"}
   },remove?"pink":"cyan");
   foot.replaceChildren(button("Cancel",draw),commit);if(!remove)controls.asset.focus()
 }
 async function load(list){
   try{
     const result=await ctx.api("/api/advanced/fields",{body});
     if(!result.ok)throw Error(result.error);
     data=result.collections;revision=result.revision;
     kinds.replaceChildren(...Object.entries(data).map(([k,v])=>new Option(k+" ("+v.rows.length+")",k)));
     if(!kinds.options.length)throw Error("No supported lists found in this character.");
     if(list)kinds.value=list;
     draw()
   }catch(e){tools.hidden=true;foot.replaceChildren();content.replaceChildren();fail(e)}
 }
 dialog.onclose=()=>dialog.remove();dialog.oncancel=e=>{if(busy||editing){e.preventDefault();if(!busy)draw()}};
 kinds.onchange=()=>{search.value="";page=0;draw()};search.oninput=()=>{page=0;draw()};
 error.hidden=tools.hidden=true;prev.disabled=next.disabled=true;dialog.showModal();await load()
};
window.studioHex=async ctx=>{
 const path=await ctx.ensureWorking(),game=ctx.state.game;
 if(!path)return;
 const box=node("dialog","","parts-dialog vss-raw"),head=node("div","","vss-flex"),tools=node("form","","vss-flex");
 box.setAttribute("aria-label","Hex inspector");
 const data=node("pre"),status=node("span","","tiny muted"),addr=input("text","Hex offset");
 data.tabIndex=0;
 Object.assign(data.style,{overflow:"auto",flex:"1",whiteSpace:"pre",font:"14px/1.65 Consolas, monospace",userSelect:"text",background:"#091522",padding:"12px",color:"#bfe6f1"});
 addr.style.maxWidth="140px";addr.title="Enter a byte address in hexadecimal, for example 0x200.";
 status.setAttribute("role","status");
 const hex=(n,w=8)=>n.toString(16).toUpperCase().padStart(w,"0");
 let offset=0,size=0;
 const prev=button("Previous",()=>read(Math.max(0,offset-512))),next=button("Next",()=>read(offset+512));
 function jump(){
   const s=addr.value.trim(),n=parseInt(s,16);
   if(!/^(0x)?[0-9a-f]+$/i.test(s)||n>=size){status.textContent="Enter a hex address inside the file.";return}
   read(n);
 }
 tools.onsubmit=e=>{e.preventDefault();jump()};
 async function read(n){
   tools.inert=true;
   try{
     if(ctx.state.working!==path||ctx.state.game!==game)throw Error("Save changed. Reopen the inspector.");
     const r=await ctx.api("/api/advanced/fields",{body:{game,path,hexOffset:n}});
     if(!r.ok)throw Error(r.error||"Could not read the working copy.");
     offset=r.offset;size=r.size;
     const bytes=r.hex.toUpperCase().match(/../g)||[],lines=["Offset    "+Array.from({length:16},(_,i)=>hex(i,2)).join(" ")+"   Text"];
     for(let i=0;i<bytes.length;i+=16){
       const row=bytes.slice(i,i+16);
       lines.push(hex(offset+i)+"  "+row.join(" ").padEnd(47)+"   "+row.map(b=>parseInt(b,16)).map(v=>v>=32&&v<=126?String.fromCharCode(v):".").join(""));
     }
     data.textContent=lines.join("\n");data.scrollTop=0;
     addr.value="0x"+hex(offset);
     status.textContent=bytes.length+" bytes shown · "+size.toLocaleString()+" bytes total";
     prev.disabled=!offset;next.disabled=offset+bytes.length>=size;
   }catch(e){status.textContent=e.message}finally{tools.inert=false}
 }
 head.append(node("h2","Hex inspector · "+game.toUpperCase()),button("Close",()=>box.close()));
 tools.append(prev,next,node("span","Offset"),addr,button("Go",jump,"cyan"),status);
 box.append(head,node("p","Read-only working copy. Addresses start at zero and align to 16-byte rows. Packed data may be unreadable. Use Raw fields to edit supported values.","tiny muted"),tools,data);
 box.onclose=()=>box.remove();document.body.append(box);box.showModal();await read(0);
};
window.studioRaw=async ctx=>{
 const {state,api}=ctx;
 const path=await ctx.ensureWorking();
 if(!path||state.kind==="profile")return;
 const body={game:state.game,path,user_id:ctx.getUserId()};
 const box=node("dialog","","parts-dialog vss-raw");box.setAttribute("aria-label","Advanced raw fields");
 const top=node("div","","vss-flex"),tools=node("div","","vss-flex"),foot=node("div","","vss-flex"),pane=node("div","","vss-records"),status=node("div","Reading character…","tiny muted"),error=node("div","","ws-alert");
 const query=input("search","Search fields"),type=select("Field filter"),scope=select("Field group");
 query.placeholder="Search path, asset or value";
 const edits=new Map();
 let review=false,page=0,rows=[],revision,busy=false;
 const close=button("Close",()=>{if(!busy&&(!edits.size||confirm("Discard pending field changes?")))box.close()});
 const prev=button("Previous",()=>{page--;draw()}),next=button("Next",()=>{page++;draw()});
 const reset=button("Clear edits",()=>{edits.clear();review=false;page=0;draw()});
 const back=button("Back to fields",()=>{review=false;page=0;draw()});
 const apply=button("Review edits",async()=>{
   if(!review){review=true;page=0;draw();return}
   if(state.working!==path||state.game!==body.game){fail("The active save changed. Reopen Advanced.");return}
   busy=true;box.inert=true;status.textContent="Validating and reopening…";
   try{
    const res=await ctx.runWrite(async()=>{
     const r=await api("/api/advanced/fields",{body:{...body,revision,changes:Object.fromEntries(edits)}});
     if(r.ok){ctx.recordChanges(r,r.changes);box.close();await ctx.refreshInspect(path);ctx.status("Advanced changes applied")}
     return r;
    });
    if(!res?.ok){draw();fail(res?.error||"Could not write changes.")}
   }finally{box.inert=false;busy=false}
 },"cyan");
 function fail(s){error.hidden=false;error.textContent=s}
 const openLists=button("Collections",()=>{if(!busy&&!edits.size){box.close();window.studioCollections(ctx).catch(ctx.showError)}});
 top.append(node("h2","Advanced · Raw fields"),openLists,close);
 ["All fields","Editable","Read-only","Changed"].forEach((x,i)=>type.add(new Option(x,i)));
 scope.add(new Option("All groups",""));
 tools.append(query,scope,type);
 foot.append(prev,next,status,reset,back,apply);
 error.hidden=true;status.setAttribute("role","status");
 box.append(top,node("p","Character working copy only. Invalid values can break progression even when a file reopens. Each batch is one undo step.","muted tiny"),tools,pane,error,foot);
 box.oncancel=e=>{e.preventDefault();close.click()};box.onclose=()=>box.remove();
 document.body.append(box);box.showModal();
 function sync(){openLists.disabled=!!edits.size;openLists.title=edits.size?"Apply or clear pending fields before editing collections":"Add, duplicate or remove entries";apply.disabled=!edits.size||edits.size>200;apply.textContent=(review?"Apply to working copy":"Review edits")+" ("+edits.size+")";reset.disabled=!edits.size}
 function draw(){
   const terms=query.value.trim().toLowerCase().split(/\s+/);
   const result=rows.filter(r=>review?edits.has(r.path):(!scope.value||scope.value===r.group)&&[true,!r.locked,r.locked,edits.has(r.path)][+type.value]&&terms.every(t=>r.search.includes(t)));
   const pages=Math.max(1,Math.ceil(result.length/40));page=Math.min(page,pages-1);
   tools.hidden=review;back.hidden=!review;prev.disabled=page<=0;next.disabled=page+1>=pages;
   status.textContent=result.length+" fields · Page "+(page+1)+" / "+pages;
   error.hidden=true;pane.replaceChildren();pane.scrollTop=0;
   if(!result.length)pane.append(node("p","No matching fields.","muted"));
   for(const r of result.slice(40*page,40*page+40)){
     const row=node("div","","vss-record"),desc=node("div"),val=input("text",r.path);
     desc.append(node("strong",r.path),node("div",r.kind+(r.locked?" · read-only":"")+(review?" · was "+r.value:""),"tiny muted"));
     val.value=edits.get(r.path)??r.value;val.readOnly=r.locked||review;
     row.classList.toggle("selected",edits.has(r.path));
     val.oninput=()=>{if(val.value===r.value)edits.delete(r.path);else edits.set(r.path,val.value);row.classList.toggle("selected",edits.has(r.path));sync();if(edits.size>200)fail("Review up to 200 edits at once.")};
     row.append(desc,val);pane.append(row)
   }
   sync()
 }
 for(const c of [type,scope,query])c.oninput=()=>{page=0;draw()};
 sync();prev.disabled=next.disabled=true;back.hidden=true;
 try{
  const res=await api("/api/advanced/fields",{body});
  if(!box.open)return;
  if(!res.ok)throw Error(res.error);
  revision=res.revision;rows=res.rows;
  const groups=new Set();
  for(const r of rows){r.group=r.path.split(/[.\[]/,1)[0];groups.add(r.group);r.search=(r.path+" "+r.value).toLowerCase()}
  for(const group of [...groups].sort())scope.add(new Option(group,group));
  draw();query.focus()
 }catch(e){status.textContent="Unable to load";fail(e.message)}
};
})();
