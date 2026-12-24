"""Auditable scoped inventory result, for one explicitly bundled sample pair.

Pure decision over captured observations/frames from the isolated runner.
A visible new card alone only proves an in-session appearance, never persistence.
"""
from __future__ import annotations

import hashlib
import json

from backend.cinema.surface_proof import _box,_contains,_near,_norm,_union,_frames,_open_jpeg,_edge_patch,_count

SAMPLES={"DEMO-042":"Amber notebook","DEMO-087":"Cedar sketchpad"}
KIND="inventory"
OBSERVE_JS=r"""() => {
  // Fixed public sample marker, not arbitrary user data or a full DOM scrape.
  const pairs=new Map([["DEMO-042","Amber notebook"],["DEMO-087","Cedar sketchpad"]]);
  const shape='tr,[role="row"],li,[role="listitem"],article,[role="article"],dd,[data-item-id],[data-product-id],[data-sku]';
  const omit='input,textarea,select,option,button,[role="button"],[role="textbox"],[role="combobox"],[role="status"],[role="alert"],[role="tooltip"],[role="log"],[role="dialog"],[role="alertdialog"],[aria-live],dialog,form,[contenteditable]:not([contenteditable="false"]),script,style,template';
  const qty='(?:in stock|stock quantity|on hand|inventory quantity|stock|quantity|qty\.?|units available|\u5e93\u5b58(?:\u6570\u91cf)?|\u6570\u91cf|\u4ef6\u6570|\u5eab\u5b58(?:\u6570\u91cf)?|\u5728\u5eab|existencias|cantidad|unidades|stock disponible|jumlah stok|stok tersedia|jumlah|stok|unit|quantit\u00e9|quantidade|lagerbestand)';
  const q=new RegExp('^'+qty+'\\s*[:\uff1a=]?\\s*([0-9]{1,4})(?:\\s*(?:units|items|unit|\u4ef6|\u4e2a))?$','i');
  const qlabel=new RegExp('^'+qty+'\\s*[:\uff1a=]?$','i');
  const codeRE=/^(?:(?:sku|product code|item code|kode barang|kode item|\u7f16\u7801|\u8d27\u53f7|\u5546\u54c1\u7f16\u7801)\s*[:\uff1a=]\s*)?(DEMO-042|DEMO-087)$/i;
  const nameRE=/^(?:(?:name|product name|item name|nama barang|nama item|\u540d\u79f0|\u5546\u54c1\u540d\u79f0)\s*[:\uff1a=]\s*)?(Amber notebook|Cedar sketchpad)$/i;
  const tidy=t=>t.trim().replace(/\s+/g,' ');
  function rbox(r){
    return r && [r.x,r.y,r.width,r.height].every(Number.isFinite) &&
      r.width>=5 && r.height>=8 && r.x>=0 && r.y>=0 &&
      r.right<=innerWidth+.1 && r.bottom<=innerHeight+.1
      ? [r.x,r.y,r.width,r.height].map(x=>Math.round(x*10)/10) : null;
  }
  function blocked(el, until){
    for(let p=el,n=0;p && n<28;p=p.parentElement,n++){
      const style=getComputedStyle(p);
      if(p.hidden||p.ariaHidden==="true"||style.visibility!=="visible"||style.display==="none"||
         Number(style.opacity)<.75||style.filter!=="none") return true;
      if(p===until)return false;
    }
    return true;
  }
  const headings='h2,h3,h4,h5,h6,[role="heading"],strong';
  const panelFacts=new WeakMap();
  function panelPair(panel, semantic){
    if(panelFacts.has(panel))return panelFacts.get(panel);
    let found=null;
    try {
      const box=rbox(panel.getBoundingClientRect());
      if(!box||box[2]>innerWidth*.82||box[3]>260||box[2]*box[3]>innerWidth*innerHeight*.23||
         panel.children.length<2||panel.children.length>16||
         (!semantic&&!panel.querySelector(headings)))return null;
      const w=document.createTreeWalker(panel,NodeFilter.SHOW_TEXT);
      const codes=[], names=[];
      let n,steps=0;
      while((n=w.nextNode())){
        if(++steps>100)return null;
        if(n.length>120||!n.parentElement||n.parentElement.closest(omit))continue;
        const txt=tidy(n.data), c=codeRE.exec(txt), t=nameRE.exec(txt);
        if((c||t)&&blocked(n.parentElement,panel))continue;
        const heading=n.parentElement.closest(headings);
        const emphasized=!!heading&&panel.contains(heading);
        if(c)codes.push([n.parentElement,c[1],emphasized]);
        if(t)names.push([n.parentElement,t[1],emphasized]);
      }
      if(codes.length!==1||names.length!==1||pairs.get(codes[0][1])!==names[0][1]||
         !markerBranches(codes[0][0],names[0][0],panel))return null;
      // A plain name is sufficiently scoped only when an emphasized code
      // shares this panel with the independently qualified native stepper.
      if(!semantic&&!names[0][2]&&(!codes[0][2]||!stepper(panel)))return null;
      found=[codes[0][1],names[0][1]];
      return found;
    } finally { panelFacts.set(panel,found); }
  }
  const stepFacts=new WeakMap();
  const countPattern=/^(?:0|[1-9][0-9]{0,3})$/;
  function alignedStepper(m,c,p){
    const right=b=>b[0]+b[2], middle=b=>b[1]+b[3]*.5;
    return right(m)<=c[0]+.5 && right(c)<=p[0]+.5 &&
      c[0]-right(m)<=48 && p[0]-right(c)<=48 && right(p)-m[0]<=195 &&
      Math.max(Math.abs(middle(m)-middle(c)),Math.abs(middle(p)-middle(c)))<=10;
  }
  function stepper(panel){
    if(stepFacts.has(panel))return stepFacts.get(panel);
    let answer=null;
    try {
      const area=rbox(panel.getBoundingClientRect());
      if(!area)return null;
      const controls=panel.querySelectorAll('button');
      if(controls.length<2||controls.length>14)return null;
      const marks={minus:[],plus:[]};
      for(const btn of controls){
        const mark=tidy(btn.innerText||"");
        const bucket=mark==="+"?"plus":mark==="-"||mark==="\u2212"?"minus":null;
        if(!bucket||btn.form||btn.hasAttribute('formaction')||btn.hasAttribute('aria-haspopup')||
            btn.parentElement?.closest(omit)||blocked(btn,document.body))continue;
        const box=rbox(btn.getBoundingClientRect());
        if(!box||box[2]>64||box[3]>64)continue;
        const hit=document.elementFromPoint(box[0]+box[2]*.5,box[1]+box[3]*.5);
        if(!hit||!btn.contains(hit))continue;
        marks[bucket].push({el:btn,box});
      }
      if(marks.minus.length!==1||marks.plus.length!==1)return null;
      const m=marks.minus[0], p=marks.plus[0], w=document.createTreeWalker(panel,NodeFilter.SHOW_TEXT);
      let node,examined=0,options=[];
      while((node=w.nextNode())){
        if(++examined>110)return null;
        if(node.length>10||!node.parentElement)continue;
        const n=tidy(node.data);
        if(!countPattern.test(n))continue;
        const c=glyph(node,n,panel);
        if(!c||!alignedStepper(m.box,c,p.box))continue;
        const el=node.parentElement;
        let belong=false;
        for(let branch=m.el.parentElement,i=0;branch&&i<3;branch=branch.parentElement,i++){
          if(!panel.contains(branch))break;
          if(!branch.contains(p.el)||!branch.contains(el))continue;
          const box=rbox(branch.getBoundingClientRect());
          belong=!!box&&box[2]<=220&&box[3]<=92&&distinct(m.el,p.el,branch)&&
                 distinct(m.el,el,branch)&&distinct(el,p.el,branch);
          break;
        }
        if(belong)options.push({el,rect:c,value:n});
      }
      if(options.length===1)answer=options[0];
      return answer;
    } finally { stepFacts.set(panel,answer); }
  }
  function shell(p){
    return p===document.body||p===document.documentElement||
      p.matches('main,[role="main"],[role="application"],[role="document"],[role="region"]');
  }
  function scope(el, code, name){
    // First admitted marker panel wins unless an immediate (at most two)
    // equally bounded ancestor additionally holds a unique native stepper.
    for(let p=el.parentElement,n=0;p&&n<8;p=p.parentElement,n++){
      if(shell(p)||p.closest(omit))return null;
      const sem=p.matches(shape);
      if(!sem&&!p.matches('div,section'))continue;
      const pair=panelPair(p,sem);
      if(!pair||(code&&code!==pair[0])||(name&&name!==pair[1]))continue;
      if(stepper(p))return p;
      for(let up=p.parentElement,i=0;up&&i<2;up=up.parentElement,i++){
        if(shell(up)||up.closest(omit))break;
        const big=panelPair(up,up.matches(shape));
        if(big&&big[0]===pair[0]&&big[1]===pair[1]&&stepper(up))return up;
      }
      return p;
    }
    return null;
  }
  function glyph(node,part,owner){
    const host=node.parentElement;
    if(!host||host.closest(omit)||blocked(host,document.body))return null;
    const start=node.data.lastIndexOf(part);
    if(start<0)return null;
    const r=document.createRange();
    r.setStart(node,start);r.setEnd(node,start+part.length);
    const rects=r.getClientRects(), b=rbox(rects.length===1?rects[0]:null);
    if(!b)return null;
    let hits=0;
    for(const f of [.2,.5,.8]){
      const at=document.elementFromPoint(b[0]+b[2]*f,b[1]+b[3]*.5);
      if(at && owner.contains(at) && (host.contains(at) || at.contains(host)))hits++;
    }
    return hits>=2?b:null;
  }
  function distinct(a,b,root){
    const branch=x=>{while(x&&x.parentElement!==root)x=x.parentElement;return x;};
    return branch(a)!==branch(b)&&!!branch(a)&&!!branch(b);
  }
  function markerBranches(a,b,panel){
    if(a===b||a.contains(b)||b.contains(a))return false;
    for(let p=a.parentElement,n=0;p && n<4 && panel.contains(p);p=p.parentElement,n++){
      if(!p.contains(b))continue;
      if(!distinct(a,b,p)||p.children.length>12)return false;
      if(p===panel)return true;
      // A nested identity sub-panel may belong to the surrounding card only
      // if it is close and the surrounding card owns the verified stepper.
      let up=p.parentElement;
      for(let hop=0;up&&hop<2;up=up.parentElement,hop++)if(up===panel)return !!stepper(panel);
      return false;
    }
    return false;
  }
  const seen=new Map(), walker=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  let n, examined=0;
  while((n=walker.nextNode())){
    if(++examined>4200)return {cards:[],complete:false};
    if(n.length<1||n.length>120||!n.parentElement||n.parentElement.closest(omit))continue;
    const text=tidy(n.data);
    let code=codeRE.exec(text), name=nameRE.exec(text), amount=q.exec(text), isolated=false;
    if(!amount && /^[0-9]{1,4}$/.test(text)){
      const host=n.parentElement;
      const peer=host.previousElementSibling||host.parentElement?.previousElementSibling;
      if(peer && !peer.closest(omit)&&!blocked(peer,document.body)&&peer.childElementCount<=1&&qlabel.test(tidy(peer.textContent||""))){
        const pr=peer.getBoundingClientRect(), nr=host.getBoundingClientRect();
        if(pr.width>=8&&pr.height>=8&&Math.abs((pr.y+pr.height/2)-(nr.y+nr.height/2))<=22){amount=[text,text];isolated=true;}
      }
    }
    if(!code&&!name&&!amount)continue;
    const el=n.parentElement, row=scope(el,code&&code[1],name&&name[1]);
    if(!row||row===el||row.closest(omit)||!rbox(row.getBoundingClientRect()))continue;
    const box=rbox(row.getBoundingClientRect());
    if(box[2]>innerWidth*.82||box[3]>260||box[2]*box[3]>innerWidth*innerHeight*.23)continue;
    if(amount&&!code&&!name&&isolated&&blocked(el,document.body))continue;
    const value=code?code[1]:name?name[1]:amount[1];
    const rect=glyph(n,value,row);
    if(!rect)continue;
    if(!seen.has(row)){
      if(seen.size>=64)return {cards:[],complete:false};
      seen.set(row,{box,code:[],name:[],count:[]});
    }
    seen.get(row)[code?'code':name?'name':'count'].push({el,rect,value});
  }
  const cards=[];
  for(const [row,z] of seen){
    if(z.code.length===0&&z.name.length===0)continue;
    if(z.code.length!==1||z.name.length!==1||pairs.get(z.code[0].value)!==z.name[0].value||
       !markerBranches(z.code[0].el,z.name[0].el,row))return {cards:[],complete:false};
    const a=z.code[0], b=z.name[0];
    const card={code:a.value,name:b.value,box:z.box,codeBox:a.rect,nameBox:b.rect};
    const nativeStep=stepper(row);
    const stock=z.count.length===1?z.count[0]:null;
    const quantity=nativeStep&&stock?(nativeStep.el===stock.el&&nativeStep.value===stock.value?nativeStep:null):
                    nativeStep||stock;
    if(quantity && z.count.length<=1 && quantity.el!==a.el && quantity.el!==b.el){
      card.count=Number(quantity.value); card.countBox=quantity.rect;
    }
    cards.push(card);
  }
  return {cards,complete:true};
}"""


