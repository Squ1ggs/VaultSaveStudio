"use strict";

window.StudioUI = window.StudioUI || {};

/** Vault Shelf — local offline item-code library with staged inject + export packs. */
window.StudioUI.createVaultShelfPanel = function createVaultShelfPanel(container, ctx, game) {
  const { el, btn:button, api, modalPrompt, confirmBox } = window.StudioAPI;
  const btn = (text,action,style) => button(text,()=>Promise.resolve().then(action).catch(ctx.showError),style);
  let collections = [];
  let activeId = "";
  let filter = "";
  let selected = new Set();

  container.replaceChildren();
  const root = el("div", "", "ws-stack shelf-root");
  const head = el("div", "", "ws-card");
  head.append(
    el("h3", "My shelf", "ws-card-title"),
    el("p", "Keep favourite gear here, use it on any character, or share it as a pack.", "muted tiny")
  );

  const toolbar = el("div", "", "ws-card-actions");
  const shelfSelect = el("select", "", "input");
  const search = el("input", "", "input", { type: "search", placeholder: "Filter shelf by name, tag, or code…" });
  const newBtn = btn("New shelf…", () => createShelf(), "ghost");
  const renameBtn = btn("Rename…", () => renameShelf(), "ghost");
  const deleteBtn = btn("Delete shelf", () => deleteShelf(), "pink");
  const importBtn = btn("Import pack…", () => importPack(), "ghost");
  const dropBtn = btn("Import drop list…", () => importDropBridge(), "ghost");
  const exportBtn = btn("Export pack…", () => exportPack(), "ghost");
  const injectBtn = btn("Add to this save", () => stageInject(), "cyan");
  injectBtn.title = "Add the selected shelf items to this save";
  toolbar.append(shelfSelect, search, newBtn, renameBtn, deleteBtn, importBtn, dropBtn, exportBtn, injectBtn);
  head.append(toolbar);

  const status = el("p", "", "muted tiny", { role: "status" });
  const list = el("div", "", "locker-rows shelf-list shelf-virtual");
  list.style.cssText = "max-height:min(60vh,640px);overflow:auto;position:relative;";
  root.append(head, status, list);
  container.append(root);

  let filteredEntries = [], page = 0;
  const pageSize = 40;
  const mark = el("select","","input",{"aria-label":"Filter by mark"});
  mark.append(new Option("All marks",""),new Option("Favorites","favorite"),new Option("Trash","trash"));
  const clear = btn("Clear selection",()=>{selected.clear();renderEntries();});
  const destination = el("select","","input",{"aria-label":"Destination bag"});
  const level = el("input","","input",{type:"number",min:1,max:({bl1:69,bl2:90,tps:70,aodk:35})[game] || 90,
    placeholder:"Keep levels","aria-label":"Optional import level"});
  const controls = el("div","","ws-card-actions shelf-destination");
  controls.append(clear,el("span","Add selected to"),destination);
  if (["bl1","bl2","tps","aodk"].includes(game)) controls.append(el("span","Level"),level);
  controls.append(injectBtn);
  head.append(controls);
  search.after(mark);
  if (!["bl3","ttwl"].includes(game)) dropBtn.remove();
  const pager = el("div","","shelf-pager");
  const pageText = el("span");
  const prev = btn("Previous",()=>{page--;renderEntries();list.scrollTop=0;});
  const next = btn("Next",()=>{page++;renderEntries();list.scrollTop=0;});
  pager.append(prev,pageText,next);
  list.before(pager);
  function resetPage() {page=0;list.scrollTop=0;renderEntries();}
  search.oninput = ()=>{filter=search.value.trim().toLowerCase();resetPage();};
  mark.onchange = resetPage;
  shelfSelect.onchange = ()=>{activeId=shelfSelect.value;selected.clear();resetPage();};

  function activeShelf() {
    return collections.find((row) => row.id === activeId) || collections[0] || null;
  }

  function renderSelect() {
    const previous = activeId;
    shelfSelect.replaceChildren();
    if (!collections.length) {
      shelfSelect.add(new Option("No shelves yet", ""));
      activeId = "";
      return;
    }
    for (const row of collections) {
      shelfSelect.add(new Option(`${row.name} (${row.entryCount})`, row.id));
    }
    activeId = collections.some((row) => row.id === previous) ? previous : collections[0].id;
    shelfSelect.value = activeId;
  }

  function buildEntryCard(shelf, entry) {
    const card = el("div", "", "ws-card shelf-card");

    const top = el("div", "", "ws-card-head");
    const checkLabel = el("label", "", "locker-check-row");
    const chk = el("input", "", "", { type: "checkbox" });
    chk.checked = selected.has(entry.id);
    chk.onchange = () => {
      if (chk.checked) selected.add(entry.id);
      else selected.delete(entry.id);
      updateStatus();
    };
    checkLabel.append(chk, el("strong", entry.name || "Shelf item"));
    top.append(checkLabel, el("span", entry.level != null ? `Lv ${entry.level}` : "", "muted tiny"));
    const markLabel = entry.mark === "favorite" ? "Favorite" : entry.mark === "trash" ? "Trash" : "";
    const meta = [markLabel, entry.manufacturer, entry.rarity, entry.itemType, entry.provenance, ...(entry.tags || [])]
      .filter(Boolean).join(" · ");
    card.append(top);
    if (meta) card.append(el("p", meta, "muted tiny"));
    card.append(el("code", entry.serial, "gw-code-text mono tiny"));
    const actions = el("div", "", "ws-card-actions");
    const setMark = async (mark) => {
      await api("/api/shelf", { body: { action: "mark", collection_id: shelf.id, entry_id: entry.id, mark } });
      await load();
    };
    actions.append(
      btn(entry.mark === "favorite" ? "Unfavorite" : "Favorite", () => setMark(entry.mark === "favorite" ? "" : "favorite"), "ghost"),
      btn(entry.mark === "trash" ? "Unmark trash" : "Trash", () => setMark(entry.mark === "trash" ? "" : "trash"), "ghost"),
      btn("Copy code", async () => {
        if (!navigator.clipboard?.writeText) throw new Error("Could not copy. Select the code and copy it yourself.");
        await navigator.clipboard.writeText(entry.serial);
        ctx.status("Copied shelf code");
      }, "ghost"),
      btn("Remove", async () => {
        if (!(await confirmBox("Remove shelf item?", `Remove "${entry.name}" from ${shelf.name}?`))) return;
        await api("/api/shelf", { body: { action: "remove", collection_id: shelf.id, entry_id: entry.id } });
        selected.delete(entry.id);
        await load();
      }, "pink")
    );
    card.append(actions);
    return card;
  }

  function updateStatus() {
    const hidden = selected.size - filteredEntries.filter(entry=>selected.has(entry.id)).length;
    injectBtn.disabled = !ctx.state.ready || !selected.size || !destination.value;
    clear.disabled = !selected.size;
    status.textContent = filteredEntries.length+" matches · "+selected.size+" selected"+
      (hidden ? " ("+hidden+" outside this filter)" : "");
  }

  function renderEntries() {
    const shelf = activeShelf();
    list.replaceChildren();
    renameBtn.disabled = deleteBtn.disabled = !shelf;
    exportBtn.disabled = !shelf?.entries?.length;
    const words = filter.split(/\s+/).filter(Boolean);
    const entries = shelf?.entries || [];
    const ids = new Set(entries.map(e=>e.id));
    selected = new Set([...selected].filter(id=>ids.has(id)));
    filteredEntries = entries.filter(entry=>{
      if (mark.value && entry.mark !== mark.value) return false;
      const hay = [entry.name,entry.serial,entry.manufacturer,entry.rarity,entry.itemType,entry.notes,
        entry.provenance,...(entry.tags||[])].filter(Boolean).join(" ").toLowerCase();
      return words.every(word=>hay.includes(word));
    });
    updateStatus();
    const pages = Math.ceil(filteredEntries.length / pageSize);
    page = Math.min(page, Math.max(0,pages-1));
    pager.hidden = pages < 2;
    prev.disabled = page === 0;
    next.disabled = page+1 >= pages;
    pageText.textContent = (page+1)+" / "+pages;
    if (!filteredEntries.length) {
      list.append(el("p", !shelf ? "Create a shelf or pin gear from the inventory." :
        entries.length ? "No items match these filters." : "Pin gear from the inventory or a named loadout.", "muted tiny"));
      return;
    }
    for (const entry of filteredEntries.slice(page*pageSize,(page+1)*pageSize)) {
      list.append(buildEntryCard(shelf,entry));
    }
  }

  let request = 0;
  async function load() {
    const current = ++request;
    const res = await api("/api/shelf?game="+encodeURIComponent(game));
    if (current !== request || ctx.state.game !== game) return;
    collections = res.collections || [];
    const prior = destination.value;
    const bags = (ctx.state.bags || []).filter(b=>["backpack","bank","stash","lost_loot"].includes(b));
    destination.replaceChildren(...bags.map(b=>new Option(window.StudioAPI.bagLabel(b),b)));
    if (bags.includes(prior)) destination.value = prior;
    renderSelect();
    renderEntries();
  }

  async function createShelf() {
    const name = await modalPrompt("New shelf", "Name for this shelf:", "My shelf");
    if (!name || !name.trim()) return;
    const res = await api("/api/shelf", { body: { action: "create", game, name: name.trim() } });
    if (!res.ok) throw new Error(res.error || "Could not create shelf");
    activeId = res.collection.id;
    await load();
  }

  async function renameShelf() {
    const shelf = activeShelf();
    if (!shelf) return;
    const name = await modalPrompt("Rename shelf", "New shelf name:", shelf.name);
    if (!name || !name.trim()) return;
    await api("/api/shelf", { body: { action: "rename", collection_id: shelf.id, name: name.trim() } });
    await load();
  }

  async function deleteShelf() {
    const shelf = activeShelf();
    if (!shelf) return;
    if (!(await confirmBox("Delete shelf?", `Delete "${shelf.name}" and everything saved on it?`))) return;
    await api("/api/shelf", { body: { action: "delete_collection", collection_id: shelf.id } });
    selected.clear();
    await load();
  }

  async function exportPack() {
    const shelf = activeShelf();
    if (!shelf) return;
    const ids = selected.size ? [...selected] : null;
    const res = await api("/api/shelf", { body: { action: "export", collection_id: shelf.id, entry_ids: ids } });
    if (!res.ok) throw new Error(res.error || "Export failed");
    const picked = await api("/api/dialog/save", {
      body: { title: "Export My shelf pack", ext: ".json", patterns: [["Shelf pack", "*.json"]] },
    });
    if (!picked.path) return;
    await api("/api/io/write", { body: { path: picked.path, text: res.text } });
    ctx.status(`Saved pack exported to ${picked.path}`);
  }

  async function importPack() {
    const picked = await api("/api/dialog/open", {
      body: { title: "Import My shelf pack", patterns: [["Shelf pack", "*.json"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    const file = await api("/api/io/read", { body: { path: picked.path } });
    if (!file.ok) return;
    const name = await modalPrompt("Import shelf pack", "Choose a new shelf name", picked.path.split(/[/\\]/).pop().replace(/\.json$/i,"").slice(0,80));
    if (!name?.trim()) return;
    const res = await api("/api/shelf", { body: { action: "import", game, name:name.trim(), text: file.text } });
    if (!res.ok) throw new Error(res.error || "Import failed");
    activeId = res.collectionId || activeId;
    await load();
    ctx.status(`Imported ${res.imported} shelf item(s) · ${res.skipped} skipped`);
  }

  async function importDropBridge() {
    const picked = await api("/api/dialog/open", {
      body: {
        title: "Choose a drop list to import",
        patterns: [["Drop lists", "*.json;*.csv;*.txt"], ["All", "*.*"]],
      },
    });
    if (!picked.path) return;
    const file = await api("/api/io/read", { body: { path: picked.path } });
    if (!file.ok) return;
    const label = await modalPrompt(
      "Name this import",
      "Give this list a name so you can find its items later. Nothing is uploaded.",
      picked.path.split(/[/\\]/).pop() || "local-dump"
    );
    if (label == null) return;
    const res = await api("/api/drop_bridge", {
      body: {
        game,
        text: file.text,
        filename: picked.path,
        source_label: label.trim() || "local-dump",
      },
    });
    if (!res.ok) throw new Error(res.error || "Import failed");
    activeId = res.collectionId || activeId;
    await load();
    ctx.status(`Imported ${res.imported} item(s) · ${res.skipped} skipped`);
  }

  async function stageInject() {
    const shelf = activeShelf();
    if (!shelf || !selected.size) return;
    const codes = (shelf.entries || []).filter((entry) => selected.has(entry.id)).map((entry) => entry.serial);
    if (!codes.length) return;
    if (!destination.value || !level.reportValidity()) return;
    const bag = destination.value;
    const target = ctx.state.working || ctx.state.selected?.path;
    const chosen = level.value ? Number(level.value) : null;
    if (!(await confirmBox(
      "Add selected gear?",
      `Add ${codes.length} shelf item(s) to ${bag}${chosen ? " at level "+chosen : ""}? You can Undo from Review before Install.`
    ))) return;
    if (ctx.state.game !== game || target !== (ctx.state.working || ctx.state.selected?.path)) return;
    const res = await ctx.applyItems({bag,import_items:codes.map(code=>({code,bag,...(chosen ? {level:chosen} : {})}))});
    if (res?.ok) {
      ctx.pushStage?.(`My shelf: added ${codes.length} item(s) to ${bag}`);
      selected.clear();
      renderEntries();
    }
  }

  async function pinCode(item) {
    const serial = item.code || item.serial;
    if (!serial) throw new Error("This item can't be saved to a shelf.");
    const name = await modalPrompt("Pin to My shelf", "Name this item", item.name || item.label || "Pinned gear");
    if (name == null) return;
    const id = await window.StudioUI.pinShelfBatch(ctx, game, [{
      serial, name: name.trim(), tags: [item.manufacturer, item.rarity, item.item_type || item.type_name].filter(Boolean),
      provenance: "pinned-from-workbench",
    }], "Workbench Pins", activeId);
    if (!id) return;
    activeId = id;
    selected.clear();
    mark.value = "";
    page = 0;
    filter = search.value = "";
    await load();
  }

  return { load, pinCode, render: renderEntries };
};

// Shared by the inspector, named loadouts and starter packs.
window.StudioUI.pinShelfBatch = async function(ctx, game, entries, suggested, preferred = "") {
  const {api, modalPrompt} = window.StudioAPI;
  if (!entries.length) throw new Error("Select some gear first.");
  const {collections = []} = await api("/api/shelf?game=" + encodeURIComponent(game));
  let id = "";
  if (collections.length) {
    const options = collections.map(row=>({label:row.name+" ("+row.entryCount+")", value:row.id}));
    options.push({label:"Create a new shelf…",value:"new"});
    id = await modalPrompt("Choose a shelf", "Pin "+entries.length+" item(s) to",
      options.find(o=>o.value===preferred)?.value || collections[0].id, {options});
    if (!id) return;
  }
  let name = "";
  if (!id || id === "new") {
    name = (await modalPrompt("Create a shelf","Name the shelf for these items",suggested))?.trim();
    if (!name) return;
    id = "";
  }
  if (ctx.state.game !== game) return;
  const res = await api("/api/shelf",{body:{game,action:"pin_many",entries,collection_id:id,name}});
  if (!res.ok) throw new Error(res.error || "Could not pin these items.");
  ctx.status(`Pinned ${res.imported} item(s) to ${res.name}`);
  return res.collectionId;
};
