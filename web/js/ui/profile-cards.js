"use strict";

window.StudioUI = window.StudioUI || {};

window.StudioUI.createProfilePanel = function createProfilePanel(container, ctx, options = {}) {
  const { el, btn, api, renderGroupedFields, modalPrompt } = window.StudioAPI;
  const game = options.game || ctx.state.game;

  container.replaceChildren();
  const root = el("div", "", "ws-stack");

  // Sibling profile banner when viewing a character save
  const charBanner = el("div", "", "ws-card ws-banner hidden");
  const charBannerText = el("p", "Account settings, the shared bank, keys and rank live in your profile save.", "muted");
  const openProfBtn = btn("Edit account profile", () => ctx.openSiblingProfile().catch(ctx.showError), "cyan");
  charBanner.append(charBannerText, openProfBtn);

  // Profile fields card
  const formCard = el("div", "", "ws-card hidden");
  const formTitle = el("h3", options.title || "Account & Profile Settings", "ws-card-title");
  const lede = el("p", options.lede || "Change shared currencies, storage upgrades and rank bonuses.", "muted tiny");
  const form = el("form", "", "", { novalidate: true });
  const mainGrid = el("div", "", "form-grid");
  const extraHost = el("div", "", "ws-stack-sm");
  const formActions = el("div", "", "ws-card-actions");
  const applyBtn = btn("Apply profile changes", null, "cyan", { type: "submit" });
  formActions.append(applyBtn);

  async function preset(action,label) {
    const result = await ctx.applySimple({[action]:true},{label});
    if (result?.ok) await load();
  }
  if (options.showClearLost && game !== "bl4") {
    formActions.append(btn("Clear lost loot", async () => {
      if (await window.StudioAPI.confirmBox("Clear lost loot?", "Remove all lost loot from this profile?"))
        await preset("clear_lost_loot","Clear lost loot");
    }, "ghost"));
  }
  if (options.showMaxProfileSDU) {
    formActions.append(btn("Max account SDUs", () => preset(game==="bl4" ? "max_sdu_bl4" : "max_profile_sdus_"+game,"Max account SDUs"), "ghost"));
  }
  if (game === "bl4") {
    const advanced = el("details", "", "profile-options");
    advanced.append(el("summary", "Advanced account progress"), btn("Unlock regional progress", async () => {
      const path = ctx.state.working;
      if (!await window.StudioAPI.confirmBox("Change shared regional progress?",
        "This adds every known regional collectible and activity to your account profile. It does not unlock cosmetics. Keep a backup and check your progress in game.")) return;
      if (path !== ctx.state.working || ctx.state.kind !== "profile") return;
      await preset("unlock_regional_progress_bl4", "Unlock regional progress");
    }, "ghost"));
    formActions.append(advanced);
  }
  if (options.showBL3Science) {
    formActions.append(btn("Max Borderlands Science", () => preset("max_science_bl3","Max Borderlands Science"), "ghost"));
  }
  if (options.showMaxBl2Profile) {
    formActions.append(btn("Max All BAR", async () => {
      const path=ctx.state.working;
      if(!await window.StudioAPI.confirmBox("Max All BAR · "+game.toUpperCase(),
        "Set rank to 429,496,729, earned and unspent tokens to 62,530, and raise all 14 bonuses? Keys stay the same. A maxed Badass Rank can reset when you earn more rank, and your bonuses can drop or disappear. Changing Skeleton Keys has also reset the rank and cosmetics. Try this on a spare profile and keep a backup."))return;
      if(path!==ctx.state.working || ctx.state.game!==game)return;
      const res=await ctx.applyProfile({max_all_bar:true});
      if(res?.ok)await load();
    }, "pink"));
    formActions.append(btn("Max stat bonuses", async () => {
      const res = await ctx.applyProfile({ max_bl2_profile: true });
      if (res?.ok) await load();
    }, "ghost"));
  }
  if (options.showMaxBl2Profile || options.showWillowPreset) {
    formActions.append(btn("Max stats and unlock cosmetics", async () => {
      const path = ctx.state.working;
      if (!await window.StudioAPI.confirmBox("Max stats and unlock cosmetics · " + game.toUpperCase(),
        "Raise the Badass stat bonuses and unlock the named heads and skins on this profile? Keys, rank and tokens stay the same. Very high bonuses fill the Badass bar quickly, so keep Badass Rank low. A maxed rank with very high stats can reroll the bonuses.")) return;
      if (path !== ctx.state.working || ctx.state.kind !== "profile") return;
      const res = await ctx.applyProfile({ max_stats_and_cosmetics: true });
      if (res?.ok) await load();
    }, "cyan"));
  }
  if (options.showMaxBl2Profile || options.showWillowPreset) {
    formActions.append(el("p", "Badass token writes stop at 62,530, which is the most the game can take. Higher token counts can cause problems in game. Studio used to stop Badass stats at 99,999. That was Studio's own limit, kept lower to avoid issues for some users. Stats can now go up to 9,975,792.3. There is still a warning: very high stats fill the Badass bar quickly, so keep Badass Rank low. A maxed rank with very high stats can reroll the bonuses. You can use the full max at your own caution. Changing Skeleton Keys can reset rank and cosmetics.", "muted tiny"));
  }
  if (options.showMaxBl2Profile) formActions.append(el("p", "Max All BAR sets rank to 429,496,729 and tokens to 62,530, plus the stat bonuses. Max stat bonuses changes only percentages. Max stats and unlock cosmetics applies the bonus preset and named cosmetic unlocks. Keys stay unchanged.", "muted tiny"));
  else if (options.showWillowPreset) formActions.append(el("p", "Max stats and unlock cosmetics applies the Badass bonus preset when this profile stores bonuses, then unlocks named heads and skins. Keys stay unchanged.", "muted tiny"));
  form.append(mainGrid, extraHost, formActions);
  formCard.append(formTitle, lede, form);

  // Cosmetics & Unlocks card
  const cosCard = el("div", "", "ws-card");
  const cosHead = el("div", "", "ws-card-head");
  cosHead.append(el("h3", "Cosmetics & Unlocks", "ws-card-title"));
  const cosBtns = el("div", "", "ws-card-actions");
  const unlockAllBtn = btn("Unlock all (catalog)", async () => {
    const version=loadVersion;
    if (!await window.StudioAPI.confirmBox("Unlock catalog cosmetics?", "Add every supported catalog unlock to this account working copy? Use Unlock selected for specific cosmetics.")) return;
    if (version!==loadVersion || ctx.state.kind!=="profile") return;
    const res = await ctx.applyCosmetics({ unlock_all: true });
    if (res?.ok) await load();
  }, "cyan");
  const refreshCosBtn = btn("Refresh", () => load(), "ghost");
  const editProfile=btn("Unlock on account profile",()=>ctx.openSiblingProfile().catch(ctx.showError),"cyan");
  cosBtns.append(editProfile,unlockAllBtn, refreshCosBtn);
  cosHead.append(cosBtns);
  const cosGrid = el("div", "", "cos-grid");
  const cosNote = el("p", "", "muted tiny");
  const selectedLooks = el("section", "", "ws-stack-sm hidden");
  const catalogHost = el("div", "", "ws-stack-sm hidden");
  const catalogSearch = el("input", "", "input", { type: "search", placeholder: "Search cosmetics", "aria-label": "Search cosmetics" });
  const catalogCategory = el("select", "", "input", {"aria-label":"Cosmetic category"});
  const catalogCharacter = el("select", "", "input", {"aria-label":"Character"});
  const catalogList = el("div", "", "catalog-list");
  const catalogMore = btn("Show more", null, "ghost");
  const catalogCount = el("p", "", "appearance-caption");
  let catalogRows = [];
  const chosen=new Set();
  const selectRow=el("div","","ws-card-actions hidden");
  const statusFilter=el("select","","input",{"aria-label":"Unlock status"});
  for(const name of ["","Locked","Unlocked","Default","Character only"])statusFilter.add(new Option(name||"All statuses",name));
  const unlockSome=btn("Unlock selected",async()=>{
    const version=loadVersion, ids=[...chosen];
    if(!ids.length || !await window.StudioAPI.confirmBox("Unlock selected cosmetics?",
       "Add "+ids.length+" selected cosmetics to this profile, including any hidden by filters?"))return;
    if(version!==loadVersion || ctx.state.kind!=="profile")return;
    const res=await ctx.applyCosmetics({unlock_selected:ids});
    if(res?.ok)await load();
  },"cyan");
  const selectionInfo=el("p","","muted tiny",{"aria-live":"polite"});
  const canPick=row=>row.status==="Locked" && !row.shared;
  function syncSelection(){
    const visible=new Set(matchingRows().map(row=>row.id));
    const hidden=[...chosen].filter(id=>!visible.has(id)).length;
    selectionInfo.textContent=chosen.size ? chosen.size+" selected · "+hidden+" outside current filters" : "";
    unlockSome.disabled=!chosen.size;
    unlockSome.textContent="Unlock selected ("+chosen.size+")";
  }
  const pickMatches=btn("Select matching locked",()=>{
    for(const row of matchingRows())if(canPick(row))chosen.add(row.id);
    renderCatalog();
  },"ghost");
  selectRow.append(statusFilter,pickMatches,btn("Clear selection",()=>{chosen.clear();renderCatalog();},"ghost"),unlockSome);
  let catalogLimit = 48;
  let loadVersion = 0;

  const friendly = value => String(value || "").split(".").pop().replace(/^Unlockable_/, "")
    .replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").trim();
  const category = row => row.category || row.group || "Other";

  function matchingRows() {
    const query = catalogSearch.value.trim().toLowerCase();
    return catalogRows.filter((row) => {
      if(statusFilter.value && row.status!==statusFilter.value)return false;
      if (catalogCategory.value && category(row) !== catalogCategory.value) return false;
      if (catalogCharacter.value && row.character !== catalogCharacter.value) return false;
      if (!query) return true;
      const haystack = [
        row.display_name, row.name, row.id, row.entry, row.part, row.category, row.group,
      ].map((value) => String(value || "").toLowerCase()).join(" ");
      return haystack.includes(query);
    });
  }
  function renderCatalog(){
    catalogList.replaceChildren();
    const matches=matchingRows();
    syncSelection();
    pickMatches.disabled=!matches.some(canPick);
    for (const row of matches.slice(0,catalogLimit)) {
      const item = el("article", "", "cosmetic-result");
      const name = row.display_name || row.name;
      const label = name || friendly(row.entry || row.part || row.id) || "Unnamed option";
      const marker=el("span", "", "cosmetic-symbol", {"aria-hidden":"true"});
      marker.textContent = /head|hair|face/i.test(category(row)) ? "◉" : /skin|color|colour/i.test(category(row)) ? "◈" : /weapon/i.test(category(row)) ? "◆" : "✦";
      const body=el("div", "", "cosmetic-result-body");
      body.append(el("strong", String(label)),el("span", [friendly(category(row)),row.character,name ? "Catalog name" : "Asset-derived label"].filter(Boolean).join(" · "),"appearance-caption"));
      const details=el("details", "", "appearance-path");
      details.append(el("summary","Asset details"),el("code",String(row.id || row.entry || row.part || "Not available")));
      if(row.status)body.append(el("span",row.status,"appearance-caption"));
      body.append(details);
      if(row.shared)body.append(el("span","Shared unlock · Use Unlock all","appearance-caption"));
      if(canPick(row) && ctx.state.kind==="profile" && !unlockAllBtn.disabled){
        const box=el("input","","",{type:"checkbox","aria-label":"Select "+label});
        box.checked=chosen.has(row.id);
        box.onchange=()=>{if(box.checked)chosen.add(row.id);else chosen.delete(row.id);syncSelection();};
        item.append(box,body);
      }else item.append(marker,body);
      catalogList.append(item);
    }
    const locked=unlockAllBtn.disabled?0:matches.filter(canPick).length;
    catalogCount.textContent = `${Math.min(matches.length,catalogLimit)} of ${matches.length} matches · ${locked} individually unlockable`;
    catalogMore.hidden=matches.length<=catalogLimit;
  }
  for (const control of [catalogSearch,catalogCategory,catalogCharacter,statusFilter]) control.addEventListener("input",()=>{catalogLimit=48;renderCatalog();});
  catalogMore.onclick=()=>{catalogLimit+=48;renderCatalog();};
  const filters=el("div", "", "cosmetic-filters");
  filters.append(catalogSearch,catalogCategory,catalogCharacter);
  catalogHost.append(
    el("h4", "Explore cosmetics", "ws-subhead"),
    el("p", "Filter by category and character. Selections stay checked across filters.", "muted tiny"),
    filters, selectRow, selectionInfo, catalogCount, catalogList, catalogMore
  );

  // Character appearance (colors / head / skin)
  const colorForm = el("form", "", "ws-stack-sm hidden");
  const colorGrid = el("div", "", "form-grid");
  const colorOriginal=[];
  const colorInputs = ["Primary", "Secondary", "Tertiary"].map((lbl) => {
    const l = el("fieldset", "", "appearance-color");
    l.append(el("legend", lbl));
    const inp = el("input", "", "input", { type: "color", name: lbl.toLowerCase(), "aria-label":lbl+" colour" });
    const hex = el("input", "", "input", {type:"text",maxLength:7,pattern:"#?[0-9A-Fa-f]{6}",required:true,"aria-label":lbl+" hex colour",title:"Six hex digits, for example #18A6FF"});
    const row = el("div","","swatch-row");
    row.append(inp,hex);
    l.append(row);
    const channels = ["Red", "Green", "Blue"].map((name, i) => {
      const line=el("label","","rgb-line");
      const range=el("input","","",{type:"range",min:0,max:255,step:1,"aria-label":lbl+" "+name});
      const out=el("output");
      range.oninput=()=>{
        const value=channels.map(c=>Number(c.range.value).toString(16).padStart(2,"0")).join("");
        inp.value="#"+value;
        sync();
      };
      line.append(el("span",name[0]),range,out);
      l.append(line);
      return {range,out};
    });
    function sync(){
      hex.value=inp.value.toUpperCase();
      channels.forEach(({range,out},i)=>{
        range.value=parseInt(inp.value.slice(1+i*2,3+i*2),16);
        out.value=range.value;
      });
    }
    hex.oninput=()=>{
      if(/^#?[0-9a-f]{6}$/i.test(hex.value)){
        inp.value="#"+hex.value.replace("#","");
        sync();
      }
    };
    inp.oninput=sync;
    inp.onchange=sync;
    inp.sync=sync;
    sync();
    colorGrid.append(l);
    return inp;
  });
  const willowAppearance = el("details", "", "appearance-path hidden");
  willowAppearance.append(el("summary", "Set head and skin by ID (advanced)"),el("p", "Enter the ID of a head or skin from the game. Pictures are not available for these yet.", "muted tiny"));
  const headInput = el("input", "", "input", { type: "text", placeholder: "Head ID" });
  const skinInput = el("input", "", "input", { type: "text", placeholder: "Skin ID" });
  const headLbl = el("label", "Head ID"); headLbl.append(headInput);
  const skinLbl = el("label", "Skin ID"); skinLbl.append(skinInput);
  willowAppearance.append(headLbl, skinLbl);
  const paint=el("details","","profile-options hidden");
  let paints=[];
  function renderPaint(vehicles){
    paints=[];
    paint.replaceChildren(el("summary","Vehicle skins"));
    paint.classList.toggle("hidden",!vehicles.length);
    if(!vehicles.length)return;
    paint.append(el("p","Changes saved paint slots only. Options come from this character and the local game installation. DLC and unlocks still apply.","muted tiny"));
    const grid=el("div","","form-grid");
    paint.append(grid);
    for(const row of vehicles)row.slots.forEach((before,slot)=>{
      const name=row.name.replace(/([a-z])([A-Z])/g,"$1 $2")+" / slot "+(slot+1);
      const label=el("label",name);
      const picker=el("select","","input",{"aria-label":name});
      if(!before)picker.add(new Option("Unset",""));
      for(const path of row.choices){
        const code=path.split(".").pop().replace(/^Skin_/i,"");
        const title=code.replace(/_/g," ").replace(/([a-z])([A-Z])/g,"$1 $2");
        const option=new Option(title+" ("+path.split(".")[0].split("_").pop()+")",path);
        option.title=path;
        picker.add(option);
      }
      picker.value=before;
      paints.push({picker,before,slot,index:row.index});
      label.append(picker);
      grid.append(label);
    });
  }
  const wearGrid=el("div","","form-grid hidden");
  function wearChoices(){
    wearGrid.replaceChildren();
    wearGrid.classList.add("hidden");
    const cls=ctx.state.summary?.character_class;
    const hero=({Beastmaster:"FL4K",Operative:"Zane",Gunner:"Moze",Siren:"Amara"})[cls]||cls;
    if(!hero || game==="ttwl" || game==="bl4" || game==="bl1" || ctx.state.kind==="profile")return;
    for(const [kind,target] of [["Head",headInput],["Skin",skinInput]]){
      const candidates=catalogRows.filter(r=>r.character===hero && (r.category===kind || r.category==="character_"+kind.toLowerCase()) && (r.status==="Unlocked" || (game!=="bl3" && r.status==="Default")));
      if(!candidates.length)continue;
      const label=el("label",hero+" · "+kind);
      const pick=el("select","","input",{"aria-label":"Wear "+kind.toLowerCase()});
      pick.add(new Option("Keep current "+kind.toLowerCase(),target.value));
      for(const r of candidates)pick.add(new Option(r.display_name||friendly(r.id),r.id));
      pick.onchange=()=>{target.value=pick.value;target.title=pick.value};
      target.oninput=()=>{pick.value=target.value};
      label.append(pick);wearGrid.append(label);
      wearGrid.classList.remove("hidden");
    }
  }
  colorForm.append(
    el("h4", "Character appearance", "ws-subhead"),
    el("p","Apply appearance updates this character’s working copy. Use the account profile to unlock cosmetics. A skin can override custom colours in game.","muted tiny"),
    wearGrid,
    colorGrid,
    paint,
    willowAppearance,
    btn("Apply appearance", null, "cyan", { type: "submit" })
  );
  colorForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const actions = {};
    if (!colorGrid.classList.contains("hidden") && colorInputs.some((input,i)=>input.value!==colorOriginal[i])) actions.colors=colorInputs.map((i) => i.value.replace(/^#/, ""));
    if (game === "bl2" || game === "tps" || game === "aodk") {
      if ((!headInput.value.trim() && headInput.dataset.original) || (!skinInput.value.trim() && skinInput.dataset.original)) {
        await modalPrompt("Enter an ID", "A head or skin can't be left blank. Put the old ID back or enter another one.", "", {input:false});
        return;
      }
      const changes=paints.filter(p=>p.picker.value!==p.before).map(({picker,before,index,slot})=>({skin:picker.value,before,index,slot}));
      if(changes.length)actions.vehicle_skins=changes;
      if(headInput.value.trim()!==headInput.dataset.original) actions.head = headInput.value.trim();
      if(skinInput.value.trim()!==skinInput.dataset.original) actions.skin = skinInput.value.trim();
    }
    if (game === "bl3" || game === "ttwl") {
      if (headInput.value.trim() && headInput.value.trim() !== headInput.dataset.original) actions.selected_head = headInput.value.trim();
      if (skinInput.value.trim() && skinInput.value.trim() !== skinInput.dataset.original) actions.selected_skin = skinInput.value.trim();
    }
    if(!Object.keys(actions).length){await modalPrompt("Nothing to apply", "Choose a different colour, head or skin first.", "", {input:false});return;}
    const res = await ctx.applyCosmetics(actions);
    if (res?.ok) await load();
  });

  cosCard.append(cosHead, colorForm, selectedLooks, cosGrid, cosNote, catalogHost);

  // Collapsible raw summary
  const rawDetails = el("details", "", "raw-details");
  const rawPre = el("pre", "", "meta-box");
  rawDetails.append(el("summary", "All profile details"), rawPre);

  root.append(charBanner, formCard, cosCard, rawDetails);
  container.append(root);

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (ctx.state.kind !== "profile") {
      await modalPrompt("Open the account profile", "Rank and bonuses are edited on the account profile. Use Edit account profile first.", "", { input: false });
      return;
    }
    const changed = [...form.querySelectorAll("input,select")].filter((i) => {
      if (i.type === "checkbox") return (i.checked ? "1" : "0") !== i.dataset.original;
      return i.value !== i.dataset.original;
    });
    if (!changed.length) {
      await modalPrompt("Nothing to apply", "Change at least one profile field first.", "", { input: false });
      return;
    }
    for (const input of changed) {
      if (input.reportValidity && !input.validity.valid) {
        const section = input.closest("details");
        if (section) section.open = true;
        input.reportValidity();
        return;
      }
    }
    const fields = {};
    for (const inp of changed) {
      if (inp.type === "checkbox") fields[inp.name] = inp.checked;
      else if (inp.type === "text" || inp.tagName === "SELECT") fields[inp.name] = inp.value;
      else fields[inp.name] = Number(inp.value);
    }
    const res = await ctx.applyProfile(fields);
    if (res?.ok) await load();
  });

  async function load() {
    const version=++loadVersion;
    const path = ctx.state.working || ctx.state.selected?.path;
    const isProfile = ctx.state.kind === "profile";
    const stillCurrent=()=>version===loadVersion && path===(ctx.state.working || ctx.state.selected?.path) && ctx.state.kind===(isProfile ? "profile" : "character") && ctx.state.game===game;
    charBanner.classList.toggle("hidden", isProfile || !ctx.state.ready);
    openProfBtn.classList.toggle("hidden", !ctx.state.siblingProfile);
    if (!ctx.state.siblingProfile) {
      charBannerText.textContent = "This is a character save. Select your profile save in the Save Library to see cosmetics and edit rank and storage upgrades.";
    } else {
      charBannerText.textContent = "Rank, keys, bonuses, and cosmetics live on the account profile. The values below are from that profile. Edit account profile to change them.";
    }

    renderPaint([]);
    for (const input of colorGrid.querySelectorAll("input")) input.disabled=false;
    mainGrid.replaceChildren();
    extraHost.replaceChildren();
    const profilePath = isProfile ? path : (ctx.state.siblingProfile || "");
    formCard.classList.toggle("hidden", !profilePath || !ctx.state.ready);
    applyBtn.disabled = !isProfile;
    for (const button of formActions.querySelectorAll("button")) button.disabled = !isProfile;
    cosGrid.replaceChildren();
    selectedLooks.replaceChildren();
    selectedLooks.classList.add("hidden");
    catalogHost.classList.add("hidden");
    catalogRows = [];
    chosen.clear();statusFilter.value="";selectRow.classList.add("hidden");
    catalogSearch.value = "";
    colorForm.classList.add("hidden");
    editProfile.hidden=isProfile || !ctx.state.siblingProfile;
    unlockAllBtn.hidden = !isProfile;
    unlockAllBtn.disabled = !ctx.state.ready || !isProfile;
    unlockAllBtn.title = isProfile ? "Unlock supported cosmetics on this account profile" : "Edit the account profile to unlock cosmetics";

    if (!path || !ctx.state.ready) {
      cosNote.textContent = "Select a save from the Save Library to view profile & cosmetics.";
      rawPre.textContent = "";
      return;
    }

    const uid = ctx.getUserId();
    if (profilePath) {
      try {
        const data = await api(`/api/profile?${new URLSearchParams({ game, path: profilePath, user_id: uid })}`);
        if (!stillCurrent()) return;
        if (data.error) throw Error(data.error);
        const fields = (data.fields || []).map(field => {
          if (/^setting_/.test(field.id)) return {...field, group:"Advanced profile settings"};
          if (/^sdu_|_sdu$/.test(field.id)) return {...field, group:"Storage upgrades (SDUs)"};
          if (/^vault_card_/.test(field.id) || /^VaultCard/i.test(field.id) || /vaultcard/i.test(field.id)) return {...field, group:"Vault Cards"};
          if (/^blackmarket_/.test(field.id)) return {...field, group:"Black Market"};
          return field;
        });
        const priority = ["badass_rank","badass_tokens","guardian_rank","guardian_tokens","myth_rank"];
        const order = f => priority.includes(f.id) ? priority.indexOf(f.id) : f.id.startsWith("bonus_") ? 10 : 20;
        fields.sort((a,b)=>order(a)-order(b));
        renderGroupedFields(extraHost, fields, mainGrid);
        for (const section of extraHost.querySelectorAll("details")) {
          const title = section.querySelector("summary").textContent;
          section.open = title === "Badass stat bonuses" || title === "Guardian Rank" ||
            (game === "ttwl" && title === "Archmage") ||
            (game === "bl4" && (title === "Black Market" || title === "Vault Cards"));
        }
        for (const input of mainGrid.querySelectorAll("input")) {
          if (priority.includes(input.name)) input.closest("label").classList.add("profile-rank");
        }
        if (!isProfile) {
          for (const input of form.querySelectorAll("input,select")) input.disabled = true;
        }
        formCard.classList.toggle("hidden", !(data.fields || []).length);
        lede.textContent = !isProfile
          ? "These values come from your account profile. Choose Edit account profile to change rank and bonuses."
          : options.showMaxBl2Profile ? "Rank and tokens are account-wide. Token writes stop at 62,530. Stats can go up to 9,975,792.3. Studio used to stop them at 99,999 to avoid issues for some users. There is still a warning, and you can use the full max at your own caution." :
          options.lede || "Change shared currencies, storage upgrades and rank bonuses.";
      } catch (err) {
        lede.textContent = err.message;
      }
    }

    try {
      const cos = await api(`/api/cosmetics?${new URLSearchParams({ game, path, user_id: uid })}`);
      if (!stillCurrent()) return;
      let catalogCos = cos;
      if (!isProfile && ctx.state.siblingProfile) {
        catalogCos = await api(`/api/cosmetics?${new URLSearchParams({ game, path: ctx.state.siblingProfile, user_id: uid })}`);
        if (!stillCurrent()) return;
      }
      if (cos.ok === false && cos.error) {
        cosNote.textContent = cos.error;
      } else {
        for (const c of (catalogCos.categories || cos.categories || [])) {
          const card = el("div", "", "cos-card");
          card.append(el("strong", c.label || c.id), el("span", `${c.count} entries`));
          cosGrid.append(card);
        }
        const catalogNote = catalogCos.note || catalogCos.catalog_note || (catalogCos.total_entries != null ? `${catalogCos.total_entries} total cosmetic entries.` : "");
        cosNote.textContent = !isProfile && ctx.state.siblingProfile
          ? `${catalogNote} Open the account profile to unlock them.`
          : (catalogNote || cos.note || "");
        if (!isProfile && Array.isArray(cos.applied?.selected_customizations) && cos.applied.selected_customizations.length) {
          selectedLooks.classList.remove("hidden");
          selectedLooks.append(el("h4", "Currently selected", "ws-subhead"),el("p", "Names are worked out from the save. Pictures are not available.", "muted tiny"));
          const chosen=el("div", "", "catalog-list");
          for(const asset of cos.applied.selected_customizations) {
            const card=el("article", "", "cosmetic-result");
            const body=el("div", "", "cosmetic-result-body");
            const details=el("details", "", "appearance-path");
            details.append(el("summary", "Asset ID"),el("code",String(asset)));
            body.append(el("strong", friendly(asset) || "Unnamed option"),el("span", "Saved selection · asset-derived label", "appearance-caption"),details);
            card.append(el("span", "◈", "cosmetic-symbol", {"aria-hidden":"true"}),body);
            chosen.append(card);
          }
          selectedLooks.append(chosen);
        }
        catalogRows = Array.isArray(catalogCos.catalog?.entries) ? catalogCos.catalog.entries : [];
        if (catalogRows.length) {
          catalogHost.classList.remove("hidden");
          const unavailable=catalogCos.catalog?.can_unlock===false;
          if(isProfile && unavailable)cosNote.textContent="This profile has no customization record. Open a profile with saved cosmetics to unlock entries.";
          unlockAllBtn.disabled=!isProfile || unavailable || !catalogRows.some(row=>row.status==="Locked");
          selectRow.classList.toggle("hidden",!isProfile || unavailable || !catalogRows.some(row=>row.status));
          catalogCategory.replaceChildren(new Option("All categories", ""),...[...new Set(catalogRows.map(category))].sort().map(v=>new Option(friendly(v),v)));
          catalogCharacter.replaceChildren(new Option("All characters", ""),...[...new Set(catalogRows.map(r=>r.character).filter(Boolean))].sort().map(v=>new Option(v,v)));
          catalogCharacter.hidden=catalogCharacter.options.length===1;
          catalogLimit=48;
          renderCatalog();
        }
        const willowLook = game === "bl2" || game === "tps" || game === "aodk";
        const oakLook = (game === "bl3" || game === "ttwl") && !isProfile;
        const bl1Look = game === "bl1" && Array.isArray(cos.applied?.colors) && cos.applied.colors.length === 3;
        if (!isProfile && (willowLook || bl1Look) && cos.applied?.colors?.length === 3 && cos.applied.colors.every(c=>/^[0-9a-f]{6}$/i.test(c))) {
          colorForm.classList.remove("hidden");
          willowAppearance.classList.toggle("hidden", !willowLook && !oakLook);
          colorGrid.classList.remove("hidden");
          if (willowLook) {
            renderPaint(cos.vehicles||[]);
            headInput.value = cos.applied.head || "";
            skinInput.value = cos.applied.skin || "";
            headInput.dataset.original=headInput.value;
            skinInput.dataset.original=skinInput.value;
          }
          colorInputs.forEach((inp, idx) => { inp.value = "#" + cos.applied.colors[idx]; colorOriginal[idx]=inp.value; inp.sync(); });
        }
        if (oakLook) {
          colorForm.classList.remove("hidden");
          colorGrid.classList.add("hidden");
          for (const input of colorGrid.querySelectorAll("input")) input.disabled=true;
          willowAppearance.classList.remove("hidden");
          paint.classList.add("hidden");
          headInput.value = cos.applied.head || "";
          skinInput.value = cos.applied.skin || "";
          headInput.dataset.original = headInput.value;
          skinInput.dataset.original = skinInput.value;
        } else {
          colorGrid.classList.remove("hidden");
        }
        wearChoices();
        rawPre.textContent = JSON.stringify({ summary: ctx.state.summary, cosmetics: cos.applied || {} }, null, 2);
      }
    } catch (err) {
      if(stillCurrent()) cosNote.textContent = err.message;
    }
  }

  return { load };
};