def _sig(key,count,present):
    value=json.dumps([KIND,key,present,count],ensure_ascii=True,separators=(",",":"))
    return hashlib.sha256(value.encode("ascii")).hexdigest()


def _id(code,name):
    return "inventory-"+hashlib.sha256((code+"\0"+name).encode("ascii")).hexdigest()[:20]


def _overlap(a,b):
    return max(a[0],b[0])<min(a[0]+a[2],b[0]+b[2]) and max(a[1],b[1])<min(a[1]+a[3],b[1]+b[3])


def _number(n):
    return type(n) is int and 0<=n<=9999


def _decode(snapshot,code,name):
    """(valid, card or None). Absence on truncated/ambiguous input never passes."""
    if type(snapshot) is not dict or snapshot.get("complete") is not True:return False,None
    rows=snapshot.get("cards")
    if type(rows) is not list or len(rows)>64:return False,None
    matches=[]
    for row in rows:
        if type(row) is not dict:return False,None
        if row.get("code")!=code or row.get("name")!=name:continue
        card=_box(row.get("box")); c=_box(row.get("codeBox")); n=_box(row.get("nameBox"))
        if (not card or not c or not n or not _contains(card,c) or not _contains(card,n) or
            _overlap(c,n) or card[2]*card[3]>368000 or card[3]>260 or min(c[2],n[2])<19 or min(c[3],n[3])<9):
            return False,None
        value=row.get("count"); q=_box(row.get("countBox"))
        if value is not None or row.get("countBox") is not None:
            if (not _number(value) or not q or min(q[2],q[3])<5 or q[3]<9 or not _contains(card,q) or
                _overlap(q,c) or _overlap(q,n)):
                return False,None
        matches.append(dict(box=card,codeBox=c,nameBox=n,count=value,countBox=q))
    if len(matches)>1:return False,None
    return True,matches[0] if matches else None


