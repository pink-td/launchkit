"""Verify physical count-then-generate from a truly empty local color palette."""
from __future__ import annotations

import hashlib
import json
import re
import time
from urllib.parse import urlsplit

from tools import markup_proof as M
from tools import native_palette_proof as P
from tools.numeric_panel_transport import Rejected, _locator

OP='empty_palette_generate'
SLOT=69100
TAG='local-empty-palette'
KIND='native-empty-palette'
SCOPE='native-empty-palette/numeric-generate-v1'
PROBES={'palette:count-four':4,'palette:count-six':6}
_SCAN=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||window!==top||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||scrollX!==0||scrollY!==0||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]'))return null;
 const hidden='form,dialog,[role=dialog],nav,a[href],[hidden],[inert],[aria-hidden=true],[aria-disabled=true],[contenteditable=true]';
 const unsafe=/\b(password|account|login|upload|download|export|payment|credit card|copy|gradient|theme)\b/i;
 const attrs=['form','formaction','formmethod','formtarget','formnovalidate','formenctype','href','target','download','popovertarget','command','commandfor'];
 const norm=x=>String(x||'').trim().replace(/\s+/g,' ');
 const heading=/^(?:color|colour)?\s*palette(?: (?:generator|maker|builder|designer|studio))?$/i;
 const count=/^(?:(?:enter|choose|set) (?:the )?)?(?:number of (?:colors|colours|swatches)|(?:palette|colou?r|swatch) (?:size|count))$/i;
 const gen=/^generate(?: (?:the |a )?(?:(?:colou?rs?|swatches)(?: palette)?|palette))?$/i;
 function key(e){
   if(!e)return null;
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
   const out=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&out.length<9;n=n.parentElement){
     const i=[...n.parentElement.children].indexOf(n);
     if(i<0||i>999)return null;
     out.unshift(i);if(n.parentElement===document.body)return 'dom:'+out.join('/');
   }
   return null;
 }
 function shown(e){
   if(!e?.isConnected||e.closest(hidden))return false;
   for(let p=e;p&&p!==document.documentElement;p=p.parentElement){
     const s=getComputedStyle(p);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<(p===e&&e instanceof HTMLButtonElement&&
        gen.test(norm(e.innerText))&&e.matches(':hover')?.84:.9)||s.transform!=='none'||
        s.filter!=='none'||s.mixBlendMode!=='normal'||s.contentVisibility==='hidden')return false;
   }
   return true;
 }
 function owned(e,x,y){const h=document.elementFromPoint(x,y);return !!h&&(h===e||e.contains(h));}
 function rect(e,hit=false,allowEmpty=false){
   if(!shown(e))return null;
   const r=e.getBoundingClientRect();
   if(r.x<0||r.y<0||r.right>1600||r.bottom>1000||r.width<14||r.height<(allowEmpty?0:10))return null;
   for(let p=e.parentElement;p&&p!==document.documentElement;p=p.parentElement){
     const s=getComputedStyle(p);
     if(/(hidden|clip|scroll|auto)/.test(s.overflowX+' '+s.overflowY)){
       const b=p.getBoundingClientRect(),x=b.x+p.clientLeft,y=b.y+p.clientTop;
       if(r.x<x-.25||r.y<y-.25||r.right>x+p.clientWidth+.25||r.bottom>y+p.clientHeight+.25)return null;
     }
   }
   if(hit&&![.24,.50,.76].every(f=>owned(e,r.x+r.width*f,r.y+r.height/2)))return null;
   return [r.x,r.y,r.width,r.height];
 }
 function name(e){return norm(e.getAttribute('aria-label')||Array.from(e.labels||[]).filter(shown).map(l=>l.innerText).join(' ')||
                  e.getAttribute('title')||e.getAttribute('placeholder')||e.innerText);}
 function isSafe(e){return !e.form&&!e.disabled&&key(e)&&rect(e,true)&&!attrs.some(k=>e.hasAttribute(k))&&!unsafe.test(name(e));}
 const titles=[...document.querySelectorAll('h1,h2,[role=heading]')].filter(e=>heading.test(norm(e.innerText))&&rect(e));
 const ns=[...document.querySelectorAll('input[type=number]')].filter(e=>count.test(name(e))&&isSafe(e)&&!e.readOnly);
 if(titles.length!==1||ns.length!==1)return null;
 const input=ns[0], title=titles[0];
 const integer=v=>/^\d{1,2}$/.test(v)?Number(v):NaN;
 const min=integer(input.min),max=integer(input.max),step=integer(input.step||'1');
 if(!(min>=1&&min<=4&&max>=6&&max<=40&&step===1)||!input.validity.valid)return null;
 const potential=e=>/^(?:(?:generated|new|color|colour) )?palette(?: (?:grid|results?|swatches))?$/i.test(norm(e.getAttribute('aria-label')||e.id.replace(/[_-]+/g,' ')))||
                      /^(?:palette|palettegrid|paletteresult)$/i.test(e.id);
 let group,button,host;
 for(let r=input.parentElement,j=0;r&&r!==document.body&&j<6;r=r.parentElement,j++){
   if(!r.contains(title))continue;
   const gs=[...r.querySelectorAll('button')].filter(e=>gen.test(name(e))&&isSafe(e));
   const areas=[...r.querySelectorAll('section,div,ol,ul,[role=list],[role=grid]')].filter(e=>potential(e)&&key(e)&&rect(e,false,true));
   if(gs.length>1||areas.length>1)return null;
   if(gs.length!==1||areas.length!==1)continue;
   host=r;group=areas[0];button=gs[0];break;
 }
 if(!host||!key(host)||group.contains(input)||group.contains(button)||group.contains(title)||group.children.length>8||
    group.querySelector('input,textarea,select,iframe,object,a[href],form'))return null;
 const surface=rect(group,false,true);
 function inside(a,b){return a[0]>=b[0]-.2&&a[1]>=b[1]-.2&&a[0]+a[2]<=b[0]+b[2]+.2&&a[1]+a[3]<=b[1]+b[3]+.2;}
 function swatch(e){
   const b=rect(e),id=key(e);
   if(!id||!b||b[2]<26||b[3]<26||!inside(b,surface))return null;
   const style=getComputedStyle(e), c=style.backgroundColor.match(/^rgb\((\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})\)$/);
   if(!c||style.backgroundImage!=='none')return null;
   const rgb=c.slice(1).map(Number);
   const walk=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   let t,hits=[],seen=0;
   while(t=walk.nextNode()){
     if(++seen>25)return null;
     const text=t.nodeValue.trim(),p=t.parentElement;
     if(!/^#[a-f0-9]{6}$/i.test(text)||!shown(p)||p.closest('button,input,select,a[href]'))continue;
     const r=document.createRange(),i=t.nodeValue.indexOf(text);
     r.setStart(t,i);r.setEnd(t,i+text.length);
     const l=r.getBoundingClientRect(), q=[l.x,l.y,l.width,l.height];
     if(r.getClientRects().length!==1||l.width<20||l.height<9||!inside(q,b)||
        !owned(p,l.x+l.width/2,l.y+l.height/2))continue;
     hits.push({literal:text,q});
   }
   if(hits.length!==1)return null;
   const {literal,q}=hits[0], hex=literal.toLowerCase();
   if(rgb.map(x=>x.toString(16).padStart(2,'0')).join('')!==hex.slice(1))return null;
   for(const y of [.25,.45,.65,.78])for(const x of [.22,.43,.62,.78]){
     const d=16, i=b[0]+b[2]*x-d/2,j=b[1]+b[3]*y-d/2;
     const patch=[i,j,d,d];
     if(!inside(patch,b)||!(i+d+2<q[0]||q[0]+q[2]+2<i||j+d+2<q[1]||q[1]+q[3]+2<j))continue;
     if([[.2,.2],[.8,.2],[.5,.5],[.2,.8],[.8,.8]].every(([a,f])=>document.elementFromPoint(i+d*a,j+d*f)===e))
       return {key:id,hex,hexText:literal,rgb,box:b,labelBox:q,sampleBox:patch};
   }
   return null;
 }
 if(!group.children.length&&norm(group.textContent))return null;
 const entries=[...group.children].map(swatch);
 if(entries.some(x=>!x))return null;
 const x=rect(input,true),g=rect(button,true);
 if(!x||!g||surface[1]<Math.max(x[1]+x[3],g[1]+g[3])-2)return null;
 return {stamp:performance.timeOrigin,key:key(group),owner:key(host),box:surface,entries,
         count:{key:key(input),box:x,label:name(input),min,max,step,value:input.value},
         generate:{key:key(button),box:g,label:name(button)}};
}
"""

_CHECK=r"""(e,p)=>{
 const b=e.getBoundingClientRect(),t=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
 return location.href===p.url&&performance.timeOrigin===p.stamp&&e.isConnected&&t&&e.contains(t)&&
    !e.disabled&&!e.form&&!e.closest('form,dialog,[role=dialog],nav,a[href],[inert],[hidden]')&&
    !['form','formaction','formmethod','formtarget','download','popovertarget','command','commandfor'].some(a=>e.hasAttribute(a))&&
    [b.x,b.y,b.width,b.height].every((v,i)=>Math.abs(v-p.box[i])<3)&&
    (p.isButton ? e instanceof HTMLButtonElement :
      e instanceof HTMLInputElement&&e.type==='number'&&!e.readOnly&&+e.min===p.min&&+e.max===p.max);
}"""


def observe(page):
    u=urlsplit(page.url)
    if u.scheme!='https' or u.netloc!='preview.invalid' or u.query or u.fragment:
        return None
    o=page.evaluate(_SCAN)
    if (not isinstance(o,dict) or not M._rect(o['count']['box']) or not M._rect(o['generate']['box'])
            or not isinstance(o.get('entries'),list) or not all(M._rect(e['box']) for e in o['entries'])):
        return None
    return o


def _shape(o):
    return (o['key'],o['owner'],o['count']['key'],o['count']['label'],o['count']['min'],o['count']['max'],
            o['generate']['key'],o['generate']['label'])


def candidate_rows(page):
    o=observe(page)
    if not o or o['entries']:
        return []
    return [{'i':SLOT,'tag':TAG,'type':'','hint':'','id':o['generate']['key'],'label':'Generate palette',
             'box':o['generate']['box'],'emptyPaletteKey':o['key']}]


def _match(o,n):
    entries=o['entries']
    return (o['count']['value']==str(n) and len(entries)==n
        and len({e['key'] for e in entries})==n and len({e['hex'] for e in entries})>=2
        and all(all(not M._overlaps(e['box'],b['box']) for b in entries[:i]) for i,e in enumerate(entries)))


def perform(page,row,probe,control=False,checkpoint=None):
    n=PROBES.get(probe)
    initial=observe(page)
    present=candidate_rows(page) if initial else []
    if (not n or type(control) is not bool or not isinstance(row,dict) or not present
            or any(row.get(k)!=present[0][k] for k in ('i','tag','id','emptyPaletteKey'))
            or not M._rect(row.get('box')) or not M._near(row['box'],present[0]['box'],3)):
        raise Rejected('empty_palette_nonunique_or_not_empty')
    url=page.url
    bad=set()
    hooks=[(page,'request',lambda _:bad.add('request')),(page,'framenavigated',lambda _:bad.add('navigation')),
           (page,'download',lambda _:bad.add('download')),(page,'dialog',lambda _:bad.add('dialog')),
           (page,'websocket',lambda _:bad.add('socket')),(page.context,'page',lambda _:bad.add('popup'))]
    for emitter,event,callback in hooks:
        emitter.on(event,callback)
    def read():
        o=observe(page)
        if bad or not o or o['stamp']!=initial['stamp'] or page.url!=url or _shape(o)!=_shape(initial):
            raise Rejected('empty_palette_scope_or_isolation_changed')
        return o
    def control_handle(d,b):
        loc=_locator(page,d['key'])
        if not loc.evaluate(_CHECK,dict(d,isButton=b,url=url,stamp=initial['stamp'])):
            raise Rejected('empty_palette_native_target_changed')
        return loc
    def frame():
        at=time.monotonic()
        return at,page.screenshot(type='jpeg',quality=94,timeout=2200)
    try:
        field=control_handle(initial['count'],False)
        at=time.monotonic()
        field.fill(str(n),timeout=1500)
        steps=[{'phase':'count','op':'fill','at':at,'box':initial['count']['box'],'label':initial['count']['label'],'probe':str(n)}]
        if checkpoint:checkpoint()
        page.wait_for_timeout(220)  # Preserve the real filled-number state between actions.
        before=read()
        if before['entries'] or before['count']['value']!=str(n):
            raise Rejected('empty_palette_fill_was_not_a_separate_setup_step')
        control_target=control_handle(before['generate'],True)
        pre=frame()
        at=time.monotonic()
        (control_target.hover if control else control_target.click)(timeout=1600)
        steps.append({'phase':'generate','op':'hover' if control else 'click','at':at,
                      'box':before['generate']['box'],'label':before['generate']['label'],'probe':probe})
        if checkpoint:checkpoint()
        page.wait_for_timeout(190)
        first=read()
        early=frame()
        page.wait_for_timeout(190)
        final=read()
        late=frame()
        if control:
            okay=not first['entries'] and not final['entries'] and all(s['count']['value']==str(n) for s in (first,final))
        else:
            okay=_match(first,n) and _match(final,n) and first['entries']==final['entries']
        if not okay:
            raise Rejected('empty_palette_did_not_produce_exact_visible_swatch_count')
        return dict(initial=initial,before=before,first=first,final=final,frames=(pre,early,late),
                    steps=steps,probe=probe,control=control,sameDocument=True)
    finally:
        for emitter,event,callback in hooks:
            emitter.remove_listener(event,callback)


def _sig(o,*,structure=True):
    raw=json.dumps([SCOPE,_shape(o),o['count']['value'],len(o['entries']),
                   [] if structure else [e['hex'] for e in o['entries']]],ensure_ascii=True)
    return hashlib.sha256(raw.encode('ascii')).hexdigest()


def state_at(o,surface):
    if isinstance(o,dict) and isinstance(surface,dict) and surface.get('scope')==SCOPE and o.get('key')==surface.get('key'):
        return _sig(o)
    return None


def _fresh_pixels(images, negative, entries):
    changed=0
    for e in entries:
        points=P._points(e)
        if len(points)<18:
            return 0
        ref=e['rgb']
        if sum(P._distance(images[0].getpixel(p),ref)>35 and P._distance(negative[-1].getpixel(p),ref)>35
               for p in points)>=.70*len(points):
            changed+=len(points)
        if any(P._distance(negative[0].getpixel(p),negative[-1].getpixel(p))>32 for p in points):
            return 0
        # Literal text was read from a native glyph Range. Require contrast at
        # that exact place in both real final frames, not just a painted tile.
        for img in images[1:]:
            from collections import Counter
            box=e['labelBox']
            values=[img.getpixel((x,y)) for y in range(int(box[1]),int(box[1]+box[3]))
                                        for x in range(int(box[0]),int(box[0]+box[2]))]
            groups=Counter(tuple(c//16 for c in rgb) for rgb in values)
            if not groups:
                return 0
            background=tuple(c*16+8 for c in groups.most_common(1)[0][0])
            if sum(P._distance(px,background)>53 for px in values)<13:
                return 0
    return changed if changed>=max(35,12*(len(entries)-1)) else 0


def verify(negative,one,two,plan):
    try:
        if not isinstance(plan,list) or len(plan)!=1 or plan[0].get('op')!=OP:
            return None,0
        probe=plan[0]['value']
        n=PROBES[probe]
        key=plan[0]['row']['emptyPaletteKey']
        runs=[r.get('emptyPaletteReceipt',r) for r in (negative,one,two)]
        counter=None
        positives=[]
        for i,r in enumerate(runs):
            stages=[r[x] for x in ('initial','before','first','final')]
            initial,before,first,final=stages
            frames=P._frames({'surfaceFrames':r['frames']})
            if (not frames or r.get('sameDocument') is not True or r.get('probe')!=probe or
                r.get('control') is not (i==0) or initial['key']!=key or initial['entries'] or before['entries']
                or any(o['stamp']!=initial['stamp'] or _shape(o)!=_shape(initial) for o in stages)
                or any(o['count']['value']!=str(n) for o in stages[1:])
                or [v['op'] for v in r['steps']]!=['fill','hover' if i==0 else 'click']
                or not r['steps'][0]['at']<r['frames'][0][0]<r['steps'][1]['at']<r['frames'][1][0]):
                return None,0
            if i==0:
                if first['entries'] or final['entries']:
                    return None,0
                counter=frames
                continue
            if not _match(final,n) or first['entries']!=final['entries']:
                return None,0
            if not P._paint_frames(frames[1:],(first,final)):
                return None,0
            pixels=_fresh_pixels(frames,counter,final['entries'])
            if not pixels:
                return None,0
            positives.append((pixels,final))
        if (len({r['initial']['stamp'] for r in runs})!=3 or any(
                _shape(r['initial'])!=_shape(runs[0]['initial']) or
                not M._near(r['initial']['count']['box'],runs[0]['initial']['count']['box'],3) or
                not M._near(r['initial']['generate']['box'],runs[0]['initial']['generate']['box'],3) for r in runs)
                or any(not M._near(a['box'],b['box'],4) for a,b in zip(positives[0][1]['entries'],positives[1][1]['entries']))):
            return None,0
        pixels=min(x[0] for x in positives)
        o=positives[0][1]
        roi=M._roi([e['box'] for e in o['entries']])
        surface=dict(kind=KIND,scope=SCOPE,key=key,probe=probe,value=n,requestedCount=n,observedCount=n,
            resultROI=roi,beforeSig=_sig(runs[1]['before']),afterSig=_sig(o),nativePaintMatchesVisibleHex=True,
            independentPositiveReplays=2,hoverStayedEmpty=True,randomColorsNotCompared=True,
            count=n,beforeCount=0,literalText=False,
            swatchWitnesses=[{'hex':e['hex'],'colorROI':M._roi([e['sampleBox']]),'labelROI':M._roi([e['labelBox']])}
                              for e in o['entries']],
            witnesses=[{'color':e['hex'],'swatch':M._roi([e['sampleBox']]),'label':M._roi([e['labelBox']])}
                       for e in o['entries']])
        return dict(matched=[f'{n} colors'],region=roi,targetROI=roi,pixels=pixels,surface=surface),pixels
    except (TypeError,AttributeError,ValueError,IndexError,KeyError,OSError):
        return None,0
