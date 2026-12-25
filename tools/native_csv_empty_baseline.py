"""Witness a real empty CSV workspace before a proved native file import."""
from hashlib import sha256
import json
import re
from time import monotonic
from urllib.parse import urlsplit

from tools import dataset_proof as D, local_samples as L, seeded_csv_filter as F

KEY="sample:csv"
SCOPE="same-native-empty-csv-workspace/1"
_EMPTY=r"^(?:drop (?:your |a )?(?:csv|table data) file(?: here)?|(?:open|choose|select|browse for) (?:a |your )?csv file(?: to (?:begin|start))?|no csv file (?:open|selected|loaded))\.?$"
_INSPECT=r"""(e, pattern) => {
 const b=x=>{const r=x.getBoundingClientRect();return [r.x,r.y,r.width,r.height]};
 const hit=(el,v)=>v[2]>=8&&v[3]>=7&&v[0]>=0&&v[1]>=0&&v[0]+v[2]<=innerWidth+.2&&v[1]+v[3]<=innerHeight+.2&&
  !el.closest('[hidden],[inert],[aria-hidden=true]')&&getComputedStyle(el).visibility==='visible'&&
  el.contains(document.elementFromPoint(v[0]+v[2]/2,v[1]+v[3]/2));
 if(!e.isConnected||e.getRootNode()!==document||!(e.localName==='main'||e.getAttribute('role')==='main'))return null;
 const tables=[...e.querySelectorAll('table,[role=grid],[role=table]')];
 const parts=[];
 for(const x of [...e.querySelectorAll('p,legend,h1,h2,h3,[role=status]')].slice(0,80)){
  if(x.children.length||x.querySelector('input,button'))continue;
  const text=x.innerText?.trim().replace(/\s+/g,' ');
  if(!new RegExp(pattern,'i').test(text||''))continue;
  const ran=document.createRange();ran.selectNodeContents(x);
  let q=ran.getBoundingClientRect();const box=[q.x,q.y,q.width,q.height];
  if(hit(x,box))parts.push({text,box});
 }
 return {tag:e.localName,role:e.getAttribute('role')||'',prompt:parts,counts:tables.length,box:b(e)};
}"""
_INPUT=r"""(e,main) => e instanceof HTMLInputElement&&e.type==='file'&&!e.form&&!e.closest('form')&&
 !e.disabled&&!e.multiple&&e.getRootNode()===document&&main.contains(e)&&
 /(?:^|,)\s*(?:\.csv|text\/csv)\s*(?:,|$)/i.test(e.accept)&&!e.files?.length"""
_BUTTON=r"""e=>e instanceof HTMLButtonElement&&e.type==='button'&&!e.disabled&&!e.form&&!e.closest('form')&&
 e.getRootNode()===document&&e.isConnected&&e.checkVisibility()"""


def signature(b):
    """Only derive a baseline from a structured actually observed empty state."""
    if not isinstance(b,dict) or b.get("scope")!=SCOPE or not isinstance(b.get("workspace"),dict):
        return None
    space=b["workspace"]; prompts=space.get("prompt")
    if (type(space.get("counts")) is not int or space["counts"]!=0 or space.get("tag")!="main" and space.get("role")!="main" or
        not isinstance(prompts,list) or len(prompts)!=1 or not isinstance(prompts[0],dict) or
        not re.fullmatch(_EMPTY,str(prompts[0].get("text","")),re.I) or not D._rect(prompts[0].get("box")) or
        not b.get("nativeCsvInput") is True or not b.get("enabledOpenButton") is True or
        not re.fullmatch(r"(?:open|browse|select|choose)(?: a| your)?(?: csv| data)? file",str(b.get("button","")),re.I)):
        return None
    canon=[SCOPE,space["tag"],space["role"],0," ".join(prompts[0]["text"].split()).casefold(),b["button"].casefold()]
    return sha256(json.dumps(canon,ensure_ascii=True,separators=(",",":")).encode("ascii")).hexdigest()


def _required_local_asset(req,snapshot,entry):
    from tools.archive_route import route_path
    u=urlsplit(req.url)
    if (req.method!="GET" or req.resource_type not in ("script","stylesheet") or u.scheme!="https" or u.netloc!="preview.invalid"
            or not req.frame or req.frame!=req.frame.page.main_frame or u.fragment or len(u.query)>80):
        return None
    rel=route_path(u.path)
    path=snapshot.route_asset(entry,rel)
    ext=(".js",".mjs") if req.resource_type=="script" else (".css",)
    if not isinstance(path,str) or not path.endswith(ext):return None
    raw=snapshot.raw(path)
    if not raw or raw!=snapshot.read(path,entry):return None
    return sha256(raw).hexdigest()


def _binding(page,row):
    main=page.locator("main,[role=main]")
    if main.count()!=1:return None
    content=main.element_handle(timeout=1300)
    boxes=main.locator("input[type=file]")
    if boxes.count()!=1:return None
    file=boxes.element_handle(timeout=1300)
    button=L.picker_locator(page,row)
    if not file.evaluate(_INPUT,content) or not button.evaluate(_BUTTON):return None
    state=dict(scope=SCOPE,workspace=content.evaluate(_INSPECT,_EMPTY),nativeCsvInput=True,
               enabledOpenButton=True,button=row["label"])
    if not signature(state):return None
    return main,content,file,button,state


def eligible(page,row):
    return _binding(page,row) is not None