def state_at(records,evidence):
    """Return digest for an exact marker state or None for invalid/ambiguous input."""
    if type(evidence) is not dict:return None
    tag=evidence.get("surface",evidence)
    if type(tag) is not dict or tag.get("kind")!=KIND:return None
    code=tag.get("sampleCode");name=tag.get("sampleName")
    if not isinstance(code,str) or code not in SAMPLES or SAMPLES[code]!=name or tag.get("key")!=_id(code,name):return None
    valid,row=_decode(records,code,name)
    if not valid:return None
    return _sig(tag["key"],row["count"] if row else None,row is not None)


def _obs(run):
    q=run.get("inventory")
    return q if type(q) is list and len(q)==3 else None


def _pixels(run):
    f=run.get("inventoryFrames")
    return _frames({"surfaceFrames":f}) if f is not None else _frames(run)


def _same_image_set(patches, min_ink=48):
    from PIL import ImageChops
    counts=[_count(p) for p in patches]
    if min(counts)<min_ink or max(counts)>patches[0].width*patches[0].height*.68:return False
    ref=patches[0]
    return all(_count(ImageChops.difference(ref,p))<=max(52,int(max(counts)*.23)) for p in patches[1:])


def _text_patch(im,box):
    # Contrast and actual glyph edge morphology; no paint-only or empty crops.
    return _edge_patch(im,{"box":box,"kind":"glyph"})


