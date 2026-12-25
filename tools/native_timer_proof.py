"""Native visual timer transport proof. Reads only visible DOM and screenshots."""
from __future__ import annotations
import hashlib, io, json, math, re, time
from tools.native_board_proof import _captures, _crop, _diff, _near, _rect, _roi

OP='timer_transport'
PROBES=('timer:start','timer:pause')
TAG='native-timer-button'
SCOPE='native-clock-transport-v1'
W,H=1600,1000
_SAMPLE_RE=re.compile(r'(?:(?:[0-9]{1,2}):)?[0-9]{1,2}:[0-5][0-9]')

JS=r"""
()=> {
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000||Math.abs(scrollY)>.35||Math.abs(scrollX)>.35)return null;
 const bad='form,dialog,[role=dialog],nav,header,footer,iframe,[hidden],[inert],[aria-hidden=true],[contenteditable]:not([contenteditable=false])';
 const words=s=>String(s||'').trim().replace(/\s+/g,' ');
 const semantic=e=>e.matches('[role=timer]')||
   /(?:^|[-_\s])(?:timer|clock|countdown|stopwatch|pomodoro)(?:[-_\s]|$)/i.test(
      [e.id,e.getAttribute('class'),e.getAttribute('aria-label')].join(' '))||
   /^(?:timer|clock|countdown|stopwatch)(?:Display|Widget|Box|Panel|Controls?)$/i.test(e.id||'');
 function box(b){
  if(![b.left,b.top,b.width,b.height].every(Number.isFinite)||b.width<5||b.height<5||
      b.left<-.35||b.top<-.35||b.right>innerWidth+.35||b.bottom>innerHeight+.35)return null;
  let x=Math.max(0,b.left),y=Math.max(0,b.top);
  return [x,y,Math.min(b.right,innerWidth)-x,Math.min(b.bottom,innerHeight)-y];
 }
 function visible(e,r){
  if(!e||e.closest(bad)||!r)return false;
  for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
    let s=getComputedStyle(n);if(s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.7)return false;
  }
  const hit=document.elementFromPoint(r[0]+r[2]/2,r[1]+r[3]/2);
  return !!hit&&(hit===e||e.contains(hit));
 }
 function key(e){
  if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
  const p=[];
  for(let n=e;n&&n.parentElement&&n!==document.body&&p.length<7;n=n.parentElement){
   const i=Array.prototype.indexOf.call(n.parentElement.children,n);
   if(i<0||i>999)return null;p.unshift(i);if(n.parentElement===document.body)return 'dom:'+p.join('/');
  }
  return null;
 }
 function concealed(e,n){
  if(e.closest('form,dialog,[role=dialog],nav,header,footer,iframe,[inert],[contenteditable]:not([contenteditable=false])'))return false;
  for(let q=e;q;q=q.parentElement){
   if(q.hidden||getComputedStyle(q).display==='none'||getComputedStyle(q).visibility==='hidden')return true;
   if(q===n)break;
  }
  return false;
 }
 const readouts=[];
 for(const e of Array.from(document.querySelectorAll('div,span,p,time,output,[role=timer]')).slice(0,2400)){
  if(e.children.length)continue;
  const ns=Array.from(e.childNodes).filter(n=>n.nodeType===3&&words(n.nodeValue));
  if(ns.length!==1)continue;
  const raw=ns[0].nodeValue,s=raw.trim();
  if(!/^(?:\d{1,2}:)?\d{1,2}:[0-5]\d$/.test(s))continue;
  const t=s.split(':').map(Number);
  if(t.length===3&&t[1]>=60)continue;
  const range=document.createRange(),a=raw.indexOf(s);
  range.setStart(ns[0],a);range.setEnd(ns[0],a+s.length);
  const glyph=box(range.getBoundingClientRect());
  if(range.getClientRects().length!==1||!visible(e,glyph)||glyph[2]<14||glyph[3]<10)continue;
  if(key(e))readouts.push({e,key:key(e),glyph,display:s});
  if(readouts.length>24)return null;
 }
 let matches=[];
 for(const r of readouts){
  // Stop at a genuinely named region, never body or an unrelated sibling.
  for(let n=r.e,depth=0;n&&n!==document.body&&depth<=5;n=n.parentElement,depth++){
   if(n.closest(bad)||(!semantic(r.e)&&!semantic(n)))continue;
   if(readouts.filter(q=>n.contains(q.e)).length!==1||n.querySelector('form,textarea,iframe,[contenteditable]:not([contenteditable=false])'))continue;
   const extras=[...n.querySelectorAll('input,select')];
   if(extras.length&&(!semantic(r.e)||!n.matches('main,[role=main]')||extras.length>4||
     extras.some(e=>!e.matches('input[type=number]')||e.parentElement===r.e.parentElement)))continue;
   const buttons=n.querySelectorAll('button'),controls={};let ambiguous=false;
   if(buttons.length>25)continue;
   for(const b of buttons){
    if(b.form||b.hasAttribute('formaction')||b.hasAttribute('formtarget'))continue;
    const label=words(b.getAttribute('aria-label')||b.innerText||b.title||b.textContent);
    const m=/^(start|resume|pause)(?:\s+(?:the\s+)?(?:timer|clock|countdown|stopwatch))?$/i.exec(label);
    if(!m)continue;
    const q=m[1].toLowerCase()==='pause'?'pause':'start',k=key(b);
    const rect=box(b.getBoundingClientRect());
    if(!visible(b,rect)){
     if(!concealed(b,n))continue;
     if(!k||q in controls){ambiguous=true;break}
     controls[q]={key:k,box:null,enabled:false};continue;
    }
    const x=rect[0]+rect[2]/2,y=rect[1]+rect[3]/2;
    if(document.elementFromPoint(x,y)?.closest('button')!==b||
       Math.abs(x-(r.glyph[0]+r.glyph[2]/2))>490||Math.abs(y-(r.glyph[1]+r.glyph[3]/2))>300)continue;
    if(!k||q in controls){ambiguous=true;break}
    controls[q]={key:k,box:rect,enabled:!b.disabled&&!/^(?:true)$/i.test(b.getAttribute('aria-disabled')||'')};
   }
   if(ambiguous)break;
   const phases=Object.keys(controls),live=phases.filter(q=>controls[q].box);
   if(live.length===2){
    if(extras.length)continue;
    matches.push({kind:'native-timer',key:r.key,display:r.display,box:r.glyph,controls});break;
   }
   if(live.length!==1||!controls[live[0]].enabled)continue;
   if(phases.length===2){
    matches.push({kind:'native-timer',key:r.key,display:r.display,box:r.glyph,transport:'alternating',controls});break;
   }
   if(phases.length===1){
    const first=live[0],other=first==='start'?'pause':'start';
    controls[other]={key:controls[first].key,box:null,enabled:false};
    matches.push({kind:'native-timer',key:r.key,display:r.display,box:r.glyph,transport:'shared',controls});break;
   }
  }
 }
 return matches.length===1?matches[0]:null;
}
"""
class TimerRejected(ValueError):pass


