"use strict";

window.StudioUI = window.StudioUI || {};

window.StudioUI.createGearWorkbench = function createGearWorkbench(container, ctx, options = {}) {
  const {
    el, btn, api, escapeHtml, bagLabel, normalizeBag, rarityTone,
    modalPrompt, confirmBox, GEAR_TIERS,
  } = window.StudioAPI;

  const cfg = {
    game: ctx.state.game,
    extraColLabel: options.extraColLabel || "",
    showExtraCol: !!options.showExtraCol,
    codeColLabel: options.codeColLabel || "Code",
    favoriteLabel: options.favoriteLabel || "Favorite",
    copyLabel: options.copyLabel || "Copy code",
    note: options.note || "",
    hasLibrary: !!options.hasLibrary,
    libraryEndpoint: options.libraryEndpoint || "",
    libraryTitle: options.libraryTitle || "Item catalog",
    librarySource: options.librarySource || "",
    onAddGear: options.onAddGear || null,
    libraryLevelInput: !!options.libraryLevelInput,
    hasBl1Build: !!options.hasBl1Build,
    hasBl1Locker: !!options.hasBl1Locker,
    hasBankCapacity: !!options.hasBankCapacity,
    onStoreLocker: options.onStoreLocker || null,
    isWonderlands: options.isWonderlands || false,
    hasVaultShelf: !!options.hasVaultShelf,
    hasProvenanceGuard: !!options.hasProvenanceGuard,
    onPinShelf: options.onPinShelf || null,
  };

  const provenance = cfg.hasProvenanceGuard
    ? window.StudioUI.createProvenanceGuard(ctx, cfg.game)
    : null;

  const oak = ["bl3","ttwl"].includes(cfg.game);
  const willow = ["bl1","bl2","tps","aodk"].includes(cfg.game);
  const grouped = oak || cfg.game === "bl4";
  const rack = bag => ["wall","gun_rack"].includes(bag);
  const writable = bag => !rack(bag) && !(oak && bag === "equipped");
  const supportsMarks = () => cfg.game==="bl1" ? currentBag==="backpack" && ctx.state.summary?.enhanced : willow ? currentBag==="backpack" && ctx.state.kind==="character" : !oak || ctx.state.kind !== "profile" || (cfg.isWonderlands && currentBag === "bank");
  const selectable = it => !oak || it.bag !== "equipped" || (it.enabled && !!it.code);
  let items = [];
  let bags = ctx.state.bags.length ? [...ctx.state.bags] : ["backpack"];
  let currentBag = ctx.state.bag || bags[0] || "backpack";
  let focusItem = null;
  let checkedSet = new Set();
  let filterText = "";
  let sortBy = "index";
  let requestSeq = 0;


  function rootShortcuts() {
    root.addEventListener("keydown", async event=>{
      if (!(event.ctrlKey || event.metaKey) || event.altKey || event.shiftKey || event.repeat ||
          event.target.closest("input,textarea,select,[contenteditable]") || !ctx.state.ready) return;
      if (event.key.toLowerCase()==="c" && !String(window.getSelection()) && navigator.clipboard?.writeText) {
        const indexes = new Set(selectedIndexes());
        const codes = items.filter(it=>normalizeBag(it.bag)===currentBag && indexes.has(it.index))
          .map(it=>it.code||it.serial).filter(Boolean);
        if (!codes.length) return;
        event.preventDefault();
        try {
          await navigator.clipboard.writeText(codes.join("\n"));
          ctx.status("Copied "+codes.length+" item code(s)");
        } catch(error) {ctx.showError(error);}
      }
    });
    root.addEventListener("paste",event=>{
      if (event.target.closest("input,textarea,select,[contenteditable]") || !ctx.state.ready ||
          !hasCap("paste_codes") || !writable(currentBag)) return;
      const text=event.clipboardData?.getData("text/plain")?.trim();
      if (!text || !/^(?:BL[123]\(|BLOZ\(|TPS\(|BPS\(|WL\(|TTWL\(|@U|gd_|dlc\d+_gd_)/i.test(text)) return;
      event.preventDefault();
      importGear(text).catch(ctx.showError);
    });
  }

  // Build DOM
  container.replaceChildren();
  const root = el("div", "", "gw-root");
  rootShortcuts();

  // Top bar: bags + count + sibling profile
  const topBar = el("div", "", "gw-top");
  const bagTabsEl = el("div", "", "bag-tabs");
  const capChip = el("span", "0 items", "cap-chip");
  const siblingBtn = btn("Open account profile", () => ctx.openSiblingProfile().catch(ctx.showError), "ghost hidden");
  topBar.append(bagTabsEl, capChip, siblingBtn);

  const noteEl = el("p", cfg.note, "items-note muted tiny");
  if (!cfg.note) noteEl.classList.add("hidden");

  // Action clusters
  const actionBar = el("div", "", "gw-actions");
  const filterRow = el("div", "", "filter-row");
  const filterInput = el("input", "", "input", { type: "search", placeholder: "Filter by name, type, manufacturer, or code…" });
  const sortSelect = el("select", "", "input select");
  for (const [val, label] of [
    ["index", "Sort: Slot"],
    ["reverse", "Sort: Newest slot first"],
    ["level", "Sort: Level (High → Low)"],
    ["rarity", "Sort: Rarity"],
    ["name", "Sort: Name (A → Z)"],
    ["type", "Sort: Type"],
  ]) {
    sortSelect.add(new Option(label, val));
  }
  const stateFilter = el("select","","input",{"aria-label":"Gear filter"});
  stateFilter.onchange = ()=>{checkedSet.clear();renderTable();};
  filterInput.addEventListener("input", () => {
    filterText = filterInput.value.trim().toLowerCase();
    checkedSet.clear();
    renderTable();
  });
  sortSelect.addEventListener("change", () => { sortBy = sortSelect.value; renderTable(); });
  filterInput.setAttribute("aria-label","Search this bag by item, type, manufacturer or code");
  sortSelect.setAttribute("aria-label","Sort this bag");
  const clearFilter = btn("Clear filters", () => {
    stateFilter.value = filterInput.value = filterText = "";
    checkedSet.clear();
    renderTable();
    filterInput.focus();
  }, "ghost");
  filterRow.append(filterInput, sortSelect);
  if (oak || willow) {
    filterRow.classList.add("oak-filters");
    filterRow.append(stateFilter);
  }

  clearFilter.hidden = true;
  filterRow.append(clearFilter);
  // Split body: list + visual item card inspector
  const split = el("div", "", "gw-split");
  const tableWrap = el("div", "", "table-wrap");
  const table = el("table", "", "items-table");
  const thead = el("thead");
  const headRow = el("tr");
  const chkAll = el("input", "", "", { type: "checkbox", "aria-label": "Select all visible items" });
  const thChk = el("th", "", "check");
  thChk.append(chkAll);
  const thExtra = el("th", cfg.extraColLabel, cfg.showExtraCol ? "" : "hidden");
  headRow.append(
    thChk,
    el("th", "#"),
    el("th", "Lv"),
    thExtra,
    el("th", "Item"),
    el("th", "Type"),
    el("th", "Mfr"),
    el("th", options.openBuilder ? "Build" : cfg.codeColLabel)
  );
  thead.append(headRow);
  const tbody = el("tbody");
  table.append(thead, tbody);
  tableWrap.append(table);

  // Inspector card
  const inspector = el("aside", "", "gw-inspector");
  split.append(tableWrap, inspector);

  root.append(topBar, noteEl, actionBar, filterRow, split);
  container.append(root);

  chkAll.addEventListener("change", () => {
    const vis = getVisibleItems();
    checkedSet.clear();
    if (chkAll.checked) vis.filter(selectable).forEach((it) => checkedSet.add(it.index));
    renderTable();
  });

  function hasCap(key) {
    const c = ctx.state.caps || {};
    return c[key] !== false && c[key] !== undefined ? !!c[key] : false;
  }

  function selectedIndexes() {
    if (checkedSet.size) return [...checkedSet];
    if (focusItem && selectable(focusItem)) return [focusItem.index];
    return [];
  }

  async function warnBl4Items(ops) {
    if (cfg.game !== "bl4") return true;
    const codes = [];
    for (const row of ops.import_items || []) if (row?.code) codes.push(row.code);
    if(ops.part_edit){
      const draft=await api("/api/item_draft",{body:{game:"bl4",code:ops.original_code,edit:ops.part_edit}});
      if(!draft.ok || !draft.code)throw Error(draft.error||"Review the selected parts.");
      codes.push(draft.code);
    }
    if (ops.add) codes.push(ops.add);
    if (ops.replace_code) codes.push(ops.replace_code);
    if (!codes.length) return true;
    const reports = [];
    for (const code of codes) {
      const report = await api("/api/provenance", { body: { action: "inspect", game: "bl4", code } });
      if (report?.verdict && report.verdict !== "obtainable") reports.push(report);
    }
    if (!reports.length) return true;
    const blocked = reports.filter((row) => row.verdict === "unreadable");
    const detail = reports.map((row) => `• ${row.summary || row.code}`).join("\n");
    if (blocked.length) {
      await modalPrompt("Item code refused", detail, "", { input: false });
      return false;
    }
    return confirmBox("Apply this Borderlands 4 item anyway?",
      "Studio found a validity warning. The game can park a rejected item in unknown_items.\n\n" + detail);
  }

  async function runItemOps(ops) {
    if (!await warnBl4Items(ops)) return { ok: false, error: "Item change cancelled." };
    const res = await ctx.applyItems({ bag: currentBag, ...ops });
    if (res?.ok) {
      checkedSet.clear();
      if (ops.equip_slot != null || ops.unequip) stateFilter.value = "";
      await load();
    }
    return res;
  }

  async function wholeNumber(title, body, initial, min, max) {
    const text = await modalPrompt(title, body+" Enter a whole number from "+min+" to "+max+".", String(initial));
    if (text == null) return null;
    if (/^\d+$/.test(text.trim()) && Number(text)>=min && Number(text)<=max) return Number(text);
    await modalPrompt("Invalid value","Use a whole number from "+min+" to "+max+".","",{input:false});
    return null;
  }

  function bagScope() {
    const total = items.filter(it=>normalizeBag(it.bag)===currentBag && selectable(it)).length;
    const hidden = total-getVisibleItems().filter(selectable).length;
    return "All "+total+" items in "+bagLabel(currentBag)+(hidden>0?" including "+hidden+" hidden by filters":"")+".";
  }

  async function importGear(text,filename="",seq=requestSeq,bag=currentBag) {
    if (seq!==requestSeq || bag!==currentBag) return;
    const parsed = await api("/api/parse_import",{body:{game:cfg.game,text,filename,bag}});
    if (!parsed.items?.length) throw Error(parsed.error || "No valid item codes found.");
    const entries = parsed.items.map(item=>({...item,bag}));
    const redirected = parsed.items.some(item=>normalizeBag(item.bag)!==bag);
    if ((redirected || entries.length>1 || filename) && !await confirmBox("Import into "+bagLabel(bag)+"?",
      "Add "+entries.length+" item(s). Existing items stay in place."+(redirected?" This replaces the bag saved in the file.":""))) return;
    if (seq!==requestSeq || currentBag!==bag || ctx.state.game!==cfg.game) return;
    await runItemOps({bag,import_items:entries});
  }

  async function editBonuses(title){
    const seq=requestSeq, bag=currentBag, indexes=selectedIndexes();
    if(!indexes.length)throw Error("Select gear first.");
    const data=await api("/api/item_bonuses?game="+encodeURIComponent(cfg.game));
    if(seq!==requestSeq || bag!==currentBag)return;
    const dialog=el("dialog","","gear-donor",{"aria-label":title});
    const mode=el("select","","input",{"aria-label":"Bonus action"});
    for(const [id,label] of [["append","Add one per item"],["replace","Replace existing bonuses"],["remove","Remove existing bonuses"]])
      mode.add(new Option(label,id));
    const search=el("input","","input",{type:"search",placeholder:"Find by effect or class","aria-label":"Find bonus"});
    const choices=el("select","","input",{"aria-label":"Gear bonus",size:8});
    const note=el("p","","muted tiny");
    const submit=btn("Apply to selection",()=>dialog.close("apply"),"cyan");
    function draw(){
      const q=search.value.toLowerCase().trim().split(/\s+/);
      const remove=mode.value==="remove";
      search.hidden=choices.hidden=remove;
      const previous=choices.value;
      choices.replaceChildren();
      for(const [id,path] of Object.entries(data.options)){
        const name=path.split(".").pop().replace(/^GPart_/,"").replace(/_/g," ").replace(/([a-z])([A-Z])/g,"$1 $2");
        if(!q.every(s=>(id+" "+name+" "+path).toLowerCase().includes(s)))continue;
        const option=new Option(name+" ["+id+"]",id);
        option.title=path;
        choices.add(option);
      }
      choices.value=previous;
      submit.disabled=!remove && !choices.value;
      note.textContent=remove?"Removes all known bonuses from the selected items.":choices.length+" choices. Check in game that the bonus works on your item and class.";
    }
    search.oninput=mode.onchange=draw;
    choices.onchange=()=>{submit.disabled=!choices.value;};
    const actions=el("div","","cluster");
    actions.append(btn("Cancel",()=>dialog.close(),"ghost"),submit);
    dialog.append(el("h3",title+" / "+indexes.length+" selected in "+bagLabel(bag)),
      el("p","Item parts, levels, Mayhem and rerolls stay the same. Items that can't take a bonus are skipped.","muted"),
      mode,search,choices,note,actions);
    document.body.append(dialog);
    try{
      draw();
      const closed=new Promise(resolve=>dialog.addEventListener("close",resolve,{once:true}));
      dialog.showModal();
      await closed;
      if(dialog.returnValue!=="apply" || seq!==requestSeq || bag!==currentBag || ctx.state.game!==cfg.game)return;
      await runItemOps({bag,indexes,bonus_edit:{mode:mode.value,index:Number(choices.value)}});
    }finally{dialog.remove();}
  }

  async function copyFromSave() {
    const seq=requestSeq, bag=currentBag;
    const stale=()=>seq!==requestSeq || bag!==currentBag || ctx.state.game!==cfg.game;
    const picked=await api("/api/dialog/open",{body:{title:"Copy gear from a "+cfg.game.toUpperCase()+" save or profile",
      patterns:[["Save or profile","*.sav;*.bin;*.dat;*.wsg"]]}});
    if (!picked.path || stale()) return;
    const params=new URLSearchParams({game:cfg.game,path:picked.path,user_id:ctx.getUserId()||""});
    const data=await api("/api/items?"+params);
    if(stale())return;
    const all=data.items||[];
    const records=all.filter(it=>it.code || it.serial);
    if(data.error || !records.length)throw Error(data.error || "No gear found to copy. Choose a save from the same game.");
    const dialog=el("dialog","","gear-donor",{"aria-label":"Copy gear from save"});
    const query=el("input","","input",{type:"search",placeholder:"Find by name, level or code","aria-label":"Find donor gear"});
    const source=el("select","","input",{"aria-label":"Source bag"});
    source.add(new Option("All source bags",""));
    for(const key of new Set(records.map(it=>normalizeBag(it.bag))))source.add(new Option(bagLabel(key),key));
    const list=el("div","","donor-list"), selected=new Set();
    const submit=btn("Copy selected",()=>dialog.close("copy"));
    const note=el("span","","muted",{role:"status"});
    let visible=[];
    function count(){
      submit.disabled=!selected.size;
      note.textContent=selected.size+" selected in total / "+visible.length+" shown";
    }
    function render(){
      const term=query.value.trim().toLowerCase();
      visible=records.filter(it=>(!source.value || normalizeBag(it.bag)===source.value) &&
        [it.name,it.item_type,it.level,it.code||it.serial].join(" ").toLowerCase().includes(term));
      list.replaceChildren();
      for(const it of visible){
        const row=el("label"), check=el("input","","",{type:"checkbox"});
        check.checked=selected.has(it);
        check.onchange=()=>{if(check.checked)selected.add(it);else selected.delete(it);count();};
        row.append(check,el("span",it.name || it.item_type || (it.code||it.serial).slice(0,40)),
          el("small",bagLabel(normalizeBag(it.bag))+" / Lv "+(it.level??"?")));
        list.append(row);
      }
      count();
    }
    query.oninput=source.onchange=render;
    const filters=el("div","","cluster"), actions=el("div","","cluster");
    filters.append(source,query,btn("Select shown",()=>{visible.forEach(it=>selected.add(it));render();}),
      btn("Clear all",()=>{selected.clear();render();},"ghost"));
    actions.append(note,btn("Cancel",()=>dialog.close(),"ghost"),submit);
    dialog.append(el("h3","Copy into "+bagLabel(bag)),el("p",picked.path,"muted tiny"),
      el("p","Adds copies to the save you have open. The other save is not changed. "+(all.length-records.length)+" unavailable.","muted"),
      filters,list,actions);
    document.body.append(dialog);
    try {
      render();
      const closed=new Promise(resolve=>dialog.addEventListener("close",resolve,{once:true}));
      dialog.showModal();
      await closed;
      if(dialog.returnValue!=="copy" || !selected.size || stale())return;
      await runItemOps({bag,import_items:records.filter(it=>selected.has(it)).map(it=>({bag,code:it.code||it.serial}))});
    } finally {dialog.remove();}
  }

  async function exportGear(scope) {
    const indexes=new Set(selectedIndexes());
    const locker=cfg.game==="bl1" && scope.startsWith("locker-");
    if(locker)scope=scope.slice(7);
    const native=scope.startsWith("willow-");
    if(native)scope=scope.slice(7);
    if(scope==="auto") scope=checkedSet.size?"selected":"visible";
    const chosen = (scope==="visible" ? getVisibleItems() :
      items.filter(it=>normalizeBag(it.bag)===currentBag && (scope==="bag" || indexes.has(it.index))))
      .filter(it=>it.code || it.serial);
    if (!chosen.length) throw Error("None of the selected gear can be exported.");
    const picked = await api("/api/dialog/save",{body:{title:"Export "+chosen.length+" items from "+bagLabel(currentBag),
      ext:locker?".wtl":".txt", patterns:locker?[["WillowTree Locker","*.wtl"],["Locker XML","*.xml"]]:native?[["WillowTree gear","*.txt"]]:[["Text","*.txt"],["CSV","*.csv"],["XML","*.xml"],["Studio gear","*.json"]]}});
    if (!picked.path) return;
    const format = picked.path.split(".").pop().toLowerCase();
    if(locker && !["wtl","xml"].includes(format))throw Error("Choose WTL or XML for WillowTree Locker.");
    if (!locker && !["txt","csv","xml","json"].includes(format)) throw Error("Choose TXT, CSV, XML or JSON.");
    if(native && (format!=="txt" || chosen.some(it=>!it.gear_text)))throw Error("This export needs complete Borderlands 1 items and a .txt file name.");
    const result = native ? {ok:true,text:chosen.map(it=>it.gear_text.trimEnd()).join("\r\n\r\n")+"\r\n"} : await api("/api/export_text",{body:{game:cfg.game,items:chosen.map(it=>({
      code:it.code||it.serial,name:it.name,bag:it.bag,level:it.level})),format:locker && format==="xml"?"locker_xml":format}});
    if (!result.ok) throw Error(result.error || "Cannot export gear.");
    const written = await api("/api/io/write",{body:{path:picked.path,text:result.text}});
    if (!written.ok) throw Error(written.error || "Could not write gear.");
    ctx.status("Exported "+chosen.length+" items to "+picked.path);
  }

  function buildActionBar() {
    const maxLevel = oak ? 127 : cfg.game==="bl1" ? 69 : cfg.game==="bl4" ? 70 : 100;
    actionBar.replaceChildren();
    const isWall = rack(currentBag);
    const ready = ctx.state.ready;
    if (oak || willow) {
      const previous = stateFilter.value;
      stateFilter.replaceChildren(new Option("All gear",""));
      if (currentBag==="equipped") stateFilter.append(new Option("Empty slots","empty"),new Option("Locked slots","locked"));
      if (currentBag==="backpack") stateFilter.append(new Option("Equipped","equipped"),new Option("Unequipped","spare"));
      if (supportsMarks() && !isWall) stateFilter.append(new Option(cfg.game==="bl1"?"Locked":"Favorites","favorite"),new Option("Junk","junk"));
      if (oak && !isWall) stateFilter.append(new Option("Rerolled","rerolled"));
      if ([...stateFilter.options].some(o=>o.value===previous)) stateFilter.value=previous;
      stateFilter.classList.toggle("hidden",isWall || stateFilter.options.length<2);
    }
    const canImport = writable(currentBag);
    const canTransfer = canImport && bags.some(b=>b!==currentBag && writable(b));

    // Edit cluster
    const editCluster = el("div", "", "cluster");
    editCluster.dataset.moreGroup = "Add";
    editCluster.append(el("span", "Gear", "cluster-label"));
    if ((cfg.hasLibrary || cfg.onAddGear) && canImport) {
      const addGear = btn("Add gear", () => {
        if (cfg.onAddGear) return cfg.onAddGear();
        openGearLibrary();
      }, "cyan");
      addGear.title = cfg.game === "bl1"
        ? "Create gear, open the Locker, or add from Saved packs"
        : "Browse the item catalog and add named gear to this save";
      editCluster.append(addGear);
    }
    if (hasCap("paste_codes") && canImport) {
      const importBtn = btn("Import item codes", async () => {
        const text = await modalPrompt(
          "Add gear code(s)",
          cfg.game === "bl1" ? "Paste one or more WillowTree item blocks:" : "Paste one or more item codes (one per line):",
          "",
          { multiline: true }
        );
        if (!text || !text.trim()) return;
        await importGear(text).catch(ctx.showError);
      }, "ghost");
      importBtn.title = "Paste item codes when you already have them";
      editCluster.append(importBtn);
    }
    if (canImport && hasCap("parts_edit")) {
      if (oak || cfg.game==="bl4" || (willow && cfg.game!=="bl1")) {
        for(const kind of oak || cfg.game==="bl4"?["gear"]:["weapon","item"])
          editCluster.append(btn("New "+kind+"…",()=>scratch(kind).catch(ctx.showError),"cyan"));
      }
      editCluster.append(btn("Build from code…",async()=>{
        const code=await modalPrompt("Build from a code","Paste one item code to customize it before adding a copy.","",{multiline:true});
        if (code?.trim()) await openParts("",{code:code.trim(),name:"Custom gear"}).catch(ctx.showError);
      }));
    }
    if (cfg.hasBl1Build && !isWall) {
      if(canImport && currentBag==="backpack"){
        editCluster.append(btn("Create gear",()=>bl1Recipe(null,true).catch(ctx.showError),"cyan"));
        editCluster.append(btn("Weapon hybrids",()=>bl1Recipe().catch(ctx.showError)));
      }
      editCluster.append(btn("Advanced weapon…", () => openParts("weapon"), "ghost"));
      editCluster.append(btn("Advanced item…", () => openParts("item"), "ghost"));
    }
    if (cfg.hasLibrary && canImport) {
      const catalogBtn = btn("Item catalog…", () => openGearLibrary(), "ghost");
      catalogBtn.title = "Search named gear and add it to this save";
      editCluster.append(catalogBtn);
    }
    if (cfg.hasProvenanceGuard && provenance && !isWall) {
      editCluster.append(btn("Check item codes…", () => {
        const rows = items.filter((it) => normalizeBag(it.bag) === currentBag && selectable(it));
        const host = el("div", "", "guard-batch-host");
        inspector.replaceChildren(
          el("div", "Item check", "panel-label"),
          host
        );
        provenance.mountBatch(host, rows).catch(ctx.showError);
      }, "ghost"));
    }
    if (cfg.hasBankCapacity && currentBag === "bank") {
      editCluster.append(btn("Bank capacity…", async () => {
        const used = items.filter(it=>it.bag==="bank").length;
        const cap = await wholeNumber("Bank capacity",used+" slots in use.",ctx.state.summary?.bank_capacity || 12,Math.max(1,used),5000);
        if (cap != null) await runItemOps({bank_capacity:cap});
      }, "ghost"));
    }
    if (hasCap("duplicate") && !isWall) {
      editCluster.append(btn("Duplicate", async () => {
        const idxs = selectedIndexes();
        if (!idxs.length) return;
        await runItemOps({ indexes: idxs, duplicate: true });
      }, "ghost"));
    }
    if (!isWall && canImport) {
      const syncBtn = btn("Sync parts", async () => {
        const seq=requestSeq, path=ctx.state.working || ctx.state.selected?.path;
        const source = focusItem?.index;
        const targets = selectedIndexes().filter(index=>index!==source);
        if (source == null || !targets.length) {
          return modalPrompt("Sync parts", "Click a source item, then check the other items that should receive its parts.", "", {input:false});
        }
        const expected_codes=Object.fromEntries(items.filter(row=>row.index===source||targets.includes(row.index)).map(row=>[row.index,row.code||row.serial]));
        const name=focusItem.name || focusItem.label || "item "+source;
        if (!await confirmBox("Sync parts from "+name+"?", "Replace parts on "+targets.length+" other item(s) of the same family. Each keeps its level. You can undo the batch in Review."))return;
        if(seq!==requestSeq || path!==(ctx.state.working || ctx.state.selected?.path) || cfg.game!==ctx.state.game)return;
        await runItemOps({ sync_parts: true, source, indexes: targets, expected_codes });
      }, "ghost");
      syncBtn.title = "Copy parts from the focused item onto other selected items of the same family";
      editCluster.append(syncBtn);
    }
    if (hasCap("move_bag") && canTransfer) {
      editCluster.append(btn("Move…", () => promptMoveCopy("move"), "ghost"));
    }
    if (hasCap("copy_bag") && canTransfer) {
      editCluster.append(btn("Copy…", () => promptMoveCopy("copy"), "ghost"));
    }
    if (hasCap("remove") && canImport) {
      editCluster.append(btn("Remove", async () => {
        const idxs = selectedIndexes();
        if (!idxs.length) return;
        if (!(await confirmBox("Remove items?", `Remove ${idxs.length} selected item(s) from ${bagLabel(currentBag)}?`))) return;
        await runItemOps({ remove_indexes: idxs });
      }, "pink"));
    }
    if (editCluster.children.length > 1) actionBar.append(editCluster);

    // Level & Tier cluster
    if (!isWall && (hasCap("set_level") || hasCap("mass_level") || hasCap("match_level") || hasCap("mayhem"))) {
      const lvCluster = el("div", "", "cluster");
      lvCluster.dataset.moreGroup = "Levels";
      lvCluster.append(el("span", "Level", "cluster-label"));
      if (hasCap("set_level")) {
        lvCluster.append(btn("Set selected…", async () => {
          const idxs = selectedIndexes();
          if (!idxs.length) return modalPrompt("Select items", "Select one or more items first.", "", {input:false});
          const seq = requestSeq, bag = currentBag;
          const level = await wholeNumber("Set item level",idxs.length+" selected.",ctx.state.summary?.level || 1,1,maxLevel);
          if (level != null && seq === requestSeq && bag === currentBag && ctx.state.game === cfg.game)
            await runItemOps({indexes:idxs,set_level:level});
        }, "ghost"));
      }
      if (willow && currentBag==="backpack" && hasCap("set_level") && ctx.state.kind==="character") {
        lvCluster.append(btn("Sync equipped",async()=>{
          const level=Number(ctx.state.summary?.level),seq=requestSeq;
          const indexes=items.filter(it=>normalizeBag(it.bag)==="backpack" && it.equipped).map(it=>it.index);
          if (!indexes.length || !Number.isInteger(level) || level<1 || level>maxLevel)
            return modalPrompt("Sync equipped","Open a character with equipped items and a valid level.","",{input:false});
          if (await confirmBox("Sync equipped gear?","Set "+indexes.length+" equipped items to level "+level+". Spare items stay unchanged.") &&
              seq===requestSeq && currentBag==="backpack") await runItemOps({indexes,set_level:level});
        }));
      }
      if (hasCap("mass_level")) {
        const destinations=bags.filter(b=>!rack(b) && !(oak && b==="equipped"));
        if(destinations.length>1) lvCluster.append(btn("All bags",async()=>{
          const seq=requestSeq;
          const scope=destinations.map(bagLabel).join(", ");
          const level=await wholeNumber("Level all bags","All gear in "+scope+" in this save, including hidden items. You can undo it in one step.",ctx.state.summary?.level||1,1,cfg.game==="aodk"?35:maxLevel);
          if(level!==null && seq===requestSeq && ctx.state.game===cfg.game)
            await runItemOps({mass_level:level,all_bags:true});
        }));
        lvCluster.append(btn("Mass bag…", async () => {
          const seq = requestSeq, bag = currentBag;
          const level = await wholeNumber("Set all bag levels",bagScope(),ctx.state.summary?.level || 1,1,maxLevel);
          if (level != null && seq === requestSeq && bag === currentBag && ctx.state.game === cfg.game)
            await runItemOps({mass_level:level});
        }, "ghost"));
      }
      if (hasCap("match_level") && ctx.state.kind === "character") {
        lvCluster.append(btn("Match character…", async () => {
          if (await confirmBox("Match character level?",bagScope())) await runItemOps({match_character_level:true});
        }, "ghost"));
      }
      if (hasCap("mayhem")) {
        if (cfg.isWonderlands) {
          lvCluster.append(btn("Set tier…", async () => {
            const idxs = selectedIndexes();
            if (!idxs.length) return;
            const choice = await modalPrompt("Gear tier", "Select Chaos tier for selected item(s):", "Ascended", { options: GEAR_TIERS });
            if (!choice) return;
            await runItemOps({ indexes: idxs, set_mayhem: GEAR_TIERS.indexOf(choice) });
          }, "ghost"));
          lvCluster.append(btn("Mass tier…", async () => {
            const choice = await modalPrompt("Mass gear tier", bagScope(), "Ascended", { options: GEAR_TIERS });
            if (!choice) return;
            await runItemOps({ mass_mayhem: GEAR_TIERS.indexOf(choice) });
          }, "ghost"));
        } else {
          lvCluster.append(btn("Set mayhem…", async () => {
            const idxs = selectedIndexes();
            if (!idxs.length) return;
            const value = await wholeNumber("Set item Mayhem",idxs.length+" selected.",10,0,10);
            if (value != null) await runItemOps({indexes:idxs,set_mayhem:value});
          }, "ghost"));
          lvCluster.append(btn("Mass mayhem…", async () => {
            const value = await wholeNumber("Mass bag Mayhem",bagScope(),10,0,10);
            if (value != null) await runItemOps({mass_mayhem:value});
          }, "ghost"));
        }
      }
      actionBar.append(lvCluster);
    }

    if (oak && !isWall) {
      const rolls = el("div","","cluster");
      rolls.dataset.moreGroup = "Extras";
      rolls.append(el("span","Rerolls","cluster-label"),btn("Set count…",async()=>{
        const indexes = selectedIndexes();
        if (!indexes.length) return;
        const value = await modalPrompt("Set reroll count",
          "Selected gear · "+indexes.length+" item(s). Enter 0 to reset or a number up to 255. Items that can't be rerolled are skipped.",
          "0");
        if (value == null) return;
        if (!/^\d+$/.test(value.trim()) || Number(value)>255) {
          await modalPrompt("Invalid count","Enter a whole number from 0 to 255.","",{input:false});
          return;
        }
        await runItemOps({indexes,set_rerolls:Number(value)});
      }));
      const bonusTitle=cfg.game==="bl3"?"Anointments":"Enchantments";
      rolls.append(btn(bonusTitle,()=>editBonuses(bonusTitle).catch(ctx.showError)));
      actionBar.append(rolls);
    }

    // Flags cluster
    if (!isWall && supportsMarks() && (hasCap("favorite") || hasCap("junk"))) {
      const flagCluster = el("div", "", "cluster");
      flagCluster.dataset.moreGroup = "Marks";
      flagCluster.append(el("span", "Flags", "cluster-label"));
      if (hasCap("favorite")) {
        flagCluster.append(btn(cfg.favoriteLabel, async () => {
          const idxs = selectedIndexes();
          if (!idxs.length) return;
          await runItemOps({ indexes: idxs, favorite: true });
        }, "ghost"));
      }
      if (hasCap("junk")) {
        flagCluster.append(btn("Junk", async () => {
          const idxs = selectedIndexes();
          if (!idxs.length) return;
          await runItemOps({ indexes: idxs, junk: true });
        }, "ghost"));
      }
      flagCluster.append(btn("Clear marks", async () => {
        const idxs = selectedIndexes();
        if (!idxs.length) return;
        await runItemOps({ indexes: idxs, favorite: false, junk: false });
      }, "ghost"));
      actionBar.append(flagCluster);
    }

    // IO cluster
    if (hasCap("import_export")) {
      const ioCluster = el("div", "", "cluster");
      ioCluster.dataset.moreGroup = "Files";
      ioCluster.append(el("span", "IO", "cluster-label"));
      if (canImport) {
        ioCluster.append(btn("Import from save",()=>copyFromSave().catch(ctx.showError)));
        ioCluster.append(btn("Import file", async () => {
          const seq=requestSeq, bag=currentBag;
          try {
            const picked = await api("/api/dialog/open",{body:{title:"Import to "+bagLabel(bag),
              patterns:[["Gear lists",cfg.game==="bl1"?"*.txt;*.csv;*.xml;*.json;*.wtl":"*.txt;*.csv;*.xml;*.json"]]}});
            if (!picked.path) return;
            const file=await api("/api/io/read",{body:{path:picked.path}});
            if (!file.ok) throw Error(file.error || "Cannot read gear file.");
            await importGear(file.text,picked.path,seq,bag);
          } catch(error) { ctx.showError(error); }
        }));
      }
      const scope=el("select","","input",{"aria-label":"Gear export scope"});
      for(const [label,value] of [["Checked or visible","auto"],["Selected items","selected"],["Filtered items","visible"],["Entire bag","bag"]])
        scope.add(new Option(label,value));
      if(cfg.game==="bl1"){
        scope.add(new Option("WillowTree text - checked or visible","willow-auto"));
        scope.add(new Option("WillowTree text - entire bag","willow-bag"));
        scope.add(new Option("Locker WTL / XML - checked or visible","locker-auto"));
        scope.add(new Option("Locker WTL / XML - entire bag","locker-bag"));
      }
      scope.value="auto";
      ioCluster.append(scope,btn("Export",()=>exportGear(scope.value).catch(ctx.showError)));
      actionBar.append(ioCluster);
    }

    const primary = el("div", "", "cluster gw-primary");
    const more = el("details", "", "gw-more");
    const moreBody = el("div", "", "gw-more-body");
    more.append(el("summary", "More item tools"), moreBody);
    const keepVisible = new Set(["Sync parts", "Add gear", "Create gear", "New weapon…", "New item…", "New gear…", "Duplicate", "Remove", cfg.favoriteLabel, "Junk"]);
    const groupRows = new Map();
    const groupRow = (name) => {
      if (!groupRows.has(name)) {
        const section = el("div", "", "gw-more-group");
        section.append(el("div", name, "cluster-label"));
        const row = el("div", "", "gw-more-row");
        section.append(row);
        groupRows.set(name, row);
        moreBody.append(section);
      }
      return groupRows.get(name);
    };
    for (const cluster of [...actionBar.children]) {
      const group = cluster.dataset.moreGroup || "More";
      for (const node of [...cluster.childNodes]) {
        if (node.nodeType !== 1 || node.classList?.contains("cluster-label")) continue;
        if (node.tagName === "BUTTON" && keepVisible.has(node.textContent.trim())) primary.append(node);
        else groupRow(group).append(node);
      }
    }
    actionBar.replaceChildren();
    if (primary.children.length) actionBar.append(primary);
    if (moreBody.children.length) actionBar.append(more);

    for (const b of actionBar.querySelectorAll("button")) {
      b.disabled = !ready;
    }
  }

  async function promptMoveCopy(mode) {
    const idxs = selectedIndexes();
    if (!idxs.length) return;
    const targets = bags.filter((b) => b !== currentBag && writable(b));
    if (!targets.length) return;
    const dest = await modalPrompt(
      mode === "move" ? "Move items to bag" : "Copy items to bag",
      `Choose destination bag for ${idxs.length} item(s):`,
      targets[0],
      { options: targets.map((b) => ({ value: b, label: bagLabel(b) })) }
    );
    if (!dest) return;
    await runItemOps({ indexes: idxs, [mode === "move" ? "move_to_bag" : "copy_to_bag"]: dest });
  }

  function renderBagTabs() {
    bagTabsEl.replaceChildren();
    for (const b of bags) {
      const tab = el("button", bagLabel(b), "bag-tab" + (b === currentBag ? " on" : ""), { type: "button" });
      tab.addEventListener("click", () => {
        stateFilter.value = filterInput.value = filterText = "";
        currentBag = b;
        ctx.state.bag = b;
        focusItem = null;
        checkedSet.clear();
        renderBagTabs();
        buildActionBar();
        renderTable();
      });
      bagTabsEl.append(tab);
    }
    const hasSibling = !!(ctx.state.siblingProfile && ctx.state.kind === "character");
    siblingBtn.classList.toggle("hidden", !hasSibling);
    siblingBtn.textContent = (["bl2","tps","aodk"].includes(cfg.game)) ? "Open profile stash" : "Open account profile";
  }

  function getVisibleItems() {
    let rows = items.filter((it) => normalizeBag(it.bag) === currentBag);
    if ((oak || willow) && stateFilter.value) rows=rows.filter(it=>{
      switch (stateFilter.value) {
        case "empty": return it.enabled && !it.code;
        case "locked": return !it.enabled;
        case "equipped": return it.equipped;
        case "spare": return !it.equipped;
        case "rerolled": return it.rerolls>0;
        default: return !!it[stateFilter.value];
      }
    });
    if (filterText) {
      rows = rows.filter((it) => {
        const hay = [it.name, it.type_name, it.item_type, it.manufacturer, it.rarity, it.code, it.serial, it.slot, it.favorite && "favorite", it.junk && "junk", it.equipped && "equipped"]
          .filter(Boolean).join(" ").toLowerCase();
        return filterText.split(/\s+/).every(word=>hay.includes(word));
      });
    }
    rows = [...rows];
    if (sortBy === "reverse") rows.reverse();
    else if (sortBy === "level") rows.sort((a, b) => (b.level || 0) - (a.level || 0));
    else if (sortBy === "rarity") rows.sort((a, b) => String(a.rarity || "").localeCompare(String(b.rarity || "")));
    else if (sortBy === "name") rows.sort((a, b) => String(a.name || "").localeCompare(String(b.name || "")));
    else if (sortBy === "type") rows.sort((a, b) => String(a.type_name || a.item_type || "").localeCompare(String(b.type_name || b.item_type || "")));
    else rows.sort((a, b) => (a.index ?? 0) - (b.index ?? 0));
    return rows;
  }

  function formatExtra(it) {
    if (!cfg.showExtraCol || (oak && !it.code)) return "";
    if (cfg.isWonderlands) {
      const tier = it.mayhem ?? it.chaos_tier ?? 0;
      return GEAR_TIERS[tier] || String(tier || "");
    }
    return it.mayhem != null && it.mayhem > 0 ? `M${it.mayhem}` : "";
  }

  function renderTable() {
    clearFilter.hidden = !filterText && !stateFilter.value;
    const vis = getVisibleItems();
    const eligible = vis.filter(selectable);
    const marked = eligible.filter(it=>checkedSet.has(it.index)).length;
    chkAll.disabled = !eligible.length;
    chkAll.checked = !!marked && marked===eligible.length;
    chkAll.indeterminate = !!marked && marked<eligible.length;
    capChip.textContent = `${vis.length} item${vis.length === 1 ? "" : "s"}`;
    tbody.replaceChildren();
    if (!vis.length) {
      const tr = el("tr");
      const td = el("td", ctx.state.ready ? (stateFilter.value || filterText ? "No matching gear. Clear your filters to see all items." : currentBag==="gun_rack" ? "Empty room rack. Choose a display and a backpack item to fill it." : `No items in ${bagLabel(currentBag)}.`) : "Select a save from the Save Library.", "muted", { colspan: cfg.showExtraCol ? 8 : 7 });
      tr.append(td);
      tbody.append(tr);
      if (focusItem && !vis.some((r) => r.index === focusItem.index)) focusItem = null;
      renderInspector();
      return;
    }

    if (focusItem) {
      focusItem = vis.find((r) => r.index === focusItem.index) || vis[0];
    } else {
      focusItem = vis[0];
    }

    for (const it of vis) {
      const tr = el("tr", "", (focusItem && focusItem.index === it.index ? "sel " : "") + rarityTone(it.rarity));
      const tdChk = el("td", "", "check");
      const chk = el("input", "", "", { type: "checkbox" });
      chk.setAttribute("aria-label", "Select " + (it.name || it.type_name || "item") + " in slot " + it.index);
      chk.disabled = !selectable(it);
      chk.checked = !chk.disabled && checkedSet.has(it.index);
      chk.addEventListener("click", (e) => e.stopPropagation());
      chk.addEventListener("change", () => {
        if (chk.checked) checkedSet.add(it.index);
        else checkedSet.delete(it.index);
        const count = eligible.filter(row=>checkedSet.has(row.index)).length;
        chkAll.checked = count === eligible.length;
        chkAll.indeterminate = count > 0 && count < eligible.length;
      });
      tdChk.append(chk);

      const nameCell = el("td", "", "gw-name-cell");
      const nameMain = el("span", it.name || it.type_name || "(unnamed)", "gw-item-name");
      nameCell.append(nameMain);
      const badges = el("span", "", "gw-badges");
      if (it.slot) badges.append(el("span", String(it.slot).replace(/^slot_/, "Slot "), "gw-tag slot"));
      if (it.favorite) badges.append(el("span", cfg.game === "bl1" ? "Locked" : "Fav", "gw-tag fav"));
      if (it.junk) badges.append(el("span", "Junk", "gw-tag junk"));
      if (badges.childElementCount) nameCell.append(badges);

      const tdExtra = el("td", formatExtra(it), cfg.showExtraCol ? "mono tiny" : "hidden");
      const codeStr = String(it.code || it.serial || "");
      const tdCode = el("td", codeStr.slice(0, 22) + (codeStr.length > 22 ? "…" : ""), "mono tiny muted");

      tdCode.title = codeStr;
      if (options.openBuilder) {
        tdCode.replaceChildren();
        if (codeStr) {
          const edit = btn("Edit copy", () => options.openBuilder("simple",codeStr), "ghost");
          edit.addEventListener("click", event => event.stopPropagation());
          tdCode.append(edit);
        }
      }
      tr.append(
        tdChk,
        el("td", it.index, "mono tiny muted"),
        el("td", it.level ?? "—", "mono"),
        tdExtra,
        nameCell,
        el("td", window.StudioAPI.niceName(it.type_name || it.item_type || "—"), "tiny"),
        el("td", it.manufacturer || "—", "tiny muted"),
        tdCode
      );
      tr.tabIndex = 0;
      tr.onkeydown = event=>{
        if (event.target===tr && event.key==="Enter") tr.click();
      };
      tr.addEventListener("click", () => {
        focusItem = it;
        for (const row of tbody.querySelectorAll("tr.sel")) row.classList.remove("sel");
        tr.classList.add("sel");
        renderInspector();
      });
      if (hasCap("parts_edit") && selectable(it) && (!rack(currentBag) || it.rack_editable)) {
        tr.title="Double-click to edit parts";
        tr.addEventListener("dblclick",event=>{
          if (event.target.closest("input,button,select") || focusItem!==it) return;
          openParts().catch(ctx.showError);
        });
      }
      tbody.append(tr);
    }

    renderInspector();
  }

  const slotAt = index => items.find(row=>row.bag==="equipped" && row.index===index);

  function occupant(item, slot) {
    return items.find(other=>other!==item && normalizeBag(other.bag)==="backpack" &&
      other.equip_slot===slot && (cfg.game==="bl1" ? (slot>4 || other.kind==="weapon") : other.equip_options?.some(choice=>choice.value===slot)));
  }

  async function equipWillow(item, slot, label) {
    if (item.equip_slot===slot) return;
    const old = occupant(item,slot);
    const changes = [];
    if (item.equipped) changes.push("Move this item from "+item.slot+".");
    if (old) changes.push((old.name || old.type_name || "The current item")+" will stay in your backpack.");
    if (changes.length && !await confirmBox("Equip in "+label+"?",changes.join(" "))) return;
    if (ctx.state.game!==cfg.game || currentBag!=="backpack" || !items.includes(item)) return;
    return runItemOps({indexes:[item.index],equip_slot:slot});
  }

  function unequipOak(index) {
    const slot = slotAt(index);
    if (!slot?.enabled || !slot.code) return;
    return runItemOps({bag:"equipped",indexes:[index],unequip:true,
      expected_index:slot.backpack_index,expected_code:slot.code});
  }

  async function equipOak(item, index) {
    const slot = slotAt(index);
    if (!slot?.enabled || !item || slot.backpack_index === item.index) return;
    const changes = [];
    if (item.equipped) changes.push("This moves the item from "+item.slot+".");
    if (slot.code) changes.push(slot.name+" will stay in your backpack.");
    if (changes.length && !await confirmBox("Equip "+item.name+" in "+slot.slot+"?",changes.join(" "))) return;
    if (ctx.state.game!==cfg.game || !items.includes(item) || slotAt(index)!==slot) return;
    return runItemOps({bag:"backpack",indexes:[item.index],equip_slot:index,
      expected_index:slot.backpack_index,expected_code:item.code});
  }

  function renderSlotPicker(card,slot) {
    const box = el("section","","gw-slot-picker");
    card.append(box);
    if (!slot.enabled) {
      box.append(el("p","This slot is locked for this character.","muted"));
      return;
    }
    const candidates = items.filter(item=>item.bag==="backpack" && item.code &&
      item.index!==slot.backpack_index && item.equip_options?.some(opt=>opt.value===slot.index));
    box.append(el("strong",slot.code ? "Change equipment" : "Equip from backpack"));
    if (candidates.length) {
      const search = el("input","","input",{type:"search",placeholder:"Search compatible gear","aria-label":"Search compatible gear"});
      const list = el("select","","input",{"aria-label":"Compatible backpack items"});
      const submit = btn("Equip selected",()=>equipOak(candidates.find(row=>String(row.index)===list.value),slot.index),"cyan");
      const hint = el("p","","muted tiny");
      function describe() {
        const row = candidates.find(item=>String(item.index)===list.value);
        submit.disabled = !row;
        hint.textContent = row ? [row.manufacturer,window.StudioAPI.niceName(row.item_type),formatExtra(row),
          row.favorite?"Favorite":"",row.junk?"Junk":"",row.slot?"Equipped in "+row.slot:"",
          row.level>ctx.state.summary?.level?"Above character level":""].filter(Boolean).join(" · ") : "No matches";
      }
      function populate() {
        const words = search.value.toLowerCase().split(/\s+/);
        list.replaceChildren();
        for (const item of candidates) {
          const text = [item.name,item.manufacturer,item.item_type,item.level,item.slot].join(" ").toLowerCase();
          if (!words.every(word=>text.includes(word))) continue;
          list.add(new Option("#"+item.index+" · Lv "+(item.level ?? "?")+" · "+(item.name || item.label || item.item_type),item.index));
        }
        describe();
      }
      list.onchange=describe;
      search.oninput=populate;
      populate();
      if (candidates.length>4) box.append(search);
      box.append(list,hint,submit);
    } else {
      box.append(el("p","No other compatible items in the backpack.","muted tiny"));
    }
    if (slot.code) box.append(btn("Unequip",()=>unequipOak(slot.index),"ghost"));
  }

  function renderRoomPicker() {
    const slots = {Assault:"Assault rifle",Heavy:"Heavy weapon",SMG:"SMG",Sniper:"Sniper rifle",
      Pistol:"Pistol",Shotgun:"Shotgun",Grenade:"Grenade mod",Shield:"Shield",Artifact:"Artifact"};
    const displays=items.filter(row=>row.bag==="gun_rack");
    const candidates=items.filter(row=>row.bag==="backpack" && row.rack_target);
    const section=el("section","","gw-slot-picker");
    const slot=el("select","","input",{"aria-label":"Room display slot"});
    const pick=el("select","","input",{"aria-label":"Compatible backpack item"});
    const note=el("p","","muted tiny");
    for (const [key,label] of Object.entries(slots)) {
      const count=candidates.filter(row=>row.rack_target===key).length;
      const occupied=displays.some(row=>row.rack_slot===key);
      slot.add(new Option(label+" · "+(occupied?"Occupied":"Empty")+" · "+count+" in bag",key));
    }
    slot.value=focusItem?.rack_slot || candidates[0]?.rack_target || "Assault";
    const submit=btn("Display a copy…",()=>{
      const row=candidates.find(r=>String(r.index)===pick.value && r.rack_target===slot.value);
      if (row) rackAction(row,"display").catch(ctx.showError);
    },"cyan");
    function populate() {
      const old=displays.find(row=>row.rack_slot===slot.value);
      pick.replaceChildren();
      for (const row of candidates) {
        if (row.rack_target!==slot.value || row.code===old?.code) continue;
        pick.add(new Option("#"+row.index+" · Lv "+(row.level??"?")+" · "+(row.name || row.label || row.item_type),row.index));
      }
      submit.disabled=pick.disabled=!pick.length || !!(old && !old.rack_editable);
      submit.textContent=old?"Replace display…":"Display a copy…";
      note.textContent=old && !old.rack_editable?"Studio doesn't recognise how this display is set up.":
        !pick.length?"No other compatible items in your backpack.":old?
          "Returns "+(old.name || old.slot)+" to the backpack.":"Your original stays in the backpack.";
    }
    slot.onchange=populate;
    populate();
    section.append(el("strong","Choose a room display"),slot,pick,note,submit);
    inspector.append(section);
  }

  async function rackAction(item,action) {
    const sourceBag=currentBag;
    const display=action==="display", take=action==="take";
    const old=display && items.find(row=>row.bag==="gun_rack" && row.rack_slot===item.rack_target);
    const path=ctx.state.working || ctx.state.selected?.path;
    const title=display?"Display a copy in your room?":take?"Return this item to the backpack?":"Copy to backpack?";
    const message=display ? "Your original stays in the backpack. "+
      (old ? (old.name || old.slot)+" will move from the rack to your backpack." : "This fills the empty "+item.rack_target+" slot.")
      : take ? "This clears the display and puts the item in your backpack." : "The display will stay in place.";
    if (!await confirmBox(title,message) || !items.includes(item) || ctx.state.game!==cfg.game ||
        path!==(ctx.state.working || ctx.state.selected?.path) || currentBag!==sourceBag) return;
    return runItemOps({bag:item.bag,indexes:[item.index],rack_action:action,expected_code:item.code,previous_code:old?.code || ""});
  }

  function renderInspector() {
    inspector.replaceChildren();
    if (currentBag==="gun_rack" && cfg.game==="bl3" && ctx.state.ready) {
      renderRoomPicker();
      if (!focusItem) return;
    }
    if (!focusItem) {
      inspector.append(
        el("div", "Item Inspector", "panel-label"),
        el("p", "Select an item to inspect its parts, level, slot, and quick actions.", "muted tiny")
      );
      return;
    }

    const it = focusItem;
    const isWall = rack(currentBag);
    const card = el("div", "", `gw-card ${rarityTone(it.rarity)}`);

    // Card header
    const head = el("div", "", "gw-card-head");
    const rarityPill = el("span", cfg.game==="bl1" ? (it.rarity ? it.rarity+" · estimated" : "Rarity unknown") : it.rarity || "Gear", "gw-rarity-pill");
    const lvPill = el("span", `Lv ${it.level ?? "—"}`, "gw-level-pill mono");
    const topMeta = el("div", "", "gw-card-meta");
    topMeta.append(rarityPill, lvPill);
    const extra = formatExtra(it);
    if (extra) topMeta.append(el("span", extra, "gw-extra-pill mono"));
    if (it.rerolls != null) topMeta.append(el("span",it.rerolls+" rerolls","gw-tag"));
    if (it.slot) topMeta.append(el("span", String(it.slot).replace(/^slot_/, "Slot "), "gw-tag slot"));
    head.append(
      topMeta,
      el("h3", it.name || it.type_name || "Unnamed item", "gw-card-title"),
      el("p", [it.manufacturer, window.StudioAPI.niceName(it.type_name || it.item_type)].filter(Boolean).join(" · ") || "Item", "muted tiny gw-card-sub")
    );
    card.append(options.itemCard ? options.itemCard(it) : (window.StudioUI.renderItemCard
      ? window.StudioUI.renderItemCard(it, cfg.game)
      : head));
    if (willow && cfg.game !== "bl1" && it.code) {
      const inspect3d = btn("Inspect 3D", () => {
        const host = card.querySelector(".gw-optional-3d") || el("div", "", "gw-optional-3d");
        if (!host.parentNode) card.append(host);
        host.replaceChildren();
        if (!window.gearSketch) {
          host.append(el("p", "3D view is not available for this item.", "muted tiny"));
          return;
        }
        const selected = Array.isArray(it.parts_preview) ? it.parts_preview : Array.isArray(it.parts) ? it.parts : [];
        const sketch = window.gearSketch(cfg.game, {
          Type: it.type_name || it.item_type || it.kind,
          Maker: it.manufacturer,
          Title: it.name,
          Description: selected.map(p => typeof p === "string" ? p : JSON.stringify(p)).join(" "),
        }, it.rarity);
        host.append(sketch);
        sketch.resolveLocal("/api/willow/gear_preview", { game: cfg.game === "tps" ? "tps" : "bl2", code: it.code, values: null });
      }, "ghost");
      card.dataset.inspect3d = "1";
      card._inspect3d = inspect3d;
    }
    if (oak && currentBag === "equipped") {
      renderSlotPicker(card,it);
      if (!selectable(it)) {
        inspector.append(card);
        return;
      }
    }
    const room = cfg.game==="bl3" && currentBag==="gun_rack";
    if (isWall) card.append(el("p",room && it.rack_editable ?
      "Edits change the displayed item only. Save as new item puts a copy in the backpack." :
      "Studio doesn't recognise how this display is set up, so it can't be edited here.","muted tiny"));

    // Primary action row
    const actions = el("div", "", "gw-card-actions");
    if (options.openBuilder && (it.code || it.serial)) {
      actions.append(btn("Edit in Simple",()=>options.openBuilder("simple",it.code || it.serial),"cyan"),
        btn("Edit in Guided",()=>options.openBuilder("guided",it.code || it.serial),"ghost"));
    }
    if(cfg.game==="bl1" && currentBag==="backpack" && writable(currentBag) && it.kind==="weapon" && it.code &&
        /\.(barrel5_AjaxSpear|TheDove_barrel4)(?:\r?\n|$)/i.test(it.gear_text || ""))
      actions.append(btn("Pair effects",()=>bl1Recipe(it).catch(ctx.showError)));
    if (cfg.game==="bl3" && currentBag==="backpack" && it.rack_target) {
      const old=items.find(row=>row.bag==="gun_rack" && row.rack_slot===it.rack_target);
      actions.append(btn(old?.code===it.code?"Already on display":old?"Replace room display…":"Display in room…",
        ()=>rackAction(it,"display").catch(ctx.showError),"ghost",{disabled:old?.code===it.code || !!(old && !old.rack_editable)}));
    }
    if (room) {
      actions.append(btn("Copy to backpack…",()=>rackAction(it,"copy").catch(ctx.showError)));
      if (it.rack_editable) actions.append(btn("Return to backpack…",()=>rackAction(it,"take").catch(ctx.showError)));
    }
    if (hasCap("parts_edit") && (!isWall || room && it.rack_editable)) {
      actions.append(btn("Edit parts & stats", () => openParts(""), "cyan"));
      if((grouped || (willow && cfg.game!=="bl1")) && writable(currentBag) && it.code){
        actions.append(btn("Use as a starting point…",async()=>{
          try{
            const model=await api("/api/item_draft",{body:{game:cfg.game,code:it.code}});
            if(!model.fields) throw Error(model.error || "This item can't be used");
            if(it!==focusItem)return;
            if(grouped){
              model.groups.forEach(g=>g.values=[]);
              for(const f of model.fields) if(["mayhem","rerolls","chaos"].includes(f.id))f.value=0;
            }else{
              model.fields.slice(6).forEach(f=>f.value="");
            }
            await openParts("",{...it,model,name:"New · "+it.name,scratch:true,level:null});
          }catch(e){ctx.showError(e);}
        }));
      }
      if((willow || grouped) && writable(currentBag) && it.code && hasCap("paste_codes"))
        actions.append(btn("Hybrid copy…",()=>hybrid(it).catch(ctx.showError)));
    }
    if (hasCap("paste_codes") && (it.code || it.serial)) {
      actions.append(btn(cfg.copyLabel, async () => {
        const code = cfg.game==="bl1" && it.gear_text ? it.gear_text : it.code || it.serial || "";
        if (navigator.clipboard?.writeText) await navigator.clipboard.writeText(code);
        ctx.status("Copied item code to clipboard");
      }, "ghost"));
    }
    if (hasCap("set_level") && (!isWall || room && it.rack_editable)) {
      actions.append(btn("Set level…", async () => {
        const val = await wholeNumber("Set item level",room?"Displayed gear only.":"Selected item.",it.level ?? ctx.state.summary?.level ?? 1,1,oak?127:cfg.game==="bl1"?69:cfg.game==="bl4"?70:100);
        if (val==null || !items.includes(it)) return;
        await runItemOps({ indexes: [it.index], set_level: val, ...(room?{expected_code:it.code}:{}) });
      }, "ghost"));
    }
    if (hasCap("replace_code") && !isWall) {
      actions.append(btn("Replace code…", async () => {
        const val = await modalPrompt("Replace item code", "Paste replacement item code:", it.code || it.serial || "", { multiline: true });
        if (!val || !val.trim()) return;
        await runItemOps({ indexes: [it.index], replace_code: val.trim() });
      }, "ghost"));
    }
    if (cfg.hasBl1Locker && cfg.onStoreLocker && !isWall) {
      actions.append(btn("Store in locker", () => cfg.onStoreLocker(it), "ghost"));
    }
    if (cfg.hasVaultShelf && cfg.onPinShelf && (it.code || it.serial) && (!isWall || room)) {
      actions.append(btn("Pin to My shelf", () => cfg.onPinShelf(it), "ghost"));
    }
    if (cfg.hasProvenanceGuard && provenance && (it.code || it.serial) && !isWall) {
      actions.append(btn("Repair item code…", () => provenance.stageRepair(it, currentBag).then(() => load()), "ghost"));
    }
    if (card._inspect3d) actions.append(card._inspect3d);
    card.append(actions);

    if (!isWall && cfg.hasProvenanceGuard && provenance && (it.code || it.serial)) {
      const guardHost = el("div", "", "gw-guard-host");
      card.append(el("div", "Item check", "panel-label"), guardHost);
      provenance.mountInspector(guardHost, it, { bag: currentBag }).catch(ctx.showError);
    }

    // Equip slot controls if present on item
    if (it.equip_warning) card.append(el("p",it.equip_warning,"muted tiny"));
    const equipChoices = it.equip_options || it.equip_choices || [];
    if (!isWall && equipChoices.length) {
      const equipRow = el("div", "", "gw-equip-row");
      const sel = el("select", "", "input");
      for (const ch of equipChoices) {
        const val = typeof ch === "object" ? ch.value : ch;
        const lbl = typeof ch === "object" ? ch.label : ch;
        const old = willow && occupant(it,val);
        const hint = old ? " · "+(old.name || old.type_name || "Occupied") : willow && it.equip_slot===val ? " · Current" : "";
        sel.add(new Option(lbl+hint, val));
      }
      if ([...sel.options].some(o=>o.value === String(it.equip_slot))) sel.value = String(it.equip_slot);
      equipRow.append(
        sel,
        btn("Equip", () => oak ? equipOak(it,Number(sel.value)) : willow ? equipWillow(it,Number(sel.value),sel.selectedOptions[0].text.split(" · ")[0]) : runItemOps({ indexes: [it.index], equip_slot: Number(sel.value) }), "cyan"),
        ...(it.equipped || it.equip_slot > 0 ? [btn("Unequip", () => oak ? unequipOak(it.equip_slot) : runItemOps({ indexes: [it.index], unequip: true }), "ghost")] : [])
      );
      card.append(equipRow);
    } else if (willow && currentBag==="backpack" && it.equipped) {
      card.append(btn("Unequip",()=>runItemOps({indexes:[it.index],unequip:true}),"ghost"));
    }

    // Parts breakdown
    const parts = Array.isArray(it.parts_preview) ? it.parts_preview
      : Array.isArray(it.parts) ? it.parts
      : [];
    if (parts.length) {
      const partSec = el("div", "", "gw-parts-sec");
      partSec.append(el("div", `Parts (${parts.length})`, "panel-label"));
      const grid = el("div", "", "gw-part-chips");
      for (const p of parts.slice(0, 28)) {
        const asset = typeof p === "object" ? [p.name, p.id].filter((v) => v != null && v !== "").join(" · ") : "";
        const label = typeof p === "object" ? window.StudioAPI.niceName(p.label || p.name || p.slot || "Part") : window.StudioAPI.niceName(p);
        const slot = typeof p === "object" && p.slot ? `${p.slot}: ` : "";
        const id = typeof p === "object" && p.id != null && p.id !== "" && !String(label).includes(String(p.id)) ? ` [${p.id}]` : "";
        grid.append(el("span", `${slot}${label}${id}`, "gw-part-chip", asset ? { title: asset } : {}));
      }
      partSec.append(grid);
      card.append(partSec);
    }

    // Code box
    if (it.code || it.serial) {
      const codeWrap = el("div", "", "gw-code-box");
      codeWrap.append(
        el("div", cfg.codeColLabel, "panel-label"),
        el("code", it.code || it.serial, "gw-code-text mono tiny")
      );
      if (options.openBuilder) {
        const advanced = el("details","","raw-details");
        advanced.append(el("summary","Item code"),codeWrap);
        card.append(advanced);
      } else card.append(codeWrap);
    }

    const rawDetails = el("details", "", "raw-details");
    rawDetails.append(
      el("summary", "All item details"),
      el("pre", JSON.stringify(it, null, 2), "meta-box")
    );
    card.append(rawDetails);

    inspector.append(card);
  }

  // Reusable Parts Editor Dialog (supports all games + BL1 live stat preview)
  async function bl1Recipe(item, all=false) {
    const path=ctx.state.working, enhanced=ctx.state.summary?.enhanced;
    const edition=enhanced ? "enhanced" : "classic";
    const box=el("dialog","","parts-dialog gear-factory");
    const body=el("div","","factory-body");
    const recipe=el("select","","input",{"aria-label":"Effect pair"});
    const groups=await api("/api/bl1/recipe");
    if(ctx.state.working!==path || currentBag!=="backpack" || ctx.state.game!=="bl1")return;
    for(const [name,options] of Object.entries(groups)){
      if(!all && name!=="Weapon hybrids")continue;
      const group=document.createElement("optgroup");
      group.label=name;
      for(const [key,label] of Object.entries(options))group.append(new Option(label,key));
      recipe.append(group);
    }
    if(all)recipe.setAttribute("aria-label","Gear preset");
    if(item){
      recipe.value=item.gear_text.toLowerCase().includes(".thedove_barrel4")?"dove":"ajax";
      recipe.disabled=true;
    }
    const level=el("input","","input",{type:"number",min:1,max:69,"aria-label":"Weapon level"});
    level.value=Math.min(69,ctx.state.summary?.level || 1);
    const dlc=el("label"," General Knoxx DLC installed");
    const check=el("input","","",{type:"checkbox"});
    dlc.prepend(check);
    const card=el("div","","ws-card");
    const status=el("p","","muted",{role:"status"});
    const warning=el("p","","muted");
    const actions=el("div","","draft-controls");
    let plan,request=0,saving=false;
    const copy=btn("Copy BL1 code",async()=>{
      const code=plan.code;
      try {await navigator.clipboard.writeText(code);status.textContent="Code copied.";}
      catch {const field=el("textarea","","input");field.value=code;card.append(field);field.select();}
    });
    const create=btn("Create backpack copy",async()=>{
      if(saving)return;
      if(!plan || ctx.state.working!==path || currentBag!=="backpack" || ctx.state.game!=="bl1"){
        status.textContent="Reopen this tool from the current backpack.";return;
      }
      saving=true;create.disabled=true;
      try {
        const res=await runItemOps({bag:"backpack",import_items:[{bag:"backpack",code:plan.code}]});
        if(res?.ok) box.close();
        else status.textContent=res?.error || "Could not create the copy.";
      } catch(e){status.textContent=e.message;}
      finally {saving=false;create.disabled=!plan;}
    },"cyan");
    async function refresh(){
      const id=++request, ajax=recipe.value.endsWith("ajax");
      plan=null;create.disabled=copy.disabled=true;card.className="ws-card";card.replaceChildren();
      dlc.hidden=!ajax;
      warning.textContent=!["ajax","dove"].includes(recipe.value) ?
        "Adds one unequipped copy. You can undo it in Review. We haven't confirmed how this combination behaves in game." : (!ajax && enhanced ? "Enhanced fixed the Dove effect on normal drops. An edited one may not keep it." :
        "This pair works on normal drops. We haven't confirmed it on edited gear.")+" Reload the game and test both effects. You can undo it in Review.";
      if(typeof enhanced!=="boolean"){status.textContent="Reopen the character so Studio can tell Classic from Enhanced.";return;}
      if(!item && (!level.value || !level.validity.valid)){status.textContent="Enter a whole level from 1 to 69.";return;}
      if(ajax && !check.checked){status.textContent="Requires The Secret Armory of General Knoxx.";return;}
      status.textContent="Checking parts…";
      try {
        const data=await api("/api/bl1/recipe",{body:{edition,recipe:recipe.value,knoxx:check.checked,
          level:level.value,code:item?.code}});
        if(id!==request || !box.open)return;
        if(!data.ok)throw Error(data.error);
        const short=p=>p.split(".").pop();
        if(data.rarity){
          card.className="ws-card bl1-colour "+rarityTone(data.rarity);
          card.append(el("strong",data.rarity+" · estimated","bl1-tier"));
        }
        if(data.preset){
          card.append(el("strong",recipe.selectedOptions[0].text+" · Level "+data.level));
        }else{
          card.append(el("strong","Accessory · "+short(data.removed)+" → "+short(data.added)),
            el("p","Keeps "+short(data.barrel)+" and "+short(data.material)+". Names stay unchanged. Any previous accessory effect is lost."));
        }
        const rows=data.after.filter(s=>s.value!=null).map(s=>{
          const old=data.before.find(x=>x.id===s.id)?.value;
          return s.label+"  "+(old!=null && old!==s.value ? old+" → " : "")+s.value;
        });
        if(rows.length)card.append(el("p","Estimated · "+rows.join("   /   "),"muted"));
        const parts=el("details");
        parts.append(el("summary","WillowTree item text"),el("pre",data.text,"meta-box"));
        card.append(parts);
        status.textContent="No picture is available for this combination of parts.";
        plan=data;create.disabled=saving;copy.disabled=false;
      }catch(e){if(id===request)status.textContent=e.message;}
    }
    body.append(el("strong",item ? "Base · "+item.name : "Gear level"),...(item?[]:[level]),recipe,dlc,warning,card,status);
    body.addEventListener("input",refresh);
    actions.append(btn("Cancel",()=>box.close()),copy,create);
    box.append(el("h2",(all?"Create gear · ":"Weapon hybrids · ")+(enhanced?"GOTY Enhanced":"Classic")),body,actions);
    document.body.append(box);box.onclose=()=>box.remove();box.showModal();refresh();
  }

  function builder(title) {
    const box=el("dialog","","parts-dialog gear-factory");
    const note=el("p","","muted",{role:"status"});
    const body=el("div","","factory-body");
    const actions=el("div","","draft-controls");
    const path=ctx.state.working, bag=currentBag;
    const next=btn("Choose parts",async()=>{
      next.disabled=true;
      try {
        const seed=await box.build();
        if (!box.open) return;
        if (ctx.state.working!==path || currentBag!==bag || ctx.state.game!==cfg.game) throw Error("Open the builder again for this save.");
        await openParts("",seed);
        box.close();
      } catch(e){note.textContent=e.message;}
      finally{next.disabled=false;}
    },"cyan");
    actions.append(btn("Cancel",()=>box.close()),next);
    box.append(el("h2",title),body,note,actions);
    document.body.append(box);
    box.onclose=()=>box.remove();
    box.showModal();
    return {box,body,note,next};
  }

  async function scratch(kind) {
    const game=cfg.game;
    const {box,body,note,next}=builder("New "+kind);
    next.disabled=true;
    note.textContent="Loading parts…";
    const request=selection=>api("/api/gear_frame",{body:{game,kind,selection}});
    try {
      const data=await request();
      if(!box.open)return;
      if(!data.options)throw Error(data.error || "No parts list available.");
      const art=game==="bl4" ? null : window.gearSketch?.(game,kind);
      if(art)body.append(art);
      const grid=el("div","","form-grid");
      body.append(grid);
      const searches=[];
      const inputs=data.options.map((opts,i)=>{
        const label=el("label",data.labels[i]);
        const search=el("input","","input",{type:"search",placeholder:"Find by name, path or ID","aria-label":"Filter "+data.labels[i]});
        const list=el("select","","input",{"aria-label":data.labels[i]});
        function filter(){
          const terms=search.value.toLowerCase().split(/\s+/);
          const matches=opts.filter(o=>terms.every(t=>[o.label,o.path,o.value].join(" ").toLowerCase().includes(t)));
          const previous = list.value;
          list.replaceChildren(new Option("Choose · "+matches.length,""));
          for(const o of matches)list.add(new Option(o.label+" ["+o.value+"]",o.value));
          if(matches.some(o=>String(o.value)===previous))list.value=previous;
          else if(matches.length===1 && search.value.trim())list.selectedIndex=1;
          list.dispatchEvent(new Event("change",{bubbles:true}));
        }
        searches.push(search);
        filter();search.oninput=filter;
        label.append(search,list);grid.append(label);
        return list;
      });
      const max=({aodk:35,tps:70,bl3:72,ttwl:40,bl4:70})[game] || 90;
      const level=el("input","","input",{type:"number",min:1,max,required:true,value:Math.min(max,Number(ctx.state.summary?.level)||1)});
      const label=el("label","Level");label.append(level);grid.append(label);
      const hint=el("p","","muted tiny");
      body.append(hint);
      grid.onchange=()=>{
        const names=inputs.map((s,i)=>data.options[i].find(o=>String(o.value)===s.value)?.path || "");
        hint.textContent=names.filter(Boolean).join(" · ");
        art?.update({Type:kind, ...Object.fromEntries(data.labels.map((label,i)=>[label,names[i]])), Description:names.join(" ")});
        next.disabled=inputs.some(s=>!s.value);
      };
      note.textContent=game==="bl4"
        ? "Choose the kind of item and its level, then add parts. Items with mismatched parts may disappear in game."
        : "Advanced · Use the same item family and manufacturer throughout. You add parts in the next step. Items with mismatched parts may disappear in game.";
      const bases=items.filter(it=>it.code);
      let bl4Base=null;
      if(bases.length){
        const guide=el("section","","ws-stack"),source=el("select","","input",{"aria-label":"Starting item"});
        source.add(new Option("Choose an item from this save",""));
        bases.forEach((it,i)=>source.add(new Option((it.name||"Gear")+" · "+it.bag+" #"+it.index,i)));
        guide.append(el("h3","Start from an existing "+kind),el("p",game==="bl4"
          ? "Open that item's parts as a new copy. The original stays unchanged."
          : "Keeps the item's type and manufacturer together. Choose new parts next, or set each field yourself below.","muted"),source);
        body.insertBefore(guide,grid);
        let seq=0;
        source.onchange=async()=>{
          const token=++seq;
          bl4Base=null;
          if(!source.value)return;
          const base=bases[+source.value];
          try{
            if(game==="bl4"){
              bl4Base=base;
              if(base.level)level.value=base.level;
              next.disabled=false;
              note.textContent="This item will open as a new copy. Change parts, then add it.";
              return;
            }
            const draft=await api("/api/item_draft",{body:{game,code:base.code}});
            if(!box.open || seq!==token)return;
            if(!draft.fields)throw Error(draft.error || "This item could not be read.");
            if(!oak && (draft.fields[6]?.label==="Body")!==(kind==="weapon"))throw Error("Choose a matching "+kind+" from this save.");
            if(!oak && Number(draft.fields[0].value)!==0)throw Error("For DLC gear, select the original in Inventory and choose Use as a starting point.");
            const picks=data.labels.map((name,i)=>{
              const value=draft.fields.find(f=>f.label===name)?.value;
              if(!data.options[i].some(o=>String(o.value)===String(value)))throw Error("Missing "+name+". Use the selected item's blank base action instead.");
              return String(value);
            });
            searches.forEach((s,i)=>{s.value="";s.oninput();inputs[i].value=picks[i];});
            grid.onchange();
            note.textContent="Item loaded. Set the level and choose parts. The original stays the same.";
          }catch(e){if(seq===token){source.value="";note.textContent=e.message;}}
        };
        grid.addEventListener("input",e=>{if(e.target!==level){seq++;source.value="";bl4Base=null;}});
      }
      box.build=async()=>{
        if(game==="bl4" && bl4Base?.code){
          if(!level.reportValidity())throw Error("Check the item level.");
          return {code:bl4Base.code,name:bl4Base.name||"Custom gear",level:Number(level.value),scratch:true};
        }
        if(!level.reportValidity())throw Error("Check the item level.");
        const result=await request([...inputs.map(s=>Number(s.value)),Number(level.value)]);
        if(!result.code)throw Error(result.error || "This item could not be created.");
        return {code:result.code,name:inputs[0].selectedOptions[0].text,scratch:true};
      };
    }catch(e){note.textContent=e.message;}
  }

  async function hybrid(base) {
    const game=cfg.game;
    const {box,body,note,next}=builder("Hybrid · "+base.name);
    next.disabled=true;
    const donor=el("select","","input",{"aria-label":"Item to mix with"});
    donor.add(new Option("Choose an item from this save",""));
    items.forEach((it,i)=>{if(it.code && it.code!==base.code)donor.add(new Option((it.name||"Gear")+" · "+it.bag+" #"+it.index,i));});
    const picks=el("div","","factory-picks");
    body.append(donor,picks);
    const read=code=>api("/api/item_draft",{body:{game,code}});
    let seq=0;
    donor.onchange=async()=>{
      const id=++seq;
      picks.replaceChildren();next.disabled=true;
      if(!donor.value)return;
      try{
        const [a,b]=await Promise.all([read(base.code),read(items[donor.value].code)]);
        if(id!==seq || !box.open)return;
        const edits=[];
        const add=(title,apply)=>{
          const input=el("input","","",{type:"checkbox"});
          const label=el("label");label.append(input,document.createTextNode(title));picks.append(label);
          edits.push({input,apply});
          input.onchange=()=>next.disabled=!edits.some(e=>e.input.checked);
        };
        if(oak || game==="bl4"){
          for(const group of a.groups){
            const src=b.groups.find(g=>g.id===group.id);
            if(!src)continue;
            for(const v of new Set(src.values)){
              const asset=src.options.find(o=>o.value===v);
              if(asset && !group.values.includes(v) && group.options.some(o=>o.value===v && o.path===asset.path))
                add(group.label+" + "+asset.label,m=>m.groups.find(g=>g.id===group.id).values.push(v));
            }
          }
        }else{
          if(a.fields[6].label!==b.fields[6].label || (game!=="bl1" && a.fields[0].value!==b.fields[0].value))
            throw Error("Choose gear from the same game and DLC.");
          b.fields.forEach((f,i)=>{
            if((game==="bl1" ? !/^(Body|Left|Right|Grip|Magazine|Barrel|Sight|Stock|Action|Accessory|Material|Prefix|Title)$/.test(f.label) : i<6) || f.value==="" || f.value===a.fields[i].value)return;
            const opt=b.catalogs?.[f.catalog]?.find(o=>o.value===f.value);
            if(game!=="bl1" && !opt?.path)return;
            add(f.label+" → "+(opt?.label || f.value),m=>m.fields[i].value=f.value);
          });
        }
        note.textContent=edits.length?"Choose the parts to mix into a new copy. The game may reject unusual combinations.":"These items have no different parts to swap. Choose another item.";
        box.build=()=>{
          const model=structuredClone(a);
          edits.filter(e=>e.input.checked).forEach(e=>e.apply(model));
          if(model.groups?.some(g=>g.values.length>g.max))throw Error("Too many parts. Select fewer.");
          return {model,code:base.code,name:"Hybrid · "+base.name};
        };
      }catch(e){note.textContent=e.message;}
    };
    note.textContent="Both original items stay unchanged.";
  }

  async function openParts(templateKind = "", seed = null) {
    const dialog = document.getElementById("partsDialog");
    if (!ctx.state.ready || (!focusItem && !templateKind && !seed) || ctx.state.busy || dialog.open) return;
    const game = cfg.game;
    const item = seed || (templateKind ? {} : focusItem);
    const path = ctx.state.working || ctx.state.selected?.path;
    if (!path) return;
    const bag = currentBag;
    const query = new URLSearchParams(
      seed ? {} : templateKind ? { bag, kind: templateKind } : { game, path, bag, index: item.index, user_id: ctx.getUserId() }
    );
    const model = seed ? seed.model || await api("/api/item_draft",{body:{game,code:seed.code}}) : await api(`${templateKind ? "/api/bl1/gear_template" : "/api/item_editor"}?${query}`);
    if (ctx.state.game !== game || (ctx.state.working || ctx.state.selected?.path) !== path ||
        currentBag !== bag || (!seed && !templateKind && focusItem !== item) || dialog.open) return;
    if (seed) {
      if (!model.fields) throw new Error(model.error || "This code can't be edited.");
      model.name=seed.name || "Custom gear";
      if (seed.level) {
        for(const f of model.fields) if (f.id==="level" || ["Grade","Game stage"].includes(f.label)) f.value=seed.level;
      }
    }

    if (game==="bl4" && model.guided) {
      const field=model.fields[0];
      model.guided.level=Number(field.value);
      model.groups.forEach((group,i)=>{
        const original=model.guided.parts[i];
        const expanded=original.flatMap(t=>{
          const match=t.match(/^\{(\d+):\[([\d ]+)\]\}$/);
          return match ? match[2].trim().split(/\s+/).map(n=>"{"+match[1]+":"+n+"}") : [t];
        });
        if (expanded.join()!==group.values.join())model.guided.parts[i]=group.values.slice();
      });
      model.fields=[{label:"Decoded item and part tokens",type:"textarea",value:field.decoded,options:field.options}];
      model.groups=[];
    }
    const fieldHost = document.getElementById("partsFields");
    const groupHost = document.getElementById("partsGroups");
    const guidedHost = document.getElementById("guidedParts");
    const preview = document.getElementById("bl1GearPreview");

    const willow = ["bl2", "tps", "aodk"].includes(game);
    preview.classList.toggle("hidden", game !== "bl1" && !willow);
    dialog.classList.toggle("has-gear-preview", game === "bl1" || willow);
    preview.querySelector("h3").textContent = willow ? "Model & estimates" : "Live Stat Card";
    fieldHost.replaceChildren();
    groupHost.replaceChildren();
    guidedHost.replaceChildren();
    guidedHost.hidden=false;
    dialog.querySelector(".part-modes")?.remove();
    fieldHost.classList.remove("hidden");
    document.getElementById("partsError").textContent = "";
    document.getElementById("partsTitle").textContent = model.name || "Edit item";
    document.getElementById("partsGame").textContent = window.StudioAPI.GAMES_META[game]?.name || game;
    document.getElementById("partsHelp").textContent = model.help || "";
    document.getElementById("partsCreate").textContent = bag==="gun_rack" ? "Save as new backpack item" : "Save as new item";
    document.getElementById("partsCreate").classList.toggle("hidden", !!templateKind || !!seed);
    document.getElementById("partsApply").textContent = templateKind || seed ? `Add gear to ${bagLabel(bag)}` : "Apply changes";

    function catalog(opts, parent, assetPaths = false) {
      const id = `catalog-${dialog.querySelectorAll("datalist").length}`;
      const list = document.createElement("datalist");
      list.id = id;
      const names = new Map();
      for (const option of opts || []) {
        const node = document.createElement("option");
        node.value = assetPaths ? option.value : `${option.label} [${option.value}]`;
        node.label = option.path || option.label;
        names.set(String(option.value), node.value);
        list.append(node);
      }
      parent.append(list);
      return { id, names };
    }

    function control(value, choices) {
      const input = document.createElement("input");
      input.className = "input";
      input.value = choices?.names.get(String(value)) ?? value ?? "";
      if (choices?.names.size) input.setAttribute("list", choices.id);
      return input;
    }

    function choiceValue(input) {
      const value = input.value.trim();
      if (game === "bl4") {
        if (value.startsWith("{") && value.endsWith("}")) return value;
        const start = value.lastIndexOf("[{");
        if (start >= 0 && value.endsWith("]")) return value.slice(start + 1, -1);
        return value;
      }
      return value.match(/\[(\d+)\]$/)?.[1] ?? value;
    }

    const catalogs = Object.fromEntries(
      Object.entries(model.catalogs || {}).map(([key, opts]) => [key, catalog(opts, fieldHost)])
    );

    const fields = (model.fields || []).map((field) => {
      const label = document.createElement("label");
      label.textContent = field.label;
      const choices = catalogs[field.catalog] ||
        (field.type !== "select" && field.options?.length ? catalog(field.options, label, game === "bl1") : null);
      const input = field.type === "textarea" || field.type === "select"
        ? document.createElement(field.type)
        : control(field.value, choices);
      input.className = "input";
      if (field.type === "select") {
        input.replaceChildren(...field.options.map(({ label: l, value: v }) => new Option(l, v)));
        input.value = field.value;
      } else if (field.type === "textarea") {
        label.className = "parts-wide";
        input.value = field.value;
        input.rows = 8;
        input.spellcheck = false;
      } else if (field.type === "number" && !choices) {
        input.type = "number";
        if (field.min != null) input.min = field.min;
        if (field.max != null) input.max = field.max;
      }
      label.append(input);
      fieldHost.append(label);
      return { id: field.id, input, choices, value: () => (field.type === "textarea" ? input.value : choiceValue(input)) };
    });

    const groups = (model.groups || []).map((group) => {
      const region = el("section", "", "part-group");
      const rows = el("div", "", "part-rows");
      const add = btn("Add part", null, "ghost");
      const list = catalog(group.options, region);
      const heading=el("h3",group.label);
      const count=el("span","","part-limit");
      heading.append(count);
      const find=el("input","","input",{type:"search",placeholder:"Filter parts by name","aria-label":"Filter "+group.label});
      const paths=new Map((group.options||[]).map(o=>[String(o.value),o.path||""]));
      function filterRows(){
        const q=find.value.trim().toLowerCase();
        let shown=0;
        for(const row of rows.children){
          const input=row.querySelector("input"), id=choiceValue(input);
          row.hidden=!!q && ![id,input.value,list.names.get(id),paths.get(id)].join(" ").toLowerCase().includes(q);
          if(!row.hidden)shown++;
        }
        count.textContent=(q?shown+" shown / ":"")+rows.children.length+" / "+group.max;
      }
      find.addEventListener("input",e=>{e.stopPropagation();filterRows();});
      find.addEventListener("keydown",e=>{if(e.key==="Enter")e.preventDefault();});
      function sync(){
        filterRows();
        // Enforce the full group limit even while some parts are hidden.
        add.disabled=rows.children.length>=group.max;
        for(const copy of rows.querySelectorAll(".part-copy"))copy.disabled=add.disabled;
        refreshStack();
      }
      const stack=el("div","","form-grid part-stack");
      const source=el("select","","input",{"aria-label":"Stack "+group.label});
      const copies=el("input","","input",{type:"number",value:1,min:1,max:group.max,"aria-label":"Copies to add"});
      const stackNote=el("p","","muted tiny",{role:"status"});
      const repeat=btn("Add copies",()=>{
        const n=Number(copies.value);
        if(!source.value || !Number.isInteger(n) || n<1 || n>group.max-rows.children.length){
          stackNote.textContent="Choose a part and a count within the remaining "+(group.max-rows.children.length)+" slots.";
          return;
        }
        for(let i=0;i<n;i++)append(source.value);
        stackNote.textContent="Added "+n+" copies. We haven't confirmed that extra copies stack or stay on the item in game.";
        rows.dispatchEvent(new Event("input",{bubbles:true}));
      });
      function refreshStack(){
        const previous=source.value;
        const ids=[...new Set([...rows.querySelectorAll("input")].map(choiceValue).filter(id=>list.names.has(id)))];
        source.replaceChildren(...ids.map(id=>new Option(list.names.get(id),id)));
        if(ids.includes(previous))source.value=previous;
        stack.classList.toggle("hidden",!ids.length);
        repeat.disabled=rows.children.length>=group.max;
      }
      stack.append(source,copies,repeat);
      rows.addEventListener("input",refreshStack);
      region.append(heading, find, rows, add,stack,stackNote);
      groupHost.append(region);

      function append(value) {
        if (rows.children.length >= group.max) return;
        const row = el("div", "", "part-row");
        const input = control(value, list);
        input.placeholder = "Search by name";
        input.required = true;
        const remove = btn("Remove", () => {
          row.remove();
          sync();
        }, "ghost");
        const copy=btn("Copy",()=>{
          const next=append(choiceValue(input));
          if(next){row.after(next.parentElement);next.focus();next.select();}
        },"ghost part-copy",{title:"Duplicate this part beside the original"});
        const order=el("div","","part-order");
        for (const [symbol,up] of [["↑",true],["↓",false]]) {
          const label=up?"Move part up":"Move part down";
          order.append(btn(symbol,()=>{
            const adjacent=up?row.previousElementSibling:row.nextElementSibling;
            if (!adjacent) return;
            if(up) adjacent.before(row); else adjacent.after(row);
            rows.dispatchEvent(new Event("input",{bubbles:true}));
            input.focus();
          },"ghost",{title:label,"aria-label":label}));
        }
        row.append(input,order,copy,remove);
        rows.append(row);
        sync();
        return input;
      }

      function reset(){
        stackNote.textContent="";
        rows.replaceChildren();
        for (const v of group.values || []) append(v);
        sync();
      }
      reset();
      add.onclick = () => append("")?.focus();
      return {
        id: group.id,reset,
        value: () => [...rows.querySelectorAll("input")].map(choiceValue).filter(Boolean),
      };
    });

    const form = document.getElementById("partsForm");
    const orderedValues = () => fields.map((field) => field.value());
    guidedHost.classList.remove("hidden");
    const bl4Parts=game==="bl4" && model.guided ? window.studioParts4({model,fieldHost,guidedHost,form,fields}) : null;
    const readEdit=()=>bl4Parts ? bl4Parts.read() : oak ? {
      fields:Object.fromEntries(fields.map(f=>[f.id,f.value()])),
      groups:Object.fromEntries(groups.map(g=>[g.id,g.value()])),
    } : {values:orderedValues(),kind:templateKind || model.gear_kind};
    const encode=async()=>{
      if(seed?.scratch && bl4Parts && readEdit().guided && !readEdit().guided.parts.some(g=>g.length))
        throw Error("Add at least one part before generating a code.");
      if(seed?.scratch && !bl4Parts && !(oak ? groups[0].value().length : orderedValues().slice(6,14).some(v=>v!=="" && Number(v)!==(model.fields[6].label==="Body"?131071:65535))))
        throw Error("Add at least one gear part before generating a code.");
      const draft=await api("/api/item_draft",{body:{game,code:model.code,edit:readEdit()}});
      if(!draft.ok || !draft.code) throw new Error(draft.error || "These parts can't be made into an item.");
      return draft.code;
    };
    form.querySelector(".draft-controls")?.remove();
    {
      const controls=el("div","","draft-controls");
      const message=el("span","","muted tiny",{role:"status"});
      const output=el("textarea","","input",{readOnly:true,rows:2,"aria-label":"Item code checked"});
      output.hidden=true;
      const check=btn("Generate code",async()=>{
        if(!form.reportValidity()) return;
        const snapshot=JSON.stringify(readEdit());
        check.disabled=true;
        try {
          const code=await encode();
          if(!dialog.open || snapshot!==JSON.stringify(readEdit()))return;
          output.value=code;output.hidden=false;copy.hidden=false;output.select();
          message.textContent="Code checked · Your items haven't changed";
        }catch(err){message.textContent=err.message;}
        finally{check.disabled=false;}
      });
      const copy=btn("Copy code",async()=>{
        try{await navigator.clipboard.writeText(output.value);message.textContent="Code copied";}
        catch{output.focus();output.select();message.textContent="Press Ctrl+C to copy";}
      });
      copy.hidden=true;
      controls.append(check);
      if(!willow){
        const defaults=fields.map(f=>f.input.value);
        const lv=Number(ctx.state.summary?.level);
        const level=fields.find((f,i)=>f.id==="level" || model.fields[i].label==="Gear level");
        if(level && lv>0 && lv<=Number(level.input.max)) controls.append(btn("Match level "+lv,()=>{
          level.input.value=String(lv);
          level.input.dispatchEvent(new Event("input",{bubbles:true}));
        }));
        controls.append(btn("Reset edits",()=>{
          fields.forEach((f,i)=>f.input.value=defaults[i]);
          groups.forEach(g=>g.reset());
          bl4Parts?.reset();
          form.dispatchEvent(new Event("input"));
        }));
      }
      controls.append(copy,message,output);
      document.getElementById("partsHelp").after(controls);
      const invalidate=e=>{if(e?.type==="click" && !e.target.closest("#guidedParts button,.part-modes button"))return;message.textContent="";output.hidden=true;copy.hidden=true;output.value="";};
      form.addEventListener("input",invalidate);
      form.addEventListener("click",invalidate);
      const changes=new MutationObserver(invalidate);
      changes.observe(groupHost,{childList:true,subtree:true});
      dialog.addEventListener("close",()=>{changes.disconnect();form.removeEventListener("input",invalidate);form.removeEventListener("click",invalidate);},{once:true});
    }
    dialog.showModal();
    if (oak && item) {
      const names=groups.map((g,i)=>new Map(model.groups[i].options.map(o=>[String(o.value),o.path||o.label])));
      const describe=()=>{
        const selected=Object.fromEntries(fields.map((f,i)=>{
          const field=model.fields[i], value=f.value();
          const option=field.options?.find(o=>String(o.value)===String(value));
          return [field.label,option?.path||option?.label||value];
        }));
        const parts=groups.flatMap((g,i)=>g.value().map(id=>({
          name: names[i].get(String(id))||id,
          id,
        })));
        return {
          ...item,
          name: item.name,
          manufacturer: selected.Manufacturer || item.manufacturer,
          item_type: item.type_name || item.item_type || item.kind,
          rarity: item.rarity,
          parts,
          element: parts.map(p=>p.name).find(p=>/element|incendiary|corrosive|shock|cryo|radiation/i.test(p)) || item.element || "",
        };
      };
      const update=()=>{
        preview.classList.remove("hidden");
        dialog.classList.add("has-gear-preview");
        preview.querySelector("h3").textContent="Item card";
        preview.querySelector("[role=status]").textContent="Live selected parts";
        const card=preview.querySelector("#bl1GearPreviewCard");
        card.className="";
        card.replaceChildren(window.StudioUI.renderItemCard(describe(), game));
      };
      update();
      form.addEventListener("input",update);
      form.addEventListener("change",update);
      const observer=new MutationObserver(update);
      observer.observe(groupHost,{childList:true,subtree:true});
      dialog.addEventListener("close",()=>{form.removeEventListener("input",update);form.removeEventListener("change",update);observer.disconnect();},{once:true});
    }
    if (willow) {
      window.bindWillowGearPreview({ api, dialog, form, host: preview, model, game, fields,
        fieldHost, guidedHost, getValues: orderedValues, item });
    }
    if (game === "bl1" && window.bindBl1GearPreview) {
      window.bindBl1GearPreview({
        api,
        dialog,
        form,
        host: preview,
        getValues: orderedValues,
        fieldLabels: (model.fields || []).map(f=>f.label),
        kind: templateKind || model.gear_kind || item?.kind || "weapon",
        edition: model.edition || (ctx.state.summary?.enhanced ? "enhanced" : "classic"),
        compare: !templateKind,
      });
    }

    document.getElementById("partsClose").onclick = () => dialog.close();
    form.onsubmit = async (e) => {
      e.preventDefault();
      const error = document.getElementById("partsError");
      error.textContent = "";
      const values = orderedValues();
      const ops = seed ? null : templateKind ? { bag, build_bl1: { kind: templateKind, values } } : {
        bag, indexes: [item.index], original_code: model.code,
        part_edit: readEdit(),
        create_item: e.submitter?.id === "partsCreate",
      };
      try {
        const button=e.submitter || document.getElementById("partsApply");
        if(form.dataset.saving) return;
        form.dataset.saving="1";
        button.disabled=true;
        let res;
        try {
          const code=seed ? await encode() : null;
          if (!dialog.open || ctx.state.game!==game || (ctx.state.working || ctx.state.selected?.path)!==path || currentBag!==bag) return;
          res=await runItemOps(seed ? {bag, import_items:[{code,bag}]} : ops);
        } finally {
          delete form.dataset.saving;
          button.disabled=false;
        }
        if (res?.ok) {
          dialog.close();
          if(seed) document.getElementById("gearLibrary").close();
        }
        else error.textContent = res?.error || "Could not apply item changes.";
      } catch (err) {
        error.textContent = err.message;
      }
    };
  }

  function catalogBag() {
    const bag = normalizeBag(currentBag);
    if (["bank", "stash", "lost_loot", "dlc_backpack"].includes(bag) && writable(currentBag)) return currentBag;
    if (bags.map(normalizeBag).includes("backpack") && writable("backpack")) return "backpack";
    return writable(currentBag) ? currentBag : "backpack";
  }

  // Reusable Item Catalog Browser
  function openGearLibrary() {
    if (!cfg.hasLibrary || !cfg.libraryEndpoint) return;
    if (!writable(currentBag) && !writable(catalogBag())) return;
    const dialog = document.getElementById("gearLibrary");
    if (dialog.open) return;
    const searchInput = document.getElementById("gearSearch");
    const typeSel = document.getElementById("gearType");
    const raritySel = document.getElementById("gearRarity");
    const destEl = document.getElementById("gearDest");
    const levelField = document.getElementById("gearLevelField");
    const levelInput = document.getElementById("gearLevel");
    const countEl = document.getElementById("gearCount");
    const resultsEl = document.getElementById("gearResults");
    const statusEl = document.getElementById("gearStatus");
    const addBtn = document.getElementById("gearAdd");
    const prevBtn = document.getElementById("gearPrev");
    const nextBtn = document.getElementById("gearNext");
    const destBag = catalogBag();

    document.getElementById("gearLibraryTitle").textContent = cfg.libraryTitle || "Item catalog";
    document.getElementById("gearLibrarySource").textContent = cfg.librarySource;
    destEl.textContent = `Adds to ${bagLabel(destBag)}. Install when ready.`;
    addBtn.textContent = `Add to ${bagLabel(destBag)}`;
    levelField.classList.toggle("hidden", !cfg.libraryLevelInput);
    levelInput.disabled = !cfg.libraryLevelInput;
    levelInput.max = ({aodk:"35",tps:"70",bl3:"72",ttwl:"40",bl4:"70"})[cfg.game] || "90";
    levelInput.value = ["tps","aodk","bl3","ttwl","bl4"].includes(cfg.game) && ctx.state.summary?.level > 0
      ? String(Math.min(Number(levelInput.max), ctx.state.summary.level)) : cfg.game==="aodk" ? "35" : "";
    levelInput.required = cfg.game === "aodk";
    levelField.firstChild.textContent = levelInput.required ? "Import level (1–35)" : "Import at level (optional)";
    levelInput.placeholder = levelInput.required ? "1–35" : "Keep catalog level";
    searchInput.value = "";
    typeSel.replaceChildren(new Option("All types", ""));
    raritySel.replaceChildren(new Option("All rarities", ""));
    statusEl.textContent = "";
    countEl.textContent = "";
    resultsEl.replaceChildren();
    addBtn.disabled = true;
    typeSel.hidden = raritySel.hidden = false;
    const clear = document.getElementById("gearReset");
    clear.onclick = () => {
      clearTimeout(debounce);
      searchInput.value = typeSel.value = raritySel.value = "";
      resetPage();
      renderLib().catch(ctx.showError);
      searchInput.focus();
    };

    let offset = 0;
    let request = 0;
    let nextOffset = null;
    const previousOffsets = [];
    const selectedCodes = new Set();
    let filtersReady = false;

    function fillFilter(sel, label, values) {
      const previous = sel.value;
      sel.replaceChildren(new Option(label, ""));
      for (const value of values || []) sel.add(new Option(value, value));
      if ([...sel.options].some((opt) => opt.value === previous)) sel.value = previous;
      sel.hidden = sel.options.length < 2;
    }

    function updateSel() {
      addBtn.disabled = !selectedCodes.size;
      statusEl.textContent = selectedCodes.size ? `${selectedCodes.size} selected` : "";
    }

    async function renderLib() {
      const current = ++request;
      countEl.textContent="Loading catalog…";
      prevBtn.disabled = nextBtn.disabled = true;
      const q = searchInput.value.trim();
      const data = await api(`${cfg.libraryEndpoint}?${new URLSearchParams({
        query: q, offset: String(offset), type: typeSel.value, rarity: raritySel.value
      })}`);
      if (!dialog.open || current !== request) return;
      if (!filtersReady || data.filters) {
        fillFilter(typeSel, "All types", data.filters?.types || []);
        fillFilter(raritySel, "All rarities", data.filters?.rarities || []);
        filtersReady = true;
      }
      const rows = data.items || data.results || [];
      const total = data.total ?? rows.length;
      countEl.textContent = rows.length ? `${offset + 1}–${offset + rows.length} of ${total.toLocaleString()}` : "No matching gear";
      nextOffset = data.next ?? (rows.length && offset + rows.length < total ? offset + rows.length : null);
      prevBtn.disabled = !previousOffsets.length;
      nextBtn.disabled = nextOffset == null;
      resultsEl.replaceChildren();
      const importLevel = cfg.libraryLevelInput && levelInput.value.trim() ? Number(levelInput.value) : null;
      for (const row of rows) {
        const code = row.code || row.serial;
        const label = el("label", "", "gear-row");
        const chk = el("input", "", "", { type: "checkbox" });
        chk.disabled=!!row.frame;
        chk.checked = !row.frame && selectedCodes.has(code);
        chk.onchange = () => {
          if (chk.checked) selectedCodes.add(code);
          else selectedCodes.delete(code);
          updateSel();
        };
        const card = window.StudioUI.renderItemCard
          ? window.StudioUI.renderItemCard({
              ...row,
              level: importLevel || row.level,
              type_name: row.type || row.gear || row.itemType,
              item_type: row.type || row.gear || row.itemType,
              code,
            }, cfg.game, { compact: true })
          : el("strong", row.name || code);
        label.append(chk, card);
        if (cfg.game==="bl4" && options.openBuilder && code) {
          const customize=btn("Simple",event=>{
            event.preventDefault();
            event.stopPropagation();
            dialog.close();
            options.openBuilder("simple",code);
          },"ghost");
          customize.title="Open a copy in the Simple builder";
          label.append(customize);
        }
        if (hasCap("parts_edit") && code) {
          const customize=btn(row.frame?"Finish build":"Customize",async event=>{
            event.preventDefault();
            event.stopPropagation();
            if(!levelInput.disabled && !levelInput.reportValidity())return;
            customize.disabled=true;
            try {
              await openParts("",{...row,code,scratch:!!row.frame,type_name:row.type || row.gear,
                level:levelInput.disabled ? null : Number(levelInput.value) || null});
            } catch(err) {statusEl.textContent=err.message;}
            finally {customize.disabled=false;}
          },"ghost");
          customize.title = row.frame ? "Choose parts for this item before adding it" : "Change parts before adding a copy";
          label.append(customize);
        }
        resultsEl.append(label);
      }
      updateSel();
    }

    let debounce;
    dialog.onclose = () => {
      request++;
      clearTimeout(debounce);
    };
    function resetPage() {
      offset = 0;
      previousOffsets.length = 0;
      prevBtn.disabled = nextBtn.disabled = true;
    }
    searchInput.oninput = () => {
      clearTimeout(debounce);
      request++;
      resetPage();
      debounce = setTimeout(() => renderLib().catch(ctx.showError), 160);
    };
    typeSel.onchange = raritySel.onchange = () => {
      resetPage();
      renderLib().catch(ctx.showError);
    };
    levelInput.oninput = () => {
      renderLib().catch(ctx.showError);
    };
    prevBtn.onclick = () => {
      if (!previousOffsets.length) return;
      offset = previousOffsets.pop();
      renderLib().catch(ctx.showError);
    };
    nextBtn.onclick = () => {
      if (nextOffset == null) return;
      previousOffsets.push(offset);
      offset = nextOffset;
      renderLib().catch(ctx.showError);
    };
    document.getElementById("gearClose").onclick = () => dialog.close();
    document.getElementById("gearForm").onsubmit = async (e) => {
      e.preventDefault();
      if (!selectedCodes.size) return;
      const bag = destBag;
      const level = cfg.libraryLevelInput && levelInput.value.trim() ? Number(levelInput.value) : null;
      const ops = { bag, import_items: [...selectedCodes].map((code) => ({
        code, bag, ...(level == null ? {} : { level }),
      })) };
      const res = await runItemOps(ops);
      if (res?.ok) {
        const count = selectedCodes.size;
        dialog.close();
        ctx.status(`Added ${count} item${count === 1 ? "" : "s"} to ${bagLabel(bag)}. Install when ready.`);
      } else statusEl.textContent = res?.error || "Could not add the selected gear.";
    };

    dialog.showModal();
    searchInput.focus();
    renderLib().catch(ctx.showError);
  }

  async function load() {
    const seq = ++requestSeq;
    const path = ctx.state.working || ctx.state.selected?.path;
    checkedSet.clear();
    bags = ctx.state.bags.length ? [...ctx.state.bags] : ["backpack"];
    if (!bags.includes(currentBag)) currentBag = bags[0];
    renderBagTabs();
    buildActionBar();
    if (!path || !ctx.state.ready) {
      items = [];
      renderTable();
      return;
    }
    const data = await api(
      `/api/items?game=${encodeURIComponent(cfg.game)}&path=${encodeURIComponent(path)}&user_id=${encodeURIComponent(ctx.getUserId())}`
    );
    if (seq !== requestSeq || ctx.state.game !== cfg.game) return;
    items = data.items || [];
    if (willow) for (const row of items) {
      if (normalizeBag(row.bag)!=="backpack") continue;
      row.slot = row.equipped_slot || "";
      row.equipped = row.equip_slot > 0;
      if (row.mark) {
        row.favorite = row.mark==="Favorite";
        row.junk = row.mark==="Junk";
      }
    }
    if (Array.isArray(data.bags) && data.bags.length && !ctx.state.summary?.bags) {
      bags = data.bags;
      if (!bags.includes(currentBag)) currentBag = bags[0];
      renderBagTabs();
    }
    renderTable();
  }

  return {
    load,
    openParts,
    openGearLibrary,
    getFocusItem: () => focusItem,
    getItems: () => items,
    getCurrentBag: () => currentBag,
  };
};

// Reusable Named Equipment Loadouts panel (BL2, TPS, BL3, Wonderlands)
window.StudioUI.createLoadoutsPanel = function createLoadoutsPanel(container, ctx, game) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;
  let loadouts = [];
  let filter = "";

  container.replaceChildren();
  const bar = el("div", "", "campaign-toolbar");
  const captureBtn = btn("Save equipped gear…", () => capture(), "cyan");
  const search = el("input", "", "input", { type: "search", placeholder: "Filter loadouts…" });
  search.addEventListener("input", () => { filter = search.value.trim().toLowerCase(); render(); });
  bar.append(captureBtn, search);

  const statusEl = el("p", "", "muted tiny", { role: "status" });
  const listEl = el("div", "", "locker-rows");
  container.append(bar, statusEl, listEl);

  async function capture() {
    const path = ctx.state.working || ctx.state.selected?.path;
    if (!path || ctx.state.kind !== "character") return;
    const name = await modalPrompt("Save equipment loadout", "Name for this equipped loadout:", ctx.state.summary?.name || "Loadout");
    if (!name || !name.trim()) return;
    const res = await api("/api/loadouts", {
      body: { game, action: "capture", path, name: name.trim(), user_id: ctx.getUserId() },
    });
    if (!res.ok) {
      await modalPrompt("Loadout", res.error || "Failed to save loadout.", "", { input: false });
      return;
    }
    loadouts = res.loadouts || [];
    statusEl.textContent = `Saved loadout "${name.trim()}".`;
    render();
  }

  async function restore(entry, addMissing) {
    const source = ctx.state.working || ctx.state.selected?.path;
    if (!source || ctx.state.kind !== "character") return;
    const diff = await api("/api/loadouts",{body:{game,path:source,action:"diff",id:entry.id}});
    if (!diff.ok) throw new Error(diff.error || "Could not compare equipment.");
    if (diff.tallies.missing && !addMissing) {
      await modalPrompt("Missing gear", "Use Restore + add missing for " +
        diff.rows.filter(r=>r.status==="missing").map(r=>r.label).join(", "), "", {input:false});
      return;
    }
    const changes = diff.rows.filter(r=>r.status!=="equipped");
    if (!changes.length) { statusEl.textContent = "This loadout is already equipped."; return; }
    const lines = changes.map(r=>r.label+" · "+(r.current||"Empty")+" → "+r.wanted+(r.status==="missing"?" (add)":""));
    if (!await confirmBox("Restore "+entry.name+"?", lines.join("\n")+"\nReview can undo the entire change.")) return;
    if (ctx.state.game !== game || (ctx.state.working || ctx.state.selected?.path) !== source) return;
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return;
      const res = await api("/api/loadouts", {
        body: { game, action: "restore", id: entry.id, path, add_missing: addMissing, user_id: ctx.getUserId() },
      });
      if (!res.ok) {
        await modalPrompt("Restore loadout", res.error || "Failed to restore loadout.", "", { input: false });
        return;
      }
      ctx.recordChanges(res, [`Restored loadout ${entry.name}`]);
      await ctx.refreshInspect(path);
      statusEl.textContent = `Restored "${entry.name}".`;
    });
  }

  async function remove(entry) {
    if (!(await confirmBox("Delete loadout?", `Delete "${entry.name}" from your saved loadouts?`))) return;
    const res = await api("/api/loadouts", { body: { game, action: "delete", id: entry.id } });
    if (res.ok) {
      loadouts = res.loadouts || [];
      render();
    }
  }

  function render() {
    captureBtn.disabled = !ctx.state.ready || ctx.state.kind !== "character";
    listEl.replaceChildren();
    const visible = loadouts.filter((l) => !filter || String(l.name || "").toLowerCase().includes(filter));
    if (!visible.length) {
      listEl.append(el("p", loadouts.length ? "No loadouts match your filter." : "No saved loadouts for this game yet. Save a character's equipped gear to create one.", "muted tiny"));
      return;
    }
    for (const entry of visible) {
      const slots = entry.slots || entry.items || [];
      const card = el("div", "", "ws-card loadout-card");
      const head = el("div", "", "ws-card-head");
      head.append(
        el("strong", entry.name),
        el("span", `${slots.length} equipped slot(s)`, "muted tiny")
      );
      const chips = el("div", "", "gw-part-chips");
      for (const item of slots) {
        chips.append(el("span", `${item.label || item.slot || "Slot"}: ${item.item || item.name || item.code?.slice(0, 14) || "Gear"}`, "gw-part-chip"));
      }
      const actions = el("div", "", "ws-card-actions");
      actions.append(
        btn("Compare gear", () => showDiff(entry).catch(ctx.showError), "ghost", { disabled: !ctx.state.ready || ctx.state.kind !== "character" }),
        btn("Restore (reuse backpack)", () => restore(entry, false).catch(ctx.showError), "cyan", { disabled: !ctx.state.ready || ctx.state.kind !== "character" }),
        btn("Restore + add missing", () => restore(entry, true).catch(ctx.showError), "ghost", { disabled: !ctx.state.ready || ctx.state.kind !== "character" }),
        btn("Pin to My shelf", () => pinToShelf(entry).catch(ctx.showError), "ghost"),
        btn("Rename", () => rename(entry).catch(ctx.showError), "ghost"),
        btn("Delete", () => remove(entry), "pink")
      );
      const diffHost = el("div", "", "loadout-diff hidden");
      card.append(head, chips, actions, diffHost);
      card._diffHost = diffHost;
      listEl.append(card);
    }
  }

  async function showDiff(entry) {
    const path = ctx.state.working || ctx.state.selected?.path;
    if (!path) return;
    const res = await api("/api/loadouts", {
      body: { game, action: "diff", id: entry.id, path, user_id: ctx.getUserId() },
    });
    if (!res.ok) {
      await modalPrompt("Loadout comparison", res.error || "Could not compare loadout.", "", { input: false });
      return;
    }
    const tallies = res.tallies || {};
    const card = [...listEl.children].find((node) => node.querySelector("strong")?.textContent === entry.name);
    const host = card?._diffHost;
    if (!host) return;
    host.classList.remove("hidden");
    host.replaceChildren(
      el("p", `${tallies.equipped || 0} already equipped · ${tallies["in-backpack"] || 0} in backpack · ${tallies.missing || 0} missing`, "muted tiny")
    );
    const list = el("ul", "", "loadout-diff-list");
    for (const row of res.rows || []) {
      const li = el("li", "");
      li.append(
        el("strong", row.label || row.slot),
        document.createTextNode(` — ${row.status}: want ${row.wanted || "gear"}`),
        row.current ? document.createTextNode(` (now ${row.current})`) : document.createTextNode("")
      );
      list.append(li);
    }
    host.append(list);
  }

  async function pinToShelf(entry) {
    const entries = (entry.slots || []).map(item=>({
      serial:item.code, name:item.item || item.label || "Loadout gear",
      tags:["loadout",entry.name,item.label].filter(Boolean), provenance:"loadout:"+entry.name
    }));
    await window.StudioUI.pinShelfBatch(ctx, game, entries, entry.name);
  }

  async function rename(entry) {
    const name = await modalPrompt("Rename loadout", "Enter a new name", entry.name);
    if (!name?.trim() || name.trim() === entry.name) return;
    const res = await api("/api/loadouts", {body:{game,action:"rename",id:entry.id,name:name.trim()}});
    if (!res.ok) throw new Error(res.error || "Could not rename loadout.");
    loadouts = res.loadouts;
    filter = search.value = "";
    render();
  }

  async function load() {
    const res = await api(`/api/loadouts?game=${encodeURIComponent(game)}`);
    if (ctx.state.game !== game) return;
    loadouts = res.loadouts || [];
    render();
  }

  return { load, render };
};

