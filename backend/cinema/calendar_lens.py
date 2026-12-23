"""A linked calendar date and actual day detail, from one native recording."""
from __future__ import annotations

from datetime import date
import re
from PIL import Image, ImageDraw

from backend.cinema.comparison_lens import NATIVE, _bbox_px, _crop, _ease, _record, _roi, _union_roi, _view
from backend.cinema.launch_art import _font

KIND = "native-calendar-day"
_HASH = re.compile(r"[a-f0-9]{64}")
_MATTE = (40, 40, 38)
_INK = (241, 230, 212)
_COPPER = (202, 154, 116)


def select(rows):
    if not isinstance(rows, (tuple, list)) or len(rows) != 2:
        return None
    if any(not isinstance(r, dict) or r.get("proved") is not True or r.get("mediaSource","") not in NATIVE
           or r.get("resultKind") != "native-calendar" for r in rows):
        return None
    a, b = rows
    name, sha = a.get("file"), a.get("hash")
    if (not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,96}\.clip", name)
            or not isinstance(sha, str) or not _HASH.fullmatch(sha)
            or (b.get("file"), b.get("hash")) != (name, sha)):
        return None
    spans = [r.get("sourceFrames") for r in rows]
    if (not all(isinstance(s, (list, tuple)) and len(s) == 2 and all(type(i) is int for i in s) for s in spans)
            or not 0 <= spans[0][0] < spans[0][1] <= spans[1][0] < spans[1][1]):
        return None
    surfaces = [r.get("surface") for r in rows]
    rois = [_roi(r.get("resultROI")) for r in rows]
    if not all(rois):
        return None
    for row, surface, roi, probe in zip(rows, surfaces, rois, ("calendar:commit", "calendar:day")):
        actions = row.get("actions")
        if (not isinstance(surface, dict) or surface.get("kind") != "native-calendar"
                or surface.get("scope") != "studio/calendar/v1" or surface.get("phase") != probe
                or surface.get("sameDocVerified") is not True
                or _roi(surface.get("resultROI")) != roi or not isinstance(actions, list) or not actions
                or not isinstance(actions[-1], dict)
                or (actions[-1].get("op"), actions[-1].get("probe")) != ("calendar_step", probe)):
            return None
    first, second = surfaces
    key, day = first.get("key"), first.get("date")
    signatures = [s.get(k) for s in surfaces for k in ("beforeSig", "afterSig")]
    header = _roi(second.get("headerROI"))
    if (not isinstance(day, str) or not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", day)
            or day != second.get("date") or not isinstance(key, str) or not key or key != second.get("key")
            or not all(isinstance(sig, str) and _HASH.fullmatch(sig) for sig in signatures)
            or signatures[1] != signatures[2] or second.get("linkedCommit") != signatures[1]
            or b.get("linkage") != "same_native_calendar_date_retained_event_for_readback" or not header):
        return None
    try:
        date.fromisoformat(day)
    except ValueError:
        return None
    before = _roi(first.get("nativeDayBeforeROI"))
    return dict(kind=KIND, rows=[0, 1], sourceFile=name, sourceSha256=sha, date=day, calendarKey=key,
                nativeResultROIs=[list(roi) for roi in rois], headerROI=list(header),
                nativeDayBeforeROI=list(before) if before else None)


def _background():
    base = Image.new("RGB", (1920, 1080), _MATTE)
    d = ImageDraw.Draw(base)
    d.line((92, 142, 1823, 142), fill=(97, 86, 74), width=1)
    d.text((93, 93), "CALENDAR", font=_font(26), fill=_COPPER, anchor="lt")
    return base


def _pane(base, clip, row, i, sample, aperture, roi=None, context=1., evidence=True, header=None):
    image, fr = clip.get(sample)
    iw, ih = image.size
    required = _union_roi(roi, header) if header else roi
    must = _bbox_px(required, image.size) if required else None
    if must:
        l, t, r, b = must
        center = ((l + r) / 2, (t + b) / 2)
        cw, ch = min(iw, (r - l) * context), min(ih, (b - t) * context)
    else:
        center = (iw / 2, ih / 2)
        cw, ch = iw, ih
    x, y, aw, ah = aperture
    aspect = cw / ch
    w = max(1, min(aw, round(ah * aspect)))
    h = max(1, min(ah, round(w / aspect)))
    rect = (x + (aw - w) // 2, y + (ah - h) // 2, w, h)
    crop = _crop(image.size, w / h, center, cw, must)
    role = "result" if evidence else "control"
    layer = _record(image, i, row, fr, crop, rect, 1., **{role: roi})
    if roi is not None and not layer[role + "ROI"]:
        raise ValueError("Complete native calendar region does not fit")
    header_layer = _record(image, i, row, fr, crop, rect, 1., result=header) if header else None
    if header_layer is not None and not header_layer["resultROI"]:
        raise ValueError("Complete native date heading does not fit")
    x, y, w, h = rect
    d = ImageDraw.Draw(base)
    d.rectangle((x - 5, y - 5, x + w + 5, y + h + 5), fill=(121, 97, 79))
    base.paste(_view(image, crop, rect), (x, y))
    return layer, header_layer


def opening(art, clips, rows, plan, u):
    if not plan or plan.get("kind") != KIND:
        raise ValueError("Expected verified date and matching day details")
    base = _background()
    slide = round(18 * (1 - _ease(u * 2.75)))
    roi = _roi(plan.get("nativeDayBeforeROI"))
    layer, _ = _pane(base, clips[0], rows[0], 0, 0, (734 + slide, 205, 1080, 692),
                     roi, context=2.25, evidence=False)
    d = ImageDraw.Draw(base)
    d.text((86, 394), "A day on", font=_font(101), fill=_INK, anchor="lt")
    d.text((86, 513), "the calendar.", font=_font(82), fill=_INK, anchor="lt")
    layer["sourceSample"]=0
    return base, dict(kind="native-calendar-opening", qualifiedForDecode=bool(layer.get("controlROI")), layers=[layer])


def closing(art, clips, rows, plan, u):
    if not plan or plan.get("kind") != KIND or len(clips) != 2 or len(rows) != 2:
        raise ValueError("Expected two verified states of one calendar date")
    base = _background()
    right = 810 + round(24 * (1 - _ease(u * 3.4)))
    slots = ((95, 224, 543, 560), (right, 224, 999, 560))
    panes = [_pane(base, clip, row, i, 1, slot, _roi(roi),
                   context=1.16 if i == 0 else 1.13, header=_roi(plan["headerROI"]) if i == 1 else None)
             for i, (clip, row, slot, roi) in enumerate(zip(clips, rows, slots, plan["nativeResultROIs"]))]
    layers = [p[0] for p in panes]
    if len(layers) != 2:
        raise ValueError("Expected both native calendar panes")
    a, b = (item["targetRect"] for item in layers)
    d = ImageDraw.Draw(base)
    for rect, label in zip((a, b), ("Marked date", "Details for that day")):
        d.text((rect[0], 867), label, font=_font(41), fill=_INK, anchor="lt")
    left, end = a[0] + a[2] + 27, b[0] - 27
    if left < end:
        d.line((left, 506, end, 506), fill=_COPPER, width=2)
        d.ellipse((left-3, 503, left+3, 509), fill=_COPPER)
        d.ellipse((end-3, 503, end+3, 509), fill=_COPPER)
    return base, dict(kind="native-calendar-day-comparison", qualifiedForDecode=a[0] + a[2] < b[0],
                      layers=layers, headerLayer=panes[1][1],
                      playOrder="recorded marked date beside its later native details")
