function rowData(input,calc){
 const card=calc(input), r=card.raw||{}, stats=[], issues=input.issues.slice();
 const fmt=n=>Math.round(n).toLocaleString("en-US");
 const add=(k,v)=>stats.push([k,String(v)]);
 if(r.damage>0)add("Damage",fmt(r.damage)+(r.projectile_count>1?" x "+r.projectile_count:""));
 if(r.accuracy!=null)add("Accuracy",r.accuracy+"%");
 if(r.fire_rate>0)add("Fire rate",r.fire_rate+"/s");
 if(r.magazine>0)add("Magazine",fmt(r.magazine));
 if(r.reload>0)add("Reload time",r.reload.toFixed(1)+"s");
 if(r.dps>0)add("DPS",fmt(r.dps));
 if(r.crit)add("Crit damage",(r.crit>0?"+":"")+Math.round(r.crit)+"%");
 if(r.shot_cost>1)add("Shot cost",r.shot_cost+"/Shot");
 if(r.damage_radius>0)add("Splash radius",fmt(r.damage_radius)+"cm");
 if(r.element_text)add(input.element||"Element",r.element_text);
 if(!stats.length)for(const row of card.stats||[])if(row.label&&row.value!=null)add(row.label,row.value);
 if(r.value>0&&stats.length)add("Estimated value","~$"+fmt(r.value));
 if(!stats.length)issues.push({severity:"Check",text:"No complete stat calculation for this combination. Check the base, rarity and barrel."});
 return {ok:true,name:card.full_name||input.name||"Custom item",kind:input.item_type,stats,issues};
}
importScripts("calculator.js");
let catalog;
const ready=(async()=>{
 const response=await fetch("catalog.bin");
 if(!response.ok)throw Error("Catalog missing");
 const stream=response.body.pipeThrough(new DecompressionStream("gzip"));
 catalog=JSON.parse(await new Response(stream).text(),(_,v)=>v?.$map?new Map(v.$map):v?.$set?new Set(v.$set):v);
 return load("nexus_card_stats").evaluateNexusCardStats;
})().catch(()=>null);
onmessage=async({data:{id,input}})=>{
 try{
   const calculate=await ready;
   if(!calculate)throw Error();
   const card=rowData(input,calculate);
   postMessage({id,card});
 }catch{
   postMessage({id,card:{ok:false,error:"Couldn’t calculate this card. Check the parts and level."}});
 }
};