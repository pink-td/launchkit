"""A proof-led paper gallery for one verified native raster transformation."""
from __future__ import annotations

import re
from PIL import Image, ImageDraw

from backend.cinema.comparison_lens import NATIVE, _bbox_px, _crop, _ease, _record, _roi, _view
from backend.cinema.launch_art import _font
from tools.local_image_sample import SHA256

KIND = "native-raster-grayscale"
BRIGHTNESS = "native-raster-brightness"
KINDS = (KIND, BRIGHTNESS)
_HASH = re.compile(r"[a-f0-9]{64}")
_INK = (47, 44, 45)
_QUIET = (115, 104, 103)
_PAPER = (244, 237, 224)
_EFFECTS = {"raster:grayscale": KIND, "raster:brightness": BRIGHTNESS}


def _visible_roi(surface):
    box = surface.get("visibleAssetRect")
    if (not isinstance(box, (tuple, list)) or len(box) != 4
            or not all(type(n) in (int, float) for n in box)):
        return None
    x, y, w, h = box
    # Producer records native CSS pixels in the fixed 1600×1000 capture viewport.
    return _roi(((x + w / 2) / 1600, (y + h / 2) / 1000, w / 1600, h / 1000))


def select(rows):
    if not isinstance(rows, (list, tuple)) or len(rows) != 2:
        return None
    if any(not isinstance(r, dict) or r.get("proved") is not True or r.get("mediaSource","") not in NATIVE
           or r.get("resultKind") != "native-raster" for r in rows):
        return None
    first, second = rows
    name, sha = first.get("file"), first.get("hash")
    if (not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,96}\.clip", name)
            or not isinstance(sha, str) or not _HASH.fullmatch(sha)
            or (second.get("file"), second.get("hash")) != (name, sha)):
        return None
    spans = [r.get("sourceFrames") for r in rows]
    if (not all(isinstance(span, (tuple, list)) and len(span) == 2 and all(type(i) is int for i in span)
                for span in spans) or not 0 <= spans[0][0] < spans[0][1] <= spans[1][0] < spans[1][1]):
        return None
    surfaces = [r.get("surface") for r in rows]
    effect=(surfaces[1] or {}).get("phase") if isinstance(surfaces[1],dict) else None
    if effect not in _EFFECTS or (effect=="raster:brightness" and
       surfaces[1].get("brightnessControl")!="native-range-100-to-80"):return None
    for row, surface, phase in zip(rows, surfaces, ("raster:import",effect)):
        acts = row.get("actions")
        if (not isinstance(surface, dict) or surface.get("kind") != "native-raster"
                or surface.get("scope") != "synthetic-raster-affine-v1" or surface.get("phase") != phase
                or surface.get("assetSha256") != SHA256 or surface.get("blankMarginsOnly") is not True
                or not isinstance(acts, list) or not acts or not isinstance(acts[-1], dict)
                or (acts[-1].get("op"), acts[-1].get("probe")) != ("raster_scene", phase)):
            return None
    a, b = surfaces
    key = a.get("key")
    signatures = [s.get(k) for s in surfaces for k in ("beforeSig", "afterSig")]
    if (not isinstance(key, str) or not key or b.get("key") != key
            or not a.get("size") or a["size"] != b.get("size")
            or not a.get("documentStamp") or a["documentStamp"] != b.get("documentStamp")
            or not all(isinstance(s, str) and _HASH.fullmatch(s) for s in signatures)
            or signatures[1] != signatures[2] or len({signatures[0], signatures[1], signatures[3]}) != 3
            or second.get("linkage") != "same_native_imported_image_changed_in_place"):
        return None
    rois = [_roi(r.get("resultROI")) for r in rows]
    if not all(rois) or any(_visible_roi(s) != roi for s, roi in zip(surfaces, rois)):
        return None
    return dict(kind=_EFFECTS[effect], effect=effect, rows=[0, 1], sourceFile=name, sourceSha256=sha,
                nativeResultROIs=[list(roi) for roi in rois], assetSha256=SHA256, rasterKey=key)


def _paper():
    im = Image.new("RGB", (1920, 1080), _PAPER)
    draw = ImageDraw.Draw(im)
    draw.line((88, 146, 1832, 146), fill=(191, 174, 157), width=1)
    draw.line((88, 986, 1832, 986), fill=(191, 174, 157), width=1)
    return im


