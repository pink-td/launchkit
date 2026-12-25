"""An isolated native note workflow; all payloads are owned synthetic samples."""
from time import monotonic
import hashlib
import io
import json
import math

from tools.numeric_panel_transport import _locator, Rejected
from tools.paired_csv_inputs import ORIGIN

SAMPLES = (("Field study 51", "Compare two sample routes."),
           ("Field study 72", "Record the second route check."))

OP = 'local_note_create'
PROBE = 'note:create'
KIND = 'native-note-collection'
SLOT = 74502
SCOPE = 'native-note-card'

OBSERVE = r"""({samples})=>{
 const d=document,b=d.body;
 if(!b||window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash)return null;
 const norm=s=>String(s||'').replace(/\s+/g,' ').trim();
 const excluded='nav,aside,footer,dialog,[role=dialog],[hidden],[inert],[aria-hidden=true],[aria-live],[role=alert],[role=status],[role=log]';
 const box=e=>{
   if(!e||e.closest(excluded))return null;
   for(let n=e;n;n=n.parentElement){const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.6)return null;}
   const r=e.getBoundingClientRect();
   return r.width>=4&&r.height>=4?[r.x,r.y,r.width,r.height]:null;
 };
 const key=e=>{
   if(/^[a-zA-Z][\w.:-]{0,63}$/.test(e.id||'')&&d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return 'id:'+e.id;
   const p=[];for(let n=e;n&&n!==b&&p.length<9;n=n.parentElement){
     if(!n.parentElement)return null;
     p.unshift(Array.from(n.parentElement.children).indexOf(n));
     if(n.parentElement===b&&p.every(i=>i>=0&&i<1000))return 'dom:'+p.join('/');
   }return null;
 };
 const name=e=>{
   const a=norm(e.getAttribute('aria-label'));
   const attr=norm(e.getAttribute('aria-labelledby'));
   const refs=attr.split(' ').map(i=>d.getElementById(i));
   const external=attr&&refs.every(n=>n&&box(n))?norm(refs.map(n=>n.innerText).join(' ')):'';
   const own=(e.labels?Array.from(e.labels).filter(box).map(l=>norm(l.innerText)):[]).filter(Boolean);
   const choices=[a,external,...own].filter(Boolean).map(s=>s.replace(/:$/,'').toLowerCase());
   return new Set(choices).size>1?'':(choices[0]||'');
 };
 const unsafe=e=>e.closest('a[href],[contenteditable=true]')||e.hasAttribute('formaction')||
    e.hasAttribute('formtarget')||e.hasAttribute('formmethod')||e.hasAttribute('formnovalidate');
 const candidates=[...d.querySelectorAll('input,textarea')].filter(e=>box(e)&&!e.disabled&&!e.readOnly&&!unsafe(e));
 const titles=candidates.filter(e=>e.matches('input[type=text],input:not([type])')&&/^(?:note )?title$/.test(name(e)));
 const bodies=candidates.filter(e=>e.matches('textarea')&&/^(?:note(?: (?:content|body|text))?|content|body)$/.test(name(e)));
 const actions=[...d.querySelectorAll('button')].filter(e=>{
   const label=norm(e.innerText),a=norm(e.getAttribute('aria-label'));
   return box(e)&&!unsafe(e)&&(!a||!label||a.toLowerCase()===label.toLowerCase())&&
     /^(?:add|create|save) (?:a |the )?note$/i.test(a||label);
 });
 let binding=null;
 if(titles.length===1&&bodies.length===1&&actions.length===1){
   const [t]=titles,[c]=bodies,[a]=actions;
   const form=t.form;
   let scope=t.parentElement;
   while(scope&&scope!==b&&(!scope.contains(c)||!scope.contains(a)))scope=scope.parentElement;
   const formOK=(!form&&!c.form&&!a.form)||(form&&form===c.form&&form===a.form&&
    !['action','target','enctype','method'].some(k=>form.hasAttribute(k))&&a.type!=='reset');
   const other=scope&&[...scope.querySelectorAll('input,textarea,[contenteditable=true]')]
     .filter(e=>e!==t&&e!==c&&box(e));
   if(formOK&&scope&&scope!==b&&key(scope)&&box(scope)&&!other.length&&
      !scope.querySelector('input[type=password],input[type=email],input[type=file],iframe,object,embed')&&
      [t,c,a].every(e=>key(e)&&box(e))){
     const prop=e=>({id:key(e),box:box(e),value:e.value,valid:e.validity.valid});
     binding={scope:key(scope),title:prop(t),body:prop(c),
       action:{id:key(a),box:box(a),enabled:!a.disabled&&a.getAttribute('aria-disabled')!=='true'}};
   }
 }
 const glyph=e=>{
   if(!box(e))return null;
   const r=d.createRange();r.selectNodeContents(e);const a=r.getBoundingClientRect();
   return a.width>=4&&a.height>=4?[a.x,a.y,a.width,a.height]:null;
 };
 const witness=(h,p,n)=>{
   const title=norm(h.innerText),body=norm(p.innerText);
   const titleBox=glyph(h),bodyBox=glyph(p);
   const group=key(n.parentElement);
   if(!group||!title||!body||title.length>180||body.length>800||!titleBox||!bodyBox)return null;
   return {id:key(n),group,title,body,box:box(n),titleBox,bodyBox};
 };
 const inventory=[];
 for(const h of d.querySelectorAll('h2,h3,h4,h5,h6')){
   if(!box(h)||h.closest('a,button,form,[contenteditable=true]'))continue;
   for(let n=h.parentElement,i=0;n&&n!==b&&i<4;n=n.parentElement,i++){
     if(n.matches('main,form,section[role=main]')||n.querySelector('input,textarea,[contenteditable=true],iframe')||
       n.querySelectorAll('h2,h3,h4,h5,h6').length!==1)break;
     const p=[...n.querySelectorAll('p')].filter(e=>box(e)&&!e.closest('a,button'));
     if(p.length>1)break;
     if(p.length===1){
       const card=witness(h,p[0],n);
       if(card)inventory.push([card.group,card.title,card.body]);
       break;
     }
   }
 }
 if(inventory.length>64)return null;
 // An empty collection can have zero height. Its containing element must
 // already exist before the click, not be a new result or document.
 const collections=[...d.querySelectorAll('main,section,div,article,ul,ol,[role=list]')];
 if(collections.length>700)return null;
 const groups=collections.filter(e=>!e.closest(excluded+' ,[contenteditable=true]')).map(key).filter(Boolean);
 const results=samples.map(([title,body])=>{
   const ts=[...d.querySelectorAll('h2,h3,h4,h5,h6')].filter(e=>box(e)&&norm(e.innerText)===title&&!e.closest('button,a,form,[contenteditable=true]'));
   if(ts.length!==1)return {seen:ts.length,card:null};
   const h=ts[0];
   let n=h.parentElement;
   for(let i=0;n&&n!==b&&i<4;i++,n=n.parentElement){
     if(n.matches('main,form,section[role=main]')||n.querySelector('input,textarea,[contenteditable=true],iframe')||
        n.querySelectorAll('h2,h3,h4,h5,h6').length!==1)break;
     const ps=[...n.querySelectorAll('p')].filter(e=>box(e)&&norm(e.innerText)===body&&!e.closest('a,button'));
     if(ps.length===1&&key(n))return {seen:1,card:witness(h,ps[0],n)};
     if(ps.length>1)break;
   }
   return {seen:1,card:null};
 });
 return {binding,results,inventory,groups,stamp:performance.timeOrigin};
}"""


