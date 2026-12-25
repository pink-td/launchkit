"""Continue a proved, built-in CSV import through a native row filter."""
from time import monotonic
import re
from backend.cinema.surface_proof import state_at
from tools import dataset_proof as D,local_samples

KEY="sample:csv"
SCOPE="studio-builtin-csv-native-filter/1"
LABEL=re.compile(r"^(?:search|filter) (?:the )?(?:csv|table|data|rows|records)(?: rows| records)?[ .:]*$",re.I)


def choice(rows):
    """Choose an exact, unique trusted visible row label, not a page-supplied value."""
    if not isinstance(rows,(list,tuple)) or len(rows)!=4:return None
    for row in rows:
        if not row or not re.fullmatch(r"[A-Za-z][A-Za-z0-9 ]{2,27}",str(row[0])):continue
        q=row[0].casefold()
        if sum(any(q in v.casefold() for v in r) for r in rows)==1:return row[0]
    return None


def seed_data(seed):
    if not isinstance(seed,dict):return None
    p=local_samples.dataset(KEY);s=seed.get("surface")
    if (seed.get("syntheticInput")!=p["identity"] or not isinstance(s,dict) or
        s.get("kind")!="list" or s.get("scope")!="in_session" or
        s.get("evidence")!="known_synthetic_rows_with_native_cell_pixels" or
        not re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}",str(s.get("key",""))) or s.get("id")!=s["key"] or
        s.get("before")!={"matchingRows":0} or s.get("after")!={"matchingRows":4} or
        not re.fullmatch(r"[a-f0-9]{64}",str(s.get("afterSig","")))):
        return None
    return s,p["rows"][0],p["rows"][1:]



_OWNED_CELLS=r"""(grid,words) => {
 const normalize=s=>String(s??'').trim().replace(/\s+/g,' ');
 const nums=(q)=>Array.isArray(q)&&q.length===4&&q.every(Number.isFinite);
 const tab='table,[role=grid],[role=table]',cell='td,th,[role=cell],[role=gridcell],[role=rowheader],[role=columnheader]';
 if(!grid.isConnected||grid.getRootNode()!==document||!Array.isArray(words)||words.length>500)return [];
 return words.flatMap((r,i)=>{
   if(!Array.isArray(r)||r.length!==2||!nums(r[1])||!normalize(r[0]))return [];
   const [x,y,w,h]=r[1],leaf=document.elementFromPoint(x+w*.5,y+h*.5);
   const e=leaf?.closest(cell);
   // Do not discard numeric values or presume a sticky gutter is a row header.
   // Prove the text actually belongs to a cell in the exact original table.
   if(!e||leaf.closest(tab)!==grid||e.closest(tab)!==grid||!e.closest('tr,[role=row]')||
      e.closest('[hidden],[inert],[aria-hidden=true]')||normalize(e.innerText)!==normalize(r[0]))return [];
   const q=e.getBoundingClientRect();
   return x>=q.left-1&&y>=q.top-1&&x+w<=q.right+1&&y+h<=q.bottom+1?[i]:[];
 });
}"""


_GRID=r"""(e) => {
 if(!e.isConnected||e.getRootNode()!==document||e.closest('[hidden],[inert],[aria-hidden=true],[contenteditable=true]'))return null;
 const rect=x=>{const r=x.getBoundingClientRect();return [r.x,r.y,r.width,r.height]};
 const visible=(x,hit=true)=>{const [a,b,w,h]=rect(x),s=getComputedStyle(x);
  return a>=0&&b>=0&&a+w<=innerWidth+.2&&b+h<=innerHeight+.2&&w>=5&&h>=5&&
   s.visibility==='visible'&&s.display!=='none'&&+s.opacity>.5&&
   (!hit||[.25,.50,.75].some(f=>x.contains(document.elementFromPoint(a+w*f,b+h*.5))))};
 if(!visible(e,false))return null;
 const rows=[...e.querySelectorAll('tbody > tr,[role=row]')].filter(x=>!x.closest('thead')&&
  x.closest('table,[role=grid]')===e&&!x.querySelector('input,textarea,[contenteditable],[role=columnheader]')&&visible(x));
 if(!rows.length||rows.length>4)return null;
 const data=rows.map(r=>({text:r.innerText.trim().replace(/\s+/g,' '),box:rect(r),state:''}));
 if(data.some(d=>!d.text))return null;
 return {box:rect(e),rows:data};
}"""


def _same_box(a,b):
    return D._rect(a) and D._rect(b) and max(abs(x-y) for x,y in zip(a,b))<=1


def _table_owned_words(grid,visible):
    if not isinstance(visible,list) or len(visible)>500:return []
    ids=grid.evaluate(_OWNED_CELLS,visible)
    if (not isinstance(ids,list) or len(ids)>len(visible) or
        any(type(i) is not int or not 0<=i<len(visible) for i in ids) or ids!=sorted(set(ids))):
        return []
    return [visible[i] for i in ids]


