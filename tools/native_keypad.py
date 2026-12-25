"""Bounded native keypad transport and verification for isolated local previews."""
from __future__ import annotations

import json
import math
import re
import secrets
import time
from hashlib import sha256

from tools import markup_proof as M
from tools.keypad_readout_reflow import bounded_reflow
from tools.numeric_panel_transport import Rejected, _locator

KIND = "native-local-keypad"
SCOPE = KIND + "/v1"
OP = "keypad_calculate"
TAG = "local-keypad"
INDEX = 69000
PROBES = ("keypad:add", "keypad:contrast")
KEYS = tuple("0123456789")
KEY = re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})")
URL = re.compile(r"https://preview\.invalid/(?!/)[^?#]{0,500}")
SAFE_SHOWN = re.compile(r"[0-9+\-*/. \u00d7\u00f7\u2212]{1,24}")
OBSERVE_JS = r"""
(freshMarker)=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||
    Math.abs(scrollX)>.35||Math.abs(scrollY)>.35||!document.body)return null;
 const exclude='form,nav,dialog,[role=dialog],a[href],pre,code,[hidden],[inert],[aria-hidden=true],[aria-disabled=true]';
 const badAttr=['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','command','commandfor','download'];
 const sensitive=/\b(?:password|passcode|otp|pin|token|credential|unlock|sign[ -]?in|log[ -]?in|billing|checkout|card number|bank account)\b/i;
 const norm=a=>String(a||'').trim().replace(/\s+/g,' ');
 const roles={'+':'+','-':'-','\u2212':'-','*':'*','\u00d7':'*','/':'/','\u00f7':'/','=':'='};
 function id(e){
  if(!e||e===document.body)return null;
  if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')){
   const all=document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]');
   return all.length===1&&all[0]===e?'id:'+e.id:null;
  }
  const p=[];
  for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<9;n=n.parentElement){
   const i=[...n.parentElement.children].indexOf(n);
   if(i<0||i>999)return null;
   p.unshift(i); if(n.parentElement===document.body)return 'dom:'+p.join('/');
  }
  return null;
 }
 function geometry(e,hit,owner=false,zero=false){
   const raw=e.getBoundingClientRect();
   // A visible calculator section may continue into a below-fold footer.
   // Keep only its viewport intersection; the individual keys and result
   // still use their complete, hit-tested, unclipped original rectangles.
   if(owner&&(raw.width>900||raw.height>1400))return null;
   const b=owner?{x:Math.max(0,raw.x),y:Math.max(0,raw.y),right:Math.min(1600,raw.right),
                  bottom:Math.min(1000,raw.bottom),
                  width:Math.min(1600,raw.right)-Math.max(0,raw.x),
                  height:Math.min(1000,raw.bottom)-Math.max(0,raw.y)}:raw;
   if(e.closest(exclude)||!(b.x>=0&&b.y>=0&&b.right<=1600&&b.bottom<=1000&&b.width>=(zero?0:5)&&b.height>=8))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
    const css=getComputedStyle(n);
    if(css.display==='none'||css.visibility!=='visible'||Number(css.opacity)<.8||
       css.filter!=='none'||css.contentVisibility==='hidden')return null;
    if(css.transform!=='none'){
     // Some real native keys translate a couple of pixels on hover. Only a
     // pure local translation on the same hit-tested button is permitted.
     if(n!==e||!hit||!(e instanceof HTMLButtonElement)||!/^matrix\(/.test(css.transform))return null;
     let m; try{m=new DOMMatrixReadOnly(css.transform)}catch(_){return null}
     if(!m.is2D||m.a!==1||m.b!==0||m.c!==0||m.d!==1||Math.abs(m.e)>.25||Math.abs(m.f)>2.2)return null;
    }
    if(n!==e&&/(hidden|clip|auto|scroll)/.test(css.overflowX+' '+css.overflowY)){
     const p=n.getBoundingClientRect(),x=p.x+n.clientLeft,y=p.y+n.clientTop;
     if(b.x<x-.15||b.y<y-.15||b.right>x+n.clientWidth+.15||b.bottom>y+n.clientHeight+.15)return null;
    }
   }
   if(hit&&![.32,.5,.68].every(f=>{
      const t=document.elementFromPoint(b.x+b.width*f,b.y+b.height*.5);
      return t&&e.contains(t);
   }))return null;
   return [b.x,b.y,b.width,b.height];
 }
 function button(e){
  const box=geometry(e,true),key=id(e),t=norm(e.innerText);
  const char=/^[0-9]$/.test(t)?t:roles[t];
  if(!box||!key||!char||e.form||e.matches(':disabled')||badAttr.some(n=>e.hasAttribute(n))||
     e.querySelector('a[href],input,textarea,select,button,[contenteditable]')||
     sensitive.test([e.id,e.name,e.title,e.getAttribute('aria-label')].join(' '))||
     // A physical equals key often spans multiple columns. Every digit
     // and arithmetic operator keeps its original tighter geometry.
     box[2]<14||box[3]<14||box[2]>(char==='='?520:220)||box[3]>120)return null;
  if(box[2]>220){
   const parent=e.parentElement, b=parent?.getBoundingClientRect();
   // A wide equals must be a genuine key spanning its own nearby grid.
   if(!b||getComputedStyle(parent).display!=='grid'||b.width>900||box[2]>.85*b.width||
      box[0]<b.left-.5||box[0]+box[2]>b.right+.5||
      !/^(?:=|equal|equals|calculate|calculate result)?$/i.test(norm(e.getAttribute('aria-label'))))return null;
  }
  return {token:char,key,box};
 }
 const nodes=[...document.querySelectorAll('button')];
 if(nodes.length>100||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]'))return null;
 const keys=new Map(),elements=[];
 for(const el of nodes){
  const k=button(el);
  if(k){if(keys.has(k.token))return null; keys.set(k.token,k);elements.push(el);}
 }
 if(!Array.from('0123456789+=').every(k=>keys.has(k)))return null;
 let root=elements[0]?.parentElement;
 while(root&&root!==document.body&&!elements.every(e=>root.contains(e)))root=root.parentElement;
 if(!root||root===document.body)return null;
 const read=['output','[role=status]','[id=display]','[id=result]','[id=readout]',
             'input[readonly]','[aria-label="Display" i]','[aria-label="Result" i]'].join(',');
 function displays(r){
   const out=[];
   for(const e of [...r.querySelectorAll(read)].slice(0,33)){
    if(e.closest('button,[role=button],form,[contenteditable],a[href]')||
       sensitive.test([e.id,e.getAttribute('aria-label'),e.getAttribute('name')].join(' ')))continue;
    if(e instanceof HTMLInputElement&&(!e.readOnly||e.form||
       !['text','number','tel'].includes(e.type)))continue;
    if(!(e instanceof HTMLInputElement)&&e.childElementCount!==0)continue;
    if(e.form||e.tabIndex>=0&&!(e instanceof HTMLInputElement))continue;
    const box=geometry(e,true),key=id(e);
    const s=norm(e instanceof HTMLInputElement?e.value:e.innerText);
    if(!box||!key||!/^[0-9+\-*/.\u00d7\u00f7\u2212 ]{1,24}$/.test(s)||box[2]>660||box[3]>185)continue;
    let readout={key,box,shown:s};
    // A right-aligned output may size its box to the real glyphs. Bind
    // their stable readout rail, not the initial width of the number zero.
    const rail=e.parentElement;
    if(!(e instanceof HTMLInputElement)&&rail&&/^(?:calculator )?(?:display|result|readout)$/i.test(norm(rail.getAttribute('aria-label')))){
      const frame=geometry(rail,false),style=getComputedStyle(rail),textStyle=getComputedStyle(e);
      const rk=id(rail),end=box[0]+box[2],padding=parseFloat(style.paddingRight);
      if(!frame||!rk||rk===key||!['right','end'].includes(textStyle.textAlign)||textStyle.direction!=='ltr'||
         style.display!=='flex'||style.flexDirection!=='column'||!['flex-end','end','flow-end'].includes(style.alignItems)||
         frame[2]<110||!Number.isFinite(padding)||padding<0||padding>35||
         Math.abs(end-(frame[0]+rail.clientLeft+rail.clientWidth-padding))>1.5)continue;
      const width=Math.min(288,frame[2]-padding-6);
      if(width<box[2]||end-width<frame[0])continue;
      const bounds=[end-width,box[1],width,box[3]];
      if([...rail.children].some(j=>{
        if(j===e)return false;
        const b=j.getBoundingClientRect(),z=getComputedStyle(j);
        return z.display!=='none'&&z.visibility==='visible'&&b.width>=4&&b.height>=4&&
             Math.min(b.right,end)-Math.max(b.left,bounds[0])>1&&
             Math.min(b.bottom,bounds[1]+bounds[3])-Math.max(b.top,bounds[1])>1;
      }))continue;
      readout={key,box:bounds,shown:s,rightRailKey:rk};
    }
    out.push(readout);
   }
   return out;
 }
 let outcomes=[];
 // Keypads often use one compact grid beside a readout inside their widget.
 for(let depth=0;depth<4&&root&&root!==document.body;depth++,root=root.parentElement){
   const box=geometry(root,false,true),key=id(root);
   if(!box||!key||box[2]>900||box[3]>950||
      root.querySelector('form,a[href],input:not([readonly]),textarea,select,[contenteditable]:not([contenteditable=false])'))continue;
   if(sensitive.test([document.title,root.id,root.getAttribute('aria-label')].join(' ')))return null;
   outcomes=displays(root);
   if(outcomes.length>1)return null;
   if(outcomes.length===1){
    const o=outcomes[0];
    if([...keys.values()].some(k=>Math.min(k.box[0]+k.box[2],o.box[0]+o.box[2])>Math.max(k.box[0],o.box[0])+1&&
                                Math.min(k.box[1]+k.box[3],o.box[1]+o.box[3])>Math.max(k.box[1],o.box[1])+1))return null;
    const expressions=[...root.querySelectorAll('[id=expression],[aria-label="Expression" i]')];
    if(expressions.length>1)return null;
    let expression=null, reflow=null;
    if(expressions.length){
      const e=expressions[0],b=geometry(e,true),k=id(e),s=norm(e.innerText);
      const resultNode=[...root.querySelectorAll(read)].find(n=>id(n)===o.key);
      const rail=e.parentElement, style=rail&&getComputedStyle(rail), g=rail&&geometry(rail,false);
      const shape=s===''?geometry(e,false,false,true):b;
      const r=resultNode&&geometry(resultNode,true), rk=rail&&id(rail);
      const end=g&&g[0]+rail.clientLeft+rail.clientWidth-parseFloat(style.paddingRight);
      if (freshMarker&&e.getAttribute('aria-label')?.trim().toLowerCase()==='expression'&&
          !(resultNode instanceof HTMLInputElement)&&resultNode?.parentElement===rail&&
          rail.children.length===2&&g&&rk&&k&&k!==o.key&&k!==rk&&rk!==o.key&&r&&shape&&
          e.childElementCount===0&&!e.closest('form,[contenteditable],button,a[href]')&&
          /^[0-9+\-*/.\u00d7\u00f7\u2212= ]{0,32}$/.test(s)&&
          (s===''?shape[2]<=1:shape[2]>=5)&&
          style.display==='flex'&&style.flexDirection==='column'&&['flex-end','end','flow-end'].includes(style.alignItems)&&
          [e,resultNode,rail].every(n=>{const c=getComputedStyle(n);return c.clipPath==='none'&&c.clip==='auto';})&&
          [e,resultNode].every(n=>{const c=getComputedStyle(n);return c.direction==='ltr'&&['right','end'].includes(c.textAlign);})&&
          Number.isFinite(end)&&Math.abs(shape[0]+shape[2]-end)<1&&Math.abs(r[0]+r[2]-end)<1&&
          g[2]>=140&&r[2]<=120&&shape[2]<=120&&shape[1]+shape[3]<r[1]) {
        const member='__studioCalculatorTextRailIdentity';
        if(!Object.hasOwn(document,member)){
          Object.defineProperty(document,member,{value:Object.freeze({marker:freshMarker,root,rail,
              expression:e,result:resultNode,keys:Object.freeze([...elements])})});
        }
        const identity=document[member];
        if(!identity||identity.root!==root||identity.rail!==rail||identity.expression!==e||
           identity.result!==resultNode||elements.some((node,i)=>node!==identity.keys[i])||
           elements.length!==identity.keys.length)return null;
        const facts=(d,q)=>({key:d,box:q,owner:key,matches:1,visible:true,clipped:false,anchor:'right'});
        reflow={marker:identity.marker,url:location.href,
                expression:{...facts(k,shape),shown:s},result:{...facts(o.key,r),shown:o.shown}};
        expression={key:k,box:[end-120,shape[1],120,shape[3]],shown:s};
        o.box=[end-120,r[1],120,r[3]];
      } else if(b&&k&&k!==o.key&&!e.childElementCount&&!e.closest('form,[contenteditable],button,a[href]')&&
          /^[0-9+\-*/.\u00d7\u00f7\u2212= ]{0,32}$/.test(s))expression={key:k,box:b,shown:s};
    }
    return {kind:'native-local-keypad',key,box,stamp:performance.timeOrigin,result:o,expression,reflow,keys:Object.fromEntries(keys)};
   }
 }
 return null;
}
"""
_CHECK = r"""(e,p)=>{
 const b=e.getBoundingClientRect(),h=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
 return location.href===p.url&&performance.timeOrigin===p.stamp&&
        e instanceof HTMLButtonElement&&e.isConnected&&h&&e.contains(h)&&
        e.innerText.trim()===p.glyph&&!e.form&&!e.matches(':disabled')&&
        !e.closest('form,nav,dialog,[role=dialog],[inert],[hidden],[aria-hidden=true],[aria-disabled=true],a[href]')&&
        !['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','command','commandfor','download'].some(x=>e.hasAttribute(x))&&
        [b.x,b.y,b.width,b.height].every((n,i)=>Math.abs(n-p.box[i])<2.5);
}"""
_NORMALIZE = str.maketrans({"\u00d7":"*", "\u2212":"-", "\u00f7":"/"})


