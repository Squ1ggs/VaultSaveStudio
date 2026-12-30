"use strict";
window.wireXbox = function ({state, $, api, btn, el, showError, status, modalPrompt, browseSingleFile, selectGame, refreshLibrary, selectCard, openWorking}) {
    $("btnXbox").onclick = () => showXbox(false);
    $("quickHybrid").onclick = checkHybrid;
    function xboxCopy() {
      return state.selected ? !!state.selected.xboxCopy : !!state.folder && state.folder === state.xboxFolder;
    }
    function formatStamp(stamp, root) {
      const raw = String(stamp || "");
      const match = raw.match(/^(\d{4})(\d{2})(\d{2})T(\d{2})(\d{2})(\d{2})Z$/);
      if (match) {
        const date = new Date(Date.UTC(+match[1], +match[2] - 1, +match[3], +match[4], +match[5], +match[6]));
        return date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
      }
      const folder = String(root || "").split(/[\\/]/).filter(Boolean).pop() || "";
      if (/^\d{8}T\d{6}Z$/.test(folder)) return formatStamp(folder);
      const names = { aodk: "Dragon Keep", tps: "Pre-Sequel", bl1: "Borderlands", bl2: "Borderlands 2", bl3: "Borderlands 3", ttwl: "Wonderlands", tps_local: "Pre-Sequel" };
      if (names[raw]) return "Local copy · " + names[raw];
      if (names[folder]) return "Local copy · " + names[folder];
      return raw || folder || "Local cloud save";
    }
    function plainUploadName(key) {
      const text = String(key || "").replace(/[\\/]data$/i, "");
      const base = text.split(/[\\/]/).pop() || text;
      return base.replace(/,savedgame$/i, "");
    }
    async function checkHybrid() {
      if (state.busy) return;
      try {
        const path = state.working || state.selected?.path;
        if (["bl2","tps"].includes(state.game)) {
          if (!path || state.kind === "profile") {
            await browseSingleFile();
            if (!state.selected || state.kind === "profile") return;
          }
          if (xboxCopy()) return showXbox(true);
          return showHybridLocal();
        }
      } catch (err) { showError(err); }
    }
    const xboxDialog = document.createElement("dialog");
    xboxDialog.id = "xboxLibrary";
    xboxDialog.innerHTML = `
      <style>
        #xboxLibrary{background:#091324;color:#e8f4ff;border:1px solid #345271;border-radius:16px;
          padding:24px;width:min(540px,90vw);margin:auto;box-shadow:0 24px 90px #0009}
        #xboxLibrary::backdrop{background:#020712bd}
        #xboxLibrary [hidden]{display:none!important}
        #xboxLibrary p{white-space:pre-line}
        #xboxLibrary strong{color:#f2f7ff}
        #xboxLibrary button:focus-visible{outline:2px solid #00f3ff;outline-offset:2px}
        #xboxLibrary header,#xboxLibrary footer{display:flex;align-items:center;justify-content:space-between;gap:12px}
        #xboxLibrary small{color:#00f3ff;letter-spacing:2px;font-weight:700}
        #xboxLibrary h2{margin:6px 0;font-size:22px}
        #xboxLibrary p{color:#b5c7db;line-height:1.55;margin:14px 0;overflow-wrap:anywhere}
        #xboxRows{display:grid;gap:8px;max-height:40vh;overflow:auto}
        #xboxRows button{display:grid;gap:5px;text-align:left;white-space:normal;overflow-wrap:anywhere;
          border:1px solid #304764;padding:13px;background:#112139;color:inherit;border-radius:10px;cursor:pointer}
        #xboxRows button:hover,#xboxRows button:focus-visible{border-color:#00f3ff}
        #xboxRows span{color:#a6c4dd;font-size:12px}
        #xboxLibrary footer{border-top:1px solid #304764;margin-top:16px;padding-top:16px;flex-wrap:wrap}
        #xboxLibrary .xbox-steps{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:6px;margin:12px 0 0;padding:0;list-style:none}
        #xboxLibrary .xbox-steps li{border:1px solid #345271;border-radius:6px;padding:6px;font-size:12px;color:#c6e5f4;background:#12243a}
      </style>
      <header><div><small>XBOX CLOUD SAVES</small><h2 id="xboxTitle"></h2></div>
      <button class="btn ghost" id="xboxClose" title="Close Xbox Cloud Saves">Close</button></header>
      <ol id="xboxSteps" class="xbox-steps">
        <li>1 · Connect</li><li>2 · Download</li><li>3 · Edit</li><li>4 · Install locally</li><li>5 · Prepare upload</li><li>6 · Review upload</li><li>7 · Upload</li>
      </ol>
      <p id="xboxAccount" role="status"></p>
      <div id="xboxAccountControls" style="display:flex;gap:8px;flex-wrap:wrap"><button class="btn cyan" id="xboxConnect" title="Connect the Xbox account signed into the Xbox app">Connect Xbox account</button><button class="btn ghost" id="xboxOpenApp" title="Open the Xbox app so you can sign in">Open Xbox app</button><button class="btn ghost" id="xboxDisconnect" hidden title="Disconnect this Xbox account. Local copies stay.">Disconnect</button></div>
      <p id="xboxInfo" role="status"></p>
      <progress id="xboxProgress" aria-label="Xbox operation in progress" style="width:100%;accent-color:#00f3ff" hidden></progress>
      <button class="btn cyan block" id="downloadXbox" title="Download this game's Xbox cloud saves to a local copy">Download from Xbox</button>
      <div id="xboxRows" style="margin-top:12px"></div>
      <footer><button class="btn ghost" id="xboxBrowse" title="Open a previously downloaded Xbox folder">Choose download folder</button>
      <button class="btn cyan" id="hybridLocal" title="Save the hybrid copy to a local folder">Save copy to folder</button>
      <button class="btn cyan" id="xboxReturn" title="Prepare installed local edits for Xbox upload">Prepare upload</button>
      <button class="btn pink" id="xboxCloud" hidden title="Review the files, then upload them to Xbox cloud">Review upload</button></footer>`;
    document.body.append(xboxDialog);
    const info = $("xboxInfo"), rows = $("xboxRows"), send = $("xboxReturn");
    const callXbox = (action, data = {}) => api("/api/xbox/" + action, {
      body: {game: state.game, folder: state.folder, ...data}
    });
    let xboxBusy = false;
    const progress = $("xboxProgress");
    async function task(fn) {
      if (xboxBusy) return;
      xboxBusy = true;
      progress.removeAttribute("value");
      progress.hidden = false;
      const enabled = [...xboxDialog.querySelectorAll("button:enabled")];
      enabled.forEach(button => button.inert = true);
      try { await fn(); }
      catch (err) {
        if (xboxDialog.open) info.textContent = err.message;
        else showError(err);
      } finally {
        enabled.forEach(button => button.inert = false);
        progress.hidden = true;
        xboxBusy = false;
      }
    }
    $("xboxClose").onclick = () => xboxDialog.close();
    xboxDialog.oncancel = e => { if (xboxBusy) e.preventDefault(); };
    async function openXbox(root) {
      if (state.dirty) throw Error("Install or undo your current edits before switching saves.");
      const result = await callXbox("open", {root});
      if (!result.library_path) throw Error(result.error || "Xbox did not return a save folder.");
      info.textContent = "Loading characters and profiles…";
      state.cfg.game_folders ||= {};
      state.cfg.game_folders[state.game] = result.library_path;
      state.comparePick = null;
      await selectGame(state.game);
      if (state.folder !== result.library_path || !state.cards.length)
        throw Error("Download saved, but no compatible saves were listed. Reopen the download or choose its folder. " + result.library_path);
      const cards = [...state.cards];
      $("xboxTitle").textContent = "Choose a cloud save to edit";
      download.hidden = $("xboxBrowse").hidden = send.hidden = true;
      $("xboxAccountControls").hidden = accountText.hidden = true;
      rows.replaceChildren();
      info.textContent = cards.length+" cloud save"+(cards.length===1?"":"s")+
        " ready. Pick a character or account profile. Changes stay local until you review and upload.";
      if (["bl2","tps","bl3","ttwl"].includes(state.game)) {
        const add = btn("Add character to a free slot…",()=>task(async()=>{
          if(state.dirty)throw Error("Install or undo current edits first.");
          const picked=await api("/api/dialog/open",{body:{title:"Choose a matching character",patterns:[["Character","*.sav"]]}});
          if(!picked.path)return;
          if(!await modalPrompt("Add a local Xbox slot?", "Stage a copy of "+picked.path+" in this download? The original stays unchanged. No upload is performed.", "", {input:false}))return;
          const staged=await callXbox("add-character",{root,path:picked.path});
          if(!staged.ok)throw Error(staged.error || "Could not add this character.");
          await openXbox(root);
          info.textContent="Added "+staged.slot+" to the local download. Check the character, then use Prepare upload when ready.";
        }),"cyan");
        add.title="Copy a matching .sav character into an unused slot in this download. Review before uploading.";
        rows.append(add);
      }
      for (const card of cards) {
        const pick = document.createElement("button");
        pick.type = "button";
        pick.append(el("strong",card.label || card.path.split(/[\\/]/).pop()),
          el("span",(card.kind==="profile" ? "Cloud save · Account profile" : "Cloud save · Character") + (card.subtitle ? " · " + card.subtitle : "")));
        pick.onclick = () => task(async()=>{
          info.textContent = "Opening "+card.label+"…";
          await selectCard(card);
          if (!state.ready || state.selected !== card) {
            info.textContent = "Could not open "+card.label+". "+$("statusText").textContent+" Choose another save.";
            return;
          }
          xboxDialog.close();
          await openWorking(false);
          if (state.working && state.ready) status("Editing cloud save · "+card.label+" · Install locally, then review upload.");
        });
        rows.append(pick);
      }
      rows.scrollTop = xboxDialog.scrollTop = 0;
      rows.firstElementChild.focus();
    }
    let donor = "";
    const download = $("downloadXbox");
    const accountText = $("xboxAccount");
    async function refreshAccount() {
      const session = await callXbox("session");
      accountText.textContent = session.signed_in ? "Connected: " + (session.profile.gamertag || session.profile.xuid) : "No Xbox account connected";
      $("xboxConnect").textContent = session.signed_in ? "Reconnect / switch account" : "Connect Xbox account";
      $("xboxDisconnect").hidden = !session.signed_in;
      download.disabled = !session.signed_in;
      return session;
    }
    $("xboxOpenApp").onclick = () => task(async () => {
      const result = await callXbox("open-app");
      info.textContent = result.opened ? "Sign into the intended account in the Xbox app, then select Connect." : "Could not open Xbox app. Open it manually and sign in.";
    });
    $("xboxConnect").onclick = () => task(async () => {
      offerUpload("");
      info.textContent = "Connecting to the account currently signed into the Xbox PC app…";
      const {job} = await callXbox("connect");
      for (let i=0; i<240; i++) {
        await new Promise(resolve => setTimeout(resolve, 1000));
        const result = await callXbox("connect-status", {job});
        if (result.message) info.textContent = "Connecting · " + result.message;
        if (["queued","running"].includes(result.status)) continue;
        await refreshAccount();
        if (result.status !== "done") throw Error(result.error || "Connection failed. Check your Xbox app sign-in.");
        info.textContent = "Account connected. Download saves for this game, or open a local copy below.";
        return;
      }
      info.textContent = "Connection is still running. Reopen Xbox saves to refresh the connection status.";
    });
    $("xboxDisconnect").onclick = () => task(async () => {
      await callXbox("disconnect");
      offerUpload("");
      await refreshAccount();
      info.textContent = "Disconnected. Local saves and edits are preserved.";
    });
    download.onclick = () => task(async () => {
      if (state.dirty) throw Error("Install or undo the current edits before opening another download.");
      info.textContent = "Checking the connected Xbox account…";
      const {job} = await callXbox("download");
      info.textContent = "Downloading saves. Your current files stay in their original folder.";
      for (let i=0; i<600; i++) {
        await new Promise(resolve => setTimeout(resolve,1000));
        const result = await callXbox("download-status", {job});
        if (result.total && result.container) {
          progress.max = result.total;
          progress.value = result.container - 1;
          info.textContent = "Downloading Xbox save " + result.container + " of " + result.total;
        } else if (result.message) info.textContent = "Downloading · " + result.message;
        if (["queued","running"].includes(result.status)) continue;
        if (result.status !== "done") throw Error(result.error || "Download failed. Check Xbox saves.");
        progress.removeAttribute("value");
        info.textContent = "Preparing your cloud save library…";
        await openXbox(result.root);
        return;
      }
      info.textContent = "The transfer is still running. Reopen Xbox Cloud Saves to find the completed download.";
    });
    const cloud = $("xboxCloud");
    let uploadRoot = "", review = null;
    function offerUpload(root) {
      uploadRoot = root;
      review = null;
      cloud.hidden = !root;
      cloud.textContent = "Review upload";
    }
    cloud.onclick = () => task(async () => {
      if (!review) {
        info.textContent = "Checking the account and files for review…";
        review = await callXbox("review", {root: uploadRoot});
        download.hidden = true;
        $("xboxAccountControls").hidden = true;
        rows.replaceChildren();
        send.hidden = $("xboxBrowse").hidden = true;
        $("xboxTitle").textContent = "Upload to " + review.account + "?";
        info.textContent = "Close the game and remove it from Quick Resume. These cloud save files will be sent to Xbox cloud storage.\n\n" + Object.keys(review.files).map(plainUploadName).join("\n");
        cloud.textContent = "Upload to Xbox";
        return;
      }
      const checked = review, root = uploadRoot;
      offerUpload("");
      info.textContent = "Uploading to Xbox…";
      const {job} = await callXbox("upload", {root, review:checked});
      for (let i=0; i<180; i++) {
        await new Promise(resolve => setTimeout(resolve, 1000));
        const result = await callXbox("job", {job});
        if (result.message) info.textContent = "Uploading · " + result.message;
        if (["queued","running"].includes(result.status)) continue;
        if (result.status !== "done" || !result.uploaded) throw Error(result.error || "Upload not confirmed. Check Xbox saves.");
        $("xboxTitle").textContent = "Upload finished";
        info.textContent = "Xbox cloud transfer confirmed for " + checked.account + ".";
        return;
      }
      info.textContent = "Check Xbox saves for the final upload status before retrying.";
    });
    async function buildCopy(root, destination) {
      info.textContent = "Preparing playthrough four and checking the turn-in…";
      const result = await callXbox(root ? "stage" : "copy", {path:donor, root, destination});
      rows.replaceChildren();
      $("hybridLocal").hidden = $("xboxBrowse").hidden = true;
      $("xboxTitle").textContent = "Hybrid copy ready";
      offerUpload(root);
      info.textContent = [
        "Playthrough 4 · Ready to turn in · Stage " + result.stage,
        result.path,
        root ? "Pending upload — " + result.changes.join(", ") + ". Review before uploading." : "Original character preserved."
      ].join("\n\n");
      if (state.folder) await refreshLibrary();
    }
    $("hybridLocal").onclick = () => task(async () => {
      const pick = await api("/api/dialog/folder", {body:{}});
      if (pick.path) await buildCopy(null, pick.path);
    });
    $("xboxBrowse").onclick = () => task(async () => {
      const pick = await api("/api/dialog/folder", {body:{}});
      if (pick.path) await (donor ? buildCopy(pick.path) : openXbox(pick.path));
    });
    send.onclick = () => task(async () => {
      if (state.dirty) throw Error("Install your edits first, then prepare the upload.");
      info.textContent = "Preparing files locally for review…";
      const root = state.folder.slice(0, -7);
      const result = await callXbox("return", {root});
      offerUpload(result.changes.length ? root : "");
      info.textContent = result.changes.length
        ? "Pending upload — " + result.changes.map(plainUploadName).join(", ") + ". Choose Review upload to continue."
        : "No changes found. Install your edits in Studio first.";
    });
    function showXbox(mode) {
      if (state.busy || xboxBusy) return;
      donor = mode === true ? state.working || state.selected?.path : "";
      offerUpload("");
      $("hybridLocal").hidden = !donor;
      const blocked = state.game === "bl4";
      download.hidden = blocked || !!donor;
      $("xboxAccountControls").hidden = accountText.hidden = blocked || !!donor;
      accountText.textContent = "Checking account…"; download.disabled = true;
      $("xboxTitle").textContent = state.cfg._games.find(g => g.id === state.game)?.title || state.game;
      rows.replaceChildren();
      $("xboxBrowse").hidden = blocked;
      send.hidden = blocked || !state.folder || state.folder !== state.xboxFolder;
      $("xboxSteps").hidden = blocked || !!donor;
      if (donor) {
        send.hidden = true;
        $("xboxTitle").textContent = "Create a hybrid copy";
      }
      info.textContent = blocked ? "Xbox editing is unavailable for Borderlands 4." : "Finding local downloads…";
      xboxDialog.showModal();
      if (blocked) return;
      task(async () => {
        if (donor) {
          const report = await callXbox("inspect", {path:donor});
          const mission = state.game === "bl2" ? "Sanctuary · Fire" : "Torgue-o! Torgue-o!";
          info.textContent = [
            report.file + "   →   HYBRID   /   New slot",
            mission + " · Playthrough 4 · Stage " + report.expected,

            report.ready ? "Turn-in already ready. The copy keeps it ready." : "Prepare the mission for turn-in. The game calculates the XP reward.",
            "Choose an Xbox download below to add the copy to, or save it to a folder."
          ].join("\n\n");
        }
        const game = state.game;
        const result = await callXbox("list");
        if (game !== state.game) return;
        const downloads = (result.rows || []).filter(row=>row.game===game);
        if (!donor) { await refreshAccount(); info.textContent = "Connect or switch to your Xbox account here to download the latest saves."
          + (send.hidden ? "" : "\n\nAfter Install, prepare upload to review your upload.")
          + (downloads.length ? "\n\nOpen a download for this game below." : "\n\nNo downloads found for this game."); }
        if (game !== state.game) return;
        for (const row of downloads) {
          const b = document.createElement("button");
          b.append(el("strong", "Cloud save · " + row.account + " · " + formatStamp(row.stamp, row.root)),
            el("span", donor ? "Add the hybrid to a free Xbox slot" : row.exported ? "Open this downloaded cloud save" : "Open a local cloud save"));
          b.onclick = () => task(() => donor ? buildCopy(row.root) : openXbox(row.root));
          rows.append(b);
        }
      });
    }

    async function showHybridLocal() {
      donor = state.working || state.selected?.path || "";
      const report = await callXbox("inspect", {path:donor});
      const mission = state.game === "bl2" ? "Sanctuary · Fire" : "Torgue-o! Torgue-o!";
      const localDialog = document.getElementById("hybridLocalDialog") || (() => {
        const dialog = document.createElement("dialog");
        dialog.id = "hybridLocalDialog";
        dialog.innerHTML = `<header><div><small>LOCAL HYBRID COPY</small><h2>Make a hybrid copy</h2></div>
          <button class="btn ghost" id="hybridLocalClose" title="Close hybrid copy">Close</button></header>
          <p id="hybridLocalInfo"></p>
          <footer><button class="btn cyan" id="hybridLocalSave" title="Save the hybrid copy to a folder on this PC">Save copy to folder</button>
          <button class="btn ghost" id="hybridLocalXbox" title="Add the hybrid to an Xbox download">Use Xbox cloud download</button></footer>`;
        dialog.style.cssText = "background:#091324;color:#e8f4ff;border:1px solid #345271;border-radius:16px;padding:24px;width:min(520px,90vw)";
        document.body.append(dialog);
        dialog.querySelector("#hybridLocalClose").onclick = () => dialog.close();
        return dialog;
      })();
      localDialog.querySelector("#hybridLocalInfo").textContent = [
        report.file + " → HYBRID / New slot",
        mission + " · Playthrough 4 · Stage " + report.expected,
        report.ready ? "Turn-in already ready. The copy keeps it ready." : "Prepare the mission for turn-in. The game calculates the XP reward.",
        "This writes a new local save. The original character stays unchanged."
      ].join("\n\n");
      localDialog.querySelector("#hybridLocalSave").onclick = async () => {
        const pick = await api("/api/dialog/folder", {body:{}});
        if (!pick.path) return;
        try {
          const result = await callXbox("copy", {path:donor, destination:pick.path});
          localDialog.close();
          status("Hybrid copy saved locally · " + result.path);
          if (state.folder) await refreshLibrary();
        } catch (err) { showError(err); }
      };
      localDialog.querySelector("#hybridLocalXbox").onclick = () => {
        localDialog.close();
        showXbox(true);
      };
      localDialog.showModal();
    }

};

