"""Observe one native local calendar creation/readback path. No schedule manipulation."""
from __future__ import annotations
import calendar
import datetime
import math
import re
import weakref
from urllib.parse import urlsplit

TITLE='Studio review block'
OP='calendar_step'
TAG='native-calendar-control'
PROBES=('calendar:open','calendar:title','calendar:commit','calendar:day','calendar:date')
LABELS=('Open local event form','Enter fixture event title','Add local event','Show events on chosen date','Set bounded fixture date')
ANCHORS=weakref.WeakKeyDictionary()
WATCH=weakref.WeakSet()
W,H=1600,1000
SOURCE=r"""
(anchor)=>{
 'use strict';
 if(location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const clean=s=>String(s||'').trim().replace(/\s+/g,' ');
 const months='january february march april may june july august september october november december'.split(' ');
 const full='(?:'+months.join('|')+')';
 const monthRx=new RegExp('^('+full+')\\s+(\\d{4})$','i');
 const bad='a[href],iframe,object,embed,[hidden],[inert],[aria-hidden=true],nav,[role=menu],[contenteditable]:not([contenteditable=false])';
 const secret=/\b(?:login|sign in|sign up|password|account|invite|share|sync|delete|remove|payment|email|subscribe|credential)\b|登录|登錄|注册|密碼|密码|共享|邀请|邀請|同步|删除|刪除|付款/i;
 const title='Studio review block';
 function visible(e,{hit=false,scope=null,tiny=false}={}){
    if(!e||e.closest(bad)||scope&&!scope.contains(e))return null;
    const r=e.getBoundingClientRect(),m=tiny?2:5;
    if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<-.35||r.y<-.35||r.width<m||r.height<m||
        r.right>innerWidth+.35||r.bottom>innerHeight+.35)return null;
    for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
      const s=getComputedStyle(n);if(s.display==='none'||s.visibility!=='visible'||+s.opacity<.4)return null;
    }
    const x=Math.max(0,r.x),y=Math.max(0,r.y),w=Math.min(innerWidth,r.right)-x,h=Math.min(innerHeight,r.bottom)-y;
    if(hit){
      const z=document.elementFromPoint(x+w/2,y+h/2);
      if(!z||!(z===e||e.contains(z))||z.closest('a[href],iframe,[hidden],[inert]'))return null;
      const c=z.closest('button,[role=button],input,textarea,select,[contenteditable]:not([contenteditable=false])');
      if(c&&c!==e&&e.contains(c))return null;
    }
    return [x,y,w,h];
 }
 function textBox(el,text){
    const vb=visible(el);if(!vb)return null;
    const walk=document.createTreeWalker(el,NodeFilter.SHOW_TEXT);let n,chosen=null,limit=24;
    while(limit--&&(n=walk.nextNode())){
       if(clean(n.nodeValue)!==text||n.parentElement.closest(bad))continue;
       const q=document.createRange();q.selectNodeContents(n);
       if(q.getClientRects().length!==1)continue;
       const r=q.getBoundingClientRect();if(r.width<5||r.height<5||r.x<0||r.y<0||r.right>innerWidth||r.bottom>innerHeight)continue;
       if(chosen)return null;chosen=[r.x,r.y,r.width,r.height];
    }
    return chosen||vb;
 }
 function digits(s,pad){return String(s).padStart(pad,'0');}
 function exactDate(s){
    s=clean(s).replace(/,/g,'');
    if(/^\d{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12]\d|3[01])$/.test(s))return s;
    const say=new RegExp('^(?:[A-Za-z]+\\s+)?('+full+')\\s+(\\d{1,2})\\s+(\\d{4})$','i');
    const alt=new RegExp('^(\\d{1,2})\\s+('+full+')\\s+(\\d{4})$','i');
    const a=s.match(say),b=s.match(alt);
    if(a)return a[3]+'-'+digits(months.indexOf(a[1].toLowerCase())+1,2)+'-'+digits(a[2],2);
    if(b)return b[3]+'-'+digits(months.indexOf(b[2].toLowerCase())+1,2)+'-'+digits(b[1],2);
    return null;
 }
 const path=location.pathname;
 if(!/^\/[A-Za-z0-9_./%~-]{0,160}$/.test(path)||!Number.isFinite(performance.timeOrigin))return null;
 const scoped=anchor&&anchor.path===path&&anchor.stamp===performance.timeOrigin&&/^\d{4}-\d{2}$/.test(anchor.month);
 const base={kind:'native-calendar',key:path,stamp:performance.timeOrigin};
 const heads=Array.from(document.querySelectorAll('h1,h2,h3,h4,[role=heading],p,span')).slice(0,1000);
 if(secret.test(document.title)||heads.some(el=>visible(el)&&secret.test(clean(el.innerText))&&el.matches('h1,h2,[role=heading]')))return null;
 if(Array.from(document.querySelectorAll('input[type=password],input[type=email]')).some(el=>visible(el)))return null;
 const nOpen=/^(?:add|new|create) (?:an? )?event[ .…+]*$/i;
 const nCommit=/^(?:(?:add|create|save) (?:an? )?event|save)[ .…]*$/i;
 const nCancel=/^(?:cancel|close)[ .×]*$/i;
 const tag=e=>clean(e.getAttribute('aria-label')||e.innerText||e.value);
 function dayProof(){
    const pairs=[];
    for(const h of heads){
       const t=clean(h.innerText);
       if(!h.matches('h1,h2,h3,h4,[role=heading]')||!/^events on\s+/i.test(t))continue;
       const b=textBox(h,t),date=exactDate(t.replace(/^events on\s+/i,''));
       if(b&&date)pairs.push({h,date,b});
    }
    if(pairs.length!==1)return null;
    const a=pairs[0], hits=[];
    const region=a.h.closest('section,article,[role=region],[role=dialog],dialog')||a.h.parentElement;
    for(const e of Array.from(region.querySelectorAll('li,div,p,span,strong,h3,h4,[role=listitem]')).slice(0,180)){
       if(e.closest('form,button,[role=button]')||e.children.length||clean(e.innerText)!==title)continue;
       const b=textBox(e,title);
       if(b&&Math.abs(b[0]-a.b[0])<800&&b[1]>=a.b[1]&&b[1]<a.b[1]+500)hits.push(b);
    }
    return hits.length===1?{date:a.date,headerBox:a.b,titleBox:hits[0],visibleTitle:title}:null;
 }
 if(scoped&&anchor.date&&!anchor.opening){
    const d=dayProof();
    if(d&&d.date===anchor.date&&anchor.reading)return {...base,stage:'day',month:anchor.month,...d};
 }
 // The private initial grid can predate an open overlay. Never use it to
 // admit an unrelated form or to attest any newly created marker.
 if(scoped&&anchor.opening){
    const forms=Array.from(document.forms).filter(e=>visible(e));
    if(forms.length!==1)return null;
    const f=forms[0];
    if(['action','target','method','enctype','novalidate'].some(x=>f.hasAttribute(x))||f.querySelector('a[href],textarea,select,iframe,[contenteditable]'))return null;
    const es=Array.from(f.elements);
    if(es.length<3||es.length>4||es.some(e=>e.form!==f||!f.contains(e)||e.disabled||
       ['formaction','formtarget','formmethod','formenctype','formnovalidate'].some(k=>e.hasAttribute(k))))return null;
    const di=es.filter(e=>e.matches('input[type=date]'));
    const ti=es.filter(e=>e.matches('input')&&e.type==='text'&&!e.readOnly);
    if(di.length!==1||ti.length!==1)return null;
    const t=ti[0],date=exactDate(di[0].value),tbox=visible(t,{hit:true,scope:f}),db=visible(di[0],{hit:true,scope:f});
    const expected=anchor.dateSet?anchor.date:anchor.defaultDate;
    if(!tbox||!db||di[0].readOnly||!date||!date.startsWith(anchor.month+'-')||expected&&date!==expected)return null;
    const label=/^(?:event(?: title| name)?|title|name|event summary)$/i;
    function hasLabel(){
       const aria=clean(t.getAttribute('aria-label'));
       if(aria)return label.test(aria);
       const labels=Array.from(t.labels||[]).filter(l=>l.control===t&&visible(l)&&label.test(clean(l.innerText)));
       if(labels.length===1)return true;
       if(labels.length>1||Array.from(t.labels||[]).length)return false;
       const semantic=clean(t.id||t.name).replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[-_]/g,' ');
       const siblings=Array.from(t.parentElement.children).filter(e=>e!==t&&e.matches('label,span,p')&&visible(e)&&label.test(clean(e.innerText)));
       return label.test(semantic)&&siblings.length===1&&t.parentElement.querySelectorAll('input').length===1;
    }
    if(!hasLabel())return null;
    const others=es.filter(e=>e!==di[0]&&e!==t);
    if(others.some(e=>!e.matches('button,input[type=button],input[type=submit]')||!visible(e,{hit:true,scope:f})))return null;
    const commits=others.filter(e=>nCommit.test(tag(e))&&!secret.test(tag(e)));
    if(commits.length!==1||others.some(e=>e!==commits[0]&&(!nCancel.test(tag(e))||e.type==='submit')))return null;
    if(t.value!==''&&t.value!==title)return null;
    return {...base,stage:'form',month:anchor.month,date,dateBox:db,titleBox:tbox,titleEntered:t.value===title,
            commitBox:visible(commits[0],{hit:true,scope:f}),markBox:null,visibleTitle:null};
 }
 const mh=[];
 const monthHeads=[...new Set([...heads,...Array.from(document.querySelectorAll('[aria-live="polite"]')).slice(0,120)])];
 for(const e of monthHeads){
    if(!visible(e)||e.children.length)continue;
    const t=clean(e.innerText),m=t.match(monthRx);
    if(m)mh.push({m:m[2]+'-'+digits(months.indexOf(m[1].toLowerCase())+1,2),e,t});
 }
 if(mh.length!==1)return null;
 const month=mh[0].m, y=Number(month.slice(0,4)),m=Number(month.slice(5));
 if(y<1970||y>2100)return null;
 const count=new Date(Date.UTC(y,m,0)).getUTCDate();
 const gs=[];
 const calrx=/\b(?:calendar|month view|date picker|monthly schedule)\b|日历|日曆|月历|月曆/i;
 for(const g of Array.from(document.querySelectorAll('[role=grid]')).slice(0,24)){
    if(!visible(g)||g.closest('form,[role=dialog],dialog'))continue;
    let label=clean(g.getAttribute('aria-label'));
    const ids=clean(g.getAttribute('aria-labelledby')).split(' ').filter(Boolean);
    if(ids.length&&ids.length<=4)label+=' '+ids.map(i=>{const e=document.getElementById(i);return e&&visible(e)?clean(e.innerText):'';}).join(' ');
    if(!calrx.test(label)&&!(label.includes(mh[0].t)&&calrx.test(document.title)))continue;
    const gridControls=Array.from(g.querySelectorAll('button,[role=button]'));
    if(gridControls.length<count||gridControls.length>51)continue;
    const cells=[];let fail=false;
    for(const el of gridControls){
       if(el.querySelector('button,[role=button],input,a[href]')||el.closest('form')||el.getAttribute('role')==='button'&&!el.matches('button')&&el.tabIndex<0){fail=true;break;}
       const b=visible(el,{hit:true,scope:g});if(!b){fail=true;break;}
       const aria=clean(el.getAttribute('aria-label'));
       const times=Array.from(el.querySelectorAll('time[datetime]'));
       let date=exactDate(aria)||(times.length===1?exactDate(times[0].getAttribute('datetime')):null);
       if(date&&!date.startsWith(month+'-'))continue;
       if(!date){
          if(el.disabled||el.getAttribute('aria-disabled')==='true')continue;
          const plain=clean(el.innerText);
          if(!/^(?:[1-9]|[12]\d|3[01])$/.test(plain)){fail=true;break;}
          date=month+'-'+digits(plain,2);
       }
       const ord=Number(date.slice(-2));
       if(ord<1||ord>count||el.disabled||el.getAttribute('aria-disabled')==='true'){fail=true;break;}
       const markers=[];
       for(const n of Array.from(el.querySelectorAll('span,i,small,div,[role=img],[role=status]')).slice(0,35)){
          const ss=clean(n.getAttribute('aria-label')||n.getAttribute('title'));
          const clazz=String(n.getAttribute('class')||'').split(/\s+/).find(x=>/^(?:event[-_]?(?:dot|marker|badge|indicator)|(?:dot|badge)[-_]?event)$/i.test(x));
          const eventLabel=/^(?:event|(?:has )?events?|[1-9]\d? events?|event marker|event indicator)$/i.test(ss);
          if(!eventLabel&&!clazz)continue;
          const z=visible(n,{scope:el,tiny:true});
          if(!z||z[2]>38||z[3]>35||z[0]<b[0]-.35||z[1]<b[1]-.35||z[0]+z[2]>b[0]+b[2]+.35||z[1]+z[3]>b[1]+b[3]+.35){fail=true;break;}
          markers.push({markBox:z,markKey:(eventLabel?'event-label':clazz.toLowerCase())+':'+n.tagName.toLowerCase()});
       }
       if(fail||markers.length>1){fail=true;break;}
       cells.push({date,ord,dayBox:b,...(markers[0]||{markBox:null,markKey:null})});
    }
    if(fail||cells.length!==count||new Set(cells.map(c=>c.ord)).size!==count)continue;
    gs.push(cells.sort((a,b)=>a.ord-b.ord));
 }
 if(gs.length!==1)return null;
 const open=Array.from(document.querySelectorAll('button,input[type=button]')).filter(e=>!e.form&&!e.closest('form,dialog,[role=dialog]')&&
       !e.disabled&&nOpen.test(tag(e))&&!secret.test(tag(e))&&visible(e,{hit:true}));
 if(open.length>1||!scoped&&open.length!==1)return null;
 return {...base,month,stage:'grid',cells:gs[0],openBox:open.length===1?visible(open[0],{hit:true}):null,visibleTitle:null};
}
"""