def _seconds(s):
    if not isinstance(s,str) or not _SAMPLE_RE.fullmatch(s):return None
    a=list(map(int,s.split(':')))
    if len(a)==3 and a[1]>=60:return None
    return sum(v*60**i for i,v in enumerate(a[::-1]))


def _record(r):
    key=lambda x:isinstance(x,str) and bool(re.fullmatch(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,6})',x))
    if (not isinstance(r,dict) or r.get('kind')!='native-timer' or not key(r.get('key')) or
        _seconds(r.get('display')) is None or not _rect(r.get('box')) or not isinstance(r.get('controls'),dict)):
        return None
    u=r['controls']
    if set(u)!={'start','pause'} or any(not isinstance(c,dict) or not key(c.get('key')) or
        (c.get('box') is not None and not _rect(c['box'])) or type(c.get('enabled')) is not bool for c in u.values()):return None
    if r['key'] in (u['start']['key'],u['pause']['key']):return None
    shape=r.get('transport')
    equal=u['start']['key']==u['pause']['key']
    if shape is None:
        if equal or any(c.get('box') is None for c in u.values()):return None
    elif shape in ('alternating','shared'):
        if equal!=(shape=='shared') or sorted((c.get('box') is not None,c['enabled']) for c in u.values())!=[(False,False),(True,True)]:
            return None
    else:return None
    return r


def observe(page):
    if not str(page.url).startswith('https://preview.invalid/'):return None
    return _record(page.evaluate(JS))


def _rows(r):
    if not r:return []
    vals=[]
    for i,value in enumerate(PROBES):
        name=value.split(':')[-1];c=r['controls'][name]
        if not c['enabled']:continue
        x,y,w,h=c['box']
        vals.append(dict(i=46000+i,id=c['key'],timerKey=r['key'],timerSlot=i,timerPhase=value,
                         label=name.title(),tag=TAG,type=TAG,box=c['box'],point=[x+w/2,y+h/2],form=False,hint=''))
    return vals


