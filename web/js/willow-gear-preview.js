"use strict";

(() => {
  // Orthographic turntable. Geometry comes only from the player's local installation.
  function turntable(canvas, game) {
    const ctx = canvas.getContext("2d");
    const width = canvas.width, height = canvas.height;
    let panX=0,panY=0;
    let texture, parts = {}, groups = [], yaw = -.28, pitch = .24, focus = "", zoom = 1;
    function draw() {
      const w=canvas.width,h=canvas.height;
      ctx.clearRect(0, 0, w, h);
      if (!groups.length) return;
      const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch);
      let left = Infinity, right = -Infinity, top = Infinity, bottom = -Infinity;
      const triangles = [];
      for (const {slot, points, faces, uv} of groups) {
        const pts = [];
        for (let i = 0; i < points.length; i += 3) {
          const [x,y,z] = [points[i], points[i+1], points[i+2]];
          const depth = x*cy - y*sy, u = y*cy + x*sy, v = -z*cp + depth*sp;
          pts.push([u, v, depth*cp + z*sp, uv?.[i/3*2] || 0, uv?.[i/3*2+1] || 0]);
          left = Math.min(left,u); right = Math.max(right,u);
          top = Math.min(top,v); bottom = Math.max(bottom,v);
        }
        for (let i = 0; i < faces.length; i += 3) {
          const a = pts[faces[i]], b = pts[faces[i+1]], c = pts[faces[i+2]];
          triangles.push([a,b,c,slot,a[2]+b[2]+c[2]]);
        }
      }
      const size = zoom * Math.min(w*.91/Math.max(.001,right-left), h*.85/Math.max(.001,bottom-top));
      if (window.GearArt) return GearArt.render(ctx, triangles, size, (left+right)/2-panX*w/size,(top+bottom)/2-panY*h/size,texture,parts,game,focus);
      ctx.save();
      ctx.translate(w/2,h/2);
      ctx.scale(size,size);
      ctx.translate(-(left+right)/2,-(top+bottom)/2);
      ctx.lineWidth = .7/size;
      for (const [a,b,c,slot] of triangles.sort((p,q) => p[4]-q[4])) {
        const x = b[0]-a[0], y = b[1]-a[1], z = b[2]-a[2];
        const u = c[0]-a[0], v = c[1]-a[1], t = c[2]-a[2];
        const nx = y*t-z*v, ny = z*u-x*t, nz = x*v-y*u;
        if (!nz) continue;
        const light = Math.max(0, Math.sign(nz)*(.3*nx-.8*ny+.52*nz)/Math.hypot(nx,ny,nz));
        const color = slot === focus ? "340 94%" : game === "tps" ? "183 61%" : "39 87%";
        ctx.fillStyle = ctx.strokeStyle = "hsl("+color+" "+(21+light*57)+"%)";
        ctx.beginPath(); ctx.moveTo(a[0],a[1]); ctx.lineTo(b[0],b[1]); ctx.lineTo(c[0],c[1]);
        ctx.closePath(); ctx.fill(); ctx.stroke();
      }
      ctx.restore();
    }
    let frame;
    function redraw() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(draw);
    }
    canvas.onpointerdown = e => canvas.setPointerCapture(e.pointerId);
    canvas.onpointermove = e => {
      if (!canvas.hasPointerCapture(e.pointerId)) return;
      if(e.shiftKey || e.buttons===4){
        panX=Math.max(-.9,Math.min(.9,panX+e.movementX/Math.max(1,canvas.clientWidth)));
        panY=Math.max(-.9,Math.min(.9,panY+e.movementY/Math.max(1,canvas.clientHeight)));
        redraw();return;
      }
      yaw += e.movementX*.014;
      pitch += e.movementY*.014;
      redraw();
    };
    canvas.onkeydown = e => {
      if (!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key)) return;
      e.preventDefault();
      if (e.key === "ArrowLeft" || e.key === "ArrowRight") yaw += e.key === "ArrowLeft" ? -.18 : .18;
      else pitch += e.key === "ArrowUp" ? -.18 : .18;
      redraw();
    };
    return {
      set(result) {
        parts=result.parts || {};
        if(result.rarity) parts={...parts,Rarity:result.rarity};
        if(result.geometry){
          groups=result.geometry;
          texture=window.GearArt?.decode(result.texture);
          canvas.dataset.surface=texture?"local":"estimated";
          canvas.dataset.geometry=result.illustrative?"illustrative":"local";
        }
        redraw();
      },
      inspect() {
        const doc=canvas.ownerDocument, placeholder=doc.createComment("gear preview");
        const overlay=doc.createElement("dialog"), tools=doc.createElement("div");
        const title=doc.createElement("strong");
        title.textContent=canvas.dataset.geometry==="illustrative"?"Illustration · approximate shape":canvas.dataset.surface==="local"?"Game model · approximate finish":"Game model · approximate finish";
        overlay.setAttribute("aria-label","Inspect gear");
        overlay.style.cssText="width:min(960px,88vw);background:#101925;color:#eaf3fa;border:1px solid #3a556b;border-radius:16px;padding:14px;box-shadow:0 24px 90px #000c";
        tools.style.cssText="display:flex;align-items:center;gap:8px;flex-wrap:wrap;padding:0 0 12px";
        title.style.cssText="margin-right:auto;font:600 14px system-ui";
        tools.append(title);
        const action=(text,fn)=>{
          const button=doc.createElement("button");
          button.type="button";button.textContent=text;
          button.style.cssText="background:#192b3e;color:#b5f7ff;border-radius:8px;border:1px solid #416179;padding:7px 12px;cursor:pointer";
          button.onclick=fn;tools.append(button);
        };
        action("−",()=>this.scale(-.2));
        const view=(y,p)=>{yaw=y;pitch=p;panX=panY=0;zoom=1;redraw();};
        action("Side",()=>view(0,0));
        action("Reverse",()=>view(Math.PI,0));
        action("Top",()=>view(0,Math.PI/2));
        action("Reset view",this.reset);
        action("+",()=>this.scale(.2));
        action("Close",()=>overlay.close());
        const original=canvas.style.cssText;
        canvas.replaceWith(placeholder);
        const hint=doc.createElement("div");
        hint.textContent="Drag to rotate · Shift + drag to pan · Scroll to zoom · Esc to close";
        hint.style.cssText="font:13px system-ui;color:#acc7db;padding-top:8px";
        overlay.append(tools,canvas,hint);
        doc.body.append(overlay);
        canvas.style.cssText+=";display:block;width:100%;max-height:72vh;object-fit:contain;touch-action:none;cursor:grab;border-radius:10px;background:radial-gradient(ellipse,#2a4158,#091321)";
        canvas.width=1280;canvas.height=Math.round(1280*height/width);
        canvas.onwheel=e=>{e.preventDefault();this.scale(e.deltaY>0?-.1:.1);};
        overlay.onclose=()=>{
          canvas.onwheel=null;
          canvas.style.cssText=original;canvas.width=width;canvas.height=height;
          placeholder.replaceWith(canvas);overlay.remove();redraw();
        };
        overlay.showModal();canvas.focus();redraw();
      },
      highlight(slot) { focus = slot; redraw(); },
      scale(step) { zoom = Math.min(5,Math.max(.6,zoom+step)); redraw(); },
      reset() { panX=panY=0; yaw = -.28; pitch = .24; zoom = 1; focus = ""; redraw(); }
    };
  }

  window.gearTurntable = turntable;
  window.bindWillowGearPreview = function ({api, dialog, form, host, model, game, fields, fieldHost, guidedHost, getValues, item}) {
    const {el, btn} = window.StudioAPI;
    const lifecycle = new AbortController();
    const {signal} = lifecycle;
    const card = host.querySelector("#bl1GearPreviewCard"), status = host.querySelector("[role=status]");
    const canvas = el("canvas", "", "willow-model", {width:820, height:490, tabIndex:0,
      "aria-label":"Gear model. Drag or use arrow keys to rotate."});
    const viewer = turntable(canvas, game);
    const tools = el("div","","willow-tools");
    tools.append(btn("−",()=>viewer.scale(-.2),"ghost",{"aria-label":"Zoom out"}),
      btn("Reset view",viewer.reset),btn("+",()=>viewer.scale(.2),"ghost",{"aria-label":"Zoom in"}));
    const modelArea = el("div");
    modelArea.hidden = true;
    tools.append(btn("Inspect 3D",()=>viewer.inspect()));
    modelArea.append(canvas, tools, el("p","Drag to rotate · Focus a part to highlight it","muted tiny"));
    const info = el("div"), stats = el("dl","","gear-preview-stats"), note = el("p","","muted tiny");
    const details = el("details");
    const approximate=el("div");
    approximate.hidden=true;
    let sketch;
    card.className="";
    const itemCardHost = el("div", "", "willow-item-card");
    const inspect3d = btn("Inspect 3D", () => {
      modelArea.hidden = false;
      viewer.inspect();
      if (!canvas.dataset.surface && window.gearSketch) {
        approximate.hidden = false;
      }
    }, "ghost");
    card.replaceChildren(itemCardHost, inspect3d, modelArea, approximate, info, stats, note, details);
    modelArea.hidden = true;
    approximate.hidden = true;
    const help = document.getElementById("partsHelp"), advancedHelp = help.textContent;
    const initial = fields.map(f=>f.input.value);
    const modes = el("div","","part-modes willow-tools");
    const guided = btn("Guided",()=>switchMode(false)), advanced = btn("Advanced",()=>switchMode(true));
    modes.append(guided,advanced,btn("Reset edits",()=>{
      fields.forEach((f,i)=>f.input.value=initial[i]);
      switchMode(false);
      schedule();
    }));
    fieldHost.before(modes);
    const format = name => name.replaceAll("_"," ").replace(/([a-z])([A-Z])/g,"$1 $2");
    const choices = i => model.catalogs[model.fields[i].catalog] || [];
    const original = getValues();
    const clean = text => format(String(text).replace(/\s*\[\d+\]$/, "")
      .replace(/^(?:Title|Prefix|WeaponType|WT)_+/i, "")
      .replace(/^(?:Legendary|Unique)_+/i, "")).replace(/\s+/g, " ").trim();
    const categories = ["body", "grip|frontgrip", "barrel", "sight|scope", "stock|exhaust", "elemental|element", "accessory|accessories"];
    const weapon = model.fields[1].catalog === "WeaponTypes";
    function slotMixer(){
      switchMode(true);
      const panel=el("section","","ws-card");
      const source=el("select","","input",{"aria-label":"Part to repeat"});
      const targets=el("div","","form-grid");
      const status=el("p","","muted tiny",{role:"status"});
      const options=[];
      for(let i=6;i<fields.length;i++){
        const value=fields[i].value();
        if(value==="" || Number(value)===(weapon?131071:65535))continue;
        const asset=choices(i).find(o=>String(o.value)===String(value));
        source.add(new Option(model.fields[i].label+" · "+(asset?.label || value),i));
      }
      const replace=btn("Replace selected slots",()=>{
        const from=fields[+source.value];
        for(const [i,input] of options)if(input.checked)fields[i].input.value=from.input.value;
        form.dispatchEvent(new Event("input",{bubbles:true}));
        switchMode(true);schedule();
      },"cyan");
      function update(){
        const selected=options.filter(([,input])=>input.checked);
        replace.disabled=!selected.length;
        status.textContent=selected.length ? "Replaces "+selected.map(([i])=>model.fields[i].label).join(", ")+". Save as a new item to keep the original." :
          "Choose the slots to replace. The game may remove items with repeated parts or parts in the wrong slot.";
      }
      function draw(){
        targets.replaceChildren();options.length=0;
        for(let i=6;i<fields.length && source.value;i++){
          if(i===+source.value || fields[i].value()===fields[+source.value].value())continue;
          const input=el("input","","",{type:"checkbox"});
          const label=el("label",model.fields[i].label+" · "+(fields[i].input.value || "Empty"));
          label.prepend(input);targets.append(label);
          input.onchange=update;options.push([i,input]);
        }
        update();
        if(!source.value)status.textContent="Add a part first.";
      }
      source.onchange=draw;
      draw();
      panel.append(el("h3","Repeat a part across slots"),source,targets,status,replace);
      guidedHost.replaceChildren(panel);
      guidedHost.classList.remove("hidden");
      fieldHost.classList.add("hidden");
    }
    modes.append(btn("Mix slots",slotMixer));
    function comparisonPanel(slots) {
      const panel = el("details","","willow-compare");
      const picker = el("select","","input",{"aria-label":"Compare slot"});
      const metric = el("select","","input",{"aria-label":"Compare stat"});
      const order = btn("Highest first",()=>{descending=!descending;render();});
      const controls = el("div","","willow-compare-controls");
      const hint = el("p","","muted tiny",{role:"status"});
      const list = el("div","","willow-compare-list");
      let data, descending = true, request = 0;
      for (const slot of slots) picker.add(new Option(slot.name,String(slot.i)));
      controls.append(picker,metric,order);
      panel.append(el("summary","Compare parts before applying"),controls,hint,list);
      const selected = ()=>slots[picker.selectedIndex];
      function render() {
        list.replaceChildren();
        if (!data) return;
        const slot = selected(), name = metric.value;
        const base = data.known ? data.current[name] : null;
        const number = n=>n.toLocaleString(undefined,{maximumFractionDigits:2});
        const sorted = [...data.options].sort((a,b)=>{
          const x=a.stats?.[name], y=b.stats?.[name];
          if (x==null || y==null) return Number(x==null)-Number(y==null);
          return descending ? y-x : x-y;
        });
        order.textContent = descending ? "Highest first" : "Lowest first";
        order.disabled = !name;
        hint.textContent = (base!=null ? "Current estimate · "+number(base)+". " : "No current estimate. ")+
          "Only "+slot.name.toLowerCase()+" changes. Select a row to try it. Special effects and conditional bonuses are not included."+
          (game==="aodk" ? " Based on Borderlands 2." : "");
        const labels = new Map(slot.options.map(o=>[o.value,clean(o.label)]));
        for (const option of sorted) {
          const active = String(option.value)===slot.select.value;
          const amount = option.stats?.[name];
          const row = btn("",()=>{
            if (active) return;
            slot.select.value=String(option.value);
            slot.select.dispatchEvent(new Event("input",{bubbles:true}));
          },"ghost willow-choice",{"aria-pressed":String(active)});
          row.append(el("span",labels.get(option.value)),el("strong",amount==null?"No estimate":number(amount)));
          const change = amount!=null && base!=null ? +(amount-base).toFixed(2) : null;
          row.append(el("span",active?"Current":change==null?"":(change>0?"+":"")+number(change),"gear-preview-delta"));
          list.append(row);
        }
      }
      let pending;
      async function update() {
        const id=++request;
        clearTimeout(pending);
        data=null;list.replaceChildren();
        if (!panel.open || signal.aborted) return;
        hint.textContent="Comparing parts…";
        const slot=selected();
        viewer.highlight(model.fields[slot.i].label);
        try {
          const result=await api("/api/willow/compare_parts",{body:{game:game==="aodk"?"bl2":game,
            code:model.code,values:getValues(),slot:slot.i,candidates:slot.options.map(o=>o.value)}});
          if (id!==request || signal.aborted || !panel.isConnected) return;
          if (!result.ok) throw new Error(result.error || "Comparison unavailable.");
          data=result;
          const names = [...new Set([result.current,...result.options.map(o=>o.stats)].flatMap(stats=>Object.keys(stats||{})))];
          const previous=metric.value;
          metric.replaceChildren(...names.map(name=>new Option(format(name),name)));
          const varies=name=>new Set(result.options.map(o=>o.stats?.[name]).filter(v=>v!=null)).size>1;
          metric.value=names.includes(previous)?previous:names.find(varies)||names[0]||"";
          render();
        } catch (error) {
          if (id===request && !signal.aborted) hint.textContent=error.message;
        }
      }
      panel.ontoggle=update;
      picker.onchange=update;
      metric.onchange=render;
      for (const event of ["input","change"]) panel.addEventListener(event,e=>e.stopPropagation());
      panel.refresh=()=>{
        if (!panel.open) return;
        ++request; clearTimeout(pending);
        list.replaceChildren(); hint.textContent="Updating comparison…";
        pending=setTimeout(update,180);
      };
      panel.dispose=()=>{++request;clearTimeout(pending);};
      return panel;
    }
    let comparison;
    function switchMode(raw) {
      comparison?.dispose();
      comparison=null;
      guided.className = "btn "+(raw?"ghost":"cyan");
      advanced.className = "btn "+(raw?"cyan":"ghost");
      fieldHost.classList.toggle("hidden",!raw);
      guidedHost.classList.toggle("hidden",raw);
      guidedHost.replaceChildren();
      help.textContent = raw ? advancedHelp+" Mixing item families or DLC can make gear disappear in game." :
        "Changing the level keeps everything in step. Suggested parts match this kind of gear. Some special rolls may still be restricted by the game.";
      if (game==="aodk") help.textContent += " The preview and stats come from Borderlands 2 and can differ in Dragon Keep.";
      if (raw) return;
      const grid = el("div","","form-grid");
      const level = el("input","","input",{type:"number",min:1,max:({tps:70,aodk:35})[game] || 90,required:true,value:fields[4].value()});
      const label = el("label","Gear level");
      level.oninput = () => fields[4].input.value = fields[5].input.value = level.value;
      label.append(level); grid.append(label);
      guidedHost.append(grid);
      const type = choices(1).find(o=>String(o.value)===original[1])?.path || "";
      const familyName = path => path.split(".")[0].toLowerCase().replace("_cork_", "_");
      const family = familyName(type);
      if (fields[1].value() !== original[1] || fields[0].value() !== original[0]) {
        guidedHost.append(el("p","The item type or DLC changed. Reset edits to get part suggestions back.","muted"));
        return;
      }
      const slots=[];
      for (let i=6; i<=13; i++) {
        const field = fields[i], current = field.value();
        const asset = choices(i).find(o=>String(o.value)===original[i])?.path;
        const category = asset?.split(".").slice(0,-1).join(".");
        const allowed = new RegExp("^("+categories[i-6]+")$", "i");
        const options = choices(i).filter(o=>{
          if (!o.path) return false;
          if (!weapon || i === 13) return category ? o.path.startsWith(category+".") : family && familyName(o.path)===family;
          return family && familyName(o.path) === family && allowed.test(o.path.split(".")[1]);
        });
        if (!options.length) continue;
        const select = el("select","","input");
        if (!options.some(o=>String(o.value)===current)) select.add(new Option("Keep · "+(clean(field.input.value)||"None"),current));
        for (const o of options) select.add(new Option(clean(o.label), String(o.value)));
        select.value = current;
        select.oninput = () => field.input.value = field.choices.names.get(select.value) ?? select.value;
        select.onfocus = () => viewer.highlight(model.fields[i].label);
        select.onblur = () => viewer.highlight("");
        const slotName = !weapon && category ? format(category.split(".").pop()) : model.fields[i].label;
        const slot = el("label",slotName);
        slot.append(select); grid.append(slot);
        if (options.length>1) slots.push({i,name:slotName,options,select});
      }
      if (slots.length) {
        comparison=comparisonPanel(slots);
        guidedHost.append(comparison);
      }
    }
    fields.forEach((f,i)=>{
      f.input.onfocus=()=>viewer.highlight(model.fields[i].label);
      f.input.onblur=()=>viewer.highlight("");
    });
    switchMode(false);
    let timer, version = 0, signature = "", baseline;
    const load = (values,previous) => api("/api/willow/gear_preview",{body:{game:game==="aodk"?"bl2":game,code:model.code,values,previous}});
    const first = load(original,"").catch(()=>null);
    async function refresh(start=false) {
      const id = ++version;
      try {
        const result = await (start ? first : load(getValues(),signature));
        baseline = (await first)?.stats;
        if (signal.aborted || !dialog.open || id!==version) return;
        if (!result?.ok) throw new Error(result?.error || "Preview unavailable for these parts.");
        signature = result.signature;
        viewer.set({...result,rarity:item?.rarity});
        const parts = result.parts;
        if (window.StudioUI?.renderItemCard) {
          itemCardHost.replaceChildren(window.StudioUI.renderItemCard({
            ...item,
            name: parts.Title || item?.name || parts.Type,
            manufacturer: parts.Maker || item?.manufacturer,
            type_name: parts.Type || item?.type_name || item?.item_type,
            rarity: item?.rarity,
            level: result.level ?? item?.level,
            parts: Object.entries(parts).filter(([slot, value]) => value && !["Title","Maker","Type"].includes(slot))
              .map(([slot, value]) => ({ name: slot + " · " + value })),
          }, game));
        }
        info.replaceChildren(el("strong",clean(parts.Title || parts.Type || "Equipment"),"gear-preview-name"));
        status.textContent = ["Lv "+result.level,parts.Maker,game==="tps"?"TPS":game==="aodk"?"Based on Borderlands 2":"BL2"].filter(Boolean).join(" · ");
        stats.replaceChildren();
        for (const [name,value] of Object.entries(result.stats)) {
          const row = el("div","","gear-preview-stat"), amount = el("dd",value.toLocaleString());
          const diff = +(value - baseline?.[name]).toFixed(2);
          if (diff) amount.append(el("span",(diff>0?"+":"")+diff,"gear-preview-delta"));
          row.append(el("dt",format(name)),amount); stats.append(row);
        }
        note.textContent = [
          stats.children.length ? "Estimates leave out skills, conditional bonuses and special effects." : "No stats are available for this gear.",
          modelArea.hidden ? (result.reason || "3D model not available")+". Part-based illustration uses estimated geometry." : (result.shared_model?"Similar model · ":"")+(canvas.dataset.surface==="local"?"Game texture · approximate finish.":"Approximate finish."),
          result.missing.length ? "Some stats missing · "+result.missing.join(", ") : ""
        ].join(" ");
        details.replaceChildren(el("summary","Current parts"));
        for (const [slot,path] of Object.entries(parts)) {
          const row = el("p",slot+" · "+format(path),"muted tiny",{tabindex:0,title:"Focus or hover to highlight this part"});
          row.onmouseenter=()=>viewer.highlight(slot);
          row.onmouseleave=()=>viewer.highlight("");
          row.onfocus=()=>viewer.highlight(slot);
          row.onblur=()=>viewer.highlight("");
          details.append(row);
        }
      } catch (err) {
        if (signal.aborted || id!==version) return;
        status.textContent = "Choose a part from the list or enter a valid ID.";
        signature = ""; modelArea.hidden = true; approximate.hidden = true;
        info.replaceChildren(); stats.replaceChildren(); details.replaceChildren(); note.textContent = err.message;
      }
    }
    function schedule() {
      comparison?.refresh();
      clearTimeout(timer); version++;
      status.textContent = "Updating…";
      timer = setTimeout(()=>refresh(),180);
    }
    form.addEventListener("input",schedule,{signal});
    form.addEventListener("change",schedule,{signal});
    dialog.addEventListener("close",()=>{comparison?.dispose();clearTimeout(timer); lifecycle.abort();},{once:true});
    status.textContent = "Reading equipment…";
    refresh(true);
  };
})();


