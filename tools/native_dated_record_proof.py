"""Evidence of a synthetic dated reading added to a passive native history."""
from datetime import date
from decimal import Decimal
import hashlib
import json
import math
import re

from tools import markup_proof as M

KIND='native-dated-record'
SCOPE='native-dated-record/v1'
UNITS=frozenset(('kg','g','lb','oz','km','m','cm','mm','mi','ft','in','l','ml','kwh','kw'))
NUM=re.compile(r'-?(?:0|[1-9][0-9]{0,5})(?:\.[0-9]{1,3})?')

OBSERVE_JS=r"""
(option) => {
 const discovery=option?.discovery===true;
 if(location.origin!=='https://preview.invalid'||innerWidth!==1600||innerHeight!==1000||
    visualViewport?.scale!==1||!document.body?.isConnected)return [];
 const hidden='[hidden],[inert],[aria-hidden=true],pre,code,template,script,style,dialog,[role=dialog],nav';
 const input='input,textarea,select,form,button,a[href],iframe,[role=button],[role=textbox],[contenteditable]:not([contenteditable=false]),[tabindex]:not([tabindex="-1"])';
 const units='kg|g|lb|oz|km|m|cm|mm|mi|ft|in|l|ml|kwh|kw';
 const reading=new RegExp('^(-?(?:0|[1-9][0-9]{0,5})(?:\\.[0-9]{1,3})?)(?: ?('+units+'))?$','i');
 const valueLabel=new RegExp('^(?:measurement|reading|value|weight|length|distance|height|volume|energy|power|amount)(?: ?\\(('+units+')\\))?$','i');
 const history=/^(?:(?:full|recent|complete) )?(?:(?:measurement|reading|weight|length|distance|height|volume|energy|power|record|recorded measurement) (?:history|log|records)|(?:measurement|reading) log|record history)$/i;
 const clean=s=>String(s||'').trim().replace(/\s+/g,' ');
 const months=['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'];
 const names=['january','february','march','april','may','june','july','august','september','october','november','december'];
 const weekdays=['sunday','monday','tuesday','wednesday','thursday','friday','saturday'];
 function iso(s){
   let y,m,d,a,x,w=null;
   const pref=/^(Sun(?:day)?|Mon(?:day)?|Tue(?:sday)?|Wed(?:nesday)?|Thu(?:rsday)?|Fri(?:day)?|Sat(?:urday)?), (.+)$/i.exec(s);
   if(pref){
     const n=pref[1].toLowerCase();
     w=weekdays.findIndex(v=>n===v||n===v.slice(0,3));
     s=pref[2];
   }
   if((a=/^(19[7-9]\d|20\d\d|2100)-(\d{2})-(\d{2})$/.exec(s))){[,y,m,d]=a;}
   else if((a=/^(\d{1,2})\/(\d{1,2})\/(19[7-9]\d|20\d\d|2100)$/.exec(s))){
     const [,u,v,year]=a; const locale=String(document.documentElement.lang||'').toLowerCase();
     if(+u<=12&&(+v>12||locale==='en-us'||+u===+v)){m=u;d=v;}
     else if(+u>12&&+v<=12&&locale!=='en-us'){m=v;d=u;}
     else if(+u<=12&&+v<=12&&(locale==='en-gb'||locale==='en-au')){d=u;m=v;}
     else return null;
     y=year;
   } else if((a=/^([A-Za-z]{3,9}) (\d{1,2}),? (19[7-9]\d|20\d\d|2100)$/.exec(s))){[,x,d,y]=a;}
   else if((a=/^(\d{1,2}) ([A-Za-z]{3,9}),? (19[7-9]\d|20\d\d|2100)$/.exec(s))){[,d,x,y]=a;}
   else return null;
   if(x){x=x.toLowerCase(); m=(x.length===3?months:names).indexOf(x)+1;}
   y=+y;m=+m;d=+d;
   if(m<1||m>12||d<1||d>31)return null;
   const n=new Date(Date.UTC(y,m-1,d));
   if(n.getUTCFullYear()!==y||n.getUTCMonth()!==m-1||n.getUTCDate()!==d||
      (w!==null&&n.getUTCDay()!==w))return null;
   return [String(y),String(m).padStart(2,'0'),String(d).padStart(2,'0')].join('-');
 }
 function id(e){
   if(e.id&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id)&&document.getElementById(e.id)===e)return 'id:'+e.id;
   const p=[];
   for(let n=e;n&&n!==document.body&&p.length<7;n=n.parentElement){
     if(!n.parentElement||n.parentElement.children.length>9999)return null;
     p.unshift(Array.prototype.indexOf.call(n.parentElement.children,n));
     if(n.parentElement===document.body)return 'dom:'+p.join('/');
   }
   return null;
 }
 function box(e,b,hit=true){
   if(!e||!b||![b.x,b.y,b.width,b.height].every(Number.isFinite)||b.width<8||b.height<8||
      (!discovery&&(b.x<0||b.y<0||b.right>1600||b.bottom>1000))||
      (discovery&&(Math.abs(b.x)>20000||Math.abs(b.y)>40000))||e.closest(hidden)||e.closest(input))return null;
   for(let n=e,j=0;n;n=n.parentElement){
     if(++j>30)return null;
     const s=getComputedStyle(n);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.3||s.contentVisibility==='hidden')return null;
   }
   if(hit&&!discovery&&!([.28,.5,.72].every(a=>{const z=document.elementFromPoint(b.x+b.width*a,b.y+b.height*.5);return z&&(z===e||e.contains(z));})))return null;
   return [b.x,b.y,b.width,b.height];
 }
 function leaf(e){
   if(!e)return null;
   const outer=e;
   for(let i=0;e.children.length&&i<3;i++){
     if(e.children.length!==1||Array.from(e.childNodes).some(n=>n.nodeType===3&&clean(n.nodeValue)))return null;
     e=e.firstElementChild;
     if(!e.matches('span,time,strong,b,p'))return null;
   }
   if(e.children.length||!outer.contains(e))return null;
   const a=Array.from(e.childNodes).filter(n=>n.nodeType===3&&clean(n.nodeValue));
   if(a.length!==1)return null;
   const t=clean(a[0].nodeValue);
   const native=clean(e.innerText);
   const transform=getComputedStyle(e).textTransform;
   const caseOnly=/^[\x20-\x7e]+$/.test(t)&&
     ((transform==='uppercase'&&native===t.toUpperCase())||
      (transform==='lowercase'&&native===t.toLowerCase()));
   if(t.length>44||(t!==native&&!caseOnly))return null;
   const r=document.createRange();
   r.setStart(a[0],a[0].nodeValue.length-a[0].nodeValue.trimStart().length);
   r.setEnd(a[0],a[0].nodeValue.trimEnd().length);
   if(r.getClientRects().length!==1)return null;
   const b=box(e,r.getBoundingClientRect());
   return b?{text:t,box:b}:null;
 }
 function tableInScrollWrapper(e,outer){
   if(!outer?.matches('div,section')||outer.children.length>2||
      !['auto','scroll'].some(z=>z===getComputedStyle(outer).overflowX||z===getComputedStyle(outer).overflowY))return false;
   const children=Array.from(outer.children);
   if(!children.includes(e))return false;
   if(children.length===1)return true;
   const empty=children.find(n=>n!==e);
   const blocked=input+',table,[role=table],[role=grid],[role=link],[role=menuitem],[onclick],[tabindex],summary';
   return empty.matches('div')&&
      ['log-empty','empty-state','empty-message','no-records'].some(t=>empty.classList.contains(t))&&
      !empty.matches(blocked)&&!empty.querySelector(blocked);
 }
 function named(e){
   const labels=[];
   const bare=clean(e.getAttribute('aria-label'));
   if(bare)labels.push(bare);
   const ref=e.getAttribute('aria-labelledby');
   if(ref&&/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(ref)){const A=leaf(document.getElementById(ref));if(A)labels.push(A.text);}
   if(e.matches('table')&&e.caption){const c=leaf(e.caption);if(c)labels.push(c.text);}
   const outer=e.parentElement;
   const wrapper=e.matches('table')&&tableInScrollWrapper(e,outer);
   for(const prev of [e.previousElementSibling,outer?.previousElementSibling]){
     const headed=prev?.matches('h1,h2,h3,h4,[role=heading]')&&
       (!outer?.matches('body,main,html')||prev===e.previousElementSibling);
     const exactTitle=e.matches('table')&&prev?.matches('div')&&
       (prev===e.previousElementSibling||wrapper)&&
       ['panel-title','section-title','table-title','history-title'].some(t=>prev.classList.contains(t))&&
       !prev.querySelector(input)&&!prev.closest(input);
     if(headed||exactTitle){const a=leaf(prev); if(a)labels.push(a.text);}
   }
   return labels.some(x=>history.test(x));
 }
 const hosts=document.querySelectorAll('table,ul,ol,[role=list]');
 if(hosts.length>450)return [];
 const out=[];
 for(const e of hosts){
   if(discovery&&!e.matches('table')||!named(e)||e.closest(input))continue;
   const host=box(e,e.getBoundingClientRect(),false),key=id(e);
   if(!key||!host||host[2]<70||host[2]>1220||host[3]>650)continue;
   const table=e.matches('table');
   let setup, items, failed=false;
   if(table){
     if(!e.tHead||e.tHead.rows.length!==1||e.tBodies.length!==1)continue;
     const hs=Array.from(e.tHead.rows[0].cells);
     if(hs.length<2||hs.length>8||hs.some(t=>!t.matches('th')||t.colSpan!==1||t.rowSpan!==1))continue;
     const lenses=hs.map(leaf);
     const idx=lenses.flatMap((v,i)=>v&&/^(?:date|record date|reading date|measurement date)$/i.test(v.text)?[i]:[]);
     const js=lenses.flatMap((v,i)=>v&&valueLabel.test(v.text)?[i]:[]);
     if(idx.length!==1||js.length!==1||idx[0]===js[0])continue;
     const actions=lenses.flatMap((v,i)=>v&&/^actions?$/i.test(v.text)?[i]:[]);
     if(actions.length>1)continue;
     const tail=hs.length-1, h=hs[tail];
     const unnamed=!actions.length&&tail!==idx[0]&&tail!==js[0]&&!lenses[tail]&&
       !h.children.length&&!h.getAttribute('aria-label')&&!h.getAttribute('aria-labelledby')&&
       !clean(h.textContent)&&!!box(h,h.getBoundingClientRect());
     if(unnamed)actions.push(tail);
     if(discovery){
       const [x,y,w,h]=host;
       out.push({kind:'native-dated-table-discovery',key,stamp:performance.timeOrigin,
                 renderedCSS:true,inViewport:x>=0&&y>=0&&x+w<=1600&&y+h<=1000,box:host});
       if(out.length>6)return [];
       continue; // Do not read any tbody rows or cells in discovery.
     }
     if(e.querySelector('form,iframe,object,embed')||
        Array.from(e.querySelectorAll(input)).some(n=>{
          const c=n.closest('td,th');
          return actions.length!==1||!c||c.closest('table')!==e||
                 c.parentElement?.parentElement!==e.tBodies[0]||c.cellIndex!==actions[0]||
                 !n.matches('button,[role=button]');
        }))continue;
     setup=[idx[0],js[0],valueLabel.exec(lenses[js[0]].text)[1]||null,hs.length,unnamed];
     items=Array.from(e.tBodies[0].rows);
   }else{
     items=Array.from(e.children);
     if(e.querySelector(input)||items.some(n=>!n.matches('li,[role=listitem]')))continue;
   }
   if(items.length>24)continue;
   const rows=[]; const dates=new Set();
   for(const el of items){
     const b=box(el,el.getBoundingClientRect(),false);
     let dateEl, valEl, u;
     if(table){
       const c=Array.from(el.cells);
       if(c.length!==setup[3]||c.some(x=>x.colSpan!==1||x.rowSpan!==1)){failed=true;break;}
       if(setup[4]){
         // A separate unnamed trailing column may contain at most two
         // genuine native actions. We never read their labels or click them.
         function passiveActionCell(el,depth){
           if(depth>3||!el)return -1;
           if(el.matches('button,[role=button]'))return 1;
           if(!el.matches('td,div,span')||!el.children.length||el.children.length>2||
              Array.from(el.childNodes).some(n=>n.nodeType===3&&clean(n.nodeValue)))return -1;
           const counts=Array.from(el.children).map(child=>passiveActionCell(child,depth+1));
           return counts.every(x=>x>0)?counts.reduce((a,b)=>a+b,0):-1;
         }
         const count=passiveActionCell(c[c.length-1],0);
         if(count<1||count>2){failed=true;break;}
       }
       [dateEl,valEl,u]=[c[setup[0]],c[setup[1]],setup[2]];
     }else{
       const c=Array.from(el.children);
       const attr=n=>clean(n.getAttribute('data-label')||n.getAttribute('aria-label'));
       const ds=c.filter(n=>/^(?:date|record date|reading date|measurement date)$/i.test(attr(n)));
       const vs=c.filter(n=>valueLabel.test(attr(n)));
       if(c.length<2||c.length>8||ds.length!==1||vs.length!==1){failed=true;break;}
       [dateEl,valEl,u]=[ds[0],vs[0],valueLabel.exec(attr(vs[0]))[1]||null];
     }
     if(dateEl.querySelector(input)||valEl.querySelector(input)){failed=true;break;}
     const d=leaf(dateEl),v=leaf(valEl),day=d&&iso(d.text),m=v&&reading.exec(v.text);
     const val=m&&m[1], explicit=m&&m[2]?.toLowerCase(), expected=u&&u.toLowerCase();
     const unit=explicit||expected;
     if(!b||!day||!val||!unit||dates.has(day)||(explicit&&expected&&explicit!==expected)){failed=true;break;}
     dates.add(day);
     rows.push({key:day,date:day,value:val,unit,box:b,dateBox:d.box,valueBox:v.box});
   }
   if(!failed)out.push({kind:'native-dated-record',key,stamp:performance.timeOrigin,box:host,rows});
   if(out.length>6)return [];
 }
 return out;
}
"""


