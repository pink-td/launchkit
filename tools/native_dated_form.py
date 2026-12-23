"""Native dated measurements in an already-isolated local preview."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import math
import re
import time

from tools.numeric_panel_transport import _locator, Rejected

OP='dated_record'
PROBES=('dated:a','dated:b')
TAG='native-dated-form'
KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})')
URL=re.compile(r'https://preview\.invalid/(?!/)[^?#]{0,500}')
UNIT=re.compile(r'(?<![A-Za-z])(?:km/h|kmh|mph|kg|lbs?|km|cm|mm|min|lit(?:ers?|res?)|ml|l|m|s)(?![A-Za-z])',re.I)
UNITS={
    'kg':(2,400,'72.5','68.4'), 'lb':(2,880,'160','148'), 'km':(.1,500,'5.2','8.4'),
    'km/h':(1,250,'14.2','19.4'), 'mph':(1,160,'8.8','12.1'), 'min':(1,600,'24','38'),
    'm':(.01,9999,'124','182'), 'cm':(.1,500,'74','91'), 'mm':(.1,1500,'134','182'),
    'L':(.01,200,'2.2','3.8'), 'mL':(1,9999,'250','400'), 's':(1,7200,'72','89')
}
STOP_UNIT={'m','s','l'}
LOW_DAY=date(2019,1,1).toordinal()
HIGH_DAY=date(2099,12,31).toordinal()

OBSERVE_JS=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||location.search||location.hash||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000||Math.abs(scrollX)>.35||Math.abs(scrollY)>.35)return [];
 const no='dialog,[role=dialog],[hidden],[inert],[aria-hidden=true],[aria-disabled=true],a[href]';
 const avoid=/\b(?:login|sign[\s-]?(?:in|up)|register|password|passcode|one[- ]time|email|e-mail|phone|mobile|sms|address|payment|credit|card|billing|account|wallet|webhook|consent|publication|publish|upload|attachment|credential|secret|token|birth|dob)\b/i;
 const forbidden=['action','target','method','enctype','novalidate','accept-charset','rel'];
 const overrides=['formaction','formtarget','formmethod','formenctype','formnovalidate'];
 const norm=v=>String(v||'').trim().replace(/\s+/g,' ');
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||'')&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&n.parentElement&&p.length<9;n=n.parentElement){
    const i=[...n.parentElement.children].indexOf(n);
    if(i<0||i>999)return null;p.unshift(i);if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function box(e){
   const r=e.getBoundingClientRect();
   if(e.closest(no)||![r.x,r.y,r.width,r.height].every(Number.isFinite)||
      r.width<10||r.height<10||r.x<0||r.y<0||r.right>1600||r.bottom>1000)return null;
   for(let p=e;p&&p!==document.documentElement;p=p.parentElement){
     const s=getComputedStyle(p);
     if(s.visibility!=='visible'||s.display==='none'||Number(s.opacity)<.7)return null;
   }
   const t=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
   return t&&e.contains(t)?[r.x,r.y,r.width,r.height]:null;
 }
 function inputLabel(e){
   const l=[...e.labels||[]].filter(p=>box(p)).map(p=>norm(p.innerText)).filter(Boolean);
   const aria=norm(e.getAttribute('aria-label'));
   const named=(e.getAttribute('aria-labelledby')||'').trim().split(/\s+/).filter(Boolean);
   const attached=named.map(id=>document.getElementById(id)).filter(x=>x&&box(x)).map(x=>norm(x.innerText)).filter(Boolean);
   return norm([aria,...new Set([...l,...attached])].filter(Boolean).join(' ')).slice(0,100);
 }
 const result=[];
 const forms=[...document.forms];
 if(forms.length>18)return [];
 for(const form of forms){
   if(!key(form)||form.closest(no)||forbidden.some(a=>form.hasAttribute(a)))continue;
   const formName=norm(form.getAttribute('aria-label')||form.id||form.getAttribute('name'));
   if(avoid.test(formName))continue;
   const fs={},keys=new Set();let reject=false;
   const children=[...form.elements];
   if(children.length<3||children.length>4)continue;
   for(const e of children){
     const k=key(e), b=box(e), isInput=e instanceof HTMLInputElement, isButton=e instanceof HTMLButtonElement;
     const label=isButton||isInput&&e.type==='submit'?
       norm(e.getAttribute('aria-label')||e.innerText||(isInput?e.getAttribute('value'):'')).slice(0,100):inputLabel(e);
     const risk=[label,e.id,e.name,e.getAttribute('autocomplete'),e.getAttribute('placeholder')].join(' ');
     if(!k||keys.has(k)||!b||!label||e.form!==form||!form.contains(e)||e.hasAttribute('form')||overrides.some(a=>e.hasAttribute(a))||
        e.readOnly||avoid.test(risk)){reject=true;break;}
     keys.add(k);
     let slot;
     if((isButton||isInput)&&e.type==='submit'&&/^(?:add|save|record|log)(?: (?:a|an|the|new|this))? (?:entry|record|measurement|weight|distance|time|speed|volume|length)(?: (?:entry|record|measurement))?[.!]?$/i.test(label))slot='submit';
     else if(isInput&&e.type==='date'&&/\bdate\b/i.test(label))slot='date';
     else if(isInput&&e.type==='number')slot='value';
     else if(((isInput&&e.type==='text')||e instanceof HTMLTextAreaElement)&&!e.required&&
       /^notes?(?:\s*\(optional\)|\s+optional)?$/i.test(label))slot='note';
     if(!slot||fs[slot]||slot!=='submit'&&e.matches(':disabled')){reject=true;break;}
     const f={key:k,box:b,label,enabled:!e.matches(':disabled')};
     if(slot==='date'||slot==='value'){
        for(const a of ['min','max','step']){
           const v=e.getAttribute(a)||'';
           if(v.length>18||!/^[\d.+-]*$/.test(v)&&v!=='any'){reject=true;break;}
           f[a]=v;
        }
        if(slot==='value'){
           const p=/^(?:e\.?g\.?|example:?)?\s*([0-9]{1,5}(?:\.[0-9]{1,4})?)\s*$/i.exec(e.getAttribute('placeholder')||'');
           f.example=p?p[1]:'';
           f.empty=e.value==='';
        }
     }
     fs[slot]=f;
   }
   if(!reject&&fs.date&&fs.value&&fs.submit){
     result.push({key:key(form),stamp:performance.timeOrigin,date:fs.date,value:fs.value,
                  submit:fs.submit,noteKey:fs.note?.key||null});
   }
 }
 return result;
}
"""

