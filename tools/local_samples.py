"""Apply only the built-in 4×3 fictional dataset in the isolated snapshot UI.

This module supplies input, not proof of import or transformation. It never
opens a host file, uses the clipboard, presses Submit, or assigns an arbitrary
hidden input. A picker requires the browser's observed native chooser event.
"""
from __future__ import annotations

import hashlib
from html import escape
import math
import re
from urllib.parse import urlsplit

from tools import demo_inputs

KEYS=("sample:csv","sample:tsv","sample:json","sample:html")
ORIGIN="preview.invalid"
W,H=1600,1000
TEXT_SELECTOR="textarea,input"
PICKER_SELECTOR='input[type=file],label,button,[role=button]'
FORMAT_RE=(
    ("sample:csv",r"\bcsv\b|comma[-\s]+separated|逗号分隔"),
    ("sample:tsv",r"\btsv\b|tab[-\s]+separated|制表符分隔"),
    ("sample:json",r"\bjson\b"),
    ("sample:html",r"\bhtml\b\s*(?:data\s*)?(?:tables?\b|表格)|(?:tables?\b|表格)\s*(?:in\s+)?\bhtml\b"),
)
ACCEPTS={
    "sample:csv":{".csv","text/csv","application/csv","text/x-csv"},
    "sample:tsv":{".tsv","text/tab-separated-values","text/tsv"},
    "sample:json":{".json","application/json","text/json"},
    "sample:html":{".html",".htm","text/html"},
}
PASTE=re.compile(r"\bpaste\b|\bpasting\b|粘贴|贴上|貼上",re.I)
CHOOSE=re.compile(
    r"\b(?:choose|select|browse(?:\s+for)?|open|import|load|pick)\b|"
    r"选择|选取|浏览|打开|导入|载入|選擇|匯入",re.I)
FILE_WORD=re.compile(r"\b(?:files?|local|datasets?)\b|本地|文件|数据集|档案|檔案",re.I)
DENY=re.compile(
    r"upload|publish|submit|export|download|sign[\s-]?(?:in|up|out)|log[\s-]?(?:in|out)|"
    r"account|pass(?:word|code)|token|credential|billing|payment|checkout|subscribe|pay\b|"
    r"avatar|patient|medical|invoice|backup|sync|drive\s*(?:url|link)|dropbox|\bcloud\b|"
    r"from\s+(?:url|link|web)|(?:https?|file)://|\b(?:url|link|remote|website)\b|"
    r"shell|terminal|sql|javascript|typescript|source\s+code|code\s+editor|markup\s+editor|"
    r"html\s+code|\bscript\b|password|secret|monaco|codemirror|ace[_\s-]?editor|"
    r"上传|发布|提交|导出|下载|登录|注册|账号|密码|凭证|密钥|支付|付款|病患|病人|备份|同步|云盘|"
    r"外链|链接|网址|远程|网络地址|脚本|代码编辑器|源代码",re.I)
PRIVATE=re.compile(r"[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:sk-|ghp_|github_pat_)[\w-]{9,}",re.I)


class Rejected(ValueError):
    """Stable reason for a local, non-privileged action that was not taken."""