class CalendarRejected(ValueError):
    pass

def _box(b,tiny=False):
    return (isinstance(b,(list,tuple)) and len(b)==4 and
            all(type(x) in (int,float) and math.isfinite(x) for x in b) and
            min(b[:2])>=0 and min(b[2:])>=(2 if tiny else 5) and b[0]+b[2]<=W+.35 and b[1]+b[3]<=H+.35)

def _date(v,month):
    if not isinstance(v,str) or not re.fullmatch(r'\d{4}-\d{2}-\d{2}',v) or v[:7]!=month:return False
    try:return bool(datetime.date.fromisoformat(v))
    except ValueError:return False

def _cell(c,m):
    return (type(c) is dict and _date(c.get('date'),m) and c.get('ord')==int(c['date'][-2:]) and
            _box(c.get('dayBox')) and (c.get('markBox') is None and c.get('markKey') is None or
            _box(c.get('markBox'),True) and isinstance(c.get('markKey'),str) and 1<=len(c['markKey'])<=65))

def _validate(r,path):
    if (type(r) is not dict or r.get('kind')!='native-calendar' or r.get('key')!=path or
        type(r.get('stamp')) not in (int,float) or not math.isfinite(r['stamp']) or
        not isinstance(r.get('month'),str) or not re.fullmatch(r'(?:19[7-9]\d|20\d\d|2100)-(?:0[1-9]|1[0-2])',r['month'])):return False
    m=r['month'];s=r.get('stage')
    if s=='grid':
        cells=r.get('cells')
        y,z=(int(x) for x in m.split('-'))
        return (isinstance(cells,list) and len(cells)==calendar.monthrange(y,z)[1] and
                all(_cell(c,m) for c in cells) and [c['ord'] for c in cells]==list(range(1,len(cells)+1)) and
                (r.get('openBox') is None or _box(r['openBox'])))
    if not _date(r.get('date'),m):return False
    if s=='form':return _box(r.get('dateBox')) and _box(r.get('titleBox')) and _box(r.get('commitBox')) and type(r.get('titleEntered')) is bool
    return s=='day' and _box(r.get('headerBox')) and _box(r.get('titleBox')) and r.get('visibleTitle')==TITLE

