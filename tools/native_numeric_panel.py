"""Read-only recipe for an isolated, native multi-input calculator.

This module never clicks, fills, reads current input values, or claims results.
The caller must enforce offline transport and verify native outcome separately.
"""
from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_FLOOR
import re

INDEX = 53000
OP = 'numeric_panel'
TAG = 'native-numeric-panel'
PROBES = ('numeric:a', 'numeric:b')

OBSERVE_JS = r"""
()=>{
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000)return [];
 const action=/^(?:calculate|compute|evaluate)(?: [a-z]+(?:[-'][a-z]+)*(?: [a-z]+(?:[-'][a-z]+)*){0,3})?$/i;
 const tail=/\s+[\u2192\u27a1\u279c\u2197\u203a\u00bb\ufe0e\ufe0f]+$/u;
 const actionRisk=/\b(?:send|share|sign|commit|confirm|transfer|withdraw|deposit|order|purchase|book|reserve|install|download|execute|pay|credit card|loan application|credit application)\b/i;
 function allowedAction(s){return s.length<=72&&action.test(s.replace(tail,''))&&!risk.test(s)&&!actionRisk.test(s);}
 const risk=/\b(?:apply|application|approval|underwriting|login|sign[\s-]?(?:in|up)|register|authorize|password|passcode|token|secret|credentials?|email|telephone|phone|mobile|full name|first name|last name|address|zip code|postal|ssn|social security|account|accountnumber|cardholder|card number|credit score|cvv|cvc|billing|wallet|checkout|purchase|pay now|buy|submit|upload|delete|send|publish)\b/i;
 const blocked='[hidden],[inert],[aria-hidden=true],dialog,[role=dialog],nav,a[href]';
 const controls='input,textarea,select,button,[role=button],a[href],[contenteditable]:not([contenteditable=false]),iframe,object,embed';
 const override=['form','formaction','formtarget','formmethod','formenctype','formnovalidate'];
 const clean=(v,n=90)=>{const s=String(v??'').trim().replace(/\s+/g,' ');return s.length<=n?s:'';};
 const hints=e=>['id','name','aria-label','title','autocomplete'].map(k=>String(e.getAttribute(k)||'').replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_-]+/g,' ')).join(' ');
 function box(e){
   if(e.closest(blocked))return null;
   for(let n=e;n&&n!==document.documentElement;n=n.parentElement){
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.65)return null;
   }
   const r=e.getBoundingClientRect();
   if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.x<0||r.y<0||
      r.width<12||r.height<12||r.right>innerWidth||r.bottom>innerHeight)return null;
   const h=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
   return h&&(h===e||e.contains(h))?[r.x,r.y,r.width,r.height]:null;
 }
 function key(e){
   if(e.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&
      document.querySelectorAll('#'+CSS.escape(e.id)).length===1)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&p.length<9;n=n.parentElement){
     if(!n.parentElement||n.parentElement.children.length>300)return null;
     p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function label(e){
   const ids=clean(e.getAttribute('aria-labelledby'));
   if(ids){
     const keys=ids.split(' ');if(keys.length>3)return '';
     const refs=keys.map(k=>document.getElementById(k));
     if(refs.some((ref,i)=>!ref||ref.closest(blocked)||document.querySelectorAll('#'+CSS.escape(keys[i])).length!==1))return '';
     return clean(refs.map(ref=>ref.innerText).join(' '));
   }
   return clean(e.getAttribute('aria-label')||
        Array.from(e.labels||[]).filter(x=>x.control===e&&!x.closest(blocked)).map(x=>x.innerText).join(' ')||
        (e.tagName==='BUTTON'?e.innerText:''));
 }
 if(Array.from(document.querySelectorAll('input[type=password],input[type=email],input[autocomplete=username]')).some(box))return [];
 if(risk.test(clean(document.title,250)))return [];
 const named=Array.from(document.querySelectorAll('button,input[type=button],input[type=submit]')).filter(e=>
    allowedAction(label(e))&&box(e));
 if(named.length!==1)return [];
 const click=named[0],buttonKey=key(click);
 if(!buttonKey||risk.test(hints(click))||override.some(k=>click.hasAttribute(k))||
    click.getAttribute('aria-disabled')==='true')return [];
 const form=click.form;
 if(form&&(!form.contains(click)||['action','target','method','enctype','novalidate','rel'].some(k=>form.hasAttribute(k))))return [];
 let host=form;
 if(!host){
   for(let n=click.parentElement,i=0;n&&n!==document.body&&i<7;n=n.parentElement,i++){
     if(n.querySelectorAll('input[type=number]').length>=2){host=n;break;}
   }
 }
 const hostKey=host&&key(host);
 if(!hostKey||risk.test(hints(host))||(!form&&host.closest('form')))return [];
 if(Array.from(host.querySelectorAll('h1,h2,h3,legend,[role=heading]')).slice(0,10)
   .some(e=>risk.test(clean(e.innerText,200))))return [];
 const items=Array.from(host.querySelectorAll(controls));
 if(items.length<3||items.length>5||!items.includes(click)||
    (form&&Array.from(form.elements).some(e=>!items.includes(e))))return [];
 const fields=[], labels=new Set();
 for(const e of items){
   if(e===click)continue;
   const k=key(e),labelText=label(e),b=box(e);
   if(e.tagName!=='INPUT'||e.type!=='number'||e.form!==form||e.matches(':disabled')||e.readOnly||
      !k||!b||!labelText||labels.has(labelText.toLowerCase())||
      risk.test(hints(e)+' '+labelText)||override.some(a=>e.hasAttribute(a))||
      (e.autocomplete&&!['off','on'].includes(e.autocomplete))||
      (!e.hasAttribute('min')&&e.hasAttribute('value')&&e.getAttribute('step')!=='any'))return [];
   const placeholder=clean(e.getAttribute('placeholder'));
   if(risk.test(placeholder))return [];
   labels.add(labelText.toLowerCase());
   fields.push({key:k,label:labelText,box:b,min:e.getAttribute('min'),max:e.getAttribute('max'),
     step:e.getAttribute('step'),placeholder:/^(?:e\.g\.,?\s*|example:\s*)?[+-]?(?:\d{1,9}|[1-9]\d{0,2}(?:,\d{3}){1,2})(?:\.\d{1,6})?$/i.test(placeholder)?placeholder:'',required:e.required});
 }
 return [{kind:'native-numeric-panel',key:hostKey,owner:form?'form':'container',
          button:{key:buttonKey,label:label(click),box:box(click),enabled:!click.matches(':disabled')},fields}];
}
"""