def perform(page,row,*,control,snapshot,entry,checkpoint=None):
    """Capture the genuine baseline and result in an already isolated context."""
    from tools import offline_trial as gate
    found=_binding(page,row)
    if found is None:return None
    main,content,file,button,state=found
    before_sig=signature(state)
    doc=page.evaluate_handle("document");url=page.url
    bad=[];script_hashes=[]
    def watch(req):
        try:result=_required_local_asset(req,snapshot,entry) if not control else None
        except (ValueError,KeyError,TypeError,OSError):result=None
        if not result or len(script_hashes)>=4:bad.append("request")
        else:script_hashes.append(result)
    hooks=(("request",watch),("popup",lambda _:bad.append("popup")),
           ("download",lambda _:bad.append("download")),("dialog",lambda _:bad.append("dialog")),
           ("framenavigated",lambda f:bad.append("navigation") if f==page.main_frame else None))
    for name,cb in hooks:page.on(name,cb)
    def shot():return monotonic(),page.screenshot(type="jpeg",quality=94,caret="hide",timeout=2300)
    def facts():
        return gate.surface_samples(page),gate.observed(page)
    try:
        first,before=shot(),facts()
        act=monotonic()
        if control:
            button.hover(timeout=1400)
        else:
            data=L.dataset(KEY)
            with page.expect_file_chooser(timeout=1500) as event:button.click(timeout=1400)
            chooser=event.value
            if chooser.page!=page or chooser.is_multiple() or not chooser.element.evaluate("(e,f)=>e===f",file):return None
            native=chooser.element.evaluate(L.CHOOSER_JS,button)
            if not isinstance(native,dict) or native.get("native") is not True or native.get("form") is not False:return None
            chooser.set_files({k:data[k] for k in ("name","mimeType","buffer")})
        if checkpoint:checkpoint()
        page.wait_for_timeout(470);early=facts();middle=shot()
        page.wait_for_timeout(235);final=facts();last=shot()
        if (bad or page.url!=url or not doc.evaluate("d=>d===document") or
            not content.evaluate("e=>e.isConnected&&e.getRootNode()===document")):return None
        ending=content.evaluate(_INSPECT,_EMPTY)
        if not ending or bool(ending["counts"])==control or bool(ending["prompt"])!=control:return None
        grids=[] if control else [g.evaluate(F._GRID) for g in main.locator("table,[role=grid]").element_handles()]
        grids=[g for g in grids if g]
        expected=[" ".join(x) for x in L.dataset(KEY)["rows"][1:]]
        main_grid=[g for g in grids if [r["text"] for r in g["rows"]]==expected]
        if not control and len(main_grid)!=1:return None
        return dict(baseline=state,beforeSig=before_sig,frames=[first,middle,last],
                    surfaces=[before[0],early[0],final[0]],visible=[before[1],early[1],final[1]],
                    actualTable=main_grid[0] if main_grid else None,ending=ending,actionAt=act,
                    stamp=page.evaluate("performance.timeOrigin"),sameDocument=True,control=control,
                    actualNativeChooser=not control,originalArchiveAssets=script_hashes)
    finally:
        for name,cb in hooks:page.remove_listener(name,cb)
        doc.dispose()


def verify(negative,one,two,*,seed_row):
    from PIL import ImageChops
    runs=(negative,one,two)
    if not all(isinstance(r,dict) and r.get("sameDocument") is True for r in runs):return None
    stamps=[r.get("stamp") for r in runs]
    sigs=[signature(r.get("baseline")) for r in runs]
    if None in stamps or len(set(stamps))!=3 or not all(sigs) or len(set(sigs))!=1:return None
    data=L.dataset(KEY);expected=data["rows"][1:]
    for i,r in enumerate(runs):
        expected_control=(i==0)
        if (r["beforeSig"]!=sigs[0] or r["control"] is not expected_control or
            r["actualNativeChooser"] is expected_control or bool(r["actualTable"])==expected_control):
            return None
        if not expected_control:
            shape=r["actualTable"]
            if [x["text"] for x in shape["rows"]]!=[" ".join(x) for x in expected]:return None
    result,pixels=D.verify(negative,one,two,[dict(row=seed_row,op="choose_sample",value=KEY)])
    if not result or result["surface"]["afterSig"]==sigs[0]:return None
    candidate=result["surface"]["key"]
    for r in (one,two):
        aligned=[s for s in r["surfaces"][-1] if s.get("kind")=="list" and s.get("id")==candidate]
        if len(aligned)!=1 or not F._same_box(r["actualTable"]["box"],aligned[0]["box"]):return None
    # Same real empty prompt visible in cold control and both before images.
    glyph=[]
    for r in runs:
        roi=r["baseline"]["workspace"]["prompt"][0]["box"]
        patch=D._visible_cell(r["frames"][0][1],roi)
        if not patch:return None
        glyph.append(patch[0])
    for frame in negative["frames"][1:]:
        patch=D._visible_cell(frame[1],negative["baseline"]["workspace"]["prompt"][0]["box"])
        if not patch:return None
        glyph.append(patch[0])
    for image in glyph[1:]:
        histogram=ImageChops.difference(glyph[0],image).histogram()
        if sum(j*n for j,n in enumerate(histogram))/(96*38)>12:return None
    result["surface"].update(beforeSig=sigs[0],beforeBaselineKind=SCOPE,originalWorkspaceTransition=True)
    result["emptyBaseline"]=dict(scope=SCOPE,signature=sigs[0],originalPromptROI=one["baseline"]["workspace"]["prompt"][0]["box"],
         coldSamples=3,controlPromptStable=True,nativeInputBound=True,sameWorkspaceContainsNewTable=True)
    return result
