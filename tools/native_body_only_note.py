"""One body-only local note, verified against independent original cards."""
from __future__ import annotations

from hashlib import sha256
import json
import math
from time import monotonic

from tools.native_note_collection import _guarded
from tools.numeric_panel_transport import Rejected,_locator
from tools.paired_csv_inputs import ORIGIN

OP="local_body_only_note"
PROBE="note:body-only"
KIND="native-body-only-note"
SLOT=74505
TEXT="The quiet cedar bridge needs a second check before dusk."


OBSERVE=r"""({sample})=>{
 const d=document,b=d.body;
 if(!b||window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const clean=x=>String(x||'').replace(/\s+/g,' ').trim();
 const normal=x=>clean(x).replace(/(?:\s*(?:\.{2,3}|…|:))$/,'').toLowerCase();
 const invalid='nav,aside,header,footer,dialog,[role=dialog],[role=status],[role=alert],[aria-live],[role=toolbar],[hidden],[inert],[aria-hidden=true],a[href],[contenteditable=true]';
 const unsafe=/\b(?:login|sign in|oauth|account|password|payment|billing|share|send|sync|publish|upload|download|remote|cloud|credentials?)\b/i;
 const hnotes=/^(?:[A-Za-z][A-Za-z0-9 -]{0,22} )?(?:notes|notepad|memo board)$/i;
 const plainnotes=/^(?:note(?: (?:body|text|content))?|(?:write|add|insert|enter|type)(?: (?:your|a|the|new))? note(?: (?:body|text|content))?)$/i;
 const actionName=/^(?:submit|add note|save note|create note)$/i;
 const ownBtn=e=>clean(e.innerText||e.textContent);
 const bounds=(e,hit=false)=>{
   if(!e||e.closest(invalid))return null;
   const r=e.getBoundingClientRect();
   if(r.left<0||r.top<0||r.right>1600.1||r.bottom>1000.1||r.width<4||r.height<4)return null;
   for(let p=e;p&&p!==d.documentElement;p=p.parentElement){
     const css=getComputedStyle(p);
     if(css.visibility!=='visible'||css.display==='none'||Number(css.opacity)<.7||css.contentVisibility==='hidden')return null;
     if(p!==e&&/(hidden|clip|auto|scroll)/.test(css.overflowX+' '+css.overflowY)){
       const q=p.getBoundingClientRect(),x=q.left+p.clientLeft,y=q.top+p.clientTop;
       if(r.left<x-1||r.top<y-1||r.right>x+p.clientWidth+1||r.bottom>y+p.clientHeight+1)return null;
     }
   }
   if(hit&&!e.contains(d.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))return null;
   return [r.x,r.y,r.width,r.height];
 };
 const key=e=>{
   if(!e||e===b)return null;
   if(/^[A-Za-z][\w.:-]{0,63}$/.test(e.id||'')&&d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return 'id:'+e.id;
   const p=[];for(let n=e;n&&n!==b&&n.parentElement&&p.length<9;n=n.parentElement){
     const i=[...n.parentElement.children].indexOf(n);
     if(i<0||i>999)return null;
     p.unshift(i);if(n.parentElement===b)return 'dom:'+p.join('/');
   }return null;
 };
 const forbidProps=e=>['form','formaction','formtarget','formmethod','formnovalidate','target','href','commandfor','popovertarget',
    'download','data-url','autocorrect'].some(k=>e.hasAttribute(k));
 const source=(e)=>{
   const refs=clean(e.getAttribute('aria-labelledby'));
   const referenced=refs?refs.split(' ').map(n=>d.getElementById(n)):[];
   if(referenced.some(l=>!bounds(l)))return '';
   const labels=[normal(e.getAttribute('aria-label')),normal(referenced.map(l=>l.innerText).join(' ')),
    ...[...e.labels].filter(l=>bounds(l)).map(l=>normal(l.innerText))].filter(Boolean);
   if(new Set(labels).size>1)return '';
   const ph=normal(e.placeholder);
   if(ph&&unsafe.test(ph)||labels.length&&ph&&!plainnotes.test(ph)&&/title|search|email|password|message/i.test(ph))return '';
   return labels[0]||ph;
 };
 const heads=[...d.querySelectorAll('h1,h2,h3,h4')].filter(e=>bounds(e)&&hnotes.test(clean(e.innerText))&&!unsafe.test(e.innerText));
 const editors=[...d.querySelectorAll('textarea')].filter(e=>bounds(e,true)&&plainnotes.test(source(e))&&
     !e.disabled&&!e.readOnly&&!forbidProps(e)&&!unsafe.test([e.name,e.id,e.title].join(' ')));
 if(heads.length!==1||editors.length!==1)return null;
 const [heading]=heads,[editor]=editors;
 let scope=editor.parentElement;
 for(let i=0;scope&&scope!==b&&!scope.contains(heading)&&i<5;i++)scope=scope.parentElement;
 if(!scope||scope===b||!scope.contains(heading)||!key(scope)||!key(editor)||
   heading.closest(invalid)||scope.querySelector('iframe,embed,object,input[type=file],input[type=password],input[type=email]'))return null;
 // Search/secondary title controls are not part of the supported one-text workspace.
 if([...scope.querySelectorAll('textarea,input,[contenteditable=true]')].filter(e=>bounds(e,true)).length!==1)return null;
 const form=editor.form;
 if(form&&(!scope.contains(form)||['action','target','method','enctype'].some(k=>form.hasAttribute(k))))return null;
 const row=editor.parentElement;
 const allowedButtons=[...scope.querySelectorAll('button')].filter(e=>actionName.test(ownBtn(e))||
                                                        actionName.test(clean(e.getAttribute('aria-label'))));
 if(allowedButtons.length>1)return null;
 let save=null;
 if(allowedButtons.length===1){
   const [e]=allowedButtons,l=ownBtn(e),aria=clean(e.getAttribute('aria-label'));
   if((e.parentElement!==row&&!form)||e.form!==form||!key(e)||forbidProps(e)||
      !actionName.test(l)||aria&&aria.toLowerCase()!==l.toLowerCase()||
      ['nav','aside','header','footer'].some(tag=>e.closest(tag))||e.closest('[role=toolbar],[role=menu],a[href],dialog,[role=dialog]')||
      e.type==='reset'||e.hasAttribute('aria-haspopup')||unsafe.test(e.title))return null;
   const box=bounds(e,true);
   const ready=Boolean(box&&!e.disabled&&e.getAttribute('aria-disabled')!=='true');
   save={button:key(e),box,ready,label:l};
   if(ready){
     const a=bounds(editor,true);
     if(box[1]+2<a[1]+a[3]||Math.min(a[0]+a[2],box[0]+box[2])-Math.max(a[0],box[0])<32)return null;
   }
 }
 // Two admitted native result shapes: an explicit saved-notes list with simple
 // list/article children, or a workspace's own peer cards with note text and
 // a visible date separate from it. Never read a hidden field as a note.
 const lists=[...scope.querySelectorAll('ul,ol,section,[role=list]')].filter(e=>e!==scope&&bounds(e)&&
      /^(?:saved notes|my notes|your notes|notes)$/i.test(clean(e.getAttribute('aria-label')))&&!e.contains(editor));
 if(lists.length>1)return null;
 const owner=lists[0]||scope;
 const rows=[];let invalidCard=false;
 for(const e of owner.children){
   if(!bounds(e)||e===editor||e.contains(editor)||e.contains(heading)||e===heading||e.matches('button')||e.querySelector('textarea,input,[contenteditable=true]'))continue;
   let textNode=null,body='';
   if(owner!==scope){
     if(!e.matches('li,article,[role=listitem]'))continue;
     const p=[...e.children].filter(n=>n.matches('p')&&bounds(n)&&!n.querySelector('button,input,textarea,a[href]'));
     if(p.length===1&&p[0].childElementCount===0)body=clean(p[0].innerText);
     else if(!e.childElementCount)body=clean(e.innerText);
     if(body)textNode=p.length===1?p[0]:e;
     else {invalidCard=true;break;}
   }else{
     if(!e.matches('article,div')||e.children.length!==1)continue;
     const dates=[...e.querySelectorAll('time,i')].filter(x=>bounds(x)&&/\d/.test(x.innerText));
     if(dates.length!==1||!e.firstElementChild.contains(dates[0]))continue;
     const fragments=[...e.childNodes].filter(n=>n.nodeType===3&&clean(n.nodeValue));
     if(fragments.length!==1)continue;
     textNode=fragments[0];body=clean(textNode.nodeValue);
   }
   if(!textNode||!body||body.length>800||!key(e)||e.querySelector('a[href],dialog,[role=alert]')){invalidCard=true;break;}
   const r=d.createRange();
   if(textNode.nodeType===3){
     const raw=textNode.nodeValue;
     const lead=raw.length-raw.trimStart().length;
     r.setStart(textNode,lead);r.setEnd(textNode,raw.trimEnd().length);
   }else r.selectNodeContents(textNode);
   const box=r.getBoundingClientRect();
   if(box.width<4||box.height<4||box.x<0||box.y<0||box.right>1600.1||box.bottom>1000.1||
      !e.contains(d.elementFromPoint(box.x+box.width/2,box.y+box.height/2))){invalidCard=true;break;}
   rows.push({body,id:key(e),cardBox:bounds(e),glyph:[box.x,box.y,box.width,box.height]});
 }
 if(invalidCard||rows.length>48||new Set(rows.map(x=>x.body)).size!==rows.length)return null;
 const empty=owner!==scope&&[...owner.children].some(n=>bounds(n)&&/^no (?:saved )?notes(?: yet| found)?[.!]?$/i.test(clean(n.innerText)));
 if(!rows.length&&!empty)return null;
 const matches=rows.filter(r=>r.body===sample);
 const old=rows.filter(r=>r.body!==sample).map(r=>r.body);
 const m=matches[0];
 return {stamp:performance.timeOrigin,scope:key(scope),heading:key(heading),editor:key(editor),owner:key(owner),
     editorBox:bounds(editor,true),draft:editor.value===sample?'sample':editor.value===''?'blank':'other',
     save,old:old.sort(),note:m?{id:m.id,cardBox:m.cardBox,bodyBox:m.glyph}:null};
}"""


