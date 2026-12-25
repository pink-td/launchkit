"""A silent, still-only excerpt of one proven action, never a complete workflow."""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import tempfile
from pathlib import Path
from zipfile import ZipFile

from backend import editorial_render as ed
from backend import evidence_reel as E
from backend.core import DATA, ROOT
from tools.job_storage import allowed_archive, allowed_job, archive_path, job_dir
from tools.media_workspace import enough_for
from tools.preview_contract import selected
from tools.source_archive_reference import reference, read_owned

SCHEMA = "launchkit.partial-native-preview.v1"
RECIPE = "native-action-stills/1"
LABEL = "Verified action excerpt / Full workflow not verified"
WORKFLOW_STAGES = frozenset(("result", "capture", "director", "edit", "screening"))
# Only specific native state contracts. Free-text changes and generic pixels
# cannot become a partial preview, even after an earlier worker said verified.
STRUCTURED = frozenset((
    "native-table-sort", "native-table-import", "native-merge-grid",
    "native-document-title-preview", "native-rich-heading-preview",
    "native-typing-completion", "native-field", "native-timer-transport",
    "native-calendar-day", "native-quiz-progression", "native-filtered-collection",
    "native-collection-filter", "native-data-reduction", "native-box-shadow", "native-local-keypad",
    "native-dated-record",
))
JPEG_LIMIT = 3500 * 1024
NATIVE_SIZE = (1600, 1000)


