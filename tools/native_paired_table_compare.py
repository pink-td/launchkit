"""Native, same-document two-file CSV comparison using only synthetic input."""
from __future__ import annotations

from hashlib import sha256
import io
import math
import re
import json
import time

from tools.numeric_panel_transport import Rejected, _locator
from tools import paired_csv_inputs as schema, paired_csv_result_view as grouped, paired_csv_numeric_result as numeric

OP = "paired_table_compare"
PROBE = "pair:compare"
NUMERIC_PROBE = "pair:compare-value"
PROBES = (PROBE,NUMERIC_PROBE)
INPUT_OP = "paired_csv_input"
KEY_OP = "paired_csv_key"
KIND = "native-paired-table-compare"
SCOPE = "native-two-input-visible-table-delta/v1"
SLOT = 74500
PAIR = (
    ("reference-study.csv", b"Record,Value\nLattice 31,Amber Quartz\nStable 72,Satin Paper\n"),
    ("comparison-study.csv", b"Record,Value\nLattice 31,Indigo Cedar\nStable 72,Satin Paper\n"),
)
NUMERIC_PAIR = (
    ("reference-study.csv", b"Record,Value\nLattice 31,18\nStable 72,12\n"),
    ("comparison-study.csv", b"Record,Value\nLattice 31,47\nStable 72,12\n"),
)
DIGESTS = tuple(sha256(raw).hexdigest() for _, raw in PAIR)
NUMERIC_DIGESTS = tuple(sha256(raw).hexdigest() for _, raw in NUMERIC_PAIR)
TOKENS = ("Amber Quartz", "Indigo Cedar")
RECORD = "Lattice 31"
SETUP = ("Reference CSV", "Comparison CSV")
ROLES = {"directional": ("original-value","status-removed","comparison-value","status-added"),
         "changed": ("original-value","comparison-value","status-changed"),
         "field-arrow": ("record-key","field-label","original-value","change-direction","comparison-value"),
         "numeric-delta": ("record-key","original-value","comparison-value","numeric-difference")}
VALUES = {"original-value": TOKENS[0], "comparison-value": TOKENS[1],
          "record-key": RECORD, "field-label": "Value"}
URL = re.compile(r"https://preview\.invalid/(?!/)[^?#\x00-\x20]{1,500}\Z")
KEY = re.compile(r"(?:id:[A-Za-z][A-Za-z0-9_.:-]{0,63}|dom:\d{1,3}(?:/\d{1,3}){0,8})\Z")
_VIEW = (1600, 1000)

