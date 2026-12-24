"""Select an already-verified Markdown pair for the standard native comparison."""

import re

from backend.cinema.comparison_lens import NATIVE, _roi


def select(rows):
    """Return a comparison plan only for two original states of one reader."""
    if not isinstance(rows, (list, tuple)) or len(rows) != 2:
        return None
    if any(not isinstance(r, dict) or r.get("proved") is not True
           or r.get("mediaSource", "") not in NATIVE or r.get("resultKind") != "markup-preview" for r in rows):
        return None
    a, b = rows
    sha, name = a.get("hash"), a.get("file")
    if (not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
        or not isinstance(name, str) or not re.fullmatch(r"[\w-]{1,96}\.clip", name)
        or (b.get("hash"), b.get("file")) != (sha, name)):
        return None
    ranges = [r.get("sourceFrames") for r in rows]
    if (not all(isinstance(s, (list, tuple)) and len(s) == 2 and all(type(x) is int for x in s) for s in ranges)
        or not 0 <= ranges[0][0] < ranges[0][1] <= ranges[1][0] < ranges[1][1]):
        return None
    s, t = (r.get("surface") for r in rows)
    if not all(isinstance(q, dict) and q.get("kind") == "markup-preview"
               and q.get("scope") == "native-semantic-heading-and-emphasis-or-list" for q in (s, t)):
        return None
    key = s.get("key")
    sigs = [q.get(k) for q in (s, t) for k in ("beforeSig", "afterSig")]
    if (not isinstance(key, str) or not key or key != t.get("key")
        or not all(isinstance(x, str) and re.fullmatch(r"[0-9a-f]{64}", x) for x in sigs)
        or sigs[1] != sigs[2] or len({sigs[0], sigs[1], sigs[3]}) != 3
        or b.get("linkage") != "same_native_component_continues_prior_verified_state"):
        return None
    inputs = (s.get("probe"), t.get("probe"))
    style = s.get("inputKind")
    ops = {"trusted-local-markdown-drop": "drop_markup", "native-markdown-editor": "fill_markup",
           "native-codemirror-markdown-editor": "fill_native_markup",
           "native-local-markdown-workspace": "workspace_markup"}
    if (not all(isinstance(x, str) for x in inputs)
        or set(inputs) != {"markup:heading", "markup:list"} or not isinstance(style, str)
        or style not in ops or style != t.get("inputKind")):
        return None
    for r, probe in zip(rows, inputs):
        acts = r.get("actions")
        if (not isinstance(acts, list) or not acts or not isinstance(acts[-1], dict)
            or acts[-1].get("op") != ops[style] or acts[-1].get("probe") != probe):
            return None
    rois = [_roi(r.get("resultROI")) for r in rows]
    if not all(rois):
        return None
    return {"kind": "native-markdown-layouts", "rows": [0, 1], "sourceSha256": sha,
            "sourceFile": name, "nativeResultROIs": [list(q) for q in rois],
            "previewKey": key, "layoutProbes": list(inputs), "settingsAreNotOutputUnits": True}

def opening(art, clip, row, u):
    """An early taste of the recorded first layout, before the workflow resets."""
    from PIL import ImageDraw
    from backend.cinema.launch_art import _surface, _plate, _font, _rgbmix, _ease
    from backend.cinema.comparison_lens import _bbox_px, _crop, _record
    image, index=clip.get(1)
    roi=_roi(row.get("resultROI"))
    bounds=_bbox_px(roi,image.size)
    if not bounds:raise ValueError("No native document teaser region")
    x0,y0,x1,y1=bounds;sw,sh=image.size
    z=_ease(u);rect=(729,134,1095,803)
    center=((x0+x1)/2+sw*(.040-.027*z),(y0+y1)/2+sh*.021)
    width=max(x1-x0+80,sw*(.42-.08*z))
    crop=_crop(image.size,rect[2]/rect[3],center,width,bounds)
    base,tone=_surface(art,0,.41+.24*z)
    _plate(base,image,crop,rect,tone)
    d=ImageDraw.Draw(base);white=(240,243,231);soft=_rgbmix(tone,white,.70)
    if art.get("brand"):d.text((99,216),art["brand"],font=_font(30),fill=soft,anchor="lt")
    d.line((99,339,99+int(85+78*z),339),fill=soft,width=2)
    d.text((95,407+int(12*(1-z))),"What will this",font=_font(72),fill=white,anchor="lt")
    d.text((95,505+int(12*(1-z))),"look like?",font=_font(96),fill=white,anchor="lt")
    return base,dict(kind="same-recorded-document-layout-teaser",qualifiedForDecode=False,
        layers=[_record(image,0,row,index,crop,rect,1.,result=roi)],
        playOrder="observed first document shown before the original before/action/results")
