"use strict";
// Original illustrative models used when exact geometry isn't available.
(() => {
  function build(parts){
    const text=Object.values(parts).filter(Boolean).join(" ");
    const type=[parts.Type,parts.Balance,parts.Title].filter(Boolean).join(" ") || text;
    const group=pattern=>[
      ...Object.entries(parts).filter(([key])=>pattern.test(key)).map(([,v])=>v),
      ...String(parts.Description||"").split(/\s+/).filter(v=>pattern.test(v))
    ].filter(Boolean).join(" ");
    const barrel=group(/barrel/i), stock=group(/stock/i), sight=group(/sight|scope/i), mag=group(/magazine|mag$/i);
    const empty=v=>/(?:^|[^a-z0-9])(?:none|null|no[ _-]?(?:stock|sight|scope|magazine))(?:$|[^a-z0-9])/i.test(v);
    const has=re=>re.test(type), groups=[];
    // Extrude a bevelled outline along the width of the object.
    function plate(slot,x,y,w,h,d,bevel=2,shift=0,lean=0){
      const b=Math.min(bevel,w*.4,h*.4);
      const outline=[[-w/2+b,-h/2],[w/2-b,-h/2],[w/2,-h/2+b],[w/2,h/2-b],
        [w/2-b,h/2],[-w/2+b,h/2],[-w/2,h/2-b],[-w/2,-h/2+b]];
      const points=[],faces=[],uv=[];
      for(const side of [-1,1]){
        for(const [a,z] of outline){
          points.push(shift+side*d/2,x+a+lean*z,y+z);
          uv.push(a/w+.5,z/h+.5);
        }
      }
      for(let i=0;i<8;i++){
        const j=(i+1)%8;
        faces.push(i,j,i+8,j,j+8,i+8);
        if(i>0&&i<7) faces.push(0,i,i+1,8,8+i,9+i);
      }
      groups.push({slot,points,faces,uv});
    }
    function tube(slot,x,y,len,r){
      const points=[],faces=[],uv=[];
      for(let i=0;i<16;i++){
        let a=i*Math.PI/8,j=2*i,k=(j+2)%32;
        for(let s of [-1,1]){points.push(r*Math.cos(a),x+s*len/2,y+r*Math.sin(a));uv.push((s+1)/2,i/16);}
        faces.push(j,k,j+1,k,k+1,j+1);
        if(i>0&&i<15)faces.push(0,j,k,1,j+1,k+1);
      }
      groups.push({slot,points,faces,uv});
    }
    if(has(/(?:^|[^a-z])(?:ring|amulet)/i)){
      const points=[],faces=[],uv=[];
      for(let i=0;i<32;i++)for(let j=0;j<8;j++){
        const angle=i*Math.PI/16, cross=j*Math.PI/4, r=14+3*Math.cos(cross);
        points.push(4*Math.sin(cross),r*Math.cos(angle),r*Math.sin(angle));
        uv.push(i/32,j/8);
        const a=i*8+j,b=i*8+(j+1)%8,c=(a+8)%256,d=(b+8)%256;
        faces.push(a,b,c,b,d,c);
      }
      groups.push({slot:"Trim",points,faces,uv});
      plate("Steel",0,15,16,9,10,3);
      plate("Body",0,17,11,10,12,4);
      for(const x of [-6,6])plate("Trim",x,17,2,8,13,1);
      if(has(/amulet/i)){
        plate("Trim",0,-20,7,14,5,3);
        plate("Body",0,-29,15,17,8,7);
      }
    }else if(has(/shield|(?:^|[^a-z])ward|oz.?kit|repkit|class.?mod|enhancement|armor|armour|relic|artifact|spell|grenade|ordnance|com\b/i)){
      const grenade=has(/grenade|ordnance/i), relic=has(/relic|artifact|ring|amulet|spell/i);
      const width=grenade?22:relic?27:42;
      plate("Steel",0,0,width,34,14,8);
      plate("Body",0,0,width-3,30,16,7);
      plate("Steel",0,0,width-6,21,17,5);
      for(const side of [-1,1]){
        plate("Trim",0,side*11,width-7,1.5,17.5,.6);
        plate("Grip",side*(width/2-3),0,5,18,18,2);
        for(let i=-1;i<=1;i++)plate("Steel",side*(width/2-3),i*4,5.3,1,19,.2);
      }
      plate("Body",0,0,grenade?9:17,17,19,7);
      plate("Trim",0,0,grenade?6:12,12,20,5);
      plate("Steel",0,0,grenade?4:9,9,21,4);
      plate("Trim",0,0,3,6,22,1);
      if(grenade){plate("Steel",0,19,10,7,9);plate("Trim",3,23,17,2,6);plate("Grip",11,15,3,17,4,1,0,-.2);}
      if(relic)plate("Trim",0,-19,9,9,5,4);
    }else if(has(/sword|axe|melee|hammer|kleave/i) || (has(/blade/i) && !has(/bayonet|accessory|pistol|gun|rifle|smg|weapon/i))){
      plate("Grip",19,0,32,4,4);plate("Trim",6,0,4,18,6);
      for(let x=10;x<34;x+=4)plate("Steel",x,0,1,5,5);
      plate("Body",-14,0,38,6,4);
      plate("Trim",-29,0,has(/hammer|axe/i)?18:15,has(/hammer|axe/i)?30:9,6,4,0,.4);
    }else if(has(/pistol|revolver|shotgun|smg|sniper|rifle|launcher|heavy|laser|weapon|gun|crossbow|ar\b|maggie/i)){
      const short=has(/pistol|revolver|maggie/i), heavy=has(/launcher|heavy/i), long=has(/sniper/i), shot=has(/shotgun/i);
      const barrelScale=/long|extended|sniper/i.test(barrel)?1.3:/short|stub|compact/i.test(barrel)?.7:1;
      const len=(short?18:long?53:heavy?36:shot?39:28)*barrelScale, radius=(heavy?10:shot?4:2.7)*(/heavy|wide|thick/i.test(barrel)?1.2:1);
      if(!short&&!empty(stock)){
        plate("Steel",32,0,26,6,7);
        plate("Stock",42,-3,19,/fold|skelet/i.test(stock)?7:13,9,3,0,.15);
        plate("Steel",51,-3,3,16,10,1);
        plate("Trim",43,-1,14,2,10,.5);
      }
      plate("Grip",12,-13,9,21,8,2,0,-.28);
      for(let i=0;i<5;i++)plate("Steel",12+i*.85,-13-i*2.8,9,1,8.5,.4,0,-.28);
      plate("Steel",2,-10,11,2,3);plate("Steel",-3,-7,2,7,3,1,0,-.3);
      plate("Trim",3,-7,1.5,5,2,.6,0,.28);
      if(!short&&!heavy&&!empty(mag)){
        if(/drum|round/i.test(mag))plate("Magazine",-10,-14,19,19,12,8);
        else plate("Magazine",-10,-12,9,/extended|long/i.test(mag)?27:18,7,2,0,.18);
      }
      tube("Steel",-15-len/2,2,len+6,radius);
      tube("Trim",-15-len,2,2,radius+1);
      tube("Steel",-18-len,2,5,radius+1.4);
      tube("Muzzle",-20.55-len,2,.2,radius*.69);
      
      tube("Body",-16-len*.29,2,len*.48,radius+1.5);
      if(shot){
        tube("Steel",-15-len*.42,-4,len*.84,2);
        plate("Grip",-16-len*.32,-4,16,6,8,2);
        for(let j=0;j<5;j++)plate("Steel",-21-len*.32+j*2.5,-4,.6,5,8.5,.2);
      }
      if(heavy){
        tube("Body",1,2,42,10);
        tube("Steel",21,2,7,11);
        tube("Trim",23,2,2,11.3);
      }
      if(has(/laser/i)){
        for(let j=0;j<5;j++)tube("Element",-21-j*3,2,1,5);
        plate("Element",0,3,24,1.7,12.8,.5);
      }
      for(let i=0;i<4;i++)tube("Steel",-19-i*2.6,2,1,radius+2);
      plate("Steel",1,0,39,13,10,3);
      plate("Body",1,2,36,11,11,2,0,.15);
      plate("Trim",0,5,32,1.4,11.5,.3);
      plate("Steel",6,1,14,6,12,2);
      plate("Body",6,1,11,4,12.5,1);
      for(let i=0;i<5;i++)plate("Steel",-13+i*2.3,.5,1.3,5,12,.4,0,.27);
      plate("Steel",2,8,22,2,5);
      // Raised receiver, recessed port and a separate fastener layer on each cheek.
      for(const side of [-1,1]){
        plate("Steel",5,1,9,3,1,1,side*6.4);
        plate("Trim",4,1,5,1,1,.3,side*6.8);
        for(const x of [-15,-2,14]){
          plate("Steel",x,4,1.7,1.7,1,.65,side*5.7);
          plate("Trim",x,4,.7,.7,.6,.3,side*6.1);
        }
      }
      for(let i=0;i<7;i++)plate("Steel",-7+i*3.1,9,2,1.4,5.6,.3);
      if(!short && !heavy && !shot){
        plate("Grip",-19,-2,12,6,9,2);
        for(let i=0;i<4;i++)plate("Steel",-23+i*2.4,-2,.7,5.4,9.4,.2);
      }
      if(has(/revolver|maggie/i) || (short && /jakobs/i.test(parts.Maker||""))){
        tube("Body",-3,1,15,8);
        tube("Steel",-10,1,2,8.3);
        tube("Trim",4,1,1.5,8.3);
        for(const z of [-2,2])plate("Steel",-3,1+z,10,1.6,15.8,.7);
        plate("Steel",17,8,6,5,4,1,0,.65);
      }
      if(long) {
        plate("Stock",33,4,18,4,8,1,0,.4);
        plate("Steel",34,-4,14,2.2,6,.6,0,-.45);
        plate("Steel",44,-4,10,5,9.5,2);
        plate("Trim",44,-4,6,1,10,.4);
        tube("Steel",-15-len*.72,2,len*.36,radius+.5);
        for(let j=0;j<3;j++)tube("Trim",-16-len*.56-j*2,2,.7,radius+1);
      }
      if(!empty(sight)&&/reflex|holo|red.?dot/i.test(sight)){
        plate("Sight",3,10,11,2,6);
        plate("Sight",0,13,2,7,6,1,0,-.15);
        plate("Lens",0,14,2.2,4,5,.5);
      }else if(!empty(sight)&&(long||/scope|sight/i.test(sight))){
        plate("Steel",4,10,15,3,5);
        for(const x of [-1,8]){plate("Sight",x,12,2.5,7,6);tube("Steel",x,14,2,3.5);}
        tube("Sight",3,14,23,3);
        tube("Body",-8,14,7,4.8);tube("Trim",14,14,3,4);
        tube("Lens",-11.55,14,.15,3.6);tube("Lens",15.55,14,.15,3);
        plate("Sight",3,17,4,4,1);
      }else plate("Trim",10,10,4,3,4);
      if(/bayonet|accessory_blade/i.test(text))plate("Trim",-14-len,-5,22,3,2,1,0,1);
    }
    return groups;
  }
  window.gearSketch=function(game,description,rarity){
    const wrapper=document.createElement("div");
    wrapper.className="gear-live-model";
    const canvas=document.createElement("canvas");
    canvas.width=820;canvas.height=420;canvas.tabIndex=0;canvas.className="willow-model";
    canvas.setAttribute("aria-label","Part-based gear illustration, estimated geometry. Drag or use arrow keys to rotate.");
    const caption=document.createElement("small");
    const controls=document.createElement("div");
    controls.className="gear-model-controls";
    const viewer=window.gearTurntable(canvas,game);
    const inspect=document.createElement("button");
    inspect.type="button";inspect.className="btn ghost";inspect.textContent="Inspect 3D";
    inspect.onclick=()=>viewer.inspect();
    controls.append(caption,inspect);
    wrapper.append(canvas,controls);
    let previous, tone="", revision=0, timer, lastQuery="", draft, tierColor;
    wrapper.resolveLocal=(endpoint,body)=>{
      const query=JSON.stringify([endpoint,body]);
      if(query===lastQuery)return;
      lastQuery=query;
      const id=++revision;
      clearTimeout(timer);
      timer=setTimeout(async()=>{
        if(!wrapper.isConnected)return;
        try{
          const result=await window.StudioAPI.api(endpoint,{body});
          if(id!==revision || !wrapper.isConnected)return;
          if(!result.ok)throw Error(result.error || "Local preview unavailable");
          const partial=result.missing?.length?" · Missing "+result.missing.join(", "):"";
          const shared=game==="aodk"?"BL2 reference · ":result.shared_model?"Shared model · ":"";
          if(result.geometry?.length){
            viewer.set({...result,rarity:tierColor});
            canvas.hidden=inspect.hidden=false;
            caption.textContent=shared+"Local mesh · "+(result.texture?.diffuse?"Local texture":result.texture?"Local mask, estimated finish":"Estimated finish")+partial;
            canvas.setAttribute("aria-label",caption.textContent+". Drag or use arrow keys to rotate.");
          }else{
            const parts={...draft,...result.parts};
            const geometry=build(parts);
            viewer.set({geometry,parts,rarity:tierColor,illustrative:true});
            canvas.hidden=inspect.hidden=!geometry.length;
            caption.textContent=shared+(geometry.length?"Estimated geometry":"Preview unavailable")+" · "+(result.reason||"Local mesh unavailable")+partial;
          }
        }catch{
          if(id===revision && wrapper.isConnected){
            lastQuery="";
            const geometry=build(draft);
            viewer.set({geometry,parts:draft,rarity:tierColor,illustrative:true});
            canvas.hidden=inspect.hidden=!geometry.length;
            caption.textContent=geometry.length?"Estimated geometry · Local lookup unavailable":"No matching preview";
          }
        }
      },150);
    };
    wrapper.update=(value,tier=rarity)=>{
      const parts=typeof value==="string"?{Type:value,Description:value}:{...value};
      const signature=JSON.stringify([parts,tier]);
      if(signature===previous)return;
      previous=signature;
      revision++;clearTimeout(timer);lastQuery="";draft=parts;tierColor=tier;
      canvas.setAttribute("aria-label","Estimated geometry. Drag or use arrow keys to rotate.");
      if(tone)wrapper.classList.remove(tone);
      tone=tier?window.StudioAPI?.rarityTone(tier):"";
      if(tone)wrapper.classList.add(tone);
      const geometry=build(parts);
      canvas.hidden=inspect.hidden=!geometry.length;
      caption.textContent=geometry.length?"Estimated geometry · Drag to rotate":"No geometry available for these parts";
      viewer.set({geometry,parts,rarity:tier,illustrative:true});
    };
    wrapper.highlight=slot=>viewer.highlight(slot);
    wrapper.update(description,rarity);
    return wrapper;
  };
})();
