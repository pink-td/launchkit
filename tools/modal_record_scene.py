"""Read-only trusted DOM scope facts for local add-record dialogs, not an action."""
_COMMON=r"""
 const d=document,b=d.body,r=d.documentElement,stamp=performance.timeOrigin;
 const items=Array.from(nodes||[]).slice(0,140);
 const bad="a[href],nav,aside,footer,[role=navigation],[role=menu],iframe,object,embed,template";
 const invisible="[inert],[hidden],[aria-hidden=true]";
 const risky=/\b(?:share|publish|upload|download|import|export|invite|delete|remove|account|log[ -]?in|sign[ -]?(?:in|up)|password|credential|secret|token|payment|billing|email|phone|attachment|administrator|send|network|profile)\b/i;
 const kinds="project|board|document|note|task|item|record|card|workspace|page|list|bookmark|entry|category|folder|event|issue";
 const newRE=new RegExp("^(?:\\+ ?)?(?:new|add|create)(?: (?:a|an))? ("+kinds+")$","i");
 const saveRE=new RegExp("^(?:create|save|add|(?:create|save|add)(?: (?:a|an))? ("+kinds+"))$","i");
 const dlg="dialog[open],[role=dialog],[role=alertdialog]";
 const main="main,[role=main]";
 if(!b||!r||!Number.isFinite(stamp)||!r.clientWidth||!r.clientHeight)return BLANK;
 const ids=new Map(),idNodes=d.querySelectorAll("[id]");
 if(idNodes.length>4500)return BLANK;
 for(const el of idNodes){
   const id=el.getAttribute("id");
   if(id&&id.length<=100)ids.set(id,ids.has(id)?null:el);
 }
 function key(e){
   const path=[];
   for(let n=e;n&&n!==b&&path.length<14;n=n.parentElement){
     if(!n.parentElement)return null;
     const i=Array.prototype.indexOf.call(n.parentElement.children,n);
     if(i<0||i>9999)return null;
     path.unshift(i);
     if(n.parentElement===b)return path.join("/");
   }
   return null;
 }
 function find(k){
   if(typeof k!=="string"||!/^[0-9]{1,4}(?:\/[0-9]{1,4}){0,13}$/.test(k))return null;
   let e=b;for(const i of k.split("/"))e=e?.children[Number(i)];return e||null;
 }
 const txt=s=>String(s||"").trim().replace(/\s+/g," ").slice(0,105);
 const short=s=>s.length>=1&&s.length<=80&&!risky.test(s)&&!/[<>@]/.test(s);
 const rect=e=>{
   if(!e||e.ownerDocument!==d)return null;
   const x=e.getBoundingClientRect();
   return Number.isFinite(x.x)&&Number.isFinite(x.y)&&x.width>=5&&x.height>=5&&x.x>=-.25&&x.y>=-.25&&
     x.right<=r.clientWidth+.25&&x.bottom<=r.clientHeight+.25?[x.x,x.y,x.width,x.height]:null;
 };
 const midpoint=x=>d.elementFromPoint(x[0]+x[2]/2,x[1]+x[3]/2);
 const hit=e=>{const x=rect(e);return !!x&&e.contains(midpoint(x));};
 function visible(e){
   if(!rect(e)||e.closest(invisible))return false;
   for(let n=e;n&&n!==r;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.visibility!=="visible"||s.display==="none"||Number(s.opacity)<.15)return false;
   }
   return true;
 }
 function named(e,other=""){
   const aria=txt(e.getAttribute("aria-label")), by=txt(e.getAttribute("aria-labelledby"));
   if(by){
      const lab=ids.get(by), target=lab&&visible(lab)?txt(lab.innerText):"";
      return short(target)&&(!aria||target.toLowerCase()===aria.toLowerCase())?target:"";
   }
   return short(aria||other)?aria||other:"";
 }
 function safe(e){
   return !e.form&&!e.closest(bad+",form")&&
    !["href","target","form","formaction","formmethod","formtarget","formenctype","formnovalidate","command","commandfor","data-href","data-url","popovertarget"].some(k=>e.hasAttribute(k))&&
    !Array.from(e.attributes||[]).some(a=>/^on/i.test(a.name));
 }
 const btn=e=>e.tagName==="BUTTON"&&safe(e)&&(!e.getAttribute("role")||e.getAttribute("role")==="button")&&
    !e.hasAttribute("aria-pressed")&&e.getAttribute("aria-haspopup")!=="menu";
 const enabled=e=>!e.disabled&&e.getAttribute("aria-disabled")!=="true";
 const buttonName=e=>named(e,txt(e.innerText||e.getAttribute("title")));
 function opener(e){
   if(!e||!btn(e))return null;
   const name=buttonName(e), m=newRE.exec(name), ref=e.getAttribute("aria-controls");
   if(!m||ref&&!ids.get(ref))return null;
   return {kind:m[1].toLowerCase(),name:name.toLowerCase(),type:e.type,ref:ref||""};
 }
 function full(e){
   const x=rect(e);
   return x&&visible(e)&&x[0]<=r.clientWidth*.05&&x[1]<=r.clientHeight*.05&&
     x[0]+x[2]>=r.clientWidth*.95&&x[1]+x[3]>=r.clientHeight*.95;
 }
 function drawn(e){
   const s=getComputedStyle(e),c=String(s.backgroundColor||"").replace(/\s+/g,"");
   if(s.pointerEvents==="none")return false;
   if(s.backdropFilter&&s.backdropFilter!=="none")return true;
   const rgba=/^rgba\([^,]+,[^,]+,[^,]+,([0-9.]+)\)$/i.exec(c);
   return rgba?Number(rgba[1])>=.12:/^rgb\([^/]+\)$/i.test(c);
 }
 const fixed=e=>full(e)&&getComputedStyle(e).position==="fixed";
 const openDialogs=()=>Array.from(d.querySelectorAll(dlg)).filter(visible);
"""
_OPEN=r"""
 const set=d.querySelectorAll("div,section,aside,dialog,[role=dialog]");
 if(set.length>2200||openDialogs().length||Array.from(set).some(e=>fixed(e)&&drawn(e)))return [];
 function region(e,owner){
   const heading=h=>/^(?:H[1-4]|LEGEND)$/.test(h.tagName);
   for(let x=e.parentElement,depth=0;x&&x!==owner&&depth<5;x=x.parentElement,depth++){
     if(!visible(x)||!x.matches("section,article,fieldset,[role=group],[role=region],[role=toolbar],div")||!key(x))continue;
     const kids=Array.from(x.children);
     if(kids.length>26)continue;
     const headers=kids.flatMap(z=>heading(z)?[z]:
       z.matches("header,div")?Array.from(z.children).filter(heading):[]).filter(visible);
     const label=named(x,headers.length===1?txt(headers[0].innerText):"");
     const bounds=rect(x);
     if(!label||!bounds)continue;
     if(x.tagName==="DIV"&&!x.getAttribute("role")&&
        (headers.length!==1||rect(headers[0])[1]-bounds[1]>105||
         Array.from(x.querySelectorAll("button")).filter(v=>opener(v)&&visible(v)).length!==1))continue;
     let chain="",n=e;
     for(let i=0;i<6&&n!==x;i++,n=n.parentElement)chain+=n.tagName+":"+(n.getAttribute("role")||"")+"/";
     if(n===x)return {x,label:label.toLowerCase(),chain,tag:x.tagName,role:x.getAttribute("role")||"",bounds};
   }
   return null;
 }
 const groups=new Map();
 for(let i=0;i<items.length;i++){
   const e=items[i],msg=opener(e),o=e.closest(main);
   if(!msg||!o||!visible(o)||!visible(e)||!enabled(e)||!hit(e)||!key(e)||!key(o))continue;
   if(!groups.has(msg.kind))groups.set(msg.kind,[]);
   groups.get(msg.kind).push({i,e,msg,o,region:region(e,o)});
   if(groups.size>10)return [];
 }
 const result=[];
 for(const rows of groups.values()){
   const first=rows[0], f=first.region;
   if(rows.length>1){
      const keys=new Set(),zones=new Set();
      if(rows.length>6||!f||!rows.every(({msg,o,region:q})=>{
        if(o!==first.o||!q||keys.has(q.label)||zones.has(q.x)||q.chain!==f.chain||q.tag!==f.tag||q.role!==f.role||
           msg.name!==first.msg.name||msg.type!==first.msg.type||msg.ref!==first.msg.ref)return false;
        const [x,y,w,h]=q.bounds;
        if([...zones].some(z=>{
           const [u,v,a,b]=rect(z);return Math.min(x+w,u+a)-Math.max(x,u)>3&&Math.min(y+h,v+b)-Math.max(y,v)>3;
        }))return false;
        keys.add(q.label);zones.add(q.x);return true;
      }))continue;
   }
   result.push({openerIndex:first.i,openerKey:key(first.e),ownerKey:key(f?.x||first.o),workspaceKey:key(first.o),openerBox:rect(first.e),
                kind:first.msg.kind,groupSize:rows.length,stamp,baselineClear:true});
 }
 return result.length<=5?result:[];
"""