def _watch(page):
    if page in WATCH:return
    ref=weakref.ref(page)
    def changed(frame):
        p=ref()
        if p is not None and frame==p.main_frame:ANCHORS.pop(p,None)
    page.on('framenavigated',changed)
    WATCH.add(page)

def observe(page, date=None):
    requested=date
    try:url=str(page.url);up=urlsplit(url)
    except (TypeError,ValueError):return None
    path=up.path or '/'
    if up.scheme!='https' or up.netloc!='preview.invalid':
        ANCHORS.pop(page,None);return None
    a=ANCHORS.get(page)
    if a and a['url']!=url:ANCHORS.pop(page,None);a=None
    r=page.evaluate(SOURCE,None if not a else {k:a[k] for k in ('path','stamp','month','date','defaultDate','dateSet','opening','reading')})
    if not _validate(r,path):return None
    if a and r['stamp']!=a['stamp']:ANCHORS.pop(page,None);a=None
    if a and a['month']!=r['month']:ANCHORS.pop(page,None);return None
    if r['stage']=='grid':
       if a is None:
          _watch(page)
          a=dict(url=url,path=path,stamp=r['stamp'],month=r['month'],date=None,defaultDate=None,dateSet=False,
                 opening=False,reading=False,committed=False,initial=r['cells'])
          ANCHORS[page]=a
       if requested is not None and (not _date(requested,r['month']) or a['date'] and a['date']!=requested):
           return None
       date=requested or a['date']
       c=next((v for v in r['cells'] if v['date']==date),None)
    else:
       if not a or r['stage']=='form' and not a['opening'] or r['stage']=='day' and not a['reading']:return None
       date=r['date']
       if r['stage']=='form' and a['defaultDate'] is None:a['defaultDate']=date
       expected=a['date'] if a['dateSet'] or r['stage']=='day' else a['defaultDate']
       if date!=expected:return None
       c=next((v for v in a['initial'] if v['date']==(a['date'] or date)),None)
       if not c or a['date'] and c.get('markBox') is not None:return None
       r['cells']=a['initial']   # retained baseline only; grid always reports fresh markers
    r.update(date=date,ord=c['ord'] if c else None,dayBox=c.get('dayBox') if c else None,
             markBox=c.get('markBox') if c else None,markKey=c.get('markKey') if c else None)
    r['box']=r.get('titleBox') or r.get('dayBox') or r.get('openBox')
    r['committed']=bool(a and a.get('committed'))
    r['calendarDefaultDate']=a['defaultDate'] if a else None
    r['plannedDate']=a['date'] if a else None
    r['dateSet']=bool(a and a['dateSet'])
    return r