def inspect_notes(page):
    if not ORIGIN.fullmatch(page.url):
        return None
    return page.evaluate(OBSERVE, {"samples": SAMPLES})


def _need(page):
    now = inspect_notes(page)
    if not now:
        raise Rejected("notes_outside_offline_preview")
    return now


def _result(now, index):
    return now["results"][index]["card"]


def _identity(b):
    return None if not b else (b["scope"], *(b[k]["id"] for k in ("title","body","action")))


def _reject_visible(now, index):
    if now["results"][index]["seen"]:
        raise Rejected("notes_result_present_before_save")


def _guarded(page, callback, *, expected_reload=False):
    initial_url = page.url
    stamp = page.evaluate("() => performance.timeOrigin")
    events = []
    def nav(frame):
        if frame == page.main_frame:
            events.append(("navigation", frame.url))
    def req(request):
        if (not request.url.startswith("https://preview.invalid/") or request.method != "GET" or
            request.resource_type in ("fetch","xhr","websocket","eventsource") or
            request.resource_type == "document" and not (expected_reload and request.url == initial_url)):
            events.append(("request", "outside_preview_or_write"))
    def dialog(d):
        events.append(("dialog", "unexpected"))
        d.dismiss()
    def popup(p):
        events.append(("popup", "unexpected"))
        p.close()
    def download(dl):
        events.append(("download", "unexpected"))
        dl.cancel()
    handlers = {"framenavigated":nav,"request":req,"dialog":dialog,"popup":popup,"download":download}
    for event, handler in handlers.items():
        page.on(event, handler)
    try:
        outcome = callback()
        allowed = [("navigation", initial_url)] if expected_reload else []
        if events != allowed or page.url != initial_url or (page.evaluate("() => performance.timeOrigin") == stamp) == expected_reload:
            raise Rejected("notes_unexpected_navigation_or_side_effect")
        return outcome
    finally:
        for event, handler in handlers.items():
            page.remove_listener(event, handler)