def inspect(page):
    if not ORIGIN.fullmatch(page.url):return None
    result=page.evaluate(OBSERVE,{"sample":TEXT})
    if not isinstance(result,dict):return None
    old=result.get("old")
    if (not isinstance(old,list) or len(old)>48 or
        not all(isinstance(s,str) and 0<len(s)<=800 and s!=TEXT for s in old)):
        return None
    # These are existing visible UI cards, not a read of website storage.
    # Retain only host-verified content digests, never their original text.
    result["old"]=sorted(sha256(s.encode()).hexdigest() for s in old)
    return result


def _identity(n):
    return [n[x] for x in ("scope","heading","editor","owner")]


def candidate_rows(page):
    n=inspect(page)
    if not n or n["note"] or n["draft"]!="blank" or not all(_identity(n)):return []
    s=n["save"]
    return [dict(i=SLOT,id=n["editor"],tag=KIND,type=KIND,label="Save note text",hint="",form=False,
                 bodyNoteScope=n["scope"],bodyNoteOwner=n["owner"],bodyNoteButton=s["button"] if s else None,
                 box=n["editorBox"],url=page.url)]


def perform_one(page,row,*,control,checkpoint=None):
    from playwright.sync_api import Error
    initial=inspect(page)
    candidates=candidate_rows(page)
    if (not initial or len(candidates)!=1 or type(control) is not bool or not isinstance(row,dict) or
        any(row.get(k)!=candidates[0][k] for k in ("i","id","tag","type","bodyNoteScope","bodyNoteOwner","bodyNoteButton","url"))):
        raise Rejected("body_note_not_bound")
    original=_identity(initial)
    def current(*,draft,found):
        v=inspect(page)
        if (not v or v["stamp"]!=initial["stamp"] or _identity(v)!=original or v["old"]!=initial["old"] or
            v["draft"]!=draft or bool(v["note"])!=found):
            raise Rejected("body_note_wrong_state_or_old_cards_changed")
        return v
    def native():
        before=current(draft="blank",found=False)
        at=monotonic();_locator(page,before["editor"]).fill(TEXT,timeout=1450)
        filled=current(draft="sample",found=False)
        setup=[dict(phase="body",op="fill",at=at,box=before["editorBox"],label="Enter note text",probe=TEXT)]
        if checkpoint:checkpoint()
        page.wait_for_timeout(180)
        filled=current(draft="sample",found=False)
        a=filled["save"]
        if not a or not a["ready"] or not a["box"] or (row["bodyNoteButton"] is not None and row["bodyNoteButton"]!=a["button"]):
            raise Rejected("body_note_real_submit_not_available")
        control_button=_locator(page,a["button"])
        at=monotonic()
        (control_button.hover if control else control_button.click)(timeout=1450)
        page.wait_for_timeout(250)
        v=current(draft="sample" if control else "blank",found=not control)
        return dict(probe=PROBE,control=control,url=page.url,original=original,stamp=initial["stamp"],
                    old=initial["old"],sample=v["note"],setup=setup,at=at,box=a["box"],button=a["button"],
                    steps=setup+[dict(phase="save",op="hover" if control else "click",at=at,box=a["box"],
                                      label=a["label"],probe="")])
    try:return _guarded(page,native)
    except Error as e:raise Rejected("body_note_native_action_failed") from e


