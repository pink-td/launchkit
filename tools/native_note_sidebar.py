"""Independent native create/reopen/select proof for local note sidebars."""
from hashlib import sha256
import io
import json
import math
from time import monotonic

from tools.native_note_collection import _guarded
from tools.numeric_panel_transport import _locator, Rejected
from tools.paired_csv_inputs import ORIGIN

OP="local_note_sidebar_create"
READBACK="local_note_sidebar_readback"
PROBE="note:sidebar-create"
KIND="native-note-sidebar"
SLOT=74504
TITLE="Field route journal"
BODY="Walk the quiet cedar route after lunch and confirm the final bridge before dusk."

JS=r"""({title,body})=>{
 const d=document,b=d.body;
 if(!b||window!==top||location.origin!=='https://preview.invalid'||location.search||location.hash||
    innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const safe='nav,footer,form,dialog,[role=dialog],[role=alert],[role=status],[aria-live],[hidden],[inert],[aria-hidden=true],a[href],[contenteditable=true]';
 const norm=s=>String(s||'').trim().replace(/\s+/g,' ');
 const lower=s=>norm(s).toLowerCase().replace(/(?:\.{3}|…|:)$/,'').trim();
 const action=s=>norm(s).replace(/^(?:💾|✏️?|➕|\+)\s*/u,'');
 function key(e){
   if(!e||e===b)return null;
   if(/^[A-Za-z][\w.:-]{0,63}$/.test(e.id||'')&&d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return 'id:'+e.id;
   const a=[];for(let n=e;n&&n!==b&&n.parentElement&&a.length<9;n=n.parentElement){
     const k=[...n.parentElement.children].indexOf(n);if(k<0||k>999)return null;
     a.unshift(k);if(n.parentElement===b)return 'dom:'+a.join('/');
   }return null;
 }
 function box(e,hit=false){
   if(!e||e.closest(safe))return null;
   const r=e.getBoundingClientRect();
   if(r.width<8||r.height<8||r.left<0||r.top<0||r.right>1600.1||r.bottom>1000.1)return null;
   for(let p=e;p&&p!==d.documentElement;p=p.parentElement){
     const s=getComputedStyle(p);
     if(s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.7||s.contentVisibility==='hidden')return null;
     if(p!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+' '+s.overflowY)){
       const q=p.getBoundingClientRect(),x=q.left+p.clientLeft,y=q.top+p.clientTop;
       if(r.left<x-1||r.top<y-1||r.right>x+p.clientWidth+1||r.bottom>y+p.clientHeight+1)return null;
     }
   }
   if(hit&&!e.contains(d.elementFromPoint(r.x+r.width/2,r.y+r.height/2)))return null;
   return [r.x,r.y,r.width,r.height];
 }
 const glyph=e=>{if(!box(e))return null;const r=d.createRange();r.selectNodeContents(e);const q=r.getBoundingClientRect();return [q.x,q.y,q.width,q.height];};
 const risky=/\b(?:share|send|sync|publish|export|download|login|password|remote|upload|cloud|account|billing)\b/i;
 const unsafe=e=>e.form||e.disabled||e.readOnly||
    ['form','formaction','formmethod','formtarget','href','target','download','command','commandfor','popovertarget','data-url'].some(k=>e.hasAttribute(k));
 const explicit=e=>{
   const aria=lower(e.getAttribute('aria-label'));
   const ref=norm(e.getAttribute('aria-labelledby'));
   const rs=ref?ref.split(' ').map(id=>d.getElementById(id)):[];
   if(rs.some(n=>!box(n)))return null;
   const source=[aria,lower(rs.map(n=>n.innerText).join(' ')),...[...e.labels||[]]
      .filter(x=>box(x)).map(x=>lower(x.innerText))].filter(Boolean);
   if(new Set(source).size>1)return null;
   const placeholder=lower(e.placeholder);
   if(source.length&&placeholder&&risky.test(placeholder))return null;
   return source[0]||placeholder;
 };
 if([...d.querySelectorAll('input[type=password],input[type=email],input[type=file],iframe')].some(e=>box(e)))return null;
 const headings=[...d.querySelectorAll('h1,h2,h3,h4')].filter(e=>box(e)&&key(e));
 const editorHeads=headings.filter(e=>/^(?:New|Edit) Note$/i.test(action(e.innerText)));
 const sidebarHeads=headings.filter(e=>/^(?:My Notes|Your Notes|Notes)$/i.test(norm(e.innerText).replace(/^📝\s*/u,'')));
 if(editorHeads.length!==1||sidebarHeads.length!==1)return null;
 const [eh]=editorHeads,[sh]=sidebarHeads;
 let owner=eh.parentElement, editor=null;
 for(let i=0;owner&&owner!==b&&i<4;i++,owner=owner.parentElement){
   if(owner.contains(sh))break;
   const fields=[...owner.querySelectorAll('input,textarea,[contenteditable=true]')].filter(e=>box(e,true));
   const ts=fields.filter(e=>e.matches('input[type=text],input:not([type])')&&/^(?:note title|title)$/.test(explicit(e)||''));
   const bs=fields.filter(e=>e.matches('textarea')&&/^(?:write (?:your|a) note|note (?:content|body|text)|body|content)$/.test(explicit(e)||''));
   if(ts.length!==1||bs.length!==1||fields.length!==2)continue;
   const [t]=ts,[c]=bs,labels=[...owner.querySelectorAll('button')].filter(e=>box(e,true)&&!unsafe(e)&&key(e))
     .filter(e=>{
       const n=action(e.innerText),a=action(e.getAttribute('aria-label'));
       return (!a||!n||a.toLowerCase()===n.toLowerCase())&&!risky.test(e.title)&&
         /^(?:Save|Update) Note$/i.test(a||n);
     });
   if(labels.length!==1||unsafe(t)||unsafe(c)||!key(owner)||!key(t)||!key(c))return null;
   const [save]=labels;
   const edit=/^edit note$/i.test(action(eh.innerText));
   if(edit!==/^update note$/i.test(action(save.getAttribute('aria-label')||save.innerText)))return null;
   const tb=box(t,true),cb=box(c,true),sb=box(save,true);
   if(!tb||!cb||!sb||tb[1]+tb[3]>cb[1]+2||Math.min(tb[0]+tb[2],cb[0]+cb[2])-Math.max(tb[0],cb[0])<100)return null;
   let state='other';
   if(t.value===''&&c.value==='')state='blank';
   if(t.value===title&&c.value===body)state='expected';
   if(t.value===title&&c.value==='')state='title';
   editor={owner:key(owner),title:key(t),body:key(c),save:key(save),mode:edit?'edit':'new',state,boxes:[tb,cb,sb],
        titleGlyph:state==='expected'?inputGlyph(t,title,tb):null,bodyGlyph:state==='expected'?inputGlyph(c,body,cb):null};
   break;
 }
 function inputGlyph(e,v,q){
   if(e.scrollLeft||e.scrollTop||e.selectionDirection==='backward')return null;
   const s=getComputedStyle(e),font=parseFloat(s.fontSize);
   if(font<12||font>48||s.direction!=='ltr'||s.textAlign==='right'||s.textAlign==='center'||s.letterSpacing!=='normal'||
      s.textTransform!=='none'||parseFloat(s.textIndent)!==0)return null;
   const padX=parseFloat(s.paddingLeft)+parseFloat(s.borderLeftWidth);
   const padY=parseFloat(s.paddingTop)+parseFloat(s.borderTopWidth);
   const ctx=d.createElement('canvas').getContext('2d');ctx.font=s.font||font+'px '+s.fontFamily;
   const w=Math.ceil(ctx.measureText(v).width)+4;
   const h=Math.ceil(font*1.4);
   if(w+padX+4>q[2]||!Number.isFinite(w+padX+padY)||h+padY>q[3])return null;
   return [q[0]+padX,q[1]+(e instanceof HTMLInputElement?Math.max(padY,(q[3]-h)/2):padY),w,h];
 }
 if(!editor)return null;
 let shelf=sh.parentElement;
 for(let i=0;shelf&&shelf!==b&&i<4;i++,shelf=shelf.parentElement){
   if(shelf.contains(eh))return null;
   if(!key(shelf)||!box(shelf)||!(shelf.matches('aside,section,[role=complementary],[role=region]')||
      [...shelf.querySelectorAll('button')].some(e=>box(e,true)&&/^new note$/i.test(action(e.innerText)))))continue;
   const rows=[];
   for(const e of shelf.querySelectorAll('button,div,[role=button]')){
     if(!box(e,true)||!key(e)||e.closest('a,form')||unsafe(e)||e.children.length!==2)continue;
     const [strong,p]=e.children;
     if(!strong.matches('strong,h3,h4')||!p.matches('p,span')||strong.childElementCount||p.childElementCount||
        !box(strong)||!box(p)||(!e.matches('button,[role=button]')&&getComputedStyle(e).cursor!=='pointer')||
        e.hasAttribute('aria-label')||e.getAttribute('aria-haspopup')||e.querySelector('a,button,input,textarea'))continue;
     if([...e.childNodes].some(n=>n.nodeType===3&&norm(n.nodeValue)))continue;
     const name=norm(strong.innerText),summary=norm(p.innerText);
     if(!name||name.length>180||!summary||summary.length>800||risky.test(e.getAttribute('title')))return null;
     const match=name===title;
     const clipped=/^(.*?)(?:\.{3}|…)$/.exec(summary);
     const ours=match&&(summary===body||clipped&&clipped[1].length>=16&&clipped[1].length<=body.length-10&&
                      body.startsWith(clipped[1]));
     rows.push({id:key(e),list:key(e.parentElement),type:e.tagName+'|'+(e.getAttribute('role')||''),
          t:name,s:summary,kind:ours===true?'sample':match?'conflict':'other',box:box(e,true),
          titleBox:glyph(strong),summaryBox:glyph(p)});
   }
   if(rows.length>40||rows.some(r=>!r.list||r.kind==='conflict')||
      new Set(rows.map(r=>r.list)).size>1||new Set(rows.map(r=>r.type)).size>1||
      new Set(rows.map(r=>r.t)).size!==rows.length)return null;
   const sample=rows.filter(r=>r.kind==='sample');
   if(sample.length>1)return null;
   const hasEmpty=[...shelf.querySelectorAll('p')].some(p=>box(p)&&/^no (?:saved )?notes(?: (?:yet|found))?[.!]?$/i.test(norm(p.innerText)));
   if(!rows.length&&!hasEmpty)continue;
   return {editor,shelf:key(shelf),rows,stamp:performance.timeOrigin};
 }
 return null;
}"""