_OVER=r"""
 if(!args||args.baselineClear!==true||args.stamp!==stamp||!Number.isInteger(args.openerIndex)||
     typeof args.kind!=="string"||!(new RegExp("^(?:"+kinds+")$")).test(args.kind))return null;
 const e=find(args.openerKey),own=find(args.ownerKey),mainRoot=find(args.workspaceKey),old=e&&opener(e),x=rect(e);
 // Numeric path identity is stronger than an index; newly inserted modal
 // nodes may legitimately renumber the subject's selector index.
 if(!e||!own||!mainRoot||!own.contains(e)||!mainRoot.contains(own)||!old||old.kind!==args.kind||e.closest(main)!==mainRoot||!x||
    !Array.isArray(args.openerBox)||args.openerBox.length!==4||
    !x.every((v,i)=>typeof args.openerBox[i]==="number"&&Math.abs(v-args.openerBox[i])<=5))return null;
 const target=midpoint(x);
 if(!target||target===b||e.contains(target)||!visible(target))return null;
 function labels(field){
   const a=Array.from(field.labels||[]).filter(visible).map(l=>txt(l.innerText)).filter(short);
   const prev=field.previousElementSibling;
   if(!a.length&&prev?.tagName==="LABEL"&&visible(prev)&&!prev.control&&!prev.hasAttribute("for")&&
      field.parentElement.querySelectorAll("input,select,textarea").length===1)a.push(txt(prev.innerText));
   if(a.length>1)return "";
   return named(field,a[0]||txt(field.getAttribute("placeholder")));
 }
 function qualify(host){
   if(host===b||host.contains(e)||host.contains(own)||!visible(host)||host.closest(bad+",form")||!key(host))return null;
   const box=rect(host);
   if(box[2]<180||box[3]<105||box[2]>r.clientWidth*.88||box[3]>r.clientHeight*.90||
     host.querySelector("a[href],form,input[type=hidden],input[type=password],input[type=file],input[type=url],input[type=email],input[type=tel],iframe,object,embed,script,video,audio,[contenteditable]:not([contenteditable=false]),[role=link]"))return null;
   const heads=Array.from(host.querySelectorAll("h1,h2,h3,h4,[role=heading]")).filter(visible);
   if(heads.length>2)return null;
   const matchesKind=h=>newRE.exec(txt(h.innerText))?.[1]?.toLowerCase()===args.kind;
   const matching=heads.filter(matchesKind);
   const ref=host.getAttribute("aria-labelledby"),label=txt(host.getAttribute("aria-label"));
   const namedTitle=ref?ids.get(ref):null;
   let h=matching.length===1?matching[0]:null;
   if(!h&&matching.length===0&&namedTitle&&host.contains(namedTitle)&&namedTitle!==host&&
      namedTitle.matches("div,span,p,strong")&&!namedTitle.children.length&&visible(namedTitle)&&
      !namedTitle.closest("button,input,textarea,select,[role=button],[contenteditable]")&&matchesKind(namedTitle)){
     // An author-linked, visible text-only title is equivalent to a heading.
     // Never infer it from CSS names or match text outside this window.
     h=namedTitle;
   }
   if(!h||!key(h)||ref&&namedTitle!==h||label&&label.toLowerCase()!==txt(h.innerText).toLowerCase())return null;
   const set=host.querySelectorAll("input,select,textarea,button,[role=button],[role=combobox]");
   if(set.length<3||set.length>17)return null;
   const f=[],c=[],k=[],extras=[],passive=new Map();
   // Do not click decorative or optional settings. They may coexist with a
   // simple record only in separately labelled homogeneous closed groups.
   function unoperatedChoice(ctl){
     const group=ctl.parentElement, envelope=group?.parentElement;
     if(!group||!envelope||envelope===host||!host.contains(envelope))return null;
     const labels=Array.from(envelope.children).filter(e=>e!==group&&
         e.matches("label,legend,[role=heading],h3,h4")&&visible(e));
     if(labels.length!==1||envelope.children.length!==2)return null;
     const label=txt(labels[0].innerText).toLowerCase();
     const attr=label==="priority"?"data-priority":/^colou?r(?: label)?$/.test(label)?"data-color":"";
     if(!attr)return null;
     if(passive.has(group))return passive.get(group);
     const buttons=Array.from(group.children);
     if(buttons.length<2||buttons.length>8||
        group.querySelectorAll("input,select,textarea,button,[role=button],[role=combobox]").length!==buttons.length)return null;
     const keys=[], picked=[];
     for(const b of buttons){
       const desc=buttonName(b), token=String(b.getAttribute(attr)||"").toLowerCase();
       const selectedTokens=String(b.getAttribute("class")||"").split(/\s+/).filter(s=>/^(?:selected|active|checked|current)$/i.test(s));
       const pressed=b.getAttribute("aria-pressed");
       if(b.tagName!=="BUTTON"||!safe(b)||!visible(b)||!enabled(b)||
          ![null,"true","false"].includes(pressed)||selectedTokens.length>1||keys.includes(token))return null;
       if(attr==="data-priority"){
         if(!/^(low|normal|medium|high|urgent)$/.test(token)||desc.toLowerCase()!==token)return null;
       } else {
         const hex=/^#[0-9a-f]{6}$/.test(token);
         if(!hex&&!/^(?:none|black|white|gray|grey|red|orange|yellow|green|blue|purple|violet|pink|indigo|teal|brown|cyan|lime|navy|emerald|amber|silver)$/.test(token))return null;
         if(desc&&desc.toLowerCase()!==token&&desc.toLowerCase()!=="color "+token&&desc.toLowerCase()!=="colour "+token)return null;
         const declared=/^background(?:-color)?\s*:\s*(#[0-9a-f]{6})\s*;?$/i.exec(String(b.getAttribute("style")||"").trim());
         const visual=hex?token:declared?.[1];
         if(!visual)return null;
         const channels=[1,3,5].map(i=>parseInt(visual.slice(i,i+2),16));
         const displayed=String(getComputedStyle(b).backgroundColor||"").replace(/\s+/g,"");
         if(displayed!=="rgb("+channels.join(",")+")")return null;
       }
       keys.push(token);
       if(pressed==="true"||selectedTokens.length===1)picked.push(token);
     }
     if(picked.length!==1||!key(group))return null;
     const facts=[key(group),attr,keys,picked[0]].join(":");
     passive.set(group,facts);return facts;
   }
   for(const ctl of set){
     if(!safe(ctl)||!visible(ctl))return null;
     if(btn(ctl)&&unoperatedChoice(ctl))continue;
     const n=btn(ctl)?buttonName(ctl):labels(ctl);
     if(!n||risky.test([n,ctl.getAttribute("name"),ctl.getAttribute("autocomplete")].join(" ")))return null;
     if(btn(ctl)){
       const action=saveRE.exec(n);
       if(action&&(!action[1]||action[1].toLowerCase()===args.kind))c.push(ctl);
       else if(/^(?:cancel|close)$/i.test(n))k.push(ctl);
       else if(!enabled(ctl))extras.push(ctl);
       else return null;
     } else if((ctl.tagName==="INPUT"&&ctl.type==="text"||ctl.tagName==="TEXTAREA")&&
       (new RegExp("^(?:name|title|(?:"+kinds+") (?:name|title)|(?:enter|give) (?:a|an) (?:name|title))$","i")).test(n.replace(/(?:\.{3}|\u2026)$/,"").trim()))f.push(ctl);
     else if(ctl.tagName==="TEXTAREA"&&!ctl.required&&ctl.value===""&&
             /^(?:description|details?|notes?)\s*\(optional\)(?:\.{3}|\u2026)?$/i.test(n))extras.push(ctl);
     else if(ctl.tagName==="INPUT"&&["radio","checkbox"].includes(ctl.type)&&ctl.checked===ctl.defaultChecked)extras.push(ctl);
     else if(ctl.tagName==="SELECT"&&!ctl.multiple){
       const opts=Array.from(ctl.options||[]);
       const defaults=opts.map((o,i)=>o.defaultSelected?i:-1).filter(i=>i>=0);
       if(!opts.length||opts.length>20||defaults.length>1||ctl.selectedIndex!==(defaults[0]??0))return null;
       extras.push(ctl);
     }else return null;
   }
   if(f.length!==1||c.length!==1||k.length!==1||extras.length>4||passive.size>2||
     !enabled(f[0])||f[0].readOnly||!hit(f[0])||!enabled(k[0])||!hit(k[0])||enabled(c[0])&&!hit(c[0]))return null;
   const controls=[f[0],c[0],k[0]], i=controls.map(z=>items.indexOf(z)), paths=controls.map(key), boxes=controls.map(rect);
   if(i.some(n=>n<0)||paths.some(n=>!n)||boxes.some(n=>!n))return null;
   return {modalKey:key(host),titleKey:key(h),fieldIndex:i[0],commitIndex:i[1],cancelIndex:i[2],fieldKey:paths[0],commitKey:paths[1],cancelKey:paths[2],
        fieldBox:boxes[0],commitBox:boxes[1],cancelBox:boxes[2],fieldEmpty:f[0].value==="",commitEnabled:enabled(c[0]),
        ignoredChoiceDefaults:Array.from(passive.values()).sort().join("|")};
 }
 const ds=openDialogs();
 if(ds.length>1)return null;
 let witness,result;
 if(ds.length){
   const host=ds[0];
   if(host.matches("[role=alertdialog]"))return null;
   if(!host.contains(target)){
     let has=false;
     for(let p=target;p&&p!==b;p=p.parentElement)
        if(fixed(p)&&p.contains(host)&&(drawn(p)||full(target)&&drawn(target)))has=true;
     if(!has)return null;
   }
   result=qualify(host);
   witness=host.tagName==="DIALOG"&&host.hasAttribute("open")?"native-dialog":"aria-dialog";
 }else{
   const seen=new Map();
   for(let p=target;p&&p!==b;p=p.parentElement){
     if(!fixed(p)||!(drawn(p)||full(target)&&drawn(target)))continue;
     const children=p.querySelectorAll("section,article,div,[role=region],[role=group]");
     if(children.length>160)return null;
     for(const host of children){const candidate=qualify(host);if(candidate)seen.set(host,candidate);}
   }
   const hosts=[...seen.keys()];
   const tips=hosts.filter(h=>!hosts.some(n=>n!==h&&h.contains(n)));
   if(tips.length!==1)return null;
   result=seen.get(tips[0]);witness="fixed-backdrop";
 }
 return result?{...result,witness,stamp,openerKey:args.openerKey,ownerKey:args.ownerKey}:null;
"""
OPENERS_JS="(nodes, args)=>{\n"+_COMMON.replace("BLANK","[]")+_OPEN+"\n}"
OVERLAY_JS="(nodes, args)=>{\n"+_COMMON.replace("BLANK","null")+_OVER+"\n}"
RESOLVE_JS=r"""
(args)=>{
 if(!args||args.stamp!==performance.timeOrigin||typeof args.key!=="string"||
    !/^[0-9]{1,4}(?:\/[0-9]{1,4}){0,13}$/.test(args.key))return null;
 let el=document.body;
 for(const i of args.key.split("/"))el=el?.children[Number(i)];
 if(!el||args.tag&&String(el.tagName).toLowerCase()!==String(args.tag).toLowerCase())return null;
 return el;
}
"""
