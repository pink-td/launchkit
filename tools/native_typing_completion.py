"""Bounded browser-native completion evidence for standalone typing practice."""
from __future__ import annotations

import hashlib
import io
import math
import re
import time
from weakref import WeakKeyDictionary

from PIL import Image
from tools import native_typing_proof as T
from tools.native_board_proof import _crop, _diff, _near, _roi

OP = 'typing_complete'
TAG = KIND = 'native-typing-completion'
PROBE = 'typing:finish-visible'
SCOPE = 'native-typing-completion/v1'
CUT = 11
DELAY = 105
_anchors = WeakKeyDictionary()


class TypingRejected(ValueError):
    pass


# Uses the same fixed preview origin/document dimensions as native typing.
# Terminal dialogs may legitimately cover the original input.
PANEL_JS = r"""
(fieldKey) => {
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return null;
 const clean=e=>String(e.textContent||'').trim().replace(/\s+/g,' ');
 function box(e, slice){
   if(!e||e.closest('[hidden],[inert],[aria-hidden=true],template,iframe,nav,header,footer,pre,code'))return null;
   const r=document.createRange();r.selectNodeContents(e);
   if(slice){if(e.childNodes.length!==1||e.firstChild.nodeType!==3)return null;
     r.setStart(e.firstChild,slice[0]);r.setEnd(e.firstChild,slice[1]);}
   const b=r.getBoundingClientRect();
   if(b.width<4||b.height<9||b.top<0||b.left<0||b.right>1600||b.bottom>1000)return null;
   for(let n=e;n;n=n.parentElement){const s=getComputedStyle(n);
     if(s.visibility!=='visible'||s.display==='none'||+s.opacity<.7)return null;}
   const hit=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);
   if(!hit||!(hit===e||e.contains(hit)))return null;
   return [b.left,b.top,b.width,b.height];
 }
 const headings=[...document.querySelectorAll('h1,h2,h3,h4,[role=heading]')].slice(0,150);
 const good=/^(?:typing (?:test|exercise|practice|challenge) (?:complete|completed|finished)|(?:test|exercise|practice|challenge) (?:complete|completed|finished)|completion results)[!.]?$/i;
 const label=/^(accuracy|mistakes|errors|wpm|words per minute|elapsed(?: time)?|duration|time(?: taken| elapsed)?)$/i;
 const num=/^(?:\d{1,3}(?:\.\d{1,2})?\s*%?|\d{1,2}:\d{2}|\d{1,3}(?:\.\d{1,2})?\s*(?:s|sec|seconds|wpm))$/i;
 const channel=n=>/accuracy/i.test(n)?'accuracy':/mistakes|errors/i.test(n)?'mistakes':/wpm|words/i.test(n)?'rate':'time';
 const results=[]; let headingSeen=false;
 for(const h of headings){
   const heading=clean(h),hb=box(h);
   if(!hb||!good.test(heading))continue;
   headingSeen=true;
   for(let root=h.parentElement,level=0;root&&root!==document.body&&level<5;level++,root=root.parentElement){
     const bounds=root.getBoundingClientRect();
     if(bounds.width>1510||bounds.height>850||root.matches('form,nav,header,footer')||
         root.querySelector('input[type=password],input[type=email],input[type=tel],input[type=file],iframe'))break;
     const nodes=[...root.querySelectorAll('div,span,p,label,small,dt,dd,strong,b,output')].slice(0,280);
     const metrics={}; let invalid=false;
     function add(n,v,l,e,labelSlice,valueSlice){
       const k=channel(n), vb=box(e,valueSlice), lb=box(l,labelSlice);
       if(!vb||!lb)return;
       if(metrics[k]){invalid=true;return;}
       metrics[k]={label:n,value:v,box:vb,labelBox:lb};
     }
     for(const e of nodes){
       if(e.children.length)continue;
       const text=clean(e), inline=/^(.{1,24}?)\s*:\s*(.+)$/.exec(text);
       if(inline&&label.test(inline[1])&&num.test(inline[2])){
         const raw=e.textContent, left=raw.toLowerCase().indexOf(inline[1].toLowerCase());
         const end=raw.lastIndexOf(inline[2]);
         if(left>=0&&end>left)add(inline[1],inline[2],e,e,[left,left+inline[1].length],[end,end+inline[2].length]);
         continue;
       }
       if(!label.test(text)||e.parentElement.children.length!==2)continue;
       const other=[...e.parentElement.children].find(x=>x!==e);
       if(!other.children.length&&num.test(clean(other)))add(text,clean(other),e,other);
     }
     if(!invalid&&metrics.accuracy&&metrics.mistakes&&(metrics.rate||metrics.time)){
       results.push({heading,box:hb,metrics});break;
     }
   }
 }
 let field=null;
 if(fieldKey.startsWith('id:'))field=document.getElementById(fieldKey.slice(3));
 else if(fieldKey.startsWith('dom:')){
   field=document.body;
   for(const n of fieldKey.slice(4).split('/')) field=field?.children[Number(n)];
 }
 return {stamp:performance.timeOrigin, headingSeen, panel:results.length===1?results[0]:null,
         fieldDisabled:!!field&&field.matches('textarea,input[type=text],input:not([type])')&&field.disabled,
         disabledFieldValue:field?.disabled?field.value:null};
}
"""
def _panel(page, field):
    return page.evaluate(PANEL_JS, field)