def inspect(page):
    if not ORIGIN.fullmatch(page.url):return None
    value=page.evaluate(JS,{"title":TITLE,"body":BODY})
    if not value:return None
    rows=value.pop("rows")
    value["sample"]=None
    keys=[]
    for r in rows:
        if r["kind"]=="sample":
            value["sample"]={k:v for k,v in r.items() if k not in ("t","s")}
        else:
            keys.append(sha256(json.dumps([r["t"],r["s"]],ensure_ascii=True).encode()).hexdigest())
    value["prior"]=sorted(keys)
    value["rowKind"]=rows[0]["type"] if rows else None
    value["list"]=rows[0]["list"] if rows else None
    return value


def _key(v):
    e=v["editor"]
    return [v["shelf"],e["owner"],e["title"],e["body"],e["save"]]


def candidate_rows(page):
    v=inspect(page)
    if not v or v["sample"] or v["editor"]["mode"]!="new" or v["editor"]["state"]!="blank":return []
    e=v["editor"]
    return [dict(i=SLOT,id=e["save"],tag=KIND,type=KIND,label="Save note",hint="",form=False,
                 noteSidebarKey=e["owner"],noteSidebarList=v["shelf"],box=e["boxes"][2],noteSidebarUrl=page.url)]


def perform_one(page,row,*,control,checkpoint=None):
    from playwright.sync_api import Error
    before=inspect(page)
    candidates=candidate_rows(page)
    if (not before or len(candidates)!=1 or type(control) is not bool or not isinstance(row,dict) or
        any(row.get(k)!=candidates[0][k] for k in ("i","id","tag","type","noteSidebarKey","noteSidebarList","noteSidebarUrl"))):
        raise Rejected("note_sidebar_editor_not_bound")
    fields=_key(before)
    def live(state,*,sample=False):
        v=inspect(page)
        if (not v or v["stamp"]!=before["stamp"] or _key(v)!=fields or v["prior"]!=before["prior"] or
            v["editor"]["mode"]!="new" or v["editor"]["state"]!=state or bool(v["sample"])!=sample or
            before["list"] and (v["list"]!=before["list"] or v["rowKind"]!=before["rowKind"])):
            raise Rejected("note_sidebar_wrong_editor_or_note_list_delta")
        return v
    def attempt():
        setup=[]
        for j,(kind,text,state) in enumerate((("title",TITLE,"title"),("body",BODY,"expected"))):
            now=live("blank" if j==0 else "title")
            box=now["editor"]["boxes"][j]
            at=monotonic(); _locator(page,now["editor"][kind]).fill(text,timeout=1300)
            live(state)
            setup.append(dict(phase=kind,op="fill",at=at,box=box,label="Enter note "+kind,probe=text))
            if checkpoint:checkpoint()
            # Keep the actual first edit on screen long enough for Chromium's
            # frame delivery before the next input. A still cannot substitute
            # for the missing live transition from a cold workstation.
            page.wait_for_timeout(230)
            live(state)
        page.wait_for_timeout(130)
        now=live("expected");button=_locator(page,now["editor"]["save"])
        at=monotonic(); (button.hover if control else button.click)(timeout=1300)
        page.wait_for_timeout(160)
        last=live("expected" if control else "blank",sample=not control)
        out=dict(probe=PROBE,control=control,fields=fields,stamp=before["stamp"],url=page.url,
                 prior=before["prior"],list=last["list"],rowKind=last["rowKind"],sample=last["sample"],
                 at=at,box=now["editor"]["boxes"][2],setup=setup)
        return dict(out,steps=setup+[dict(phase="save",op="hover" if control else "click",at=at,
                         box=out["box"],label="Save note",probe="")])
    try:return _guarded(page,attempt)
    except Error as e:raise Rejected("note_sidebar_native_save_failed") from e


