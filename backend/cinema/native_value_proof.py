"""Prove an unattended native numeric field changes under two numeric inputs.

Read-only browser snapshots are combined with existing native screenshots.
This module never operates a page, creates a probe, opens a path, or claims
that the numerical operation was mathematically correct. It only identifies a
repeatable value in a distinct, visible, untouched native field.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import hashlib
import io
import math
import re
import unicodedata

W, H = 1600, 1000
GLYPH_SIZE = (140, 58)
KINDS = {"input", "output"}
SENSITIVE = re.compile(
    r"pass(?:word|code)|login|log[\s-]?in|sign[\s-]?(?:up|in)|otp|mfa|"
    r"credential|one[\s-]?time|e-?mail|phone|mobile|tel(?:ephone)?\b|"
    r"credit.?card|cc-|ssn|social.?security|\bpin\b|account.?number|auth.?code|"
    r"routing.?number|verification.?code|secret|api.?key|access.?token|"
    r"密码|口令|登录|验证码|认证码|用户名|手机号|电话|邮箱|卡号|身份证|账户号|账号|令牌|密钥", re.I)
ASCII_ID = re.compile(r"^[a-zA-Z0-9_.:-]{1,86}$")
NUMERIC = re.compile(r"^(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+)(?:e[+-]?[0-9]{1,2})?$", re.I)

# Fixed, read-only browser observer. Offscreen font metrics never modify DOM,
# focus, selection, scroll, or field contents. All strings are data only.
OBSERVE_FIELDS_JS = r"""
() => {
  const reject=/pass(?:word|code)|login|log[\s-]?in|sign[\s-]?(?:up|in)|otp|mfa|credential|one[\s-]?time|e-?mail|phone|mobile|tel(?:ephone)?\b|credit.?card|cc-|ssn|social.?security|\bpin\b|account.?number|auth.?code|routing.?number|verification.?code|secret|api.?key|access.?token|密码|口令|登录|验证码|认证码|用户名|手机号|电话|邮箱|卡号|身份证|账户号|账号|令牌|密钥/i;
  const norm=s=>String(s||'').normalize('NFKC').trim();
  const human=s=>String(s||'').replace(/\s+/g,' ').trim().slice(0,88);
  const safe=s=>/^[a-z0-9_.:-]{1,53}$/i.test(s||'')&&!reject.test(s)?String(s):'';
  const p=n=>Math.round(n*10)/10;
  const box=e=>{const r=e.getBoundingClientRect();return [p(r.x),p(r.y),p(r.width),p(r.height)];};
  const inside=([x,y,w,h])=> w>=3 && h>=4 && x>=0 && y>=0 && x+w<=innerWidth+.15 && y+h<=innerHeight+.15;
  const contained=(a,b)=>b[0]>=a[0]-.2&&b[1]>=a[1]-.2&&b[0]+b[2]<=a[0]+a[2]+.2&&b[1]+b[3]<=a[1]+a[3]+.2;
  const isHit=(e,r)=>{
    if(!inside(r))return false;
    const [x,y,w,h]=r;
    return [.12,.5,.88].every(u=>e.contains(document.elementFromPoint(x+w*u,y+h/2)));
  };
  const display=e=>{
    if(!e?.isConnected||e.closest('[hidden],[inert],[aria-hidden=true],[aria-invalid=true],dialog[aria-modal=true]'))return false;
    for(let x=e,n=0;x&&n<40;x=x.parentElement,n++){
      const s=getComputedStyle(x);
      if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.6||
        s.transform!=='none'||s.clipPath!=='none'||s.filter!=='none')return false;
    }
    return true;
  };
  const visibleSecret=Array.from(document.querySelectorAll(
    'input[type=password],input[autocomplete=one-time-code],input[autocomplete=current-password],input[autocomplete=new-password]'
  )).some(e=>display(e)&&isHit(e,box(e)));
  if(visibleSecret)return [];
  const fields=Array.from(document.querySelectorAll('input,output')).slice(0,150);
  const out=[];
  let context=null;
  function rangeBox(e,value){
    const walker=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
    const matches=[];
    for(let node,n=0;n<30&&(node=walker.nextNode());n++){
      const content=node.data;
      if(norm(content)!==norm(value)||!display(node.parentElement))continue;
      const t=content.trim(),idx=content.indexOf(t);
      if(!t||idx<0)continue;
      const r=document.createRange();
      r.setStart(node,idx);r.setEnd(node,idx+t.length);
      const q=r.getBoundingClientRect();
      const v=[p(q.x),p(q.y),p(q.width),p(q.height)];
      if(isHit(e,v))matches.push(v);
    }
    return matches.length===1?matches[0]:null;
  }
  function nativeGlyphBox(e,value,r){
    const s=getComputedStyle(e);
    const unit=x=>parseFloat(x)||0;
    const radius=n=>Math.max(0,n);
    if(s.writingMode!=='horizontal-tb'||s.direction!=='ltr'||s.textTransform!=='none'||
          (s.webkitTextSecurity&&s.webkitTextSecurity!=='none')||
          s.webkitTextFillColor==='transparent'||/rgba\([^)]*,\s*0(?:\.0+)?\s*\)/.test(s.webkitTextFillColor)||
          Math.abs(e.scrollLeft||0)>1||Math.abs(e.scrollTop||0)>1)return null;
    const f=unit(s.fontSize);
    if(f<9||f>120)return null;
    if(e.type==='number'){
      // The canonical value of a number input is not necessarily the glyph
      // string painted by localized native UI. An ambiguous locale is not a
      // literal on-screen reading.
      try{
        const lang=e.closest('[lang]')?.lang||navigator.language;
        const fmt=new Intl.NumberFormat(lang,{useGrouping:false});
        if(fmt.format(42)!=='42'||(value.includes('.')&&fmt.format(1.1)!=='1.1'))return null;
      }catch(_){return null;}
    }
    if(!context){
      // Detached canvas, only used as a font ruler; no element is added.
      context=document.createElement('canvas').getContext('2d');
      if(!context)return null;
    }
    context.font=[s.fontStyle,s.fontVariant,s.fontWeight,s.fontSize,s.fontFamily].filter(Boolean).join(' ');
    context.textAlign='left';context.direction='ltr';
    const l=unit(s.borderLeftWidth)+unit(s.paddingLeft);
    const rt=unit(s.borderRightWidth)+unit(s.paddingRight);
    const tp=unit(s.borderTopWidth)+unit(s.paddingTop);
    const bt=unit(s.borderBottomWidth)+unit(s.paddingBottom);
    const activeReserve=e.type==='number'&&s.appearance!=='textfield'?Math.min(15,r[2]*.15):0;
    const w=r[2]-l-rt-activeReserve,h=r[3]-tp-bt;
    const m=context.measureText(value);
    const measured=m.width+Math.max(0,value.length-1)*unit(s.letterSpacing);
    if(measured<3||measured+2>w||h<f*.65)return null;
    let off=0;
    if(s.textAlign==='center')off=(w-measured)/2;
    else if(['right','end'].includes(s.textAlign))off=w-measured;
    else if(!['left','start','justify','-webkit-auto','match-parent',''].includes(s.textAlign))return null;
    const over=Math.min(3,radius(m.actualBoundingBoxLeft||0));
    const lh=Math.max(f, Math.min(h,unit(s.lineHeight)||f*1.2));
    const x=r[0]+l+Math.max(0,off-over-1.5);
    const y=r[1]+tp+Math.max(0,(h-lh)/2);
    const v=[p(x),p(y),p(Math.min(r[0]+l+w-x,measured+over+4)),p(Math.min(h,lh))];
    return inside(v)&&contained(r,v)&&isHit(e,v)?v:null;
  }
  for(const [ordinal,e] of fields.entries()){
    if(out.length>=28)break;
    const tag=e.localName;
    const type=tag==='input'?e.type:'output';
    if(tag==='input'&&!['number','text'].includes(type)||!display(e))continue;
    const r=box(e);
    if(r[2]<22||r[3]<14||!isHit(e,r))continue;
    const nativeLabels=Array.from(e.labels||[]).slice(0,3).map(l=>human(l.innerText)).filter(Boolean);
    const aria=(e.getAttribute('aria-labelledby')||'').split(/\s+/).slice(0,3)
      .map(key=>key?human(document.getElementById(key)?.innerText):'').filter(Boolean);
    const label=human(e.getAttribute('aria-label')||nativeLabels[0]||aria[0]||e.placeholder||e.name||e.id);
    const form=e.form||e.closest('form');
    const hints=[e.name,e.id,e.placeholder,e.autocomplete,label,form?.id,form?.name,
      form?.getAttribute('action')].filter(Boolean).join(' ');
    if(reject.test(hints)||e.closest('[data-error=true],[data-invalid=true]'))continue;
    if((e.validity&&(e.validity.badInput||e.validity.customError||e.validity.rangeOverflow||
         e.validity.rangeUnderflow||e.validity.patternMismatch||e.validity.typeMismatch))||
         e.getAttribute('aria-invalid')==='true')continue;
    const value=String(e.value===undefined?e.textContent||'':e.value).trim(), n=norm(value);
    if(value.length>32||n&&!/^[+\-−]?(?:(?:[0-9][0-9.,]*|[.,][0-9]+)(?:[eE][+-]?[0-9]{1,2})?)$/.test(n))continue;
    const fieldId=safe(e.id);
    const key='native-field:'+tag+':'+(fieldId||type+':'+ordinal);
    const crop=n?(tag==='input'?nativeGlyphBox(e,value,r):rangeBox(e,value)):null;
    if(n&&!crop)continue;
    out.push({kind:'native-field',key,id:key,fieldId,tag,inputType:type,value,label,
              box:r,valueBox:crop,focused:e===document.activeElement});
  }
  return out;
}
"""


def _txt(value, n=88):
    if not isinstance(value, str) or len(value) > n * 3:
        return ""
    norm = " ".join(unicodedata.normalize("NFKC", value).split())
    return norm[:n] if norm and not SENSITIVE.search(norm) else ""


def _key(value):
    return value if isinstance(value,str) and ASCII_ID.fullmatch(value) else ""


def _number(value):
    """Compare numeric meaning, not the visual representation of a mirror."""
    if not isinstance(value,str) or not value or len(value)>32:
        return None
    s=unicodedata.normalize("NFKC",value).strip().replace("−","-")
    sign=""
    if s[:1] in ("+","-"):
        sign,s=s[0],s[1:]
    if "," in s:
        if "." in s:
            if re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3})+\.[0-9]{1,9}",s):
                s=s.replace(",","")
            elif re.fullmatch(r"[0-9]{1,3}(?:\.[0-9]{3})+,[0-9]{1,9}",s):
                s=s.replace(".","").replace(",",".")
            else:
                return None
        elif re.fullmatch(r"[0-9]{1,3}(?:,[0-9]{3}){2,}",s):
            s=s.replace(",","")
        else:
            # A single "1,234" is ambiguous between a decimal number and a
            # grouped integer. Rather than accidentally certify a mirror,
            # make ambiguous unmarked locale formatting a non-match.
            if re.fullmatch(r"[0-9]{1,3},[0-9]{3}",s) or not re.fullmatch(r"[0-9]*,[0-9]{1,9}",s):
                return None
            s=s.replace(",",".")
    if not NUMERIC.fullmatch(s):
        return None
    try:
        value=Decimal(sign+s)
        if not value.is_finite() or abs(value)>Decimal("1e12") or (value and abs(value)<Decimal("1e-9")):
            return None
        return value
    except (InvalidOperation, OverflowError, ValueError):
        return None


def _box(value):
    if (not isinstance(value,(list,tuple)) or len(value)!=4 or
        not all(type(v) in (int,float) and math.isfinite(v) for v in value)):
        return None
    x,y,w,h=value
    if not (0<=x<W and 0<=y<H and w>=3 and h>=4 and x+w<=W+.2 and y+h<=H+.2):
        return None
    return tuple(value)


def _in(a,b):
    return (a[0]-.25<=b[0] and a[1]-.25<=b[1] and
            a[0]+a[2]+.25>=b[0]+b[2] and a[1]+a[3]+.25>=b[1]+b[3])


def _record(item):
    if not isinstance(item,dict) or item.get("kind")!="native-field":
        return None
    key=_key(item.get("key") or item.get("id"))
    box=_box(item.get("box"))
    value_box=_box(item.get("valueBox"))
    tag=item.get("tag")
    typ=item.get("inputType")
    label=_txt(item.get("label"))
    fid=_key(item.get("fieldId"))
    value=item.get("value")
    if not (key and box and tag in KINDS and (typ in ("number","text") if tag=="input" else typ=="output")):
        return None
    # Defense in depth: do not accept a caller-supplied number on a field that
    # was labelled as a credential, private identifier, or secret.
    hints=" ".join(s for s in (key,fid,item.get("label"),item.get("name")) if isinstance(s,str))
    if SENSITIVE.search(hints) or item.get("error") or item.get("blocked"):
        return None
    if not isinstance(value,str) or len(value)>32 or value!=value.strip():
        return None
    number=_number(value)
    if value and (number is None or not value_box or not _in(box,value_box)):
        return None
    return dict(key=key,box=box,valueBox=value_box,tag=tag,inputType=typ,label=label,
                fieldId=fid,value=value,number=number,focused=item.get("focused") is True)


def _fields(items):
    if not isinstance(items,list):
        return {}
    out={};duplicate=set()
    for item in items[:60]:
        f=_record(item)
        if not f:
            continue
        k=f["key"]
        if k in out:
            duplicate.add(k)
        out[k]=f
    for k in duplicate:
        out.pop(k,None)
    return out


def _fingerprint(field):
    return hashlib.sha256((field["key"]+"\x1f"+field["tag"]+"\x1f"+field["value"]).encode("utf-8")).hexdigest()


def state_at(records, evidence):
    """Return the native field's stable value signature, not a pass/fail alone."""
    try:
        info=evidence.get("surface",evidence)
        if info.get("kind")!="native-field":
            return None
        field=_fields(records).get(info.get("key"))
        return _fingerprint(field) if field and not field["focused"] else None
    except (AttributeError,TypeError,ValueError):
        return None