def _joint(images,area):
    from PIL import ImageChops
    sets=[[_text_patch(im,area) for im in row] for row in images]
    def delta(row):
        return ImageChops.lighter(ImageChops.difference(row[0],row[1]),ImageChops.difference(row[0],row[2]))
    def stable(row):
        return ImageChops.darker(ImageChops.difference(row[0],row[1]),ImageChops.difference(row[0],row[2]))
    controls=delta(sets[0])
    ref=ImageChops.darker(stable(sets[1]),stable(sets[2]))
    retained=ImageChops.subtract(ref,controls)
    # Reject when matched hover/focus itself materially changed this exact glyph box.
    if _count(controls)>max(52,.28*_count(ref)):return 0
    return _count(retained)


def _numeric_raster(im,area):
    import numpy as np
    from backend.cinema.surface_proof import W,H
    x,y,w,h=area
    sx=im.width/W;sy=im.height/H
    r=(max(0,int(x*sx)-2),max(0,int(y*sy)-2),
       min(im.width,round((x+w)*sx)+2),min(im.height,round((y+h)*sy)+2))
    raw=np.asarray(im.convert("L").crop(r),dtype=np.int16)
    background=int(np.median(np.r_[raw[0],raw[-1],raw[:,0],raw[:,-1]]))
    return raw-background,background