def retained(page,receipt,*,checkpoint=None):
    """Caller installs the controlled reopen; call only after primary action frames are collected."""
    from playwright.sync_api import Error
    reopen=getattr(page,"_studio_check_retained_state",None)
    if not callable(reopen) or not isinstance(receipt,dict) or page.url!=receipt.get("url"):return None
    old=inspect(page)
    positive=receipt.get("control") is False
    if not old or old["stamp"]!=receipt.get("stamp") or old["prior"]!=receipt.get("prior") or _key(old)!=receipt.get("fields") or bool(old["sample"])!=positive:return None
    def current(*,editor_state="blank",edit=False,reopened=None):
        v=inspect(page)
        if (not v or _key(v)!=receipt["fields"] or v["prior"]!=receipt["prior"] or
           (v["stamp"]!=reopened if reopened is not None else v["stamp"]==receipt["stamp"]) or
           v["editor"]["mode"]!=("edit" if edit else "new") or v["editor"]["state"]!=editor_state or
           bool(v["sample"])!=positive or
           (receipt["list"] and (v["list"]!=receipt["list"] or v["rowKind"]!=receipt["rowKind"]))):
            raise Rejected("note_sidebar_reopen_not_retained")
        return v
    def open_original():
        reopen()
        return current()
    try:
        reopened=_guarded(page,open_original,expected_reload=True)
        if not positive:
            return dict(stamp=reopened["stamp"],previous=receipt["stamp"],selected=False,prior=reopened["prior"],sameEntry=True,
                        fields=receipt["fields"],url=receipt["url"])
        def readback():
            now=current(reopened=reopened["stamp"])
            row=now["sample"]
            target=_locator(page,row["id"])
            ht=monotonic();target.hover(timeout=1200)
            page.wait_for_timeout(120)
            after_hover=current(reopened=reopened["stamp"])
            if after_hover["sample"]!=row:raise Rejected("note_sidebar_hover_changed_item")
            if checkpoint:checkpoint()
            page.wait_for_timeout(230)
            if current(reopened=reopened["stamp"])["sample"]!=row:
                raise Rejected("note_sidebar_hover_changed_item")
            at=monotonic();target.click(timeout=1300)
            page.wait_for_timeout(160)
            finish=current(editor_state="expected",edit=True,reopened=reopened["stamp"])
            e=finish["editor"]
            if not e["titleGlyph"] or not e["bodyGlyph"]:raise Rejected("note_sidebar_full_body_not_visible")
            return dict(stamp=reopened["stamp"],previous=receipt["stamp"],selected=True,prior=finish["prior"],
                        sameEntry=True,hoverAt=ht,at=at,box=row["box"],titleBox=e["titleGlyph"],bodyBox=e["bodyGlyph"],
                        fields=receipt["fields"],url=receipt["url"])
        return _guarded(page,readback)
    except (Rejected,Error):
        return None




