"""A bounded native workspace route: named collection, blank lane, one local record."""
from __future__ import annotations
import re
import time

OP="nested_article"
TAG="native-workspace-article"
INDEX=74111
WORKSPACE="Paper lantern planning"
PROBE="Pack color swatches"
PROTOCOL="native-workspace-article/v1"
_KEY=re.compile(r"[0-9]+(?:/[0-9]+){0,19}\Z")

class Rejected(ValueError):
    pass

FACTS=r'''(arg)=>{
 const b=document.body;
 if(!b||location.origin!=='https://preview.invalid'||window.top!==window||
    arg.title!=='Paper lantern planning'||arg.probe!=='Pack color swatches'||
    !['offer','empty','editor','result'].includes(arg.phase))return null;
 const norm=s=>String(s||'').trim().replace(/\s+/g,' ');
 const ref=e=>{const p=[];for(let x=e;x&&x!==b;x=x.parentElement){if(!x.parentElement||p.length>=20)return '';p.unshift([...x.parentElement.children].indexOf(x));}return p.join('/');};
 const safePath=p=>typeof p==='string'&&/^[0-9]+(?:\/[0-9]+){0,19}$/.test(p);
 const head='h1,h2,h3,h4,h5,h6,[role=heading]';
 const absent='[hidden],[inert],[aria-hidden=true],template,iframe,object,embed';
 const risky=/\b(?:user\s*name|log\s*in|sign\s*(?:in|up)|password|passcode|e-?mail|phone|account|credential|billing|payment|token|permission|network|subscribe|secret|share|upload|export|publish)\b|https?:|@/i;
 const actionRisk=/\b(?:delete|remove|reset|discard|clear|send|purge|archive|logout)\b/i;
 const xy=r=>[r.left,r.top,r.width,r.height].map(n=>Math.round(n*100)/100);
 const bounds=r=>r&&r.width>=5&&r.height>=5&&r.left>=-.03&&r.top>=-.03&&r.right<=innerWidth+.05&&r.bottom<=innerHeight+.05;
 const shown=(e,hit=false)=>{if(!e||!e.isConnected||e.closest(absent))return false;const r=e.getBoundingClientRect();if(!bounds(r))return false;
   for(let z=e;z&&z!==b;z=z.parentElement){const s=getComputedStyle(z);if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.3||s.contentVisibility==='hidden')return false;}
   if(!hit)return true;const n=document.elementFromPoint(r.left+r.width*.5,r.top+r.height*.5);return !!n&&e.contains(n);
 };
 const read=e=>norm(e?.getAttribute('aria-label')||e?.labels?.[0]?.innerText||e?.placeholder||e?.innerText);
 const noOverrides=e=>!['formaction','formtarget','formmethod','formenctype','formnovalidate','command','commandfor','popovertarget','onclick'].some(x=>e.hasAttribute(x));
 const button=(e,t)=>e?.tagName==='BUTTON'&&e.type===t&&!e.disabled&&!e.matches('[aria-disabled=true]')&&
   noOverrides(e)&&shown(e,true)&&!e.querySelector('a,button,input,select,textarea,[role=button]')&&!risky.test(read(e))&&!actionRisk.test(read(e));
 const text=(e,exp)=>e?.tagName==='INPUT'&&e.type==='text'&&!e.disabled&&!e.readOnly&&!e.matches('[aria-disabled=true]')&&
   noOverrides(e)&&shown(e,true)&&exp.test(read(e))&&!risky.test(read(e))&&!actionRisk.test(read(e));
 const out=e=>({path:ref(e),box:xy(e.getBoundingClientRect()),tag:e.tagName,type:e.type,label:read(e),owned:!!e.form});
 const one=rows=>rows.length===1?rows[0]:null;
 const all=(e,s)=>[...e.querySelectorAll(s)];
 const aside=one(all(b,'aside,[role=complementary]').filter(e=>shown(e)));
 const main=one(all(b,'main,[role=main]').filter(e=>shown(e)));
 if(!aside||!main||aside.contains(main)||main.contains(aside)||document.querySelector('dialog[open],[aria-modal=true]')||
    all(b,'input').some(e=>shown(e)&&(['password','email','tel'].includes(e.type)||risky.test(read(e)))))return null;
 const groupNoun='(?:boards?|projects?|collections?|workspaces?)';
 const createScope=new RegExp('^(?:[+＋] *)?(?:new|add|create) (?:a |an )?'+groupNoun+'$','i');
 const scopeField=new RegExp('^(?:new )?'+groupNoun+' (?:name|title)$','i');
 const sideName=new RegExp('^(?:(?:local|my) )?'+groupNoun+'$','i');
 const catalog=one(all(aside,'[aria-label],ul,ol,[role=list]').filter(e=>shown(e)&&sideName.test(norm(e.getAttribute('aria-label')))&&!e.matches('button,a,input,select,textarea')));
 const parentInput=one(all(aside,'input').filter(e=>!e.form&&text(e,scopeField)));
 const parentSave=one(all(aside,'button').filter(e=>!e.form&&button(e,'button')&&createScope.test(read(e))));
 if(!catalog||!parentInput||!parentSave||catalog.contains(parentInput)||catalog.contains(parentSave)||
    parentInput.parentElement!==parentSave.parentElement||parentInput.parentElement===aside||
    !/^(?:DIV|SECTION|FIELDSET)$/.test(parentInput.parentElement.tagName)||
    all(parentInput.parentElement,'button,input,textarea,select,a[href]').length!==2||
    Math.abs(parentInput.getBoundingClientRect().top-parentSave.getBoundingClientRect().top)>110)return null;
 const start=ref(parentSave);
 if(!safePath(start)||(arg.key&&arg.key!==start))return null;
 const scopeHeads=all(main,head).filter(e=>shown(e,true)&&norm(e.innerText)===arg.title);
 const sideNames=all(catalog,'span,p,strong,b,small,button,li').filter(e=>shown(e,true)&&!e.children.length&&norm(e.innerText)===arg.title);
 const stamp=String(performance.timeOrigin);
 if(!/^[0-9]{9,16}(?:\.[0-9]{1,6})?$/.test(stamp))return null;
 const base={key:start,stamp,entryField:out(parentInput),entrySubmit:out(parentSave)};
 if(arg.phase==='offer'){
   if(scopeHeads.length||sideNames.length||(parentInput.value&&parentInput.value!==arg.title))return null;
 }
 else if(scopeHeads.length!==1||sideNames.length!==1||
         !catalog.contains(sideNames[0].closest('button,[role=listitem],li'))||
         sideNames[0].closest('a[href],form,input,textarea,[role=alert],[role=status]'))return null;
 const initial=/^(?:to[\s-]?do|backlog|inbox|open|new|pending)(?: (?:cards|tasks|items|records))?$/i;
 const add=/^(?:[+＋]\s*)?(?:new|add|create) (?:a |an )?(?:card|task|item|record)$/i;
 const terminal=/^(?:create|add|save) (?:(?:new|a|an) )?(?:card|task|item|record)$/i;
 const fieldExp=/^(?:(?:new )?(?:card|task|item|record) (?:title|name)|title)$/i;
 const h=one(all(main,head).filter(e=>shown(e,true)&&initial.test(norm(e.innerText))&&!e.closest('article[draggable=true]')));
 if(!h)return null;
 const heading=norm(h.innerText);
 const localButtons=all(main,'button').filter(e=>!e.form&&button(e,'button')&&add.test(read(e)));
 let lane=null, opener=null, form=null;
 // Bind a unique native lane; never click an index or use the whole board.
 for(let z=h.parentElement;z&&z!==main;z=z.parentElement) {
    if(!z.matches('section,article,div,[role=region],[role=group]')||!shown(z)||
       all(z,head).filter(v=>shown(v)&&!v.closest('article[draggable=true]')).length!==1)continue;
    const picks=localButtons.filter(e=>z.contains(e)); const forms=all(z,'form').filter(e=>shown(e));
    if(arg.phase==='editor'&&picks.length<=1&&forms.length===1){lane=z;form=forms[0];break;}
    if(arg.phase!=='editor'&&picks.length===1&&!forms.length){lane=z;opener=picks[0];break;}
 }
 if(!lane)return null;
 const columnKey=ref(lane);
 if(!safePath(columnKey)||(arg.column&&arg.column!==columnKey))return null;
 base.columnKey=columnKey;base.heading=heading;
 const cards=all(lane,'article').filter(e=>shown(e)&&!e.closest('form,[role=alert],[role=status],[aria-live]:not([aria-live=off])'));
 const tree=document.createTreeWalker(b,NodeFilter.SHOW_TEXT);
 let n, titleText=null, found=0, scanned=0;
 while(n=tree.nextNode()){
   if(++scanned>3500)return null;
   if(norm(n.nodeValue)!==arg.probe||!shown(n.parentElement)||n.parentElement.closest('button,input,textarea,select,form,[role=alert],[role=status],[aria-live]:not([aria-live=off])'))continue;
   if(++found>1)return null;
   titleText=n;
 }
 if(arg.phase==='offer')return found===0?{...base,open:out(opener)}:null;
 if(arg.phase==='empty'){
   if(cards.length||found)return null;
   return {...base,open:out(opener),state:{count:0,stamp}};
 }
 if(arg.phase==='result'){
   if(cards.length!==found)return null;
   if(!found)return {...base,state:{count:0,stamp}};
   const card=cards[0], e=titleText?.parentElement;
   if(!e||!card.contains(e)||!e.matches(head+',strong,p,span')||e.closest('a[href],button,[role=button],[contenteditable]:not([contenteditable=false])'))return null;
   const range=document.createRange(),off=titleText.nodeValue.indexOf(arg.probe);
   if(off<0)return null;
   range.setStart(titleText,off);range.setEnd(titleText,off+arg.probe.length);
   const rects=range.getClientRects(),box=card.getBoundingClientRect();
   if(rects.length!==1)return null;
   const q=rects[0];
   if(!bounds(q)||q.width<25||q.height<9||q.left<box.left||q.right>box.right||q.top<box.top||q.bottom>box.bottom||
      ![.18,.5,.82].every(t=>e.contains(document.elementFromPoint(q.left+q.width*t,q.top+q.height*.5))))return null;
   return {...base,state:{count:1,stamp,roi:xy(q),box:xy(box)}};
 }
 if(!form||form.closest('dialog,[role=dialog],[aria-modal=true]')||cards.length||found||
    ['action','target','method','enctype','novalidate','onsubmit'].some(x=>form.hasAttribute(x)))return null;
 const fields=[...form.elements], required=fields.filter(e=>e.required);
 if(fields.length<3||fields.length>18||required.length!==1||fields.some(e=>e.form!==form||!form.contains(e)||
    !shown(e)||e.disabled||!noOverrides(e)||risky.test(read(e))||actionRisk.test(read(e))||
    !['BUTTON','INPUT','SELECT','TEXTAREA'].includes(e.tagName)))return null;
 const title=required[0];
 if(!text(title,fieldExp)||title.value&&title.value!==arg.probe)return null;
 const submits=fields.filter(e=>e.type==='submit'), save=one(submits.filter(e=>button(e,'submit')&&terminal.test(read(e))));
 const cancel=one(fields.filter(e=>button(e,'button')&&/^cancel$/i.test(read(e))));
 if(submits.length!==1||!save||!cancel||fields.some(e=>e!==title&&e!==save&&e!==cancel&&
   (e.tagName==='INPUT'?e.type!=='date'||!!e.value:e.tagName==='TEXTAREA'?!!e.value:e.tagName==='SELECT'?
     e.multiple||e.options.length>12||[...e.options].some(o=>risky.test(read(o))||actionRisk.test(read(o))):e.type!=='button')))return null;
 return {...base,title:out(title),submit:out(save),cancel:out(cancel),ready:title.value===arg.probe&&title.validity.valid&&form.matches(':valid')};
}'''


