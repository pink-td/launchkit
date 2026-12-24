"""Scoped native import of the archive-certified anonymous sort example."""
from __future__ import annotations

import hashlib
from pathlib import PurePosixPath
import re
import time

from tools import committed_sort_sample as source
from tools import local_samples as pick
from tools import native_table_sort_widgets as sort
from tools.native_palette_action import URL
from tools.numeric_panel_transport import Rejected

TAG="native-sort-import"
_CSV="sample:csv"
_KEY="sample:committed-sort-csv"
_SHA=re.compile(r"[a-f0-9]{64}\Z")
_BASE=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}\.csv\Z",re.I)

_FOCUS=r"""(e,p)=>{
 if(location.href!==p.url||performance.timeOrigin!==p.stamp||window!==window.top||
    innerWidth!==1600||innerHeight!==1000||!e.isConnected||e.closest('form,nav,dialog,[role=dialog],a[href],[inert],[hidden],[aria-hidden=true]'))return false;
 const b=e.getBoundingClientRect(),v=[b.x,b.y,b.width,b.height];
 return v.every((n,i)=>Number.isFinite(n)&&Math.abs(n-p.box[i])<=3)&&
        (!p.focused||document.activeElement===e||e.localName==='label'&&document.activeElement===e.control);
}"""


def _sample(s):
    if not isinstance(s,dict) or s.get("key") not in source.PROBES or s.get("mimeType")!="text/csv":
        return None
    if s.get("key")==source.BUILTIN_KEY:
        if s!=source.builtin():return None
        return (None,None,s["name"],s["sha256"],s["bindingSha256"],s["buffer"],source.BUILTIN_CLASS)
    if s.get("sourceClass")!=source.AUTHOR_CLASS:return None
    raw=s.get("buffer")
    archive,doc,name,sha,bound=(s.get(k) for k in ("archivePath","documentPath","name","sha256","bindingSha256"))
    if (type(raw) is not bytes or not 1<=len(raw)<=source._CSV_LIMIT or
        any(not isinstance(q,str) for q in (archive,doc,name,sha,bound)) or
        not (_SHA.fullmatch(sha) and _SHA.fullmatch(bound)) or not _BASE.fullmatch(name) or
        not source._path(archive) or not source._path(doc) or PurePosixPath(archive).name!=name or
        PurePosixPath(doc).name.lower() not in ("readme.md","readme.markdown") or
        PurePosixPath(doc).parent not in PurePosixPath(archive).parents or
        hashlib.sha256(raw).hexdigest()!=sha):
        return None
    try:
        parsed=source._table(raw)
    except (ValueError,UnicodeError,source.csv.Error):
        return None
    if not parsed or parsed!=(s.get("headers"),s.get("rows")):
        return None
    return archive,doc,name,sha,bound,raw,source.AUTHOR_CLASS


def _same(a,b):
    return all(a.get(k)==b.get(k) for k in (
        "nativeTag","nativeID","fileSlot","pickerIndex","label","accept")) and pick._near(a.get("box"),b.get("box"))


def _native(raw):
    c=pick._picker(raw)
    if (not c or not (c.get("nativeDirect") or c.get("nativeLinked")) or
        c.get("tag") not in ("input","label","button") or
        type(c.get("fileSlot")) is not int or not 0<=c["fileSlot"]<180 or
        _CSV not in c.get("sampleKeys",())):
        return None
    return dict(nativeTag=c["tag"],nativeID=c.get("id",""),fileSlot=c["fileSlot"],
                pickerIndex=c["pickerIndex"],label=c["label"],accept=c.get("accept",""),box=c["box"])


def _picker(page):
    try:
        all_=page.locator(pick.PICKER_SELECTOR).evaluate_all(pick.PICKERS_JS)
    except Exception:
        return None
    if not isinstance(all_,list):
        return None
    matches=[u for raw in all_[:180] if (u:=_native(raw))]
    if not matches or len({x["fileSlot"] for x in matches})!=1:
        return None
    # The native input and its visible associated label name the same chooser.
    direct=[x for x in matches if x["nativeTag"]=="input"]
    group=direct or matches
    return group[0] if len(group)==1 else None


