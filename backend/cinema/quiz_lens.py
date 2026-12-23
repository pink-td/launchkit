"""Editorial framing of proved question progression, not answers or scores."""
from __future__ import annotations

import re
from PIL import Image, ImageDraw

from backend.cinema.comparison_lens import NATIVE, _bbox_px, _crop, _ease, _record, _roi, _view
from backend.cinema.launch_art import _font

KIND = "native-quiz-progression"
_HASH = re.compile(r"[a-f0-9]{64}")
_BG = (19, 27, 48)
_INK = (230, 235, 250)
_SUB = (159, 174, 202)
_LINE = (80, 103, 154)


def select(rows):
    if not isinstance(rows, (tuple, list)) or len(rows) != 2:
        return None
    if any(not isinstance(r, dict) or r.get("proved") is not True or r.get("mediaSource","") not in NATIVE
           or r.get("resultKind") != "native-quiz" for r in rows):
        return None
    a, b = rows
    name, sha = a.get("file"), a.get("hash")
    if (not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,96}\.clip", name)
            or not isinstance(sha, str) or not _HASH.fullmatch(sha)
            or (b.get("file"), b.get("hash")) != (name, sha)):
        return None
    spans = [r.get("sourceFrames") for r in rows]
    if (not all(isinstance(span, (tuple, list)) and len(span) == 2
                and all(type(i) is int for i in span) for span in spans)
            or not 0 <= spans[0][0] < spans[0][1] <= spans[1][0] < spans[1][1]):
        return None
    surfaces = [r.get("surface") for r in rows]
    for row, surface, probe in zip(rows, surfaces, ("quiz:start", "quiz:next")):
        acts = row.get("actions")
        if (not isinstance(surface, dict) or surface.get("kind") != "native-quiz"
                or surface.get("scope") != "native-local-quiz-v1" or surface.get("phase") != probe
                or surface.get("correctnessEvaluated") is not False
                or not isinstance(acts, list) or not acts or not isinstance(acts[-1], dict)
                or (acts[-1].get("op"), acts[-1].get("probe")) != ("quiz_step", probe)):
            return None
    first, second = surfaces
    key = first.get("key")
    flags = tuple(s.get("ordinal") for s in surfaces)
    sigs = [surface.get(k) for surface in surfaces for k in ("beforeSig", "afterSig")]
    if (not isinstance(key, str) or not key or second.get("key") != key
            or b.get("linkage") != "same_public_quiz_advanced_to_a_distinct_native_question"
            or not all(isinstance(s, str) and _HASH.fullmatch(s) for s in sigs)
            or sigs[1] != sigs[2] or len({sigs[0], sigs[1], sigs[3]}) != 3
            or (flags != (None, None) and (flags != (1, 2) or any(type(i) is not int for i in flags)))):
        return None
    start = _roi(a.get("control"))
    rois = [_roi(r.get("resultROI")) for r in rows]
    if not start or not all(rois):
        return None
    return dict(kind=KIND, rows=[0, 1], sourceFile=name, sourceSha256=sha, quizKey=key,
                startROI=list(start), nativeResultROIs=[list(roi) for roi in rois],
                ordinals=list(flags) if flags == (1, 2) else None)


def _background():
    base = Image.new("RGB", (1920, 1080), _BG)
    d = ImageDraw.Draw(base)
    d.line((82, 131, 1838, 131), fill=_LINE, width=1)
    d.text((83, 88), "QUIZ FLOW", font=_font(27), fill=_SUB, anchor="lt")
    return base


def _pane(base, clip, row, index, sample, slot, roi, context, *, role):
    im, fr = clip.get(sample)
    lx, ly, rx, ry = bounds = _bbox_px(roi, im.size)
    ox, oy, ow, oh = slot
    # Preserve the native aspect and full certified region; expand context
    # around it rather than stretch a short native question or button.
    sw, sh = im.size
    wanted_w = min(sw, max(rx - lx, (rx - lx) * context))
    wanted_h = min(sh, max(ry - ly, (ry - ly) * context))
    aspect = wanted_w / wanted_h
    w = max(1, min(ow, round(oh * aspect)))
    h = max(1, min(oh, round(w / aspect)))
    rect = (ox + (ow - w) // 2, oy + (oh - h) // 2, w, h)
    crop = _crop(im.size, w / h, ((lx + rx) / 2, (ly + ry) / 2), wanted_w, bounds)
    layer = _record(im, index, row, fr, crop, rect, 1., **{role: roi})
    if not layer["resultROI" if role == "result" else "controlROI"]:
        raise ValueError("Complete native quiz region does not fit")
    x, y, w, h = rect
    d = ImageDraw.Draw(base)
    d.rectangle((x - 5, y - 5, x + w + 5, y + h + 5), fill=(112, 131, 181))
    base.paste(_view(im, crop, rect), (x, y))
    return layer


def opening(art, clips, rows, plan, u):
    if not plan or plan.get("kind") != KIND:
        raise ValueError("Expected verified native quiz progression")
    base = _background()
    start = _roi(plan["startROI"])
    slide = round(18 * (1 - _ease(u * 2.8)))
    layer = _pane(base, clips[0], rows[0], 0, 0, (740 + slide, 224, 1040, 642),
                  start, 2.55, role="control")
    d = ImageDraw.Draw(base)
    d.text((81, 381), "First", font=_font(124), fill=_INK, anchor="lt")
    d.text((81, 530), "question.", font=_font(103), fill=_INK, anchor="lt")
    layer["sourceSample"]=0
    return base, dict(kind="native-quiz-start", qualifiedForDecode=bool(layer["controlROI"]), layers=[layer])


def closing(art, clips, rows, plan, u):
    if not plan or plan.get("kind") != KIND or len(rows) != 2 or len(clips) != 2:
        raise ValueError("Expected two verified native quiz questions")
    base = _background()
    slide = round(22 * (1 - _ease(u * 3.2)))
    slots = ((330, 193, 1475, 345), (330 + slide, 601, 1475, 345))
    layers = [_pane(base, clip, row, i, 1, slot, _roi(roi), 1.14, role="result")
              for i, (clip, row, slot, roi) in enumerate(zip(clips, rows, slots, plan["nativeResultROIs"]))]
    d = ImageDraw.Draw(base)
    d.line((89, 292, 89, 770), fill=_LINE, width=2)
    names = ("01", "02") if plan.get("ordinals") == [1, 2] else ("Start", "Next")
    for name, y in zip(names, (318, 719)):
        d.text((112, y), "QUESTION", font=_font(24), fill=_SUB, anchor="lt")
        d.text((111, y + 43), name, font=_font(58), fill=_INK, anchor="lt")
    x, y = (item["targetRect"] for item in layers)
    layers[0]["verificationRole"] = "quiz-first-native-question"
    layers[1]["verificationRole"] = "quiz-second-native-question"
    return base, dict(kind="native-quiz-question-comparison", qualifiedForDecode=x[1] + x[3] < y[1],
                      layers=layers, playOrder="first native question above the recorded second question")
