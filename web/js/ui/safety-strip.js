"use strict";

window.StudioUI = window.StudioUI || {};

/** Install readiness strip above the workspace (plain-language coaching). */
window.StudioUI.createSafetyStrip = function createSafetyStrip(host, ctx) {
  const { el, btn, api } = window.StudioAPI;
  host.replaceChildren();
  const strip = el("div", "", "safety-strip hidden", { role: "status", "aria-live": "polite" });
  const tone = el("span", "", "safety-tone");
  const title = el("strong", "Ready to install?", "safety-title");
  const message = el("span", "", "safety-msg");
  const details = el("ul", "", "safety-details hidden");
  const refreshBtn = btn("Check again", () => refresh().catch(ctx.showError), "ghost tiny-btn");
  refreshBtn.title = "Look again for a running game and cloud-sync tips";
  const head = el("div", "", "safety-head");
  const toggle = btn("Show details", () => {
    expanded = !expanded;
    paintDetails();
  }, "ghost tiny-btn");
  let expanded = false;
  function paintDetails() {
    toggle.hidden = !details.childElementCount;
    toggle.textContent = expanded ? "Hide details" : "Show details (" + details.childElementCount + ")";
    toggle.setAttribute("aria-expanded", String(expanded));
    details.classList.toggle("hidden", !expanded || toggle.hidden);
  }
  head.append(tone, title, message, toggle, refreshBtn);
  strip.append(head, details);
  host.append(strip);

  let last = null;
  let generation = 0;
  function reset() {
    generation++;
    expanded = false;
    last = null;
    strip.classList.add("hidden");
  }

  function toneLabel(value) {
    if (value === "safe") return "Ready";
    if (value === "blocked") return "Not yet";
    return "Check first";
  }

  function titleFor(value) {
    if (value === "safe") return "Ready to install";
    if (value === "blocked") return "Not ready to install";
    return "Almost ready to install";
  }

  async function refresh() {
    const request = ++generation;
    const s = ctx.state;
    if (!s.selected && !s.working) {
      strip.classList.add("hidden");
      last = null;
      return null;
    }
    const [coach, sentinel] = await Promise.all([
      api("/api/edit_coach", {
        body: {
          game: s.game,
          kind: s.kind,
          source: s.source || s.selected?.path || "",
          working: s.working || "",
          summary: s.summary || {},
          label: s.selected?.label || "",
        },
      }),
      api("/api/sync_sentinel", {
        body: {
          game: s.game,
          source: s.source || s.selected?.path || "",
          working: s.working || "",
        },
      }),
    ]);
    if (request !== generation) return null;
    last = { coach, sentinel };
    const viewingOnly = Boolean(s.selected && !s.working);
    const toneValue = viewingOnly ? "caution" : (coach.tone || "caution");
    strip.classList.remove("hidden");
    strip.dataset.tone = toneValue;
    tone.textContent = viewingOnly ? "Viewing" : toneLabel(toneValue);
    title.textContent = viewingOnly ? "Viewing only" : titleFor(toneValue);
    message.textContent = viewingOnly
      ? "Click Open to edit before you change this save or Install."
      : (coach.banner || "We’ll check if the game is closed and if cloud sync might undo Install.");

    const lines = [];
    const seen = new Set();
    function push(line) {
      const text = String(line || "").trim();
      if (!text || seen.has(text)) return;
      seen.add(text);
      lines.push(text);
    }
    for (const m of coach.blockers || []) {
      if (viewingOnly && String(m).startsWith("Viewing only")) continue;
      push(m);
    }
    for (const m of coach.warnings || []) push(m);
    if (sentinel.summary) push(sentinel.summary);
    for (const n of (sentinel.notes || []).slice(0, 2)) push(n);

    details.replaceChildren();
    if (toneValue === "blocked" || (!viewingOnly && toneValue === "caution")) expanded = true;
    for (const line of lines) details.append(el("li", line));
    paintDetails();
    return last;
  }

  return {
    refresh, reset,
    last: () => last,
    async preflightInstall() {
      const report = await refresh();
      return report;
    },
  };
};
