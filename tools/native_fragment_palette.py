"""Prove a native five-to-four color resize; no general URL-state admission."""
from __future__ import annotations

import hashlib
import json
import time
import re
from urllib.parse import urlsplit

from tools import markup_proof as M, native_palette_proof as Paint
from tools.archive_route import route_path
from tools.preview_contract import same_document
from tools.numeric_panel_transport import Rejected, _locator

OP='fragment_palette_resize'
PROBE='fragment-palette:four'
SLOT=69101
TAG='local-fragment-palette'
KIND='native-fragment-palette'
SCOPE='native-palette-ordered-hex-fragment/v1'
_FRAG=re.compile(r'[0-9a-fA-F]{6}(?:-[0-9a-fA-F]{6}){2,9}')
_HEX=re.compile(r'#[0-9a-f]{6}')


_SCAN=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||window!==top||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||scrollX||scrollY||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]'))return null;
 const denied='form,nav,dialog,[role=dialog],a[href],[hidden],[inert],[aria-hidden=true],[aria-disabled=true],[contenteditable=true]';
 const bad=['form','formaction','formtarget','formmethod','download','command','commandfor','popovertarget'];
 const plain=s=>String(s||'').trim().replace(/\s+/g,' ');
 const rangeName=/^(?:(?:number of )?(?:colors|colours|swatches)|(?:color|colour|palette|swatch) (?:size|count))$/i;
 const genName=/^generate(?: (?:a )?(?:new )?(?:color |colour )?palette)?$/i;
 const address=/^#[a-fA-F0-9]{6}(?:-[a-fA-F0-9]{6}){2,9}$/;
 if(!address.test(location.hash))return null;
 const values=location.hash.slice(1).toLowerCase().split('-');
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)
     return 'id:'+e.id;
   const path=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&path.length<9;n=n.parentElement){
     const slot=[...n.parentElement.children].indexOf(n);
     if(slot<0||slot>999)return null;
     path.unshift(slot);if(n.parentElement===document.body)return 'dom:'+path.join('/');
   }
   return null;
 }
 function painted(e){
   if(!e?.isConnected||e.closest(denied))return false;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.93||
        s.transform!=='none'||s.filter!=='none'||s.mixBlendMode!=='normal'||s.contentVisibility==='hidden')return false;
   }
   return true;
 }
 function contains(a,b){return a.x<=b.x+.2&&a.y<=b.y+.2&&a.right>=b.right-.2&&a.bottom>=b.bottom-.2;}
 function hit(e,b){return [.18,.50,.82].every(x=>e.contains(document.elementFromPoint(b.x+b.width*x,b.y+b.height*.5)));}
 function onScreen(e,b,min=5){
   if(!painted(e)||b.x<0||b.y<0||b.right>1600||b.bottom>1000||b.width<min||b.height<min)return false;
   for(let p=e.parentElement;p&&p!==document.documentElement;p=p.parentElement){
     if(!/(hidden|clip|auto|scroll)/.test(getComputedStyle(p).overflow))continue;
     const r=p.getBoundingClientRect(),x=r.x+p.clientLeft,y=r.y+p.clientTop;
     if(b.x<x-.2||b.y<y-.2||b.right>x+p.clientWidth+.2||b.bottom>y+p.clientHeight+.2)return false;
   }
   return true;
 }
 function bounds(e, clickable=false){
   const b=e.getBoundingClientRect();
   return onScreen(e,b)&&(!clickable||hit(e,b))?[b.x,b.y,b.width,b.height]:null;
 }
 function word(e){
   const text=[...e.childNodes].filter(n=>n.nodeType===Node.TEXT_NODE).map(n=>n.nodeValue).join(' ');
   const descendants=[...e.querySelectorAll('*')];
   if(descendants.some(n=>!n.matches('kbd'))||descendants.length>1||
      descendants.some(n=>!/^(?:Space|Enter)$/i.test(plain(n.innerText))))return null;
   const label=plain(text), aria=plain(e.getAttribute('aria-label'));
   return (!aria||aria.toLowerCase()===label.toLowerCase())&&genName.test(label)?label:null;
 }
 function name(e){
   if(e.getAttribute('aria-label'))return plain(e.getAttribute('aria-label'));
   const exact=[...e.labels||[]].filter(painted);
   if(exact.length===1)return plain(exact[0].innerText);
   const local=[...e.parentElement.children].filter(q=>q.matches('label')&&!q.htmlFor&&painted(q)&&!q.querySelector('input,button,select'));
   return local.length===1?plain(local[0].innerText):'';
 }
 function safe(e){return !e.disabled&&!e.form&&!bad.some(x=>e.hasAttribute(x))&&key(e)&&bounds(e,true);}
 const mains=[...document.querySelectorAll('main,[role=main]')].filter(painted);
 if(mains.length!==1)return null;
 const owner=mains[0];
 const inputs=[...owner.querySelectorAll('input[type=range]')].filter(e=>rangeName.test(name(e))&&safe(e));
 const buttons=[...owner.querySelectorAll('button')].filter(e=>word(e)&&safe(e));
 const heads=[...owner.querySelectorAll('h1,h2,h3,[role=heading]')].filter(e=>/^(?:color |colour )?palette(?: result)?$/i.test(plain(e.innerText))&&bounds(e));
 if(inputs.length!==1||buttons.length!==1||heads.length!==1)return null;
 const [field]=inputs,[button]=buttons, [head]=heads;
 if(![field.min,field.max,field.value,field.step||'1'].every(x=>/^\d{1,2}$/.test(x)))return null;
 const [min,max,request,step]=[field.min,field.max,field.value,field.step||'1'].map(Number);
 if(!(min>=2&&min<=4&&max>=5&&max<=12&&step===1&&request>=min&&request<=max))return null;
 const panel=head.closest('section,article,[role=region]');
 if(!panel||!key(panel)||!key(owner)||!owner.contains(panel)||panel.contains(field)||panel.contains(button))return null;
 function color(e){
   const s=getComputedStyle(e),m=s.backgroundColor.match(/^rgb\(\s*(\d{1,3}),\s*(\d{1,3}),\s*(\d{1,3})\s*\)$/);
   return m&&s.backgroundImage==='none'?m.slice(1).map(Number):null;
 }
 const hexStr=rgb=>rgb.map(c=>c.toString(16).padStart(2,'0')).join('');
 function glyph(e){
   if(!painted(e)||e.childElementCount||e.closest('button'))return null;
   const r=document.createRange();
   r.selectNodeContents(e);
   const b=r.getBoundingClientRect();
   return r.getClientRects().length===1&&b.width>=20&&b.height>=9&&onScreen(e,b)&&hit(e,b)?
      [b.x,b.y,b.width,b.height]:null;
 }
 function detail(e,expected){
   const box=bounds(e), id=key(e); if(!box||!id)return null;
   const text=[...e.querySelectorAll('span,div,p,code,strong,[role=text]')].slice(0,31).map(n=>({literal:plain(n.innerText),box:glyph(n)}))
      .filter(q=>q.box);
   const hex=text.filter(x=>/^#[0-9a-f]{6}$/i.test(x.literal));
   const rgb=text.filter(x=>/^rgb\(\s*\d{1,3},\s*\d{1,3},\s*\d{1,3}\s*\)$/.test(x.literal));
   if(hex.length!==1||rgb.length!==1||hex[0].literal.slice(1).toLowerCase()!==expected)return null;
   const triplet=expected.match(/../g).map(x=>parseInt(x,16));
   if(rgb[0].literal.match(/\d+/g).map(Number).some((x,i)=>x!==triplet[i]))return null;
   const blocks=[...e.querySelectorAll('span,div,[role=img]')].slice(0,30).filter(n=>{
     const c=color(n),b=bounds(n,true);
     return c&&hexStr(c)===expected&&b&&b[2]>=26&&b[3]>=20&&!plain(n.innerText);
   });
   if(blocks.length!==1)return null;
   const b=blocks[0].getBoundingClientRect(),patch={x:b.x+b.width/2-9,y:b.y+b.height/2-9,
       width:18,height:18,right:b.x+b.width/2+9,bottom:b.y+b.height/2+9};
   if(!contains(e.getBoundingClientRect(),patch)||!hit(blocks[0],patch))return null;
   return {key:id,hex:'#'+expected,hexText:hex[0].literal,rgb:triplet,box,labelBox:hex[0].box,
           rgbBox:rgb[0].box,sampleBox:[patch.x,patch.y,18,18]};
 }
 function stripe(group,expected){
   if(group.children.length!==expected.length)return null;
   const entries=[...group.children].map((e,i)=>{
     const c=color(e),b=bounds(e,true);
     if(!c||hexStr(c)!==expected[i]||!b||b[2]<20||b[3]<30)return null;
     const x=b[0]+b[2]/2-8,y=b[1]+b[3]/2-8;
     return {rgb:c,sampleBox:[x,y,16,16],labelBox:[0,0,1,1]};
   });
   return entries.every(Boolean)?entries:null;
 }
 const options=[...panel.querySelectorAll('div,section,ol,ul,[role=list],[role=grid]')].slice(0,120).
    filter(e=>key(e)&&e.children.length===values.length&&bounds(e));
 const details=[],bars=[];
 for(const group of options){
   const matched=[...group.children].map((e,i)=>detail(e,values[i]));
   if(matched.every(Boolean))details.push([group,matched]);
   const stripes=stripe(group,values);
   if(stripes)bars.push([group,stripes]);
 }
 if(details.length!==1||bars.length!==1||
    details[0][0].contains(bars[0][0])||bars[0][0].contains(details[0][0]))return null;
 return {documentStamp:performance.timeOrigin,owner:key(owner),panel:key(panel),key:key(details[0][0]),bar:key(bars[0][0]),
         entries:details[0][1],stripes:bars[0][1],
         range:{key:key(field),box:bounds(field,true),label:name(field),min,max,step,request},
         generate:{key:key(button),box:bounds(button,true),label:word(button)}};
}
"""


def _address(raw):
    p=urlsplit(raw)
    entry=route_path(p.path)
    if (not entry or p.query or not _FRAG.fullmatch(p.fragment) or not same_document(entry,raw)):
        return None
    return entry,tuple('#'+v.lower() for v in p.fragment.split('-'))


def observe(page):
    where=_address(page.url)
    if not where:
        return None
    state=page.evaluate(_SCAN)
    if (not isinstance(state,dict) or _address(page.url)!=where or
            tuple(x['hex'] for x in state['entries'])!=where[1] or
            not all(M._rect(e[k]) for e in state['entries'] for k in ('box','sampleBox','labelBox','rgbBox'))):
        return None
    return state | {'entry':where[0],'fragment':list(where[1])}


def candidate_rows(page):
    o=observe(page)
    if not o or o['range']['request']!=5 or len(o['entries'])!=5:
        return []
    return [{'i':SLOT,'id':o['generate']['key'],'type':'','hint':'','tag':TAG,
             'label':'Generate counted palette','box':o['generate']['box'],'fragmentPaletteKey':o['key']}]


def _shape(s):
    return (s['entry'],s['owner'],s['panel'],s['key'],s['bar'],s['range']['key'],s['range']['label'],
            s['range']['min'],s['range']['max'],s['generate']['key'],s['generate']['label'])


def _local(s,asked,n):
    return s['range']['request']==asked and len(s['entries'])==len(s['fragment'])==n


def perform(page,row,probe=PROBE,control=False,checkpoint=None):
    base=observe(page)
    c=candidate_rows(page)
    if (probe!=PROBE or type(control) is not bool or len(c)!=1 or not isinstance(row,dict) or
            any(row.get(k)!=c[0][k] for k in ('i','id','tag','type','fragmentPaletteKey')) or
            not M._near(row.get('box'),c[0]['box'],3)):
        raise Rejected('fragment_palette_not_bound_to_five_original_colors')
    document=page.evaluate_handle('document')
    side=set()
    hooks=[(page,'request',lambda _:side.add('request')),(page,'download',lambda _:side.add('download')),
           (page,'dialog',lambda _:side.add('dialog')),(page,'frameattached',lambda _:side.add('frame')),
           (page,'websocket',lambda _:side.add('websocket')),(page.context,'page',lambda _:side.add('popup'))]
    for on,event,callback in hooks:on.on(event,callback)
    def state():
        s=observe(page)
        if (side or not s or not document.evaluate('d=>d===document') or
            s['documentStamp']!=base['documentStamp'] or _shape(s)!=_shape(base)):
            raise Rejected('fragment_palette_document_or_isolation_changed')
        return s
    def snap():return time.monotonic(),page.screenshot(type='jpeg',quality=94,timeout=2300)
    try:
        field=_locator(page,base['range']['key'])
        if not field.evaluate("(e)=>e instanceof HTMLInputElement&&e.type==='range'&&!e.form&&!e.disabled"):
            raise Rejected('fragment_palette_not_native_range')
        at=time.monotonic()
        field.press('ArrowLeft',timeout=1300)
        actions=[dict(phase='count',op='adjust',probe='ArrowLeft',label=base['range']['label'],at=at,box=base['range']['box'])]
        if checkpoint:checkpoint()
        page.wait_for_timeout(220)
        setup=state()
        if not _local(setup,4,5) or setup['fragment']!=base['fragment']:
            raise Rejected('fragment_palette_count_must_be_separate_from_generation')
        button=_locator(page,setup['generate']['key'])
        if not button.evaluate("(e)=>e instanceof HTMLButtonElement&&!e.form&&!e.disabled"):
            raise Rejected('fragment_palette_not_native_generate')
        before=snap()
        actions.append(dict(phase='generate',op='hover' if control else 'click',probe=PROBE,
                            at=time.monotonic(),box=setup['generate']['box'],label=setup['generate']['label']))
        (button.hover if control else button.click)(timeout=1500)
        if checkpoint:checkpoint()
        page.wait_for_timeout(200)
        early=state(); first_frame=snap()
        page.wait_for_timeout(180)
        final=state(); last_frame=snap()
        count=5 if control else 4
        if (not all(_local(s,4,count) for s in (early,final)) or early['fragment']!=final['fragment']
                or (final['fragment']==base['fragment']) is not control):
            raise Rejected('fragment_palette_actual_count_or_fragment_unverified')
        return dict(probe=probe,control=control,steps=actions,initial=base,before=setup,first=early,final=final,
                    frames=(before,first_frame,last_frame),sameDocument=True,zeroSideEffects=True)
    finally:
        for on,event,callback in hooks:on.remove_listener(event,callback)
        document.dispose()


def _sig(s):
    return hashlib.sha256(json.dumps([SCOPE,_shape(s),s['range']['request'],len(s['entries'])],
                                     ensure_ascii=True).encode('ascii')).hexdigest()


def state_at(o,surface):
    if isinstance(o,dict) and isinstance(surface,dict) and surface.get('scope')==SCOPE and o.get('key')==surface.get('key'):
        return _sig(o)
    return None


def verify(negative,one,two,plan):
    try:
        if (not isinstance(plan,list) or len(plan)!=1 or plan[0].get('op')!=OP or plan[0].get('value')!=PROBE):
            return None,0
        rs=[r.get('fragmentPaletteReceipt',r) for r in (negative,one,two)]
        n=rs[0]; positives=[]
        for i,r in enumerate(rs):
            old,setup,early,final=(r[k] for k in ('initial','before','first','final'))
            exp=5 if i==0 else 4
            frames=Paint._frames({'surfaceFrames':r['frames']})
            if (not frames or r.get('sameDocument') is not True or r.get('zeroSideEffects') is not True
                 or r.get('probe')!=PROBE or r.get('control') is not (i==0) or
                 old['key']!=plan[0]['row']['fragmentPaletteKey'] or not _local(old,5,5) or not _local(setup,4,5)
                 or setup['fragment']!=old['fragment']
                 or any(_shape(s)!=_shape(old) or s['documentStamp']!=old['documentStamp'] for s in (setup,early,final))
                 or not all(_local(s,4,exp) for s in (early,final)) or early['fragment']!=final['fragment']
                 or (final['fragment']==old['fragment']) is not (i==0) or
                 [s['op'] for s in r['steps']]!=['adjust','hover' if i==0 else 'click'] or
                 not r['steps'][0]['at']<r['frames'][0][0]<r['steps'][1]['at']<r['frames'][1][0] or
                  not Paint._paint_frames(frames,(setup,early,final)) or
                  not Paint._paint_frames(frames,tuple({'entries':s['stripes']} for s in (setup,early,final)))):
                return None,0
            if i==0:
                n_images=frames
                continue
            # Check the actual fifth detail tile left the frame, not a counter
            # or a URL rewrite. The four retained tiles also passed paints above.
            e=setup['entries'][4]
            points=Paint._points(e)
            lost=sum(Paint._distance(frames[-1].getpixel(p),e['rgb'])>40 and
                     Paint._distance(n_images[-1].getpixel(p),n['final']['entries'][4]['rgb'])<=31
                     for p in points)
            if lost<18:
                return None,0
            positives.append(lost)
        if len({r['initial']['documentStamp'] for r in rs})!=3 or len({_shape(r['initial']) for r in rs})!=1:
            return None,0
        state=rs[1]['final']; pixels=min(positives)
        roi=M._roi([x['box'] for x in rs[1]['before']['entries']])
        # Camera ROI covers the now-empty fifth slot and the four retained originals.
        surface=dict(kind=KIND,scope=SCOPE,key=state['key'],probe=PROBE,value=4,beforeCount=5,afterCount=4,
                     sameDocument=True,zeroSideEffects=True,literalText=False,independentPositiveReplays=2,
                     hoverStayedFive=True,canonicalOrderedHexState=True,beforeSig=_sig(rs[1]['before']),afterSig=_sig(state),
                     resultROI=roi,swatchWitnesses=[dict(hex=x['hex'],colorROI=M._roi([x['sampleBox']]),labelROI=M._roi([x['labelBox']])) for x in state['entries']],
                     witnesses=[dict(hex=x['hex'],colorROI=M._roi([x['sampleBox']]),
                         labelROI=M._roi([x['labelBox']]),rgbROI=M._roi([x['rgbBox']])) for x in state['entries']])
        return dict(matched=['4 colors'],region=roi,targetROI=roi,pixels=pixels,surface=surface),pixels
    except (KeyError,TypeError,IndexError,ValueError,AttributeError,OSError):
        return None,0