def _register_same_glyph(ref,target):
    """Align repeated images of the SAME verified digit, at most one native pixel.

    Never align a before-digit to an after-digit. Position still has to agree
    in the browser DOM and same-state identity is independently established.
    """
    import numpy as np
    refmask=np.abs(ref)>=45
    best=(np.count_nonzero(refmask^(np.abs(target)>=45)),0,target)
    for dy in (-1,0,1):
        for dx in (-1,0,1):
            if not dx and not dy:continue
            moved=np.zeros_like(target)
            sy=max(0,-dy);ey=target.shape[0]-max(0,dy)
            sx=max(0,-dx);ex=target.shape[1]-max(0,dx)
            moved[sy+dy:ey+dy,sx+dx:ex+dx]=target[sy:ey,sx:ex]
            rank=(np.count_nonzero(refmask^(np.abs(moved)>=45)),abs(dx)+abs(dy))
            if rank<best[:2]:best=(*rank,moved)
    return best[2]


def _numeric_repeated(pictures,boxes):
    import numpy as np
    if len(pictures)!=len(boxes) or len(boxes)<3:return False
    samples=[_numeric_raster(im,box) for im,box in zip(pictures,boxes)]
    if len({q.shape for q,_ in samples})!=1 or max(v for _,v in samples)-min(v for _,v in samples)>22:return False
    ref=samples[0][0];mask=np.abs(ref)>=45
    if np.count_nonzero(mask)<10:return False
    for q,_ in samples[1:]:
        q=_register_same_glyph(ref,q)
        other=np.abs(q)>=45
        whole=mask|other;n=np.count_nonzero(whole)
        if np.count_nonzero(other)<10 or np.count_nonzero(mask^other)>max(7,.23*n):return False
        if float(np.abs(ref[whole]-q[whole]).mean())>17:return False
    return True


