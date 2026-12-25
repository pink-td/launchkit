"""Read-only proof for an author rebuilding a native CSV table inside one owner.

The import opener and the resulting editing area are two independently bound
surfaces. Same-owner guarantees apply to the filter, not to the start screen.
"""
from time import monotonic
import hashlib
import json
import re
from tools import dataset_proof as D,local_samples as L

KEY="sample:csv"
_OPEN=re.compile(r"^open (?:a |the |local )?csv file$",re.I)
_SEARCH=re.compile(r"^(?:search|filter)(?:\s*/\s*(?:search|filter)| (?:rows|table|csv))?[ .:\u2026]*$",re.I)
_READ=r"""(table) => {
 if(!(table instanceof HTMLTableElement)||!table.isConnected||table.getRootNode()!==document)return null;
 const box=r=>[r.x,r.y,r.width,r.height];
 const words=(e,head=false)=>{
  let clean='';
  const w=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
  for(let n;(n=w.nextNode());){
   if(head&&n.parentElement!==e)continue;
   const t=n.textContent.trim();if(!t)continue;
   if(clean)return null;
   const rr=document.createRange();rr.selectNodeContents(n);const b=rr.getBoundingClientRect();
   const style=getComputedStyle(n.parentElement);
   if(b.x<0||b.y<0||b.right>innerWidth||b.bottom>innerHeight||b.width<5||b.height<7||
      style.visibility!=='visible'||!e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)))return null;
   clean={t,b:box(b)};
  }
  return clean||null;
 };
 const header=[...table.querySelectorAll('thead > tr')];
 const rows=[...table.querySelectorAll('tbody > tr')];
 if(header.length!==1||!rows.length||rows.length>4)return null;
 const own=(q,tag,head=false)=>[...q.children].every(x=>x.localName===tag&&x.colSpan===1&&x.rowSpan===1)
 ?[...q.children].map(v=>words(v,head)):null;
 const top=own(header[0],'th',true), body=rows.map(v=>own(v,'td'));
 if(!top||!body.every(r=>r&&r.every(Boolean))||!top.every(Boolean))return null;
 return {columns:top.map(v=>v.t),rows:body.map(r=>r.map(v=>v.t)),
         cells:body.map(r=>r.map(v=>v.b)), cellBounds:rows.map(r=>[...r.children].map(v=>box(v.getBoundingClientRect())))};
}"""


def exact(record,wanted):
    """Require all four original fields, including the native ordinal column."""
    if not isinstance(record,dict):return False
    base=L.dataset(KEY)["rows"]
    return (record.get("columns")==["#",*base[0]] and record.get("rows")==
            [[str(i+1),*base[1+j]] for i,j in enumerate(wanted)] and
            isinstance(record.get("cells"),list) and len(record["cells"])==len(wanted) and
            all(isinstance(row,list) and len(row)==4 and all(D._rect(b) for b in row) for row in record["cells"]))


IMPORT_SCOPE="native-csv-chooser-to-original-editor/1"
_START_PROMPT=re.compile(r"^drop (?:a |your )?(?:local )?csv file(?: here)?\.?$",re.I)
_OPENER=r"""(e,main) => {
 if(!e.isConnected||!main.contains(e)||e.getRootNode()!==document||e.closest('form,[inert],[hidden]')||
   !(e instanceof HTMLButtonElement||e.getAttribute('role')==='button'&&e.tabIndex===0)||
   e.disabled||e.getAttribute('aria-disabled')==='true'||e.querySelector('input,form,a[href]'))return null;
 const b=x=>{const r=x.getBoundingClientRect();return [r.x,r.y,r.width,r.height]};
 const norm=s=>(s||'').trim().replace(/\s+/g,' ');
 const visible=(el,q)=>{
  const [x,y,w,h]=q;
  return x>=0&&y>=0&&x+w<=innerWidth+.2&&y+h<=innerHeight+.2&&w>=5&&h>=8&&
   getComputedStyle(el).visibility==='visible'&&el.contains(document.elementFromPoint(x+w/2,y+h/2));
 };
 const facts=[];
 for(const el of [...e.querySelectorAll('strong,b,p,span')].slice(0,20)){
   if(el.childElementCount)continue;
   const t=norm(el.innerText);
   if(!/^drop /i.test(t))continue;
   const r=document.createRange();r.selectNodeContents(el);
   const q=b(r);
   if(visible(el,q))facts.push({text:t,box:q});
 }
 const box=b(e);
 return visible(e,box)?{label:norm(e.getAttribute('aria-label')||e.innerText),box,prompts:facts,
                         role:e instanceof HTMLButtonElement?'button':e.getAttribute('role')}:null;
}"""