def _valid_key(key):
    return isinstance(key, str) and KEY.fullmatch(key)


def _record(o):
    if isinstance(o, list):
        matching = [x for x in o if isinstance(x,dict) and x.get("kind")==KIND]
        o = matching[0] if len(matching) == 1 else None
    if not isinstance(o, dict) or o.get("kind")!=KIND or not _valid_key(o.get("key")):
        return None
    root = M._rect(o.get("box"))
    result, keys, stamp = (o.get(k) for k in ("result","keys","stamp"))
    if (not root or not isinstance(result,dict) or not isinstance(keys,dict) or
        not set((*KEYS,"+","=")).issubset(keys) or not set(keys)<=set((*KEYS,"+","-","*","/","=")) or
        type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0):
        return None
    expression=o.get('expression')
    all_states=[result,*keys.values()]+([expression] if expression is not None else [])
    identity={o["key"]}
    boxes=[]
    for value in all_states:
        if not isinstance(value,dict) or not _valid_key(value.get("key")) or value["key"] in identity:
            return None
        box=M._rect(value.get("box"))
        if not box or not M._inside(root,box) or any(M._overlaps(box,b) for b in boxes):
            return None
        identity.add(value["key"])
        boxes.append(box)
    rail=result.get("rightRailKey")
    if rail is not None and (not _valid_key(rail) or rail in identity or not 75<=result["box"][2]<=288):
        return None
    if any(value.get("token")!=token for token,value in keys.items()):
        return None
    if expression is not None and (not isinstance(expression.get('shown'),str) or not re.fullmatch(r'[0-9+\-*/.\u00d7\u00f7\u2212= ]{0,32}',expression['shown'])):return None
    shown=result.get("shown")
    if not isinstance(shown,str) or not SAFE_SHOWN.fullmatch(shown) or shown!=shown.strip():
        return None
    return o