def candidate_rows(page,sample):
    s=_sample(sample)
    url=getattr(page,"url",None)
    if not s or not isinstance(url,str) or not URL.fullmatch(url) or sort.observe(page) is not None:
        return []
    c=_picker(page)
    if not c:
        return []
    raw_id=c["nativeID"]
    uid=("id:"+raw_id if re.fullmatch(r"[A-Za-z][A-Za-z0-9_.:-]{0,63}",raw_id) else
         "picker:"+str(c["pickerIndex"]))
    return [dict(c,i=66001,tag=TAG,type=TAG,id=uid,sortImportKey=s[4],sortImportProbe=sample["key"],sampleSha256=s[3])]


def perform(page,row,sample,*,control):
    s=_sample(sample)
    if not s or not isinstance(row,dict) or type(control) is not bool:
        raise Rejected("committed_sort_sample_not_certified")
    cand=candidate_rows(page,sample)
    if (len(cand)!=1 or not _same(cand[0],row) or
        any(row.get(k)!=cand[0].get(k) for k in ("i","id","tag","type","sortImportKey","sampleSha256"))):
        raise Rejected("committed_sort_picker_not_original")
    c=cand[0]
    url=page.url
    stamp=page.evaluate("() => performance.timeOrigin")
    if type(stamp) not in (float,int) or not 0<stamp<1e15:
        raise Rejected("committed_sort_scope_not_stable")
    def same_doc():
        return page.url==url and page.evaluate("() => performance.timeOrigin")==stamp
    target=page.locator(pick.PICKER_SELECTOR).nth(c["pickerIndex"]).element_handle(timeout=1200)
    if target is None:
        raise Rejected("committed_sort_original_picker_missing")
    try:
        evidence=target.evaluate(pick.PICKERS_JS)
        native=_native(evidence[0]) if isinstance(evidence,list) and len(evidence)==1 else None
        if native is None or not _same(dict(native,pickerIndex=c["pickerIndex"]),c):
            raise Rejected("committed_sort_live_picker_changed")
        args=dict(url=url,stamp=stamp,box=c["box"],focused=False)
        if not target.evaluate(_FOCUS,args) or not same_doc():
            raise Rejected("committed_sort_live_picker_outside_scope")
        target.hover(timeout=1200)
        # A plain label with no real focus target is not usable as a
        # matched control. Do not dispatch events or focus a hidden input.
        target.focus()
        if not target.evaluate(_FOCUS,dict(args,focused=True)) or not same_doc() or sort.observe(page) is not None:
            raise Rejected("committed_sort_hover_or_focus_changed_scene")
        at=time.monotonic()
        if not control:
            from playwright.sync_api import TimeoutError
            try:
                with page.expect_file_chooser(timeout=1400) as event:
                    target.click(timeout=1200)
                chooser=event.value
            except TimeoutError:
                raise Rejected("committed_sort_no_native_filechooser") from None
            if getattr(chooser,"page",None)!=page or not same_doc():
                raise Rejected("committed_sort_filechooser_left_original_document")
            attached=chooser.element.evaluate(pick.CHOOSER_JS,target)
            if (not isinstance(attached,dict) or attached.get("native") is not True or
                attached.get("form") is not False or attached.get("exact") is not True):
                raise Rejected("committed_sort_filechooser_not_explicitly_linked")
            hints=" ".join((pick._plain(attached.get("triggerLabel")),pick._plain(attached.get("fieldHint"),150),c["label"]))
            accept=pick._accept(attached.get("accept"))
            if (not pick._safe_hints(hints) or
                (not accept & pick.ACCEPTS[_CSV] if accept else _CSV not in pick._format(hints)) or not same_doc()):
                raise Rejected("committed_sort_filechooser_not_local_csv")
            chooser.set_files({"name":s[2],"mimeType":"text/csv","buffer":s[5]},timeout=1900)
        if not same_doc():
            raise Rejected("committed_sort_import_navigated")
        return dict(key=s[4],sha256=s[3],sourceClass=s[6],sameDocument=True,
                    control=control,fileDelivered=not control,stamp=stamp,at=at)
    finally:
        target.dispose()