_COMMON = r"""
 const d=document,b=d.body;
 if(!b||window!==top||location.origin!=="https://preview.invalid"||location.search||
    location.hash||innerWidth!==1600||innerHeight!==1000||visualViewport?.scale!==1)return null;
 const text=s=>String(s||"").replace(/\s+/g," ").trim();
 const blocked="form,nav,footer,a[href],dialog,[role=dialog],[role=alert],[role=status],[aria-live]:not([aria-live=off]),[inert],[hidden],[aria-hidden=true],template";
 const risk=/\b(?:share|publish|send|remote|cloud|server|sign[ -]?in|password|credential|api key|account|payment|billing)\b/i;
 function key(e){
   if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||"")&&
      d.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return "id:"+e.id;
   const p=[];
   for(let n=e;n&&n!==b&&p.length<9;n=n.parentElement){
     if(!n.parentElement)return null;
     const i=Array.prototype.indexOf.call(n.parentElement.children,n);
     if(i<0||i>999)return null;
     p.unshift(i);if(n.parentElement===b)return "dom:"+p.join("/");
   }
   return null;
 }
 function visible(e,checkHit=false){
   if(!e||e.closest(blocked))return null;
   const q=e.getBoundingClientRect();
   if(q.width<6||q.height<6||q.left<0||q.top<0||q.right>1600||q.bottom>1000)return null;
   for(let a=e;a&&a!==d.documentElement;a=a.parentElement){
     const s=getComputedStyle(a);
     if(s.display==="none"||s.visibility!=="visible"||Number(s.opacity)<.65||
       s.contentVisibility==="hidden")return null;
     if(a!==e&&/(hidden|clip|auto|scroll)/.test(s.overflowX+" "+s.overflowY)){
       const r=a.getBoundingClientRect(),x=r.x+a.clientLeft,y=r.y+a.clientTop;
       if(q.left<x-1||q.top<y-1||q.right>x+a.clientWidth+1||q.bottom>y+a.clientHeight+1)return null;
     }
   }
   if(checkHit&&!e.contains(d.elementFromPoint(q.x+q.width/2,q.y+q.height/2)))return null;
   return [q.x,q.y,q.width,q.height];
 }
 function controls(n){
   if(n.form||n.closest(blocked)||n.closest('[aria-disabled=true]'))return false;
   return !['form','formaction','formmethod','formtarget','formnovalidate','href','target','command','commandfor','popovertarget','download','data-url'].some(x=>n.hasAttribute(x));
 }
 function ownText(e){
   if(!e)return "";
   return text([...e.childNodes].filter(n=>n.nodeType===Node.TEXT_NODE).map(n=>n.nodeValue).join(" "));
 }
"""
_BIND = "("+r"""() => {"""+_COMMON+r"""
 const files=[...d.querySelectorAll('input[type=file]')];
 if(files.length!==2||[...d.querySelectorAll('input[type=password],input[type=email],input[autocomplete=one-time-code]')].some(e=>visible(e)))return null;
 const keys=[], fileNodes=[], boxes=[], sig=[];
 for(const e of files){
   if(!controls(e)||e.disabled||e.multiple||e.hasAttribute('webkitdirectory')||e.hasAttribute('capture'))return null;
   const a=text(e.accept).toLowerCase().split(',').map(s=>s.trim());
   if(!a.length||a.length>4||!a.every(x=>['.csv','text/csv','application/csv','text/comma-separated-values'].includes(x)))return null;
   const label=[...e.labels].filter(x=>visible(x,true));
   if(label.length>1)return null;
   const al=text(e.getAttribute('aria-label'));
   const name=ownText(label[0])||text(label[0]?.innerText)||al;
   const old=/^(?:(?:original\s*\/\s*reference|original|reference|baseline|before|old|source)(?:\s+(?:csv|file|csv file))?|(?:csv|file) 1)$/i.test(name);
   const latest=/^(?:(?:comparison|compare|updated|revised|after|new|target)(?:\s+(?:csv|file|csv file))?|(?:csv|file) 2)$/i.test(name);
   const n=old?0:latest?1:-1;
   if(n<0||keys[n]||risk.test(name)||al&&risk.test(al)||!key(e))return null;
   const box=visible(e,true)||visible(label[0],true);
   if(!box||!controls(label[0]||e))return null;
   keys[n]=key(e);fileNodes[n]=e;boxes[n]=box;
   sig[n]=[name,a.join(','),e.files.length,e.files.length===1?e.files[0].name:"",e.files.length===1?e.files[0].size:0];
 }
 if(!keys[0]||!keys[1])return null;
 const buttons=[...d.querySelectorAll('button')];if(buttons.length>220)return null;
 const compare=buttons.filter(e=>{
   const name=text(e.getAttribute('aria-label'))||ownText(e)||text(e.innerText)||text(e.title);
   return /^(?:compare(?:\s+(?:(?:csv|two)\s+)?files|\s+csvs?|\s+tables?)?|run comparison)$/i.test(name)&&
          visible(e,true)&&controls(e)&&!risk.test(name)&&key(e);
 });
 if(compare.length!==1)return null;
 const button=compare[0];
 let scope=fileNodes[0].parentElement;
 while(scope&&scope!==b&&!(scope.contains(fileNodes[1])&&scope.contains(button)))scope=scope.parentElement;
 if(!scope||scope===b||scope===d.documentElement||!key(scope)||scope.querySelectorAll('input[type=file]').length!==2)return null;
 return {key:key(scope),files:keys,boxes,signature:sig,button:key(button),buttonBox:visible(button,true),
         enabled:!button.disabled,stamp:performance.timeOrigin};
}"""+")"