def _iso(v):
    try:return isinstance(v,str) and date.fromisoformat(v).isoformat()==v and 1970<=int(v[:4])<=2100
    except ValueError:return False


def _tuple(x):
    if not isinstance(x,dict):return None
    d=x.get('date'); v=x.get('value'); u=x.get('unit')
    if not _iso(d) or not isinstance(v,str) or not NUM.fullmatch(v) or not isinstance(u,str) or u not in UNITS:return None
    return d,Decimal(v).normalize(),u


def _rec(records,key):
    if isinstance(records,dict):records=[records]
    if not isinstance(records,(list,tuple)) or len(records)>120:return None
    hits=[x for x in records if isinstance(x,dict) and x.get('kind')==KIND and x.get('key')==key]
    if len(hits)!=1:return None
    p=hits[0]; box=M._rect(p.get('box')); stamp=p.get('stamp'); rows=p.get('rows')
    if (not box or type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or
        not isinstance(rows,list) or len(rows)>24):return None
    used=set(); old=[]
    for r in rows:
        t=_tuple(r)
        if not t or r.get('key')!=t[0] or t[0] in used:return None
        rb,db,vb=(M._rect(r.get(k)) for k in ('box','dateBox','valueBox'))
        if not all((rb,db,vb)) or not M._inside(box,rb) or any(not M._inside(rb,z) for z in (db,vb)) or M._overlaps(db,vb) or any(M._overlaps(rb,z) for z in old):return None
        used.add(t[0]);old.append(rb)
    return p