def plan_row(seed,surfaces,visible,controls):
    bound=seed_data(seed)
    if not bound:return None
    surf,headers,rows=bound
    q=choice(rows)
    snapshots=D._filter_surfaces(dict(surfaces=[surfaces]*3,visible=[visible]*3))
    if not q or not snapshots or state_at(surfaces,surf)!=surf["afterSig"]:return None
    present=D._table_cells(snapshots[0],surf["key"],headers,rows)
    if not present or tuple(present)!=tuple(range(4)):return None
    opts=[{"row":r,"op":"fill","value":q} for r in controls
          if LABEL.fullmatch(str(r.get("label",""))) and not r.get("form") and not r.get("value")]
    opts=[p for p in opts if D._filter_query([p],rows)]
    return opts[0] if len(opts)==1 else None


def perform(page,seed,*,control,checkpoint=None):
    """Call after the real seed import, once per cold guarded context."""
    from tools import offline_trial as gate
    bound=seed_data(seed)
    if not bound:return None
    key=bound[0]["key"]
    originals=[s for s in gate.surface_samples(page) if s.get("id")==key and s.get("kind")=="list"]
    if len(originals)!=1:return None
    handles=page.locator("table,[role=grid]").element_handles()
    if not 0<len(handles)<=20:return None
    candidates=[]
    for el in handles:
        snap=el.evaluate(_GRID)
        if snap and _same_box(snap["box"],originals[0]["box"]) and [x["text"] for x in snap["rows"]]==[x["text"] for x in originals[0]["rows"]]:
            candidates.append(el)
    if len(candidates)!=1:return None
    grid=candidates[0]
    def observe():
        surfaces,visible=gate.surface_samples(page),gate.observed(page)
        # Native table helpers may omit a now-small, one-row table. Do not
        # re-select a different grid; read the exact previously bound element.
        if not any(s.get("id")==key for s in surfaces):
            snap=grid.evaluate(_GRID)
            if snap:
                surfaces=[*surfaces,dict(snap,id=key,kind="list",truncated=False)]
        return surfaces,_table_owned_words(grid,visible)
    initial=observe();p=plan_row(seed,*initial,gate.available_controls(page))
    if not p:return None
    field=gate.actual_locator(page,p["row"])
    if field is None:return None
    locator=field.element_handle(timeout=1400)
    native="e=>e instanceof HTMLInputElement&&['text','search'].includes(e.type)&&e.getRootNode()===document&&!e.form&&!e.closest('form')&&!e.readOnly&&!e.disabled&&!e.value"
    if locator is None or not locator.evaluate(native):return None
    doc=page.evaluate_handle("document");url=page.url;errors=[]
    hooks=tuple((name,lambda _,tag=name:errors.append(tag)) for name in
                ("request","download","popup","dialog"))
    hooks+=(("framenavigated",lambda f:errors.append("navigation") if f==page.main_frame else None),)
    for event,cb in hooks:page.on(event,cb)
    def same():return not errors and page.url==url and doc.evaluate("d=>d===document")
    def shot():return monotonic(),page.screenshot(type="jpeg",quality=94,caret="hide",timeout=2300)
    try:
        if not url.startswith("https://preview.invalid/") or not same():return None
        baseline=shot();at=monotonic()
        if control:locator.hover(timeout=1400)
        else:locator.fill(p["value"],timeout=1400)
        if checkpoint:checkpoint()
        page.wait_for_timeout(285);early=observe();frame=shot()
        page.wait_for_timeout(225);final=observe();result=shot()
        if not same() or not grid.evaluate("e=>e.isConnected&&e.getRootNode()===document") or locator.evaluate("e=>e.isConnected&&e.value")!=("" if control else p["value"]):
            return None
        return dict(surfaces=[initial[0],early[0],final[0]],visible=[initial[1],early[1],final[1]],
                    surfaceFrames=[baseline,frame,result],plan=p,actionAt=at,
                    originalDocument=page.evaluate("performance.timeOrigin"),control=control,noSideEffects=True)
    finally:
        for event,cb in hooks:page.remove_listener(event,cb)
        doc.dispose()


def verify(control,one,two,seed):
    bound=seed_data(seed);runs=(control,one,two)
    if not bound or not all(isinstance(r,dict) for r in runs):return None,0
    surface,_,rows=bound
    plans=[r.get("plan") for r in runs]
    doc=[r.get("originalDocument") for r in runs]
    if None in doc or len(set(doc))!=3 or not all(isinstance(p,dict) and p.get("value")==choice(rows) for p in plans):
        return None,0
    if any(r.get("control") is not (i==0) or r.get("noSideEffects") is not True or
           not r.get("surfaces") or state_at(r["surfaces"][0],surface)!=surface["afterSig"] for i,r in enumerate(runs)):
        return None,0
    props=("id","type","tag","label")
    if any(not isinstance(p.get("row"),dict) for p in plans) or any(
        tuple(p["row"].get(k) for k in props)!=tuple(plans[0]["row"].get(k) for k in props) for p in plans):
        return None,0
    result,pixels=D.verify_filter(control,one,two,[plans[1]])
    if not result or result["surface"]["key"]!=surface["key"]:return None,pixels
    result["previousSeed"]=dict(knownInputSha256=seed["syntheticInput"]["sha256"],
                                surfaceKey=surface["key"],afterSig=surface["afterSig"],
                                querySource="explicit_unique_visible_cell_from_synthetic_seed")
    result["filterContinuationScope"]=SCOPE
    return result,pixels