def stable_after_readback(page,result):
    if not isinstance(result,dict) or result.get("url")!=page.url:return False
    now=inspect(page)
    if not now or now["stamp"]!=result["stamp"] or _key(now)!=result["fields"] or now["prior"]!=result["prior"]:
        return False
    e=now["editor"]
    if result.get("selected") is True:
        return bool(now["sample"] and e["state"]=="expected" and e["mode"]=="edit" and
                    e["titleGlyph"]==result["titleBox"] and e["bodyGlyph"]==result["bodyBox"])
    return not now["sample"] and e["state"]=="blank" and e["mode"]=="new"


def shows(run,index,proof):
    a=run.get("noteSidebarReceipt")
    b=run.get("noteSidebarRetained")
    return (index!=0 and isinstance(a,dict) and isinstance(b,dict) and proof.get("kind")==KIND and
            proof.get("scope")=="native-note-sidebar-reopened" and b.get("sameEntry") is True and
            b.get("selected") is True and a.get("control") is False and b.get("previous")==a.get("stamp") and
            b.get("stamp")!=b.get("previous") and a.get("fields")==b.get("fields") and
            isinstance(a.get("fields"),list) and len(a["fields"])==5 and a["fields"][1]==proof.get("key") and
            _state_values(b,proof))


def _state_values(b,proof):
    from tools.native_note_collection import _box,_roi
    return (_box(b.get("titleBox")) and _box(b.get("bodyBox")) and
            _roi(b["bodyBox"])==proof.get("resultROI") and proof.get("value")==BODY and proof.get("title")==TITLE)