def _digest(value):
    return hashlib.sha256(json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")).hexdigest()


def start_signature(baseline):
    if not isinstance(baseline,dict) or baseline.get("scope")!=IMPORT_SCOPE:return None
    if (baseline.get("regionRole")!="main" or type(baseline.get("startTableCount")) is not int or baseline["startTableCount"]!=0 or
        baseline.get("nativeCsvInput") is not True or baseline.get("openerRole")!="button" or
        not _OPEN.fullmatch(str(baseline.get("visibleOpener",""))) or
        not _START_PROMPT.fullmatch(str(baseline.get("visibleAuthorPrompt",""))) or
        not D._rect(baseline.get("promptBox")) or not D._rect(baseline.get("buttonBox"))):
        return None
    return _digest([IMPORT_SCOPE,"start",baseline["regionRole"],baseline["openerRole"],
                   baseline["visibleOpener"].casefold(),baseline["visibleAuthorPrompt"].casefold(),0,L.dataset(KEY)["identity"]["sha256"]])


def editor_signature(grid):
    return (_digest([IMPORT_SCOPE,"edit",grid["columns"],grid["rows"],L.dataset(KEY)["identity"]["sha256"]])
            if exact(grid,range(4)) else None)


def _chooser_binding(page,requested=None):
    start=page.locator("main,[role=main]")
    if start.count()!=1 or not start.is_visible() or page.locator("table,[role=grid],[role=table]").count():
        return None
    main=start.element_handle(timeout=1200)
    file=start.locator("input[type=file]")
    if file.count()!=1 or page.locator("input[type=file]").count()!=1:return None
    field=file.element_handle(timeout=1200)
    if not field.evaluate("""e=>e instanceof HTMLInputElement&&!e.form&&!e.closest('form')&&!e.multiple&&!e.disabled&&
        !e.files.length&&e.accept.split(',').map(x=>x.trim().toLowerCase()).includes('.csv')"""):return None
    from tools import offline_trial as G
    choices=[x for x in G.available_controls(page) if x.get("samplePicker") and KEY in x.get("sampleKeys",[])
             and _OPEN.fullmatch(x.get("label",""))]
    if len(choices)!=1:return None
    r=choices[0]
    if requested is not None and (not isinstance(requested,dict) or any(
            requested.get(k)!=r.get(k) for k in ("i","id","type","tag","label"))):return None
    button=L.picker_locator(page,r)
    facts=button.evaluate(_OPENER,main)
    if not facts or facts["label"]!=r["label"] or len(facts["prompts"])!=1:return None
    prompt=facts["prompts"][0]
    baseline=dict(scope=IMPORT_SCOPE,regionRole="main",startTableCount=0,nativeCsvInput=True,
                  openerRole=facts["role"],visibleOpener=facts["label"],visibleAuthorPrompt=prompt["text"],
                  promptBox=prompt["box"],buttonBox=facts["box"])
    if not start_signature(baseline):return None
    return r,main,field,button,baseline


def can_bind_import(page,row):
    """Read-only eligibility test; never clicks or opens the input."""
    from playwright.sync_api import Error
    handles=[]
    try:
        found=_chooser_binding(page,row)
        if not found:return False
        _,main,field,button,_=found
        handles.extend((main,field,button))
        regions=page.locator("section,[role=region]").element_handles()
        handles.extend(regions)
        return bool(1<=len(regions)<=12 and any(not x.is_visible() and
                  not x.evaluate("(e,m)=>e===m||e.contains(m)||m.contains(e)",main) for x in regions))
    except (L.Rejected,Error,TypeError,ValueError):
        return False
    finally:
        for h in handles:h.dispose()


def _open_and_set(page,button,field,same):
    at=monotonic()
    with page.expect_file_chooser(timeout=1500) as event:button.click(timeout=1400)
    chooser=event.value
    if (chooser.page!=page or chooser.is_multiple() or not chooser.element.evaluate("(e,x)=>e===x",field)
            or not same()):return None
    data=L.dataset(KEY); chosen=monotonic()
    chooser.set_files({k:data[k] for k in ("name","mimeType","buffer")})
    return at,chosen


def _shot(page):
    return monotonic(),page.screenshot(type="jpeg",quality=94,caret="hide",timeout=2300)


def perform_import(page,row=None,*,control,checkpoint=None,keep_binding=False):
    """Native import proof input for verification and observed camera actions.

    'frames' are actual screenshots. checkpoint optionally records to the
    caller's continuous camera; this function does not create/claim CDP footage.
    """
    if not page.url.startswith("https://preview.invalid/"):return None
    binding=_chooser_binding(page,row)
    if not binding:return None
    chosen,main,field,button,baseline=binding
    doc=page.evaluate_handle("document");url=page.url;incidents=[]
    containers=page.locator("section,[role=region]").element_handles()
    if not 1<=len(containers)<=12:return None
    hidden=[x for x in containers if not x.is_visible()]
    if not hidden:return None
    hooks=tuple((name,lambda _,n=name:incidents.append(n)) for name in ("request","popup","dialog","download"))
    hooks+=(("framenavigated",lambda f:incidents.append("navigation") if f==page.main_frame else None),)
    for event,fn in hooks:page.on(event,fn)
    def same():return not incidents and page.url==url and doc.evaluate("d=>d===document")
    def get_editor():
        area=page.locator("section,[role=region]").filter(visible=True).filter(has=page.locator("table"))
        if area.count()!=1:return None
        owner=area.element_handle(timeout=1200)
        if not any(owner.evaluate("(e,x)=>e===x",old) for old in hidden):return None
        if owner.evaluate("(e,x)=>e===x||e.contains(x)||x.contains(e)",main):return None
        t=area.locator("table").filter(visible=True)
        return (owner,t.element_handle(timeout=1200)) if t.count()==1 else None
    try:
        first=_shot(page);start=monotonic()
        if control:
            button.hover(timeout=1300)
            times=(start,None)
        else:
            times=_open_and_set(page,button,field,same)
            if not times:return None
        if checkpoint:checkpoint()
        page.wait_for_timeout(420); editor=None if control else get_editor()
        if not control and not editor:return None
        early=editor[1].evaluate(_READ) if editor else None
        mid=_shot(page)
        page.wait_for_timeout(225)
        final=editor[1].evaluate(_READ) if editor else None
        tail=_shot(page)
        if not same() or not main.evaluate("e=>e.isConnected&&e.getRootNode()===document"):return None
        if control:
            fresh=button.evaluate(_OPENER,main)
            if (not main.is_visible() or not fresh or len(fresh["prompts"])!=1
                    or fresh["prompts"][0]!=dict(text=baseline["visibleAuthorPrompt"],box=baseline["promptBox"])
                    or page.locator("table,[role=grid],[role=table]").count()):
                return None
        elif (main.is_visible() or early!=final or not editor_signature(final) or
              not editor[1].evaluate("(e,x)=>e.isConnected&&x.isConnected&&x.contains(e)",editor[0]) or
              not editor[0].is_visible()):return None
        receipt=dict(start=baseline,end=final,frames=[first,mid,tail],
                    beforeSig=start_signature(baseline),afterSig=editor_signature(final) if final else start_signature(baseline),
                    stamp=page.evaluate("performance.timeOrigin"),control=control,
                    sameDocument=True,startRegionStillVisible=main.is_visible(),separateOriginalEditor=bool(editor),
                    editorPreviouslyHidden=bool(editor),nativeChooserUsed=not control,actionAt=times[0],
                    fileSelectedAt=times[1],originalInputIdentity=L.dataset(KEY)["identity"],
                    plan=dict(row=chosen,op="choose_sample",value=KEY))
        if not keep_binding:return receipt
        if control:return receipt,None
        owner,table=editor
        search=page.locator("section,[role=region]").filter(visible=True).filter(has=page.locator("table")).locator(
            "input[type=text],input[type=search]").filter(visible=True)
        if search.count()!=1:return None
        field=search.element_handle(timeout=1200)
        if not field.evaluate(_FILTER_INPUT,owner) or field.input_value():return None
        return receipt,_LiveEditor(page,page.evaluate_handle("document"),owner,field,table,
                                   receipt["afterSig"],receipt["stamp"])
    finally:
        for n,f in hooks:page.remove_listener(n,f)
        doc.dispose()


FILTER_SCOPE="native-csv-filter-retains-original-editor/1"
_FILTER_INPUT="""(e,scope)=>e instanceof HTMLInputElement&&e.isConnected&&scope.isConnected&&
 scope.contains(e)&&e.getRootNode()===document&&!e.form&&!e.closest('form')&&!e.disabled&&!e.readOnly"""


class _LiveEditor:
    """Browser-lifetime state, deliberately not part of any receipt."""
    __slots__=("page","document","owner","field","table","before_sig","stamp","used")
    def __init__(self,page,document,owner,field,table,before_sig,stamp):
        self.page=page;self.document=document;self.owner=owner;self.field=field;self.table=table
        self.before_sig=before_sig;self.stamp=stamp;self.used=False

    def close(self):
        self.used=True
        for handle in (self.document,self.owner,self.field,self.table):
            handle.dispose()


def filter_signature(grid, before_sig, *,control=False):
    baseline=L.dataset(KEY)["rows"][1:]
    wanted=range(4) if control else (0,)
    if not isinstance(before_sig,str) or not re.fullmatch(r"[a-f0-9]{64}",before_sig) or not exact(grid,wanted):
        return None
    if control:
        return before_sig if editor_signature(grid)==before_sig else None
    return _digest([FILTER_SCOPE,before_sig,grid["columns"],grid["rows"],baseline[0][0]])


def perform_filter(page,imported,*,control,checkpoint=None):
    """Filter the already imported author table, without opening a second file."""
    if not isinstance(imported,(list,tuple)) or len(imported)!=2:
        return None
    seed,holder=imported
    if (not isinstance(seed,dict) or not isinstance(holder,_LiveEditor) or holder.used or holder.page!=page or
        seed.get("control") is not False or seed.get("stamp")!=holder.stamp or
        seed.get("afterSig")!=holder.before_sig or editor_signature(seed.get("end"))!=holder.before_sig):
        return None
    holder.used=True; owner,h,old=holder.owner,holder.field,holder.table
    url=page.url; incidents=[]
    hooks=tuple((name,lambda _,n=name:incidents.append(n)) for name in ("request","popup","dialog","download"))
    hooks+=(("framenavigated",lambda f:incidents.append("navigation") if f==page.main_frame else None),)
    for event,fn in hooks:page.on(event,fn)
    def same():
        return not incidents and page.url==url and holder.document.evaluate("d=>d===document")
    try:
        label=h.evaluate("e=>e.getAttribute('aria-label')||e.placeholder")
        if (not same() or not label or not _SEARCH.fullmatch(label) or not h.evaluate(_FILTER_INPUT,owner) or h.input_value()
            or not old.evaluate("(e,o)=>e.isConnected&&o.isConnected&&o.contains(e)&&e.getRootNode()===document",owner)):
            return None
        baseline=old.evaluate(_READ)
        if editor_signature(baseline)!=holder.before_sig:return None
        control_box=h.bounding_box()
        if not control_box:return None
        start=_shot(page);when=monotonic()
        q=L.dataset(KEY)["rows"][1][0]
        if control:h.hover(timeout=1300)
        else:h.fill(q,timeout=1300)
        if checkpoint:checkpoint()
        page.wait_for_timeout(270)
        section=page.locator("section,[role=region]").filter(visible=True).filter(has=page.locator("table"))
        if section.count()!=1:return None
        actual_owner=section.element_handle(timeout=1200)
        if not actual_owner.evaluate("(e,x)=>e===x",owner):return None
        search=section.locator("input[type=text],input[type=search]").filter(visible=True)
        table=section.locator("table").filter(visible=True)
        if search.count()!=1 or table.count()!=1:return None
        if not search.element_handle(timeout=1200).evaluate("(e,x)=>e===x",h):return None
        actual=table.element_handle(timeout=1200)
        after=actual.evaluate(_READ);mid=_shot(page)
        page.wait_for_timeout(225);final=actual.evaluate(_READ);tail=_shot(page)
        same_owner=actual.evaluate("(e,o)=>e.getRootNode()===document&&e.isConnected&&o.isConnected&&o.contains(e)",owner)
        replaced=not old.evaluate("e=>e.isConnected")
        sig=filter_signature(final,holder.before_sig,control=control)
        if (not same() or not same_owner or not h.evaluate(_FILTER_INPUT,owner) or after!=final or
            not sig or replaced is control or h.input_value()!=("" if control else q)):return None
        control_roi=[control_box[k] for k in ("x","y","width","height")]
        return dict(control=control,baseline=baseline,final=final,frames=[start,mid,tail],
                    at=when,actionAt=when,field=control_roi,sameDocument=True,sameEditOwner=True,
                    sameOriginalSearchField=True,tableRebuilt=replaced,stamp=holder.stamp,
                    originalImportIdentity=seed["originalInputIdentity"],scope=FILTER_SCOPE,
                    beforeSig=holder.before_sig,afterSig=sig,value=q)
    finally:
        for ev,fn in hooks:page.remove_listener(ev,fn)
        holder.close()


def observe(page,*,control):
    """Compatibility convenience for standalone cold replays; camera can split."""
    imported=perform_import(page,control=False,keep_binding=True)
    return perform_filter(page,imported,control=control) if imported else None


def _glyph_frame(frame,box,outer):
    if not D._rect(box) or not D._rect(outer) or not D._contains_box(outer,box,0):return None
    x,y,w,h=box
    if w<7:
        # A narrow single digit needs a real margin to see its original
        # edges. Expand only within that exact author TD, not its neighbors.
        box=(x-1.5,y,w+3,h)
        if not D._rect(box) or not D._contains_box(outer,box,0):return None
    return D._visible_cell(frame,box)


def verify(negative,first,second):
    from PIL import ImageChops
    from tools import offline_trial as G
    all_runs=(negative,first,second)
    if not all(isinstance(r,dict) and r.get("sameDocument") and r.get("sameEditOwner") and
               r.get("originalImportIdentity")==L.dataset(KEY)["identity"] and exact(r.get("baseline"),range(4))
               for r in all_runs):return None
    if len({r["stamp"] for r in all_runs})!=3 or len({r["beforeSig"] for r in all_runs})!=1:return None
    if any(r.get("scope")!=FILTER_SCOPE or r.get("sameOriginalSearchField") is not True or
           editor_signature(r["baseline"])!=r["beforeSig"] or
           filter_signature(r["final"],r["beforeSig"],control=r["control"])!=r["afterSig"]
           for r in all_runs):return None
    if first["afterSig"]!=second["afterSig"] or first["beforeSig"]==first["afterSig"]:return None
    for i,r in enumerate(all_runs):
        if r["control"] is not (i==0) or r["tableRebuilt"] is not (i!=0) or not exact(r["final"],range(4) if i==0 else (0,)):
            return None
    masks=[G.measure(r["frames"][0][1],f[1],[r["field"]]) for r in (first,second) for f in r["frames"][1:]]
    stable=masks[0]
    for other in masks[1:]:stable=ImageChops.darker(stable,other)
    a,b,c=[f[1] for f in negative["frames"]]
    stable=ImageChops.subtract(stable,ImageChops.lighter(G.measure(a,b,[]),G.measure(a,c,[])))
    # Every removed row must show changes in at least two original data columns.
    # The ordinal remains an independently checked fourth column, never proof alone.
    deltas=[[D._mask_count(stable,box) for box in row] for row in first["baseline"]["cells"][1:]]
    if any(sum(x>=7 for x in row[1:])<2 for row in deltas) or sum(sum(r[1:]) for r in deltas)<66:return None
    # Each final author's textual data glyph, not the search box or row count.
    final_glyph_samples=[]
    for r in (first,second):
        glyphs=[]
        for v in r["frames"][1:]:
            row=r["final"]
            if len(row.get("cellBounds",[]))!=1 or len(row["cellBounds"][0])!=4:return None
            sampled=[_glyph_frame(v[1],box,outer) for box,outer in zip(row["cells"][0],row["cellBounds"][0])]
            if any(g is None for g in sampled):return None
            glyphs.append(sampled)
        final_glyph_samples.extend(glyphs)
    for a in final_glyph_samples[1:]:
        for (ref,_),(live,_) in zip(final_glyph_samples[0],a):
            count=ImageChops.difference(ref,live).histogram()
            if sum(i*n for i,n in enumerate(count))/(96*38)>18:return None
    final=first["final"]; cell_boxes=final["cells"][0]
    x1,y1=min(a[0] for a in cell_boxes),min(a[1] for a in cell_boxes)
    x2,y2=max(a[0]+a[2] for a in cell_boxes),max(a[1]+a[3] for a in cell_boxes)
    roi=[(x1+x2)/3200,(y1+y2)/2000,(x2-x1)/1600,(y2-y1)/1000]
    return dict(matched=["4 rows now filtered to 1 original row"],pixels=sum(sum(row[1:]) for row in deltas),
                region=roi,targetROI=roi,surface=dict(kind="native-rebuilt-table-filter",scope=FILTER_SCOPE,
                beforeSig=first["beforeSig"],afterSig=first["afterSig"],sameDocument=True,sameOriginalEditRegion=True,
                originalColumnCount=4,query=first["value"],literalText=False,resultROI=roi,
                originalRowAfter=final["rows"][0]),
                readOriginalColumns=final["columns"],finalRow=final["rows"][0],
                lossPixelsByRow=deltas,visuallyMatchedOriginalGlyphs=4,hoverPreservedFourRows=True,independentPositiveReplays=2,
                sameEditRegion=True,tableReplacedByAuthor=True,requiresOriginalImportChooser=True)



def verify_import(negative,first,second):
    """Proof of real empty start and live four-column result, not same-section."""
    from PIL import ImageChops
    from tools import offline_trial as G
    runs=(negative,first,second)
    if not all(isinstance(r,dict) and r.get("sameDocument") is True and
               r.get("originalInputIdentity")==L.dataset(KEY)["identity"] for r in runs):return None
    signs=[start_signature(r.get("start")) for r in runs]
    stamps=[r.get("stamp") for r in runs]
    if None in signs+stamps or len(set(signs))!=1 or len(set(stamps))!=3:return None
    for i,r in enumerate(runs):
        no=i==0
        if (r["beforeSig"]!=signs[0] or r["control"] is not no or r["separateOriginalEditor"] is no or
            r["editorPreviouslyHidden"] is no or r["nativeChooserUsed"] is no or r["startRegionStillVisible"] is not no
            or r["afterSig"]!=(signs[0] if no else editor_signature(r["end"]))):
            return None
        if no and (r["end"] is not None or r["fileSelectedAt"] is not None):return None
        if not no and (not r["afterSig"] or r["afterSig"]==r["beforeSig"] or
                       not r["frames"][0][0]<r["actionAt"]<r["fileSelectedAt"]<r["frames"][1][0]):return None
    if first["afterSig"]!=second["afterSig"]:return None
    prompt_samples=[D._visible_cell(r["frames"][0][1],r["start"]["promptBox"]) for r in runs]
    prompt_samples += [D._visible_cell(f[1],negative["start"]["promptBox"]) for f in negative["frames"][1:]]
    if not all(prompt_samples):return None
    for image,_ in prompt_samples[1:]:
        diff=ImageChops.difference(prompt_samples[0][0],image).histogram()
        if sum(i*n for i,n in enumerate(diff))/(96*38)>12:return None
    def measured(r,i):
        return G.measure(r["frames"][0][1],r["frames"][i][1],[r["start"]["buttonBox"]])
    pos=[measured(r,i) for r in (first,second) for i in (1,2)]
    proof=pos[0]
    for mask in pos[1:]:proof=ImageChops.darker(proof,mask)
    proof=ImageChops.subtract(proof,ImageChops.lighter(measured(negative,1),measured(negative,2)))
    deltas=[[D._mask_count(proof,c) for c in row] for row in first["end"]["cells"]]
    if any(sum(v>=7 for v in row[1:])<2 for row in deltas):return None
    glyph_sets=[]
    for r in (first,second):
        z=r["end"];frames=r["frames"][1:]
        for f in frames:
            patches=[_glyph_frame(f[1],box,outer) for a,b in zip(z["cells"],z["cellBounds"]) for box,outer in zip(a,b)]
            if len(patches)!=16 or not all(patches):return None
            glyph_sets.append(patches)
    for view in glyph_sets[1:]:
        for (ref,_),(now,_) in zip(glyph_sets[0],view):
            diff=ImageChops.difference(ref,now).histogram()
            if sum(i*n for i,n in enumerate(diff))/(96*38)>18:return None
    pixels=sum(sum(x[1:]) for x in deltas)
    if pixels<88:return None
    cells=[a for row in first["end"]["cells"] for a in row]
    x1,y1=min(a[0] for a in cells),min(a[1] for a in cells)
    x2,y2=max(a[0]+a[2] for a in cells),max(a[1]+a[3] for a in cells)
    roi=[(x1+x2)/3200,(y1+y2)/2000,(x2-x1)/1600,(y2-y1)/1000]
    return dict(matched=["4 rows across 4 original columns"],pixels=pixels,region=roi,targetROI=roi,
                nativeColumnGlyphs=16,sameDocument=True,sameSection=False,nativeChooser=True,
                surface=dict(kind="native-rebuilt-table-import",scope=IMPORT_SCOPE,beforeSig=signs[0],
                    afterSig=first["afterSig"],beforeStage="empty-start",afterStage="visible-original-editor",
                    sameDocument=True,sameSection=False,originalEditorPreviouslyHidden=True,
                    resultROI=roi,originalTableAfter=first["end"]["rows"],
                    originalHeaderAfter=first["end"]["columns"],literalText=False),
                independentPositiveReplays=2,hoverPreservedOriginalStart=True,
                syntheticInput=L.dataset(KEY)["identity"],stableChangedPixelsByRow=deltas)