def _checked_reopen(page,reopen):
    """Only original navigation and local resources; require passive style attempts denied."""
    from collections import Counter
    from urllib.parse import urlsplit
    url=page.url
    route=[];nav=[];passive=Counter();denied=Counter()
    def external_style(r):
        if r.resource_type!="stylesheet" or r.method!="GET" or r.is_navigation_request():return False
        try:
            u=urlsplit(r.url)
            return (u.scheme=="https" and u.netloc!="preview.invalid" and bool(u.hostname) and
                    u.username is None and u.password is None and u.port in (None,443))
        except ValueError:
            return False
    def requested(r):
        if r.resource_type=="document" and r.url==url and r.method=="GET" and r.is_navigation_request():
            route.append("original")
        elif external_style(r):
            passive[r.url]+=1
        elif (not r.url.startswith("https://preview.invalid/") or r.method!="GET" or
              r.resource_type not in ("script","stylesheet","image","font","other")):
            route.append("blocked")
    def failed(r):
        if external_style(r) and r.failure=="csp":denied[r.url]+=1
    def response(r):
        if external_style(r.request):route.append("blocked")
    def navigated(f):nav.append(f.url if f==page.main_frame else "frame")
    def dialog(d):route.append("blocked");d.dismiss()
    def popup(p):route.append("blocked");p.close()
    def download(d):route.append("blocked");d.cancel()
    events=(("request",requested),("requestfailed",failed),("response",response),("framenavigated",navigated),
            ("dialog",dialog),("popup",popup),("download",download))
    for event,handler in events:page.on(event,handler)
    try:
        reopen()
        w=inspect(page)
        if page.url!=url or route!=["original"] or nav!=[url] or sum(passive.values())>4 or passive!=denied:
            raise Rejected("body_note_reopen_routing_disagreed")
        return w
    finally:
        for event,handler in events:page.remove_listener(event,handler)