def _sig(p):
    # Full ordered history; no prior raw values included in the exposed evidence.
    sig=[[r['date'],str(_tuple(r)[1]),r['unit']] for r in p['rows']]
    return hashlib.sha256(json.dumps([SCOPE,p['key'],sig],separators=(',',':')).encode()).hexdigest()


def state_at(records,surface):
    if not isinstance(surface,dict):return None
    s=surface.get('surface',surface)
    if not isinstance(s,dict) or s.get('kind')!=KIND or s.get('scope')!=SCOPE:return None
    key=s.get('key')
    p=_rec(records,key) if isinstance(key,str) and M.KEY.fullmatch(key) else None
    return _sig(p) if p else None


def verify(negative,one,two,plan):
    if not isinstance(plan,list) or not 1<=len(plan)<=8 or any(not isinstance(x,dict) or not isinstance(x.get('row'),dict) for x in plan):
        return None,0
    p=plan[-1];row=p['row'];key=row.get('datedRecordKey'); intent=p.get('datedIntent',row.get('datedIntent')); wish=_tuple(intent)
    if not isinstance(key,str) or not M.KEY.fullmatch(key) or not wish:return None,0
    boxes=[M._rect(a['row'].get('box')) for a in plan]
    fields=p.get('datedFieldBoxes',row.get('datedFieldBoxes'))
    if fields is not None:
        if not isinstance(fields,(list,tuple)) or not 1<=len(fields)<=10:return None,0
        boxes.extend(M._rect(a) for a in fields)
    if not all(boxes):return None,0
    shift=p.get('datedViewportShift',row.get('datedViewportShift',[0,0]))
    if (not isinstance(shift,(list,tuple)) or len(shift)!=2 or
        any(type(n) not in (int,float) or not math.isfinite(n) or abs(n)>40000 for n in shift)):return None,0
    dx,dy=shift; clipped=[]
    for x,y,w,h in boxes:
        x+=dx;y+=dy
        left,top=max(0,x),max(0,y)
        right,bottom=min(1600,x+w),min(1000,y+h)
        if right>left and bottom>top:clipped.append((left,top,right-left,bottom-top))
    boxes=clipped
    captures=[]; stamps=set(); base=end=None; res=None
    try:
        for k,run in enumerate((negative,one,two)):
            if not isinstance(run,dict) or not isinstance(run.get('surfaces'),(list,tuple)) or len(run['surfaces'])!=3:return None,0
            rs=[_rec(x,key) for x in run['surfaces']]
            if not all(rs) or rs[0]['stamp'] in stamps or any(x['stamp']!=rs[0]['stamp'] for x in rs):return None,0
            stamps.add(rs[0]['stamp'])
            if base is None:base=rs[0]
            if (any(r['date']==wish[0] for r in base['rows']) or _sig(rs[0])!=_sig(base) or
                any(any(M._overlaps(b,x['box']) for b in boxes) or
                    not M._near(base['box'],x['box'],5,height=False) for x in rs)):return None,0
            if not k:
                if any(_sig(x)!=_sig(base) for x in rs):return None,0
            else:
                if end is None:end=rs[1]
                for x in rs[1:]:
                    if _sig(x)!=_sig(end) or len(x['rows'])!=len(base['rows'])+1:return None,0
                    baseline=[_tuple(a) for a in base['rows']]
                    others=[_tuple(a) for a in x['rows'] if a['date']!=wish[0]]
                    item=next((a for a in x['rows'] if _tuple(a)==wish),None)
                    if baseline!=others or not item:return None,0
                    if res is None:res=item
                    if any(not M._near(item[g],res[g],4) for g in ('box','dateBox','valueBox')):return None,0
            shots=M._frames(run)
            if not shots:return None,0
            captures.append(shots)
        scores=[]
        for keybox in ('dateBox','valueBox'):
            box=res[keybox]
            control=[M._crop(im,box) for im in captures[0]]
            baseline=M._glyph(control[0]); noise=max(M._delta(control[0],z) for z in control[1:])
            masks=[]; counts=[]
            for frames in captures[1:]:
                a,b,c=(M._crop(im,box) for im in frames)
                diff=min(M._delta(a,b),M._delta(a,c)); g,h=M._glyph(b),M._glyph(c)
                if (diff<max(30,.052*a.width*a.height,noise*3+15) or g is None or h is None or M._jaccard(g,h)<.73 or
                    baseline is not None and M._jaccard(baseline,h)>.76):return None,0
                masks.append(h);counts.append(diff)
            if M._jaccard(*masks)<.70:return None,0
            scores.append(min(counts))
        roi=M._roi([res['dateBox'],res['valueBox']]); pixels=min(scores)
        caption='Dated reading recorded: '+wish[0]
        s=dict(kind=KIND,key=key,scope=SCOPE,beforeSig=_sig(base),afterSig=_sig(end),date=intent['date'],
               value=intent['value'],unit=wish[2],associationOnly=True,literalText=False,
               dateROI=M._roi([res['dateBox']]),valueROI=M._roi([res['valueBox']]),
               rowROI=M._roi([res['box']]),resultROI=roi)
        return dict(surface=s,matched=[caption],visibleResult=caption,resultIsLiteralText=False,resultROI=roi,
                    targetROI=roi,effect=roi,region=roi,pixels=pixels,hoverUnchanged=True,independentReplays=2),pixels
    except (ValueError,TypeError,OverflowError,OSError):
        return None,0