def candidate_rows(page):return _rows(observe(page))


def _act(page,row,value,move):
    live=next((r for r in candidate_rows(page) if r['timerPhase']==value),None)
    if (not isinstance(row,dict) or not live or
        any(live[k]!=row.get(k) for k in ('tag','type','id','timerKey','timerSlot','timerPhase')) or
        not _near(live['box'],row.get('box'))):raise TimerRejected('native_timer_target_changed')
    (page.mouse.move if move else page.mouse.click)(*live['point'])
    return True


def apply(page,row,value):return _act(page,row,value,False)
def hover(page,row,value):return _act(page,row,value,True)


def _from(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)):return None
    rr=[v for v in records if isinstance(v,dict) and v.get('kind')=='native-timer' and v.get('key')==key]
    return _record(rr[0]) if len(rr)==1 else None


def _group(run,key):
    if not isinstance(run,dict) or not isinstance(run.get('surfaces'),list) or len(run['surfaces'])!=3:return None
    g=[_from(p,key) for p in run['surfaces']]
    if not all(g):return None
    a=g[0]
    for b in g:
        x,y,w,h=a['box'];xx,yy,ww,hh=b['box']
        if (abs(x+w/2-xx-ww/2)>12 or abs(h-hh)>4 or abs(w-ww)>22 or
            not _same_controls(a,b)):return None
        dy=yy-y
        if abs(dy)>4:
            shape=a.get('transport')
            qa,qb=_active(a),_active(b)
            if shape not in ('shared','alternating') or qa==qb or abs(dy)>26:return None
            if abs(b['controls'][qb]['box'][1]-a['controls'][qa]['box'][1]-dy)>2.5:return None
    return g


def _active(record):
    return next((q for q,c in record['controls'].items() if c['enabled'] and c['box']),None)


def _same_controls(a,b):
    shape=a.get('transport')
    if shape!=b.get('transport') or any(a['controls'][q]['key']!=b['controls'][q]['key'] for q in a['controls']):
        return False
    if shape is None:
        return all(_near(a['controls'][q]['box'],b['controls'][q]['box']) for q in a['controls'])
    qa,qb=_active(a),_active(b)
    x,y,w,h=a['controls'][qa]['box'];xx,yy,ww,hh=b['controls'][qb]['box']
    # Different labels may change the button width; keep it in one visual transport slot.
    shift=b['box'][1]-a['box'][1]
    return (abs(shift)<=26 and abs(x+w/2-xx-ww/2)<=44 and abs(yy-y-shift)<=14 and
            abs(w-ww)<=70 and abs(h-hh)<=14)


def _transport_key(record):
    if record.get('transport') is None:return None
    return hashlib.sha256(json.dumps([record['transport'],record['controls']['start']['key'],
                                      record['controls']['pause']['key']],separators=(',',':')).encode()).hexdigest()


def _transition(group, phase, moved):
    if group[0].get('transport') is None:return True
    origin=phase.split(':')[-1]
    other='pause' if origin=='start' else 'start'
    return [_active(r) for r in group]==[origin,*([other if moved else origin]*2)]


def _vals(g):return [_seconds(r['display']) for r in g]


def _source_frames(run):
    a=run.get('surfaceFrames')
    if a is None:
        f=run.get('frames')
        if not isinstance(f,(tuple,list)) or len(f)<3:return None
        a=(f[0],f[-2],f[-1])
    if not isinstance(a,(tuple,list)) or len(a)!=3:return None
    if any(not isinstance(f,(tuple,list)) or len(f)!=2 or type(f[0]) not in (int,float)
           or not math.isfinite(f[0]) for f in a):return None
    dt=[a[i+1][0]-a[i][0] for i in range(2)]
    return dt if 1.05<=dt[0]<=5.0 and 1.05<=dt[1]<=3.4 else None


def _trend(vals,dts=None):
    diffs=[vals[i+1]-vals[i] for i in range(2)]
    direction=1 if diffs[0]>0 else -1
    if not all(1<=direction*x<=4 for x in diffs):return None
    if dts and any(abs(abs(d)-t)>1.25 for d,t in zip(diffs,dts)):return None
    return direction


def _surface(v):
    return v.get('surface',v) if isinstance(v,dict) else {}


def _around(b,c,d):
    l=min(b[0],c[0],d[0]); t=min(b[1],c[1],d[1])
    r=max(p[0]+p[2] for p in (b,c,d));s=max(p[1]+p[3] for p in (b,c,d))
    return l,t,r-l,s-t