_RESULT = "("+r"""(args)=>{"""+_COMMON+r"""
 const [names,tokens,record,aim]=args;
 const tables=[...d.querySelectorAll('table')];if(tables.length>22)return null;
 function inScope(e){
   if(!aim)return visible(e);
   if(!e||e.closest(blocked)||!e.getClientRects().length)return null;
   const q=e.getBoundingClientRect();
   if(q.width<6||q.height<6||q.height>960||q.top< -450||q.top>3200||q.left<0||q.right>1600)return null;
   for(let a=e;a&&a!==d.documentElement;a=a.parentElement){
     const style=getComputedStyle(a);
     if(style.display==="none"||style.visibility!=="visible"||Number(style.opacity)<.65||style.contentVisibility==="hidden")return null;
   }
   return [q.x,q.y,q.width,q.height];
 }
 function glyph(e,want){
   const q=inScope(e);
   if(!q)return null;
   let hit=null;
   const walk=d.createTreeWalker(e,NodeFilter.SHOW_TEXT);
   for(let i=0,n;(n=walk.nextNode())&&i<20;i++){
     const s=n.nodeValue||"";
     if(text(s)!==want||hit)continue;
     const range=d.createRange(),p=s.indexOf(want);
     if(p<0)continue;
     range.setStart(n,p);range.setEnd(n,p+want.length);
     const rects=range.getClientRects();
     if(rects.length<1||rects.length>2)continue;
     const r=range.getBoundingClientRect();
     if(r.width<7||r.height<9||r.left<q[0]-1||r.top<q[1]-1||
        r.right>q[0]+q[2]+1||r.bottom>q[1]+q[3]+1)continue;
     const box=[r.x,r.y,r.width,r.height];
     if(aim||[...rects].every(g=>e.contains(d.elementFromPoint(g.x+g.width/2,g.y+g.height/2))))hit=box;
   }
   return hit;
 }
 const found=[];
 for(const table of tables){
   if(!key(table)||!table.tHead||!inScope(table)||table.tHead.rows.length>4||table.tBodies.length!==1)continue;
   const rows=[...table.tBodies[0].rows];if(!rows.length||rows.length>65)continue;
   const width=rows[0].cells.length;
   if(width<3||width>48||[...table.tHead.querySelectorAll('th,td')].some(h=>h.rowSpan!==1))continue;
   // Match physical column positions in the native grid, not CSS widths.
   // Grouped titles may span two inputs with separate lower source headings.
   const sides=[...table.tHead.rows].reverse().map(header=>{
     const cells=[...header.cells];
     if(cells.length!==width||cells.some(h=>h.colSpan!==1))return null;
     const columns=names.map((n,i)=>cells.flatMap((h,j)=>h.tagName==="TH"&&inScope(h)&&
       (text(h.innerText).toLowerCase()===n||
        (i===0?/^(?:old|before|reference|original|baseline)(?: value)?$/i:/^(?:new|after|comparison|updated|revised)(?: value)?$/i).test(text(h.innerText)))?[j]:[]));
     return columns.every(a=>a.length)&&!columns[0].some(c=>columns[1].includes(c))?columns:null;
   }).filter(Boolean);
   if(sides.length!==1)continue;
   const hits=[];
   for(const tr of rows){
     const cells=[...tr.cells];
     if(cells.length!==width||cells.some(td=>td.colSpan!==1||td.rowSpan!==1))continue;
     const values=cells.map(c=>text(c.innerText));
     if(!values.includes(record))continue;
     const status=values.find(v=>/^(?:removed|deleted|csv1-only|reference(?: file)? only|original(?: file)? only|added|inserted|csv2-only|comparison(?: file)? only|changed|modified|different(?: values)?)$/i.test(v));
     if(!status)continue;
     const pair=tokens.map((token,i)=>{
       const j=values.indexOf(token);
       if(j<0||values.lastIndexOf(token)!==j||!sides[0][i].includes(j))return null;
       return glyph(cells[j],token);
     });
     const statusBox=glyph(cells[values.indexOf(status)],status);
     if(!statusBox)continue;
     const flag=status.toLowerCase();
     if(pair[0]&&pair[1]&&/^(?:changed|modified|different(?: values)?)$/.test(flag))
       hits.push({mode:"changed",row:tr.rowIndex,boxes:[...pair,statusBox]});
     if(pair[0]&&!pair[1]&&/^(?:removed|deleted|csv1-only|reference(?: file)? only|original(?: file)? only)$/.test(flag))
       hits.push({mode:"removed",row:tr.rowIndex,boxes:[pair[0],statusBox]});
     if(!pair[0]&&pair[1]&&/^(?:added|inserted|csv2-only|comparison(?: file)? only)$/.test(flag))
       hits.push({mode:"added",row:tr.rowIndex,boxes:[pair[1],statusBox]});
   }
   function one(m){const matches=hits.filter(h=>h.mode===m);return matches.length===1?matches[0]:null}
   const direct=one("changed"), remove=one("removed"), add=one("added");
   if(direct&&!remove&&!add)found.push({key:key(table),mode:"changed",boxes:direct.boxes});
   if(!direct&&remove&&add&&remove.row!==add.row)
      found.push({key:key(table),mode:"directional",boxes:[...remove.boxes,...add.boxes]});
 }
 return found.length===1?{...found[0],kind:"native-paired-table-compare",stamp:performance.timeOrigin}:null;
}"""+")"