def observe(page):
    """Read only the constrained local workspace. No arbitrary JS source."""
    if not isinstance(page.url,str) or not URL.fullmatch(page.url):
        return None
    return _record(page.evaluate(OBSERVE_JS,secrets.token_hex(16)))


def _shape(o):
    ordered=(o["key"],o["result"]["key"],(o.get("expression") or {}).get("key"),tuple(sorted((k,v["key"]) for k,v in o["keys"].items())))
    return ordered+(o["result"]["rightRailKey"],) if o["result"].get("rightRailKey") else ordered


def _near(a,b,n=3):
    return len(a)==len(b)==4 and all(abs(x-y)<=n for x,y in zip(a,b))


def _reflow_facts(o):
    r=o.get("reflow")
    if not isinstance(r,dict):
        return None
    return {**o,**r}


def _same_scope(a,b,*,independent=False):
    if a.get("reflow") or (b and b.get("reflow")):
        old,live=_reflow_facts(a),_reflow_facts(b) if b else None
        if not (old and live and _shape(a)==_shape(b)):
            return False
        if independent:
            # Equal cold structure but deliberately different Document identities.
            if old["marker"]==live["marker"] or old["stamp"]==live["stamp"] or live["url"]!=old["url"]:
                return False
            live={**live,"marker":old["marker"],"stamp":old["stamp"]}
        if not bounded_reflow(old,live,marker=old["marker"]):
            return False
    return bool(b and _shape(a)==_shape(b) and _near(a["box"],b["box"]) and
                all(_near(x["box"],b["keys"][k]["box"]) for k,x in a["keys"].items()) and
                _near(a["result"]["box"],b["result"]["box"]) and (not a.get("expression") or
                _near(a["expression"]["box"],b["expression"]["box"])))


