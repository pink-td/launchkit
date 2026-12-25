"""Narrow proof for one actual CSS linear-gradient stop moving in position.

Caller must collect the painted native element's computed background-image and the
visible author's CSS independently, inside the existing guarded browser. This
module neither discovers controls nor authorizes clicks, navigation or requests.
"""
from decimal import Decimal
import re

_COMMENT = re.compile(r"/\*[^*]*(?:\*(?!/)[^*]*)*\*/")
_NUMBER = r"(?:[0-9]{1,3}(?:\.[0-9]{1,6})?|\.[0-9]{1,6})"
_STOP = re.compile(rf"(#[a-fA-F0-9]{{6}}|rgb\(\s*[0-9]{{1,3}}\s*,\s*[0-9]{{1,3}}\s*,\s*[0-9]{{1,3}}\s*\))\s+({_NUMBER})\s*%")
_POSITION = re.compile(rf"({_NUMBER})\s*%")


def gradient(text):
    """Return canonical (angle, ordered RGB/percentage stops), or reject."""
    if not isinstance(text, str) or not 32 <= len(text) <= 4096:
        return None
    value = _COMMENT.sub(" ", text).strip()
    header = re.match(rf"linear-gradient\(\s*({_NUMBER})deg\s*,\s*", value)
    if not header or not value.endswith(")"):
        return None
    angle = Decimal(header[1])
    if not 0 <= angle <= 360:
        return None
    stops, at, end = [], header.end(), len(value)-1
    while at < end and len(stops) < 12:
        match = _STOP.match(value, at, end)
        if not match:
            return None
        color, position = match[1], Decimal(match[2])
        if color.startswith("#"):
            rgb = tuple(int(color[k:k+2],16) for k in (1,3,5))
        else:
            rgb = tuple(map(int,re.findall(r"[0-9]+", color)))
        if max(rgb) > 255 or not 0 <= position <= 100 or (stops and position <= stops[-1][1]):
            return None
        stops.append((rgb,position))
        tail = value[match.end():end]
        if not tail.strip():
            return (angle % 360,tuple(stops)) if len(stops) >= 2 else None
        sep = re.match(r"\s*,\s*(?=.)",tail)
        if not sep:
            return None
        at = match.end()+sep.end()
    return None


def observation(painted, authored, selected):
    """Admit only exact agreement of two distinct, independently read witnesses."""
    first, second = gradient(painted), gradient(authored)
    selection = _POSITION.fullmatch(selected.strip()) if isinstance(selected,str) and len(selected)<32 else None
    if not first or first != second or not selection:
        return None
    position = Decimal(selection[1])
    matches = [i for i,(_,pct) in enumerate(first[1]) if pct == position]
    return (*first,matches[0]) if len(matches)==1 and 0<matches[0]<len(first[1])-1 else None


def movement(before, after):
    """Require same direction/order/color and movement of the same interior stop only."""
    if not before or not after or before[0]!=after[0] or before[2]!=after[2] or len(before[1])!=len(after[1]):
        return None
    index=before[2]
    olds,news=before[1],after[1]
    if any(a!=b for k,(a,b) in enumerate(zip(olds,news)) if k!=index):
        return None
    (old_rgb,old),(new_rgb,new)=olds[index],news[index]
    if old_rgb!=new_rgb or old==new:
        return None
    return (index,old_rgb,old,new)


def verify(negative, one, two):
    """Require identical baseline on three *externally* isolated cold runs."""
    if any(not isinstance(pair,(tuple,list)) or len(pair)!=2 or not all(pair)
           for pair in (negative,one,two)):
        return None
    if negative[0]!=negative[1] or one[0]!=negative[0] or two[0]!=negative[0]:
        return None
    delta=movement(*one)
    if not delta or delta!=movement(*two) or one[1]!=two[1]:
        return None
    _,rgb,old,new=delta
    return {"selectedColor":"#%02x%02x%02x"%rgb,"fromPercent":str(old.normalize().quantize(Decimal(1)) if old==old.to_integral() else old.normalize()),
            "toPercent":str(new.normalize().quantize(Decimal(1)) if new==new.to_integral() else new.normalize())}