def baseline(page,date):
    found=observe(page,date=date)
    return found if found and found['stage']=='grid' and found['date']==date and not found.get('committed') else None

def _rows(r):
    if not r:return []
    def row(i,b,date=None):
        return dict(i=48000+i,id=r['key']+':'+PROBES[i],label=LABELS[i],hint='',tag=TAG,type=TAG,form=False,
                    calendarKey=r['key'],calendarSlot=i,calendarPhase=PROBES[i],calendarDate=date,calendarDefaultDate=r.get('calendarDefaultDate'),
                    box=b,point=[b[0]+b[2]/2,b[1]+b[3]/2])
    if r['stage']=='grid':
        if r.get('committed') and r.get('date') and r.get('markBox'):return [row(3,r['dayBox'],r['date'])]
        if not r.get('committed') and r.get('openBox'):return [row(0,r['openBox'],r.get('date'))]
    if r['stage']=='form' and r.get('plannedDate'):
        target=r['plannedDate']
        return ([] if r['dateSet'] else [row(4,r['dateBox'],target)])+[row(1,r['titleBox'],target),row(2,r['commitBox'],target)]
    return []

def candidate_rows(page):
    return _rows(observe(page))

def _plan(rows):
    return [dict(row=x,op=OP,value=x['calendarPhase']) for x in rows]