class PartialBlocked(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _valid(rex, value):
    return isinstance(value, str) and rex.fullmatch(value) is not None


def _require(condition, code):
    if not condition:
        raise PartialBlocked(code)


def _package(did):
    _require(_valid(ed.DID, did), "invalid_partial_task")
    return E.secure(DATA, "partial-native-preview", did)


def _required_state(doc, did):
    _require(
        isinstance(doc, dict) and doc.get("schema") == "studio/public-github-diagnosis/v1"
        and doc.get("id") == did and doc.get("sourceClass") == "public-github"
        and doc.get("status") in ("failed", "partial") and doc.get("stage") in WORKFLOW_STAGES
        and doc.get("singleActionVerified") is True and doc.get("filmPass") is False
        and not doc.get("nativeCandidate") and not doc.get("stagedCandidate")
        and not doc.get("authorRelease") and not doc.get("sourceArchiveSha256")
        and _valid(ed.REPO, doc.get("repo")) and _valid(ed.HEX40, doc.get("revision"))
        and _valid(ed.HEX64, doc.get("archiveSha256"))
        and _valid(ed.HEX64, doc.get("receiptSha256"))
        and _valid(ed.HEX64, doc.get("runnerSha256"))
        and doc.get("officialSource") ==
        "https://codeload.github.com/"+doc["repo"]+"/zip/"+doc["revision"],
        "no_partial_verified_public_action",
    )


def _certify(did, doc, root, archive):
    _required_state(doc, did)
    _require(allowed_job(root, did) and allowed_archive(archive) and archive.is_file()
             and archive.stat().st_size <= 96_000_000 and E.sha(archive) == doc["archiveSha256"],
             "partial_fixed_archive_mismatch")
    trial_file = E.secure(root, "trial.json")
    trial = E.read(trial_file)
    _require(E.sha(trial_file) == doc["receiptSha256"] and isinstance(trial, dict)
             and trial.get("schema") == "launchkit.offline_trial/v1"
             and trial.get("repo") == doc["repo"] and trial.get("revision") == doc["revision"]
             and trial.get("archiveSha256") == doc["archiveSha256"] and trial.get("runId") == did
             and trial.get("status") == "verified" and trial.get("failureStage") is None
             and trial.get("reason") == "repeatable_visible_result" and trial.get("filmPass") is False
             and trial.get("offline") is True and trial.get("runnerSha256") == doc["runnerSha256"],
             "partial_trial_identity_unverified")
    health = selected(trial, doc["archiveSha256"], need_action=True)
    _require(health and health == doc.get("previewHealth"), "partial_preview_health_unproven")

    entries = trial.get("runs")
    _require(isinstance(entries, list), "partial_entry_table_invalid")
    groups = [g for g in entries if isinstance(g, dict) and g.get("entry")==health["entry"]
              and g.get("previewHealth")=={k:v for k,v in health.items() if k != "archiveSha256"}]
    _require(len(groups)==1, "partial_verified_entry_ambiguous")
    good = [a["take"] for a in groups[0].get("attempts", [])
            if isinstance(a, dict) and a.get("reason")=="repeatable_visible_result"
            and a.get("stage")=="verified" and type(a.get("take")) is int]
    takes = E.read(E.secure(root, "takes.json"), 128000)
    evidence = trial.get("evidence")
    _require(isinstance(takes, list) and isinstance(evidence, list)
             and 1 <= len(evidence) == len(takes) <= 2
             and len(set(good))==len(takes) and len(good)==len(takes),
             "partial_evidence_table_invalid")
    return health, [(row, proof) for i,(row,proof) in enumerate(zip(takes,evidence))
                    if isinstance(row,dict) and row.get("id")==i and i in good
                    and isinstance(proof,dict)]


def _coords(area):
    _require(isinstance(area, list) and len(area)==4 and all(
        type(v) in (int,float) and math.isfinite(v) and 0 <= v <= 1 for v in area),
        "partial_native_roi_missing")
    x,y,w,h = area
    _require(.012<=w<=1 and .012<=h<=1 and x-w/2>=-0.002 and y-h/2>=-0.002
             and x+w/2<=1.002 and y+h/2<=1.002, "partial_native_roi_missing")
    return (max(0,round((x-w/2)*NATIVE_SIZE[0])), max(0,round((y-h/2)*NATIVE_SIZE[1])),
            min(NATIVE_SIZE[0],round((x+w/2)*NATIVE_SIZE[0])),
            min(NATIVE_SIZE[1],round((y+h/2)*NATIVE_SIZE[1])))


def _jpeg(data):
    from PIL import Image
    _require(isinstance(data,bytes) and 200<=len(data)<=JPEG_LIMIT, "partial_native_jpeg_limits")
    with Image.open(io.BytesIO(data), formats=("JPEG",)) as im:
        _require(im.size==NATIVE_SIZE and getattr(im,"n_frames",1)==1, "partial_native_frame_dimensions")
        return im.convert("RGB")


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _relative_visual(before, control, after, replay, area):
    # Result equality is tested only in the original ROI, not overall page
    # chrome (which can differ across independent browser profiles).
    crops = [ed._thumb(i.crop(area), (96,64)) for i in (before, control, after, replay)]
    initial, absent, got, duplicate = crops
    raw_delta = ed._error(initial, got)
    cold_delta = ed._error(absent, duplicate)
    quiet = ed._error(initial, absent)
    positive = ed._error(got,duplicate)
    # A whole-ROI mean can hide a single different original row/value.
    # Independently check overlapping small windows wherever changes are
    # visible; ordinary JPEG differences are much smaller than a moved edge.
    max_local = 0.
    for y in range(0, 57, 4):
        for x in range(0, 89, 4):
            indices = [[3*(r*96+x),3*(r*96+x+8)] for r in range(y,y+8)]
            mismatch = sum(sum(abs(a-b) for a,b in zip(got[lo:hi],duplicate[lo:hi]))
                           for lo,hi in indices)/192.
            max_local = max(max_local,mismatch)
    _require(
        min(raw_delta,cold_delta)>=0.65 and max(quiet,positive)<=7.2 and max_local<=9.2
        and min(raw_delta,cold_delta)>=1.45*max(quiet,positive,0.25), "partial_native_roi_contrast_unverified")
    return {"originalChange":round(raw_delta,4),"independentChange":round(cold_delta,4),
            "negativeVsBefore":round(quiet,4),"replayVsResult":round(positive,4),
            "worstReplayPatchMeanError":round(max_local,4)}


def _dated_excerpt_cells(row, proof, area):
    """Keep exactly the synthetic date/value pair, never surrounding records."""
    from tools import native_dated_form as form
    from tools import native_dated_record_proof as dated
    s = proof["surface"]
    _require(
        s.get("scope")==dated.SCOPE and isinstance(s.get("key"),str) and dated.M.KEY.fullmatch(s["key"])
        and isinstance(s.get("datedFormKey"),str) and form.KEY.fullmatch(s["datedFormKey"])
        and s.get("syntheticInputs") is True and s.get("associationOnly") is True
        and s.get("literalText") is False and dated._tuple(s) is not None
        and row.get("op")=="dated_record" and row.get("value") in form.PROBES
        and proof.get("independentReplays")==2 and proof.get("hoverUnchanged") is True
        and s.get("resultROI")==proof.get("targetROI")
        and s["beforeSig"]==dated._sig({"key":s["key"],"rows":[]})
        and s["afterSig"]==dated._sig({"key":s["key"],"rows":[s]}),
        "partial_dated_synthetic_identity_unverified")
    cells=[_coords(s.get(k)) for k in ("dateROI","valueROI")]
    row_area=_coords(s.get("rowROI"))
    def contains(a,b):
        return a[0]<=b[0]<b[2]<=a[2] and a[1]<=b[1]<b[3]<=a[3]
    # Keep two disjoint cell crops on one line. A union could expose
    # unrelated cells (notes/identity) between the date and the value.
    _require(contains(row_area,area) and all(contains(area,c) for c in cells)
             and (cells[0][2]<=cells[1][0] or cells[1][2]<=cells[0][0])
             and abs(cells[0][1]-cells[1][1])<=4
             and all(10<=b[3]-b[1]<=40 and 18<=b[2]-b[0]<=200 for b in cells),
             "partial_dated_cells_unverified")
    return cells


def _take(root, row, proof):
    surface = proof.get("surface")
    structured = surface.get("kind") if isinstance(surface, dict) else None
    _require(
        isinstance(structured,str) and structured in STRUCTURED
        and all(isinstance(surface.get(k),str) and 1<=len(surface[k])<=260 for k in ("beforeSig","afterSig"))
        and surface["beforeSig"]!=surface["afterSig"] and row.get("nativeSurface")==surface
        and type(row.get("id")) is int and row.get("proved") is True
        and row.get("op") not in ("hover","focus")
        and isinstance(proof.get("matched"),list) and 1<=len(proof["matched"])<=8
        and all(isinstance(v,str) and 0<len(v)<=320 for v in proof["matched"])
        and row.get("after") == " | ".join(proof["matched"])
        and type(proof.get("pixels")) is int and 19<=proof["pixels"] and row.get("pixels")==proof["pixels"],
        "partial_no_structured_business_result",
    )
    take = f"take{row['id']:02d}"
    _require(proof.get("file")==row.get("file")==take+".clip"
             and _valid(ed.HEX64, proof.get("sha256")) and proof["sha256"]==row.get("hash")
             and row.get("capture")==proof.get("capture")
             and proof.get("capture") in ("sampled_result","screencast_and_samples"),
             "partial_clip_identity_mismatch")
    area = _coords(proof.get("targetROI") or proof.get("region"))
    cells = _dated_excerpt_cells(row,proof,area) if structured=="native-dated-record" else None
    _require(row.get("nativeTargetROI")==(proof.get("targetROI") or proof.get("region"))
             and row.get("effect") == proof.get("region"), "partial_clip_result_roi_mismatch")
    E.valid_row(root, row)
    with ZipFile(E.secure(root,take+".clip")) as bundle:
        _require(all(item.compress_type==0 and 200<=item.file_size<=JPEG_LIMIT
                     for item in bundle.infolist()), "partial_clip_frame_limits")
        first = bundle.read("0.jpg")
        last = bundle.read(str(len(row["times"])-1)+".jpg")
    witnesses = proof.get("negativeAndReplay")
    _require(isinstance(witnesses,dict), "partial_cold_witness_missing")
    data, hashes = [first,last], {"before":_sha(first),"result":_sha(last)}
    for role in ("control","replay"):
        item = witnesses.get(role)
        name = take+"-"+role+".jpg"
        _require(isinstance(item,dict) and item.get("file")==name and _valid(ed.HEX64,item.get("sha256")),
                 "partial_cold_witness_identity_mismatch")
        p = E.secure(root,name)
        _require(p.is_file() and 200<=p.stat().st_size<=JPEG_LIMIT, "partial_cold_witness_missing")
        img = p.read_bytes()
        _require(_sha(img)==item["sha256"],"partial_cold_witness_sha_mismatch")
        data.append(img)
        hashes[role]=item["sha256"]
    _require(hashes["before"]!=hashes["result"] and hashes["control"]!=hashes["result"],
             "partial_cold_witness_no_distinct_business_result")
    before,after,control,replay = [_jpeg(raw) for raw in data]
    contrast = _relative_visual(before,control,after,replay,area)
    evidence = {"takeId":row["id"],"takeSha256":row["hash"],"resultKind":structured,
                "sourceFrames":hashes,"nativeROI":area,"sourceContrast":contrast}
    if cells:
        evidence["syntheticDateValueCells"]=cells
        evidence["retainedContext"]="two-original-cells-only"
    return before,after,area,evidence


def _dated_frame(original, cells, index):
    from PIL import Image,ImageDraw,ImageFont,ImageOps
    frame=Image.new("RGB",ed.CANVAS,"#11191f")
    draw=ImageDraw.Draw(frame)
    draw.text((85,56),LABEL,font=ImageFont.load_default(size=40),fill="#f1f7f7")
    draw.text((85,130),("Before recording the sample" if not index else "After recording the sample")+
              " / Original synthetic cells only",font=ImageFont.load_default(size=31),fill="#cce0e4")
    shown=[]
    for i,(rect,label) in enumerate(zip(cells,("DATE","SYNTHETIC READING"))):
        x0=85+i*920
        draw.text((x0,338),label,font=ImageFont.load_default(size=28),fill="#9fccc8")
        tile=ImageOps.contain(original.crop(rect),(820,202),Image.Resampling.LANCZOS)
        x=x0+(820-tile.width)//2;y=466+(202-tile.height)//2
        draw.rectangle((x-2,y-2,x+tile.width+1,y+tile.height+1),fill="#69d5cc")
        frame.paste(tile,(x,y))
        shown.append((x,y,x+tile.width,y+tile.height))
    draw.text((85,972),"Saved stills / No full workflow or surrounding history shown",
              font=ImageFont.load_default(size=26),fill="#dce8eb")
    return frame,tuple(fn(p[i] for p in shown) for i,fn in enumerate((min,min,max,max)))


def _frame(before, after, area, index, *, cells=None):
    if cells is not None:
        return _dated_frame((before,after)[index],cells,index)
    from PIL import Image,ImageDraw,ImageFont,ImageOps
    RGB = "#11191f"
    frame = Image.new("RGB",ed.CANVAS,RGB)
    draw = ImageDraw.Draw(frame)
    draw.text((85,32),LABEL,font=ImageFont.load_default(size=34),fill="#f1f7f7")
    caption = ("Observed before the action","Observed result after the action")[index]
    draw.text((85,1019), caption+"  /  Two saved stills",font=ImageFont.load_default(size=26),fill="#dce8eb")
    original = (before,after)[index]
    # Identical native viewport and result crop in both shots. The viewport is
    # context; entire original result ROI (not a reconstructed view) dominates.
    view = ImageOps.contain(original,(808,760),Image.Resampling.LANCZOS)
    v = (80,136+(780-view.height)//2)
    frame.paste(view,v)
    x0,y0,x1,y1 = area
    crop = original.crop(area)
    enlarged = ImageOps.contain(crop,(884,755),Image.Resampling.LANCZOS)
    x,y = 952+(884-enlarged.width)//2, 140+(755-enlarged.height)//2
    rect = (x,y,x+enlarged.width,y+enlarged.height)
    draw.rectangle((x-2,y-2,rect[2]+1,rect[3]+1),fill="#69d5cc")
    frame.paste(enlarged,(x,y))
    draw.text((1392,936),"ORIGINAL RESULT AREA",font=ImageFont.load_default(size=22),anchor="ma",fill="#9fccc8")
    return frame,rect


def _verified_manifest(out,did):
    p,f = E.secure(out,"review.json"),E.secure(out,"film.mp4")
    doc = E.read(p,32768)
    _require(isinstance(doc,dict) and doc.get("schema")==SCHEMA and doc.get("did")==did
             and doc.get("status")=="partial_action_stills" and doc.get("audio")=="none"
             and doc.get("kind")=="native-action-stills" and doc.get("motionVerified") is False
             and doc.get("nativeActionExcerptVerified") is True
             and all(doc.get(k) is False for k in ("filmPass","fullWorkflowVerified","releaseApproved","commerciallyApproved"))
             and _valid(ed.HEX64,doc.get("receiptSha256")) and _valid(ed.HEX64,doc.get("recipeSha256"))
             and _valid(ed.HEX64,doc.get("filmSha256")) and f.is_file()
             and 1024<=f.stat().st_size<ed.LIMIT and f.stat().st_size==doc.get("bytes")
             and E.sha(f)==doc["filmSha256"],"partial_media_receipt_mismatch")
    return doc


def media_path(did,name):
    _require(name in ("film.mp4","review.json"),"partial_media_not_found")
    try:
        out = _package(did)
        _verified_manifest(out,did)
        return E.secure(out,name)
    except PartialBlocked:
        raise
    except (TypeError,ValueError,OSError) as exc:
        raise PartialBlocked("partial_media_not_found") from exc


def _render(did,doc,root,archive):
    out = _package(did)
    health, available = _certify(did,doc,root,archive)
    for row,proof in available:
        try:
            source = _take(root,row,proof)
            break
        except (PartialBlocked, ValueError, OSError, KeyError, TypeError, SyntaxError):
            pass
    else:
        raise PartialBlocked("partial_no_bound_native_business_stills")
    before,after,area,proof = source
    key = {"recipe":RECIPE,"did":did,"repo":doc["repo"],"revision":doc["revision"],
           "archiveSha256":doc["archiveSha256"],"receiptSha256":doc["receiptSha256"],
           "proof":proof,"entry":health["entry"],
           "sourceURL":f"https://github.com/{doc['repo']}/tree/{doc['revision']}",
           "previewHealth":health}
    recipe = _sha(json.dumps(key,sort_keys=True,ensure_ascii=True).encode())
    if out.exists():
        rec = _verified_manifest(out,did)
        _require(rec["recipeSha256"]==recipe,"partial_media_identity_mismatch")
        return rec
    enough_for(out,72*1024*1024)
    out.parent.mkdir(exist_ok=True)
    E.secure(DATA,"partial-native-preview")
    with tempfile.TemporaryDirectory(dir=out.parent,prefix=".partial-native-") as d:
        tmp = E.secure(out.parent,Path(d).name)
        scenes = []
        for i,tag in enumerate(("before","result")):
            image,roi = _frame(before,after,area,i,cells=proof.get("syntheticDateValueCells"))
            image.save(E.secure(tmp,f"shot-{i+1:02d}.png"),format="PNG",compress_level=1)
            scenes.append((image,roi,{"sha256":proof["sourceFrames"][tag]}))
        film,duration,checks = ed._encode(tmp,scenes)
        manifest = {**key,"schema":SCHEMA,"kind":"native-action-stills","status":"partial_action_stills",
                    "disclosure":LABEL,"nativeActionExcerptVerified":True,"motionVerified":False,
                    "filmPass":False,"fullWorkflowVerified":False,"releaseApproved":False,
                    "commerciallyApproved":False,"publicationReviewRequired":True,"audio":"none",
                    "duration":duration,"checks":checks,"bytes":film.stat().st_size,
                    "filmSha256":E.sha(film),"recipeSha256":recipe}
        package = E.secure(tmp,"publish")
        package.mkdir()
        film.rename(E.secure(package,"film.mp4"))
        E.secure(package,"review.json").write_text(json.dumps(manifest,sort_keys=True,indent=2),encoding="utf-8")
        _verified_manifest(package,did)
        _require(not out.exists(),"partial_media_output_collision")
        package.rename(out)
        return manifest


def render(did):
    """Load only a known public fixed GitHub task; no API accepts foreign paths."""
    _package(did)
    try:
        doc = E.read(E.secure(DATA,"diagnoses",did+".json"),400000)
        _required_state(doc,did)
        try:
            name, owned = reference(doc,did,implicit_shared=True)
        except ValueError:
            raise PartialBlocked("partial_fixed_archive_path_mismatch") from None
        if owned:
            archive, _, _ = read_owned(ROOT,doc,did)
            _require(archive_path(name)==archive, "partial_fixed_archive_path_mismatch")
        else:
            archive = archive_path(name)
        return _render(did,doc,job_dir(did),archive)
    except PartialBlocked:
        raise
    except ed.EditorialBlocked as exc:
        raise PartialBlocked(exc.code) from exc
    except (ValueError,OSError,TypeError,KeyError) as exc:
        raise PartialBlocked("partial_source_or_local_delivery_unavailable") from exc
