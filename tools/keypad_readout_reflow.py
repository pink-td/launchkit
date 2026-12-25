"""Identity and geometry contract for a calculator's local text-only readouts.

The capture caller supplies trusted live DOM facts; this does not run any app code
or replace the independent arithmetic/hover checks. A fresh marker must also be
installed by the caller on the original Document and matched in every fact set.
"""
from __future__ import annotations

import math


def _rect(v, allow_empty=False):
    return (isinstance(v, (list, tuple)) and len(v)==4 and all(
        type(x) in (int,float) and math.isfinite(x) and abs(x)<=5000 for x in v
    ) and v[2]>=(0 if allow_empty else 1) and v[3]>=1)


def _near(a,b,tol=1.0):
    return all(abs(x-y)<=tol for x,y in zip(a,b))


def _inside(b,owner):
    return (b[0]>=owner[0]-1 and b[1]>=owner[1]-1 and
            b[0]+b[2]<=owner[0]+owner[2]+1 and b[1]+b[3]<=owner[1]+owner[3]+1)


def _readout(base,live,owner,*,expression):
    if not (isinstance(base,dict) and isinstance(live,dict) and base.get("key") and
            base["key"]==live.get("key") and base.get("owner")==live.get("owner") and base.get("owner") and
            base.get("matches")==live.get("matches")==1 and base.get("visible") is True and
            live.get("visible") is True and base.get("clipped") is False and live.get("clipped") is False):
        return False
    a,b=base.get("box"),live.get("box")
    if not (_rect(a,expression) and _rect(b,expression) and _inside(a,owner) and _inside(b,owner)
            and _near((a[1],a[3]),(b[1],b[3]))):
        return False
    if expression and any((r["box"][2]<=1) != (r.get("shown")=="") for r in (base,live)):
        return False
    if base.get("anchor")!=live.get("anchor") or base.get("anchor") not in ("left","right"):
        return False
    anchor=base["anchor"]
    return _near((a[0] if anchor=="left" else a[0]+a[2],),(b[0] if anchor=="left" else b[0]+b[2],))


def bounded_reflow(baseline,live,*,marker):
    """Accept only glyph-width changes, never moved/changed keys or owner."""
    if not (isinstance(baseline,dict) and isinstance(live,dict) and isinstance(marker,str) and len(marker)>=24 and
            baseline.get("marker")==live.get("marker")==marker and all(
                baseline.get(k) is not None and baseline[k]==live.get(k) for k in ("url","stamp","key"))):
        return False
    owner, now=baseline.get("box"),live.get("box")
    if not (_rect(owner) and _rect(now) and _near(owner,now)):
        return False
    a,b=baseline.get("keys"),live.get("keys")
    if not (isinstance(a,dict) and isinstance(b,dict) and len(a)>=12 and a.keys()==b.keys()):
        return False
    for label,old in a.items():
        new=b[label]
        if not (isinstance(old,dict) and isinstance(new,dict) and old.get("key") and
                old["key"]==new.get("key") and _rect(old.get("box")) and _rect(new.get("box"))
                and _near(old["box"],new["box"])):
            return False
    expr,result=baseline.get("expression"),baseline.get("result")
    if not (isinstance(expr,dict) and isinstance(result,dict) and expr.get("key")!=result.get("key") and
            expr.get("owner")==result.get("owner")==baseline["key"]):
        return False
    return (_readout(expr,live.get("expression"),owner,expression=True) and
            _readout(result,live.get("result"),owner,expression=False))