def _same_box(a,b,delta=3.5):
    return bool(a and b and all(abs(u-v)<=delta for u,v in zip(a,b)))


def _same_field(a,b):
    return (
        a["key"]==b["key"] and a["tag"]==b["tag"] and
        a["inputType"]==b["inputType"] and a["label"]==b["label"] and
        a["fieldId"]==b["fieldId"] and _same_box(a["box"],b["box"])
    )


def _overlap(a,b):
    x,y,w,h=a;u,v,p,q=b
    i=max(0,min(x+w,u+p)-max(x,u))*max(0,min(y+h,v+q)-max(y,v))
    return i/max(1,min(w*h,p*q))


def _probe_plan(plan):
    if not isinstance(plan,list) or not 1<=len(plan)<=5:
        return None
    fills=[]
    touched=[]
    for p in plan:
        if not isinstance(p,dict) or not isinstance(p.get("row"),dict):
            return None
        r=p["row"]
        b=_box(r.get("box"))
        rid=_key(r.get("id") or r.get("fieldId"))
        if not b:
            return None
        touched.append((rid,b))
        value=p.get("value",p.get("probe"))
        if p.get("op")=="fill":
            number=_number(value)
            label=_txt(r.get("label") or r.get("text"))
            if number is None or SENSITIVE.search(str(r.get("label",""))+" "+rid):
                return None
            fills.append((r,number,value,b,label))
        elif p.get("op") not in ("click","press","key","select","enter","choose"):
            return None
    return (fills[0],touched) if len(fills)==1 else None


