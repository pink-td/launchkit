"""Read-only evidence from a native paired-CSV change-results view."""
from tools.paired_csv_inputs import ORIGIN
from tools.numeric_panel_transport import _locator, Rejected


OBSERVE = r"""() => {
 const d=document,b=d.body;
 if(!b||window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash)return null;
 const clean=s=>String(s||'').replace(/\s+/g,' ').trim();
 const bad='aside,nav,footer,form,dialog,[role=dialog],[role=complementary],[role=navigation],[hidden],[inert],[aria-hidden=true]';
 const geometry=r=>r&&r.width>=3&&r.height>=3?[r.x,r.y,r.width,r.height]:null;
 const shown=e=>{if(!e||e.closest(bad))return null;
   for(let n=e;n;n=n.parentElement){const s=getComputedStyle(n);
     if(s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.6)return null;}
   return geometry(e.getBoundingClientRect());};
 const key=e=>{
   if(/^[a-zA-Z][\w.:-]{0,63}$/.test(e.id||'')&&d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return 'id:'+e.id;
   const p=[];for(let n=e;n&&n!==b&&p.length<9;n=n.parentElement){
     if(!n.parentElement)return null;
     p.unshift(Array.from(n.parentElement.children).indexOf(n));
     if(n.parentElement===b&&p.every(i=>i>=0&&i<1000))return 'dom:'+p.join('/');
   }return null;
 };
 const glyph=(e,word)=>{
   const hits=[],walker=d.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   for(let n=walker.nextNode();n;n=walker.nextNode()){
     if(!shown(n.parentElement))continue;
     const at=n.data.indexOf(word);
     if(at<0)continue;
     if(n.data.indexOf(word,at+word.length)>=0)return null;
     const r=d.createRange();r.setStart(n,at);r.setEnd(n,at+word.length);
     const box=geometry(r.getBoundingClientRect());if(box)hits.push(box);
   }return hits.length===1?hits[0]:null;
 };
 const cells=(r)=>Array.from(r.cells);
 const proofs=[];
 let malformed=false;
 for(const t of d.querySelectorAll('table')){
   if(!shown(t)||t.closest('button,[role=button],a[href]')||t.querySelector('table'))continue;
   const all=Array.from(t.rows);
   const headers=all.filter(r=>shown(r)&&cells(r).every(c=>c.tagName==='TH'&&c.colSpan===1&&c.rowSpan===1));
   const matching=headers.map(r=>{
     const names=cells(r).map(c=>clean(c.innerText));
     return [names,names.reduce((a,n,i)=>/^(?:record|key)$/i.test(n)?[...a,i]:a,[]),
       names.reduce((a,n,i)=>/^changed fields\s*\(\s*old\s*→\s*new\s*\)$/i.test(n)?[...a,i]:a,[])];
   }).filter(([,record,changed])=>record.length&&changed.length);
   if(!matching.length)continue;
   if(matching.length!==1||matching[0][1].length!==1||matching[0][2].length!==1){malformed=true;continue;}
   const [names,[ri],[ci]]=matching[0];
   const rows=all.filter(r=>shown(r)&&cells(r)[ri]&&clean(cells(r)[ri].innerText)==='Lattice 31');
   if(rows.length!==1){if(rows.length>1)malformed=true;continue;}
   const r=rows[0],c=cells(r);
   if(c.length!==names.length||!c.every(x=>x.colSpan===1&&x.rowSpan===1)||!shown(c[ri])||!shown(c[ci])||
     c[ci].querySelector('a,button,input,select,textarea,[contenteditable]')){malformed=true;continue;}
   // Restrict the fixture proof to one field, one old value, one direction and one new value.
   if(!/^Value\s*:?\s*Amber Quartz\s*→\s*Indigo Cedar$/.test(clean(c[ci].innerText))){malformed=true;continue;}
   const boxes={record:glyph(c[ri],'Lattice 31'),field:glyph(c[ci],'Value'),old:glyph(c[ci],'Amber Quartz'),
     arrow:glyph(c[ci],'→'),new:glyph(c[ci],'Indigo Cedar')};
   const table=key(t),row=key(r);
   if(!table||!row||!Object.values(boxes).every(Boolean)){malformed=true;continue;}
   proofs.push({table,row,record:'Lattice 31',field:'Value',old:'Amber Quartz',new:'Indigo Cedar',boxes});
 }
 if(malformed||proofs.length>1)return null;
 if(proofs.length===1)return {proof:proofs[0],reveal:null};
 const buttons=[...d.querySelectorAll('button')].filter(e=>shown(e)&&!e.disabled&&!e.form&&
   !e.matches('[aria-disabled=true],[aria-current=true],[aria-selected=true],[aria-pressed=true]'));
 const label=e=>clean(e.innerText).match(/^(Added|Changed|Removed)\s*\(?\s*(0|[1-9]\d{0,5})\s*\)?$/i);
 const bindings=[];
 for(const e of buttons){
   const m=label(e);if(!m||m[1].toLowerCase()!=='changed'||Number(m[2])===0||e.hasAttribute('formaction'))continue;
   if(e.getAttribute('aria-label')&&clean(e.getAttribute('aria-label'))!==clean(e.innerText))continue;
   const group=e.parentElement;
   if(!group||group===b||group.matches('main,article')||
     ![...group.children].every(x=>x.matches('button')||!shown(x)))continue;
   const members=[...group.children].filter(x=>x.matches('button')&&shown(x));
   const names=members.map(label);
   if(members.length!==3||names.some(x=>!x)||new Set(names.map(x=>x[1].toLowerCase())).size!==3)continue;
   const button=key(e),owner=key(group),box=shown(e);
   if(button&&owner&&box)bindings.push({button,owner,label:clean(e.innerText),count:Number(m[2]),box});
 }
 return bindings.length===1?{proof:null,reveal:bindings[0]}:null;
}"""


def inspect_result(page):
    """Return native proof or a unique read-only reveal binding; never click or scroll."""
    if not ORIGIN.fullmatch(page.url):
        return None
    return page.evaluate(OBSERVE)


def reveal_locator(page, binding):
    """Rebind immediately before the caller's monitored click."""
    current = inspect_result(page)
    live = current and current["reveal"]
    fields = ("button", "owner", "label", "count")
    if not live or not isinstance(binding, dict) or any(live[f] != binding.get(f) for f in fields):
        raise Rejected("paired_csv_result_tab_changed")
    return _locator(page, live["button"])
