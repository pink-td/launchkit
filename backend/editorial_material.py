"""Local labelled still of one attributable upstream screenshot. Never a film."""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from backend import editorial_render as ed
from backend import evidence_reel as E
from backend.core import DATA
from tools.media_workspace import enough_for

SCHEMA = "launchkit.editorial-material/v1"
RECIPE = "editorial-licensed-reference/1"
LABEL = "Project documentation / No live interaction verified"
MAX_BYTES = 4 * 1024 * 1024
LABEL_ROI = (57, 24, 1015, 84)
CREDIT_ROI = (75, 1015, 1848, 1068)


class MaterialBlocked(ValueError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


def _require(condition, code):
    if not condition:
        raise MaterialBlocked(code)


def _package(did):
    _require(ed._valid(ed.DID,did), "invalid_editorial_material_task")
    return E.secure(DATA,"editorial-material",did)


def _digest(document):
    return ed._sha(json.dumps(document,ensure_ascii=True,separators=(",",":"),sort_keys=True).encode("ascii"))


def _key(did,repo,revision,archive_sha,asset):
    return {"recipe":RECIPE,"did":did,"repo":repo,"revision":revision,"archiveSha256":archive_sha,"asset":asset}


def _stamp_text(canvas,asset):
    """Use source-provided credit only; put full credit in the local receipt."""
    from PIL import ImageDraw,ImageFont
    draw=ImageDraw.Draw(canvas)
    draw.rectangle((75,1006,1850,1071),fill="#101820")
    font=ImageFont.load_default(size=25)
    author=asset['credit']
    label="Source image: "+author+" | "+asset['license']
    # Embedded Pillow font cannot promise faithful rendering of every language.
    # Do not transliterate or silently truncate the authorized credit itself.
    if not label.isascii() or draw.textlength(label,font=font)>1240:
        label="Source credit in receipt | "+asset['license']
    draw.text((84,1023),label,font=font,fill="#e7ede9")
    mark="REFERENCE STILL"
    draw.text((1831,1023),mark,font=font,anchor="ra",fill="#a2c8b9")
    return label,mark


def _verify(decoded,expected,result_roi,aspect):
    from PIL import Image
    with Image.open(decoded,formats=("JPEG",)) as im:
        _require(im.format=="JPEG" and im.size==ed.CANVAS and getattr(im,"n_frames",1)==1
                 and set(im.info).issubset({"jfif","jfif_version","jfif_unit","jfif_density"}),
                 "editorial_material_invalid_stripped_jpeg")
        actual=im.convert("RGB")
    x,y,X,Y=result_roi
    _require(abs((X-x)/(Y-y)/aspect-1)<.012, "editorial_material_source_aspect_changed")
    checked=[]
    for name,roi,budget,dims in (("original-image",result_roi,4.5,(112,72)),
                                  ("disclosure",LABEL_ROI,3.8,(192,30)),
                                  ("attribution",CREDIT_ROI,3.8,(192,30))):
        a=ed._thumb(actual.crop(roi),dims);b=ed._thumb(expected.crop(roi),dims)
        loss=ed._error(a,b)
        _require(loss<=budget,"editorial_material_decoded_label_or_image_mismatch")
        checked.append({"role":name,"decodedPatchSha256":ed._sha(a),"expectedPatchSha256":ed._sha(b),
                        "rgbMeanError":round(loss,4),"pixelROI":list(roi)})
    # A global still-wide average could conceal a wrong detail. Check each
    # quadrant of the uncropped native raster independently as well.
    cx,cy=(x+X)//2,(y+Y)//2
    for box in ((x,y,cx,cy),(cx,y,X,cy),(x,cy,cx,Y),(cx,cy,X,Y)):
        _require(ed._error(ed._thumb(actual.crop(box)),ed._thumb(expected.crop(box)))<=6.1,
                 "editorial_material_decoded_source_corner_mismatch")
    return checked


def _manifest(did,where):
    m=E.read(E.secure(where,"review.json"),maxsize=24000)
    f=E.secure(where,"poster.jpg")
    _require(isinstance(m,dict) and m.get('schema')==SCHEMA and m.get('did')==did
             and m.get('status')=='licensed_still' and m.get('kind')=='documented-source-image'
             and m.get('disclosure')==LABEL and m.get('publicationReviewRequired') is True and
             all(m.get(k) is False for k in ('filmPass','nativeProof','releaseApproved','commerciallyApproved')) and
             ed._valid(ed.REPO,m.get('repo')) and ed._valid(ed.HEX40,m.get('revision')) and
             ed._valid(ed.HEX64,m.get('archiveSha256')) and ed._valid(ed.HEX64,m.get('posterSha256')) and
             (m.get('width'),m.get('height'))==ed.CANVAS and isinstance(m.get('asset'),dict) and
             ed._valid(ed.HEX64,m['asset'].get('sha256')) and m.get('recipeSha256')==
             _digest(_key(did,m['repo'],m['revision'],m['archiveSha256'],m['asset'])) and
             f.is_file() and 1024<=f.stat().st_size<=MAX_BYTES and f.stat().st_size==m.get('bytes') and
             E.sha(f)==m['posterSha256'],"editorial_material_receipt_or_poster_mismatch")
    return m


def media_path(did,name):
    """Never resolve a source-image path or return untrusted original bytes."""
    _require(name in ("poster.jpg","review.json"),"editorial_material_media_not_found")
    try:
        parent=_package(did)
        _manifest(did,parent)
        return E.secure(parent,name)
    except MaterialBlocked:
        raise
    except (ValueError,OSError,TypeError) as exc:
        raise MaterialBlocked("editorial_material_media_not_found") from exc


def publish(discovery,*,did):
    """Publish one captioned reference from already scoped, retained discovery."""
    try:
        dst=_package(did)
        receipt,items=ed._draft(discovery,min_assets=1)
        asset,data=items[0]
        primary=_key(did,receipt['repo'],receipt['revision'],receipt['archiveSha256'],asset)
        recipe=_digest(primary)
        if dst.exists():
            old=_manifest(did,dst)
            _require(old['recipeSha256']==recipe,"editorial_material_existing_identity_mismatch")
            return old
        enough_for(dst,12*1024*1024)
        base=E.secure(DATA,"editorial-material")
        base.mkdir(exist_ok=True)
        E.secure(DATA,"editorial-material")
        frame,source=ed._frame(receipt['repo'],1,1,asset,data)
        credit,mark=_stamp_text(frame,asset)
        with tempfile.TemporaryDirectory(dir=base,prefix=".source-still-") as scratch:
            scratch=E.secure(base,Path(scratch).name)
            bundle=E.secure(scratch,"publish")
            bundle.mkdir()
            f=E.secure(bundle,"poster.jpg")
            # Fresh RGB matte: re-encode our display frame only; source metadata
            # and original compressed asset are never copied into delivery.
            frame.save(f,format="JPEG",quality=93,optimize=True,subsampling=0)
            _require(1024<=f.stat().st_size<=MAX_BYTES,"editorial_material_final_size")
            checks=_verify(f,frame,source,asset['width']/asset['height'])
            out={**primary,"schema":SCHEMA,"status":"licensed_still","kind":"documented-source-image",
                 "disclosure":LABEL,"onImageCredit":credit,"onImageType":mark,
                 "posterSha256":E.sha(f),"width":ed.CANVAS[0],"height":ed.CANVAS[1],
                 "bytes":f.stat().st_size,"recipeSha256":recipe,"checks":checks,
                 "uncropped":True,"sourceAspectRatio":asset['width']/asset['height'],
                 "filmPass":False,"nativeProof":False,"releaseApproved":False,
                 "commerciallyApproved":False,"publicationReviewRequired":True}
            E.secure(bundle,"review.json").write_text(
                json.dumps(out,ensure_ascii=True,indent=2,sort_keys=True),encoding="utf8")
            _manifest(did,bundle)
            _require(not dst.exists(),"editorial_material_output_collision")
            bundle.rename(dst)
            return out
    except MaterialBlocked:
        raise
    except ed.EditorialBlocked as exc:
        raise MaterialBlocked(exc.code) from exc
    except (ValueError,OSError,TypeError,KeyError,IndexError) as exc:
        raise MaterialBlocked("editorial_material_source_or_delivery_unavailable") from exc
