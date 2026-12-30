"use strict";

window.StudioWorkspaces = window.StudioWorkspaces || {};

const VAULT_HUNTERS = { Char_DarkSiren: "Vex the Siren", Char_Paladin: "Amon the Forgeknight", Char_Gravitar: "Harlowe the Gravitar", Char_ExoSoldier: "Rafa the Exo-Soldier" };

window.StudioWorkspaces.bl4 = function createBl4Workspace(root, ctx) {
  const { el, btn, api, formatNum, modalPrompt, confirmBox, buildWorkspaceFrame } = window.StudioAPI;

  let builderPath = null;
  let builderMode = false;
  const frame = buildWorkspaceFrame(root, {
    gameId: "bl4",
    title: "Borderlands 4",
    badge: "Open · Edit · Review · Install",
    defaultTab: "character",
    tabs: [
      { id: "character", label: "Vault Hunter" },
      { id: "skills", label: "Skill Trees" },
      { id: "gear", label: "Gear" },
      { id: "profile", label: "Profile" },
      { id: "tools", label: "Tools" },
      { id: "advanced", label: "Advanced", title: "Scooter’s Toolbox" },
    ],
    onTabChange(id) {
      if (id === "skills") loadSkills().catch(ctx.showError);
      if (id !== "advanced") { builderMode = false; builderPath = null; }
      if (id === "gear") {
        gearBench.load().catch(ctx.showError);
        if (gearView === "packs") starterPanel.load().catch(ctx.showError);
      }
      if (id === "profile") profilePanel.load().catch(ctx.showError);
      if (id === "tools") { /* Saved packs live on Items. */ }
      if (id === "advanced") {
        updateToolboxMode();
        refreshToolbox();
      }
    },
  });

  const accountCard = el("div", "", "ws-card");
  accountCard.append(
    el("h3", "Account ID", "ws-card-title"),
    el("p", "Enter the Steam or Epic account ID this save belongs to. PlayStation 5 saves don't need one. Xbox cloud saves aren't available for Borderlands 4 yet.", "muted tiny")
  );
  const accountRow = el("div", "", "form-grid");
  const accountInput = el("input", "", "input", {
    placeholder: "Steam or Epic account ID",
    autocomplete: "off",
    "aria-label": "Steam or Epic account ID",
  });
  accountInput.addEventListener("change", () => ctx.setUserId(accountInput.value.trim()));
  const reloadBtn = btn("Reload save", () => {
    ctx.setUserId(accountInput.value.trim());
    ctx.reloadCurrentSave().catch(ctx.showError);
  }, "ghost");
  accountRow.append(accountInput, reloadBtn);
  accountCard.append(accountRow);

  const charPane = frame.panes.get("character");
  const heroStats = el("div", "", "ws-kpi-grid");
  const charCard = el("div", "", "ws-card");
  charCard.append(el("h3", "Character Stats & Currencies", "ws-card-title"));
  const charGrid = el("div", "", "form-grid");
  const fields = {
    set_name: makeField("Name", "text", { maxlength: 32 }),
    set_level: makeField("Level", "number", { min: 1, max: 70 }),
    set_skill_points: makeField("Skill Points", "number", { min: 0, max: 69 }),
    set_money: makeField("Cash", "number", { min: 0, max: 2147483647 }),
    set_eridium: makeField("Eridium", "number", { min: 0, max: 2147483647 }),
  };
  for (const f of Object.values(fields)) charGrid.append(f.label);
  const applyCharBtn = btn("Apply Vault Hunter edits", applyCharacter, "cyan");
  const charActions = el("div", "", "ws-card-actions");
  charActions.append(applyCharBtn);
  charCard.append(charGrid, charActions);

  const presetCard = el("div", "", "ws-card");
  presetCard.append(el("h3", "Quick Presets & Unlocks", "ws-card-title"));
  const lvRow = el("div", "", "level-row");
  const lvSlider = el("input", "", "", { type: "range", min: 1, max: 70, value: 70 });
  const lvVal = el("span", "70", "mono");
  lvSlider.oninput = () => { lvVal.textContent = lvSlider.value; };
  const lvBtn = btn("Set Level", () => ctx.applySimple({ set_level: Number(lvSlider.value) }), "cyan");
  lvRow.append(el("label", "Quick Level"), lvSlider, lvVal, lvBtn);
  const presetGrid = el("div", "", "chip-grid");
  for (const key of ["max_money", "max_premium", "items_to_level", "dedupe_backpack", "duplicate_backpack", "max_ammo_bl4", "max_sdu_bl4", "unlock_specialization_bl4", "unlock_postgame_bl4"]) {
    const def = window.StudioAPI.characterPreset("bl4", key);
    if (!def) continue;
    presetGrid.append(btn(def[0], () => ctx.applySimple(def[1], { label: def[0] }), "ghost chip"));
  }
  presetCard.append(lvRow, presetGrid);

  const charRaw = el("details", "", "raw-details");
  const charRawPre = el("pre", "", "meta-box");
  charRaw.append(el("summary", "All character details"), charRawPre);
  charPane.append(accountCard, heroStats, charCard, presetCard, charRaw);

  const skillsPane = frame.panes.get("skills");
  const skillStatus = el("p", "", "muted tiny", { role: "status" });
  const skillApply = btn("Apply skill tree edits", () => applySkills().catch(ctx.showError), "cyan");
  const skillHost = el("div");
  skillsPane.append(skillApply, skillStatus, skillHost);
  let skillState = null;

  async function loadSkills() {
    const ready = ctx.state.game === "bl4" && ctx.state.kind === "character" && ctx.state.ready;
    skillHost.replaceChildren();
    if (!ready) {
      skillStatus.textContent = "Open a Borderlands 4 character to edit skills.";
      return;
    }
    const path = ctx.state.working || ctx.state.source;
    const data = await api("/api/bl4/skills?path=" + encodeURIComponent(path) + "&user_id=" + encodeURIComponent(ctx.getUserId()));
    if (!data.ok) throw new Error(data.error || "Skills could not be read");
    skillState = data;
    skillStatus.textContent = `${VAULT_HUNTERS[data.class_name] || window.StudioAPI.niceName(data.class_name || "Vault Hunter")} · ${data.points} unspent skill points. ${data.note || ""}`;
    for (const graph of data.graphs || []) {
      const card = el("div", "", "ws-card");
      card.append(el("h3", graph.group || graph.name, "ws-card-title"));
      const grid = el("div", "", "form-grid");
      for (const node of graph.nodes || []) {
        const title = node.kind === "toggle" ? (node.label || node.name) : `${node.label || node.name} (0-${node.max})`;
        const label = el("label", title);
        const input = el("input", "", "input", { type: "number", min: 0, max: node.max, value: node.rank });
        input.dataset.skill = node.id;
        input.dataset.original = String(node.rank);
        label.append(input);
        grid.append(label);
      }
      card.append(grid);
      skillHost.append(card);
    }
  }

  async function applySkills() {
    if (!skillState) return;
    const ranks = {};
    for (const input of skillHost.querySelectorAll("input[data-skill]")) {
      if (input.value !== input.dataset.original) ranks[input.dataset.skill] = Number(input.value);
    }
    if (!Object.keys(ranks).length) {
      await modalPrompt("Nothing to apply", "Change at least one skill rank first.", "", { input: false });
      return;
    }
    await ctx.runWrite(async () => {
      const path = await ctx.ensureWorking();
      if (!path) return { ok: false };
      const res = await api("/api/bl4/skills", {
        body: { path, user_id: ctx.getUserId(), changes: { revision: skillState.revision, skills: ranks } },
      });
      if (!res.ok) {
        await modalPrompt("Skill edits were not applied", res.error, "", { input: false });
        return res;
      }
      ctx.recordChanges(res);
      await ctx.refreshInspect(path);
      await loadSkills();
      ctx.status("Borderlands 4 skill edits applied");
      return res;
    });
  }

  const gearPane = frame.panes.get("gear");
  // Same card renderer in the inventory and the two embedded builders.
  const cardStyle = `
    .studio-loot-card{--loot:#70defb;display:grid;gap:8px;padding:14px 16px;margin:10px 0;
      background:linear-gradient(115deg,#122337,#07101f 80%);border:1px solid #324561;
      border-left:4px solid var(--loot);border-radius:7px;color:#e8f6ff;font:14px/1.35 "Segoe UI",sans-serif;overflow-wrap:anywhere}
    .studio-loot-card .loot-top{display:flex;justify-content:space-between;gap:10px;color:var(--loot);
      font-size:11px;font-weight:800;letter-spacing:1.1px;text-transform:uppercase}
    .studio-loot-card .loot-name{font-size:20px;line-height:1.15;color:var(--loot);font-weight:800}
    .studio-loot-card .loot-facts{display:flex;gap:6px;flex-wrap:wrap;border-top:1px solid #304059;padding-top:8px}
    .studio-loot-card .loot-facts span{font-size:12px;padding:4px 7px;border-radius:4px;background:#ffffff0d;color:#c3dbef}
    .studio-loot-card .loot-sub{color:#c3dbef;font-size:13px}
    .studio-loot-card[hidden]{display:none}`;
  function lootCard(doc, item, draft=false) {
    if (window.StudioUI?.renderItemCard) {
      const card = window.StudioUI.renderItemCard({
        ...item,
        rarity: item.rarity || (draft ? "Builder draft" : ""),
        choices: draft ? item.choices : undefined,
      }, "bl4", { document: doc });
      card.classList.add("studio-loot-card");
      return card;
    }
    const card=doc.createElement("article");
    card.className="studio-loot-card studio-item-card";
    const add=(parent,tag,cls,value)=>{
      const node=doc.createElement(tag);node.className=cls;node.textContent=value;parent.append(node);return node;
    };
    const rarity=String(item.rarity||"");
    const color=[["legend","#ffad46"],["epic","#d3a0ff"],["uncommon","#8fdd6b"],["rare","#71baff"],["common","#d8e7f5"],["pearl","#72eee8"]]
      .find(([key])=>rarity.toLowerCase().includes(key));
    if(color)card.style.setProperty("--loot",color[1]);
    const top=add(card,"div","loot-top","");
    add(top,"span","",rarity || (draft?"Builder draft":"Gear"));
    add(top,"span","",item.level!=null && item.level!=="" ? "Level "+item.level : "");
    const kind=item.item_type || item.type_name || "Item";
    const name=String(item.name||"").replace(/^Lv\s+\d+\s+/i,"");
    add(card,"strong","loot-name",name && !name.startsWith("@U") ? name : kind);
    add(card,"div","loot-sub",[item.manufacturer,kind!==name?kind:""].filter(Boolean).join(" · "));
    const facts=add(card,"div","loot-facts","");
    const partNames=(item.parts||[]).map(p=>typeof p==="string"?p:p.name).filter(n=>n && n!==item.name);
    const labels=draft?(item.choices||[]):[item.slot,item.favorite?"Favorite":"",item.junk?"Junk":"",
      item.element||"",item.red_text||"",...partNames];
    for(const label of labels.filter(Boolean))add(facts,"span","",label);
    if(!facts.children.length)facts.remove();
    return card;
  }
  const style=el("style",cardStyle);
  gearPane.append(style);
  const gearSubNav = el("div", "", "ws-subnav");
  const btnSubInv = btn("Inventory", () => setGearView("inv"), "cyan");
  const btnSubPacks = btn("Saved packs", () => setGearView("packs"), "ghost");
  btnSubPacks.title = "Add gear from saved packs or from your other saves";
  gearSubNav.append(btnSubInv, btnSubPacks);
  const invHost = el("div", "", "ws-subpane on");
  const starterHost = el("div", "", "ws-subpane");
  let gearView = "inv";
  function setGearView(view) {
    gearView = view;
    btnSubInv.className = `btn ${view === "inv" ? "cyan" : "ghost"}`;
    btnSubPacks.className = `btn ${view === "packs" ? "cyan" : "ghost"}`;
    invHost.classList.toggle("on", view === "inv");
    starterHost.classList.toggle("on", view === "packs");
    if (view === "packs") starterPanel.load().catch(ctx.showError);
  }
  const builders = el("div", "", "ws-card-actions");
  builders.append(btn("Simple builder",()=>launchBuilder("simple"),"cyan"),
    btn("Guided builder",()=>launchBuilder("guided"),"ghost"));

  gearPane.append(gearSubNav, invHost, starterHost);
  const gearBench = window.StudioUI.createGearWorkbench(invHost, ctx, {
    game: "bl4",
    codeColLabel: "@U serial",
    note: "Choose a bag and select an item. Use Simple for quick changes or Guided to choose individual parts.",
    openBuilder: launchBuilder,
    itemCard: item=>lootCard(document,item),
    hasLibrary: true,
    libraryEndpoint: "/api/bl4_library",
    libraryTitle: "Borderlands 4 Item catalog",
    librarySource: "Item catalog from Scooter’s Toolbox",
    libraryLevelInput: true,
    hasProvenanceGuard: true,
  });

  invHost.prepend(builders);

  const profilePanel = window.StudioUI.createProfilePanel(frame.panes.get("profile"), ctx, {
    game: "bl4",
    title: "Profile, Storage Upgrades, Vault Card & Cosmetics",
    lede: "Edit storage upgrades, currencies, Vault Card points, Black Market slots and cosmetics on your Borderlands 4 account profile.",
    showClearLost: true,
    showMaxProfileSDU: true,
  });

  const toolsPane = frame.panes.get("tools");
  const starterPanel = window.StudioUI.createStarterLibraryPanel(starterHost, ctx, "bl4");
  const convertHost = el("div");
  const extras = el("div", "", "ws-stack");
  const decodeHost = el("div");
  toolsPane.append(convertHost, decodeHost, extras);
  window.StudioUI.createBl4DecodeTools(decodeHost, ctx);
  window.StudioUI.createConvertWizard(convertHost, ctx, {
    game: "bl4",
    needsUserIds: true,
    title: "Convert a save · Borderlands 4",
    lede: "Move a Borderlands 4 save between PC and PS5, or to a different Steam or Epic account.",
    patterns: [["Borderlands 4 save", "*.sav"], ["All", "*.*"]],
  });
  const guardCard = el("div", "", "ws-card");
  guardCard.append(
    el("h3", "Item check", "ws-card-title"),
    el("p", "Paste an item code to see whether it looks right. Borderlands 4 codes start with @U.", "muted tiny")
  );
  const guardInput = el("textarea", "", "input meta-box", { rows: 3, placeholder: "@U…" });
  const guardOut = el("div", "", "ws-stack");
  guardCard.append(guardInput, btn("Check item", async () => {
    const code = guardInput.value.trim();
    if (!code) return;
    const report = await api("/api/provenance", { body: { action: "inspect", game: "bl4", code } });
    guardOut.replaceChildren();
    const card = el("div", "", "ws-card");
    card.append(el("strong", window.StudioUI.verdictLabel(report.verdict)), el("p", report.summary || "", "muted tiny"));
    if (report.issues?.length) {
      const ul = el("ul", "");
      for (const issue of report.issues) ul.append(el("li", `${issue.slot}: ${issue.message}`));
      card.append(ul);
    }
    guardOut.append(card);
  }, "cyan"), guardOut);
  const playbookHost = el("div");
  extras.append(guardCard, playbookHost);
  window.StudioUI.createPlatformPlaybooks(playbookHost, ctx);

  const advPane = frame.panes.get("advanced");
  async function packedBuilderCode(win, guided) {
    const doc = win.document;
    const serialEl = doc.getElementById(guided ? "guidedOutputSerial" : "outCodeB85");
    let code = String(serialEl?.value || "").trim();
    if (code.startsWith("@U")) return code;
    const deser = String(doc.getElementById(guided ? "guidedOutputDeserialized" : "outCode")?.value || "").trim();
    if (!deser) return "";
    try {
      if (typeof win.ensureBase85SerialForYamlSave === "function") {
        code = String(win.ensureBase85SerialForYamlSave(deser) || "").trim();
      }
      if (!code.startsWith("@U") && typeof win.serializeToBase85 === "function") {
        code = String(win.serializeToBase85(deser, undefined, true) || "").trim();
      }
      if (!code.startsWith("@U") && typeof win.stxPackDeserializedToBase85BestEffort === "function") {
        code = String(await win.stxPackDeserializedToBase85BestEffort(deser) || "").trim();
      }
    } catch (_) {
      code = "";
    }
    if (code.startsWith("@U") && serialEl) serialEl.value = code;
    return code.startsWith("@U") ? code : "";
  }
  const addBuilt = btn("Add built item", async () => {
    const win = frameEl.contentWindow;
    if (!builderPath || builderPath !== ctx.state.working || ctx.state.busy) return;
    const guided = win.__ccGetBuilderUiMode?.() === "guided";
    const target = builderPath;
    const code = await packedBuilderCode(win, guided);
    if (!builderMode || frame.getTab() !== "advanced" || target !== builderPath ||
        target !== ctx.state.working || ctx.state.game !== "bl4" || ctx.state.busy ||
        guided !== (win.__ccGetBuilderUiMode?.() === "guided")) return;
    if (!code?.startsWith("@U")) {
      toolboxStatus.textContent = "Generate the item in the active builder first.";
      return;
    }
    if (toolboxDraft && win.getYamlText().text !== toolboxDraft.yaml) {
      toolboxStatus.textContent = "Apply the pending Toolbox save changes first.";
      return;
    }
    const bag = ctx.state.kind === "profile" ? "bank" : "backpack";
    const result = await ctx.applyItems({bag,import_items:[{bag,code}]});
    if (result?.ok) {
      detachDraft();
      frame.setTab("gear");
      ctx.status("Added a copy to the " + bag + ". Review before installing.");
    }
  }, "cyan");
  async function waitForToolbox() {
    await toolboxReady;
    const started = Date.now();
    let stableSince = 0;
    while (Date.now() - started < 20000) {
      try {
        const win = frameEl.contentWindow;
        const doc = frameEl.contentDocument;
        if (doc?.readyState === "complete" && typeof win?.stxEnsureFullAppScripts === "function") {
          if (!stableSince) stableSince = Date.now();
          if (Date.now() - stableSince >= 120) {
            win.document.getElementById("splashDismiss")?.click();
            win.document.documentElement.classList.toggle("studio-gear-builder", builderMode);
            return win;
          }
        } else {
          stableSince = 0;
        }
      } catch (_) { stableSince = 0; }
      await new Promise(resolve => setTimeout(resolve, 50));
    }
    throw new Error("Scooter’s Toolbox did not finish loading.");
  }
  async function launchBuilder(mode, code) {
    try {
      const path = await ctx.ensureWorking();
      if (!path || ctx.state.game !== "bl4") return;
      addBuilt.hidden = true;
      builderPath = null;
      builderMode = true;
      frame.setTab("advanced");
      toolboxStatus.textContent = "Opening builder…";
      const win = await waitForToolbox();
      await win.stxEnsureFullAppScripts();
      if (!builderMode || path !== ctx.state.working || ctx.state.game !== "bl4") return;
      win.document.getElementById("rp-saveyaml-drawer-close")?.click();
      win.__ccSetBuilderUiMode(mode,{scroll:true,handoff:false});
      if (code) {
        const input = win.document.getElementById("importBox");
        const feedback = win.document.getElementById("importFeedback");
        feedback.textContent = "";
        input.value = code;
        input.dispatchEvent(new win.Event("input",{bubbles:true}));
        win.document.getElementById(mode === "simple" ? "btnImportSimple" : "btnImport").click();
        for (let attempt=0;attempt<100 && !/imported/i.test(feedback.textContent);attempt++)
          await new Promise(resolve => setTimeout(resolve,100));
        if (path !== ctx.state.working || !builderMode || frame.getTab() !== "advanced") return;
        if (!/\bimported\b/i.test(feedback.textContent) || /failed|error|not imported/i.test(feedback.textContent)) {
          toolboxStatus.textContent = "Import could not be confirmed. " + feedback.textContent.slice(0,150);
          return;
        }
        await packedBuilderCode(win, mode === "guided");
      }
      if (!builderMode || frame.getTab() !== "advanced" || path !== ctx.state.working || ctx.state.game !== "bl4") return;
      builderPath = path;
      addBuilt.hidden = false;
      addBuilt.textContent = ctx.state.kind === "profile" ? "Add copy to bank" : "Add copy to backpack";
      toolboxStatus.textContent = "Add a copy to this local working save. The original item stays in place.";
    } catch (error) {
      toolboxStatus.textContent = error?.message || String(error);
      ctx.showError(error);
    }
  }
  const toolboxBar = el("div", "", "toolbox-bar");
  const btnLoad = btn("Load working copy", () => ctx.runWrite(loadDraft), "ghost");
  const btnApply = btn("Apply to working copy", () => ctx.runWrite(applyDraft), "cyan");
  const toolboxStatus = el("span", "", "muted tiny", { role: "status" });
  addBuilt.hidden = true;
  // Keep the same document and draft alive in Advanced and both builders.
  function updateToolboxMode() {
    btnLoad.hidden = btnApply.hidden = builderMode;
    addBuilt.hidden = !builderMode || !builderPath;
    frameEl.contentDocument?.documentElement.classList.toggle("studio-gear-builder", builderMode);
  }
  toolboxBar.append(btn("Back to Items", () => {
    builderPath = null;
    frame.setTab("gear");
  }, "ghost"), addBuilt, btnLoad, btnApply, toolboxStatus);
  const frameEl = el("iframe", "", "toolbox-frame", {
    title: "Scooter’s Toolbox for Borderlands 4",
    allow: "clipboard-read; clipboard-write",
  });
  const toolboxReady = new Promise((resolve) => frameEl.addEventListener("load", resolve, { once: true }));
  frameEl.addEventListener("load", () => {
    const doc=frameEl.contentDocument;
    if(!doc)return;
    const style=doc.createElement("style");
    style.textContent=cardStyle + `
      .splash{display:none!important;visibility:hidden!important;pointer-events:none!important}
      html.studio-gear-builder .hero, html.studio-gear-builder .top-nav, html.studio-gear-builder footer { display:none !important; }`;
    style.textContent += [
      "html body header.header-bar{display:flex!important;flex-flow:row wrap!important;padding:10px!important;gap:10px!important;align-items:center!important;justify-content:flex-start!important}",
      "html body header.header-bar>:not(#stxTopControls){flex:0 0 auto!important;width:auto!important;min-width:0!important;margin:0!important}",
      "html body header.header-bar #stxTopControls{flex:1 1 100%!important;flex-direction:row!important;justify-content:flex-start!important;margin:0!important;padding:0!important}",
      "html body header.header-bar #stxTopControls>*{flex:0 1 auto!important;width:auto!important;min-width:0!important;margin:0!important;min-height:32px!important;font-size:13px!important}",
      "html body header.header-bar #stxTopControls .anim-toggle{flex:none!important;width:auto!important}",
      "html body header.header-bar #stxTopControls .btn{min-height:32px!important;padding:5px 10px!important}",
      "html body header.header-bar #stxTopControls .stx-btn-ico{width:20px;height:20px}",
      "html.studio-gear-builder body{--studio-panel:#101e31;background:#070f1b!important;font-family:Segoe UI,sans-serif!important}",
      "html.studio-gear-builder body :is(input:not([type=checkbox],[type=range],[type=radio]),select,textarea){background:#14243a!important;color:#e6f3ff!important;border-color:#385777!important;border-radius:7px!important;min-width:0;max-width:100%}",
      "html.studio-gear-builder body :is(input,select,textarea,button):focus-visible{outline:2px solid #61e4de!important;outline-offset:2px}",
      "html.studio-gear-builder body :is(#stxSimpleBuilderPanel,#rebuildGuidedBuilderSection){background:#0d1929!important;border:1px solid #304861!important;border-radius:12px!important;box-shadow:none!important}",
      "html.studio-gear-builder body button.btn:not(.active){border-radius:7px!important;box-shadow:none!important}",
      "html body{box-sizing:border-box!important;padding-right:68px!important}",
      "html body #floating-output-icon-btn{left:auto!important;right:7px!important;width:44px!important;height:44px!important;bottom:16px!important}",
      "html body #rp-saveyaml-tab{max-width:50px!important}",
      "html.studio-gear-builder body header.header-bar,html.studio-gear-builder .studio-links,html.studio-gear-builder #stxVc4UpdateBanner{display:none!important}",
      ".header-icon{width:36px!important;height:36px!important;object-fit:contain}",
      "#stxTopControls{display:flex!important;align-items:center;flex-wrap:wrap!important;gap:8px!important}",
      ".studio-links{margin:10px 0 14px;border:1px solid #304861;background:#101b2a;border-radius:9px;padding:10px 14px}",
      ".studio-links>summary{cursor:pointer;color:#b6def8;font:600 14px Segoe UI,sans-serif}",
      ".studio-links>summary:focus-visible{outline:2px solid cyan}",
      ".stx-vc4-update-banner{margin:6px 0!important;padding:4px!important}",
    ].join("\n");
    doc.head.append(style);
    const logo = doc.querySelector(".header-icon");
    if (logo && !logo.naturalWidth) logo.src = "/toolbox/assets/android-chrome-192x192.png";
    const credits = doc.getElementById("rebuildCredits");
    if (credits && !credits.closest(".studio-links")) {
      const links = doc.createElement("details");
      links.className = "studio-links";
      const summary = doc.createElement("summary");
      summary.textContent = "Credits, community & reference tools";
      credits.before(links);
      links.append(summary, credits);
    }
    for(const config of [
      {host:"stxSimpleBuilderPanel",type:"stx_itemType",maker:"stx_manufacturer",weapon:"weaponType",rarity:"rarity"},
      {host:"rebuildGuidedBuilderSection",type:"ccGuidedItemType",maker:"ccGuidedManufacturer",weapon:"ccGuidedWeaponType",rarity:"ccRaritySelect"},
    ]){
      const host=doc.getElementById(config.host),type=doc.getElementById(config.type);
      if(!host || !type || host.querySelector(".studio-item-preview"))continue;
      const section=doc.createElement("section");section.className="studio-item-preview";
      host.insertBefore(section,host.firstChild);
      function selected(id){
        const input=doc.getElementById(id),option=input?.selectedOptions?.[0];
        return input?.value && option ? option.textContent.trim() : "";
      }
      function update(){
        const kind=selected(config.type);
        const weapon=/^weapon$/i.test(kind) ? selected(config.weapon) : "";
        const parts={Type:weapon || kind,Maker:selected(config.maker),Title:config.type==="stx_itemType" ? selected("mainPart") : ""};
        for(const [name,id] of [["Body","ccBodySelect"],["Barrel","ccBarrelSelect"],["Sight","ccScopeSelect"],["Stock","ccStockSelect"],["Grip","ccGripSelect"],["Magazine","ccMagazineSelect"],["Element","ccElementPartSelect"]]){
          if(config.type==="ccGuidedItemType")parts[name]=selected(id);
        }
        const level=doc.getElementById(config.type==="stx_itemType"?"level":"ccGuidedLevel")?.value;
        const choices=Object.entries(parts).filter(([key,value])=>value && !["Type","Maker","Title"].includes(key))
          .map(([key,value])=>key+" · "+value);
        section.replaceChildren(lootCard(doc,{name:parts.Title,item_type:parts.Type,manufacturer:parts.Maker,
          level,rarity:selected(config.rarity),choices},true));
        section.hidden=!kind;
      }
      doc.addEventListener("change",update);
      doc.addEventListener("input",update);
      const observer=new MutationObserver(()=>update());
      for (const select of host.querySelectorAll("select")) observer.observe(select,{childList:true});
      update();
    }
  });
  frameEl.src = "/toolbox/";
  advPane.append(
    toolboxBar,
    frameEl
  );

  let toolboxDraft = null;

  function makeField(labelText, type, attrs = {}) {
    const label = el("label", labelText);
    const input = el("input", "", "input", { type, ...attrs });
    label.append(input);
    return { label, input };
  }

  async function applyCharacter() {
    const actions = {};
    for (const [key, { input }] of Object.entries(fields)) {
      if (input.value === input.dataset.original) continue;
      if (!input.value.trim() || !input.reportValidity()) return;
      actions[key] = key === "set_name" ? input.value.trim() : Number(input.value);
    }
    if (!Object.keys(actions).length) {
      await modalPrompt("Nothing to apply", "Change at least one character field first.", "", { input: false });
      return;
    }
    await ctx.applySimple(actions);
  }

  function renderCharacter() {
    const sum = ctx.state.summary || {};
    const ready = ctx.state.ready && ctx.state.kind === "character";
    const cash = sum.cash ?? sum.money;
    heroStats.replaceChildren();
    for (const [k, v] of [
      ["Vault Hunter", sum.name || "—"],
      ["Level", sum.level ?? "—"],
      ["Skill points", sum.skill_points ?? "—"],
      ["Cash", formatNum(cash)],
      ["Eridium", formatNum(sum.eridium)],
      ["Platform", sum.platform || "—"],
    ]) {
      const box = el("div", "", "ws-kpi");
      box.append(el("span", k, "muted tiny"), el("strong", v));
      heroStats.append(box);
    }
    const vals = {
      set_name: sum.name ?? "",
      set_level: sum.level ?? "",
      set_skill_points: sum.skill_points ?? "",
      set_money: cash ?? "",
      set_eridium: sum.eridium ?? "",
    };
    for (const [k, { input }] of Object.entries(fields)) {
      input.value = vals[k];
      input.dataset.original = String(vals[k]);
      input.disabled = !ready;
    }
    applyCharBtn.disabled = !ready;
    lvBtn.disabled = !ready;
    for (const b of presetGrid.querySelectorAll("button")) b.disabled = !ready;
    if (sum.level) { lvSlider.value = Math.min(70, sum.level); lvVal.textContent = lvSlider.value; }
    fields.set_skill_points.input.max = String(Math.max(0, Number(sum.level || 1) - 1));
    charRawPre.textContent = JSON.stringify(sum, null, 2);
    if (document.activeElement !== accountInput) accountInput.value = ctx.getUserId();
  }

  function refreshToolbox() {
    const ready = ctx.state.game === "bl4" && ctx.state.ready && !!ctx.state.working;
    const attached = ready && toolboxDraft?.path === ctx.state.working;
    if (!ready || builderPath !== ctx.state.working) {
      builderPath = null;
      addBuilt.hidden = true;
    }
    btnLoad.disabled = !ready;
    btnApply.disabled = !attached;
    toolboxStatus.textContent = attached
      ? `Editing ${toolboxDraft.name} · ${toolboxDraft.platform === "ps5" ? "PS5" : "PC"} · Apply to keep changes in Studio`
      : ready
        ? "Load the current working copy into Scooter’s Toolbox."
        : "Open a BL4 working copy first.";
  }

  function detachDraft() {
    toolboxDraft = null;
    refreshToolbox();
  }

  async function loadDraft() {
    const path = ctx.state.working;
    if (ctx.state.game !== "bl4" || !path || !ctx.state.ready) return;
    toolboxStatus.textContent = "Opening in Scooter’s Toolbox…";
    const win = await waitForToolbox();
    if (ctx.state.game !== "bl4" || path !== ctx.state.working) return false;
    await win.stxEnsureFullAppScripts();
    for (const id of ["savFileInput", "profileSavFileInput", "yamlFileInput"]) {
      win.document.getElementById(id)?.addEventListener("change", detachDraft);
    }
    const current = win.getYamlText().text;
    if (toolboxDraft?.path === path && current !== toolboxDraft.yaml) {
      win.stxOpenSaveYamlDrawer();
      refreshToolbox();
      return true;
    }
    if (
      current &&
      current !== toolboxDraft?.yaml &&
      !(await confirmBox("Replace what's in Toolbox?", "Loading this save replaces what you have open in Toolbox now."))
    ) {
      refreshToolbox();
      return false;
    }
    const result = await api("/api/bl4/toolbox", { body: { path, user_id: ctx.getUserId() } });
    if (ctx.state.game !== "bl4" || path !== ctx.state.working) return;
    if (!result.ok) throw new Error(result.error);
    win.setYamlText(result.yaml);
    const { el: yamlEl, text } = win.getYamlText();
    yamlEl.dispatchEvent(new win.Event("input", { bubbles: true }));
    toolboxDraft = {
      path,
      revision: result.revision,
      name: result.name,
      yaml: text,
      platform: result.platform || "pc",
    };
    win.stxOpenSaveYamlDrawer();
    refreshToolbox();
    return true;
  }

  async function applyDraft() {
    const path = ctx.state.working;
    if (ctx.state.game !== "bl4" || !ctx.state.ready || !path || toolboxDraft?.path !== path) return;
    const yaml = frameEl.contentWindow.getYamlText().text;
    if (yaml === toolboxDraft.yaml) {
      toolboxStatus.textContent = "No changes to apply.";
      ctx.status("No Toolbox changes to apply");
      return;
    }
    const result = await api("/api/bl4/toolbox", {
      body: { path, revision: toolboxDraft.revision, yaml, user_id: ctx.getUserId() },
    });
    if (!result.ok) {
      await modalPrompt("Toolbox edits were not applied", result.error, "", { input: false });
      return;
    }
    toolboxDraft = { ...toolboxDraft, revision: result.revision, yaml };
    ctx.recordChanges(result);
    await ctx.refreshInspect(path);
    toolboxStatus.textContent = "Applied to the working copy. Return to Items to review your edits.";
    ctx.status("Toolbox edits applied to the working copy");
  }

  function syncHeader() {
    const sel = ctx.state.selected;
    frame.setEmptyGuide?.(!sel, ctx.state.working, ctx.state.dirty);
    frame.subEl.textContent = sel
      ? `${sel.label} · ${ctx.state.kind === "profile" ? "Account profile" : "Character save"} · ${ctx.state.working ? (ctx.state.dirty ? "Changes ready for review" : "Working copy") : "Open to edit"}`
      : "Select a Borderlands 4 save from the Save Library, then Open to edit.";
    refreshToolbox();
  }

  return {
    async canLeave() {
      if (!toolboxDraft) return true;
      const win = frameEl?.contentWindow;
      const text = win?.getYamlText?.()?.text;
      if (text == null || text === toolboxDraft.yaml) return true;
      if (!await confirmBox("Discard unapplied Toolbox edits?",
        "Choose Cancel to go back and apply your edits. Choose OK to discard them.")) return false;
      win.setYamlText(toolboxDraft.yaml);
      return true;
    },
    onOpenError(message) {
      toolboxStatus.textContent = message + " Check the account ID, then choose Reload save.";
    },
    onUpdate() {
      syncHeader();
      renderCharacter();
    },
    async onSaveLoaded() {
      syncHeader();
      renderCharacter();
      if (ctx.state.kind === "profile" && frame.getTab() === "character") frame.setTab("profile");
      const tab = frame.getTab();
      if (tab === "skills") await loadSkills();
      else if (tab === "gear") { await gearBench.load(); if (gearView === "packs") await starterPanel.load(); }
      else if (tab === "profile") await profilePanel.load();
      else if (tab === "tools") { /* Saved packs live on Items. */ }
      else if (tab === "advanced") refreshToolbox();
    },
    unmount() {
      toolboxDraft = null;
      root.replaceChildren();
    },
  };
};
