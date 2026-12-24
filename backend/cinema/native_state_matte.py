"""Procedural editorial backdrop. Never paints or composites source UI."""
from functools import lru_cache
import math

from PIL import Image, ImageDraw, ImageFilter

_KINDS = {"native-merge-grid": ((161, 128, 94), (190, 140, 98)),
          "native-table-sort": ((93, 128, 149), (101, 156, 168))}
_TILE = (480, 270)


def _unit(value):
    try:
        value = float(value)
    except (TypeError, ValueError, OverflowError):
        return 0.
    return max(0., min(1., value)) if math.isfinite(value) else 0.


def _accent(image, box, neutral):
    left, top, right, bottom = box
    patch = image.convert("RGB").crop((left, top, right, bottom))
    colors = []
    for rgb in patch.resize((36, 24), Image.Resampling.BOX).getdata():
        low, high = min(rgb), max(rgb)
        span = high - low
        if span >= 22 and 26 <= high <= 245:
            colors.append((min(span, 100), rgb))
    if not colors:
        return neutral
    weight = sum(w for w, _ in colors)
    return tuple(max(54, min(186, round(.35 * n + .65 *
                 sum(w * rgb[i] for w, rgb in colors) / weight)))
                 for i, n in enumerate(neutral))


def prepare(before_image, after_image, row):
    """Reduce same-size authentic snapshots to a few RGB numbers, not scenery."""
    if not isinstance(row, dict):
        return None
    kind = row.get("resultKind")
    if not isinstance(kind, str) or kind not in _KINDS:
        return None
    if not (
        isinstance(before_image, Image.Image) and isinstance(after_image, Image.Image)
        and before_image.size == after_image.size
    ):
        return None
    try:
        x, y, w, h = map(float, row["resultROI"])
        if not all(map(math.isfinite, (x, y, w, h))) or min(w, h) <= 0:
            return None
        u, v = before_image.size
        box = (max(0, math.floor((x-w/2)*u)), max(0, math.floor((y-h/2)*v)),
               min(u, math.ceil((x+w/2)*u)), min(v, math.ceil((y+h/2)*v)))
        if min(box[2]-box[0], box[3]-box[1]) < 3:
            return None
        c0, c1 = _KINDS[kind]
        return {"kind": kind, "before": _accent(before_image, box, c0),
                "after": _accent(after_image, box, c1)}
    except (ArithmeticError, KeyError, OSError, TypeError, ValueError):
        return None


@lru_cache(maxsize=32)
def _stage(kind, rgb, post, travel):
    """Render small key plates; actual frame compositing remains external."""
    w, h = _TILE
    grid = kind == "native-merge-grid"
    phase = (-1 if not travel else 1)
    cx = (.24 + .42 * post + .046 * phase) * w
    cy = (.70 - .37 * post + .021 * phase) * h
    fx = (w*.58 if grid else w*.83)
    fy = h*.72
    palette = tuple((8+i, (max(0, number-36) / 150.) + .29)
                    for i, number in enumerate(rgb))
    plate = Image.new("RGB", _TILE)
    pixels = []
    for y in range(h):
        for x in range(w):
            glow = math.exp(-2*((x-cx)/fx)**2 - 2*((y-cy)/fy)**2)
            fall = max(.48, 1. - .30*((x-w*.50)/(w*.56))**2
                                   - .17*((y-h*.45)/(h*.62))**2)
            grain = (((x * 937 + y * 1601) ^ (x * y * 17)) & 15) / 15. - .5
            level = (17 + 27 * glow + 5 * post) * fall
            pixels.append(tuple(round(c + level * g + grain * 1.3) for c, g in palette))
    plate.putdata(pixels)
    lines = Image.new("L", _TILE)
    draw = ImageDraw.Draw(lines)
    if grid:
        # Broad, bevel-like curves kept toward stage edges; no tile motif.
        d = round(8*phase)
        draw.arc((-210+d, -45, 270+d, 371), 9, 172, fill=132, width=1)
        draw.arc((-190+d, -25, 250+d, 351), 19, 160, fill=64, width=1)
        draw.arc((315+d, -186, 708+d, 170), 17, 170, fill=129, width=1)
    else:
        # Folded light crossing the far edges, not rows or chart marks.
        d = round(10*phase)
        draw.line([(-35, 251+d), (142, 209+d), (263, 247+d), (515, 173+d)],
                  fill=118, width=1, joint="curve")
        draw.line([(91, 3+d), (309, 59+d), (503, 8+d)], fill=88, width=1, joint="curve")
    halo = lines.filter(ImageFilter.GaussianBlur(3.0)).point(lambda p: p * 1.4)
    ink = Image.new("RGB", _TILE, tuple(round(c*.26 + 28) for c in rgb))
    plate = Image.composite(ink, plate, halo)
    return Image.composite(ink, plate, lines.point(lambda p: p * .55))


def paint(plan, size, balance, progress):
    """Return RGB backdrop. Pre/post is authored by the caller's native clock."""
    size = tuple(size)
    if len(size) != 2 or min(size) <= 0:
        raise ValueError("invalid matte geometry")
    if not plan:
        return Image.new("RGB", size, (17, 20, 23))
    b, q = _unit(balance), _unit(progress)
    q = q*q*(3.-2.*q)
    p0 = _stage(plan["kind"], plan["before"], 0, 0)
    p1 = _stage(plan["kind"], plan["after"], 1, 0)
    if q:
        p0 = Image.blend(p0, _stage(plan["kind"], plan["before"], 0, 1), q)
        p1 = Image.blend(p1, _stage(plan["kind"], plan["after"], 1, 1), q)
    blend = Image.blend(p0, p1, b) if 0 < b < 1 else (p1 if b else p0)
    return blend.resize(size, Image.Resampling.BILINEAR)