def _pixel_contrast(im):
    p=im.convert('L').histogram()
    size=im.width*im.height
    return sum(p[:92])>=max(8,size*.013) and sum(p[157:])>=max(8,size*.013)


def capture_visible_pause_leadin(page, row, expected, photo, check):
    """Record one real running tick *before* activating the original Pause."""
    if (not isinstance(row,dict) or not isinstance(expected,dict) or row.get('timerPhase')!=PROBES[1] or
        expected.get('phase')!=PROBES[1] or expected.get('kind')!='native-timer' or
        expected.get('scope')!=SCOPE or expected.get('key')!=row.get('timerKey') or
        expected.get('direction') not in (-1,1) or expected.get('transport') is not None):
        raise TimerRejected('pause_leadin_not_bound_to_one_native_timer')
    direction=expected['direction']

    def read():
        check()
        r=observe(page)
        live=next((x for x in _rows(r) if x['timerPhase']==PROBES[1]),None)
        if (not live or r.get('transport') is not None or
            any(row.get(k)!=live.get(k) for k in ('id','timerKey','timerPhase','tag','type')) or
            not _near(live['box'],row.get('box'))):
            raise TimerRejected('pause_leadin_lost_its_original_clock_or_control')
        return r

    def same(a,b):
        x,y,w,h=a['box'];xx,yy,ww,hh=b['box']
        return (_same_controls(a,b) and abs(x+w/2-xx-ww/2)<=12 and
                abs(y-yy)<=3 and abs(h-hh)<=4 and abs(w-ww)<=22)

    def paint(a,b,before,after):
        from PIL import Image
        rect=_around(a['box'],b['box'],b['box'])
        try:
            with Image.open(io.BytesIO(before[1])) as one, Image.open(io.BytesIO(after[1])) as two:
                if one.size!=(W,H) or two.size!=(W,H) or one.format!='JPEG' or two.format!='JPEG':
                    return False
                u,v=_crop(one.convert('RGB'),rect),_crop(two.convert('RGB'),rect)
                floor=max(12,min(85,int(rect[3]*.40)))
                return _pixel_contrast(u) and _pixel_contrast(v) and _diff(u,v)>=floor
        except (OSError,ValueError,TypeError):
            return False

    start_clock=time.monotonic()
    for _ in range(3):
        a=read();begin=photo();b=read()
        if same(a,b) and a['display']==b['display']:
            break
    else:
        raise TimerRejected('pause_leadin_has_no_stable_original_baseline_frame')

    while time.monotonic()-start_clock<1.8:
        c=read()
        if not same(a,c):
            raise TimerRejected('pause_leadin_lost_its_original_clock_or_control')
        delta=direction*(_seconds(c['display'])-_seconds(a['display']))
        if delta==1:
            final=photo();d=read()
            if (same(c,d) and d['display']==c['display'] and
                0<final[0]-begin[0]<=1.8 and paint(a,c,begin,final)):
                return {'before':begin,'beforeClickFrame':final,'beforeClick':c,
                        'baselineSeconds':_seconds(a['display']),'beforeClickSeconds':_seconds(c['display'])}
            raise TimerRejected('pause_leadin_tick_not_visible_in_the_original_pixels')
        if delta!=0:
            raise TimerRejected('pause_leadin_clock_did_not_advance_one_real_second')
        page.wait_for_timeout(62)
    raise TimerRejected('pause_leadin_has_no_real_tick_before_click')


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    p=plan[0];phase=p.get('value');row=p.get('row')
    if p.get('op')!=OP or phase not in PROBES or not isinstance(row,dict) or row.get('tag')!=TAG:return None,0
    key=row.get('timerKey')
    runs=(negative,one,two); gs=[_group(r,key) for r in runs]
    if not all(gs):return None,0
    for i,g in enumerate(gs):
        if not _same_controls(gs[0][0],g[0]) or not _transition(g,phase,i!=0):return None,0
        c=next((s for s in _rows(g[0]) if s['timerPhase']==phase),None)
        if not c or c['id']!=row.get('id') or not _near(c['box'],row.get('box')):return None,0
    vals=[_vals(g) for g in gs];dts=[_source_frames(r) for r in runs]
    if not all(dts):return None,0
    if phase==PROBES[0]:
        spans=[_trend(v,d) for v,d in zip(vals[1:],dts[1:])]
        if spans[0] not in (1,-1) or spans[0]!=spans[1] or len(set(vals[0]))!=1 or len({v[0] for v in vals})!=1:return None,0
        direction=spans[0]
    else:
        direction=_trend(vals[0],dts[0])
        if (direction not in (1,-1) or max(v[0] for v in vals)-min(v[0] for v in vals)>5 or
            any(v[1]!=v[2] or not 0<=direction*(v[1]-v[0])<=1 for v in vals[1:])):return None,0
    try:
        peak=[]
        for i,(run,g) in enumerate(zip(runs,gs)):
            images=_captures(run)
            if images is None:return None,0
            # Timer controls can hide a neighboring settings row. Align the measured
            # digit rectangles themselves; screen/panel translation is not a tick.
            y0=g[0]['box'][1]
            shifts=[round(r['box'][1])-round(y0) for r in g]
            rect=_around(*([r['box'][0],r['box'][1]-dy,r['box'][2],r['box'][3]] for r,dy in zip(g,shifts)))
            a,b,c=(_crop(f,[rect[0],rect[1]+dy,rect[2],rect[3]]) for f,dy in zip(images,shifts))
            if not all(_pixel_contrast(f) for f in (a,b,c)):return None,0
            pair=(_diff(a,b),_diff(b,c))
            floor=max(12,min(85,int(rect[3]*.40)))
            moving=(i!=0)==(phase==PROBES[0])
            if moving:
                if min(pair)<floor:return None,0
            else:
                if pair[1]>max(8,floor//2):return None,0
                if vals[i][0]==vals[i][1] and pair[0]>max(8,floor//2):return None,0
            peak.append(min(pair) if moving else max(floor, min(pair)))
    except (ValueError,OSError,TypeError):return None,0
    t=gs[1][-1];roi=_roi(t['box']);cap='Timer started and advanced' if phase==PROBES[0] else 'Timer paused and held'
    sig=lambda v:hashlib.sha256(json.dumps([SCOPE,key,v]).encode()).hexdigest()
    surface=dict(kind='native-timer',scope=SCOPE,key=key,phase=phase,direction=direction,
        baselineSeconds=vals[1][0],observedSeconds=vals[1][-1],
        beforeSig=sig('idle' if phase==PROBES[0] else 'advancing'),
        afterSig=sig('advancing' if phase==PROBES[0] else 'held'))
    if t.get('transport'):surface.update(transport=t['transport'],transportKey=_transport_key(t))
    pixels=min(peak[1:]) if phase==PROBES[0] else peak[0]
    return dict(matched=[cap],visibleResult=t['display'],resultIsLiteralText=True,surface=surface,
        region=roi,effect=roi,targetROI=roi,resultROI=roi,pixels=pixels,independentReplays=2,
        negativeControlPassed=True,hoverUnchanged=phase==PROBES[0]),pixels


def shows(run,phaseIndex,surface):
    s=_surface(surface)
    if s.get('kind')!='native-timer' or s.get('scope')!=SCOPE or phaseIndex not in (0,1,2,-1):return False
    g=_group(run,s.get('key'));d=s.get('direction')
    if not g or d not in (-1,1) or phaseIndex==0:return False
    v=_vals(g)
    if s.get('transport')!=g[0].get('transport') or s.get('transportKey')!=_transport_key(g[0]):return False
    if s.get('phase')==PROBES[0]:
        return _transition(g,PROBES[0],True) and _trend(v)==d and abs(v[0]-s['baselineSeconds'])<=1
    return (s.get('phase')==PROBES[1] and _transition(g,PROBES[1],True) and v[1]==v[2] and 0<=d*(v[1]-v[0])<=1 and
            abs(v[0]-s['baselineSeconds'])<=5)


def linked(run,previous,nextSurface):
    a,b=_surface(previous),_surface(nextSurface)
    if (a.get('kind')!=b.get('kind') or b.get('kind')!='native-timer' or
        (a.get('phase'),b.get('phase'))!=PROBES or a.get('key')!=b.get('key') or
        a.get('direction')!=b.get('direction') or a.get('transport')!=b.get('transport') or
        a.get('transportKey')!=b.get('transportKey') or
        a.get('afterSig')!=b.get('beforeSig')):
        return False
    g=_group(run,b['key']);d=a.get('direction')
    if not g or d not in (1,-1) or not shows(run,-1,b):return False
    v=_vals(g)
    return 1<=d*(v[0]-a['baselineSeconds'])<=12 and abs(v[0]-a['observedSeconds'])<=8