def _tokens(s,probe):
    if probe==PROBES[0]:
        return ("2","+","3"),"5"
    if probe==PROBES[1]:
        return (("4","*","3") if "*" in s["keys"] else ("4","+","8")),"12"
    return None


def candidate_rows(page):
    o=observe(page)
    if not o or o["result"]["shown"]!="0":
        return []
    return [dict(i=INDEX,id=o["keys"]["="]["key"],keypadKey=o["key"],
                 label="Calculator keypad",tag=TAG,type="",hint="",box=o["keys"]["="]["box"],form=False)]


def _canonical(s):
    return s.translate(_NORMALIZE).replace(" ","")


def _ready(s,tokens,expected):
    raw=_canonical(s["result"]["shown"])
    return raw!=expected and raw in (tokens[-1],"".join(tokens))


def perform(page,row,probe,control=False,before_commit=None):
    """Cold 0, three bound physical clicks, then physical equals or hover."""
    if type(control) is not bool or not isinstance(row,dict):
        raise Rejected("keypad_bad_operation")
    url=page.url
    baseline=observe(page)
    if (not baseline or baseline["result"]["shown"]!="0" or row.get("keypadKey")!=baseline["key"] or
        row.get("id")!=baseline["keys"]["="]["key"] or row.get("tag")!=TAG or row.get("i")!=INDEX or
        not M._rect(row.get("box")) or not _near(row["box"],baseline["keys"]["="]["box"])):
        raise Rejected("keypad_not_bound_in_clean_session")
    plan=_tokens(baseline,probe)
    if plan is None:
        raise Rejected("keypad_wrong_probe")
    tokens,expected=plan
    stamp=baseline["stamp"]

    def current():
        o=observe(page)
        if page.url!=url or not _same_scope(baseline,o) or o["stamp"]!=stamp:
            raise Rejected("keypad_document_or_geometry_changed")
        return o

    def target(token):
        o=current()
        k=o["keys"][token]
        el=_locator(page,k["key"])
        glyph=el.inner_text(timeout=1100).strip()
        if len(glyph)!=1 or glyph.translate(_NORMALIZE)!=token or not el.evaluate(
            _CHECK,dict(url=url,stamp=stamp,glyph=glyph,box=k["box"])
        ):
            raise Rejected("keypad_real_button_identity_changed")
        return el,k

    setup=[]
    for i,token in enumerate(tokens):
        el,k=target(token)
        at=time.monotonic()
        el.click(timeout=1400)
        page.wait_for_timeout(120)
        live=current()
        shown=_canonical(live["result"]["shown"])
        expected_motion=(tokens[0],) if i==0 else (tokens[0],"".join(tokens[:2])) if i==1 else (tokens[-1],"".join(tokens))
        split_readout=(i==1 and shown=="0" and
                       _canonical((live.get("expression") or {}).get("shown",""))=="".join(tokens[:2]))
        if shown not in expected_motion and not split_readout:
            raise Rejected("keypad_setup_was_not_visible")
        setup.append(dict(label=token,probe=token,at=at,box=k["box"]))
    ready=current()
    if not _ready(ready,tokens,expected):
        raise Rejected("keypad_result_not_at_unevaluated_expression")
    if before_commit is not None:
        before_commit()
        if current()["result"]["shown"]!=ready["result"]["shown"]:
            raise Rejected("keypad_premature_result_changed_during_capture")
    equals,k=target("=")
    at=time.monotonic()
    if control:
        equals.hover(timeout=1400)
    else:
        equals.click(timeout=1400)
    current()
    return dict(key=baseline["key"],resultKey=baseline["result"]["key"],stamp=stamp,probe=probe,
                control=control,sameDocument=True,clicked=not control,initial=baseline,
                beforeCommit=ready,expected=expected,at=at,setup=setup,box=k["box"])


