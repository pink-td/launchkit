"""Editorial lenses for two connected, already-proved native board states."""
from __future__ import annotations

import re

from PIL import ImageDraw

from backend.cinema.comparison_lens import NATIVE, _bbox_px, _crop, _ease, _record, _roi
from backend.cinema.launch_art import _font, _plate, _rgbmix, _surface

_PHASES = ("board:reveal", "board:turn")
_HASH = re.compile(r"[0-9a-f]{64}")


def select(rows):
    """Qualify a reveal followed by one counted turn, never a win or match."""
    if not isinstance(rows, (list, tuple)) or len(rows) != 2:
        return None
    if any(not isinstance(row, dict) or row.get("proved") is not True
           or row.get("mediaSource", "") not in NATIVE
           or row.get("resultKind") != "native-board" for row in rows):
        return None
    a, b = rows
    name, sha = a.get("file"), a.get("hash")
    if (not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,96}\.clip", name)
            or not isinstance(sha, str) or not _HASH.fullmatch(sha)
            or (b.get("file"), b.get("hash")) != (name, sha)):
        return None
    spans = [row.get("sourceFrames") for row in rows]
    if (not all(isinstance(span, (tuple, list)) and len(span) == 2
                and all(type(f) is int for f in span) for span in spans)
            or not 0 <= spans[0][0] < spans[0][1] <= spans[1][0] < spans[1][1]):
        return None
    surfaces = [row.get("surface") for row in rows]
    for row, surface, phase in zip(rows, surfaces, _PHASES):
        acts = row.get("actions")
        if (not isinstance(surface, dict) or surface.get("kind") != "native-board"
                or surface.get("scope") != "native-card-turn-v1" or surface.get("phase") != phase
                or type(surface.get("slot")) is not int or surface["slot"] < 0
                or not isinstance(acts, list) or not acts or not isinstance(acts[-1], dict)
                or acts[-1].get("op") != "board_play" or acts[-1].get("probe") != phase):
            return None
    s, t = surfaces
    key = s.get("key")
    sigs = [surface.get(k) for surface in surfaces for k in ("beforeSig", "afterSig")]
    if (not isinstance(key, str) or not key or key != t.get("key") or s["slot"] == t["slot"]
            or not all(isinstance(x, str) and _HASH.fullmatch(x) for x in sigs)
            or sigs[1] != sigs[2] or len({sigs[0], sigs[1], sigs[3]}) != 3
            or b.get("linkage") != "same_native_component_continues_prior_verified_state"):
        return None
    rois = [_roi(row.get("resultROI")) for row in rows]
    if not all(rois):
        return None
    return dict(kind="native-board-turn", rows=[0, 1], sourceFile=name, sourceSha256=sha,
                nativeResultROIs=[list(roi) for roi in rois], boardKey=key)


def _paned_image(base, tone, clip, row, i, sample, rect, roi, span, lift=0, outcome=True):
    im, fr = clip.get(sample)
    x0, y0, x1, y1 = bounds = _bbox_px(roi, im.size)
    # The digit pane biases upward to keep nearby native context, not to
    # assume or draw a label. Every pixel in either aperture comes from a clip.
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2 - lift * im.height
    crop = _crop(im.size, rect[2] / rect[3], (cx, cy), im.width * span, bounds)
    opts = {"result": roi} if outcome else {"control": roi}
    layer = _record(im, i, row, fr, crop, rect, 1., **opts)
    if not layer["resultROI" if outcome else "controlROI"]:
        raise ValueError("Native board region does not fit the aperture")
    _plate(base, im, crop, rect, tone)
    return layer


def opening(art, clips, rows, plan, u):
    """Frame a face-down card on the original before-action frame."""
    if not plan or plan.get("kind") != "native-board-turn":
        raise ValueError("Expected a verified native board turn")
    z = _ease(u)
    base, tone = _surface(art, 0, .40 + .19 * z)
    rect = (1024 + round(22 * (1 - z)), 114, 650, 824)
    roi = _roi(rows[0].get("control")) or _roi(rows[0].get("resultROI"))
    layer = _paned_image(base, tone, clips[0], rows[0], 0, 0, rect, roi,
                         .25 - .05 * z, outcome=False)
    d = ImageDraw.Draw(base)
    ink = (244, 243, 236)
    accent = _rgbmix(tone, ink, .68)
    if art.get("brand"):
        d.text((100, 226), art["brand"], font=_font(31), fill=accent, anchor="lt")
    d.line((100, 340, 100 + round(116 + 56 * z), 340), fill=accent, width=2)
    d.text((97, 410), "What is under", font=_font(80), fill=ink, anchor="lt")
    d.text((97, 504), "the next tile?", font=_font(88), fill=ink, anchor="lt")
    return base, dict(kind="native-board-before-action", qualifiedForDecode=False, layers=[layer])


def closing(art, clips, rows, plan, u):
    """Show the actual first reveal and the separate, later counted turn."""
    if not plan or plan.get("kind") != "native-board-turn":
        raise ValueError("Expected a verified native board turn")
    z = _ease(u)
    base, tone = _surface(art, 1, .55 + .20 * z)
    left = (155 + round(16 * (1 - z)), 166, 592, 742)
    right = (866 + round(25 * (1 - z)), 299, 891, 478)
    layers = [
        _paned_image(base, tone, clips[0], rows[0], 0, 1, left,
                     _roi(rows[0]["resultROI"]), .223 - .019 * z),
        _paned_image(base, tone, clips[1], rows[1], 1, 1, right,
                     _roi(rows[1]["resultROI"]), .116 - .012 * z, lift=.026),
    ]
    d = ImageDraw.Draw(base)
    ink = (244, 243, 236)
    accent = _rgbmix(tone, ink, .67)
    if art.get("brand"):
        d.text((154, 82), art["brand"], font=_font(31), fill=accent, anchor="lt")
    d.text((left[0], 950), "First reveal", font=_font(37), fill=ink, anchor="lt")
    d.text((right[0], 824), "Turn counted", font=_font(45), fill=ink, anchor="lt")
    separation = left[0] + left[2] < right[0]
    return base, dict(kind="native-board-turn-comparison",
                      qualifiedForDecode=separation and all(x["resultROI"] for x in layers),
                      layers=layers, playOrder="first reveal beside the later recorded turn")