def _numeric_joint(images,area):
    """Verify a small native numeral without magnifying JPEG edge noise.

    The caller has already bound exact old/new digits to one native card and
    checked tightly aligned, visible glyphs. Here actual-size luminance and
    dark/light ink morphology supply the independent pixel witness.
    """
    import numpy as np
    _,_,w,h=area
    if not (5<=w<=110 and 9<=h<=75):return 0
    rows=[[_numeric_raster(im,area) for im in row] for row in images]
    if max(v for row in rows for _,v in row)-min(v for row in rows for _,v in row)>24:return 0
    base=rows[0][0][0]
    controls=[base]+[_register_same_glyph(base,item[0]) for item in rows[0][1:]]
    jitter=np.maximum(np.abs(controls[1]-base),np.abs(controls[2]-base))
    before_a,before_b=rows[1][0][0],rows[2][0][0]
    before_noise=np.maximum(np.abs(before_a-controls[0]),np.abs(before_b-controls[0]))
    jitter=np.maximum(jitter,before_noise)
    positives=[(row[0][0],item[0]) for row in rows[1:] for item in row[1:]]
    diffs=np.stack([q-p for p,q in positives])
    same_sign=np.all(diffs>0,axis=0)|np.all(diffs<0,axis=0)
    depth=np.min(np.abs(diffs),axis=0)
    changes=np.logical_and.reduce([(np.abs(p)>=45)!=(np.abs(q)>=45) for p,q in positives])
    core=same_sign & changes & (depth>=32) & (jitter<=np.maximum(12,depth*.32))
    if np.count_nonzero(np.abs(controls[0])>=45)<10 or any(np.count_nonzero(np.abs(q)>=45)<10 for _,q in positives):
        return 0
    return int(core.sum())


def _retained(run,signature,tag):
    a=run.get("inventoryRetained")
    return (type(a) is dict and a.get("sameOrigin") is True and a.get("freshDocument") is True and
            state_at(a.get("observation"),tag)==signature)