def _source(records, row, box, number, label):
    rid=_key(row.get("id") or row.get("fieldId"))
    typ=row.get("type")
    matches=[]
    for v in records.values():
        if (v["tag"]!="input" or (typ in ("text","number") and v["inputType"]!=typ) or
                not _same_box(v["box"],box,5.5) or v["number"]!=number):
            continue
        if rid and v["fieldId"]!=rid:
            continue
        if not rid and label and v["label"] and label!=v["label"]:
            continue
        matches.append(v)
    return matches[0] if len(matches)==1 else None


def _slots(run):
    s=run.get("surfaces")
    return [_fields(v) for v in s] if isinstance(s,list) and len(s)==3 else None


def _alternate(run):
    event=run.get("alternate")
    if not isinstance(event,dict):
        return None
    probe=event.get("probe")
    number=_number(probe)
    states=event.get("surfaces")
    if number is None or not isinstance(states,list) or len(states)!=2:
        return None
    return number,probe,[_fields(v) for v in states]


def _timed(run):
    f=run.get("surfaceFrames")
    if f is None:
        all_frames=run.get("frames",[])
        if not isinstance(all_frames,(list,tuple)) or len(all_frames)<3:
            return None
        f=[all_frames[0],all_frames[-2],all_frames[-1]]
    if not isinstance(f,(tuple,list)) or len(f)!=3 or not all(
        isinstance(p,(tuple,list)) and len(p)==2 for p in f
    ):
        return None
    t=[p[0] for p in f]
    if (not all(type(v) in (int,float) and math.isfinite(v) for v in t) or
        not (t[0]+.12<t[1] and t[1]+.16<t[2])):
        return None
    return [p[1] for p in f]