def _facts(page, phase, row=None):
    row=row or {}
    return page.evaluate(FACTS,dict(title=WORKSPACE,probe=PROBE,phase=phase,
                                  key=row.get("nestedArticleKey"),column=row.get("nestedArticleColumn")))


def candidates(page):
    facts=_facts(page,"offer")
    if not isinstance(facts,dict):
        return []
    path=facts["key"]
    if not _KEY.fullmatch(path) or not _KEY.fullmatch(facts["columnKey"]):
        return []
    return [dict(i=INDEX,id="nested-article:"+path,tag=TAG,type=TAG,label="Create record in a new local workspace",
                 hint="",box=facts["entrySubmit"]["box"],nestedArticleKey=path,nestedArticleColumn=facts["columnKey"])]


def allowed(row, value, spec=None):
    return (value==PROBE and row.get("i")==INDEX and row.get("tag")==row.get("type")==TAG and
            all(isinstance(row.get(k),str) and _KEY.fullmatch(row[k]) and (spec is None or spec.get(k)==row[k])
                for k in ("nestedArticleKey","nestedArticleColumn")))


def _loc(page, val):
    path=val.get("path") if isinstance(val,dict) else None
    if not isinstance(path,str) or not _KEY.fullmatch(path):
        raise Rejected("native_workspace_original_control_unbound")
    xpath="./"+"/".join("*["+str(int(v)+1)+"]" for v in path.split("/"))
    loc=page.locator("body").locator("xpath="+xpath)
    handle=loc.element_handle(timeout=950)
    if not handle or not handle.evaluate(r"""(e,a)=>{
       const b=e.getBoundingClientRect(),p=document.elementFromPoint(b.x+b.width/2,b.y+b.height/2);
       return e.isConnected&&e.tagName===a.tag&&e.type===a.type&&Boolean(e.form)===a.owned&&
         !e.disabled&&!e.readOnly&&!e.closest('[hidden],[inert],[aria-hidden=true]')&&
         !['formaction','formtarget','formmethod','formenctype','formnovalidate','command','commandfor','popovertarget','onclick'].some(x=>e.hasAttribute(x))&&
         !!p&&e.contains(p)&&[b.x,b.y,b.width,b.height].every((v,i)=>Math.abs(v-a.box[i])<.6)&&
         String(e.getAttribute('aria-label')||e.labels?.[0]?.innerText||e.placeholder||e.innerText||'').trim().replace(/\s+/g,' ')===a.label;
    }""",val):
        raise Rejected("native_workspace_original_control_changed")
    # Use the actual revalidated handle; a detached control does not retarget.
    return handle


