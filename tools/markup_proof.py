"""Repeatable visible Markdown structure, never editor echo as proof."""
import hashlib
import io
import json
import math
import re

SAMPLES={"markup:heading":"# Field Notes\n\n**Clear Signal**",
         "markup:list":"## Next Steps\n\n- Gather Ideas\n- Make a Draft"}
LABELS={"markup:heading":"Heading and emphasis", "markup:list":"Heading and list"}
_MARKS={"markup:heading":(("h1","Field Notes"),("strong","Clear Signal")),
        "markup:list":(("h2","Next Steps"),("li","Gather Ideas"),("li","Make a Draft"))}
KEY=re.compile(r"(?:id:[a-zA-Z][a-zA-Z0-9_.:-]{0,63}|dom:[0-9]{1,4}(?:/[0-9]{1,4}){0,6})")
LABEL=re.compile(r"\bmarkdown\b|(?:^|[^a-z])md[-_ ]editor(?:$|[^a-z])",re.I)
SECRET=re.compile(r"password|secret|token|login|credential|payment|address|email|account",re.I)

OBSERVE_JS = r'''
(readerKey) => {
 const samples={
  "markup:heading":[["h1","Field Notes"],["strong","Clear Signal"]],
  "markup:list":[["h2","Next Steps"],["li","Gather Ideas"],["li","Make a Draft"]]
 };
 const exact={
  "markup:heading":"# Field Notes\n\n**Clear Signal**",
  "markup:list":"## Next Steps\n\n- Gather Ideas\n- Make a Draft"
 };
 const bad="pre,code,textarea,input,select,options,button,template,script,noscript,[contenteditable]:not([contenteditable=false]),[role=tooltip],[role=dialog],[aria-hidden=true],[hidden],[inert]";
 const els=Array.from(document.querySelectorAll("textarea"));
 const key=(e)=>{
   if(e.id && /^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id) && document.getElementById(e.id)===e) return "id:"+e.id;
   const parts=[];
   for(let n=e;n&&n!==document.body&&parts.length<7;n=n.parentElement){
     if(!n.parentElement)return null;
     parts.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return "dom:"+parts.join("/");
   }
   return null;
 };
 const rect=(r)=>r && Number.isFinite(r.x)&&Number.isFinite(r.y)&&r.width>2&&r.height>4&&
   r.x>=0&&r.y>=0&&r.right<=innerWidth+.2&&r.bottom<=innerHeight+.2 ? [r.x,r.y,r.width,r.height] : null;
 const readerRect=(r)=>{
   if(!r||!Number.isFinite(r.x)||!Number.isFinite(r.y)||r.x<-.35||r.y<-.35||
      r.right>innerWidth+.35||r.bottom>innerHeight*1.05+.35||
      Math.abs(window.scrollY)>.35||r.height>innerHeight*1.05)return null;
   const x=Math.max(0,r.x),y=Math.max(0,r.y);
   const w=Math.min(innerWidth,r.right)-x,h=Math.min(innerHeight,r.bottom)-y;
   return w>2&&h>4?[x,y,w,h]:null;
 };
 const visible=(e,b)=>{
   if(!b)return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);if(s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.15)return false;
   }
   const [x,y,w,h]=b;
   return [.22,.5,.78].every(f=>{
     const hit=document.elementFromPoint(x+w*f,y+h/2);return hit&&(hit===e||e.contains(hit));
   });
 };
 const out=[],eligible=[];
 const risk=/password|secret|token|login|credential|payment|address|email|account/i;
 for(const e of els.slice(0,12)){
   if(e.disabled||e.readOnly||e.form||e.closest("form,[role=dialog],[aria-hidden=true],[hidden],[inert]"))continue;
   const name=[e.getAttribute("aria-label"),...Array.from(e.labels||[]).map(l=>l.textContent),e.placeholder,e.name,e.id].join(" ");
   const b=rect(e.getBoundingClientRect());
   if(risk.test(name)||!visible(e,b))continue;
   const identity=key(e);
   if(!identity)continue;
   const record={kind:"markup-editor",id:identity,box:b,value:Object.keys(exact).find(n=>e.value===exact[n])||null};
   eligible.push({element:e,record});
   if(/\bmarkdown\b|(?:^|[^a-z])md[-_ ]editor(?:$|[^a-z])/i.test(name))out.push(record);
 }
 const pairedBad="form,dialog,nav,aside,footer,iframe,object,embed,[role=dialog],[role=menu],[role=tooltip],pre,code,template,[hidden],[inert],[aria-hidden=true],[contenteditable]:not([contenteditable=false])";
 const pairedTitle=s=>{
   s=String(s||"").trim().replace(/\s+/g," ");
   return s.length<=54&&/^(?:(?:simple|minimal|plain|basic|offline|live) )?(?:markdown (?:live )?(?:editor(?: (?:and|&) preview)?|preview(?:er)?)|preview (?:for|of) markdown)$/i.test(s);
 };
 const eligiblePair=!readerKey&&!out.length&&location.origin==="https://preview.invalid"&&els.length<=12&&
   eligible.length===1&&!eligible[0].element.closest(pairedBad)&&
   !document.querySelector("form,input[type=password],[autocomplete*=password]")&&
   (pairedTitle(document.title)||Array.from(document.querySelectorAll("h1,[role=heading][aria-level='1']")).slice(0,24).some(e=>
     !e.closest(pairedBad)&&!e.children.length&&pairedTitle(e.innerText)&&visible(e,rect(e.getBoundingClientRect()))));
 if(!out.length&&!readerKey&&!eligiblePair)return [];
 const previewGroups=[],pairHosts=[];
 // Markup evidence cannot be generated from a fake textbox, source code, or
 // decorative element labelled as a preview outside normal rendered document flow.
 for(const host of Array.from(document.querySelectorAll("main,article,section,div,[role=region]")).slice(0,3000)){
   const hint=[host.id,host.getAttribute("class"),host.getAttribute("aria-label")].join(" ").slice(0,240);
   const identity=key(host),isReader=identity&&identity===readerKey;
    const pairedHint=eligiblePair?hint.replace(/([a-z])([A-Z])/g,"$1 $2"):hint;
    if((!isReader&&!/(?:^|[^a-z])(?:preview|rendered(?:[-_ ]markdown)?|markdown[-_ ]body)(?:$|[^a-z])/i.test(pairedHint))||
       host.closest(bad)||host.querySelector("textarea,script,iframe")||!host.clientWidth||!host.clientHeight)continue;
    if(!eligiblePair&&!isReader&&previewGroups.some(p=>p.host.contains(host)))continue;
    const bounds=host.getBoundingClientRect();
    const b=isReader?(rect(bounds)||readerRect(bounds)):rect(bounds);
    if(!b||!identity||b[2]<50||b[3]<10)continue;
    if(eligiblePair){
      const {element,record}=eligible[0];
      const sep=record.box[0]+record.box[2]<=b[0]||b[0]+b[2]<=record.box[0]||
                record.box[1]+record.box[3]<=b[1]||b[1]+b[3]<=record.box[1];
      const commonY=Math.min(b[1]+b[3],record.box[1]+record.box[3])-Math.max(b[1],record.box[1]);
      const commonX=Math.min(b[0]+b[2],record.box[0]+record.box[2])-Math.max(b[0],record.box[0]);
      if(!sep||Math.max(commonX,commonY)<30||b[2]<100||b[3]<46||record.box[2]<100||record.box[3]<46||
         identity===record.id||element.contains(host)||host.contains(element)||!visible(host,b)||host.closest(pairedBad)||
         risk.test(hint)||host.querySelector("a[href],textarea,input,select,button,form,iframe,object,embed,script,[role=button],[role=link],[contenteditable]:not([contenteditable=false])"))continue;
      pairHosts.push({host,b,identity});
      if(pairHosts.length>24)return [];
    } else if(previewGroups.length<6)previewGroups.push({host,b,identity});
 }
 if(eligiblePair){
   // A qualified wrapper and its one descendant chain are one pane. Use
   // the outer measured boundary so an initially empty child cannot retarget it.
   const leaves=pairHosts.filter(p=>!pairHosts.some(q=>q!==p&&p.host.contains(q.host)));
   const roots=pairHosts.filter(p=>!pairHosts.some(q=>q!==p&&q.host.contains(p.host)));
   if(leaves.length!==1||roots.length!==1||pairHosts.some(q=>q!==leaves[0]&&!q.host.contains(leaves[0].host)))return [];
   const pair=roots[0];
   out.push({...eligible[0].record,basis:"paired-live-preview",previewId:pair.identity});
   previewGroups.push(pair);
 }
 for(const {host,b,identity} of previewGroups){
   const marks=[];
   const raw=host.querySelectorAll("h1,h2,h3,h4,h5,h6,strong,em,li");
   if(raw.length>160)return [];
   for(const e of raw){
     const t=e.tagName.toLowerCase();
     if(e.closest(bad)||!Array.from(e.childNodes).every(n=>n.nodeType===Node.TEXT_NODE))continue;
     const text=(e.textContent||"").trim().replace(/\s+/g," ");
     if(!Object.values(samples).some(a=>a.some(([k,v])=>k===t&&v===text)))continue;
     if(t==="li"&&!/^(?:UL|OL)$/.test(e.parentElement?.tagName||""))continue;
     if(t==="strong"&&!e.parentElement?.closest("p"))continue;
     const range=document.createRange();range.selectNodeContents(e);
     if(range.getClientRects().length!==1)continue;
     const rb=rect(range.getBoundingClientRect());
     if(!visible(e,rb)||!rb||rb[0]<b[0]-2||rb[1]<b[1]-2||rb[0]+rb[2]>b[0]+b[2]+2||rb[1]+rb[3]>b[1]+b[3]+2)continue;
     const parent=t==="li"?key(e.parentElement):null;
     if(t==="li"&&!parent)continue;
     if(marks.length>=8)return [];
     marks.push({tag:t,text,box:rb,parent});
   }
   out.push({kind:"markup-preview",id:identity,box:b,nodes:marks});
 }
 return out;
}
'''