def _binding(page):
    if not isinstance(getattr(page, "url", None), str) or not URL.fullmatch(page.url):
        return None
    data = page.evaluate(_BIND)
    return data if isinstance(data, dict) else None


def _box(v):
    return (isinstance(v, list) and len(v)==4 and all(type(x) in (float,int) and math.isfinite(x) for x in v)
            and min(v)>=0 and v[2]>=6 and v[3]>=6 and v[0]+v[2]<=1600.1 and v[1]+v[3]<=1000.1)


def _identity(d):
    return d["key"], tuple(d["files"]), d["button"], tuple(tuple(x[:2]) for x in d["signature"])


def _find_binding(page,mode):
    if mode=="direct":
        d=_binding(page)
        return dict(d,mode=mode) if d else None
    d=schema.discover(page) if mode=="semantic" else None
    if not isinstance(d,dict):return None
    parts=d["files"];button=d["button"]
    return dict(mode=mode,key=d["scope"],files=[f["file"] for f in parts],
                owners=[f["owner"] for f in parts],boxes=[f["box"] for f in parts],
                signature=[[f["owner"],f["accept"],f["count"],f["name"],f["size"]] for f in parts],
                button=button["key"],buttonBox=button["box"],enabled=button["enabled"],
                visible=button["visible"],stamp=d["stamp"],nativeBinding=d)


def candidate_rows(page):
    """No clicks during discovery; each paired input starts empty."""
    try:
        for mode in ("direct","semantic"):
            d=_find_binding(page,mode)
            if not d or any(x[2] for x in d["signature"]) or len({d["key"],d["button"],*d["files"]})!=4:
                continue
            if mode=="direct" and not _box(d["buttonBox"]):continue
            if _outcome(page,aim=True,grouped_path=mode=="semantic"):continue
            return [dict(i=SLOT,tag=KIND,type=KIND,id=d["button"],pairedTableKey=d["key"],
                         pairedTableMode=mode,label="Compare CSV files",box=d["buttonBox"],hint="",form=False)]
        return []
    except (ValueError,KeyError,TypeError):
        return []


def _grouped_state(page, *, aim):
    facts=grouped.inspect_result(page)
    proof=facts.get("proof") if isinstance(facts,dict) else None
    if not isinstance(proof,dict) or not isinstance(proof.get("table"),str) or not KEY.fullmatch(proof["table"]):
        return None
    boxes=proof.get("boxes")
    if (not isinstance(boxes,dict) or [proof.get(k) for k in ("record","field","old","new")]!=[RECORD,"Value",*TOKENS]
            or set(boxes)!={"record","field","old","arrow","new"}):return None
    positions=[boxes[k] for k in ("record","field","old","arrow","new")]
    if not aim:
        if not all(_box(box) for box in positions):return None
        visible=_locator(page,proof["table"]).evaluate(
            "(table,boxes)=>boxes.every(([x,y,w,h])=>table.contains(document.elementFromPoint(x+w/2,y+h/2)))",
            positions,timeout=950)
        if not visible:return None
    return dict(kind=KIND,key=proof["table"],mode="field-arrow",
                stamp=page.evaluate("() => performance.timeOrigin"),boxes=positions)


def _native_texts(mode, supplied=None):
    if mode!="numeric-delta":return VALUES
    result=supplied
    if (not isinstance(result,dict) or set(result)!=set(ROLES["numeric-delta"]) or result["record-key"]!=RECORD or
            tuple(numeric._number(result[k]) for k in ROLES["numeric-delta"][1:])!=(18,47,29)):
        return {}
    return result


def terminal_texts(surface):
    if not isinstance(surface,dict):return {}
    return _native_texts(surface.get("mode"),surface.get("nativeLabels"))