def _valid_prompt(f):
    return f and 14 <= len(f['marks']) <= 100 and T._prefix(f)


def _row(f):
    return dict(i=67000, id=f['fieldKey'], typingKey=f['key'], typingProbe=PROBE,
                label='Typing practice', tag=TAG, type=TAG, box=f['fieldBox'], form=False, hint='')


def _initial(page):
    f, prompt = T._live(page)
    if not _valid_prompt(f) or f['entered']!=0 or f['metric']['value']!=0:
        return None, None
    p = _panel(page, f['fieldKey'])
    return (f,prompt) if p and p.get('stamp')==f['documentStamp'] and not p.get('headingSeen') else (None,None)


def candidate_rows(page):
    f,_ = _initial(page)
    return [_row(f)] if f else []


def _live_anchor(page, f, prompt):
    a = dict(url=page.url, start=f, prompt=prompt, complete=False)
    _anchors[page] = a
    return a


def observe(page):
    a = _anchors.get(page)
    if a is None:
        f, _ = _initial(page)
        return dict(f,kind=KIND,phase='initial') if f else None
    if page.url!=a['url']:
        return None
    start = a['start']
    panel = _panel(page, start['fieldKey'])
    if not panel or panel.get('stamp')!=start['documentStamp']:
        return None
    if panel.get('headingSeen'):
        if not a['complete'] or not panel.get('panel'):
            return None
        return dict(kind=KIND,phase='settled',key=start['key'], documentStamp=start['documentStamp'],
                    promptSha256=start['promptSha256'], elapsed=a['elapsed'], panel=panel['panel'],
                    disabledFieldMatched=bool(panel.get('fieldDisabled') and panel.get('disabledFieldValue')==a['prompt']))
    f, _ = T._live(page)
    if not _valid_prompt(f) or any(f[k]!=start[k] for k in ('documentStamp','key','promptSha256')):
        return None
    return dict(f,kind=KIND,phase='initial' if f['entered']==0 else 'partial')


_INPUT_GUARD_JS=r"""
({key,stamp,value})=>{
 if(location.origin!=='https://preview.invalid'||performance.timeOrigin!==stamp)return false;
 let field=null;
 if(key.startsWith('id:')) field=document.getElementById(key.slice(3));
 else if(key.startsWith('dom:')){
   field=document.body;
   for(const n of key.slice(4).split('/'))field=field?.children[Number(n)];
 }
 if(!field||document.activeElement!==field||!field.matches('textarea,input[type=text],input:not([type])')||
    field.disabled||field.readOnly||field.form||field.closest('form,[hidden],[inert],[aria-hidden=true]')||
    field.value!==value)return false;
 const b=field.getBoundingClientRect(), x=b.left+b.width/2,y=b.top+b.height/2;
 return b.width>=3&&b.height>=8&&x>=0&&y>=0&&x<innerWidth&&y<innerHeight&&document.elementFromPoint(x,y)===field;
}
"""