def retained(page,receipt):
    """Once the caller has recorded the action, authorize its existing same-entry reopen."""
    from playwright.sync_api import Error
    reopen=getattr(page,"_studio_check_retained_state",None)
    if not isinstance(receipt,dict) or not callable(reopen) or page.url!=receipt.get("url"):
        return None
    v=inspect(page)
    control=receipt.get("control")
    if (not v or type(control) is not bool or v["stamp"]!=receipt.get("stamp") or _identity(v)!=receipt.get("original") or
        v["old"]!=receipt.get("old") or v["draft"]!=("sample" if control else "blank") or bool(v["note"]) is control):
        return None
    try:w=_checked_reopen(page,reopen)
    except (Error,Rejected):return None
    if (not w or w["stamp"]==receipt["stamp"] or _identity(w)!=receipt["original"] or w["old"]!=receipt["old"] or
        w["draft"]!="blank" or bool(w["note"]) is control):
        return None
    return dict(stamp=w["stamp"],previous=receipt["stamp"],sameEntry=True,url=receipt["url"],original=receipt["original"],
                old=w["old"],sample=w["note"])


def stable_after_reopen(page,result):
    if not isinstance(result,dict) or page.url!=result.get("url"):return False
    n=inspect(page)
    return bool(n and n["stamp"]==result["stamp"] and n["draft"]=="blank" and
                _identity(n)==result["original"] and n["old"]==result["old"] and
                n["note"]==result["sample"])


