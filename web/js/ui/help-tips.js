(()=>{
"use strict";
const descriptions={
 "Sync parts":"Click the source item and check the other items of the same family that should receive its parts.",
 "New gear…":"Start from a gear family or an existing item. Choose parts before adding a new copy.",
 "New character…":"Choose a class and name, then save in a new local slot.",
 "Identify":"Show the item name, its parts and available stat details.",
 "Show parts for all":"Read multiple item codes together. Repeated codes appear once.",
 "Fit section":"Check the current section for missing supporting parts and order them. Undo part edit reverses this change.",
 "Inspect hex":"See the stored bytes of this working copy. This viewer cannot change bytes.",
 "Open raw editor":"Find supported character fields by path or value. Review changes before applying a batch.",
 "Collections":"Add, duplicate or remove records in supported character lists. Review each operation first.",
 "Add entry":"Choose a new record for this collection. Check references before applying.",
 "Review edits":"Compare your pending values with the saved values before writing.",
 "Clear edits":"Discard pending field edits in this window.",
 "Load working copy":"Open the selected BL4 working copy as YAML in Toolbox.",
 "Apply to working copy":"Write the changes to the Studio copy. Review before installing or exporting.",
 "Edit in Simple":"Start with this item and change its parts. Adding makes a separate copy.",
 "Edit in Guided":"Open this item with slot choices and a build summary. Adding keeps the original.",
 "Add copy to backpack":"Add the current builder output to this character’s working backpack. The original item stays.",
 "Add copy to bank":"Add the current builder output to this profile’s working bank.",
 "Back to Items":"Return to the item list. Builder changes are only saved when you add a copy.",
 "Auto-fit":"Use known combinations to fill missing parts and order slots. Check the proposed changes before applying.",
 "Manual":"Choose parts freely for hybrids. The game may reject unsupported combinations.",
 "Library matches only":"Limit choices to known library matches. Clear to explore other parts.",
 "Part section":"Choose which group in the item code receives this part.",
 "Part slot":"Filter parts by their role, such as body or barrel.",
 "Find part or stat":"Search for a name, part ID or effect such as reload.",
 "Go":"Jump to the row containing the hexadecimal byte address.",
 "Xbox Cloud":"Use supported Xbox titles. Download to a local copy before editing. Upload is a separate action.",
 "Undo":"Reverse the last recorded change to the working copy.",
 "Redo":"Reapply the last change you undid.",
 "Item level":"Set the level of this item without changing the character level.",
 "Review":"Check changes to the selected working copy and open advanced tools."
};
const seen=new WeakSet(),generated=new WeakMap();
function attach(doc){
 if(!doc||seen.has(doc))return;
 seen.add(doc);
 function help(event){
  const el=event.target.closest?.("button,input,select,textarea,[role=button],a[href],summary");
  if(!el||el.title&&generated.get(el)!==el.title)return;
  const label=(el.getAttribute("aria-label")||el.labels?.[0]?.firstChild?.textContent||el.placeholder||el.innerText||"").trim().replace(/\s+/g," ").replace(/\s*\(\d+\)$/,"");
  if(!label||label.length>100)return;
  const text=descriptions[label]||(el.type==="checkbox"?"Toggle "+label:el.tagName==="SELECT"?"Choose "+label:el.type==="search"?"Filter results by typing here.":label);
  el.title=text;generated.set(el,text);
  if(descriptions[label]&&!el.hasAttribute("aria-description"))el.setAttribute("aria-description",text);
 }
 for(const name of ["pointerover","focusin"])doc.addEventListener(name,help,true);
 doc.addEventListener("load",e=>{if(e.target.tagName==="IFRAME")attach(e.target.contentDocument)},true);
 doc.querySelectorAll("iframe").forEach(f=>attach(f.contentDocument));
}
attach(document);
})();