def candidates(page):
    return [x for x in observe(page) if x.get("kind")=="markup-editor"]

def observe(page,reader_key=None):
    if not isinstance(reader_key,str) or not KEY.fullmatch(reader_key):reader_key=None
    records=page.evaluate(OBSERVE_JS,reader_key)
    return records if isinstance(records,list) and len(records)<=18 else []

def samples_for(row):
    if (not isinstance(row,dict) or row.get("tag")!="textarea" or row.get("form")
        or row.get("guard") is False or row.get("disabled") or row.get("readonly")):return ()
    label=" ".join(str(row.get(k) or "")[:160] for k in ("label","placeholder","id","name"))
    if SECRET.search(label):return ()
    if row.get("markupBasis")=="paired-live-preview":
        a=row.get("markupId"); b=row.get("markupPreviewId")
        return tuple(SAMPLES) if all(isinstance(k,str) and KEY.fullmatch(k) for k in (a,b)) and a!=b else ()
    return tuple(SAMPLES) if LABEL.search(label) else ()

def sample_text(id):
    return SAMPLES.get(id)

def _rect(box):
    if (isinstance(box,(tuple,list)) and len(box)==4
        and all(type(t) in (int,float) and math.isfinite(t) for t in box)):
        x,y,w,h=box
        if x>=0 and y>=0 and w>=4 and h>=6 and x+w<=1600.5 and y+h<=1000.5:return tuple(box)
    return None