def verify(negative,one,two,plan):
    """Return (check or None, observed common glyph pixels), never infer saved."""
    try:
        if negative is one or negative is two or one is two:return None,0
        steps=plan if type(plan) is list else []
        source=plan if type(plan) is dict else steps[-1] if steps else {}
        spec=source.get("inventory")
        if type(spec) is not dict or not set(spec)<={"op","code","name","before","after","requireSaved"}:
            return None,0
        op,code,name=spec.get("op"),spec.get("code"),spec.get("name")
        old,new=spec.get("before"),spec.get("after")
        if (not isinstance(code,str) or code not in SAMPLES or SAMPLES[code]!=name or op not in {"add","quantity"} or
            ("requireSaved" in spec and type(spec.get("requireSaved")) is not bool) or
            (op=="add" and (old is not None or new is not None and not _number(new))) or
            (op=="quantity" and (not _number(old) or not _number(new) or old==new))):return None,0
        key=_id(code,name);tag={"kind":KIND,"key":key,"id":key,"sampleCode":code,"sampleName":name}
        runs=(negative,one,two); raw=[_obs(r) for r in runs]; encoded=[_pixels(r) for r in runs]
        if not all(raw) or not all(encoded):return None,0
        states=[[_decode(q,code,name) for q in series] for series in raw]
        if not all(valid for series in states for valid,_ in series):return None,0
        z,a,b=[[card for _,card in series] for series in states]
        before=z+[a[0],b[0]];after=a[1:]+b[1:]
        if not all(after):return None,0
        if op=="add" and any(before):return None,0
        if op=="quantity" and not all(x and x["count"]==old for x in before):return None,0
        expected=after[0]["count"] if op=="add" and new is None else new
        if any(x["count"]!=expected for x in after):return None,0
        target=a[-1];allcards=after if op=="add" else before+after
        terms=["box","codeBox","nameBox"]+(["countBox"] if expected is not None else [])
        for x in allcards:
            if any(not _near(x[k],target[k],4.0) for k in terms if k!="countBox"):return None,0
            if "countBox" in terms and (not x["countBox"] or abs(x["countBox"][1]-target["countBox"][1])>3.5 or
                 abs((x["countBox"][0]+x["countBox"][2]/2)-(target["countBox"][0]+target["countBox"][2]/2))>9):return None,0
        result_roi=_union([target["codeBox"],target["nameBox"]]+([target["countBox"]] if expected is not None else []),2)
        fields=[target["countBox"]] if op=="quantity" else [target["codeBox"],target["nameBox"]]
        controls=[_box(x) for x in source.get("controlBoxes",[])][:12]
        controls += [_box(r.get("box")) for s in steps if isinstance(s,dict) and isinstance((r:=s.get("row")),dict)
                     and r.get("tag",r.get("kind")) in {"button","input","textarea","select"}]
        if any(c and any(_overlap(c,w) for w in fields) for c in controls):return None,0
        images=[[_open_jpeg(f) for f in e] for e in encoded]
        positives=[images[i][j] for i in (1,2) for j in (1,2)]
        for field in terms[1:]:
            boxes=[m[field] for m in after]
            stable=(_numeric_repeated(positives,boxes) if field=="countBox" else
                    _same_image_set([_text_patch(im,box) for im,box in zip(positives,boxes)],min_ink=56))
            if not stable:return None,0
        if op=="quantity":
            zeros=[*images[0],images[1][0],images[2][0]]
            for field in terms[1:]:
                pictures=zeros+positives if field!="countBox" else zeros
                boxes=[m[field] for m in (allcards if field!="countBox" else before)]
                stable=(_numeric_repeated(pictures,boxes) if field=="countBox" else
                        _same_image_set([_text_patch(im,box) for im,box in zip(pictures,boxes)],min_ink=56))
                if not stable:return None,0
        # One 10px numeral is not a 122px word. Do not upsample compression
        # fluctuations into a matched control veto, or into an alleged result.
        parts=[_numeric_joint(images,r) if op=="quantity" else _joint(images,r) for r in fields]
        if any(v<32 for v in parts):return None,sum(parts)
        pixels=sum(parts)
        expected_sig=_sig(key,expected,True)
        initial_sig=_sig(key,old,op=="quantity")
        saved=all(_retained(run,expected_sig,tag) for run in (one,two))
        if spec.get("requireSaved") is True and not saved:return None,pixels
        if op=="add":
            claim=f"{name} ({code}) " + ("retained after reopening" if saved else "appeared in the inventory")
        else:
            claim=f"{name} stock: {old} -> {new}" + ("; retained after reopening" if saved else "")
        roi=_norm(result_roi)
        surface={**tag,"beforeSig":initial_sig,"afterSig":expected_sig,"scope":"retained" if saved else "in_session",
                 "evidence":"separate_native_item_code_and_name_with_matched_replays",
                 "before":{"present":op=="quantity","count":old},"after":{"present":True,"count":expected}}
        if op=="add" and saved and not _overlap(target["nameBox"],target["codeBox"]):
            # Only new native objects that survived two verified reopens can
            # qualify as terminal. Preserve actual separate result glyph boxes.
            surface.update(materializedRecord="retained-local-record/v1",literalText=False,resultROI=roi,
                           nativeNameROI=_norm(target["nameBox"]),nativeCodeROI=_norm(target["codeBox"]),
                           nativeNamePixels=int(parts[1]),nativeCodePixels=int(parts[0]))
        effect=_norm(_union(fields,2))
        return {"ok":True,"kind":KIND,"matched":[claim],"claim":claim,"surface":surface,
                "region":effect,"effect":effect,"resultROI":roi,"targetROI":roi,
                "pixels":pixels,"independentReplays":2,"negativeExcluded":True,"resultIsLiteralText":False},pixels
    except (AttributeError,TypeError,ValueError,IndexError,KeyError,OSError,OverflowError):
        return None,0
