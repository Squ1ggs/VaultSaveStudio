"use strict";

window.StudioUI = window.StudioUI || {};

/** Guided convert with explicit source/destination and checksum notes. */
window.StudioUI.createConvertWizard = function createConvertWizard(container, ctx, options = {}) {
  const { el, btn, api, modalPrompt } = window.StudioAPI;
  const game = options.game || ctx.state.game;
  const needsUserIds = !!options.needsUserIds;
  const modeOptions = Array.isArray(options.modes) && options.modes.length
    ? options.modes
    : (needsUserIds
      ? [
          ["auto", "Detect automatically"],
          ["pc-to-pc", "PC → PC (different account)"],
          ["pc-to-ps5", "PC → PS5"],
          ["ps5-to-pc", "PS5 → PC"],
          ["ps5-to-ps5", "PS5 → PS5 (new copy)"],
        ]
      : null);
  const showModes = !!(needsUserIds || modeOptions);

  container.replaceChildren();
  const card = el("div", "", "ws-card convert-wizard");
  card.append(
    el("h3", options.title || "Convert a save", "ws-card-title"),
    el("p", options.lede || "Choose the save you have, where to put the new file, then Convert. Your original save is not changed.", "muted tiny")
  );

  const steps = el("ol", "", "convert-steps");
  const stepEls = [
    el("li", "Choose source save"),
    el("li", "Choose destination"),
    el("li", "Convert"),
  ];
  for (const step of stepEls) steps.append(step);

  const form = el("div", "", "form-grid");
  const srcPath = el("input", "", "input", { type: "text", readonly: true, placeholder: "Save to convert…" });
  const dstPath = el("input", "", "input", { type: "text", readonly: true, placeholder: "Where to save the new file…" });
  const fromId = el("input", "", "input", { type: "text", placeholder: "Steam or Epic account ID the save is from" });
  const toId = el("input", "", "input", { type: "text", placeholder: "Steam or Epic account ID the save is for" });
  const modeSelect = el("select", "", "input");
  if (modeOptions) {
    for (const [val, label] of modeOptions) modeSelect.add(new Option(label, val));
  }
  const srcLab = el("label", "Save to convert");
  srcLab.append(srcPath);
  const dstLab = el("label", "New file");
  dstLab.append(dstPath);
  form.append(srcLab, dstLab);
  if (showModes) {
    const modeLab = el("label", "Convert from and to");
    modeLab.append(modeSelect);
    form.append(modeLab);
  }
  if (needsUserIds) {
    const fromLab = el("label", "Account ID the save is from");
    fromLab.append(fromId);
    const toLab = el("label", "Account ID the save is for");
    toLab.append(toId);
    form.append(fromLab, toLab);
    modeSelect.addEventListener("change", () => {
      const mode = modeSelect.value;
      fromId.disabled = mode === "ps5-to-pc" || mode === "ps5-to-ps5";
      toId.disabled = mode === "pc-to-ps5" || mode === "ps5-to-ps5";
      if (mode === "pc-to-ps5") toId.placeholder = "Not needed for PS5";
      else if (mode === "ps5-to-pc") fromId.placeholder = "Not needed for PS5";
      else {
        fromId.placeholder = "Steam or Epic account ID the save is from";
        toId.placeholder = "Steam or Epic account ID the save is for";
      }
    });
  } else {
    fromId.classList.add("hidden");
    toId.classList.add("hidden");
  }
  if (!showModes) modeSelect.classList.add("hidden");

  const log = el("pre", "Choose a save to begin.", "meta-box");
  const actions = el("div", "", "ws-card-actions");
  const pickSrc = btn("Choose save…", async () => {
    const picked = await api("/api/dialog/open", {
      body: { title: "Choose save to convert", patterns: options.patterns || [["Save", "*.sav;*.bin"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    srcPath.value = picked.path;
    if (game === "bl3" || game === "bl1") {
      runBtn.disabled = pickDst.disabled = true;
      dstPath.value = "";
      for (const step of stepEls) step.classList.remove("on");
      const classic = game === "bl1";
      log.textContent = classic ? "Checking the character…" : "Checking the save…";
      try {
        const report = await api(classic ? "/api/playbooks" : "/api/bl3/platform", {body:{path:picked.path}});
        if (srcPath.value !== picked.path) return;
        log.textContent = [report.summary, report.reason, report.error, ...(report.notes || [])].filter(Boolean).join("\n");
        if (classic) {
          if (report.kind !== "bl1-wsg" || !report.canConvert) {
            log.textContent += "\nChoose an unlocked Classic Borderlands save.";
            return;
          }
          modeSelect.disabled = false;
          if (![...modeSelect.options].some(option => option.value === modeSelect.value)) {
            modeSelect.value = "classic-to-enhanced";
          }
        }
        if (!report.canConvert || !report.canOpen) return;
        runBtn.disabled = pickDst.disabled = false;
        stepEls[0].classList.add("on");
      } catch (err) {
        if (srcPath.value === picked.path) log.textContent = err.message;
      }
      return;
    }
    stepEls[0].classList.add("on");
    log.textContent = `Save chosen.\n${picked.path}`;
  }, "ghost");
  const pickDst = btn("Choose location…", async () => {
    const picked = await api("/api/dialog/save", {
      body: { title: "Save converted file as…", ext: ".sav", patterns: options.patterns || [["Save", "*.sav"], ["All", "*.*"]] },
    });
    if (!picked.path) return;
    dstPath.value = picked.path;
    stepEls[1].classList.add("on");
  }, "ghost");
  const runBtn = btn("Convert", async () => {
    if (!srcPath.value || !dstPath.value) {
      await modalPrompt("Convert", "Choose a save to convert and where to put the new file.", "", { input: false });
      return;
    }
    if (needsUserIds) {
      const mode = modeSelect.value || "auto";
      if ((mode === "pc-to-pc" || mode === "pc-to-ps5" || mode === "auto") && !fromId.value.trim() && mode !== "ps5-to-pc" && mode !== "ps5-to-ps5") {
        // auto may still be PS5 source — allow empty from_id and let the engine detect.
        if (mode === "pc-to-pc" || mode === "pc-to-ps5") {
          await modalPrompt("Convert", "Enter the Steam or Epic account ID the save is from.", "", { input: false });
          return;
        }
      }
      if ((mode === "pc-to-pc" || mode === "ps5-to-pc") && !toId.value.trim()) {
        await modalPrompt("Convert", "Enter the Steam or Epic account ID the save is for.", "", { input: false });
        return;
      }
    }
    stepEls[2].classList.add("on");
    log.textContent = "Converting…";
    const body = { game, src: srcPath.value, dest: dstPath.value };
    if (needsUserIds) {
      body.from_id = fromId.value.trim();
      body.to_id = toId.value.trim();
    }
    if (showModes) {
      body.mode = modeSelect.value || options.mode || "auto";
    }
    const res = await api("/api/convert", { body });
    if (!res.ok) {
      log.textContent = res.error || "Convert failed";
      ctx.status(res.error || "Convert failed");
      return;
    }
    const lines = [
      "Done. The new file was checked and opens correctly.",
      ...(res.changes || []),
      ...(res.source_sha256 ? [`Original file SHA-256: ${res.source_sha256}`] : []),
      ...(res.dest_sha256 ? [`New file SHA-256: ${res.dest_sha256}`] : []),
      "",
      `New file: ${dstPath.value}`,
      "Your original save was not changed. Copy the new file to where the game keeps its saves when you want to use it.",
    ];
    log.textContent = lines.join("\n");
    ctx.pushStage?.(`Converted save written to ${dstPath.value}`);
    ctx.status(`Converted to ${dstPath.value}`);
  }, "cyan");
  if (game === "bl1" || game === "bl3") runBtn.disabled = pickDst.disabled = true;
  actions.append(pickSrc, pickDst, runBtn);
  card.append(steps, form, actions, log);
  container.append(card);

  return { load() {} };
};