def _near(a,b,error=8,*,height=True):
    return bool(a and b and max(abs(a[i]-b[i]) for i in range(4 if height else 3))<=error)

def _inside(a,b):
    return a[0]-2<=b[0] and a[1]-2<=b[1] and b[0]+b[2]<=a[0]+a[2]+2 and b[1]+b[3]<=a[1]+a[3]+2

def _overlaps(a,b):
    return min(a[0]+a[2],b[0]+b[2])-max(a[0],b[0])>1 and min(a[1]+a[3],b[1]+b[3])-max(a[1],b[1])>1

def _item(items,kind,key):
    if not isinstance(items,list) or len(items)>120:return None
    hits=[s for s in items if isinstance(s,dict) and s.get("kind")==kind and s.get("id")==key]
    return hits[0] if len(hits)==1 else None

def _marks(rec):
    if not rec or not (box:=_rect(rec.get("box"))):return None
    nodes=rec.get("nodes")
    if not isinstance(nodes,list) or len(nodes)>8:return None
    shapes=[]
    parents=[]
    for n in nodes:
        if (not isinstance(n,dict) or not (b:=_rect(n.get("box"))) or not _inside(box,b)
            or not isinstance(n.get("tag"),str) or not isinstance(n.get("text"),str)
            or (pair:=(n.get("tag"),n.get("text"))) not in set().union(*_MARKS.values())):return None
        if pair[0]=="li":
            k=n.get("parent")
            if not isinstance(k,str) or not KEY.fullmatch(k):return None
            parents.append(k)
        shapes.append((pair,b))
    if len(set(parents))>1 or any(_overlaps(a[1],b[1]) or a[1][1]>=b[1][1] for a,b in zip(shapes,shapes[1:])):
        return None
    return tuple(shapes)