def candidate_rows(page):
    now = inspect_notes(page)
    b = now and now["binding"]
    if not b or b["title"]["value"] or b["body"]["value"] or any(r["seen"] for r in now["results"]):
        return []
    from collections import Counter
    if any(v != 1 for v in Counter(map(tuple,now["inventory"])).values()):
        return []
    return [dict(i=SLOT,tag=KIND,type=KIND,id=b["action"]["id"],noteCollectionKey=b["scope"],
                 box=b["action"]["box"],label="Add note",hint="",form=False)]


def _inventory(now):
    return sorted(map(tuple,now["inventory"]))


def _in_collection(records,group):
    return sorted((t,b) for g,t,b in records if g==group)


def _check_delta(now,old,*,control,index,groups=(),group=None):
    from collections import Counter
    if any(r["seen"] for j,r in enumerate(now["results"]) if j!=index):
        return False
    if control:
        return now["results"][index]["seen"]==0 and Counter(_inventory(now))==Counter(map(tuple,old))
    card=_result(now,index)
    if not card or card["group"] not in groups or group is not None and group!=card["group"]:
        return False
    group=card["group"]
    expected=Counter(_in_collection(old,group))
    # Compare just the collection that actually owns the new visible card.
    # A section heading's "No notes yet" paragraph is not a pre-existing card
    # in that collection, even if the page replaces it on the first save.
    if any(v!=1 for v in expected.values()):
        return False
    expected[SAMPLES[index]]+=1
    return Counter(_in_collection(_inventory(now),group))==expected


def perform_one(page,row,*,control,checkpoint=None):
    """One genuine commit or matched hover. Never reloads or reads browser storage."""
    from playwright.sync_api import Error
    before=_need(page)
    choices=candidate_rows(page)
    if (len(choices)!=1 or not isinstance(row,dict) or type(control) is not bool or
        any(row.get(k)!=choices[0][k] for k in ("i","id","tag","type","noteCollectionKey"))):
        raise Rejected("notes_binding_missing_or_changed")
    original=_identity(before["binding"])
    url=page.url
    inventory=_inventory(before);groups=before["groups"]
    index=0
    title,body=SAMPLES[index]

    def same(*,ready=False):
        now=_need(page)
        if (page.url!=url or now["stamp"]!=before["stamp"] or _identity(now["binding"])!=original or
            not _check_delta(now,inventory,control=True,index=index)):
            raise Rejected("notes_original_editor_or_records_changed")
        if ready:
            b=now["binding"]
            if (not b["action"]["enabled"] or not b["title"]["valid"] or not b["body"]["valid"] or
                b["title"]["value"]!=title or b["body"]["value"]!=body):
                raise Rejected("notes_inputs_not_committable")
        return now

    def stage():
        setup=[]
        for field,value in (("title",title),("body",body)):
            f=same()["binding"][field]
            target=_locator(page,f["id"])
            target.scroll_into_view_if_needed(timeout=1200)
            box=same()["binding"][field]["box"]
            at=monotonic()
            target.fill(value,timeout=1400)
            same()
            setup.append(dict(phase=field,op="fill",at=at,box=box,label="Enter note "+field,probe=value))
            if checkpoint is not None:checkpoint()
        page.wait_for_timeout(180)
        button=_locator(page,same(ready=True)["binding"]["action"]["id"])
        button.scroll_into_view_if_needed(timeout=1200)
        box=same(ready=True)["binding"]["action"]["box"]
        at=monotonic()
        (button.hover if control else button.click)(timeout=1500)
        current=None
        for _ in range(5):
            page.wait_for_timeout(80)
            current=_need(page)
            if (page.url!=url or current["stamp"]!=before["stamp"] or
                _identity(current["binding"])!=original):
                raise Rejected("notes_original_editor_or_records_changed")
            if control:
                if not _check_delta(current,inventory,control=True,index=index):
                    raise Rejected("notes_hover_or_automatic_save_changed_records")
            elif _check_delta(current,inventory,control=False,index=index,groups=groups):
                break
        if not _check_delta(current,inventory,control=control,index=index,groups=groups):
            raise Rejected("notes_new_card_or_prior_record_missing")
        card=_result(current,index)
        return dict(control=control,probe=PROBE,url=url,stamp=before["stamp"],fields=list(original),
                    group=card and card["group"],groups=groups,
                    owner=original[0],sample=index,inventory=[list(x) for x in inventory],
                    card=_result(current,index),at=at,box=box,setup=setup,
                    steps=setup+[dict(phase="add",op="hover" if control else "click",at=at,box=box,
                                      label="Add note",probe="")])

    try:
        return _guarded(page,stage)
    except Error as e:
        raise Rejected("notes_native_action_failed") from e