def _numeric_state(page, *, aim):
    source=numeric.observe(page)
    if not source or not isinstance(source.get("tableIndex"),int) or not 0<=source["tableIndex"]<30:
        return None
    locator=page.locator("table").nth(source["tableIndex"])
    role_cells={"record-key":"key","original-value":"before","comparison-value":"after","numeric-difference":"delta"}
    cells=source["changed"]["cells"]
    if any(len(cells[k]["boxes"])!=1 for k in role_cells.values()):return None
    labels={r:cells[k]["text"] for r,k in role_cells.items()}
    positions=[cells[role_cells[r]]["boxes"][0] for r in ROLES["numeric-delta"]]
    if not _native_texts("numeric-delta",labels):return None
    if not aim and not all(_box(b) for b in positions):return None
    key=locator.evaluate(
        """(e,boxes)=>{
          if(boxes&&!boxes.every(([x,y,w,h])=>e.contains(document.elementFromPoint(x+w/2,y+h/2))))return null;
          if(/^[A-Za-z][A-Za-z0-9_.:-]{0,63}$/.test(e.id||"")&&document.querySelectorAll('[id="'+CSS.escape(e.id)+'"]').length===1)return "id:"+e.id;
          const p=[];
          for(let n=e;n&&n!==document.body&&p.length<9;n=n.parentElement){
            if(!n.parentElement)return null;
            const i=Array.prototype.indexOf.call(n.parentElement.children,n);if(i<0||i>999)return null;
            p.unshift(i);if(n.parentElement===document.body)return "dom:"+p.join("/");
          }return null;
        }""",None if aim else positions,timeout=900)
    if not isinstance(key,str) or not KEY.fullmatch(key):return None
    return dict(kind=KIND,key=key,mode="numeric-delta",stamp=page.evaluate("() => performance.timeOrigin"),boxes=positions,labels=labels)


def _outcome(page, *, aim=False,grouped_path=False,probe=PROBE):
    if not isinstance(getattr(page,"url",None),str) or not URL.fullmatch(page.url):
        return None
    if probe==NUMERIC_PROBE:
        d=_numeric_state(page,aim=aim)
    else:
        d=page.evaluate(_RESULT, [[n for n,_ in PAIR],list(TOKENS),RECORD,aim])
        if not d and grouped_path:d=_grouped_state(page,aim=aim)
    if aim:
        return d if isinstance(d,dict) and isinstance(d.get("key"),str) and KEY.fullmatch(d["key"]) else None
    return d if _valid(d) else None


def observe(page):
    return _outcome(page,grouped_path=getattr(page,"_studio_paired_mode",None)=="semantic",
                    probe=getattr(page,"_studio_paired_probe",PROBE))


def _valid(d):
    return (isinstance(d,dict) and d.get("kind")==KIND and isinstance(d.get("key"),str) and KEY.fullmatch(d["key"])
            and type(d.get("stamp")) in (int,float) and math.isfinite(d["stamp"]) and d["stamp"]>0
            and isinstance(d.get("mode"),str) and d["mode"] in ROLES and isinstance(d.get("boxes"),list)
            and len(d["boxes"])==len(ROLES[d["mode"]]) and all(_box(q) for q in d["boxes"])
            and bool(_native_texts(d["mode"],d.get("labels"))))