_KEY = re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})\Z')
_ACTION = re.compile(r"(?:calculate|compute|evaluate)(?: [a-z]+(?:[-'][a-z]+)*(?: [a-z]+(?:[-'][a-z]+)*){0,3})?\Z", re.I | re.ASCII)
_TAIL = re.compile(r'\s+[\u2192\u27a1\u279c\u2197\u203a\u00bb\ufe0e\ufe0f]+\Z')
_ACTION_RISK = re.compile(r'\b(?:send|share|sign|commit|confirm|transfer|withdraw|deposit|order|purchase|book|reserve|install|download|execute|pay|credit card|loan application|credit application)\b', re.I)
_ACTION_LABEL_RISK = re.compile(r'\b(?:apply|application|approval|underwriting|login|sign[\s-]?(?:in|up)|register|authorize|password|passcode|token|secret|credentials?|email|telephone|phone|mobile|full name|first name|last name|address|zip code|postal|ssn|social security|account|accountnumber|cardholder|card number|credit score|cvv|cvc|billing|wallet|checkout|purchase|pay now|buy|submit|upload|delete|send|publish)\b',re.I)


def _allowed_action(label):
    return (isinstance(label, str) and len(label)<=72 and bool(_ACTION.fullmatch(_TAIL.sub('',label)))
            and not _ACTION_LABEL_RISK.search(label) and not _ACTION_RISK.search(label))
_RISK = re.compile(r'\b(?:apply|application|approval|underwriting|account|accountnumber|login|password|email|phone|address|ssn|social security|card number|credit score|cvv|submit|upload|delete|send|publish)\b', re.I)
_NUMBER = re.compile(r'[+-]?(?:\d{1,9}(?:\.\d{1,6})?|\.\d{1,6})\Z')
_HINT = re.compile(r'^(?:e\.g\.,?\s*|example:\s*)?[+-]?(?:\d{1,9}|[1-9]\d{0,2}(?:,\d{3}){1,2})(?:\.\d{1,6})?\Z', re.I | re.ASCII)
_HINT_PREFIX = re.compile(r'^(?:e\.g\.,?\s*|example:\s*)', re.I | re.ASCII)
_LIMIT = Decimal('100000000')
_DEFAULT = (Decimal('24'), Decimal('7'), Decimal('3.5'), Decimal('12'))


def _valid_box(b):
    return (isinstance(b, list) and len(b) == 4
            and all(type(v) in (int, float) and -1600 < v < 3200 for v in b)
            and min(b[:2]) >= 0 and min(b[2:]) >= 12
            and b[0]+b[2] <= 1600 and b[1]+b[3] <= 1000)