def plans(rows):
    found={r.get('calendarPhase'):r for r in rows if type(r) is dict and r.get('tag')==TAG}
    if PROBES[3] in found:return [_plan([found[PROBES[3]]])]
    return []

def route(page):
    return plans(candidate_rows(page))

def _near(a,b):
    return _box(a) and _box(b) and max(abs(x-y) for x,y in zip(a,b))<=5

def _apply(page,row,value,negative):
    if type(row) is not dict or value not in PROBES:raise CalendarRejected('native_calendar_action_invalid')
    r=observe(page);a=ANCHORS.get(page)
    live=next((x for x in _rows(r) if x['calendarPhase']==value),None)
    if not live or not a or any(live[k]!=row.get(k) for k in ('id','i','calendarKey','calendarPhase','calendarSlot','tag')) or not _near(live['box'],row.get('box')):
        raise CalendarRejected('native_calendar_target_changed')
    expect=row.get('calendarDate');default=row.get('calendarDefaultDate')
    if value!=PROBES[0] and (live['calendarDate']!=expect or default!=live['calendarDefaultDate']):
        raise CalendarRejected('native_calendar_date_changed')
    if value in PROBES[1:3] and (not r['dateSet'] or r['date']!=expect):
        raise CalendarRejected('native_calendar_fixture_date_not_confirmed')
    x,y=live['point'];url=page.url
    if value==PROBES[4]:
        eligible=next((v for v in a['initial'] if v['date']==expect and v.get('markBox') is None),None)
        if not eligible or not default or expect==default or r['date']!=default or a['dateSet'] or r.get('titleEntered'):
            raise CalendarRejected('native_calendar_fixture_date_not_admitted')
        try:
            field=page.locator('form:visible input[type=date]:visible')
            if field.count()!=1:raise CalendarRejected('native_calendar_date_field_ambiguous')
            bb=field.bounding_box(timeout=1200)
            box=[bb[k] for k in ('x','y','width','height')] if isinstance(bb,dict) else None
            if not _near(box,live['box']) or field.input_value(timeout=1200)!=default:
                raise CalendarRejected('native_calendar_date_field_changed')
            if negative:page.mouse.move(x,y);return True
            field.fill(expect,timeout=1700)
            a['dateSet']=True
            check=observe(page)
            if page.url!=url or not check or check['stage']!='form' or check['date']!=expect or check['stamp']!=r['stamp']:
                raise CalendarRejected('native_calendar_fixture_date_not_confirmed')
        except Exception as exc:
            ANCHORS.pop(page,None)
            if isinstance(exc,CalendarRejected):raise
            raise CalendarRejected('native_calendar_date_not_filled') from None
        return True
    if value==PROBES[2] and (not r.get('titleEntered') or not expect):raise CalendarRejected('native_calendar_fixture_title_missing')
    if negative:page.mouse.move(x,y);return True
    if value==PROBES[0]:
        if expect is not None or default is not None:
            allowed=[v for v in r['cells'] if v['date']!=default and v.get('markBox') is None]
            if (not _date(default,r['month']) or not _date(expect,r['month']) or default==expect or not allowed or
                min(allowed,key=lambda v:(abs(v['ord']-15),v['ord']))['date']!=expect):
                raise CalendarRejected('native_calendar_fixture_date_not_admitted')
        a['opening']=True
        a['date']=expect
        a['defaultDate']=default
        a['dateSet']=False
    elif value==PROBES[2]:
        a['opening']=False
        a['committed']=True
    elif value==PROBES[3]:
        a['reading']=True
    page.mouse.click(x,y)
    if page.url!=url:raise CalendarRejected('native_calendar_unexpected_navigation')
    if value==PROBES[1]:
       # Only the uniquely approved local title input may receive the fixed text.
       focus=page.evaluate("""()=>{const e=document.activeElement;if(!e||e.tagName!=='INPUT'||e.type!=='text'||!e.form)return null;
          const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}""")
       if not _near(focus,live['box']):raise CalendarRejected('native_calendar_title_focus_changed')
       page.keyboard.insert_text(TITLE)
       after=observe(page)
       if not after or after.get('date')!=expect or not after.get('titleEntered'):raise CalendarRejected('native_calendar_title_not_confirmed')
    return True

def apply(page,row,value):
    return _apply(page,row,value,False)

def hover(page,row,value):
    return _apply(page,row,value,True)

def discover(page):
    """Only opens a uniquely visible local form in a disposable inspect page."""
    rs=candidate_rows(page)
    if len(rs)!=1 or rs[0]['calendarPhase']!=PROBES[0]:return []
    opening=rs[0]
    try:apply(page,opening,PROBES[0])
    except CalendarRejected:return []
    page.wait_for_timeout(140)
    before=observe(page); a=ANCHORS.get(page)
    if not before or before['stage']!='form' or not a:return []
    default=before['date']
    eligible=[v for v in a['initial'] if v['date']!=default and v.get('markBox') is None]
    if not eligible:return []
    target=min(eligible,key=lambda r:(abs(r['ord']-15),r['ord']))['date']
    a['date']=target
    after=candidate_rows(page)
    if [v['calendarPhase'] for v in after]!=[PROBES[4],*PROBES[1:3]]:return []
    return [_plan([dict(opening,calendarDate=target,calendarDefaultDate=default),*after])]
