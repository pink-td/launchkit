"""Bounded, read-only native ownership/group hints, not action authorization."""

SCOPE_JS = r"""
(nodes) => {
 const input=Array.from(nodes||[]).slice(0,140), none=input.map(()=>"");
 const d=document, body=d.body, screen=d.documentElement;
 if(!body||!screen||!screen.clientWidth||!screen.clientHeight)return none;
 const OWNED="input,select,textarea,button,[role=button]";
 const LIST="[role=listbox]";
 const LAND="main,header,nav,aside,footer,[role=main],[role=navigation],[role=banner],[role=toolbar],[role=dialog],[role=menu],[role=tablist]";
 const NO="template,iframe,object,embed,[hidden],[inert],[aria-hidden=true],[role=dialog],[role=menu]";
 const PANEL="section,article,fieldset,details,[role=region],[role=group],[role=tabpanel]";
 const RISK=/(?:^|[^a-z])(?:password|secret|token|credential|sign[ -]?in|log[ -]?in|sign[ -]?up|account|payment|e-mail|email|billing|phone|upload|delete|remove account|export)(?:$|[^a-z])/i;
 const names=new Map(), bounds=new WeakMap(), inventories=new WeakMap();
 const ids=d.querySelectorAll("[id]");
 if(ids.length>5500)return none;
 for(const e of ids){
   const id=e.getAttribute("id");
   if(id&&id.length<=128)names.set(id,names.has(id)?null:e);
 }
 function visible(e){
   if(!e)return null;
   if(bounds.has(e))return bounds.get(e);
   let ret=null;
   if(e.ownerDocument===d&&!e.closest(NO)){
     const r=e.getBoundingClientRect();
     if(Number.isFinite(r.x)&&Number.isFinite(r.y)&&r.width>=4&&r.height>=4&&r.x>=-.25&&r.y>=-.25&&
           r.right<=screen.clientWidth+.25&&r.bottom<=screen.clientHeight+.25){
       let ok=true;
       for(let a=e;a&&a!==screen;a=a.parentElement){
         const s=getComputedStyle(a);
         if(s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.2){ok=false;break;}
       }
       if(ok){
         // Some disabled native controls set pointer-events:none. They still
         // participate in ownership, never in a new permission to operate.
         const b=d.elementFromPoint(r.x+r.width*.5,r.y+r.height*.5);
         if(b&&(e===b||e.contains(b)||(e.disabled===true||e.getAttribute("aria-disabled")==="true")&&b.contains(e)))
           ret=[r.x,r.y,r.right,r.bottom,r.width,r.height];
       }
     }
   }
   bounds.set(e,ret);return ret;
 }
 const text=(s)=>String(s||"").trim().replace(/\s+/g," ").slice(0,110);
 const simple=t=>t.length>=2&&t.length<=100&&!RISK.test(t);
 function named(e){
   const a=text(e.getAttribute("aria-label")), by=text(e.getAttribute("aria-labelledby"));
   if(by){
     const fields=by.split(" ");
     if(fields.length!==1)return null;
     const l=names.get(fields[0]);
     const b=l&&visible(l)?text(l.innerText):"";
     if(!simple(b)||a&&a.toLowerCase()!==b.toLowerCase())return null;
     return b;
   }
   if(a)return simple(a)?a:null;
   if(e.tagName==="FIELDSET"){
     const legs=Array.from(e.children).filter(x=>x.tagName==="LEGEND"&&visible(x));
     const legend=legs.length===1?text(legs[0].innerText):"";
     return simple(legend)?legend:null;
   }
   return null;
 }
 function path(e) {
   const parts=[];
   for(let n=e;n&&n!==body&&parts.length<=15;n=n.parentElement){
     if(!n.parentElement)return "";
     const index=Array.prototype.indexOf.call(n.parentElement.children,n);
     if(index<0||index>8000)return "";
     parts.unshift(index);
     if(n.parentElement===body)return parts.join("/");
   }
   return "";
 }
 function hint(e){
   const labs=Array.from(e.labels||[]).slice(0,5).map(l=>text(l.innerText));
   return [e.getAttribute("aria-label"),e.getAttribute("title"),e.getAttribute("autocomplete"),
           e.getAttribute("placeholder"),e.getAttribute("name"),...labs].map(text).join(" ").slice(0,400);
 }
 const textInput=(e)=>e.tagName==="TEXTAREA"||e.tagName==="SELECT"||
   e.tagName==="INPUT"&&["text","number","search","range","checkbox","radio"].includes(e.type);
 const potentialInput=(e)=>e.tagName==="TEXTAREA"||e.tagName==="SELECT"||e.tagName==="INPUT"&&e.type!=="hidden";
 const writable=(e)=>textInput(e)&&!e.readOnly&&!e.disabled&&e.getAttribute("aria-disabled")!=="true"&&!RISK.test(hint(e));
 const plainButton=(e)=>e.tagName==="BUTTON"&&!e.hasAttribute("aria-haspopup")&&!e.hasAttribute("aria-expanded")&&
   !e.hasAttribute("aria-pressed")&&!e.matches("[role]:not([role=button])")&&
   !["formaction","formtarget","formmethod","formenctype","formnovalidate","command","commandfor","popovertarget"]
     .some(a=>e.hasAttribute(a))&&simple(text(e.getAttribute("aria-label")||e.getAttribute("title")||e.innerText));
 const item=(e)=>e.closest("a[href]")||!visible(e)?null:
   (potentialInput(e)?(RISK.test(hint(e))||!textInput(e)?"blocked":writable(e)?"field":"readonly"):
    e.matches("button,[role=button]")&&plainButton(e)?"button":e.matches("button,[role=button]")?"blocked":null);
 const inventory=root=>{
   if(inventories.has(root))return inventories.get(root);
   const all=root.querySelectorAll(OWNED);
   let facts=null;
   if(all.length<=30){
      facts=[];
      for(const e of all){
        if(e.closest(LIST))continue; // one named listbox is counted once separately
        const type=item(e);
        if(type)facts.push({e,type});
      }
   }
   inventories.set(root,facts);return facts;
 };
 function explicitTarget(e){
   if(!e.hasAttribute("aria-controls"))return null;
   const namesRef=text(e.getAttribute("aria-controls")).split(" ");
   if(namesRef.length!==1)return false;
   const t=names.get(namesRef[0]);
   const shell="header,nav,aside,footer,[role=banner],[role=navigation],[role=toolbar]";
   if(!t||e.closest(shell)!==t.closest(shell)||t===e||t.contains(e)||!visible(t)||!path(t)||t.closest(LAND)===t||t.closest(NO)||
      !t.matches("output,[role=status],[role=region]")||
      (t.matches("[role=region]:not(output)")&&!named(t))||
      t.querySelector("input,textarea,select,button,iframe,form,[contenteditable]:not([contenteditable=false])"))return false;
   return t;
 }
 function panel(e){
   if(e.matches(PANEL+","+LAND+","+LIST+",form,[data-panel],[aria-labelledby]") &&
         !e.matches("input,select,textarea,button,[role=button]"))return true;
   if(e.matches("div,[role]")&&/(?:^|[\s_-])(?:panel|card|sidebar|inspector|workspace|split-pane)(?:$|[\s_-])/i.test(
            [e.getAttribute("id"),e.getAttribute("class")].join(" ").slice(0,170)))return true;
   return false;
 }
 function branchBarrier(root,e){
   for(let n=e.parentElement;n&&n!==root;n=n.parentElement)if(panel(n))return true;
   return false;
 }
 function compact(members, root, dimensions){
   // Numeric geometry is checked locally but never returned or exposed as labels.
   const b=visible(root),r=members.map(visible);
   if(!b||!r.length||r.some(x=>!x))return false;
   const left=Math.min(...r.map(x=>x[0])),top=Math.min(...r.map(x=>x[1]));
   const right=Math.max(...r.map(x=>x[2])),bottom=Math.max(...r.map(x=>x[3]));
   return b[4]<=Math.min(dimensions[0],screen.clientWidth*.92)&&b[5]<=Math.min(dimensions[1],screen.clientHeight*.88)&&
          right-left<=dimensions[0]-10&&bottom-top<=dimensions[1]-10;
 }
 function choiceCandidate(root){
   if(!root.matches("section,article,fieldset,div,[role=group],[role=region]")||root.matches(LAND)||!visible(root))return null;
   const found=Array.from(root.querySelectorAll(LIST)).filter(visible);
   if(found.length!==2||found[0].contains(found[1])||found[1].contains(found[0]))return null;
   const labels=found.map(named);
   if(labels.some(x=>!x)||labels[0].toLowerCase()===labels[1].toLowerCase())return null;
   // A field/result may sit below the two lists. Don't stop at their
   // immediate subcontainer unless it is a true independent panel.
   const rows=inventory(root);
   if(!rows||rows.some(x=>x.type==="blocked"||x.e.form))return null;
   let fields=rows.filter(x=>x.type==="field").map(x=>x.e);
   const outputs=rows.filter(x=>x.type==="readonly").map(x=>x.e);
   const buttons=rows.filter(x=>x.type==="button").map(x=>x.e);
   const numberOrText=e=>e.tagName==="TEXTAREA"||e.tagName==="INPUT"&&["text","number","search"].includes(e.type);
   const rolePair=words=>{
     const a=/^input\b(.*)$/i.exec(words[0]), z=/^output\b(.*)$/i.exec(words[1]);
     return !!(a&&z&&a[1].trim().toLowerCase()===z[1].trim().toLowerCase());
   };
   const numeric=e=>e.tagName==="INPUT"&&(e.type==="number"||/^(?:numeric|decimal)$/.test(e.getAttribute("inputmode")||""));
   const fieldLabel=e=>{
     const near=Array.from(e.labels||[]).filter(l=>l.parentElement===e.parentElement&&visible(l));
     return near.length===1?text(near[0].innerText):"";
   };
   let reverse=null;
   // Bidirectional calculators have two editable fields. Include the independently
   // labelled partner in boundary checks, but never offer it to the forward plan.
   if(fields.length===2&&outputs.length===0&&rolePair(labels)&&fields.every(numeric)&&
      fields[0].parentElement===fields[1].parentElement){
     const [a,z]=fields.map(fieldLabel);
     if(rolePair([a,z])){reverse=fields[1];fields=fields.slice(0,1);}
   }
   if(fields.length!==1||!numberOrText(fields[0])||outputs.length>1||
      outputs.some(e=>!numberOrText(e)||!e.readOnly)||buttons.length>1||
      buttons.some(e=>!/^swap(?: units?| input and output(?: units?)?)?$/i.test(text(e.getAttribute("aria-label")||e.getAttribute("title")||e.innerText))))return null;
   const members=[...found,...fields,...outputs,...buttons];
   // None of these unrelated panel owners may be crossed. A listbox itself
   // is a member, not each option; its immediate wrapper can be a plain div.
   function crosses(e){
     for(let n=e.parentElement;n&&n!==root;n=n.parentElement){
       if(!panel(n))continue;
       if(n.matches("div:not([role]):not([data-panel])")&&found.every(list=>n.contains(list))&&
            !n.contains(fields[0])&&!n.querySelector("button,input,textarea,select,[role=button]"))continue;
       return true;
     }
     return false;
   }
   const boundary=reverse?[...members,reverse]:members;
   if(boundary.some(crosses)||!compact(boundary,root,[970,565]))return null;
   return {lists:found, members};
 }
 function nearestChoice(e){
   const list=e.closest(LIST), first=list||e;
   if(list&&(!visible(list)||e!==list&&e.parentElement!==list||
       e!==list&&e.querySelector("input,button,select,textarea,a[href],iframe")))return null;
   for(let p=first.parentElement,i=0;p&&p!==body&&i<5;p=p.parentElement,i++){
     if(p.matches(LAND+",form")||p.closest(NO))return null;
     const c=choiceCandidate(p);
     if(c&&c.members.includes(first))return p;
     if(panel(p)&&!p.matches("div:not([role]):not([data-panel])"))return null;
   }
   return null;
 }
 function namedRegion(e){
   for(let p=e.parentElement,i=0;p&&p!==body&&i<7;p=p.parentElement,i++){
      if(p.matches(LAND))return null;
      if(!p.matches("fieldset,[role=group],[role=region]")) {
        if(panel(p))return null;
        continue;
      }
      if(!named(p)||!visible(p))return null;
      const rows=inventory(p);
      if(!rows||!rows.some(x=>x.e===e)||rows.length>8||
          rows.some(x=>x.type==="blocked"||x.e.form||branchBarrier(p,x.e))||
          !compact(rows.map(x=>x.e),p,[850,580]))return null;
      return p;
   }
   return null;
 }
 function clusterCandidate(e){
   for(let p=e.parentElement,i=0;p&&p!==body&&i<6;p=p.parentElement,i++){
     if(p.matches(LAND+",form")||!p.matches("div,section,article,fieldset,[role=region],[role=group]")) {
       if(panel(p))return null;
       continue;
     }
     const facts=inventory(p);
     if(facts&&facts.some(x=>x.e===e)&&facts.length>=2&&facts.length<=5&&
       facts.filter(x=>x.type==="button").length===1&&facts.filter(x=>x.type==="field").length>=1&&
       facts.filter(x=>x.type==="field").length<=3&&facts.every(x=>x.type!=="blocked"&&!x.e.form&&!branchBarrier(p,x.e))&&
       !p.querySelector(LIST+",[role=tabpanel],h1")&&
       !/(?:^|[\s_-])(?:shell|layout|app-root|main-content)(?:$|[\s_-])/i.test(
          [p.getAttribute("id"),p.getAttribute("class")].join(" ").slice(0,170))&&
       compact(facts.map(x=>x.e),p,[785,495]))return p;
     // Never climb from a recognized local panel into another local panel.
     if(panel(p))return null;
   }
   return null;
 }
 return input.map(e=>{
   if(!e||!visible(e)||e.closest("a[href]"))return "";
   const tag=(prefix,p)=>p&&path(p)?prefix+":"+path(p):"";
   const t=item(e),list=e.closest(LIST);
   if(!t&&!list||t==="blocked")return "";
   if(e.form){
      const f=e.form;
      if(f.tagName!=="FORM"||!visible(f)||RISK.test(hint(e))||e.closest(NO))return "";
      const members=Array.from(f.elements||[]);
      if(members.length>30||members.some(x=>x.matches("input[type=password],input[type=email],input[type=tel],input[type=file]")||
           RISK.test(hint(x))))return "";
      return tag("form",f);
   }
   if(e.closest("form"))return ""; // CSS ancestry is not native ownership
   const target=explicitTarget(e);
   if(target===false)return ""; // conflicting declared target fails closed
   if(target)return tag("target",target);
   const choice=nearestChoice(e);
   if(choice)return tag("choice",choice);
   if(list)return "";
   const r=namedRegion(e);
   if(r)return tag("region",r);
   const c=clusterCandidate(e);
   return tag("cluster",c);
 });
}
"""