def _sig(key,marks):
    return hashlib.sha256(json.dumps([key,[x[0] for x in marks]],separators=(",",":")).encode()).hexdigest()

def state_at(records,evidence):
    s=evidence.get("surface",evidence)
    if s.get("kind")!="markup-preview":return None
    key=s.get("key")
    if not isinstance(key,str) or not KEY.fullmatch(key):return None
    m=_marks(_item(records,"markup-preview",key))
    return _sig(key,m) if m is not None else None

def _frames(run):
    arr=run.get("surfaceFrames")
    if arr is None:
        arr=run.get("frames")
        if not isinstance(arr,(tuple,list)) or len(arr)<3:return None
        arr=(arr[0],arr[-2],arr[-1])
    if not isinstance(arr,(tuple,list)) or len(arr)!=3:return None
    if any(not isinstance(item,(tuple,list)) or len(item)!=2 or type(item[0]) not in (int,float)
           or not math.isfinite(item[0]) or not isinstance(item[1],bytes) or not 80<=len(item[1])<=5_000_000
           for item in arr):return None
    if arr[0][0]+.12>=arr[1][0] or arr[1][0]+.16>=arr[2][0]:return None
    from PIL import Image
    output=[]
    for _,raw in arr:
        with Image.open(io.BytesIO(raw)) as im:
            if im.size!=(1600,1000) or im.format not in ("PNG","JPEG"):return None
            output.append(im.convert("L"))
    return output

def _crop(img,box):
    x,y,w,h=box
    return img.crop((int(x),int(y),math.ceil(x+w),math.ceil(y+h)))

