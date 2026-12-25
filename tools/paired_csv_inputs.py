"""Read-only paired CSV control binding; select only the fixture's Record key."""
from time import monotonic
import re
from tools.numeric_panel_transport import _locator, Rejected

KEY_NAME = "Record"
FILES = ("reference-study.csv", "comparison-study.csv")
ORIGIN = re.compile(r"https://preview\.invalid/(?!/)[^?#\x00-\x20]{1,500}\Z")

OBSERVE = r"""() => {
 const d=document,b=d.body, txt=v=>String(v||'').replace(/\s+/g,' ').trim();
 if(!b||window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash||
     innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const unsafe='form,nav,footer,dialog,[role=dialog],a[href],[hidden],[inert],[aria-hidden=true],[aria-disabled=true]';
 const risky=/\b(?:send|share|publish|remote|server|cloud|account|password|payment|billing)\b/i;
 const shown=e=>{if(!e||e.closest(unsafe)||e.disabled||!e.getClientRects().length)return null;
   const q=e.getBoundingClientRect(),s=getComputedStyle(e);
   if(q.width<5||q.height<5||s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.6)return null;
   return [q.x,q.y,q.width,q.height];};
 const key=e=>{
   if(/^[a-zA-Z][\w.:-]{0,63}$/.test(e.id||'')&&d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return 'id:'+e.id;
   const p=[];for(let n=e;n&&n!==b&&p.length<9;n=n.parentElement){
     if(!n.parentElement)return null;
     p.unshift(Array.from(n.parentElement.children).indexOf(n));
     if(n.parentElement===b&&p.every(i=>i>=0&&i<1000))return 'dom:'+p.join('/');
   } return null;
 };
 const nname=e=>txt(e.getAttribute('aria-label')||e.innerText);
 const side=s=>{
   s=txt(s).replace(/^(?:load|choose|select|open)\s+(?:the\s+)?/i,'');
   if(/^(?:(?:old|previous|original|reference|baseline|before|source)(?: (?:csv|file|csv file))?|(?:csv|file) (?:1|a))$/i.test(s))return 0;
   if(/^(?:(?:new|current|comparison|updated|revised|after|target)(?: (?:csv|file|csv file))?|(?:csv|file) (?:2|b))$/i.test(s))return 1;
   return -1;
 };
 const files=[...d.querySelectorAll('input[type=file]')], pair=[];
 if(files.length!==2||[...d.querySelectorAll('input[type=password],input[type=email]')].some(shown))return null;
 const csv=['.csv','text/csv','application/csv','text/comma-separated-values'];
 const other=['.tsv','.txt','text/plain','text/tab-separated-values','.xlsx','.xls','.qvd'];
 for(const f of files){
   if(f.form||f.disabled||f.multiple||f.closest(unsafe)||f.hasAttribute('capture')||f.hasAttribute('webkitdirectory')||!key(f))return null;
   const a=txt(f.accept).toLowerCase().split(',').map(txt);
   if(!a.some(x=>csv.includes(x))||a.length>8||!a.every(x=>csv.includes(x)||other.includes(x)))return null;
   const hints=[...f.labels].filter(shown).map(nname).concat(txt(f.getAttribute('aria-label')));
   let owner=f, chosen=null, n=-1;
   for(let i=0;i<5&&owner&&owner!==b;i++,owner=owner.parentElement){
     if(owner!==f&&owner.querySelectorAll('input[type=file]').length!==1)break;
     let names=[...hints,txt(owner.getAttribute('aria-label'))];
     if(owner!==f) names=names.concat([...owner.querySelectorAll('h1,h2,h3,h4,h5,h6,[role=heading]')].filter(shown).map(nname));
     const sides=[...new Set(names.map(side).filter(j=>j>=0))];
     if(sides.length>1||names.some(x=>risky.test(x)))return null;
     if(sides.length===1){if(n>=0&&n!==sides[0])return null; if(shown(owner)&&!chosen){n=sides[0];chosen=owner;}}
   }
   owner=chosen;
   if(n<0||pair[n]||!owner||!key(owner))return null;
   pair[n]={file:key(f),owner:key(owner),box:shown(owner),accept:a.join(','),count:f.files.length,name:f.files[0]?.name||'',size:f.files[0]?.size||0};
 }
 if(!pair[0]||!pair[1]||pair[0].owner===pair[1].owner)return null;
 const looksShown=e=>{const r=e.getBoundingClientRect();
    if(r.width<=5||r.height<=5)return false;
    for(let a=e;a&&a!==d.documentElement;a=a.parentElement){
      const s=getComputedStyle(a);
      if(s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.6)return false;
    }return true;};
 const safeButton=e=>!e.closest(unsafe)&&!e.form&&
    !['formaction','formtarget','href','target','command','commandfor','popovertarget','data-url'].some(a=>e.hasAttribute(a));
 // A disabled Compare button may be hidden before valid inputs. Bind its
 // original identity only; the operator must see that same enabled button later.
 const buttons=[...d.querySelectorAll('button')].filter(e=>safeButton(e)&&(looksShown(e)||e.disabled)&&
    /^(?:compare(?: (?:csv|two) files| files| csvs?| tables?)?|run comparison)$/i.test(nname(e)));
 if(buttons.length!==1||!key(buttons[0]))return null;
 const button=buttons[0], r=button.getBoundingClientRect(), visible=looksShown(button);
 let scope=files[0].parentElement;
 while(scope&&scope!==b&&(!scope.contains(files[1])||!scope.contains(button)))scope=scope.parentElement;
 if(!scope||scope===b||!key(scope))return null;
 if(!pair.every(x=>x.count===1))return {scope:key(scope),files:pair,selection:null,button:{key:key(button),enabled:!button.disabled&&visible,visible,box:[r.x,r.y,r.width,r.height]},stamp:performance.timeOrigin};
 const selects=[];
 for(const e of scope.querySelectorAll('select')){
   if(!shown(e)||e.multiple||e.form||!key(e))continue;
   const labels=[...e.labels].filter(shown).map(nname);
   const m=/^key column\s*\((file [ab12])\)$/i.exec(labels.length===1?labels[0]:txt(e.getAttribute('aria-label')));
   if(!m)continue;
   const i=side(m[1]);if(i<0||selects[i])return null;
   const opts=[...e.options].filter(o=>txt(o.textContent)==='Record'&&!o.disabled&&o.value);
   if(opts.length!==1||[...e.options].filter(o=>o.value===opts[0].value).length!==1)return null;
   selects[i]={key:key(e),box:shown(e),selected:e.value===opts[0].value};
 }
 const groupLabels=[...scope.querySelectorAll('label,legend,[role=heading]')].filter(e=>shown(e)&&!e.control&&/^unique key columns?(?:\(s\))?$/i.test(nname(e)));
 let ticks=null;
 if(groupLabels.length>1)return null;
 if(groupLabels.length===1){
    const l=groupLabels[0], g=l.tagName==='LEGEND'?l.parentElement:l.nextElementSibling;
    if(!g||!shown(g)||!key(g))return null;
    const c=[...g.querySelectorAll('input[type=checkbox]')].filter(e=>shown(e)&&!e.form);
    const named=c.map(e=>({e,x:[...e.labels].filter(shown).map(nname)}));
    const target=named.filter(({x})=>x.length===1&&x[0]==='Record');
    if(target.length!==1||named.some(({e,x})=>x.length!==1||e!==target[0].e&&e.checked)||!key(target[0].e))return null;
    const e=target[0].e;
    ticks={mode:'checkbox',owner:key(g),controls:[{key:key(e),box:shown(e),selected:e.checked}]};
 }
 if(selects.length&&(!selects[0]||!selects[1]||ticks))return null;
 const selection=selects.length?{mode:'select',owner:key(scope),controls:selects}:ticks;
 // An explicit compare-values group may require a distinct non-key column.
 // Its label and the checkbox's own accessible name both have to agree.
 const valueHeads=[...scope.querySelectorAll('label,legend,[role=heading]')].filter(e=>shown(e)&&!e.control&&
       /^(?:value columns? to compare|columns? to compare|compare value columns?)$/i.test(nname(e)));
 let valueChoice=null;
 if(valueHeads.length===1){
   const h=valueHeads[0], group=h.tagName==='LEGEND'?h.parentElement:h.nextElementSibling;
   if(group&&shown(group)&&key(group)&&scope.contains(group)){
     const all=[...group.querySelectorAll('input[type=checkbox]')].filter(e=>shown(e)&&!e.form);
     const names=all.map(e=>[e,[...e.labels].filter(shown).map(nname)]);
     const matched=names.filter(([,x])=>x.length===1&&x[0]==='Value');
     const target=matched.length===1?matched[0][0]:null;
     if(target&&key(target)&&names.every(([e,n])=>n.length===1&&(e===target||!e.checked)))
       valueChoice={owner:key(group),key:key(target),box:shown(target),selected:target.checked};
   }
 }
 return {scope:key(scope),files:pair,selection,valueChoice,button:{key:key(button),enabled:!button.disabled&&visible,visible,box:[r.x,r.y,r.width,r.height]},stamp:performance.timeOrigin};
}"""