def _same_focused_input(page,old,value):
    return page.evaluate(_INPUT_GUARD_JS,dict(key=old['fieldKey'],stamp=old['documentStamp'],value=value)) is True


def _interact(page,row,value,checkpoint,positive):
    old,prompt = _initial(page)
    keys=('id','tag','type','typingKey','typingProbe')
    if (not old or value!=PROBE or not isinstance(row,dict) or
        any(_row(old)[k]!=row.get(k) for k in keys) or not _near(row.get('box'),old['fieldBox'])):
        raise TypingRejected('typing_completion_target_changed')
    a = _live_anchor(page,old,prompt)
    x,y,w,h = old['fieldBox']
    if positive:
        page.mouse.click(x+w/2,y+h/2)
        live = observe(page)
        if not live or not live.get('focused'):
            raise TypingRejected('typing_completion_focus_missing')
        now = time.monotonic()
        page.keyboard.type(prompt[:CUT],delay=DELAY)
        part = observe(page)
        if not part or part.get('entered')!=CUT or not part['metric']['value']>0:
            raise TypingRejected('typing_completion_partial_unverified')
    else:
        now = time.monotonic()
        page.mouse.move(x+w/2,y+h/2)
        page.wait_for_timeout(CUT*DELAY)
    if checkpoint is not None:
        checkpoint()
    if positive:
        live = observe(page)
        if not live or not live.get('focused') or live.get('entered')!=CUT:
            raise TypingRejected('typing_completion_field_discontinuity')
        for start in range(CUT,len(prompt),8):
            if not _same_focused_input(page,old,prompt[:start]):
                raise TypingRejected('typing_completion_field_discontinuity')
            page.keyboard.type(prompt[start:start+8],delay=DELAY)
        a.update(complete=True,elapsed=round(time.monotonic()-now,3))
    else:
        page.wait_for_timeout((len(prompt)-CUT)*DELAY)
    return {'at':now,'sentCompletePrompt':positive}


def apply(page,row,value,checkpoint=None):
    return _interact(page,row,value,checkpoint,True)


def hover(page,row,value,checkpoint=None):
    return _interact(page,row,value,checkpoint,False)


def _shown_metric(k, v):
    if not isinstance(v,str) or len(v)>20:
        return None
    patterns={'accuracy':r'100%', 'mistakes':r'0',
              'rate':r'\d{1,3}(?:\.\d{1,2})?(?:\s*[Ww][Pp][Mm])?',
              'time':r'(?:\d{1,2}:[0-5]\d|\d{1,3}(?:\.\d{1,2})?(?:\s*(?:s|sec|seconds))?)'}
    if not re.fullmatch(patterns[k],v):
        return None
    if ':' in v:
        minutes,seconds=map(int,v.split(':'))
        return minutes*60+seconds
    return float(re.match(r'^\d+(?:\.\d+)?',v)[0])