def _glyph(gray):
    from PIL import Image,ImageOps,ImageDraw
    p=gray.histogram();total=gray.width*gray.height
    def at(q):
        cumul=0
        for color,count in enumerate(p):
            cumul+=count
            if cumul>=total*q:return color
        return 255
    if at(.96)-at(.04)<42 or gray.width<22 or gray.height<8:return None
    img=ImageOps.autocontrast(gray,cutoff=2).resize((96,36),Image.Resampling.LANCZOS)
    points=[img.getpixel((x,y)) for x,y in ((1,1),(1,34),(94,1),(94,34),(26,0),(62,35))]
    dark=sorted(points)[len(points)//2]<122
    mask=img.point(lambda c:255 if (c>153 if dark else c<102) else 0)
    ImageDraw.Draw(mask).rectangle((0,0,95,35),outline=0,width=2)
    box=mask.getbbox()
    if (not box or not 88<=mask.histogram()[-1]<=2400 or box[2]-box[0]<26 or box[3]-box[1]<11
        or sum(bool(mask.crop((a,3,a+8,33)).getbbox()) for a in range(8,89,12))<4):
        return None
    return mask

def _jaccard(a,b):
    from PIL import ImageChops
    union=ImageChops.lighter(a,b).histogram()[-1]
    return ImageChops.darker(a,b).histogram()[-1]/max(1,union)

def _delta(a,b):
    from PIL import ImageChops
    return sum(ImageChops.difference(a,b).histogram()[34:])

def _roi(boxes):
    x=min(b[0] for b in boxes);y=min(b[1] for b in boxes)
    r=max(b[0]+b[2] for b in boxes);d=max(b[1]+b[3] for b in boxes)
    return [(x+r)/3200,(y+d)/2000,(r-x)/1600,(d-y)/1000]

def _native_editor(records,key):
    if not isinstance(records,list) or len(records)>120:return None
    found=[r for r in records if isinstance(r,dict) and r.get("kind")=="native-markdown-editor" and r.get("key")==key]
    return found[0] if len(found)==1 else None


def verify(negative,one,two,plan):
    """Require genuine native source-to-rendered structure, never source echo."""
    if not isinstance(plan,list) or len(plan)!=1:return None,0
    op=plan[0]
    if not isinstance(op,dict) or op.get("op") not in ("fill_markup","drop_markup","fill_native_markup","workspace_markup"):return None,0
    row=op.get("row")
    probe=op.get("value")
    if not isinstance(row,dict) or probe not in SAMPLES:return None,0
    drop=op["op"]=="drop_markup"
    codemirror=op["op"]=="fill_native_markup"
    workspace=op["op"]=="workspace_markup"
    reader=row.get("dropKey") if drop else None
    pins=None
    if workspace:
        if (row.get("tag")!=row.get("type") or row.get("tag")!="native-markup-workspace" or
                row.get("id")!=row.get("workspaceKey") or
                not isinstance(row.get("workspaceKey"),str) or
                not KEY.fullmatch(row["workspaceKey"].removeprefix("workspace:")) or
                not row["workspaceKey"].startswith("workspace:")):return None,0
        facts=[n.get("workspaceMarkup") for n in (negative,one,two)]
        if any(not isinstance(x,dict) or set(x)!={"sourceKey","previewKey","stamp"} or
               any(not isinstance(x[k],str) or not KEY.fullmatch(x[k]) for k in ("sourceKey","previewKey")) or
               x["sourceKey"]==x["previewKey"] or type(x["stamp"]) not in (int,float) or
               not math.isfinite(x["stamp"]) or x["stamp"]<=0 for x in facts):return None,0
        pins={(x["sourceKey"],x["previewKey"]) for x in facts}
        if len(pins)!=1 or len({x["stamp"] for x in facts})!=3:return None,0
        pins=next(iter(pins))
    elif drop:
        if not isinstance(reader,str) or not KEY.fullmatch(reader) or negative.get("nativeDrop"):return None,0
        probe_sha=hashlib.sha256(SAMPLES[probe].encode("utf8")).hexdigest()
        facts={"dropKey":reader,"sample":probe,"delivery":"chromium-trusted-local-file-drop","sha256":probe_sha}
        if any(any((r.get("nativeDrop") or {}).get(k)!=v for k,v in facts.items()) for r in (one,two)):return None,0
    elif codemirror:
        e=row.get("markupKey"); p=row.get("markupPreviewKey")
        if not all(isinstance(k,str) and KEY.fullmatch(k) for k in (e,p)) or e==p or (
            row.get("tag")!="native-markup-surface" or row.get("type")!="native-markup-surface"):return None,0
    elif probe not in samples_for(row):return None,0
    paired=not drop and not codemirror and not workspace and row.get("markupBasis")=="paired-live-preview"
    pinned_preview=pins[1] if workspace else row.get("markupPreviewKey") if codemirror else row.get("markupPreviewId") if paired else reader
    rs=[n.get("surfaces") for n in (negative,one,two)]
    if any(not isinstance(r,list) or len(r)!=3 for r in rs):return None,0
    phases=rs[1][1]
    if not isinstance(phases,list) or len(phases)>120:return None,0
    candidates=[]
    for p in phases:
        if not isinstance(p,dict):continue
        if p.get("kind")=="markup-preview" and (pinned_preview is None or p.get("id")==pinned_preview) and (m:=_marks(p)) and tuple(x[0] for x in m)==_MARKS[probe]:
            candidates.append(p.get("id"))
    if len(candidates)!=1 or not isinstance(candidates[0],str) or not KEY.fullmatch(candidates[0]):return None,0
    key=candidates[0]
    editor=pins[0] if workspace else reader if drop else row.get("markupKey") if codemirror else row.get("markupId")
    if not isinstance(editor,str) or not KEY.fullmatch(editor):
        raw=row.get("id")
        editor="id:"+raw if isinstance(raw,str) else ""
    if not KEY.fullmatch(editor):return None,0
    before=settle_geom=editor_geom=preview_geom=old_ep=None
    proof=[]; stamps=set(); source_baseline=None
    for k,run in enumerate(rs):
        stack=[]; stamp=None
        for j,phase in enumerate(run):
            item=_item(phase,"markup-preview",key);ms=_marks(item)
            native=item if drop else _native_editor(phase,editor) if codemirror else _item(phase,"markup-editor",editor)
            if ms is None or not native:return None,0
            if paired and (native.get("basis")!="paired-live-preview" or native.get("previewId")!=key):return None,0
            eb=_rect(native.get("box"));pb=_rect(item.get("box"))
            if not eb or (not drop and _overlaps(eb,pb)):return None,0
            if editor_geom is None:editor_geom,preview_geom=eb,pb
            if not _near(editor_geom,eb,height=not drop) or not _near(preview_geom,pb,height=False):return None,0
            pairs=tuple(x[0] for x in ms)
            active=k!=0 and j!=0
            ep=native.get("matchedSample") if codemirror else native.get("value")
            if codemirror:
                now=native.get("stamp"); empty=native.get("empty"); demo=native.get("demo")
                if (native.get("previewKey")!=key or not _near(_rect(native.get("previewBox")),pb,3) or
                    type(now) not in (int,float) or not math.isfinite(now) or now<=0 or
                    type(empty) is not bool or type(demo) is not bool or empty and demo or
                    ep not in (None,*SAMPLES)):return None,0
                if j==0:
                    if now in stamps:return None,0
                    stamp=now; stamps.add(now)
                elif now!=stamp:return None,0
                if active:
                    if empty or ep!=probe:return None,0
                else:
                    if not (empty or demo or (ep in SAMPLES and ep!=probe)):return None,0
                    flags=(empty,demo,ep)
                    if k==j==0:source_baseline=flags
                    if flags!=source_baseline:return None,0
            if k==j==0:
                before=pairs;old_ep=ep
                if before==_MARKS[probe] or ep==probe:return None,0
            if (pairs!=(_MARKS[probe] if active else before) or (not drop and ep!=(probe if active else old_ep))):return None,0
            if active:
                boxes=[b for _,b in ms]
                if settle_geom is None:settle_geom=boxes
                if not all(_near(a,b,4) for a,b in zip(settle_geom,boxes)):return None,0
            stack.append(ms)
        proof.append(stack)
    try:
        frames=[_frames(run) for run in (negative,one,two)]
        if not all(frames):return None,0
        count=0
        for i,box in enumerate(settle_geom):
            control=[_crop(f,box) for f in frames[0]]
            baseline=_glyph(control[0])
            stable=[]
            for k in (1,2):
                f=frames[k]
                crops=[_crop(im,box) for im in f]
                ref_area=crops[0].width*crops[0].height
                diff=min(_delta(crops[0],crops[j]) for j in (1,2))
                noise=max(_delta(control[0],v) for v in control[1:])
                if diff<max(42,.07*ref_area,noise*3+23):return None,0
                g1,g2=(_glyph(v) for v in crops[1:])
                if g1 is None or g2 is None or _jaccard(g1,g2)<.72:return None,0
                if baseline is not None and _jaccard(baseline,g2)>.54:return None,0
                stable.append(g2);count+=diff
            if _jaccard(*stable)<.69:return None,0
    except (OSError,ValueError,TypeError,OverflowError):return None,0
    roi=_roi(settle_geom)
    before_sig=_sig(key,proof[0][0]);after_sig=_sig(key,proof[2][-1])
    s={"kind":"markup-preview","key":key,"editorKey":editor if not drop else None,"probe":probe,
       "beforeSig":before_sig,"afterSig":after_sig,"scope":"native-semantic-heading-and-emphasis-or-list",
       "inputKind":"trusted-local-markdown-drop" if drop else "native-codemirror-markdown-editor" if codemirror else
                   "native-local-markdown-workspace" if workspace else "native-markdown-editor"}
    if drop:s["builtInProbeSha256"]=facts["sha256"]
    return {"matched":[x[1] for x in _MARKS[probe]],"visibleResult":LABELS[probe],"resultIsLiteralText":False,
            "surface":s,"region":roi,"effect":roi,"resultROI":roi,"targetROI":roi,
            "pixels":count,"independentReplays":2,"hoverUnchanged":True},count