def retained(page,receipt):
    """Only the caller-installed same-entry reopen can mint a retention witness."""
    reopen=getattr(page,"_studio_check_retained_state",None)
    if not isinstance(receipt,dict) or not callable(reopen) or page.url!=receipt.get("url"):
        return None
    z=inspect_notes(page)
    index=receipt.get("sample")
    if (not z or index!=0 or type(receipt.get("control")) is not bool or z["stamp"]!=receipt.get("stamp") or
        list(_identity(z["binding"]) or ())!=receipt.get("fields") or
        not _check_delta(z,receipt["inventory"],control=receipt["control"],index=index,
                         groups=receipt["groups"],group=receipt["group"])):
        return None
    try:
        def observe_reopened():
            reopen()
            return _need(page)
        opened=_guarded(page,observe_reopened,expected_reload=True)
    except Rejected:
        return None
    if (opened["stamp"]==receipt["stamp"] or list(_identity(opened["binding"]) or ())!=receipt["fields"] or
        opened["binding"]["title"]["value"] or opened["binding"]["body"]["value"] or
        not _check_delta(opened,receipt["inventory"],control=receipt["control"],index=index,
                         groups=receipt["groups"],group=receipt["group"])):
        return None
    group=receipt["group"]
    pool=_inventory(opened)
    return dict(stamp=opened["stamp"],previous=receipt["stamp"],owner=receipt["owner"],sameEntry=True,
                url=receipt["url"],fields=receipt["fields"],sample=index,group=group,
                inventory=[list(x) for x in (_in_collection(pool,group) if group else pool)],card=_result(opened,index))


def stable_after_reopen(page,result):
    if not isinstance(result,dict) or result.get("sample")!=0 or page.url!=result.get("url"):
        return False
    z=inspect_notes(page)
    group=result.get("group")
    pool=_inventory(z) if z else []
    return bool(z and z["stamp"]==result.get("stamp") and list(_identity(z["binding"]) or ())==result.get("fields") and
                result.get("inventory")==[list(x) for x in (_in_collection(pool,group) if group else pool)] and
                _result(z,0)==result.get("card") and z["binding"]["title"]["value"]==z["binding"]["body"]["value"]=="")


def shows(run,index,proof):
    receipt=run.get("noteCollectionReceipt")
    saved=run.get("noteCollectionRetained")
    return (index!=0 and isinstance(receipt,dict) and isinstance(saved,dict) and
            proof.get("kind")==KIND and proof.get("scope")==SCOPE and proof.get("key")==saved.get("owner")==receipt.get("owner") and
            receipt.get("control") is False and _card(saved.get("card")) and
            saved.get("group")==proof.get("collectionKey")==receipt.get("group")==saved["card"].get("group") and
            saved.get("stamp")!=saved.get("previous")==receipt.get("stamp") and saved.get("sameEntry") is True)


def _box(q):
    return isinstance(q,(list,tuple)) and len(q)==4 and all(type(x) in (int,float) and math.isfinite(x) for x in q) and q[2]>=4 and q[3]>=4


def _card(card):
    return (isinstance(card,dict) and (card.get("title"),card.get("body"))==SAMPLES[0] and
            all(_box(card.get(k)) for k in ("titleBox","bodyBox","box")))