def perform(page, row, value, *, negative, guard, checkpoint=None):
    if not allowed(row,value):
        raise Rejected("native_workspace_route_not_bound")
    setup=[]; origin=page.url
    def need(phase):
        guard()
        x=_facts(page,phase,row)
        if not isinstance(x,dict) or page.url!=origin:
            raise Rejected("native_workspace_"+phase+"_not_verified")
        if stage_stamp and x["stamp"]!=stage_stamp:
            raise Rejected("native_workspace_original_document_changed")
        return x
    def native(fact,action,probe="",label=""):
        loc=_loc(page,fact)
        now=time.monotonic()
        if action=="fill":loc.fill(probe,timeout=1150)
        elif action=="click":loc.click(timeout=1150)
        else:raise Rejected("native_workspace_unapproved_action")
        setup.append(dict(op=action,label=label,probe=probe,at=now,box=fact["box"]))
        page.wait_for_timeout(115)
    stage_stamp=None
    initial=need("offer"); stage_stamp=initial["stamp"]
    native(initial["entryField"],"fill",WORKSPACE,"Name a local workspace")
    live=need("offer")
    native(live["entrySubmit"],"click",label="Create the named workspace")
    empty=need("empty")
    if empty["heading"]!=initial["heading"]:
        raise Rejected("native_workspace_original_lane_changed")
    empty_picture=checkpoint() if checkpoint else None
    native(empty["open"],"click",label="Open the incoming lane's new record form")
    edit=need("editor")
    native(edit["title"],"fill",PROBE,"Enter the local record title")
    edit=need("editor")
    if not edit["ready"] or edit["submit"]["box"]==edit["cancel"]["box"]:
        raise Rejected("native_workspace_original_commit_not_ready")
    at=time.monotonic()
    if negative:
        _loc(page,edit["submit"]).hover(timeout=1150)
        page.wait_for_timeout(225)
        if not need("editor")["ready"]:
            raise Rejected("native_workspace_counterfactual_editor_changed")
        _loc(page,edit["cancel"]).click(timeout=1150)
    else:
        _loc(page,edit["submit"]).click(timeout=1150)
    return dict(protocol=PROTOCOL,key=row["nestedArticleKey"],columnKey=row["nestedArticleColumn"],
                workspaceTitle=WORKSPACE,heading=empty["heading"],negative=bool(negative),before=empty["state"],
                controlBoxes=[edit["submit"]["box"]],at=at,box=edit["submit"]["box"],setup=setup,emptyFrame=empty_picture)


def state(page,row,receipt,*,reopened=False):
    got=_facts(page,"result",row)
    if not got or got["heading"]!=receipt["heading"] or got["columnKey"]!=receipt["columnKey"] or \
       (got["stamp"]==receipt["before"]["stamp"]) is reopened:
        raise Rejected("native_workspace_result_owner_or_document_changed")
    return got["state"]


def proof_output(receipt, early, settled, retained, frames):
    if len(frames)<3 or not receipt.get("emptyFrame"):
        raise Rejected("native_workspace_result_frames_missing")
    return dict(nestedArticle=dict({k:v for k,v in receipt.items() if k not in ("emptyFrame","at","box","setup")},
                                   early=early,settled=settled,retained=retained),
                surfaceFrames=[receipt["emptyFrame"],frames[-2],frames[-1]])