def discover(page):
    if not ORIGIN.fullmatch(page.url):
        return None
    return page.evaluate(OBSERVE)

def _identity(state):
    return (state["scope"],state["stamp"],state["button"]["key"],
            tuple((f["file"],f["owner"],f["accept"]) for f in state["files"]))

def select_record_keys(page, binding, *, expected_sizes, checkpoint=None,value_column=None):
    """Prove the common fixture key and its optional, explicit compared field."""
    if value_column not in (None,"Value"):raise Rejected("paired_csv_value_not_owned")
    start=monotonic()
    url=page.url
    initial=discover(page)
    if not initial or not binding or _identity(initial)!=_identity(binding):
        raise Rejected("paired_csv_binding_changed")
    selection=initial["selection"]
    contents=lambda v: [(f["count"],f["name"],f["size"]) for f in v["files"]]
    expected=[(1,n,s) for n,s in zip(FILES,expected_sizes)]
    if len(expected)!=2 or any(type(s) is not int or not 0<s<4096 for _,_,s in expected) or contents(initial)!=expected or not selection:
        raise Rejected("paired_csv_fixture_or_record_controls_unverified")
    keys=lambda v: (v["mode"],v["owner"],tuple(c["key"] for c in v["controls"]))
    def still():
        cur=discover(page)
        if not cur or page.url!=url or _identity(cur)!=_identity(initial) or contents(cur)!=expected or not cur["selection"] or keys(cur["selection"])!=keys(selection):
            raise Rejected("paired_csv_record_binding_changed")
        return cur
    actions=[]
    for i,control in enumerate(selection["controls"]):
        item=still()["selection"]["controls"][i]
        if item["selected"]:
            continue
        loc=_locator(page,control["key"])
        loc.scroll_into_view_if_needed(timeout=1100)
        active=still()["selection"]["controls"][i]
        if active["selected"]:continue
        box=active["box"]
        if (not isinstance(box,list) or len(box)!=4 or min(box)<0 or box[2]<5 or box[3]<5 or
                box[0]+box[2]>1600.5 or box[1]+box[3]>1000.5):
            raise Rejected("paired_csv_key_control_not_visible")
        at=monotonic()
        if selection["mode"]=="select":
            loc.select_option(label=KEY_NAME,timeout=1300)
        else:
            loc.check(timeout=1300)
        if not still()["selection"]["controls"][i]["selected"]:
            raise Rejected("paired_csv_record_key_not_selected")
        actions.append(dict(phase="key",at=at,box=box,label="Select matching column",probe=KEY_NAME))
        if checkpoint is not None:checkpoint()
    final=still()
    value_control=None
    if not final["button"]["enabled"] and value_column=="Value":
        choice=final.get("valueChoice")
        if not isinstance(choice,dict) or choice.get("selected") is not False or len(actions)>=2:
            raise Rejected("paired_csv_value_choice_unverified")
        loc=_locator(page,choice["key"])
        loc.scroll_into_view_if_needed(timeout=1100)
        active=still().get("valueChoice")
        if (not isinstance(active,dict) or active.get("selected") is not False or
                any(active.get(k)!=choice.get(k) for k in ("key","owner"))):
            raise Rejected("paired_csv_value_choice_changed")
        box=active["box"]
        if (not isinstance(box,list) or len(box)!=4 or min(box)<0 or box[2]<5 or box[3]<5 or
                box[0]+box[2]>1600.5 or box[1]+box[3]>1000.5):
            raise Rejected("paired_csv_value_control_not_visible")
        at=monotonic()
        loc.check(timeout=1350)
        final=still()
        picked=final.get("valueChoice")
        if (not isinstance(picked,dict) or picked.get("selected") is not True or
                any(picked.get(k)!=choice.get(k) for k in ("key","owner"))):
            raise Rejected("paired_csv_value_choice_did_not_commit")
        value_control=choice["key"]
        actions.append(dict(phase="value",at=at,box=box,label="Choose the column to compare",probe="Value"))
        if checkpoint is not None:checkpoint()
    if not final["button"]["enabled"] or not all(c["selected"] for c in final["selection"]["controls"]):
        raise Rejected("paired_csv_compare_not_unlocked")
    return {"mode":selection["mode"],"recordKey":KEY_NAME,"selected":True,
            "unlocked":not initial["button"]["enabled"],"elapsedMs":round((monotonic()-start)*1000,1),
            "actions":actions,"controlKeys":[c["key"] for c in final["selection"]["controls"]],
            "valueControl":value_control,"keyBoxes":[c["box"] for c in final["selection"]["controls"]],
            "buttonBox":final["button"]["box"],"binding":final}
