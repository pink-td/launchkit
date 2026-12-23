"""Read-only facts and finite candidates for an isolated native record form.

No submit hook, locator creation, network access, browser action, or outcome
claim lives here. The caller must enforce the browser's existing form/navigation
CSP and offline transport boundaries before using any candidate.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation
import re

from tools import scene_route

FORM_FACTS_JS = r"""
(nodes)=>{
 const known=Array.from(nodes||[]).slice(0,140), forms=Array.from(document.forms||[]);
 if(forms.length>16) return [];
 const index=new Map(known.map((node,i)=>[node,i]));
 const rows=[];
 const overrides=['formaction','formtarget','formmethod','formenctype','formnovalidate'];
 const risk=/\b(?:login|sign[\s-]?(?:in|up)|register|oauth|sso|username|user-id|password|passcode|one-time-code|email|e-mail|telephone|tel|phone|mobile|sms|address|postal|payment|pay|credit|cardholder|card-number|cvv|cvc|billing|account|wallet|webhook|endpoint|consent|publish|upload|attachment|token|credential|secret)\b|登录|登陆|注册|账号|帳號|账户|帳戶|密码|密碼|邮箱|郵箱|邮件|郵件|电话|電話|手机|手機|支付|付款|银行卡|銀行卡|凭据|憑證|验证|驗證|地址/i;
 function shown(el){
   const r=el.getBoundingClientRect(),s=getComputedStyle(el);
   return !el.matches(':disabled') && !el.readOnly && !el.closest('[hidden],[inert],[aria-hidden="true"],[aria-disabled="true"],a[href]') &&
     s.visibility==='visible' && Number(s.opacity)>=.75 && r.width>=10 && r.height>=10 &&
     r.x>=0 && r.y>=0 && r.right<=innerWidth && r.bottom<=innerHeight &&
     el.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
 }
 function plain(v,limit=80){return typeof v==='string'?v.trim().replace(/\s+/g,' ').slice(0,limit):''}
 function hints(el){
   return ['id','name','aria-label','autocomplete','title','placeholder','inputmode'].map(p=>plain(el.getAttribute(p))).join(' ');
 }
 for(const [j,f] of forms.entries()){
   const own=Array.from(f.elements||[]);
   const owned=own.filter(e=>e.form===f);
   const attrs=['action','target','method','enctype','novalidate'];
   const entry={key:'form-'+j,status:'local',members:[]};
   if(attrs.some(k=>f.hasAttribute(k))){
     entry.status='explicit_native_form_transport';rows.push(entry);continue;
   }
   if(!owned.length || owned.length>16 || f.querySelector('iframe,object,embed,[contenteditable="true"],[contenteditable="plaintext-only"]')){
     entry.status='unsupported_form_structure';rows.push(entry);continue;
   }
   const specific=[f.getAttribute('aria-label'),f.getAttribute('title'),f.id].map(x=>plain(x)).join(' ');
   if(risk.test(specific) || owned.some(e=>{
       const t=e.type||'';
       const label=plain(e.labels?.[0]?.innerText);
       return /^(?:password|email|tel|file|url|hidden|image)$/i.test(t) || risk.test(hints(e)+' '+label) ||
         /(?:^|\s)(?:cc-|tel|email|username|current-password|new-password|one-time-code|webauthn)/i.test(e.autocomplete||'') ||
         overrides.some(k=>e.hasAttribute(k));
     })){
      entry.status='sensitive_or_overridden_form';rows.push(entry);continue;
   }
   entry.label=plain(f.getAttribute('aria-label')||
      Array.from(f.querySelectorAll('legend,h1,h2,h3')).slice(0,6).find(e=>shown(e))?.innerText);
   if(risk.test(entry.label)){entry.label='';entry.status='sensitive_or_overridden_form';rows.push(entry);continue;}
   for(const e of owned){
      const tag=e.tagName.toLowerCase(), type=e.type||'', i=index.get(e);
      if(tag==='fieldset'||tag==='output')continue;
      const formField=tag==='textarea'||tag==='input'&&['text','number'].includes(type);
      const button=['button','input'].includes(tag)&&['submit','button','reset'].includes(type);
      if(!formField&&!button){entry.status='unsupported_control';break;}
      if(button&&type==='reset')continue;
      const visible=Number.isInteger(i)&&shown(e);
      if(e.hidden||e.closest('[hidden],[aria-hidden="true"],[inert]')||
         getComputedStyle(e).display==='none'||getComputedStyle(e).visibility!=='visible'){
          entry.status='hidden_owned_control';break;
      }
      // Only a fixed fact bit for presence; never send the source input value.
      const required=formField&&e.required;
      const label=plain(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.innerText||
                       e.getAttribute('title')||e.getAttribute('placeholder')||(tag==='input'&&button?e.value:''));
      if(risk.test(label)){entry.status='sensitive_or_overridden_form';break;}
      if(required&&(!visible||e.hasAttribute('pattern'))){entry.status='required_field_not_supported';break;}
      if(visible)entry.members.push({i,tag,type,label,role:formField?'field':'button',required:!!required,
         empty:formField&&!String(e.value||'').trim(),valid:!formField||!!e.validity?.valid,
         maxLength:formField&&e.maxLength>=0?e.maxLength:null,
         minLength:formField&&e.minLength>=0?e.minLength:null,
         min:type==='number'?plain(e.getAttribute('min'),24):'',max:type==='number'?plain(e.getAttribute('max'),24):'',
         step:type==='number'?plain(e.getAttribute('step'),24):''});
   }
   if(entry.status!=='local')entry.members=[];
   else {
      const n=entry.members.filter(x=>x.required).length;
      if(n<1||n>3){entry.status='required_count_not_supported';entry.members=[];}
   }
   rows.push(entry);
 }
 return rows;
}
"""

_NUMBER=('42','8','2','1')
_LEDGER=re.compile(r'\b(?:ledger|expenses?|bookkeeping|spending|budget|transactions?)\b|记账|記帳|账本|帳本|支出|预算|預算|收支',re.I)
_MATH=re.compile(r'^(?:calculate(?:\s+(?:total|value|amount|quantity|result))?|计算(?:总额|结果)?|計算(?:總額|結果)?)$',re.I)
_SENSITIVE=re.compile(
    r'\b(?:email|e-mail|tel|telephone|phone|mobile|sms|credential|password|passcode|'
    r'login|sign[\s-]?in|register|oauth|token|account|billing|wallet|payment|'
    r'credit|bank|routing|cvv|cvc|shipping|address|url|webhook|upload|publish|subscribe)\b|'
    r'登录|登陆|注册|账号|账户|密碼|密码|邮箱|邮件|手机|电话|付款|支付|地址',re.I)
_ENTRY=re.compile(r'\b(?:amount|quantity|units?|count|number|minutes?|hours?|size|measure)\b|数量|单位|时长|数值',re.I)
_DETAIL=re.compile(r'\b(?:description|detail|notes?|memo|body|comment|description)\b|描述|详情|备注|正文',re.I)
_COMMIT=re.compile(r'^(?:add|create|save)(?:\s+(?:an?|the|new)\b)?(?:\s+.{2,34})?$|^(?:新增|添加|新建|创建|保存)(?:.{1,14})?$',re.I)


def _safe(row,member):
    return (isinstance(row,dict) and isinstance(member,dict) and row.get('form') is True
            and row.get('i')==member.get('i') and row.get('tag')==member.get('tag')
            and row.get('type')==member.get('type') and scene_route._safe(row)
            and isinstance(member.get('label'),str)
            and bool(member['label']) and scene_route._text(member['label']).casefold()==scene_route._text(row.get('label')).casefold()
            and not _SENSITIVE.search(' '.join(str(row.get(k,'') or '')[:140] for k in ('label','hint','id','placeholder'))))


def _forms(facts):
    if not isinstance(facts,list) or len(facts)>16:return []
    return [f for f in facts if isinstance(f,dict) and re.fullmatch(r'form-(?:[0-9]|1[0-5])',str(f.get('key','')))
            and f.get('status')=='local' and isinstance(f.get('members'),list) and 1<=len(f['members'])<=16
            and all(isinstance(m,dict) and type(m.get('i')) is int and 0<=m['i']<140 for m in f['members'])
            and len({m['i'] for m in f['members']})==len(f['members'])]


def bind(rows,facts):
    """Decorate only known-safe DOM rows; never synthesize a row or locator."""
    if not isinstance(rows,list) or len(rows)>180:return []
    by_index={}
    for form in _forms(facts):
        for m in form['members']:
            # Impossible in the real DOM; refuse contradictory supplied facts.
            if m['i'] in by_index:by_index[m['i']]=None
            else:by_index[m['i']]=(form,m)
    out=[]
    for row in rows:
        item=by_index.get(row.get('i')) if isinstance(row,dict) else None
        if item and _safe(row,item[1]):
            row={**row,'formKey':item[0]['key']}
        out.append(row)
    return out


def _number_choices(member):
    def dec(s,default=None):
        if s in ('',None):return default
        if not re.fullmatch(r'-?\d{1,7}(?:\.\d{1,6})?',str(s)):raise ValueError('unbounded numeric declaration')
        value=Decimal(s)
        if not value.is_finite() or abs(value)>1000000:raise ValueError('unbounded numeric declaration')
        return value
    try:
        lo=dec(member.get('min'));hi=dec(member.get('max'))
        raw=member.get('step')
        step=None if raw=='any' else dec(raw,Decimal(1))
        if step is not None and step<=0:return []
        if lo is not None and hi is not None and lo>hi:return []
        base=lo or Decimal(0)
        return [x for x in _NUMBER
                if (lo is None or Decimal(x)>=lo) and (hi is None or Decimal(x)<=hi) and
                (step is None or (Decimal(x)-base)%step==0)]
    except (TypeError,ValueError,InvalidOperation):
        return []


def _suggest(row,member,domain):
    label=' '.join(str(row.get(k,'') or '')[:95] for k in ('label','placeholder'))
    if member.get('type')=='number':
        return _number_choices(member) if _ENTRY.search(label) else []
    if member.get('type') not in ('text','textarea'):return []
    if row.get('inputmode') in ('email','tel','url','numeric','decimal'):return []
    if _DETAIL.search(label):candidates=[scene_route.CHILD_VALUES['note'],scene_route.CHILD_VALUES['item']]
    elif scene_route.NAME.search(label) or scene_route.CHILD_SHORT.search(label):
        inferred=_domain(label) or domain
        if inferred=='ledger':inferred='item'
        if inferred=='math':return []
        candidates=[v for k,_,v in scene_route.DOMAINS if k==inferred]
        if inferred in scene_route.CHILD_VALUES:candidates.append(scene_route.CHILD_VALUES[inferred])
    else:return []
    lo=member.get('minLength');hi=member.get('maxLength')
    lo=0 if lo is None else lo;hi=80 if hi is None else hi
    if type(lo) is not int or type(hi) is not int or not 0<=lo<=hi:return []
    return [v for v in candidates if v in scene_route.SAFE_VALUES and lo<=len(v)<=min(hi,80)]


def _domain(label):
    if _MATH.fullmatch(label):return 'math'
    if _LEDGER.search(label):return 'ledger'
    return scene_route._domain(label)


def _button_name(label,domain):
    if not isinstance(label,str) or _SENSITIVE.search(label) or scene_route.BLOCK.search(label):return False
    inferred=_domain(label)
    if domain=='math':return bool(_MATH.fullmatch(label))
    return bool(domain and _COMMIT.fullmatch(label) and (not inferred or inferred==domain))


def _commit(row,domain):
    label=scene_route._text(row.get('label'))
    return bool(scene_route._native_button(row) and row.get('tag') in ('input','button')
                and row.get('type') in ('submit','button') and _button_name(label,domain))


def _form_domain(rows,form):
    labels=[str(r.get('label','')) for r in rows]
    commit_hints=[s for s in labels if _COMMIT.fullmatch(s) or _MATH.fullmatch(s)]
    heading=str(form.get('label','') or '')[:80]
    if heading and (_SENSITIVE.search(heading) or scene_route.BLOCK.search(heading)):return None
    priority={_domain(s) for s in [*commit_hints,heading]}-{None}
    if len(priority)>1:return None
    if len(priority)==1:return next(iter(priority))
    domains={_domain(s) for s in labels if not (_DETAIL.search(s) or _ENTRY.search(s))}-{None}
    if len(domains)==1:return next(iter(domains))
    if not domains and any(scene_route.CHILD_SHORT.search(s) for s in labels):return 'task'
    return None


def plans(rows,forms,budget=4):
    if type(budget) is not int or not 2<=budget<=6:return []
    bound=bind(rows,forms);plans=[]
    for form in _forms(forms):
        members={m['i']:m for m in form['members']}
        current=[r for r in bound if isinstance(r,dict) and r.get('formKey')==form['key'] and r.get('i') in members]
        domain=_form_domain(current,form)
        needed=[m for m in members.values() if m.get('required') is True]
        if not domain or not 1<=len(needed)<=3 or len({r['i'] for r in current})!=len(current) or any(
            m['i'] not in {r['i'] for r in current} for m in needed):continue
        commits=[r for r in current if members[r['i']].get('role')=='button' and _commit(r,domain)]
        if len(commits)!=1:continue
        pending=[];allocated=set()
        for row in current:
            m=members[row['i']]
            if m not in needed:continue
            if m.get('empty') is False:
                if m.get('valid') is not True:break
                continue
            values=_suggest(row,m,domain)
            value=next((x for x in values if x not in allocated),None)
            if value is None:break
            pending.append({'row':{**row,'formDomain':domain},'op':'fill','value':value});allocated.add(value)
        else:
            if 1<=len(pending)<budget:
                plans.append([*pending,{'row':{**commits[0],'formDomain':domain},'op':'click','value':''}])
        if len(plans)>=3:break
    return plans


def allowed_live(form,row,op,value,*,commit=False):
    """Recheck one live form member against the pinned plan without acting."""
    if not _forms([form]) or not isinstance(row,dict) or row.get('formKey')!=form['key']:
        return False
    domain=row.get('formDomain')
    if domain not in ({d for d,_,_ in scene_route.DOMAINS}|{'ledger','math'}):return False
    member=next((m for m in form['members'] if m['i']==row.get('i')),None)
    if not _safe(row,member):return False
    if op=='fill':
        return bool(not commit and member.get('role')=='field' and member.get('required') is True and
                    member.get('empty') is True and isinstance(value,str) and value in _suggest(row,member,domain))
    if op=='click':
        needed=[m for m in form['members'] if m.get('required') is True]
        return bool(commit and value=='' and 1<=len(needed)<=3 and member.get('role')=='button' and _commit(row,domain) and
                    sum(x.get('role')=='button' and _button_name(scene_route._text(x.get('label')),domain) for x in form['members'])==1 and
                    all(x.get('valid') is True and x.get('empty') is False for x in needed))
    return False
