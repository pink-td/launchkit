"""Native local tab activation as setup, never as business-result proof."""
from __future__ import annotations
import math
import re
from urllib.parse import urlsplit

OP='local_tab'
TAG='native-local-tab'
INDEX=54000
_ID=re.compile(r'[A-Za-z][A-Za-z0-9_-]{0,63}\Z')
_KEY=re.compile(r'(?:id:[A-Za-z][A-Za-z0-9_-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,7})\Z')
_RISK=re.compile(r'\b(?:login|log[\s-]?out|sign[\s-]?(?:in|up|out)|register|password|auth|account|profile|admin|delete|remove|reset|upload|import|export|share|send|publish|billing|payment|pay|checkout|api|webhook|external|remote|consent|security|privacy|token|settings)\b',re.I)
SOURCE=r"""
()=>{
 if(location.origin!=='https://preview.invalid'||visualViewport?.scale!==1||
    innerWidth!==1600||innerHeight!==1000)return null;
 const risk=/\b(?:login|log[\s-]?out|sign[\s-]?(?:in|up|out)|register|password|auth|account|profile|admin|delete|remove|reset|upload|import|export|share|send|publish|billing|payment|pay|checkout|api|webhook|external|remote|consent|security|privacy|token|settings)\b/i;
 const safeId=/^[A-Za-z][A-Za-z0-9_-]{0,63}$/;
 const barred='form,a[href],dialog,[role=dialog],iframe,object,embed,[inert]';
 const groupsSelector='[role=tablist],nav,.tabs,.tab-bar,.tab-list,.tab-nav,.nav-tabs';
 const paneSelector='main,section,.tabpanel,.tab-pane,.view-pane,[role=tabpanel]';
 const override=['form','formaction','formtarget','formmethod','formenctype','formnovalidate','href','target','popovertarget','commandfor'];
 const clean=v=>String(v??'').trim().replace(/\s+/g,' ');
 function hints(e){return [e.id,e.getAttribute('aria-label'),e.getAttribute('title')].map(v=>
   clean(v).replace(/([a-z])([A-Z])/g,'$1 $2').replace(/[_-]+/g,' ')).join(' ');}
 function unique(id){
   if(!safeId.test(id||''))return null;
   const matches=document.querySelectorAll('#'+CSS.escape(id));
   return matches.length===1?matches[0]:null;
 }
 function key(e){
   if(unique(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let x=e;x&&x!==document.body&&p.length<8;x=x.parentElement){
     if(!x.parentElement||x.parentElement.children.length>300)return null;
     p.unshift(Array.prototype.indexOf.call(x.parentElement.children,x));
     if(x.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function cssVisible(e){
   for(let x=e;x&&x!==document.documentElement;x=x.parentElement){
     const s=getComputedStyle(x);
     if(x.hidden||s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.07||s.contentVisibility==='hidden')return false;
   }
   return true;
 }
 function hit(e,pane=false){
   if(!cssVisible(e)||e.closest(barred)||e.closest('[aria-hidden=true]'))return null;
   const r=e.getBoundingClientRect();
   if(![r.x,r.y,r.width,r.height].every(Number.isFinite)||r.width<18||r.height<16||
      r.x<0||r.y<0||r.right>innerWidth||(!pane&&r.bottom>innerHeight))return null;
   const h=Math.min(r.bottom,innerHeight)-r.y;
   if(h<(pane?36:16))return null;
   const x=r.x+r.width*.5,y=r.y+h*.5,n=document.elementFromPoint(x,y);
   return n&&(n===e||e.contains(n))?[r.x,r.y,r.width,h]:null;
 }
 function label(b){
   const raw=clean(b.getAttribute('aria-labelledby'));
   if(raw){
     const ids=raw.split(' '), els=ids.map(unique);
     return els.length<=2&&els.every(e=>e&&cssVisible(e))?clean(els.map(e=>e.innerText).join(' ')):'';
   }
   return clean(b.getAttribute('aria-label')||b.innerText);
 }
 if(risk.test(clean(document.title))||Array.from(document.querySelectorAll('input[type=password],input[type=email],input[autocomplete=username]')).some(e=>hit(e)))return null;
 const groups=Array.from(document.querySelectorAll(groupsSelector)), out=[];
 if(groups.length>18)return null;
 for(const g of groups){
   const k=key(g),aria=g.getAttribute('role')==='tablist';
   if(!k||!cssVisible(g)||g.closest(barred)||risk.test(hints(g))||g.querySelector(groupsSelector)||
      (aria?g.closest('nav'):g.hasAttribute('role')||(g.closest('nav')&&g.closest('nav')!==g)))continue;
   const all=Array.from(g.querySelectorAll('button,[role=tab],a[href],input,select,textarea,[role=button],iframe'));
   if(all.length<2||all.length>5)continue;
   const tabs=[], panes=[];let fail=false;
   for(const [slot,b] of all.entries()){
     const raw=b.getAttribute('aria-controls'), data=b.getAttribute('data-tab');
     const ar=b.getAttribute('role')==='tab';
     const e=unique(aria?(ar?raw:data):data);
     const n=label(b),bk=key(b),box=hit(b);
     if(b.tagName!=='BUTTON'||b.form||b.matches(':disabled')||b.getAttribute('aria-disabled')==='true'||
        (aria?b.closest('[role=tablist]')!==g:b.parentElement!==g||ar||raw!==null||
          b.hasAttribute('aria-selected')||b.hasAttribute('aria-current'))||override.some(a=>b.hasAttribute(a))||
        !(b.type==='button'||(b.type==='submit'&&!b.hasAttribute('type')))||
        !box||!bk||!n||n.length>60||risk.test(n+' '+hints(b))||
        !e||panes.includes(e)||e.contains(g)||g.contains(e)||e.closest(barred)||
        risk.test(hints(e))||e.closest('nav')||(!aria&&!e.matches(paneSelector))||
        (ar&&(e.getAttribute('role')!=='tabpanel'||(data!==null&&data!==raw)))||
        (!ar&&(raw!==null||b.hasAttribute('role')))){
       fail=true;break;
     }
     const reverse=e.getAttribute('aria-labelledby');
     if(reverse!==null&&(!b.id||reverse!==b.id)){fail=true;break;}
     panes.push(e);tabs.push({slot,id:bk,target:e.id,label:n,box});
   }
   if(fail||new Set(tabs.map(t=>t.label.toLowerCase())).size!==all.length||
      !panes.every(e=>e.parentElement===panes[0].parentElement))continue;
   let scope=null;
   for(let x=g.parentElement,i=0;x&&x!==document.body&&i<5;x=x.parentElement,i++)
     if(panes.every(e=>x.contains(e))){scope=x;break;}
   if(!scope||scope.closest(barred)||scope.closest('nav')||risk.test(hints(scope)))continue;
   const shown=panes.map(cssVisible), active=shown.indexOf(true);
   if(active<0||shown.lastIndexOf(true)!==active||!hit(panes[active],true)||
      all.some((b,i)=>b.hasAttribute('aria-selected')&&b.getAttribute('aria-selected')!==String(i===active)))continue;
   out.push({kind:'native-local-tabs',key:k,stamp:performance.timeOrigin,active,tabs});
 }
 return out.length===1?out[0]:null;
}
"""


