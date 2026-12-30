"use strict";

window.StudioUI = window.StudioUI || {};

/** Wonderlands Visage — staged looks editor with live summary. */
window.StudioUI.createVisagePanel = function createVisagePanel(container, ctx) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;

  container.replaceChildren();
  const root = el("div", "", "ws-stack");
  const card = el("div", "", "ws-card");
  card.append(
    el("h3", "Visage", "ws-card-title"),
    el("p", "Change this Fatemaker’s face and body. Open a character to edit first. You can Undo in Review.", "muted tiny")
  );
  const summary = el("p", "", "muted tiny");
  const help = el("p", "Choose a category and search its options. Some names are approximate, and pictures are not available.", "appearance-help");
  const form = el("div", "", "form-grid");
  const actions = el("div", "", "ws-card-actions");
  const applyBtn = btn("Apply Visage", null, "cyan", { disabled: true });
  const reloadBtn = btn("Reload", () => load().catch(ctx.showError), "ghost");
  actions.append(applyBtn, reloadBtn);
  const lookNames = (text) => String(text || "").replace(/\w+_\w+/g, (id) => window.StudioAPI.niceName(id));
  card.append(summary, help, form, actions);
  root.append(card);
  container.append(root);

  let model = null;
  let loadedPath = "";
  let loadVersion = 0;
  const drafts = {};

  function friendly(value) {
    const name = String(value || "").split(".").pop().replace(/^(?:Customization|Custom|PlayerCustomization)_?/i, "");
    return name.replace(/_/g, " ").replace(/([a-z])([A-Z])/g, "$1 $2").trim() || "None";
  }

  function render() {
    form.replaceChildren();
    if (!model) {
      summary.textContent = ctx.state.ready && ctx.state.kind === "character"
        ? "Loading Visage…"
        : "Open a Wonderlands character save to edit Visage.";
      applyBtn.disabled = true;
      return;
    }
    summary.textContent = lookNames(model.summary);
    if (model.warning) summary.textContent += ` · ${model.warning}`;
    for (const slot of model.slots || []) {
      const lab = el("label", "", "appearance-option");
      lab.append(el("strong", friendly(slot.label || slot.id)));
      const current = drafts[slot.id] != null ? drafts[slot.id] : (slot.value || "");
      if (slot.choices?.length) {
        const filter = el("input", "", "input", {type:"search", placeholder:"Filter options", "aria-label":`Filter ${slot.label || slot.id}`});
        const select = el("select", "", "input", {"aria-label": slot.label || slot.id});
        const caption = el("span", "", "appearance-caption");
        let selected = current;
        function populate() {
          const query=filter.value.trim().toLowerCase();
          const choices=slot.choices.filter(c=>`${friendly(c.label || c.value)} ${c.value}`.toLowerCase().includes(query));
          select.replaceChildren(new Option("None / clear", ""));
          if (selected && !choices.some(c=>c.value===selected)) select.add(new Option(`${friendly(selected)} · selected`,selected));
          for (const choice of choices) select.add(new Option(friendly(choice.label || choice.value),choice.value));
          select.value=selected;
          caption.textContent=`${choices.length} matching options`;
        }
        filter.oninput=populate;
        populate();
        select.addEventListener("change", () => {
          selected=select.value;
          if (selected === (slot.value || "")) delete drafts[slot.id];
          else drafts[slot.id] = selected;
          applyBtn.disabled = !Object.keys(drafts).length;
          summary.textContent = "Changes ready · " + lookNames(model.summary);
        });
        const advanced=el("details", "", "appearance-path");
        const path=el("code", current || "Nothing selected");
        select.addEventListener("change",()=>{path.textContent=select.value || "Nothing selected";});
        advanced.append(el("summary","ID"),path);
        lab.append(filter, select, caption, advanced);
      } else {
        const input = el("input", "", "input", {
          type: "text",
          value: current,
          placeholder: "Customization ID",
        });
        input.addEventListener("input", () => {
          drafts[slot.id] = input.value.trim();
          applyBtn.disabled = false;
        });
        lab.append(input);
      }
      form.append(lab);
    }
    if (model.emotes?.length) {
      form.append(el("p", `Equipped emotes: ${model.emotes.map((e) => e == null || e === "" || e === "null" ? "None" : window.StudioAPI.niceName(e)).join(", ")}`, "muted tiny"));
    }
    applyBtn.disabled = !Object.keys(drafts).length;
  }

  applyBtn.onclick = async () => {
    if (!model || !Object.keys(drafts).length || loadedPath !== (ctx.state.working || ctx.state.selected?.path)) return;
    const sourcePath=loadedPath, sourceModel=model;
    if (!(await confirmBox("Apply Visage?", "Apply the new look to this character? You can Undo in Review."))) return;
    if (sourcePath !== (ctx.state.working || ctx.state.selected?.path) || model !== sourceModel) return;
    const working = await ctx.ensureWorking();
    if (!working || working !== ctx.state.working) return;
    if (ctx.state.game !== "ttwl" || ctx.state.kind !== "character" || model !== sourceModel) return;
    const selected = {};
    for (const slot of model.slots || []) {
      selected[slot.id] = drafts[slot.id] != null ? drafts[slot.id] : slot.value;
    }
    const res = await api("/api/ttwl/visage", { body: { path: working, changes: { selected } } });
    if (!res.ok) {
      await modalPrompt("Visage", res.error || "Could not apply Visage.", "", { input: false });
      return;
    }
    ctx.recordChanges(res, ["Updated Wonderlands Visage"]);
    Object.keys(drafts).forEach((key) => delete drafts[key]);
    await load();
    ctx.status("Visage updated");
  };

  async function load() {
    const path = ctx.state.working || ctx.state.selected?.path;
    const version=++loadVersion;
    if (path !== loadedPath) {
      Object.keys(drafts).forEach(key=>delete drafts[key]);
      loadedPath=path || "";
    }
    if (!path || ctx.state.game !== "ttwl" || ctx.state.kind !== "character" || !ctx.state.ready) {
      model = null;
      render();
      return;
    }
    const res = await api(`/api/ttwl/visage?path=${encodeURIComponent(path)}`);
    if(version!==loadVersion || path!==(ctx.state.working || ctx.state.selected?.path) || ctx.state.game!=="ttwl") return;
    if (!res.ok) {
      model = null;
      summary.textContent = res.error || "Could not load Visage.";
      applyBtn.disabled = true;
      return;
    }
    model = res;
    render();
  }

  return { load };
};