def _roi(q):
    x,y,w,h=q
    return [(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]


def _patch(q,negative,positives):
    from PIL import Image,ImageChops
    x,y,w,h=q
    left,top,right,bottom=round(x),round(y),round(x+w),round(y+h)
    if not (0<=left<right<=1600 and 0<=top<bottom<=1000):return 0
    def pic(f):
        data=f[1] if isinstance(f,(tuple,list)) and len(f)>1 else f
        if not isinstance(data,bytes) or len(data)>3500000:raise ValueError("invalid evidence image")
        with Image.open(io.BytesIO(data)) as im:
            if im.size!=(1600,1000):raise ValueError("invalid evidence viewport")
            return im.convert("RGB").crop((left,top,right,bottom))
    def diff(a,b):return sum(max(z)>38 for z in ImageChops.difference(a,b).getdata())
    clean=pic(negative["frames"][-1])
    pairs=[(pic(n["frames"][0]),pic(n["frames"][-1])) for n in positives]
    pixels=min(min(diff(a,b),diff(clean,b)) for a,b in pairs)
    if pixels<max(12,.022*w*h) or diff(pairs[0][1],pairs[1][1])>max(8,.07*w*h):return 0
    return pixels


def verify(negative,first,replay,plan):
    """Three independent operation/reopen document pairs, two exact visible glyph patches."""
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    step=plan[0];row=step.get("row")
    if (step.get("op")!=OP or step.get("value")!=PROBE or not isinstance(row,dict) or
        row.get("i")!=SLOT or row.get("tag")!=KIND or not isinstance(row.get("noteCollectionKey"),str)):
        return None,0
    owner=row["noteCollectionKey"]
    stamps=set(); baseline=None; cards=[]; group=None
    try:
        for i,run in enumerate((negative,first,replay)):
            a,b=run["noteCollectionReceipt"],run["noteCollectionRetained"]
            if (a.get("control") is not (i==0) or a.get("probe")!=PROBE or a.get("owner")!=owner or
                b.get("owner")!=owner or b.get("sameEntry") is not True or a.get("stamp")!=b.get("previous") or
                len(a.get("setup",[]))!=2 or [s.get("probe") for s in a["setup"]]!=list(SAMPLES[0])):
                return None,0
            for stamp in (a["stamp"],b["stamp"]):
                if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or stamp in stamps:return None,0
                stamps.add(stamp)
            if baseline is None:baseline=a["inventory"]
            if baseline!=a["inventory"]:return None,0
            if i==0:
                if a.get("group") is not None or b.get("group") is not None or a.get("card") is not None or b.get("card") is not None or b["inventory"]!=baseline:
                    return None,0
            else:
                if group is None:group=a.get("group")
                if not _card(a.get("card")) or not _card(b.get("card")) or not isinstance(group,str):
                    return None,0
                if (a["group"]!=group or group not in a["groups"] or not b["group"]==a["card"]["group"]==b["card"]["group"]==group or
                    sorted(map(tuple,b["inventory"]))!=sorted(_in_collection(baseline,group)+[SAMPLES[0]])):
                    return None,0
                cards.append(b["card"])
        witnesses=[]
        for role,field in (("note-title","titleBox"),("note-body","bodyBox")):
            q=cards[0][field]
            if any(abs(x-y)>4 for x,y in zip(q,cards[1][field])):return None,0
            n=_patch(q,negative,(first,replay))
            if not n:return None,0
            witnesses.append(dict(role=role,roi=_roi(q),pixels=n))
    except (ImportError,OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):
        return None,0
    pixels=min(x["pixels"] for x in witnesses)
    title,body=SAMPLES[0]
    def digest(*items):
        return hashlib.sha256(json.dumps(items,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
    roi=witnesses[1]["roi"]
    previous=_in_collection(baseline,group)
    surface=dict(kind=KIND,scope=SCOPE,key=owner,collectionKey=group,title=title,value=body,
                 beforeSig=digest(owner,group,previous),afterSig=digest(owner,group,previous,title,body),
                 independentReplays=2,separateReopenWitnesses=2,negativeNoCommit=True,
                 persistedAfterIndependentReopens=True,priorCardsPreserved=True,literalText=True,witnesses=witnesses,resultROI=roi)
    return dict(matched=[body],visibleResult=body,region=roi,resultROI=roi,pixels=pixels,
                resultIsLiteralText=True,surface=surface),pixels
