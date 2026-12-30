"use strict";
// UI icons are decorative; original text labels and accessible names remain intact.
(() => {
  const icons = {
    cloud:'<path d="M6 18a5 5 0 1 1 .6-10 6.5 6.5 0 0 1 12.5 2A4 4 0 0 1 19 18Z"/>',
    folder:'<path d="M3 7a2 2 0 0 1 2-2h5l2 2h7a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>',
    user:'<circle cx="12" cy="7" r="4"/><path d="M4 21v-2a6 6 0 0 1 6-6h4a6 6 0 0 1 6 6v2"/>',
    gear:'<path d="m12 2 3 5 5 2v6l-5 2-3 5-3-5-5-2V9l5-2Z"/><circle cx="12" cy="12" r="3"/>',
    trophy:'<path d="M8 21h8M12 17v4M7 3h10v8a5 5 0 0 1-10 0ZM7 5H3v4a4 4 0 0 0 4 4m10-8h4v4a4 4 0 0 1-4 4"/>',
    hybrid:'<path d="M6 3v7a5 5 0 0 0 5 5h7M6 21v-6a5 5 0 0 1 5-5h7m-3-3 3 3-3 3m0-1 3 3-3 3"/>',
    check:'<path d="m4 12 5 5L20 6"/>',
    undo:'<path d="M4 10h10a6 6 0 0 1 0 12M4 10l6-6M4 10l6 6"/>',
    redo:'<path d="M20 10H10a6 6 0 0 0 0 12m10-12-6-6m6 6-6 6"/>',
    help:'<circle cx="12" cy="12" r="9"/><path d="M9.5 9a2.5 2.5 0 1 1 4 2L12 13m0 3h.01"/>',
    review:'<path d="M7 3h10v18H7zM10 8h4m-4 4h4m-4 4h4"/>',
    map:'<path d="m3 5 6-2 6 3 6-2v15l-6 2-6-3-6 2ZM9 3v15M15 6v15"/>',
    flag:'<path d="M5 22V3m0 2c5-5 10 4 15-1v12c-5 5-10-4-15 1"/>',
    spark:'<path d="m12 2 2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5Z"/>',
    lock:'<rect x="5" y="10" width="14" height="11" rx="2"/><path d="M8 10V7a4 4 0 0 1 8 0v3"/>',
    tools:'<path d="M14 6a5 5 0 0 0-6-3l3 3-4 4-3-3a5 5 0 0 0 6 6l8 8 3-3-8-8a5 5 0 0 0 1-4Z"/>',
    plus:'<path d="M12 5v14M5 12h14"/>',
    trash:'<path d="M4 7h16M9 7V4h6v3M7 7l1 14h8l1-14M10 11v6m4-6v6"/>',
    copy:'<rect x="8" y="8" width="12" height="12" rx="2"/><path d="M4 16V4h12"/>',
    download:'<path d="M12 3v12m-5-5 5 5 5-5M4 17v4h16v-4"/>',
    upload:'<path d="M12 16V4m-5 5 5-5 5 5M4 17v4h16v-4"/>',
    search:'<circle cx="10" cy="10" r="6"/><path d="m15 15 6 6"/>',
    sliders:'<path d="M4 6h16M4 12h16M4 18h16M8 3v6m8 0v6m-5 0v6"/>',
    close:'<path d="m6 6 12 12M18 6 6 18"/>',
    arrow:'<path d="M4 12h16m-6-6 6 6-6 6"/>',
    library:'<path d="M3 4h4v16H3zm6 0h4v16H9zm6 1 4-1 4 15-4 1Z"/>',
  };
  const tabs = {character:['user','blue'],gear:['gear','gold'],profile:['trophy','violet'],hybrid:['hybrid','pink'],hybridSave:['hybrid','pink'],skills:['spark','lime'],atlas:['map','mint'],campaign:['flag','blue'],studio:['spark','pink'],locker:['lock','gold'],fusion:['hybrid','pink'],visage:['user','violet'],tools:['tools','slate'],advanced:['sliders','slate']};
  const ids = {btnXbox:['cloud','mint'],btnOpenFile:['folder','blue'],quickHybrid:['hybrid','pink'],btnOpen:['folder','blue'],btnInstall:['check','green'],btnReview:['review','violet'],btnHelp:['help','slate'],btnTopUndo:['undo','slate'],btnTopRedo:['redo','slate'],btnToggleLibrary:['library','slate'],btnScan:['search','mint'],btnFolder:['folder','blue'],partsApply:['check','green'],partsCreate:['plus','gold'],partsClose:['close','slate'],gearClose:['close','slate'],gearAdd:['plus','gold'],downloadXbox:['download','mint'],xboxCloud:['upload','pink'],xboxConnect:['cloud','mint'],xboxReturn:['check','green']};
  const actions = [
    [/^(?:copy|export)\b/i,'copy','blue'], [/^(?:add|create|new)\b/i,'plus','gold'],
    [/^(?:remove|delete|discard)\b/i,'trash','danger'], [/^(?:apply|install|save changes)\b/i,'check','green'],
    [/^(?:hybrid|make hybrid)\b/i,'hybrid','pink'], [/^(?:edit parts|customize|edit item)\b/i,'sliders','gold'],
    [/^(?:browse|open|import)\b/i,'folder','blue'], [/^(?:download)\b/i,'download','mint'],
    [/^(?:upload)\b/i,'upload','pink'], [/^(?:close|cancel)\b/i,'close','slate'],
    [/^(?:reset|undo)\b/i,'undo','slate'], [/^(?:review)\b/i,'review','violet'],
  ];
  function apply(button) {
    if (button.closest("#gearLibrary #gearResults") || button.closest(".gw-item-row") || button.querySelector("svg")) return;
    const tab = button.dataset.wsTab || button.dataset.edit;
    let config = ids[button.id] || tabs[tab];
    if (!config && button.classList.contains('btn')) {
      const rule = actions.find(rule=>rule[0].test(button.textContent.trim()));
      if (rule) config = rule.slice(1);
    }
    if (!config) return;
    const [key,tone] = config;
    if (button.dataset.icon===key && button.dataset.tone===tone) return;
    button.dataset.icon = key; button.dataset.tone = tone;
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="black" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round">${icons[key]}</svg>`;
    button.style.setProperty("--ui-icon", `url("data:image/svg+xml,${encodeURIComponent(svg)}")`);
  }
  function decorate(root) {
    if (root.nodeType !== Node.ELEMENT_NODE) return;
    if (root.matches('button')) apply(root);
    root.querySelectorAll('button').forEach(apply);
  }
  function start() {
    decorate(document.body);
    new MutationObserver(events=>{
      for (const event of events) {
        if(event.type==='characterData') { const button=event.target.parentElement?.closest('button'); if(button) apply(button); }
        else { event.addedNodes.forEach(decorate); if(event.target.matches?.('button')) apply(event.target); }
      }
    }).observe(document.body,{childList:true,subtree:true,characterData:true});
  }
  if (document.readyState==='loading') document.addEventListener('DOMContentLoaded',start,{once:true}); else start();
})();