_LIVE=r"""(el,s)=> {
 const p=el.form,owned=p&&Array.from(p.elements);
 if(!owned||owned.length!==s.owners||!owned.includes(el)||!p.contains(el)||
    ['action','target','method','enctype','novalidate','accept-charset','rel'].some(a=>p.hasAttribute(a))||
    owned.some(x=>x.hasAttribute('form')||['formaction','formtarget','formmethod','formenctype','formnovalidate'].some(a=>x.hasAttribute(a))))return false;
 return s.type==='submit'?el.type==='submit'&&!el.matches(':disabled'):
   el instanceof HTMLInputElement&&el.type===s.type&&!el.readOnly&&!el.matches(':disabled')&&el.value===s.value&&el.validity.valid;
}"""


def _units(label):
    if not isinstance(label,str):return None
    matches=[]
    for m in UNIT.finditer(label):
        token=m.group().lower()
        if token in STOP_UNIT and not (m.start()>0 and label[m.start()-1] in '([' and m.end()<len(label) and label[m.end()] in ')]'):
            continue
        matches.append({'lbs':'lb','kmh':'km/h','l':'L','ml':'mL','liter':'L','litre':'L','liters':'L','litres':'L'}.get(token,token))
    return matches[0] if len(matches)==1 and matches[0] in UNITS else None


def _box(b):
    return (isinstance(b,list) and len(b)==4 and all(type(x) in (int,float) and math.isfinite(x) for x in b) and
            b[0]>=0 and b[1]>=0 and b[2]>=10 and b[3]>=10 and b[0]+b[2]<=1600 and b[1]+b[3]<=1000)


def _valid(f):
    if not isinstance(f,dict) or not KEY.fullmatch(str(f.get('key',''))):return None
    stamp=f.get('stamp');note=f.get('noteKey')
    if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or note is not None and not KEY.fullmatch(str(note)):return None
    for k in ('date','value','submit'):
        x=f.get(k)
        if not isinstance(x,dict) or not KEY.fullmatch(str(x.get('key',''))) or not _box(x.get('box')):return None
    return _units(f['value'].get('label'))


def _actual(page):
    if not URL.fullmatch(str(page.url)):return None
    r=page.evaluate(OBSERVE_JS)
    if not isinstance(r,list) or len(r)!=1:return None
    u=_valid(r[0])
    return dict(r[0],unit=u) if u else None


def _date_ord(x):
    return date.fromisoformat(x).toordinal() if re.fullmatch(r'\d{4}-\d{2}-\d{2}',x) else None


def _number(x):
    n=Decimal(str(x))
    if not n.is_finite() or abs(n)>100000:return None
    return n


