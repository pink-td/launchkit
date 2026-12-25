"""Prove a local basic-sum commit from a native calculation-history row."""
from __future__ import annotations

import hashlib
import json
import re
import time
from urllib.parse import urlsplit

from tools import markup_proof as M
from tools.numeric_panel_transport import Rejected, _locator

OP='calculation_history'
TAG='local-calculation-history'
SLOT=69001
KIND='native-calculation-history'
SCOPE='native-calculator-preview-to-history/v1'
PROBES={'calculation:add':('2+3','5'),'calculation:contrast':('7+4','11')}

_OBSERVE=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||window!==top||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1||!document.body||
    document.querySelector('input[type=password],input[autocomplete="one-time-code"],input[autocomplete^="cc-"]'))return null;
 const restricted='form,dialog,[role=dialog],nav,a[href],[inert],[hidden],[aria-hidden=true],[aria-disabled=true],[contenteditable=true]';
 const privateWords=/\b(password|passcode|otp|pin|token|credential|checkout|bank account|sign[ -]?in|log[ -]?in)\b/i;
 const badAttr=['form','formaction','formmethod','formtarget','formenctype','formnovalidate','download','href','target','popovertarget','command','commandfor'];
 const plain=s=>String(s||'').trim().replace(/\s+/g,' ');
 const labels=e=>plain(e.getAttribute('aria-label')||Array.from(e.labels||[]).map(x=>x.innerText).join(' '));
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||''))
     return document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1?'id:'+e.id:null;
   const parts=[];
   for(let p=e;p&&p!==document.body&&p.parentElement&&parts.length<9;p=p.parentElement){
      const i=[...p.parentElement.children].indexOf(p);
      if(i<0||i>999)return null;
      parts.unshift(i);if(p.parentElement===document.body)return 'dom:'+parts.join('/');
   }
   return null;
 }
 function box(e, hit=false){
   if(!e?.isConnected||e.closest(restricted))return null;
   const b=e.getBoundingClientRect();
   if(b.x<0||b.y<0||b.right>1600||b.bottom>1000||b.width<4||b.height<8)return null;
   for(let p=e;p&&p!==document.documentElement;p=p.parentElement){
     const s=getComputedStyle(p),f=s.filter.match(/^brightness\(([0-9.]+)\)$/);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.85||
        s.contentVisibility==='hidden'||s.transform!=='none'||
        (s.filter!=='none'&&!(e===p&&e instanceof HTMLButtonElement&&plain(e.innerText)==='='&&
                             f&&Number(f[1])>=.9&&Number(f[1])<=1.12)))return null;
     if(p!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
       const r=p.getBoundingClientRect(),x=r.x+p.clientLeft,y=r.y+p.clientTop;
       if(b.x<x-.2||b.y<y-.2||b.right>x+p.clientWidth+.2||b.bottom>y+p.clientHeight+.2)return null;
     }
   }
   if(hit && ![.25,.5,.75].every(f=>e.contains(document.elementFromPoint(b.x+b.width*f,b.y+b.height/2))))return null;
   return [b.x,b.y,b.width,b.height];
 }
 function control(e){
   if(!(e instanceof HTMLButtonElement)||e.matches(':disabled')||e.form||
      badAttr.some(n=>e.hasAttribute(n))||e.querySelector('button,input,select,a[href]')||
      privateWords.test([e.id,e.title,labels(e)].join(' ')))return null;
   const text=plain(e.innerText), b=box(e,true), k=key(e);
   if(!b||!k||b[2]<14||b[3]<14||b[3]>110||b[2]>(text==='='?560:130))return null;
   return {key:k,box:b,text};
 }
 const fields=[...document.querySelectorAll('input')].filter(e=>/^(?:arithmetic )?expression$/i.test(labels(e))&&box(e,true));
 if(fields.length!==1)return null;
 const expr=fields[0];
 if(expr.type!=='text'||expr.readOnly||expr.disabled||expr.form||badAttr.some(n=>expr.hasAttribute(n)))return null;
 const main=expr.closest('main,[role=main]');
 if(!main||privateWords.test([document.title,labels(main)].join(' ')))return null;
 let heading=[...main.querySelectorAll('h1,h2,h3,[role=heading]')].filter(
   e=>/^(?:scientific |basic )?calculator$/i.test(plain(e.innerText))&&box(e));
 if(heading.length!==1)return null;
 let roots=[];
 for(let r=expr.parentElement,j=0;r&&r!==main&&j<6;r=r.parentElement,j++){
   const buttons=[...r.querySelectorAll('button')];
   if(buttons.length>90)return null;
   const keys={};
   let ambiguous=false;
   for(const e of buttons){
     const t=plain(e.innerText);
     if(!/^[0-9+=]$/.test(t))continue;
     const k=control(e);
     if(!k)continue;
     if(keys[t]){ambiguous=true;break;}
     keys[t]=k;
   }
   if(ambiguous)return null;
   if([...('0123456789+=')].some(t=>!keys[t]))continue;
   if(r.querySelector('input:not([readonly]):not([type=hidden]):not([type=radio]):not([type=checkbox])')!==expr||
      [...r.querySelectorAll('input:not([readonly])')].some(x=>x!==expr&&box(x,true))||
      r.querySelector('form,[contenteditable=true]'))return null;
   const displays=[...r.querySelectorAll('output,[role=status],[aria-live=polite],[aria-label="Result" i]')].filter(
     e=>e!==expr&&!e.childElementCount&&box(e,true)&&!e.closest('button'));
   if(displays.length!==1)return null;
   roots=[r,keys,displays[0]];break;
 }
 if(!roots.length)return null;
 const [root,keys,result]=roots;
 const heads=[...main.querySelectorAll('h2,h3,h4,[role=heading]')].filter(
   e=>/^(?:calculation history|history|recent calculations)$/i.test(plain(e.innerText))&&box(e));
 if(heads.length!==1)return null;
 let panel=heads[0].parentElement, list=null;
 for(let j=0;panel&&panel!==main&&j<5;panel=panel.parentElement,j++){
   const parts=[...panel.querySelectorAll('ol,ul,[role=list]')].filter(e=>e.isConnected&&!e.closest(restricted));
   if(parts.length>1)return null;
   if(parts.length===1){list=parts[0];break;}
 }
 if(!list||root.contains(list)||!box(panel)||!key(list)||!key(root)||!key(expr)||!key(result))return null;
 const rows=[];
 if(list.children.length>24)return null;
 function leaf(e){
   const b=box(e),t=plain(e.innerText);
   if(!b||!t||t.length>80||['A','INPUT','TEXTAREA','SELECT','SCRIPT','STYLE'].includes(e.tagName))return null;
   const range=document.createRange(); range.selectNodeContents(e);
   const text=range.getBoundingClientRect();
   if(text.width<3||text.height<8||text.x<b[0]-.8||text.y<b[1]-.8||
      text.right>b[0]+b[2]+.8||text.bottom>b[1]+b[3]+.8)return null;
   return {text:t,box:[text.x,text.y,text.width,text.height],
           output:e.tagName==='OUTPUT'||/^(?:result|answer)$/i.test(labels(e))};
 }
 for(const li of list.children){
   if(!li.matches('li,[role=listitem]')||li.closest(restricted))return null;
   const content=plain(li.innerText);
   if(content.length>160)return null;
   const bits=[...li.querySelectorAll('button,span,output,[aria-label="Result" i]')].
       filter(e=>!e.childElementCount).map(leaf).filter(Boolean);
   // Scrollbars and border boxes can clip the decorative row edge.
   // Admit a row only if its original glyph children themselves passed
   // visibility/clipping above and lie inside this visible intersection.
   const l=li.getBoundingClientRect(),v=box(panel);
   const x=Math.max(l.x,v[0]),y=Math.max(l.y,v[1]);
   const r=Math.min(l.right,v[0]+v[2]),z=Math.min(l.bottom,v[1]+v[3]);
   const visibleRow=r-x>=4&&z-y>=4?[x,y,r-x,z-y]:null;
   rows.push({text:content,box:visibleRow,parts:bits.length===2?bits:[]});
 }
 return {owner:key(root),stamp:performance.timeOrigin,field:{key:key(expr),value:expr.value,box:box(expr,true)},
         readout:{key:key(result),text:plain(result.innerText),box:box(result,true)},
         history:{key:key(list),box:box(panel),rows},keys};
}
"""

_CHECK=r"""(e,p)=>{
 const b=e.getBoundingClientRect(), center=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
 return performance.timeOrigin===p.stamp && location.href===p.url &&
   e instanceof HTMLButtonElement && !e.disabled && !e.form && e.contains(center) &&
   e.innerText.trim()===p.text && !e.closest('form,dialog,a[href],[inert],[hidden],[aria-hidden=true]') &&
   !['form','formaction','formmethod','formtarget','download','href','target','popovertarget','command','commandfor'].some(k=>e.hasAttribute(k)) &&
   [b.x,b.y,b.width,b.height].every((n,i)=>Math.abs(n-p.box[i])<2.5);
}"""


def _safe_url(url):
    p=urlsplit(url)
    return p.scheme=='https' and p.netloc=='preview.invalid' and not p.query and not p.fragment


def _content(text):
    return re.sub(r'\s+','',text) if isinstance(text,str) else ''


def _shape(state):
    return (state['owner'],state['field']['key'],state['readout']['key'],state['history']['key'],
            tuple((t,state['keys'][t]['key']) for t in sorted(state['keys'])))


def _rows(state):
    return [r['text'] for r in state['history']['rows']]


def _entry(r,expression,value):
    if len(r['parts'])!=2 or not M._rect(r['box']):
        return False
    a,b=r['parts']
    return (not a['output'] and _content(a['text'])==expression
            and (_content(b['text'])=='='+value or b['output'] and _content(b['text'])==value)
            and _content(r['text'])==_content(a['text'])+_content(b['text'])
            and all(M._rect(p['box']) and M._inside(r['box'],p['box']) for p in (a,b))
            and not M._overlaps(a['box'],b['box']))


def _novel(old,after,expression,value):
    rows=after['history']['rows']
    before=old['history']['rows']
    # Explicit empty-state copy is not an old calculation entry.
    if len(before)==1 and re.match(r'(?i)^(?:no calculations(?: yet)?|no history|history is empty)\b',before[0]['text']):
        before=[]
    for r in before:
        if (re.search(r'(?<![0-9.])'+re.escape(value)+r'(?![0-9.])',r['text'])
                or expression in _content(r['text'])):
            return None
    hits=[(i,r) for i,r in enumerate(rows) if _entry(r,expression,value)]
    if len(hits)!=1:
        return None
    index,found=hits[0]
    if (index not in (0,len(rows)-1) or [r['text'] for i,r in enumerate(rows) if i!=index]!=
            [r['text'] for r in before]):
        return None
    return found


def observe(page):
    if not _safe_url(page.url):
        return None
    state=page.evaluate(_OBSERVE)
    if not isinstance(state,dict):
        return None
    if (not all(M._rect(state[s]['box']) for s in ('field','readout','history'))
            or _content(state['field']['value']) not in ('','2','2+','2+3','7','7+','7+4')
            or not re.fullmatch(r'[=0-9 +.\-]{0,24}',state['readout']['text'])):
        return None
    return state


def candidate_rows(page):
    o=observe(page)
    if not o or o['field']['value'].strip() or _content(o['readout']['text']) not in ('','0'):
        return []
    return [{'i':SLOT,'tag':TAG,'id':o['keys']['=']['key'],'label':'Calculate and record',
             'type':'','hint':'','form':False,
             'box':o['keys']['=']['box'],'calculationHistoryKey':o['owner']}]


def perform(page,row,probe,control=False,checkpoint=None):
    baseline=observe(page)
    candidates=candidate_rows(page) if baseline else []
    if (type(control) is not bool or probe not in PROBES or not isinstance(row,dict) or
            len(candidates)!=1 or any(row.get(k)!=candidates[0][k] for k in
                ('i','tag','id','label','calculationHistoryKey')) or not M._rect(row.get('box')) or
            any(abs(x-y)>2 for x,y in zip(row['box'],candidates[0]['box']))):
        raise Rejected('calculation_history_unbound_or_not_cold')
    expr,value=PROBES[probe]
    original=page.url
    bad=set()
    hooks=[(page,'request',lambda _:bad.add('request')),(page,'framenavigated',lambda _:bad.add('navigation')),
           (page,'download',lambda _:bad.add('download')),(page,'dialog',lambda _:bad.add('dialog')),
           (page,'websocket',lambda _:bad.add('socket')),(page.context,'page',lambda _:bad.add('popup'))]
    for emitter,event,callback in hooks:
        emitter.on(event,callback)
    def current():
        o=observe(page)
        if bad or page.url!=original or not o or o['stamp']!=baseline['stamp'] or _shape(o)!=_shape(baseline):
            raise Rejected('calculation_history_scope_or_isolation_changed')
        return o
    def act(token,hover=False):
        k=current()['keys'][token]
        el=_locator(page,k['key'])
        if not el.evaluate(_CHECK,dict(k,stamp=baseline['stamp'],url=original)):
            raise Rejected('calculation_history_native_key_changed')
        at=time.monotonic()
        (el.hover if hover else el.click)(timeout=1500)
        if checkpoint:
            checkpoint()
        return {'phase':'commit' if token=='=' else 'operand','op':'hover' if hover else 'click',
                'at':at,'box':k['box'],'label':token,'probe':token}
    def frame():
        at=time.monotonic()
        return at,page.screenshot(type='png',timeout=2000)
    try:
        steps=[]
        for i,token in enumerate(expr):
            steps.append(act(token))
            o=current()
            if _content(o['field']['value'])!=expr[:i+1] or _rows(o)!=_rows(baseline):
                raise Rejected('calculation_history_input_not_visible_or_premature_commit')
        before=current()
        if _content(before['readout']['text'])!='='+value:
            raise Rejected('calculation_history_separate_live_preview_missing')
        pre_frame=frame()
        steps.append(act('=',control))
        page.wait_for_timeout(170)
        first=current()
        first_frame=frame()
        page.wait_for_timeout(180)
        final=current()
        end_frame=frame()
        if control:
            okay=all(_rows(o)==_rows(before) and _content(o['readout']['text'])=='='+value for o in (first,final))
        else:
            a,b=(_novel(before,o,expr,value) for o in (first,final))
            okay=bool(a and b and a==b and all(_content(o['readout']['text'])==value for o in (first,final)))
        if not okay or any(_content(o['field']['value'])!=expr for o in (first,final)):
            raise Rejected('calculation_history_native_commit_not_verified')
        return dict(probe=probe,control=control,steps=steps,initial=baseline,before=before,first=first,final=final,
                    frames=(pre_frame,first_frame,end_frame),sameDocument=True)
    finally:
        for emitter,event,callback in hooks:
            emitter.remove_listener(event,callback)


def _sig(state):
    return hashlib.sha256(json.dumps([_shape(state),state['field']['value'],
        state['readout']['text'],_rows(state)],ensure_ascii=True).encode('ascii')).hexdigest()



def state_at(state, surface):
    """Rebind a later native observation to the certified calculator/history."""
    if (not isinstance(state,dict) or not isinstance(surface,dict) or surface.get('scope')!=SCOPE
            or state.get('owner')!=surface.get('key')):
        return None
    try:
        return _sig(state) if state['history']['key']==surface['historyKey'] else None
    except (TypeError,KeyError,ValueError):
        return None


def verify(negative,one,two,plan):
    try:
        cells=plan
        if not isinstance(cells,list) or len(cells)!=1 or cells[0].get('op')!=OP:
            return None,0
        probe=cells[0]['value']
        expr,value=PROBES[probe]
        key=cells[0]['row']['calculationHistoryKey']
        receipts=[run.get('calculationHistoryReceipt',run) for run in (negative,one,two)]
        n,a,b=receipts
        checked=[]
        for i,r in enumerate(receipts):
            baseline,before,first,final=(r[k] for k in ('initial','before','first','final'))
            if (r.get('sameDocument') is not True or r.get('probe')!=probe or r.get('control') is not (i==0)
                    or baseline['owner']!=key or baseline['field']['value'].strip()
                    or any(_shape(o)!=_shape(baseline) or o['stamp']!=baseline['stamp'] for o in (before,first,final))
                    or _rows(before)!=_rows(baseline) or _content(before['readout']['text'])!='='+value
                    or any(_content(o['field']['value'])!=expr for o in (before,first,final))
                    or ''.join(s['label'] for s in r['steps'])!=expr+'='
                    or [s['op'] for s in r['steps']]!=['click']*3+['hover' if i==0 else 'click']
                    or not r['steps'][2]['at']<r['frames'][0][0]<r['steps'][3]['at']<r['frames'][1][0]):
                return None,0
            images=M._frames(dict(surfaceFrames=r['frames']))
            if not images:
                return None,0
            if i==0:
                if any(_rows(o)!=_rows(before) or _content(o['readout']['text'])!='='+value for o in (first,final)):
                    return None,0
                checked.append(images)
                continue
            if any(_content(o['readout']['text'])!=value for o in (first,final)):
                return None,0
            x,y=(_novel(before,o,expr,value) for o in (first,final))
            if not x or x!=y:
                return None,0
            regions=[p['box'] for p in x['parts']]
            if any(not M._inside(final['history']['box'],box) for box in regions):
                return None,0
            deltas=[]
            for box in regions:
                prior,early,last=(M._crop(im,box) for im in images)
                na,nb,nc=(M._crop(im,box) for im in checked[0])
                delta=min(M._delta(prior,early),M._delta(prior,last),M._delta(nc,last))
                if delta<max(10,M._delta(early,last)+8,M._delta(na,nb)+8,M._delta(na,nc)+8):
                    return None,0
                deltas.append(delta)
            checked.append((regions,sum(deltas)))
        if len({r['initial']['stamp'] for r in receipts})!=3 or any(
                _shape(r['initial'])!=_shape(a['initial']) or _rows(r['before'])!=_rows(a['before'])
                for r in (n,b)):
            return None,0
        if any(abs(f-s)>2 for rb,sb in zip(checked[1][0],checked[2][0]) for f,s in zip(rb,sb)):
            return None,0
        regions=checked[1][0]
        roi=M._roi(regions)
        pixels=min(checked[1][1],checked[2][1])
        surface=dict(kind=KIND,scope=SCOPE,key=key,probe=probe,value=value,operation=expr,
                     historyKey=a['final']['history']['key'],initialSig=_sig(a['initial']),
               beforeSig=_sig(a['before']),afterSig=_sig(a['final']),
                     resultROI=roi,witnesses=[M._roi([box]) for box in regions],
                     independentPositiveReplays=2,hoverKeptHistory=True,literalText=True)
        return dict(matched=[value],visibleResult=value,region=roi,targetROI=roi,resultROI=roi,pixels=pixels,surface=surface),pixels
    except (KeyError,IndexError,TypeError,ValueError,OSError,AttributeError):
        return None,0



def paired_source_evidence(trial,surface):
    """The second arithmetic example must itself have two verified live runs."""
    if not isinstance(trial,dict) or not isinstance(surface,dict) or surface.get("kind")!=KIND:
        return False
    bind={}
    rows=trial.get("evidence")
    if not isinstance(rows,list) or len(rows)!=2:return False
    for row in rows:
        result=row.get("surface") if isinstance(row,dict) else None
        if not isinstance(result,dict):return False
        probe=result.get("probe")
        if (not isinstance(probe,str) or probe not in PROBES or probe in bind or
            not isinstance(row.get("entry"),str) or not row["entry"] or not isinstance(row.get("previewReplay"),dict) or
            any(result.get(k)!=surface.get(k) for k in ("kind","scope","key","historyKey","initialSig")) or
            (result.get("operation"),result.get("value"))!=PROBES[probe] or row.get("matched")!=[result["value"]] or
            type(result.get("independentPositiveReplays")) is not int or result["independentPositiveReplays"]!=2 or
            result.get("hoverKeptHistory") is not True or
            not all(isinstance(z,str) and re.fullmatch(r"[a-f0-9]{64}",z)
                    for z in (row.get("sha256"),result.get("beforeSig"),result.get("afterSig"),result.get("initialSig")))):
            return False
        bind[probe]=row
    return bool(set(bind)==set(PROBES) and
                len({x.get("entry") for x in bind.values()})==1 and
                len({x["sha256"] for x in bind.values()})==2 and
                len({x["surface"]["afterSig"] for x in bind.values()})==2 and
                bind.get(surface.get("probe"),{}).get("surface",{}).get("afterSig")==surface.get("afterSig"))