class TabRejected(ValueError):
    pass


def _url(page):
    u=page.url
    try:
        p=urlsplit(u)
        return u if p.scheme=='https' and p.netloc=='preview.invalid' and p.path.startswith('/') else None
    except (TypeError,ValueError):
        return None


def _valid(raw):
    if (not isinstance(raw,dict) or raw.get('kind')!='native-local-tabs'
            or not isinstance(raw.get('key'),str) or not _KEY.fullmatch(raw['key'])
            or type(raw.get('stamp')) not in (float,int) or not math.isfinite(raw['stamp'])
            or type(raw.get('active')) is not int or not isinstance(raw.get('tabs'),list)
            or not 2<=len(raw['tabs'])<=5 or not 0<=raw['active']<len(raw['tabs'])):
        return None
    ids=set();targets=set();labels=set()
    for i,t in enumerate(raw['tabs']):
        if (not isinstance(t,dict) or type(t.get('slot')) is not int or t['slot']!=i
                or not isinstance(t.get('id'),str) or not _KEY.fullmatch(t['id']) or t['id'] in ids
                or not isinstance(t.get('target'),str) or not _ID.fullmatch(t['target']) or t['target'] in targets
                or not isinstance(t.get('label'),str) or not 1<=len(t['label'])<=60
                or _RISK.search(t['label']) or t['label'].casefold() in labels
                or not isinstance(t.get('box'),list) or len(t['box'])!=4):
            return None
        b=t['box']
        if (not all(type(v) in (float,int) and math.isfinite(v) for v in b) or min(b[:2])<0
                or min(b[2:])<16 or b[0]+b[2]>1600 or b[1]+b[3]>1000):
            return None
        ids.add(t['id']);targets.add(t['target']);labels.add(t['label'].casefold())
    return raw


def observe(page):
    before=_url(page)
    if not before:
        return None
    actual=_valid(page.evaluate(SOURCE))
    return actual if _url(page)==before else None


def _row(r,t):
    i=t['slot']
    return dict(i=INDEX+i,id=t['id'],tag=TAG,type=TAG,label=t['label'],box=t['box'],hint='',
                localTabKey=r['key'],localTabSlot=i,localTabTarget=t['target'],op=OP,value='tab:'+str(i))


def candidate_rows(page):
    r=observe(page)
    return [_row(r,t) for t in r['tabs'] if t['slot']!=r['active']] if r else []


def _live(state,row,value):
    if not state or not isinstance(row,dict) or type(row.get('localTabSlot')) is not int:
        return None
    i=row['localTabSlot']
    if not 0<=i<len(state['tabs']) or i==state['active']:
        return None
    t=state['tabs'][i]
    match=_row(state,t)
    return t if value==match['value'] and all(row.get(k)==match[k] for k in
           ('i','id','tag','type','label','localTabKey','localTabSlot','localTabTarget')) else None


def _signature(state):
    return tuple((t['slot'],t['id'],t['target'],t['label']) for t in state['tabs'])


def _perform(page,row,value,activate):
    before=_url(page)
    state=observe(page)
    target=_live(state,row,value)
    if not before or not target or _url(page)!=before:
        raise TabRejected('native local tab target no longer qualified')
    x,y,w,h=target['box']
    if activate:page.mouse.click(x+w*.5,y+h*.5)
    else:page.mouse.move(x+w*.5,y+h*.5)
    wanted=target['slot'] if activate else state['active']
    for attempt in range(7):
        if _url(page)!=before:
            raise TabRejected('tab changed the pinned preview URL')
        new=observe(page)
        if new and (new['stamp']!=state['stamp'] or new['key']!=state['key'] or _signature(new)!=_signature(state)):
            raise TabRejected('tab left its original document or scope')
        if new and new['active']==wanted:
            if _url(page)==before:
                return True
            break
        if new and new['active']!=state['active']:
            break
        if attempt<6:page.wait_for_timeout(35)
    raise TabRejected('expected native panel visibility transition was not observed')


def apply(page,row,value):
    return _perform(page,row,value,True)


def hover(page,row,value):
    return _perform(page,row,value,False)