def dataset(key):
    """Return finite immutable bytes, raw text, and explicitly synthetic origin."""
    if key=="sample:csv-dedup":
        from tools.data_reduction_action import HEADERS,ROWS
        rows=(HEADERS,*ROWS)
        text="".join(",".join(row)+chr(10) for row in rows)
        raw=text.encode("ascii")
        name="studio-quality-example.csv"
        return dict(key=key,name=name,mimeType="text/csv",buffer=raw,text=text,rows=rows,
                    identity=dict(source="studio-generated-synthetic-input",filename=name,
                                  bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    if key not in KEYS:
        raise Rejected("only_builtin_table_samples")
    rows=tuple(tuple(v for v in r) for r in demo_inputs._ROWS)
    if len(rows)!=5 or any(len(row)!=3 for row in rows):
        raise Rejected("unexpected_frozen_fixture_shape")
    if key=="sample:html":
        def cell(tag,value):
            return "<"+tag+">"+escape(value,quote=True)+"</"+tag+">"
        text="<table><tr>"+''.join(cell("th",v) for v in rows[0])+"</tr>"
        text+=''.join("<tr>"+''.join(cell("td",v) for v in row)+"</tr>" for row in rows[1:])+"</table>"
        raw=text.encode("utf-8")
        media={"name":"studio-example.html","mimeType":"text/html","buffer":raw}
    else:
        media=demo_inputs.media(key)
        if not isinstance(media.get("buffer"),bytes):
            raise Rejected("unexpected_frozen_fixture_bytes")
        raw=media["buffer"]
        text=raw.decode("utf-8")
    if len(raw)>2048 or not re.fullmatch(r"studio-example\.(?:csv|tsv|json|html)",media["name"]):
        raise Rejected("unexpected_frozen_fixture_bytes")
    ident={"source":"studio-generated-synthetic-input","filename":media["name"],"bytes":len(raw),
           "sha256":hashlib.sha256(raw).hexdigest()}
    return {"key":key,**media,"text":text,"rows":rows,"identity":ident}


def _plain(value,limit=120):
    return " ".join(value.split())[:limit] if isinstance(value,str) else ""


def _box(raw):
    if not isinstance(raw,(list,tuple)) or len(raw)!=4:
        return None
    if not all(type(v) in (float,int) and math.isfinite(v) for v in raw):
        return None
    x,y,w,h=raw
    if x<0 or y<0 or w<10 or h<10 or x+w>W+.2 or y+h>H+.2:
        return None
    return tuple(raw)


def _near(a,b):
    x,y=_box(a),_box(b)
    return bool(x and y and all(abs(u-v)<=3.5 for u,v in zip(x,y)))


def _hints(row):
    return " ".join(_plain(row.get(k),150) for k in ("label","placeholder","hint"))


def _safe_hints(s):
    return bool(s) and not DENY.search(s) and not PRIVATE.search(s)


def _format(s):
    return [k for k,p in FORMAT_RE if re.search(p,s,re.I)]


def _accept(s):
    return {v.strip().lower() for v in str(s).split(",") if v and v.strip()}


def _accept_keys(s):
    listed=_accept(s)
    return [k for k in KEYS if ACCEPTS[k]&listed]


def text_samples(row):
    """Compatible fixture keys for an explicitly labelled plain paste field."""
    if (not isinstance(row,dict) or row.get("form") or row.get("editor") or row.get("hidden") or
            row.get("visible") is False or not _box(row.get("box"))):
        return []
    tag,typ=row.get("tag"),row.get("type")
    if not (tag=="textarea" and typ in ("textarea","textarea-local") or tag=="input" and typ=="text"):
        return []
    s=_hints(row)
    if not _safe_hints(s) or not PASTE.search(s):
        return []
    raw=_format(s)
    return raw if tag=="textarea" else [k for k in raw if k in ("sample:json","sample:html")]


# Read-only DOM code restricted to the selected document. No traversal into
# script/code editors/frames or generic discovery of hidden file inputs.
BASE_OBSERVE = r"""
const safeStr=(v,n=100)=>String(v||'').replace(/\s+/g,' ').trim().slice(0,n);
const nativeFile=e=>!!e&&e instanceof HTMLInputElement&&e.type==='file';
const protectedEditor=e=>e.closest('[contenteditable=true],.monaco-editor,.cm-editor,.CodeMirror,.ace_editor,[data-code-editor],[role=code],pre,code');
const formOwned=e=>!!(e.form||e.closest('form')||e.hasAttribute('formaction')||e.hasAttribute('formmethod')||e.hasAttribute('formtarget'));
const box=e=>{const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(n=>Math.round(n*10)/10)};
const visible=e=>{
  if(!e?.isConnected||protectedEditor(e)||e.closest('a[href],[hidden],[inert],[aria-hidden=true],[aria-disabled=true]')||e.disabled)return false;
  const s=getComputedStyle(e); const [x,y,w,h]=box(e);
  if(s.visibility!=='visible'||Number(s.opacity)<.75||s.display==='none'||s.pointerEvents==='none'||
     x<0||y<0||w<10||h<10||x+w>innerWidth+.2||y+h>innerHeight+.2)return false;
  return [.24,.5,.76].every(n=>e.contains(document.elementFromPoint(x+w*n,y+h/2)));
};
const labels=e=>{
  const label=safeStr(e.getAttribute('aria-label')||Array.from(e.labels||[]).find(l=>visible(l))?.innerText||
     (e.matches('button,label,[role=button]')?e.innerText:'')||e.getAttribute('title')||e.getAttribute('placeholder'));
  return label;
};
const hints=(e)=>safeStr([e.id,e.name,e.getAttribute('autocomplete'),e.getAttribute('placeholder'),e.getAttribute('title'),
  e.getAttribute('aria-label'),e.getAttribute('data-purpose')].filter(Boolean).join(' '),150);
const fieldClean=e=>nativeFile(e)&&!formOwned(e)&&!e.disabled&&!e.readOnly&&
  !e.hasAttribute('capture')&&!e.hasAttribute('webkitdirectory')&&!e.hasAttribute('directory')&&
  !e.closest('[inert],[aria-disabled=true]')&&!protectedEditor(e);
const linked=e=>{
  if(nativeFile(e))return e;
  if(e.localName==='label')return nativeFile(e.control)?e.control:null;
  const a=(e.getAttribute('aria-controls')||'').trim();
  if(!/^[A-Za-z0-9_.:-]{1,60}$/.test(a))return null;
  const target=document.getElementById(a);
  return nativeFile(target)?target:null; // Exactly an explicit association, not a scan.
};
"""

TEXT_JS = "(nodes) => {\n" + BASE_OBSERVE + r"""
return (Array.isArray(nodes)?nodes:[nodes]).slice(0,160).map((e,index)=>{
  if(!visible(e)||formOwned(e)||e.readOnly||e.getAttribute('aria-readonly')==='true' ||
     !(e.localName==='textarea'||e.localName==='input'&&e.type==='text'))return null;
  return {index,tag:e.localName,type:e.type,id:safeStr(e.id,70),label:labels(e),hint:hints(e),
          placeholder:safeStr(e.getAttribute('placeholder')),box:box(e),visible:true,
          form:false,editor:false,empty:e.value.trim()==='',maxLength:e.maxLength};
}).filter(Boolean);
}"""

PICKERS_JS = "(nodes) => {\n" + BASE_OBSERVE + r"""
return (Array.isArray(nodes)?nodes:[nodes]).slice(0,180).map((e,index)=>{
  if(!visible(e)||formOwned(e))return null;
  const tag=e.localName;
  const explicit=(e.getAttribute('type')||'').toLowerCase();
  const file=linked(e);
  if(tag==='label'&&!file)return null;
  if(tag==='button'&&explicit&&explicit!=='button')return null;
  if(!(nativeFile(e)||tag==='label'||tag==='button'||e.getAttribute('role')==='button'))return null;
  if(e.hasAttribute('href')||e.hasAttribute('download')||protectedEditor(e))return null;
  if(file&&!fieldClean(file))return null;
  return {index,tag,type:'file-picker',id:safeStr(e.id,70),label:labels(e),hint:hints(e),
          box:box(e),visible:true,form:false,samplePicker:true,
          nativeDirect:nativeFile(e),nativeLinked:!!file,
          fileSlot:file?[...document.querySelectorAll('input[type=file]')].indexOf(file):null,
          fieldHint:file?hints(file):'',accept:file?(file.getAttribute('accept')||'').slice(0,140):''};
}).filter(Boolean);
}"""

CHOOSER_JS = "(e,trigger) => {\n" + BASE_OBSERVE + r"""
if(!fieldClean(e)||!e.isConnected||e.ownerDocument!==document||!trigger||
   !trigger.isConnected||trigger.ownerDocument!==document||formOwned(trigger))return null;
const exact=linked(trigger);
if((exact&&exact!==e)||(trigger.localName==='label'&&!exact)||nativeFile(trigger)&&trigger!==e)return null;
return {native:true,form:false,accept:(e.getAttribute('accept')||'').slice(0,140),
        fieldHint:hints(e),triggerLabel:labels(trigger),exact:!!exact};
}"""


def _offline_page(page):
    url=getattr(page,"url",None)
    try:
        parsed=urlsplit(url) if isinstance(url,str) else None
    except ValueError:
        parsed=None
    if not parsed or parsed.scheme!="https" or parsed.netloc!=ORIGIN:
        raise Rejected("only_isolated_offline_preview_origin")
    return url


def _picker(c):
    if not isinstance(c,dict) or not c.get("samplePicker") or c.get("form") or not _box(c.get("box")):
        return None
    if not (type(c.get("index")) is int and 0<=c["index"]<180):
        return None
    label=_plain(c.get("label"))
    if not label and c.get("nativeDirect") and _accept_keys(c.get("accept")):
        label="Choose local sample file"
    own=" ".join((label,_plain(c.get("hint"),150),_plain(c.get("fieldHint"),150)))
    if not _safe_hints(own):
        return None
    accepted=_accept_keys(c.get("accept"))
    named=_format(own)
    if re.search(r"\bhtml\b",own,re.I) and "sample:html" not in named:
        named.append("sample:html")
    if c.get("nativeDirect") or c.get("nativeLinked"):
        if not accepted and not named:
            return None
        keys=[k for k in (named or accepted) if not accepted or k in accepted]
    else:
        if not CHOOSE.search(label) or not (named or FILE_WORD.search(label)):
            return None
        keys=named or list(KEYS)
    if not keys:
        return None
    return {**c,"label":label,"samplePicker":True,"pickerIndex":c["index"],
            "i":c["index"],"sampleKeys":[k for k in KEYS if k in keys]}


def picker_candidates(page):
    """Visible native inputs, explicit labels, or buttons for the local chooser."""
    _offline_page(page)
    values=page.locator(PICKER_SELECTOR).evaluate_all(PICKERS_JS)
    if not isinstance(values,list):
        return []
    out=[]
    for c in values[:180]:
        checked=_picker(c)
        if checked:
            out.append(checked)
        if len(out)>=12:
            break
    fits=[c for c in out if "sample:csv" in c["sampleKeys"] and type(c.get("fileSlot")) is int
          and 0<=c["fileSlot"]<180]
    explicit=[c for c in out if "sample:csv" in c["sampleKeys"] and not c.get("nativeLinked") and
              re.fullmatch(r"(?:choose|browse|select|open|load) (?:a |local )?csv(?: file)?",
                           re.sub(r"^[^\w]+","",c["label"]).strip(),re.I)]
    source=None
    if fits and len({c["fileSlot"] for c in fits})==1 and not explicit:
        # Native field and its explicit label are the same chooser, not two imports.
        source=min(fits,key=lambda c:(not c["nativeDirect"],c["pickerIndex"]))
    elif not fits and len(explicit)==1:
        # Only the actual isolated FileChooser event may confirm the unlinked native control.
        source=explicit[0]
    if source:
        from tools.data_reduction_action import KEY,can_prepare
        if can_prepare(page):source["sampleKeys"].insert(0,KEY)
    return out


def _same_control(saved,now):
    return (saved.get("tag")==now.get("tag") and saved.get("type")==now.get("type") and
            _plain(saved.get("id"),70)==_plain(now.get("id"),70) and
            _plain(saved.get("label"))==_plain(now.get("label")) and _near(saved.get("box"),now.get("box")))


def _text_target(page,row,key):
    if key not in text_samples(row):
        raise Rejected("not_an_explicit_plain_synthetic_paste_field")
    controls=page.locator(TEXT_SELECTOR)
    options=controls.evaluate_all(TEXT_JS)
    if not isinstance(options,list):
        raise Rejected("text_control_changed")
    eligible=[r for r in options[:160] if isinstance(r,dict) and
              type(r.get("index")) is int and 0<=r["index"]<160 and
              _same_control(row,r) and key in text_samples(r)]
    if len(eligible)!=1:
        raise Rejected("text_control_changed_or_ambiguous")
    h=controls.nth(eligible[0]["index"]).element_handle(timeout=1200)
    current=h.evaluate(TEXT_JS)
    if not isinstance(current,list) or len(current)!=1 or not isinstance(current[0],dict):
        raise Rejected("text_control_became_unavailable")
    current=current[0]
    if not _same_control(row,current) or key not in text_samples(current):
        raise Rejected("text_control_became_unavailable")
    if current.get("empty") is not True:
        raise Rejected("plain_paste_field_is_not_empty")
    return h,current


def _picker_target(page,row,key):
    if row.get("samplePicker") is not True or key not in (row.get("sampleKeys") or []):
        raise Rejected("not_a_verified_visible_picker_candidate")
    actual_type="sample:csv" if key=="sample:csv-dedup" else key
    options=picker_candidates(page)
    matching=[x for x in options if x["pickerIndex"]==row.get("pickerIndex") and
              _same_control(row,x) and key in x["sampleKeys"]]
    if len(matching)!=1:
        raise Rejected("visible_picker_changed_or_ambiguous")
    target=page.locator(PICKER_SELECTOR).nth(matching[0]["pickerIndex"]).element_handle(timeout=1200)
    current=target.evaluate(PICKERS_JS)
    current=_picker(current[0]) if isinstance(current,list) and len(current)==1 else None
    if not current or not _same_control(row,current) or actual_type not in current["sampleKeys"]:
        raise Rejected("visible_picker_became_unavailable")
    return target,current


def picker_locator(page,row):
    """Revalidated visible ElementHandle for hover/focus negative controls."""
    if not isinstance(row,dict) or not isinstance(row.get("sampleKeys"),list):
        raise Rejected("not_a_verified_visible_picker_candidate")
    key=next((k for k in KEYS if k in row["sampleKeys"]),None)
    if key is None:
        raise Rejected("not_a_verified_visible_picker_candidate")
    target,_=_picker_target(page,row,key)
    return target


def apply_sample(page,row,op,key):
    """Perform a bounded physical UI action. Return origin metadata, not a pass."""
    if not isinstance(row,dict) or op not in ("paste_sample","choose_sample"):
        raise Rejected("unknown_sample_action")
    start=_offline_page(page)
    data=dataset(key)
    if key=="sample:csv-dedup" and op!="choose_sample":
        raise Rejected("cleanup_sample_requires_native_file_chooser")
    if op=="paste_sample":
        handle,current=_text_target(page,row,key)
        capacity=current.get("maxLength")
        if type(capacity) is int and 0<=capacity<len(data["text"]):
            raise Rejected("plain_text_field_cannot_hold_the_builtin_sample")
        # Native field input; no OS clipboard, emulated paste, scripts, or enter.
        handle.fill(data["text"],timeout=2000)
        if _offline_page(page)!=start:
            raise Rejected("offline_page_navigated_during_input")
        if handle.evaluate("(e,expected)=>e.value===expected",data["text"]) is not True:
            raise Rejected("plain_text_field_did_not_keep_exact_sample")
        return {"action":op,"identity":data["identity"],"nativeChooser":False,"proof":False}

    target,current=_picker_target(page,row,key)
    from playwright.sync_api import TimeoutError
    try:
        with page.expect_file_chooser(timeout=1320) as event:
            target.click(timeout=1200)
        chooser=event.value
    except TimeoutError:
        raise Rejected("visible_trigger_did_not_open_a_native_filechooser") from None
    if getattr(chooser,"page",None)!=page or _offline_page(page)!=start:
        raise Rejected("filechooser_not_on_same_isolated_page")
    native=chooser.element.evaluate(CHOOSER_JS,target)
    if not isinstance(native,dict) or native.get("native") is not True or native.get("form") is not False:
        raise Rejected("actual_filechooser_not_an_approved_native_input")
    if current.get("nativeLinked") and native.get("exact") is not True:
        raise Rejected("filechooser_did_not_match_explicit_association")
    own=" ".join((_plain(native.get("triggerLabel")) or current["label"],
                  _plain(current.get("hint")), _plain(native.get("fieldHint"),150)))
    if not _safe_hints(own):
        raise Rejected("actual_filechooser_is_not_local_sample_intake")
    allowed=_accept(native.get("accept"))
    actual_type="sample:csv" if key=="sample:csv-dedup" else key
    explicit=_format(own)
    if re.search(r"\bhtml\b",own,re.I) and "sample:html" not in explicit:
        explicit.append("sample:html")
    if allowed:
        if not ACCEPTS[actual_type]&allowed:
            raise Rejected("actual_filechooser_does_not_accept_requested_sample_format")
    elif actual_type not in explicit:
        raise Rejected("actual_filechooser_has_no_matching_dataset_format")
    if _offline_page(page)!=start:
        raise Rejected("offline_page_navigated_before_file_selection")
    # The input's activation is evidenced by the actual browser event; only
    # this finite payload is supplied. No string pathname or host file is used.
    chooser.set_files({"name":data["name"],"mimeType":data["mimeType"],"buffer":data["buffer"]},timeout=1900)
    if _offline_page(page)!=start:
        raise Rejected("offline_page_navigated_during_file_selection")
    receipt={"action":op,"identity":data["identity"],"nativeChooser":True,"proof":False}
    if key=="sample:csv-dedup":
        from tools.data_reduction_action import note_import,Rejected as BindingRejected
        try:receipt["dataReductionReceipt"]=note_import(page,data["identity"])
        except BindingRejected as why:raise Rejected(str(why)) from None
    return receipt