def _proof_panel(f):
    p=f.get('panel')
    if not isinstance(p,dict) or not T._letter_rect(p.get('box')):
        return None
    heading=p.get('heading')
    if not isinstance(heading,str) or not re.fullmatch(
        r'(?:(?:typing )?(?:test|exercise|practice|challenge) (?:complete|completed|finished)|completion results)[!.]?',heading,re.I):
        return None
    m=p.get('metrics')
    if not isinstance(m,dict) or not {'accuracy','mistakes'}<=m.keys() or not {'rate','time'}&m.keys() or not m.keys()<={'accuracy','mistakes','rate','time'}:
        return None
    boxes=[tuple(p['box'])]
    for k,v in m.items():
        if not isinstance(v,dict) or not T._letter_rect(v.get('box')) or not T._letter_rect(v.get('labelBox')):
            return None
        n=_shown_metric(k,v.get('value'))
        label=v.get('label')
        patterns={'accuracy':'accuracy','mistakes':'mistakes|errors',
                  'rate':'wpm|words per minute','time':r'elapsed(?: time)?|duration|time(?: taken| elapsed)?'}
        if not isinstance(label,str) or not re.fullmatch(patterns[k],label,re.I) or n is None:
            return None
        if k=='rate' and not 0<n<=350 or k=='time' and not 0<n<=30:
            return None
        for sub in (v['box'],v['labelBox']):
            b=tuple(sub)
            if b not in boxes:
                boxes.append(b)
    if len(boxes)<4:
        return None
    return boxes


def _observations(run,key):
    if not isinstance(run,dict):
        return None
    raw=run.get('surfaces')
    if not isinstance(raw,list) or len(raw) not in (3,4):
        return None
    seq=[]
    for slot in raw:
        vals=slot if isinstance(slot,list) else [slot]
        vals=[v for v in vals if isinstance(v,dict) and v.get('kind')==KIND and v.get('key')==key]
        if len(vals)!=1:
            return None
        seq.append(vals[0])
    if any(v.get('documentStamp')!=seq[0].get('documentStamp') or
           v.get('promptSha256')!=seq[0].get('promptSha256') for v in seq):
        return None
    return seq


def _images(run,count,progress=None):
    src=run.get('surfaceFrames')
    if src is None:
        fr=run.get('frames')
        if not isinstance(fr,(list,tuple)) or len(fr)<count:
            return None
        src=[fr[0],*fr[-count+1:]]
    if not isinstance(src,(list,tuple)) or len(src)!=count:
        return None
    if progress is not None:
        src=[src[0],progress,*src[1:]]
    old=-math.inf
    times=[]; out=[]
    for pair in src:
        if not isinstance(pair,(list,tuple)) or len(pair)!=2:
            return None
        stamp, data=pair
        if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=old or not isinstance(data,bytes) or not 80<=len(data)<=5_000_000:
            return None
        with Image.open(io.BytesIO(data)) as im:
            if im.size!=(1600,1000) or im.format not in ('JPEG','PNG'):
                return None
            out.append(im.convert('RGB'))
        old=stamp;times.append(stamp)
    return times,out


def _contrast(im, box):
    patch=_crop(im,box).convert('L')
    span=patch.getextrema()
    h=patch.histogram()
    if span[1]-span[0]<39:
        return False
    pivot=(span[1]+span[0])//2
    return min(sum(h[:pivot]),sum(h[pivot:]))>=max(5,int(patch.width*patch.height*.035))