def verify(negative,first,replay,plan):
    """Require separate native screenshot witnesses for save and post-reopen selection."""
    from tools.native_note_collection import _box,_patch,_roi
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    spec=plan[0];row=spec.get("row")
    if (spec.get("op")!=OP or spec.get("value")!=PROBE or not isinstance(row,dict) or
         row.get("i")!=SLOT or row.get("tag")!=KIND):return None,0
    prior=None;stamps=set();positive=[]
    try:
        for i,r in enumerate((negative,first,replay)):
            a,b=r["noteSidebarReceipt"],r["noteSidebarRetained"]
            if (a["control"] is not (i==0) or a["probe"]!=PROBE or a["url"]!=row["noteSidebarUrl"] or
               a["fields"][:2]!=[row["noteSidebarList"],row["noteSidebarKey"]] or
               b["sameEntry"] is not True or b["previous"]!=a["stamp"] or
               b["selected"] is not bool(i) or a["prior"]!=b["prior"] or
               [v.get("probe") for v in a["setup"]]!=[TITLE,BODY]):return None,0
            if prior is None:prior=a["prior"]
            if a["prior"]!=prior:return None,0
            for s in (a["stamp"],b["stamp"]):
                if type(s) not in (int,float) or not math.isfinite(s) or s<=0 or s in stamps:return None,0
                stamps.add(s)
            if i:
                if not a["sample"] or not 0<a["at"]<b["hoverAt"]<b["at"]:return None,0
                positive.append((a,b))
            elif a["sample"] is not None:return None,0
        supplemental=[dict(frames=r["noteSidebarRetainedFrames"]) for r in (negative,first,replay)]
        saved_images=[dict(frames=r.get("noteSidebarSaveFrames") or r["frames"]) for r in (negative,first,replay)]
        out=[]
        for role,q,p,second_part in (
            ("saved-sidebar-title",positive[0][0]["sample"]["titleBox"],positive[1][0]["sample"]["titleBox"],False),
            ("reopened-title",positive[0][1]["titleBox"],positive[1][1]["titleBox"],True),
            ("reopened-full-body",positive[0][1]["bodyBox"],positive[1][1]["bodyBox"],True),
        ):
            if not _box(q) or not _box(p) or any(abs(x-y)>4 for x,y in zip(q,p)):return None,0
            tripod=supplemental if second_part else saved_images
            n=_patch(q,tripod[0],tripod[1:])
            if not n:return None,0
            out.append(dict(role=role,roi=_roi(q),pixels=n))
    except (ImportError,OSError,ValueError,TypeError,KeyError,IndexError,AttributeError):return None,0
    roi=out[-1]["roi"];n=min(r["pixels"] for r in out)
    sig=lambda parts:sha256(json.dumps(parts,ensure_ascii=True,separators=(",",":")).encode()).hexdigest()
    surface=dict(kind=KIND,scope="native-note-sidebar-reopened",key=row["noteSidebarKey"],title=TITLE,value=BODY,
                 beforeSig=sig(prior),afterSig=sig([prior,TITLE,BODY]),resultROI=roi,witnesses=out,
                 independentReplays=2,separateReopenWitnesses=2,negativeNoCommit=True,literalText=True,
                 preservedOtherItems=True,persistedAfterIndependentReopens=True,readbackRequired=True)
    return dict(matched=[BODY],visibleResult=BODY,region=roi,resultROI=roi,pixels=n,
                resultIsLiteralText=True,surface=surface),n