def _state(o):
    keys=(SCOPE,_shape(o),o["result"]["shown"])
    return sha256(json.dumps(keys,separators=(",",":"),ensure_ascii=True).encode("ascii")).hexdigest()


def state_at(records,surface):
    s=_record(records)
    if not s or not isinstance(surface,dict) or surface.get("scope")!=SCOPE:
        return None
    if s["key"]!=surface.get("key") or s["result"]["key"]!=surface.get("resultKey"):
        return None
    return _state(s)


def _glyph(crop):
    # Preserve glyph location (not size-normalized text). A one-digit result
    # can legitimately occupy only a small portion of a wide native display.
    from PIL import ImageDraw
    from statistics import median
    w,h=crop.size
    if w<7 or h<9:
        return None
    border=[crop.getpixel(p) for p in (
        (2,2),(w-3,2),(2,h-3),(w-3,h-3),(w//3,2),(2*w//3,h-3))]
    base=int(median(border))
    if sum(abs(x-base)<23 for x in border)<5:
        return None
    mask=crop.point(lambda x:255 if abs(x-base)>=55 else 0)
    ImageDraw.Draw(mask).rectangle((0,0,w-1,h-1),outline=0,width=3)
    bounds=mask.getbbox()
    paint=mask.histogram()[255]
    if not bounds or not 16<=paint<=.60*w*h or bounds[2]-bounds[0]<3 or bounds[3]-bounds[1]<6:
        return None
    return mask


def _checked(run,probe,key,control):
    states=run.get("surfaces")
    r=run.get("keypadReceipt")
    if (not isinstance(r,dict) or r.get("probe")!=probe or r.get("key")!=key or
        r.get("control") is not control or r.get("clicked") is not (not control) or
        r.get("sameDocument") is not True or type(r.get("at")) not in (int,float) or
        not math.isfinite(r["at"]) or not isinstance(states,list) or len(states)!=3):
        return None
    routing=run.get("intercepted") or run.get("routing") or {}
    if not isinstance(routing,dict) or any(v for k,v in routing.items() if k.startswith("blocked_") or k in ("asset_error","page_error")):
        return None
    old,early,final=(_record(s) for s in states)
    pre=_record(r.get("beforeCommit"))
    baseline=_record(r.get("initial"))
    if (not all((old,pre,early,final,baseline)) or old["key"]!=key or
        old["result"]["key"]!=r.get("resultKey") or
        not all(_same_scope(old,s) and s["stamp"]==r.get("stamp") for s in (old,baseline,pre,early,final)) or
        old["result"]["shown"]!="0" or _state(old)!=_state(baseline)):
        return None
    tokens,expected=_tokens(old,probe)
    if r.get("expected")!=expected or not _ready(pre,tokens,expected):
        return None
    setup=r.get("setup")
    if not isinstance(setup,list) or len(setup)!=3:
        return None
    last_at=0
    for entry,token in zip(setup,tokens):
        if (not isinstance(entry,dict) or entry.get("probe")!=token or
            type(entry.get("at")) not in (int,float) or not last_at<entry["at"]<r["at"] or
            not M._rect(entry.get("box")) or not _near(entry["box"],old["keys"][token]["box"])):
            return None
        last_at=entry["at"]
    shown=pre["result"]["shown"] if control else expected
    if early["result"]["shown"]!=shown or final["result"]["shown"]!=shown:
        return None
    images=M._frames(run)
    # The pre-equals JPEG is indispensable: total change from 0 could merely
    # depict operand entry or decorative focus, not completion by equals.
    pre_frame=run.get("keypadBeforeCommitFrame")
    if not isinstance(pre_frame,(tuple,list)) or len(pre_frame)!=2 or type(pre_frame[0]) not in (int,float) or not last_at<pre_frame[0]<r["at"]:
        return None
    pre_images=M._frames({"surfaceFrames":[pre_frame,(pre_frame[0]+1,pre_frame[1]),(pre_frame[0]+2,pre_frame[1])]})
    if not images or not pre_images:
        return None
    geometry=old["result"]["box"]
    crops=[M._crop(im,geometry) for im in [pre_images[0],images[-2],images[-1]]]
    masks=[_glyph(i) for i in crops]
    if not all(masks) or M._jaccard(masks[-2],masks[-1])<.85:
        return None
    delta=min(M._delta(crops[0],i) for i in crops[1:])
    if control:
        if M._jaccard(masks[0],masks[2])<.88:
            return None
    elif delta<12 or M._jaccard(masks[0],masks[2])>.87:
        return None
    return dict(old=old,pre=pre,final=final,expected=expected,tokens=tokens,delta=delta,masks=masks)


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1 or plan[0].get("op")!=OP:
        return None,0
    probe,key=plan[0].get("value"),plan[0].get("row",{}).get("keypadKey")
    if probe not in PROBES or not _valid_key(key):
        return None,0
    try:
        n,a,b=(_checked(r,probe,key,i==0) for i,r in enumerate((negative,one,two)))
        if (not all((n,a,b)) or len({x["old"]["stamp"] for x in (n,a,b)})!=3 or
            not all(_same_scope(a["old"],x["old"],independent=True) and x["tokens"]==a["tokens"] and
                    x["pre"]["result"]["shown"]==a["pre"]["result"]["shown"] for x in (n,b)) or
            min(a["delta"],b["delta"])<=n["delta"]+10 or
            M._jaccard(a["masks"][0],n["masks"][0])<.78 or
            M._jaccard(a["masks"][-1],b["masks"][-1])<.86):
            return None,0
    except (ValueError,OSError,AttributeError,TypeError,IndexError,KeyError):
        return None,0
    roi=M._roi([a["final"]["result"]["box"]])
    proof=dict(kind=KIND,scope=SCOPE,key=key,resultKey=a["final"]["result"]["key"],
               resultROI=roi,probe=probe,operation="".join(a["tokens"]),value=a["expected"],
               beforeSig=_state(a["old"]),afterSig=_state(a["final"]),
               literalText=True,independentPositiveReplays=2,hoverKeptPreEquals=True)
    return dict(matched=[a["expected"]],region=roi,targetROI=roi,pixels=a["delta"],surface=proof),a["delta"]


def paired_source_evidence(trial,surface):
    """Require two distinct tasks proven by the ordinary acquisition worker."""
    if not isinstance(trial,dict) or not isinstance(surface,dict) or surface.get("kind")!=KIND:
        return False
    bound={}
    rows=trial.get("evidence")
    if not isinstance(rows,list) or len(rows)!=2:return False
    for row in rows:
        record=row.get("surface") if isinstance(row,dict) else None
        if not isinstance(record,dict):return False
        probe=record.get("probe")
        if (probe not in PROBES or probe in bound or
            any(record.get(k)!=surface.get(k) for k in ("kind","scope","key","resultKey","beforeSig")) or
            record.get("hoverKeptPreEquals") is not True or record.get("independentPositiveReplays")!=2 or
            record.get("value")!=("5" if probe==PROBES[0] else "12") or row.get("matched")!=[record["value"]] or
            not re.fullmatch(r"[a-f0-9]{64}",str(row.get("sha256","")))):
            return False
        bound[probe]=row
    return (set(bound)==set(PROBES) and len({row["sha256"] for row in bound.values()})==2 and
            bound.get(surface.get("probe"),{}).get("surface",{}).get("afterSig")==surface.get("afterSig"))


def claim_replay(run,evidence):
    probe,key=evidence.get("probe"),evidence.get("key")
    if probe not in PROBES or not _valid_key(key):
        return None
    try:
        sample=_checked(run,probe,key,False)
    except (ValueError,OSError,AttributeError,TypeError,IndexError,KeyError):
        return None
    return _state(sample["final"]) if sample else None