def _pane(base, clip, row, index, slot, roi):
    im, fr = clip.get(1)
    x0, y0, x1, y1 = bounds = _bbox_px(roi, im.size)
    ox, oy, ow, oh = slot
    aspect = (x1 - x0) / (y1 - y0)
    w = max(1, min(ow, round(oh * aspect)))
    h = max(1, min(oh, round(w / aspect)))
    rect = (ox + (ow - w) // 2, oy + (oh - h) // 2, w, h)
    crop = _crop(im.size, w / h, ((x0 + x1) / 2, (y0 + y1) / 2), (x1 - x0) * 1.012, bounds)
    layer = _record(im, index, row, fr, crop, rect, 1., result=roi)
    if not layer["resultROI"]:
        raise ValueError("Full verified visible raster does not fit the viewport")
    x, y, w, h = rect
    d = ImageDraw.Draw(base)
    d.rectangle((x - 5, y - 5, x + w + 13, y + h + 15), fill=(214, 199, 183))
    d.rectangle((x - 5, y - 5, x + w + 5, y + h + 5), fill=(255, 250, 241))
    base.paste(_view(im, crop, rect), (x, y))
    return layer


def opening(art, clips, rows, plan, u):
    if not plan or plan.get("kind") not in KINDS:
        raise ValueError("Expected a verified raster pair")
    base = _paper()
    z = _ease(u)
    roi = _roi(plan["nativeResultROIs"][0])
    layer = _pane(base, clips[0], rows[0], 0, (790 + round(20 * (1 - z)), 191, 970, 728), roi)
    d = ImageDraw.Draw(base)
    d.text((90, 102), "COLOR STUDY   /   01", font=_font(24), fill=_QUIET, anchor="lt")
    d.text((85, 386), "A study in", font=_font(99), fill=_INK, anchor="lt")
    d.text((85, 507), "tone.", font=_font(128), fill=_INK, anchor="lt")
    d.text((91, 720), "Built-in artwork", font=_font(32), fill=_QUIET, anchor="lt")
    return base, dict(kind="native-raster-color-opening", qualifiedForDecode=bool(layer.get("resultROI")), layers=[layer])


def closing(art, clips, rows, plan, u):
    if not plan or plan.get("kind") not in KINDS:
        raise ValueError("Expected a verified raster pair")
    base = _paper()
    if len(clips)!=2 or len(rows)!=2 or not 0<=u<=1.0:
        raise ValueError("Expected both native raster panes")
    travel = _ease((u-.045)/.45)
    reveal = _ease((u-.30)/.33)
    def slide(start,stop,v):
        return tuple(round(a+(b-a)*v) for a,b in zip(start,stop))
    # Follow the already-recorded result, rather than freezing on two cards.
    # Only enlargement and placement of original pixels change. Both final
    # panes stop by .63, so the encoder can sample a comfortable still hold.
    right = slide((408,153,1104,670),(1008,209,820,598),travel)
    left = slide((136,257,560,450),(91,209,820,598),reveal) if u>=.30 else None
    if left and left[0]+left[2]+30>=right[0]:
        raise ValueError("Raster result and original views overlap")
    d = ImageDraw.Draw(base)
    d.text((90,102),"NATIVE IMAGE RESULT" if u<.30 else "SAME IMAGE  /  BEFORE AND AFTER",
           font=_font(24),fill=_QUIET,anchor="lt")
    layers=[]
    title="Lower brightness" if plan.get("kind")==BRIGHTNESS else "Grayscale"
    panes=([(0,left,"Original","Built-in artwork")] if left else [])+[(1,right,title,"Recorded in the app")]
    for i,slot,headline,description in panes:
        layer=_pane(base,clips[i],rows[i],i,slot,_roi(plan["nativeResultROIs"][i]))
        if layer["sourceFrame"]!=rows[i]["sourceFrames"][1] or layer.get("sourceSha256")!=rows[i]["hash"]:
            raise ValueError("Raster close-up must use the exact recorded outcome")
        layers.append(layer)
        x=slot[0]; d=ImageDraw.Draw(base)
        d.text((x,860),f"{i+1:02}",font=_font(23),fill=_QUIET,anchor="lt")
        d.text((x+48,846),headline,font=_font(49),fill=_INK,anchor="lt")
        d.text((x+48,913),description,font=_font(25),fill=_QUIET,anchor="lt")
    comparable=(len(layers)==2 and layers[0]["targetRect"][0]+layers[0]["targetRect"][2]<layers[1]["targetRect"][0])
    return base, dict(kind="native-raster-proof-comparison",qualifiedForDecode=comparable,
                      layers=layers, cameraPhase="result-close-up" if not left else "comparison-settle" if u<.63 else "comparison-hold",
                      playOrder="verified adjustment close-up, then original recorded artwork and the same adjusted image")