def _decode_native(data):
    from PIL import Image
    if not isinstance(data,bytes) or not 30<=len(data)<=5_000_000:
        return None
    try:
        with Image.open(io.BytesIO(data)) as image:
            if image.format not in {"JPEG","PNG"} or image.size!=(W,H):
                return None
            return image.convert("L")
    except OSError:
        return None


def _cover(values,field):
    boxes=[v for v in values if v]
    if not boxes:
        return None
    x,y,w,h=field
    lo=max(x+1,min(t[0] for t in boxes)-1.5)
    top=max(y+1,min(t[1] for t in boxes)-1.8)
    hi=min(x+w-1,max(t[0]+t[2] for t in boxes)+1.5)
    bottom=min(y+h-1,max(t[1]+t[3] for t in boxes)+1.8)
    return (lo,top,hi-lo,bottom-top) if hi-lo>=6 and bottom-top>=6 else None


def _ink(image,area):
    from PIL import Image,ImageDraw
    x,y,w,h=area
    crop=image.crop((round(x),round(y),round(x+w),round(y+h))).resize(GLYPH_SIZE,Image.Resampling.BICUBIC)
    margin=[]
    width,height=GLYPH_SIZE
    for edge in (crop.crop((0,0,width,3)),crop.crop((0,height-3,width,height)),
                 crop.crop((0,3,3,height-3)),crop.crop((width-3,3,width,height-3))):
        margin.extend(edge.tobytes())
    margin.sort()
    backdrop=margin[len(margin)//2]
    hist=crop.histogram()
    def quantile(r):
        mark=width*height*r
        n=0
        for i,c in enumerate(hist):
            n+=c
            if n>=mark:
                return i
        return 255
    extent=max(abs(quantile(.02)-backdrop),abs(quantile(.98)-backdrop))
    if extent<30:
        return Image.new("L",GLYPH_SIZE)
    limit=max(28,extent*.48)
    mask=crop.point(lambda n:255 if abs(n-backdrop)>=limit else 0)
    # Remove focus/caret/neighboring border at the very edge of the crop.
    ImageDraw.Draw(mask).rectangle((0,0,width-1,height-1),outline=0,width=3)
    return mask


def _count(mask):
    return mask.histogram()[-1]


def _native_marks(decoded,area):
    from PIL import ImageChops
    negative,one,two=[[_ink(im,area) for im in frames] for frames in decoded]
    dn=ImageChops.lighter(ImageChops.difference(negative[0],negative[1]),ImageChops.difference(negative[0],negative[2]))
    signs=[]
    for v in (one,two):
        changed=ImageChops.darker(ImageChops.difference(v[0],v[1]),ImageChops.difference(v[0],v[2]))
        signs.append(changed)
    common=ImageChops.subtract(ImageChops.darker(signs[0],signs[1]),dn)
    n=_count(common)
    extent=max(_count(one[-1]),_count(two[-1]),_count(one[0]),_count(two[0]))
    if n<24 or n<extent*.065 or not common.getbbox() or min(_count(one[-1]),_count(two[-1]))<24:
        return n,None
    if max(_count(ImageChops.difference(a,b)) for a,b in
            ((one[1],one[2]),(two[1],two[2]),(one[2],two[2]),(one[0],two[0])))>max(36,n*.17):
        return n,None
    dx,dy,rx,by=common.getbbox()
    if rx-dx<5 or by-dy<5:
        return n,None
    x,y,w,h=area
    gw,gh=GLYPH_SIZE
    return n,(x+dx/gw*w,y+dy/gh*h,(rx-dx)/gw*w,(by-dy)/gh*h)


def _norm(box):
    x,y,w,h=box
    return [round(v,6) for v in ((x+w/2)/W,(y+h/2)/H,w/W,h/H)]


def verify_fields(negative,one,two,plan):
    """Return (a native result proof, pixels) or (None, witnessed pixels).

    Main and alternate post-action reads are checked in both independent runs.
    The six primary post/baseline reads and three negative reads must refer to
    the same field. The visual check is separate from the native value read.
    """
    try:
        policy=_probe_plan(plan)
        if not policy:
            return None,0
        (row,number,probe,source_box,source_label),touched=policy
        n,a,b=[_slots(r) for r in (negative,one,two)]
        if not n or not a or not b:
            return None,0
        p1,p2=(_alternate(r) for r in (one,two))
        if not p1 or not p2 or p1[0]!=p2[0] or p1[0]==number:
            return None,0
        alt=p1[0]
        actual_source=[_source(q,row,source_box,number,source_label) for q in (a[1],a[2],b[1],b[2])]
        alt_source=[_source(q,row,source_box,alt,source_label) for q in (*p1[2],*p2[2])]
        if not all(actual_source+alt_source):
            return None,0
        input_field=actual_source[0]
        if not all(_same_field(input_field,other) for other in actual_source+alt_source):
            return None,0
        source_key=input_field["key"]
        # Primary and alternate must see the identical native field, not an
        # adjacent text decoration or different controls after re-rendering.
        permanent=set.intersection(*(set(z) for z in (*n,*a,*b,*p1[2],*p2[2])))
        sources=[_timed(r) for r in (negative,one,two)]
        if not all(sources):
            return None,0
        images=None
        best=0
        for k in sorted(permanent):
            if k==source_key:
                continue
            prior=a[0][k]
            actual=a[2][k]
            alt_actual=p1[2][-1][k]
            all_fields=[z[k] for z in (*n,*a,*b,*p1[2],*p2[2])]
            same_action=any((rid and rid==actual["fieldId"]) or _overlap(box,actual["box"])>.52
                            for rid,box in touched)
            if (same_action or any(v["focused"] for v in all_fields) or
                    not all(_same_field(prior,v) for v in all_fields)):
                continue
            if any(z[k]["value"]!=prior["value"] for z in (*n,b[0])):
                continue
            if any(z[k]["value"]!=actual["value"] for z in (a[1],b[1],b[2])):
                continue
            if any(z[k]["value"]!=alt_actual["value"] for z in (p1[2][0],*p2[2])):
                continue
            before=prior["number"];final=actual["number"];other=alt_actual["number"]
            if (final is None or other is None or final in (before,number) or other in (before,alt,final)
                    or not actual["valueBox"] or not alt_actual["valueBox"]):
                continue
            field_area=_cover([z[k]["valueBox"] for z in (*n,*a,*b)],actual["box"])
            if field_area is None:
                continue
            if images is None:
                images=[[_decode_native(v) for v in group] for group in sources]
                if any(i is None for group in images for i in group):
                    return None,0
            pixels,region=_native_marks(images,field_area)
            best=max(best,pixels)
            if not region:
                continue
            roi=_norm(actual["valueBox"])
            reading=actual["value"]
            proof={
                "ok":True,"kind":"native-field","matched":[reading],"claim":reading,
                "region":_norm(region),"effect":_norm(region),"targetROI":roi,"resultROI":roi,
                "pixels":pixels,"independentReplays":2,"negativeExcluded":True,
                "reason":"same_untouched_native_value_and_distinct_numeric_probe_replay",
                "surface":{
                    "kind":"native-field","key":k,"id":k,
                    "fieldLabel":actual["label"],"literalText":True,"inputKey":source_key,
                    "beforeSig":_fingerprint(prior),"afterSig":_fingerprint(actual),
                    "before":{"value":prior["value"]},
                    "after":{"value":reading},
                    "mainProbe":probe,"alternateProbe":p1[1],"alternateValue":alt_actual["value"],
                    "alternateWitness":"native_numeric_value_in_two_independent_replays",
                    "alternatePixelsCompared":False,
                },
            }
            return proof,pixels
        return None,best
    except (AttributeError,IndexError,TypeError,ValueError,OSError,OverflowError,InvalidOperation):
        return None,0