def _sequence(run,key,positive,field_box=None):
    s=_observations(run,key)
    if not s:
        return None
    sig=s[0].get('documentStamp')
    if type(sig) not in (int,float) or not math.isfinite(sig) or sig<=0:
        return None
    progress=run.get('typingProgress')
    separate=isinstance(progress,dict) and 'frame' in progress and isinstance(progress.get('fact'),dict)
    if separate:
        mid=progress['fact']
        if (mid.get('kind'),mid.get('key'),mid.get('promptSha256'),mid.get('documentStamp'))!=(
            KIND,key,s[0].get('promptSha256'),s[0].get('documentStamp')):
            return None
        s=[s[0],mid,*s[1:]]
    expected=['initial','partial',*(['settled']*(len(s)-2))] if positive else ['initial']*len(s)
    if [f.get('phase') for f in s]!=expected:
        return None
    facts=[]
    for f in s[:2] if positive else s:
        fact=T._fact(dict(f,kind='native-typing'))
        if not _valid_prompt(fact):
            return None
        facts.append(fact)
    start=facts[0]; cut=facts[1]
    if field_box is not None and not _near(field_box,start['fieldBox']):
        return None
    if any(not _near(start['fieldBox'],f['fieldBox']) or start['metric']['key']!=f['metric']['key'] or
           len(start['marks'])!=len(f['marks']) for f in facts):
        return None
    if start['entered']!=0 or start['metric']['value']!=0:
        return None
    image_pair=_images(run,len(s)-int(separate),progress.get('frame') if separate else None)
    if not image_pair:
        return None
    times,ims=image_pair
    candidates=[i for i,v in enumerate(start['letterMask'][:CUT]) if v=='1']
    diffs=[T._changed(0,start,cut,ims,i) for i in candidates]
    metric_box=T._union(start['metric']['box'],cut['metric']['box'])
    metric_delta=_diff(_crop(ims[0],metric_box),_crop(ims[1],metric_box))
    if not positive:
        # A fresh app can blink a native caret in its first prompt position;
        # never let that one glyph imply progress or defeat the no-key witness.
        watched=[i for i in candidates if i>0]
        if len(watched)<6 or any(f['entered']!=0 or f['metric']['value']!=0 for f in facts) or metric_delta>8 or any(
                T._changed(0,start,cut,ims,i) for i in watched):
            return None
        # JPEG chroma blocks span 16px. Only ignore directly adjacent pixel
        # leakage at the resting caret, never changed style or changed text.
        cursor=start['glyphs'][0].get('box')
        if not T._letter_rect(cursor):return None
        cx,cy,cw,ch=cursor
        def caret_neighbour(b):
            x,y,w,h=b
            return x<cx+cw+16 and x+w>cx-16 and y<cy+ch+16 and y+h>cy-16
        stable=[i for i in watched if not caret_neighbour(start['glyphs'][i]['box'])]
        if len(stable)<5:return None
        for f,im in zip(facts[1:],ims[1:]):
            if any(not T._same_letter(start['glyphs'][i]['box'],f['glyphs'][i]['box']) or
                   start['glyphs'][i]['style']!=f['glyphs'][i]['style'] for i in watched):
                return None
            if any(_diff(_crop(ims[0],start['glyphs'][i]['box']),_crop(im,start['glyphs'][i]['box']))>9 for i in stable):
                return None
        return dict(start=start,pixels=0,phases=s)
    if (times[1]-times[0]<.95 or cut['entered']!=CUT or cut['metric']['name']!='WPM' or
        not 0<cut['metric']['value']<=350 or metric_delta<12 or sum(bool(d) for d in diffs)<6):
        return None
    roi=None; end_pixels=[]
    for f,im in zip(s[2:],ims[2:]):
        elapsed=f.get('elapsed')
        bb=_proof_panel(f)
        if (not bb or type(elapsed) not in (int,float) or not math.isfinite(elapsed) or
            not max(1.0,len(start['marks'])*.075)<=elapsed<=14.0 or f.get('disabledFieldMatched') is not True):
            return None
        changed=[]
        for b in bb:
            if not _contrast(im,b):
                return None
            old=_crop(ims[0],b); mid=_crop(ims[1],b); cur=_crop(im,b)
            d=min(_diff(old,cur),_diff(mid,cur))
            if d>=max(12,int(cur.width*cur.height*.075)):
                changed.append(d)
        if len(changed)<4 or not any(changed):
            return None
        bound=bb[0]
        for b in bb[1:]:
            bound=T._union(bound,b)
        if bound[2]*bound[3]>1600*1000*.55 or (roi is not None and not _near(roi,bound)):
            return None
        if f['panel']['metrics']['accuracy']['value']!=s[-1]['panel']['metrics']['accuracy']['value']:
            return None
        roi=bound;end_pixels.append(sum(changed))
    return dict(start=start,pixels=min(end_pixels),phases=s,roi=_roi(roi),
                glyphROI=_roi(tuple(T._union(start['glyphs'][candidates[0]]['box'],start['glyphs'][candidates[-1]]['box']))))


