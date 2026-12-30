"use strict";

window.StudioUI = window.StudioUI || {};

/**
 * World Atlas — destinations, dossiers, and echo archive over existing campaign data.
 * Bulk zone ops stage through Review / Undo; never silent overwrite.
 */
window.StudioUI.createWorldAtlas = function createWorldAtlas(container, ctx, options = {}) {
  const { el, btn, api, modalPrompt, confirmBox } = window.StudioAPI;
  const game = options.game;
  const isBl1 = game === "bl1";
  const isOak = game === "bl3" || game === "ttwl";
  const isWillow = game === "bl2" || game === "tps" || game === "aodk";

  container.replaceChildren();
  const root = el("div", "", "ws-stack atlas-root");
  const head = el("div", "", "ws-card");
  head.append(
    el("h3", "World Atlas", "ws-card-title"),
    el("p", "See the places, missions and challenges in this save. Pick your changes, then apply them together. You can Undo in Review.", "muted tiny")
  );

  const filters = el("div", "", "atlas-filters");
  const search = el("input", "", "input", { type: "search", placeholder: "Filter places, missions, challenges…" });
  const incompleteOnly = el("label", "", "locker-check-row");
  const incompleteChk = el("input", "", "", { type: "checkbox" });
  incompleteOnly.append(incompleteChk, document.createTextNode("Incomplete only"));
  const sectionSelect = el("select", "", "input");
  for (const [val, label] of [
    ["destinations", "Destinations"],
    ["missions", "Missions"],
    ["challenges", "Bosses & challenges"],
    ...(isBl1 || isOak ? [["echoes", "ECHO logs"]] : []),
    ...(isBl1 ? [["garage", "Vehicles"]] : []),
  ]) sectionSelect.add(new Option(label, val));
  filters.append(sectionSelect, search, incompleteOnly);

  const status = el("p", "", "muted tiny", { role: "status" });
  const actions = el("div", "", "ws-card-actions");
  const applyBtn = btn("Apply changes", null, "cyan", { disabled: true });
  const clearBtn = btn("Clear changes", () => { staged = {}; render(); }, "ghost");
  actions.append(applyBtn, clearBtn);
  head.append(filters, actions);
  const grid = el("div", "", "atlas-grid");
  root.append(head, status, grid);
  container.append(root);

  let data = null;
  let staged = {};
  let filterText = "";
  let bl1Snapshot = null;
  let bl1Catalog = null;

  function labelFrom(map, id) {
    if (!id) return "";
    return map?.[id] || map?.[String(id).toLowerCase()] || window.StudioAPI.niceName(id);
  }

  function flattenBl1(snapshot, catalog) {
    const missions = [];
    for (const table of snapshot.missions || []) {
      for (const record of table.records || []) {
        const status = Number(record.status);
        missions.push({
          ...record,
          asset: record.id,
          playthrough: table.playthrough,
          name: labelFrom(catalog?.missions, record.id),
          status,
          status_label: status === 4 ? "Complete" : status === 2 ? "Ready to turn in" : status === 1 ? "Active" : "Not started",
          complete: status === 4,
        });
      }
    }
    const challenges = Object.entries(snapshot.challenges || {}).map(([id, value]) => {
      const meta = catalog?.challenges?.[id] || catalog?.challenges?.[String(id)] || {};
      return {
        id,
        name: meta.name || ("Stat " + id),
        progress: value,
        value,
        target: meta.max,
        completed: meta.max != null && value >= meta.max,
        named: !!meta.name,
      };
    }).sort((a, b) => Number(b.named) - Number(a.named) || Number(a.id) - Number(b.id));
    const heard = new Set();
    for (const table of snapshot.echoes || []) {
      for (const record of table.records || []) heard.add(record.id);
    }
    const echoes = [...new Set([...(Object.keys(catalog?.echoes || {})), ...heard])].map((id) => ({
      id,
      name: labelFrom(catalog?.echoes, id),
      seen: heard.has(id),
      read: heard.has(id),
    }));
    return {
      ...snapshot,
      travel: {
        stations: snapshot.travel?.stations || [],
        station: snapshot.travel?.station || "",
        current: snapshot.travel?.station || "",
        last: snapshot.travel?.station || "",
      },
      missions,
      challenges,
      echoes,
      catalog: {
        stations: catalog?.travel || {},
        missions: catalog?.missions || {},
        echoes: catalog?.echoes || {},
      },
    };
  }

  function packBl1Changes(snapshot, stagedChanges) {
    const changes = { revision: snapshot.revision };
    if (stagedChanges.travel) {
      changes.travel = {
        stations: stagedChanges.travel.stations || snapshot.travel.stations,
        station: stagedChanges.travel.station || stagedChanges.travel.current || stagedChanges.travel.last || snapshot.travel.station,
      };
    }
    if (stagedChanges.missions) {
      const tables = structuredClone(snapshot.missions || []);
      for (const edit of stagedChanges.missions) {
        const table = tables.find((row) => row.playthrough === edit.playthrough) || tables[0];
        const record = table?.records?.find((row) => row.id === (edit.id || edit.asset));
        if (!record) continue;
        record.status = edit.complete ? 4 : Number(edit.status ?? 0);
      }
      changes.missions = tables;
    }
    if (stagedChanges.echoes && snapshot.echoes) {
      const tables = structuredClone(snapshot.echoes);
      const present = new Set(tables.flatMap((table) => (table.records || []).map((row) => row.id)));
      for (const echo of stagedChanges.echoes) {
        if (!echo.seen || present.has(echo.id)) continue;
        const table = tables[0];
        if (!table) continue;
        table.records.push({ id: echo.id, dlc: [0, 0] });
        present.add(echo.id);
      }
      changes.echoes = tables;
    }
    return changes;
  }

  search.addEventListener("input", () => { filterText = search.value.trim().toLowerCase(); render(); });
  incompleteChk.addEventListener("change", render);
  sectionSelect.addEventListener("change", render);

  function path() {
    return ctx.state.working || ctx.state.source || "";
  }

  function matches(text) {
    if (!filterText) return true;
    return String(text || "").toLowerCase().includes(filterText);
  }

  function markDirty() {
    applyBtn.disabled = !Object.keys(staged).length || !ctx.state.ready;
    status.textContent = Object.keys(staged).length
      ? `${Object.keys(staged).length} change(s) ready to apply`
      : "No changes yet.";
  }

  function render() {
    grid.replaceChildren();
    markDirty();
    if (!data) {
      grid.append(el("p", ctx.state.ready ? "Loading Atlas…" : "Open a character save to explore the World Atlas.", "muted tiny"));
      return;
    }
    const section = sectionSelect.value;
    if (section === "destinations") renderDestinations();
    else if (section === "missions") renderMissions();
    else if (section === "challenges") renderChallenges();
    else if (section === "echoes") renderEchoes();
    else if (section === "garage") renderGarage();
  }

  function renderGarage() {
    const garage = data.garage || {};
    grid.append(el("p", "Shows any vehicle names found in this save. You can look, but they can't be edited yet.", "muted tiny"));
    const vehicles = garage.vehicles || [];
    let shown = 0;
    for (const vehicle of vehicles) {
      const name = vehicle.name || vehicle.id || "Vehicle";
      if (!matches(name) && !matches(vehicle.id)) continue;
      shown += 1;
      const card = el("div", "", "ws-card");
      card.append(
        el("strong", name),
        el("p", vehicle.editable ? "Can be edited" : `View only · found at position ${vehicle.offset ?? "—"}`, "muted tiny")
      );
      grid.append(card);
    }
    if (!shown) grid.append(el("p", vehicles.length ? "No vehicles match this filter." : "No vehicles found in this save.", "muted tiny"));
  }

  function renderDestinations() {
    const travel = data.travel || {};
    const visitedList = travel.stations || data.stations || data.visited_stations || [];
    const visited = new Set(
      (Array.isArray(visitedList) ? visitedList : []).map((station) =>
        typeof station === "string" ? station : (station.id || station.asset || station.name))
    );
    const catalog = data.catalog?.stations || {};
    const allIds = [...new Set([
      ...visited,
      ...Object.keys(catalog),
      ...((data.stations || []).map((s) => typeof s === "string" ? s : s.id || s.asset).filter(Boolean)),
    ])];
    const current = travel.current || travel.last || data.current_station || "";
    let shown = 0;
    for (const id of allIds) {
      if (!id) continue;
      const label = window.StudioAPI.niceName(catalog[id] || id);
      const isVisited = visited.has(id);
      if (incompleteChk.checked && isVisited) continue;
      if (!matches(label) && !matches(id)) continue;
      shown += 1;
      const node = el("div", "", `atlas-node ${isVisited ? "complete" : "incomplete"}`);
      node.append(
        el("strong", label),
        el("p", [isVisited ? "Discovered" : "Undiscovered", id === current ? "· Current" : ""].filter(Boolean).join(" "), "muted tiny")
      );
      const row = el("div", "", "ws-card-actions");
      if (!isVisited) {
        row.append(btn("Mark discovered", () => {
          const base = { stations: [...visited], last: current, ...(travel || {}) };
          staged.travel = { ...base, stations: [...new Set([...(base.stations || []), id])] };
          render();
        }, "ghost"));
      }
      row.append(btn("Set current", () => {
        const base = { stations: [...visited], last: current, ...(travel || {}) };
        staged.travel = { ...base, stations: [...new Set([...(base.stations || []), id])], last: id, current: id };
        render();
      }, "ghost"));
      node.append(row);
      grid.append(node);
    }
    if (!shown) grid.append(el("p", "No destinations match this filter.", "muted tiny"));
  }

  function renderMissions() {
    const missions = data.missions || [];
    let shown = 0;
    for (const mission of missions) {
      const name = window.StudioAPI.niceName(mission.name || mission.title || mission.asset || mission.id || "Mission");
      const statusText = mission.status_label || mission.status || "";
      const complete = /complete/i.test(String(statusText)) || mission.complete === true || mission.status === 4 || mission.status === 2 && isOak;
      if (incompleteChk.checked && complete) continue;
      if (!matches(name) && !matches(mission.asset)) continue;
      shown += 1;
      const node = el("div", "", `atlas-node ${complete ? "complete" : "incomplete"}`);
      node.append(el("strong", name), el("p", statusText || (complete ? "Complete" : "In progress"), "muted tiny"));
      const row = el("div", "", "ws-card-actions");
      row.append(btn("Set complete", () => {
        staged.missions = staged.missions || [];
        staged.missions.push({ ...(mission), status: isOak ? 2 : 4, complete: true });
        render();
      }, "ghost"));
      row.append(btn("Set to not started", () => {
        staged.missions = staged.missions || [];
        staged.missions.push({ ...(mission), status: 0, complete: false });
        render();
      }, "ghost"));
      node.append(row);
      grid.append(node);
    }
    if (!shown) grid.append(el("p", "No missions match this filter.", "muted tiny"));
  }

  function renderChallenges() {
    const challenges = data.challenges || data.challenge_rows || [];
    let shown = 0;
    for (const row of challenges) {
      const name = window.StudioAPI.niceName(row.name || row.label || row.id || "Challenge");
      const progress = row.progress ?? row.value ?? row.counter;
      const completed = row.completed || row.complete || (row.target != null && progress >= row.target);
      if (incompleteChk.checked && completed) continue;
      if (!matches(name)) continue;
      shown += 1;
      const node = el("div", "", `atlas-node ${completed ? "complete" : "incomplete"}`);
      node.append(
        el("strong", name),
        el("p", progress != null ? `Progress ${progress}${row.target != null ? ` / ${row.target}` : ""}` : (completed ? "Complete" : "Tracked"), "muted tiny")
      );
      grid.append(node);
    }
    if (!shown) grid.append(el("p", "No challenges match this filter.", "muted tiny"));
  }

  function renderEchoes() {
    const echoes = data.echoes || data.echo_logs || [];
    let shown = 0;
    for (const echo of echoes) {
      const name = window.StudioAPI.niceName(echo.name || echo.label || echo.id || "Echo");
      const seen = echo.seen || echo.read || echo.unlocked;
      if (incompleteChk.checked && seen) continue;
      if (!matches(name)) continue;
      shown += 1;
      const node = el("div", "", `atlas-node ${seen ? "complete" : "incomplete"}`);
      node.append(el("strong", name), el("p", seen ? "Heard" : "Unheard", "muted tiny"));
      if (!seen) {
        node.append(btn("Mark heard", () => {
          staged.echoes = staged.echoes || [];
          staged.echoes.push({ ...echo, seen: true, read: true });
          render();
        }, "ghost"));
      }
      grid.append(node);
    }
    if (!shown) grid.append(el("p", "No ECHO logs match this filter.", "muted tiny"));
  }

  applyBtn.onclick = async () => {
    if (!Object.keys(staged).length) return;
    if (!(await confirmBox(
      "Apply these changes?",
      `Apply ${Object.keys(staged).length} World Atlas change(s) to this save? You can Undo in Review.`
    ))) return;
    const working = await ctx.ensureWorking();
    if (!working) return;
    let res;
    if (isBl1) {
      res = await api("/api/bl1/campaign", { body: { path: working, changes: packBl1Changes(bl1Snapshot, staged) } });
    } else if (isOak) {
      res = await api("/api/oak/campaign", { body: { game, path: working, changes: staged } });
    } else {
      res = await api("/api/willow/campaign", { body: { game: game === "aodk" ? "bl2" : game, path: working, changes: staged } });
    }
    if (!res?.ok) {
      await modalPrompt("World Atlas", res?.error || "Could not apply those changes.", "", { input: false });
      return;
    }
    ctx.recordChanges(res, ["World Atlas changes applied"]);
    ctx.pushStage?.("World Atlas changes applied");
    staged = {};
    await load();
    ctx.status("World Atlas changes applied");
  };

  async function load() {
    const p = path();
    if (!p || !ctx.state.ready || ctx.state.kind === "profile") {
      data = null;
      render();
      return;
    }
    status.textContent = "Loading Atlas…";
    let res;
    if (isBl1) res = await api(`/api/bl1/campaign?path=${encodeURIComponent(p)}`);
    else if (isOak) res = await api(`/api/oak/campaign?game=${encodeURIComponent(game)}&path=${encodeURIComponent(p)}`);
    else res = await api(`/api/willow/campaign?game=${encodeURIComponent(game === "aodk" ? "bl2" : game)}&path=${encodeURIComponent(p)}`);
    if (!res?.ok) {
      data = null;
      status.textContent = res?.error || "Could not load Atlas.";
      render();
      return;
    }
    data = res;
    if (isBl1) {
      bl1Snapshot = res;
      try {
        bl1Catalog = bl1Catalog || await api("/api/bl1/campaign_catalog");
      } catch (_) {
        bl1Catalog = {};
      }
      data = flattenBl1(res, bl1Catalog);
      try {
        data.garage = await api(`/api/bl1/garage?path=${encodeURIComponent(p)}`);
      } catch (_) {
        data.garage = { vehicles: [] };
      }
    }
    render();
  }

  return { load, render };
};
