"""Read and replay a narrow, public card-board interaction without looking at faces."""
from __future__ import annotations

import hashlib
import io
import json
import math
import re

WIDTH,HEIGHT=1600,1000
TAG="native-board-cell"
OP="board_play"
SCOPE="native-card-turn-v1"
PROBES=("board:reveal","board:turn")

JS=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||Math.abs(scrollY)>.35||Math.abs(scrollX)>.35||
    innerWidth!==1600||innerHeight!==1000)return null;
 const banned='form,dialog,[role=dialog],nav,header,footer,[role=menu],[role=listbox],iframe,object,embed,[aria-hidden=true],[hidden],[inert],[contenteditable]:not([contenteditable=false])';
 const clean=s=>String(s||'').trim().replace(/\s+/g,' ');
 const norm=s=>clean(s).toLowerCase().replace(/[-_]/g,' ');
 const semantic=/^(?:cards?|memory|matching|puzzle|game) (?:game )?(?:board|grid)$|^(?:game board|memory board|matching board|puzzle board|card grid)$/i;
 const boardLabel='main,section,div,[role=grid],[role=group],[role=main],[role=region]';
 const cards='button[aria-pressed],[role=button][aria-pressed]';
 function visible(el,hit=false,allowTail=false){
  if(!el||el.closest(banned))return null;
  const b=el.getBoundingClientRect();
  if(![b.x,b.y,b.width,b.height].every(Number.isFinite)||b.width<5||b.height<5||
     b.left<-.35||b.top<-.35||b.right>innerWidth+.35||(!allowTail&&b.bottom>innerHeight+.35)||b.bottom>2.2*innerHeight)return null;
  for(let n=el;n&&n!==document.documentElement;n=n.parentElement){
   const s=getComputedStyle(n);
   if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.65)return null;
  }
  const x=Math.max(0,b.x),y=Math.max(0,b.y),w=Math.min(innerWidth,b.right)-x,h=Math.min(innerHeight,b.bottom)-y;
  if(hit){
   const z=document.elementFromPoint(x+w/2,y+h/2);
   // A decorative visible card face may itself be ARIA-hidden. Admit only
   // its enclosing qualified cell's hit, never a nested interactive target.
   if(!z||!(z===el||el.contains(z))||z.closest('form,dialog,[role=dialog],iframe,[hidden],[inert]'))return null;
   const child=z.closest('button,a[href],input,select,textarea,[role=button],[tabindex], [contenteditable]:not([contenteditable=false])');
   if(child&&child!==el&&el.contains(child))return null;
  }
  return [x,y,w,h];
 }
 function key(n){
  if(n.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(n.id)&&document.getElementById(n.id)===n)return 'id:'+n.id;
  const p=[];
  for(let x=n;x&&x!==document.body&&p.length<7;x=x.parentElement){
   if(!x.parentElement||x.parentElement.children.length>999)return null;
   p.unshift(Array.prototype.indexOf.call(x.parentElement.children,x));
   if(x.parentElement===document.body)return 'dom:'+p.join('/');
  }
  return null;
 }
 const boards=[];
 for(const b of Array.from(document.querySelectorAll(boardLabel)).slice(0,1200)){
  // Do not touch descendant text here: an app may keep the face in a hidden node.
  const label=norm(b.getAttribute('aria-label'));
  if(!semantic.test(label))continue;
  const bb=visible(b,false,true);if(!bb||bb[2]<150||bb[3]<110||b.querySelector('form,input,textarea,select,a[href],iframe'))continue;
  const els=Array.from(b.querySelectorAll(cards));if(els.length<4||els.length>64)continue;
  const box=[];let bad=false;
  const physicalBottom=b.getBoundingClientRect().bottom;
  for(const c of els){
   const q=c.getBoundingClientRect();
   if(![q.x,q.y,q.width,q.height].every(Number.isFinite)||q.width<28||q.height<22||
      q.x<bb[0]-.35||q.right>bb[0]+bb[2]+.35||q.y<bb[1]-.35||q.bottom>physicalBottom+.35){bad=true;break;}
   // Read only geometry of the clipped tail. Never inspect its pressed state,
   // find its hit, or probe its text (including hidden face content).
   if(q.bottom>innerHeight+.35){box.push({box:[q.x,q.y,q.width,q.height],clipped:true});continue;}
   const r=visible(c,true),raw=c.getAttribute('aria-pressed');
   if(!r||!['true','false'].includes(raw)||c.disabled||c.getAttribute('aria-disabled')==='true'||
      (!c.matches('button')&&c.tabIndex<0)||c.querySelector(cards)){bad=true;break;}
   box.push({box:r,pressed:raw==='true',clipped:false});
  }
  if(bad)continue;
  const ww=box[0].box[2],hh=box[0].box[3], tol=6;
  if(box.some(c=>Math.abs(c.box[2]-ww)>6||Math.abs(c.box[3]-hh)>6))continue;
  box.sort((a,b)=>a.box[1]-b.box[1]||a.box[0]-b.box[0]);
  const lines=[];
  for(const c of box){
   if(!lines.length||Math.abs(lines.at(-1)[0].box[1]-c.box[1])>tol)lines.push([]);
   lines.at(-1).push(c);
  }
  if(lines.length<2||lines[0].length<2||lines.some(line=>line.length!==lines[0].length))continue;
  lines.forEach(line=>line.sort((a,b)=>a.box[0]-b.box[0]));
  if(lines.some((line,j)=>line.some((cell,k)=>
       Math.abs(cell.box[0]-lines[0][k].box[0])>tol||
       (k>0&&cell.box[0]<line[k-1].box[0]+ww-2)||
       (j>0&&cell.box[1]<lines[j-1][k].box[1]+hh-2))))continue;
  let tail=false;
  const onScreen=[];
  for(const row of lines){
   if(row.every(x=>x.clipped)){tail=true;continue;}
   if(tail||row.some(x=>x.clipped)){bad=true;break;}
   onScreen.push(row);
  }
  if(bad||onScreen.length<2)continue;
  const k=key(b);if(k)boards.push({element:b,key:k,box:bb,
   tiles:onScreen.flat().map((x,i)=>({box:x.box,pressed:x.pressed,slot:i}))});
  if(boards.length>1)return null;
 }
 if(boards.length!==1)return null;
 const b=boards[0], candidates=[];
 for(const label of Array.from(document.querySelectorAll('span,label,dt,strong,p,[data-role]')).slice(0,2000)){
   if(b.element.contains(label)||label.children.length||!visible(label)||!/^(?:moves|turns)$/i.test(clean(label.innerText)))continue;
   const value=label.nextElementSibling;
   if(!value||value.children.length||!value.matches('span,output,dd,strong,div,p')||b.element.contains(value))continue;
   const vb=visible(value),lb=visible(label);
   const nodes=Array.from(value.childNodes).filter(n=>n.nodeType===3&&clean(n.nodeValue));
   if(!vb||!lb||nodes.length!==1)continue;
   const node=nodes[0], raw=String(node.nodeValue), s=raw.trim();
   if(!/^(?:0|[1-9]\d{0,2})$/.test(s)||clean(value.innerText)!==s)continue;
   const offset=raw.indexOf(s), range=document.createRange();
   range.setStart(node,offset);range.setEnd(node,offset+s.length);
   const rr=range.getBoundingClientRect(),gb=[rr.x,rr.y,rr.width,rr.height];
   if(range.getClientRects().length!==1||!gb.every(Number.isFinite)||
      gb[2]<5||gb[2]>90||gb[3]<5||gb[3]>68||
      gb[0]<vb[0]-.35||gb[1]<vb[1]-.35||gb[0]+gb[2]>vb[0]+vb[2]+.35||gb[1]+gb[3]>vb[1]+vb[3]+.35||
      gb[0]<0||gb[1]<0||gb[0]+gb[2]>innerWidth||gb[1]+gb[3]>innerHeight||
      Math.abs(gb[0]-lb[0])>240||Math.abs(gb[1]-lb[1])>90||
      gb[0]<b.box[0]-240||gb[0]>b.box[0]+b.box[2]+240||
      gb[1]<b.box[1]-230||gb[1]>b.box[1]+b.box[3]+230||
      (gb[0]<b.box[0]+b.box[2]&&gb[0]+gb[2]>b.box[0]&&gb[1]<b.box[1]+b.box[3]&&gb[1]+gb[3]>b.box[1]))continue;
   const hit=document.elementFromPoint(gb[0]+gb[2]/2,gb[1]+gb[3]/2);
   if(!hit||!(hit===value||value.contains(hit)))continue;
   candidates.push({moves:Number(s),movesBox:gb});
   if(candidates.length>1)return null;
 }
 if(candidates.length!==1)return null;
 return {kind:'native-board',key:b.key,box:b.box,tiles:b.tiles,...candidates[0]};
}
"""

class BoardRejected(ValueError):
    pass

def _rect(b):
    if (not isinstance(b,(list,tuple)) or len(b)!=4 or
        any(type(v) not in (int,float) or not math.isfinite(v) for v in b)):
        return None
    x,y,w,h=b
    if x>=0 and y>=0 and w>=5 and h>=5 and x+w<=WIDTH+.35 and y+h<=HEIGHT+.35:
        return tuple(b)
    return None

def _record(r):
    if (not isinstance(r,dict) or r.get('kind')!='native-board' or
        not isinstance(r.get('key'),str) or not re.fullmatch(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,6})',r['key'])
        or not _rect(r.get('box')) or not _rect(r.get('movesBox'))
        or type(r.get('moves')) is not int or not 0<=r['moves']<=999):
        return None
    ts=r.get('tiles')
    if not isinstance(ts,list) or not 4<=len(ts)<=64:return None
    for i,x in enumerate(ts):
        if not isinstance(x,dict) or x.get('slot')!=i or type(x.get('pressed')) is not bool or not _rect(x.get('box')):return None
    return r

def observe(page):
    if not str(page.url).startswith('https://preview.invalid/'):return None
    v=page.evaluate(JS)
    return _record(v)

def _pressed(r):
    return tuple(x['slot'] for x in r['tiles'] if x['pressed'])

def _candidate(r):
    if not r or r['moves']!=0:return None
    held=_pressed(r)
    if len(held)>1:return None
    t=next((x for x in r['tiles'] if not x['pressed']),None)
    if t is None:return None
    i=t['slot'];label=f'Board tile {i+1}'
    return dict(i=45000+i,id=f'{r["key"]}:{i}',boardKey=r['key'],boardSlot=i,
                boardPhase=PROBES[bool(held)],label=label,tag=TAG,type=TAG,box=t['box'],
                form=False,hint='',point=[t['box'][0]+t['box'][2]/2,t['box'][1]+t['box'][3]/2])

def candidate_rows(page):
    row=_candidate(observe(page))
    return [row] if row else []

def _near(a,b,limit=4):
    return bool(_rect(a) and _rect(b) and max(abs(x-y) for x,y in zip(a,b))<=limit)

def _apply(page,row,value,hover):
    if not isinstance(row,dict) or value not in PROBES:raise BoardRejected('native_board_action_invalid')
    live=_candidate(observe(page))
    if (live is None or live['boardPhase']!=value or
        any(key not in row or live[key]!=row[key] for key in ('boardKey','boardSlot','boardPhase','tag','type','id')) or
        not _near(live['box'],row.get('box'))):
        raise BoardRejected('native_board_target_changed')
    x,y=live['point']
    if hover:page.mouse.move(x,y)
    else:page.mouse.click(x,y)
    return True

def apply(page,row,value):
    return _apply(page,row,value,False)

def hover(page,row,value):
    return _apply(page,row,value,True)

def _from(records,key):
    if isinstance(records,dict):items=[records]
    elif isinstance(records,(list,tuple)):items=records
    else:return None
    found=[]
    for r in items:
        if isinstance(r,dict) and r.get('kind')=='native-board' and r.get('key')==key:
            if not _record(r):return None
            found.append(r)
    return found[0] if len(found)==1 else None

def _sig(r):
    # Before the first completed move the exact flipped position matters.
    # At move >= 1, different cold draws can match or miss. Never hash faces.
    return hashlib.sha256(json.dumps([SCOPE,r['key'],len(r['tiles']),r['moves'],
        list(_pressed(r)) if r['moves']==0 else None],separators=(',',':')).encode()).hexdigest()

def state_at(records,evidence):
    s=(evidence or {}).get('surface',evidence or {})
    if s.get('kind')!='native-board' or s.get('scope')!=SCOPE:return None
    r=_from(records,s.get('key'))
    return _sig(r) if r else None

def _captures(run):
    a=run.get('surfaceFrames')
    if a is None:
        fr=run.get('frames')
        if not isinstance(fr,(list,tuple)) or len(fr)<3:return None
        a=(fr[0],fr[-2],fr[-1])
    if not isinstance(a,(tuple,list)) or len(a)!=3:return None
    out=[];last=None
    from PIL import Image
    for f in a:
        if (not isinstance(f,(list,tuple)) or len(f)!=2 or type(f[0]) not in (int,float) or not math.isfinite(f[0])
            or last is not None and f[0]<=last or not isinstance(f[1],bytes) or not 80<=len(f[1])<=5_000_000):
            return None
        last=f[0]
        with Image.open(io.BytesIO(f[1])) as im:
            if im.size!=(WIDTH,HEIGHT) or im.format not in ('JPEG','PNG'):return None
            out.append(im.convert('RGB'))
    return out

def _crop(im,b):
    x,y,w,h=b
    return im.crop((math.floor(x),math.floor(y),math.ceil(x+w),math.ceil(y+h)))

def _diff(a,b):
    from PIL import ImageChops
    hist=ImageChops.lighter(ImageChops.lighter(*ImageChops.difference(a,b).split()[:2]),
                           ImageChops.difference(a,b).split()[2]).histogram()
    return sum(hist[28:])

def _roi(b):
    x,y,w,h=b
    return [(x+w/2)/WIDTH,(y+h/2)/HEIGHT,w/WIDTH,h/HEIGHT]

def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1:return None,0
    p=plan[0]
    if not isinstance(p,dict) or p.get('op')!=OP or p.get('value') not in PROBES:return None,0
    row=p.get('row')
    if not isinstance(row,dict) or row.get('tag')!=TAG:return None,0
    key=row.get('boardKey');slot=row.get('boardSlot');probe=p['value']
    if not isinstance(key,str) or type(slot) is not int or slot<0:return None,0
    groups=[]
    for i,run in enumerate((negative,one,two)):
        if not isinstance(run,dict) or not isinstance(run.get('surfaces'),list) or len(run['surfaces'])!=3:return None,0
        rs=[_from(z,key) for z in run['surfaces']]
        if not all(rs) or any(slot>=len(x['tiles']) for x in rs):return None,0
        base=rs[0]; c=_candidate(base)
        if (not c or c['boardSlot']!=slot or c['boardPhase']!=probe or not _near(c['box'],row.get('box')) or
            any(len(x['tiles'])!=len(base['tiles']) or not _near(x['box'],base['box']) or not _near(x['movesBox'],base['movesBox'])
                or any(not _near(a['box'],b['box']) for a,b in zip(x['tiles'],base['tiles'])) for x in rs)):
            return None,0
        if groups and _sig(base)!=_sig(groups[0][0]):return None,0
        old=_pressed(base)
        for result in rs[1:]:
            if i==0 and _sig(result)!=_sig(base):return None,0
            if i>0 and probe==PROBES[0] and (result['moves']!=base['moves'] or _pressed(result)!=(slot,)):return None,0
            if i>0 and probe==PROBES[1] and (result['moves']!=base['moves']+1 or
                   _pressed(result) not in ((),tuple(sorted((*old,slot))))):return None,0
        # A match and a miss may differ across separate replays, not within one settled result.
        if _pressed(rs[1])!=_pressed(rs[2]):return None,0
        groups.append(rs)
    try:
        frames=[_captures(r) for r in (negative,one,two)]
        if not all(frames):return None,0
        scores=[]
        for rs,fr in zip(groups,frames):
            b=rs[0]['tiles'][slot]['box'] if probe==PROBES[0] else rs[0]['movesBox']
            x,y,w,h=b
            if probe==PROBES[0]:
                pad=min(w,h)*.14
                b=(x+pad,y+pad,w-2*pad,h-2*pad)
            a,c,d=(_crop(f,b) for f in fr)
            changed=min(_diff(a,c),_diff(a,d)); jitter=_diff(c,d)
            scores.append((changed,jitter,round(b[2]*b[3])))
        neg=max(scores[0][:2])
        for count,jitter,area in scores[1:]:
            floor=max(18,round(area*(.023 if probe==PROBES[0] else .012)))
            if count<floor or count<=max(neg*2+8,jitter*2+8):return None,0
    except (OSError,ValueError,TypeError):return None,0
    rs=groups[1]; roi=_roi(rs[-1]['tiles'][slot]['box'] if probe==PROBES[0] else rs[-1]['movesBox'])
    caption="One card revealed" if probe==PROBES[0] else "One turn counted"
    n=min(scores[1][0],scores[2][0])
    s=dict(kind='native-board',key=key,scope=SCOPE,phase=probe,slot=slot,beforeSig=_sig(rs[0]),afterSig=_sig(rs[-1]),
           randomizedFacesNotCompared=True)
    return dict(matched=[caption],visibleResult=caption,resultIsLiteralText=False,surface=s,region=roi,effect=roi,
                targetROI=roi,resultROI=roi,pixels=n,independentReplays=2,hoverUnchanged=True),n