def perform(page,row,*,control,checkpoint=None,probe=PROBE):
    from playwright.sync_api import Error
    start=candidate_rows(page)
    if (len(start)!=1 or type(control) is not bool or not isinstance(row,dict) or
        any(row.get(k)!=start[0][k] for k in ("i","id","tag","type","pairedTableKey","pairedTableMode"))):
        raise Rejected("paired_table_native_scope_unverified")
    mode=row["pairedTableMode"]
    if probe not in PROBES or probe==NUMERIC_PROBE and mode!="semantic":
        raise Rejected("paired_table_probe_not_allowed")
    pair=NUMERIC_PAIR if probe==NUMERIC_PROBE else PAIR
    digests=NUMERIC_DIGESTS if probe==NUMERIC_PROBE else DIGESTS
    base=_find_binding(page,mode)
    page._studio_paired_mode=mode
    page._studio_paired_probe=probe
    url=page.url
    identity=_identity(base)
    steps=[];key_steps=[];key_controls=[];value_control=None;result_reveal=None
    seen=[]
    def request(r):
        if r.method!="GET" or r.resource_type in ("document","fetch","xhr","eventsource","websocket") or not r.url.startswith("https://preview.invalid/"):
            if not seen:seen.append(True)
    def other(_):
        if not seen:seen.append(True)
    def original_doc():
        if seen or page.url!=url or page.evaluate("() => performance.timeOrigin")!=base["stamp"]:
            raise Rejected("paired_table_result_left_original_document")
    def current(expect):
        d=_find_binding(page,mode)
        if (seen or page.url!=url or not d or d["stamp"]!=base["stamp"] or _identity(d)!=identity or
            any(d["signature"][i][2:] != ([1,pair[i][0],len(pair[i][1])] if i<expect else [0,"",0]) for i in range(2))):
            raise Rejected("paired_table_inputs_or_document_changed")
        return d
    def unexpected_result():
        if _outcome(page,aim=True,grouped_path=mode=="semantic",probe=probe):return True
        gated=grouped.inspect_result(page) if mode=="semantic" and probe==PROBE else None
        return bool(gated and gated.get("reveal"))

    for event,handler in (("request",request),("popup",other),("download",other)):
        page.on(event,handler)
    try:
        for i,(name,raw) in enumerate(pair):
            d=current(i)
            if mode=="semantic" and not _box(d["boxes"][i]):
                _locator(page,d["owners"][i]).scroll_into_view_if_needed(timeout=1100)
                d=current(i)
            if not _box(d["boxes"][i]):
                raise Rejected("paired_table_file_input_not_visible")
            el=_locator(page,d["files"][i])
            at=time.monotonic()
            el.set_input_files({"name":name,"mimeType":"text/csv","buffer":raw},timeout=1500)
            page.wait_for_timeout(150)
            current(i+1)
            actual=el.evaluate("async node=>{const f=node.files?.[0]; return f&&f.size<=128?Array.from(new Uint8Array(await f.arrayBuffer())):null}")
            if actual!=list(raw):
                raise Rejected("paired_table_input_bytes_changed")
            steps.append(dict(phase=("original" if i==0 else "comparison"),at=at,box=d["boxes"][i],label=SETUP[i]))
            if checkpoint is not None:checkpoint()
        d=current(2)
        if mode=="semantic":
            until=time.monotonic()+1.5
            while not d["enabled"] and not d["nativeBinding"].get("selection") and time.monotonic()<until:
                page.wait_for_timeout(100)
                d=current(2)
            if d["nativeBinding"].get("selection"):
                receipt=schema.select_record_keys(page,d["nativeBinding"],
                              expected_sizes=tuple(len(raw) for _,raw in pair),checkpoint=checkpoint,
                              value_column="Value" if probe==NUMERIC_PROBE else None)
                key_steps=receipt["actions"];key_controls=receipt["controlKeys"];value_control=receipt["valueControl"]
                steps.extend(key_steps);d=current(2)
            if d["enabled"] and not _box(d["buttonBox"]):
                _locator(page,d["button"]).scroll_into_view_if_needed(timeout=1100)
                d=current(2)
        if not d["enabled"] or not _box(d["buttonBox"]) or unexpected_result():
            raise Rejected("paired_table_compare_needs_uncommitted_input")
        target=_locator(page,d["button"])
        target.hover(timeout=1200)
        if checkpoint is not None:checkpoint()
        d=current(2)
        if unexpected_result() or not d["enabled"]:
            raise Rejected("paired_table_compare_control_changed")
        at=time.monotonic()
        if not control:target.click(timeout=1500)
        steps.append(dict(phase="compare",at=at,box=d["buttonBox"],label="Compare CSV files"))
        page.wait_for_timeout(225)
        original_doc()
        if control:
            current(2)
            if unexpected_result():
                raise Rejected("paired_table_negative_already_has_delta")
        elif mode=="semantic" and probe==PROBE and not _outcome(page,aim=True,grouped_path=True,probe=probe):
            presented=grouped.inspect_result(page)
            reveal=presented.get("reveal") if isinstance(presented,dict) else None
            if reveal:
                tab=grouped.reveal_locator(page,reveal)
                if not _box(reveal["box"]):
                    tab.scroll_into_view_if_needed(timeout=1050)
                    present=grouped.inspect_result(page)
                    live=present.get("reveal") if isinstance(present,dict) else None
                    if not live or not _box(live.get("box")):
                        raise Rejected("paired_table_result_view_not_visible")
                    tab=grouped.reveal_locator(page,reveal)
                opened_at=time.monotonic()
                tab.click(timeout=1100)
                page.wait_for_timeout(180)
                original_doc()
                result_reveal=dict(at=opened_at)
        table=_outcome(page,aim=True,grouped_path=mode=="semantic",probe=probe)
        if table and (table.get("mode") in ("field-arrow","numeric-delta") or not observe(page)):
            # Frame the same proven table in every cold camera take. The
            # scroll changes only the viewpoint, not native data or markup.
            if table.get("stamp")!=d["stamp"]:
                raise Rejected("paired_table_result_left_original_document")
            target_table=_locator(page,table["key"])
            if table.get("mode") in ("field-arrow","numeric-delta"):
                target_table.evaluate("(el)=>el.scrollIntoView({block:'center',inline:'nearest',behavior:'instant'})",timeout=1200)
            else:
                target_table.scroll_into_view_if_needed(timeout=1200)
            page.wait_for_timeout(125)
            original_doc()
        return dict(control=control,inputDigests=list(digests),owner=d["key"],stamp=d["stamp"],box=d["buttonBox"],
                    at=at,steps=steps,probe=probe,inputMode=mode,keySetupCount=len(key_steps),keyControls=key_controls,
                    setupProbes=[s["probe"] for s in key_steps],valueControl=value_control,resultReveal=result_reveal)
    except Error as err:
        raise Rejected("paired_table_native_action_failed") from err
    finally:
        for event,handler in (("request",request),("popup",other),("download",other)):
            page.remove_listener(event,handler)