def _key(v):
    return isinstance(v, str) and bool(_KEY.fullmatch(v))


def _number(x):
    if not isinstance(x, str) or not _NUMBER.fullmatch(x):
        raise ValueError
    try:
        n = Decimal(x)
    except InvalidOperation as exc:
        raise ValueError from exc
    if abs(n) > _LIMIT:
        raise ValueError
    return n


def _normalize(records):
    if not isinstance(records, (tuple, list)) or len(records) != 1:
        return None
    r = records[0]
    if (not isinstance(r, dict) or r.get('kind') != TAG or not _key(r.get('key'))
            or r.get('owner') not in ('form', 'container')):
        return None
    b, fs = r.get('button'), r.get('fields')
    if (not isinstance(b, dict) or not isinstance(fs, list) or not 2 <= len(fs) <= 4
            or not _key(b.get('key')) or not _valid_box(b.get('box')) or type(b.get('enabled')) is not bool
            or not _allowed_action(b.get('label'))):
        return None
    keys, labels = {r['key'], b['key']}, set()
    if len(keys) != 2:
        return None
    for f in fs:
        if not isinstance(f, dict):
            return None
        k, s = f.get('key'), f.get('label')
        if (not _key(k) or k in keys or not isinstance(s, str) or not 1 <= len(s) <= 90 or _RISK.search(s)
                or s.casefold() in labels or not _valid_box(f.get('box')) or type(f.get('required')) is not bool):
            return None
        labels.add(s.casefold())
        keys.add(k)
    return r if _variants(r) else None


def binding(records, row):
    """Match current calculator by structural owner and exact button identity."""
    r = _normalize(records)
    if (not r or not isinstance(row, dict) or row.get('numericPanelKey') != r['key']
            or row.get('numericSlot') != 'calculate' or row.get('id') != r['button']['key']
            or row.get('label') != r['button']['label'] or row.get('i') != INDEX
            or row.get('tag') != TAG or row.get('type') != TAG):
        return None
    return r


def _display(d):
    if not d:
        return '0'
    return format(d.normalize(), 'f')


def _variants(r):
    samples = [{}, {}]
    changed = False
    for i, f in enumerate(r['fields']):
        try:
            rawmin, rawmax, rawstep = f.get('min'), f.get('max'), f.get('step')
            lo = _number(rawmin) if rawmin is not None else -_LIMIT
            hi = _number(rawmax) if rawmax is not None else _LIMIT
            base = lo if rawmin is not None else Decimal(0)
            step = _number(rawstep) if rawstep not in (None, 'any') else Decimal('.01' if rawstep == 'any' else '1')
            if step <= 0 or lo > hi:
                return None
            l = ((lo-base)/step).to_integral_value(rounding=ROUND_CEILING)
            h = ((hi-base)/step).to_integral_value(rounding=ROUND_FLOOR)
            if l > h:
                return None
            rawhint = f.get('placeholder')
            try:
                preferred = _number(_HINT_PREFIX.sub('', rawhint).replace(',', '')) if isinstance(rawhint, str) and _HINT.fullmatch(rawhint) else _DEFAULT[i]
            except ValueError:
                preferred = _DEFAULT[i]
            if not lo <= preferred <= hi:
                preferred = lo+(hi-lo)*Decimal('.2') if rawmin is not None and rawmax is not None else _DEFAULT[i]
            wanted = ((preferred-base)/step).to_integral_value()
            k = max(l, min(h, wanted))
            stride = max(Decimal(1), (abs(base+k*step)*Decimal('.25')/step).to_integral_value())
            alt = min(h, k+stride) if k<h else max(l, k-stride)
            samples[0][f['key']] = _display(base+k*step)
            # A contrast scene must isolate one independent variable.
            chosen = alt if not changed and alt != k else k
            samples[1][f['key']] = _display(base+chosen*step)
            changed = changed or chosen != k
        except (ValueError, InvalidOperation):
            return None
    return samples if samples[0] != samples[1] else None


def values(record, probe):
    """Return canonical synthetic strings in native field order; never original values."""
    r = _normalize([record])
    return _variants(r)[PROBES.index(probe)] if r and probe in PROBES else None


def plans(records):
    r = _normalize(records)
    if not r:
        return []
    b = r['button']
    row = dict(i=INDEX,tag=TAG,type=TAG,id=b['key'],label=b['label'],box=b['box'],hint='',
               numericPanelKey=r['key'],numericSlot='calculate')
    return [[dict(row=dict(row),op=OP,value=probe)] for probe in PROBES]