def _values(f,today=None):
    today=today or datetime.now(timezone.utc).date()
    d=f['date'];v=f['value'];lo,hi,x,y=UNITS[f['unit']]
    try:
        mn,mx=_date_ord(d.get('min','')),_date_ord(d.get('max',''))
        if d.get('min') and mn is None or d.get('max') and mx is None:return None
        start=max(mn or LOW_DAY,LOW_DAY);end=min(mx or HIGH_DAY,HIGH_DAY,today.toordinal()-2)
        step=1 if d.get('step','') in ('','any') else int(d['step'])
        if not 1<=step<=90:return None
        ref=mn if mn is not None else date(1970,1,1).toordinal()
        da=end-(end-ref)%step;db=da-step
        if db<start:return None
        unit_min,unit_max=_number(lo),_number(hi)
        native_min=_number(v['min']) if v.get('min') else unit_min
        native_max=_number(v['max']) if v.get('max') else unit_max
        low,high=max(unit_min,native_min),min(unit_max,native_max)
        delta=Decimal('.1') if v.get('step','')=='any' else _number(v.get('step') or '1')
        if delta is None or delta<=0 or delta>1000 or low>=high:return None
        ref=native_min if v.get('min') else Decimal(0)
        ai=((low-ref)/delta).to_integral_value(rounding=ROUND_CEILING)
        bi=((high-ref)/delta).to_integral_value(rounding=ROUND_FLOOR)
        if ai>=bi:return None
        select=lambda a:max(ai,min(bi,((_number(a)-ref)/delta).to_integral_value()))
        vi=select(v.get('example') or x);wi=select(y)
        if vi==wi:wi=vi+1 if vi<bi else vi-1
        val=lambda a:format((ref+a*delta).normalize(),'f')
        return [dict(date=date.fromordinal(a).isoformat(),value=val(b),unit=f['unit']) for a,b in ((da,vi),(db,wi))]
    except (TypeError,ValueError,InvalidOperation,OverflowError):return None


def _row(f):
    b=f['submit']
    return dict(i=55000,id=b['key'],datedFormKey=f['key'],label='Record dated measurement',
                tag=TAG,type=TAG,box=b['box'],form=False,hint='')


def candidate_rows(page):
    f=_actual(page)
    return [_row(f)] if f and f['value'].get('empty') is True and _values(f) else []


def perform(page,row,value,control=False):
    if value not in PROBES or not isinstance(row,dict):raise Rejected('dated_invalid_probe')
    url=page.url;first=_actual(page)
    if (not first or first['value'].get('empty') is not True or
        any(_row(first).get(k)!=row.get(k) for k in ('id','datedFormKey','tag','type')) or
        not _box(row.get('box')) or any(abs(a-b)>3 for a,b in zip(row['box'],first['submit']['box']))):
        raise Rejected('dated_target_changed')
    opts=_values(first)
    if not opts:raise Rejected('dated_no_native_bounded_sample')
    intent=opts[PROBES.index(value)]
    fields={k:first[k]['box'] for k in ('date','value','submit')}
    def signature(f):
        ks=('key','label','min','max','step','example')
        return (f['key'],f['stamp'],f['unit'],f.get('noteKey'),
                tuple(tuple(f[p].get(k) for k in ks) for p in fields))
    orig=signature(first)
    def current():
        f=_actual(page)
        if (not f or page.url!=url or signature(f)!=orig or
            any(any(abs(a-b)>3 for a,b in zip(f[k]['box'],fields[k])) for k in fields)):
            raise Rejected('dated_structure_changed')
        return f
    n=3+bool(first.get('noteKey'))
    setup=[]
    for key,typ in (('date','date'),('value','number')):
        f=current()
        loc=_locator(page,f[key]['key']); at=time.monotonic()
        loc.fill(intent[key],timeout=1550)
        if not loc.evaluate(_LIVE,dict(type=typ,value=intent[key],owners=n)):
            raise Rejected('dated_native_value_rejected')
        setup.append(dict(label=f[key]['label'],probe=intent[key],at=at,box=fields[key]))
        page.wait_for_timeout(105)
    f=current()
    for key,typ in (('date','date'),('value','number'),('submit','submit')):
        if not _locator(page,f[key]['key']).evaluate(_LIVE,dict(type=typ,value=intent.get(key),owners=n)):
            raise Rejected('dated_native_commit_invalid')
    loc=_locator(page,f['submit']['key']); at=time.monotonic()
    if control:loc.hover(timeout=1450)
    else:loc.click(timeout=1550)
    if page.url!=url or page.evaluate('() => performance.timeOrigin')!=first['stamp']:
        raise Rejected('dated_left_original_document')
    return dict(key=first['key'],probe=value,intent=intent,fields=fields,
                setup=setup,setupAt=[x['at'] for x in setup],at=at,control=bool(control),sameDocument=True)