def _phase(frames):
    if not isinstance(frames,list):return None
    seq=[]
    for surface in frames[-2:]:
        if isinstance(surface,dict):surface=[surface]
        found=[x for x in surface if _valid(x)] if isinstance(surface,list) else []
        seq.append(found[0] if len(found)==1 else None if not found else False)
    return seq if len(seq)==2 else None


def _picture(f):
    from PIL import Image
    raw=f[1] if isinstance(f,(list,tuple)) and len(f)>1 else f
    if not isinstance(raw,bytes) or len(raw)>3500000:return None
    with Image.open(io.BytesIO(raw)) as im:
        return im.convert("RGB") if im.size==_VIEW else None


def _near(a,b):
    return len(a)==len(b) and all(all(abs(x-y)<=2 for x,y in zip(q,r)) for q,r in zip(a,b))


def _wire_sig(*value):
    return sha256(json.dumps(value,ensure_ascii=True,separators=(",",":")).encode("ascii")).hexdigest()


def _after(owner,key,mode,digests,labels=None):
    return _wire_sig(SCOPE,owner,digests,key,mode,RECORD,labels if mode=="numeric-delta" else TOKENS)


def shows(run,index,surface):
    measured=surface.get("mode")=="numeric-delta"
    digests=NUMERIC_DIGESTS if measured else DIGESTS
    if index==0 or surface.get("scope")!=SCOPE or surface.get("syntheticInputDigests")!=list(digests):
        return False
    receipt=run.get("pairedTableReceipt")
    groups=run.get("surfaces",[])
    if not isinstance(receipt,dict) or receipt.get("control") is not False or not -len(groups)<=index<len(groups):
        return False
    states=[x for x in groups[index] if _valid(x)]
    if len(states)!=1:return False
    observed=states[0]
    owner=surface.get("owner")
    return (receipt.get("owner")==owner and observed["stamp"]==receipt.get("stamp") and
            _after(owner,observed["key"],observed["mode"],digests,observed.get("labels"))==surface.get("afterSig"))