def _signature(k,phase):
    return hashlib.sha256(f'{SCOPE}:{k}:{phase}'.encode()).hexdigest()


def verify(negative,one,two,plan):
    try:
        if not isinstance(plan,list) or len(plan)!=1:return None,0
        p=plan[0];row=p.get('row')
        if p.get('op')!=OP or p.get('value')!=PROBE or not isinstance(row,dict) or row.get('tag')!=TAG:
            return None,0
        key=row['typingKey']
        ss=[_sequence(run,key,i>0,row.get('box')) for i,run in enumerate((negative,one,two))]
        if not all(ss) or len({t['start']['documentStamp'] for t in ss})!=3:
            return None,0
        finish=ss[1]['phases'][-1];px=min(ss[1]['pixels'],ss[2]['pixels'])
        m=finish['panel']['metrics']
        accuracy=_roi(m['accuracy']['box'])
        heading=_roi(finish['panel']['box'])
        mistakes=_roi(m['mistakes']['box'])
        surface=dict(kind=KIND,scope=SCOPE,probe=PROBE,key=key,beforeSig=_signature(key,'initial'),
                     afterSig=_signature(key,'settled'),resultROI=accuracy,panelROI=ss[1]['roi'],
                     accuracyROI=accuracy,headingROI=heading,mistakesROI=mistakes,value='100%',
                     heading=finish['panel']['heading'],accuracy=m['accuracy']['value'],
                     mistakes=m['mistakes']['value'],independentCompletionSessions=2,literalText=True,
                     sameVisiblePromptCompleted=True,focusOnlyUnchanged=True,syntheticPerformance=True,
                     disabledFieldMatched=finish['disabledFieldMatched'] if 'disabledFieldMatched' in finish else False)
        return dict(surface=surface,matched=['100%'],visibleResult='100%',
                    region=ss[1]['roi'],effect=ss[1]['roi'],targetROI=accuracy,resultROI=accuracy,
                    glyphROI=ss[1]['glyphROI'], pixels=px,independentReplays=2,
                    negativeControlPassed=True,resultIsLiteralText=True),px
    except (ArithmeticError,AttributeError,IndexError,KeyError,OSError,TypeError,ValueError):
        return None,0


def _unwrap(surface):
    return surface.get('surface',surface) if isinstance(surface,dict) else {}


def state_at(records,surface):
    sf=_unwrap(surface)
    if sf.get('kind')!=KIND or sf.get('scope')!=SCOPE:
        return None
    vals=records if isinstance(records,list) else [records]
    vals=[v for v in vals if isinstance(v,dict) and v.get('kind')==KIND and v.get('key')==sf.get('key')]
    if len(vals)!=1:
        return None
    v=vals[0]
    if v.get('phase')=='settled' and v.get('disabledFieldMatched') is True and _proof_panel(v):
        return _signature(sf['key'],'settled')
    if v.get('phase')=='initial':
        f=T._fact(dict(v,kind='native-typing'))
        if _valid_prompt(f) and f['entered']==0 and f['metric']['value']==0:
            return _signature(sf['key'],'initial')
    return None


def visible_in(run,phaseIndex,surface):
    sf=_unwrap(surface)
    if sf.get('kind')!=KIND or sf.get('scope')!=SCOPE or type(phaseIndex) is not int:
        return False
    try:
        g=_sequence(run,sf.get('key'),True)
        near_roi=lambda a,b:len(a)==len(b)==4 and max(abs(x-y) for x,y in zip(a,b))<=.015
        if not g or not near_roi(g['roi'],sf['panelROI']):
            return False
        phases=g['phases']
        if isinstance(run.get('typingProgress'),dict):
            phases=[phases[0],*phases[2:]]
        ph=phases[phaseIndex]
        return bool(ph['phase']=='settled' and
                    near_roi(_roi(ph['panel']['metrics']['accuracy']['box']),sf['accuracyROI']))
    except (ArithmeticError,IndexError,KeyError,OSError,TypeError,ValueError):
        return False