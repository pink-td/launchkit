"""A small, truthfully labelled flash-forward to verified native result pixels."""
from __future__ import annotations

import re

from PIL import Image, ImageChops, ImageDraw

from backend.cinema.comparison_lens import NATIVE, _bbox_px, _crop, _record, _roi, _union_roi, _view
from backend.cinema.launch_art import _font

KIND = "native-default-result-preview"
_SIZE = (1920, 1080)


def _binding(row):
    if (not isinstance(row, dict) or row.get("proved") is not True
            or row.get("mediaSource","") not in NATIVE):
        return None
    name, sha, frames = (row.get(k) for k in ("file", "hash", "sourceFrames"))
    if (not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,96}\.clip", name)
            or not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
            or not isinstance(frames, (tuple, list)) or len(frames) != 2
            or any(type(i) is not int for i in frames) or not 0 <= frames[0] < frames[1]):
        return None
    return name, sha, frames[0], frames[1]


def _safe_roi(raw):
    roi = _roi(raw)
    if roi:
        x, y, w, h = roi
        if x-w/2 >= -1e-8 and y-h/2 >= -1e-8 and x+w/2 <= 1+1e-8 and y+h/2 <= 1+1e-8:
            return roi
    return None


def _meaningful_delta(before, after, bounds):
    # The upstream proof establishes meaning. This is only a second pixel
    # gate: a no-change or near-identical JPEG cannot become its own teaser.
    b = tuple(round(float(p)) for p in bounds)
    if b[2] - b[0] < 3 or b[3] - b[1] < 3:
        return False
    changes = ImageChops.difference(before.crop(b).convert("RGB"), after.crop(b).convert("RGB"))
    r, g, v = changes.split()
    mask = ImageChops.lighter(ImageChops.lighter(r, g), v).point(lambda x: 255 if x >= 26 else 0)
    box = mask.getbbox()
    return bool(box and box[2] - box[0] >= 3 and box[3] - box[1] >= 3
                and mask.histogram()[255] >= max(10, min(96, (mask.width*mask.height)//220)))


def _placement(size, roi):
    iw, ih = size
    l, t, r, b = bounds = _bbox_px(roi, size)
    rw, rh = r-l, b-t
    if min(rw, rh) < 3:
        return None
    # Wide outcomes keep their left/right endpoints. A tiny result gets
    # surrounding authentic pixels for context, not a fabricated card.
    cw = min(iw, max(rw*1.13, min(iw*.37, 500), rh*1.1))
    ch = min(ih, max(rh*1.20, min(ih*.23, 240), cw*.34))
    factor = min(1712/cw, 870/ch, 2.65)
    dw, dh = round(cw*factor), round(ch*factor)
    if min(dw, dh) < 80:
        return None
    rect = ((1920-dw)//2, (1000-dh)//2, dw, dh)
    crop = _crop(size, dw/dh, ((l+r)/2, (t+b)/2), cw, bounds)
    if not (crop[0] <= l+1e-6 and crop[1] <= t+1e-6
            and crop[2] >= r-1e-6 and crop[3] >= b-1e-6):
        return None
    return crop, rect


def select(row, clip):
    """Bind to original endpoints already SHA-verified by the caller's ingest."""
    source = _binding(row)
    if not source or _binding(getattr(clip, "row", None)) != source:
        return None
    result = _safe_roi(row.get("resultROI"))
    if result is None:
        return None
    identity = None
    if row.get("identityVerified") is True:
        identity = _safe_roi(row.get("verifiedIdentityROI"))
        if identity is None:
            return None
    try:
        before, start = clip.get(0)
        after, settled = clip.get(1)
        if (start, settled) != source[2:] or before.size != after.size:
            return None
        if not _meaningful_delta(before, after, _bbox_px(result, after.size)):
            return None
        placement = _placement(after.size, _union_roi(result, identity))
        if not placement:
            return None
        crop, rect = placement
    except (ArithmeticError, TypeError, ValueError, OSError, KeyError):
        return None
    return dict(kind=KIND, sourceBinding=source, sourceSize=after.size, sourceResultROI=result,
                identityROI=identity, crop=crop, rect=rect)


def frame(clip, row, plan, u):
    """Hold the exact native sample. No artificial reevaluation or overlays."""
    source = _binding(row)
    if (not source or not plan or plan.get("kind") != KIND or plan.get("sourceBinding") != source
            or _binding(getattr(clip, "row", None)) != source
            or _safe_roi(row.get("resultROI")) != plan.get("sourceResultROI")):
        raise ValueError("Unbound native preview")
    image, fr = clip.get(1)
    if fr != source[3] or image.size != plan["sourceSize"]:
        raise ValueError("Native preview frame changed")
    crop, rect = plan["crop"], plan["rect"]
    result = plan["sourceResultROI"]
    layer = _record(image, 0, row, fr, crop, rect, 1., result=result)
    if not layer["resultROI"]:
        raise ValueError("Native preview failed to retain the proof region")
    identity = plan.get("identityROI")
    identity_layer = _record(image, 0, row, fr, crop, rect, 1., result=identity) if identity else None
    if identity_layer is not None and not identity_layer["resultROI"]:
        raise ValueError("Native preview lost the explicitly verified identity region")
    base = Image.new("RGB", _SIZE, (22, 25, 27))
    x, y, w, h = rect
    base.paste(_view(image, crop, rect), (x, y))
    source=row.get('surface') or {}
    label="Before cleanup: repeated rows" if (source.get('kind')=='native-data-reduction' and
             source.get('probe')=='import' and source.get('authoredDuplicatesVisible') is True) else "Result preview"
    ImageDraw.Draw(base).text((x, y + h + 21), label, font=_font(24),
                             fill=(220, 226, 225), anchor="lt")
    return base, dict(kind=KIND, qualifiedForDecode=True, layers=[layer], identityLayer=identity_layer)