def verify(negative,one,two,plan):
    """Pair directions plus exact row and visible image witnesses; never a toast."""
    if not isinstance(plan,list) or len(plan)!=1 or not isinstance(plan[0],dict):return None,0
    step=plan[0]; row=step.get("row")
    probe=step.get("value")
    if step.get("op")!=OP or probe not in PROBES or not isinstance(row,dict) or not row.get("pairedTableKey"):
        return None,0
    digests=NUMERIC_DIGESTS if probe==NUMERIC_PROBE else DIGESTS
    trials=(negative,one,two)
    if not all(isinstance(x,dict) for x in trials):return None,0
    action=[x.get("pairedTableReceipt") for x in trials]
    owner=row["pairedTableKey"]
    if (not isinstance(owner,str) or not KEY.fullmatch(owner) or
            any(not isinstance(r,dict) or r.get("owner")!=owner or r.get("probe")!=probe or
                r.get("inputDigests")!=list(digests) or r.get("control") is not (i==0) or
                r.get("inputMode")!=row.get("pairedTableMode") or type(r.get("keySetupCount")) is not int or
                not 0<=r["keySetupCount"]<=2 or not isinstance(r.get("keyControls"),list) or len(r["keyControls"])>2 or
                not all(isinstance(x,str) and KEY.fullmatch(x) for x in r["keyControls"]) or
                (r.get("valueControl") is not None and
                 (probe!=NUMERIC_PROBE or not isinstance(r["valueControl"],str) or not KEY.fullmatch(r["valueControl"]))) or
                not isinstance(r.get("setupProbes"),list) or len(r["setupProbes"])!=r["keySetupCount"] or
                (r["setupProbes"] not in ([],["Record"],["Record","Record"],["Value"],["Record","Value"])) or
                (("Value" in r["setupProbes"])!=(r.get("valueControl") is not None)) or
                r["keySetupCount"]>len(r["keyControls"])+int(r.get("valueControl") is not None) or
                type(r.get("stamp")) not in (int,float) or not math.isfinite(r["stamp"]) or r["stamp"]<=0
                for i,r in enumerate(action)) or len({r["stamp"] for r in action})!=3):
        return None,0
    if any(any(r[k]!=action[0][k] for k in ("keySetupCount","keyControls","setupProbes","valueControl")) for r in action[1:]):
        return None,0
    phases=[_phase(x.get("surfaces")) for x in trials]
    if phases[0]!=[None,None] or not all(x and all(_valid(z) for z in x) for x in phases[1:]):return None,0
    marks=[y for x in phases[1:] for y in x]; first=marks[0]
    if ((first["mode"]=="numeric-delta")!=(probe==NUMERIC_PROBE) or
         any(m["key"]!=first["key"] or m["mode"]!=first["mode"] or m.get("labels")!=first.get("labels") or
             not _near(m["boxes"],first["boxes"]) for m in marks)
        or any(any(z["stamp"]!=r["stamp"] for z in group) for r,group in zip(action[1:],phases[1:]))):
        return None,0
    try:
        from PIL import ImageChops
        frames=[[_picture(f) for f in t.get("frames",[])[-2:]] for t in trials]
        if any(len(t)!=2 or any(x is None for x in t) for t in frames):return None,0
        pixels=0
        for i,(x,y,w,h) in enumerate(first["boxes"]):
            width=round(x+w)-round(x)
            height=round(y+h)-round(y)
            area=width*height
            pos=[];contre=[]
            # Every glyph was found in the same native row and within two
            # source pixels of the other samples above. Anchor each crop to
            # the actual text rectangle in its own frame, not another page's
            # scroll rounding. No resampling, masks or looser pixel threshold.
            for frame,mark in zip((f for grp in frames[1:] for f in grp),marks):
                gx,gy,_,_=mark["boxes"][i]
                l,t=round(gx),round(gy)
                shape=(l,t,l+width,t+height)
                if shape[2]>_VIEW[0] or shape[3]>_VIEW[1]:return None,0
                pos.append(frame.crop(shape))
                contre.append([baseline.crop(shape) for baseline in frames[0]])
            def delta(a,b):return sum(max(z)>45 for z in ImageChops.difference(a,b).getdata())
            if any(delta(pos[0],q)>max(6,.12*area) for q in pos[1:]):return None,0
            change=min(delta(p,n) for p,neg in zip(pos,contre) for n in neg)
            if change<max(8,.055*area):return None,0
            pixels+=change
    except (ImportError,TypeError,ValueError,OSError):return None,0
    x=min(b[0] for b in first["boxes"]);y=min(b[1] for b in first["boxes"])
    w=max(b[0]+b[2] for b in first["boxes"])-x;h=max(b[1]+b[3] for b in first["boxes"])-y
    roi=[(x+w/2)/1600,(y+h/2)/1000,w/1600,h/1000]
    if first["mode"]=="numeric-delta":
        texts=first["labels"]
        label="Value: "+texts["original-value"]+" to "+texts["comparison-value"]+" (change "+texts["numeric-difference"]+")"
    else:
        label="Amber Quartz removed; Indigo Cedar added" if first["mode"]=="directional" else "Amber Quartz changed to Indigo Cedar"
    positions=ROLES[first["mode"]]
    witnesses=[dict(role=k,roi=[(a+c/2)/1600,(b+d/2)/1000,c/1600,d/1000]) for k,(a,b,c,d) in zip(positions,first["boxes"])]
    before=_wire_sig(SCOPE,owner,digests,"no-visible-pair-delta")
    after=_after(owner,first["key"],first["mode"],digests,first.get("labels"))
    surface=dict(kind=KIND,scope=SCOPE,key=first["key"],owner=row["pairedTableKey"],mode=first["mode"],
                 beforeSig=before,afterSig=after,nativeExactDelta=True,witnesses=witnesses,
                 independentReplays=2,negativeNoCommit=True,value=label,resultROI=roi,syntheticInputDigests=list(digests),
                  keySetupCount=action[0]["keySetupCount"],setupProbes=action[0]["setupProbes"],
                  **({"nativeLabels":first["labels"],"sameStableComparisonRow":True} if probe==NUMERIC_PROBE else {}))
    return dict(matched=[label],visibleResult=label,region=roi,resultROI=roi,pixels=pixels,
                resultIsLiteralText=False,surface=surface),pixels