def shows(run,index,proof):
    a,b=run.get("bodyNoteReceipt"),run.get("bodyNoteRetained")
    if not isinstance(a,dict) or not isinstance(b,dict):return False
    return (index!=0 and proof.get("kind")==KIND and proof.get("key")==b["original"][0] and
            a.get("control") is False and b.get("sameEntry") is True and a.get("stamp")==b.get("previous") and
            b.get("stamp")!=b.get("previous") and b.get("sample") is not None)


def verify(negative,first,replay,plan):
    from tools.native_note_collection import _box,_patch,_roi
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    spec=plan[0];row=spec.get("row")
    if spec.get("op")!=OP or spec.get("value")!=PROBE or not isinstance(row,dict) or row.get("i")!=SLOT or row.get("tag")!=KIND:return None,0
    positive=[];epochs=set();prior=None;binding=None
    try:
        for i,r in enumerate((negative,first,replay)):
            a,b=r["bodyNoteReceipt"],r["bodyNoteRetained"]
            if (a["control"] is not (i==0) or a["probe"]!=PROBE or a["url"]!=row["url"] or
               a["original"][0]!=row["bodyNoteScope"] or a["original"][3]!=row["bodyNoteOwner"] or
               a["original"][2]!=row["id"] or a["original"]!=b["original"] or
               a["stamp"]!=b["previous"] or b["sameEntry"] is not True or
               a["old"]!=b["old"] or [s["probe"] for s in a["setup"]]!=[TEXT] or
               not 0<a["setup"][0]["at"]<a["at"] or
               row.get("bodyNoteButton") is not None and a["button"]!=row["bodyNoteButton"]):return None,0
            if prior is None:prior=a["old"]
            observed=[a["original"],a["button"]]
            if binding is None:binding=observed
            if prior!=a["old"] or binding!=observed:return None,0
            for stamp in (a["stamp"],b["stamp"]):
                if type(stamp) not in (int,float) or not math.isfinite(stamp) or stamp<=0 or stamp in epochs:return None,0
                epochs.add(stamp)
            if not i and (a["sample"] or b["sample"]):return None,0
            if i:
                if not all(_box(v["sample"]["bodyBox"]) for v in (a,b)):return None,0
                positive.append((a,b))
        native=positive[0][0]["sample"]["bodyBox"]
        if any(abs(x-y)>4 for x,y in zip(native,positive[1][0]["sample"]["bodyBox"])):return None,0
        primary=[dict(frames=r.get("bodyNoteSaveFrames") or r["frames"]) for r in (negative,first,replay)]
        decoded=_patch(native,primary[0],primary[1:])
        if not decoded:return None,0
        reopening=positive[0][1]["sample"]["bodyBox"]
        if any(abs(x-y)>4 for x,y in zip(reopening,positive[1][1]["sample"]["bodyBox"])):return None,0
        reopened_frames=[dict(frames=r["bodyNoteRetainedFrames"]) for r in (negative,first,replay)]
        decoded_reopen=_patch(reopening,reopened_frames[0],reopened_frames[1:])
        if not decoded_reopen:return None,0
    except (ImportError,OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):return None,0
    roi=_roi(native)
    def sig(*parts):return sha256(json.dumps(parts,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
    surface=dict(kind=KIND,scope="body-only-local-note-reopened",key=row["bodyNoteScope"],
                 value=TEXT,beforeSig=sig(prior),afterSig=sig(prior,TEXT),resultROI=_roi(reopening),
                 independentReplays=2,separateReopenWitnesses=2,negativeNoCommit=True,
                 persistedAfterIndependentReopens=True,preservedOtherItems=True,literalText=True,
                 witnesses=[dict(role="saved-native-note-body",roi=roi,pixels=decoded),
                           dict(role="reopened-native-note-body",roi=_roi(reopening),pixels=decoded_reopen)])
    pixels=min(decoded,decoded_reopen)
    reopened_roi=_roi(reopening)
    return dict(matched=[TEXT],visibleResult=TEXT,region=reopened_roi,resultROI=reopened_roi,pixels=pixels,
                resultIsLiteralText=True,surface=surface),pixels
