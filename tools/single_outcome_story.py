"""Qualification of a single already-proved, complete native product workflow."""
import hashlib
import json
import math
import re
from datetime import date

from tools.business_outcome import bound

SCHEMA = "launchkit.single_outcome_story/v1"
_SHA = re.compile(r"[a-f0-9]{64}\Z")
_NUM = re.compile(r"-?[0-9]{1,10}(?:\.[0-9]{1,8})?\Z")
_TIME_EPS = 0.000003


def _sha(v):
    return isinstance(v, str) and bool(_SHA.fullmatch(v))


def _num(v):
    return isinstance(v, str) and bool(_NUM.fullmatch(v))


def _finite(v):
    return type(v) in (int, float) and -1e6 <= v <= 1e6 and math.isfinite(v)


def _roi(v):
    if not isinstance(v, (tuple, list)) or len(v) != 4 or not all(_finite(n) for n in v):
        return False
    x, y, w, h = v
    return (w >= 4 / 1600 and h >= 4 / 1000 and
            x-w/2 >= -1e-8 and x+w/2 <= 1+1e-8 and y-h/2 >= -1e-8 and y+h/2 <= 1+1e-8)


def _coincident(a, b):
    return (abs(a[0]-b[0]) < min(a[2], b[2]) * .5 and
            abs(a[1]-b[1]) < min(a[3], b[3]) * .5)


def _same_roi(a, b):
    return _roi(a) and _roi(b) and max(abs(x-y) for x,y in zip(a,b)) < 1e-7


def _inside(parent, child):
    if not _roi(parent) or not _roi(child):
        return False
    return (abs(parent[0]-child[0])+child[2]/2 <= parent[2]/2 + 1e-7 and
            abs(parent[1]-child[1])+child[3]/2 <= parent[3]/2 + 1e-7)


def _proof(proof):
    if (not isinstance(proof, dict) or type(proof.get("independentReplays")) is not int or
            proof["independentReplays"] != 2 or
            proof.get("negativeHoverFocusDidNotProduceResult") is not True or
            proof.get("separateLiveReplayMatchedContinuousTake") is not True):
        return False
    for key, name in (("controlFrame", "control-step00.jpg"), ("replayFrame", "replay-step00.jpg")):
        p = proof.get(key)
        if not isinstance(p, dict) or p.get("file") != name or not _sha(p.get("sha256")):
            return False
    return proof["controlFrame"]["sha256"] != proof["replayFrame"]["sha256"]


def _complete(surface, actions):
    kind = surface["kind"]
    setup, action = actions[:-1], actions[-1]
    op, probe = action["op"], action["probe"]
    used = [a["probe"] for a in setup]
    if kind == "native-numeric-panel":
        if (surface.get("scope") != "native-numeric-panel/v1" or
                surface.get("syntheticInputs") is not True or surface.get("literalText") is not True or
                surface.get("arithmeticCertified") is not False or surface.get("probe") not in ("numeric:a", "numeric:b") or
                not _num(surface.get("value")) or not isinstance(surface.get("calculatorKey"), str) or
                not surface["calculatorKey"] or not isinstance(surface.get("textKey"), str) or not surface["textKey"] or
                not 2 <= len(setup) <= 4 or any(a["op"] != "fill" or not _num(a["probe"]) for a in setup)):
            return False
        if op == "numeric_panel":
            return probe == surface["probe"]
        # A continuously updating calculator has no submit. A verifier that
        # explicitly binds every native fill including the final commit is needed.
        return (op == "fill" and _num(probe) and
                surface.get("syntheticActionValues") == [*used, probe])
    if kind == "native-dated-record":
        if (op != "dated_record" or probe not in ("dated:a", "dated:b") or
                surface.get("scope") != "native-dated-record/v1" or
                surface.get("associationOnly") is not True or surface.get("syntheticInputs") is not True or
                not _inside(surface["resultROI"], surface.get("dateROI")) or
                not _inside(surface["resultROI"], surface.get("valueROI")) or
                len(setup) not in (2, 3) or [a["op"] for a in setup[-2:]] != ["fill", "fill"] or
                len(setup) == 3 and (setup[0]["op"] != "local_tab" or
                                      not re.fullmatch(r"tab:[0-9]", setup[0]["probe"])) or
                used[-2:] != [surface.get("date"), surface.get("value")] or
                not _num(used[-1]) or not re.fullmatch(r"\d{4}-\d\d-\d\d", used[-2])):
            return False
        try:
            return date.fromisoformat(used[-2]).isoformat() == used[-2]
        except ValueError:
            return False
    if kind == "native-interval-chart":
        return (len(setup) == 1 and setup[0]["op"] == "click" and setup[0]["probe"] == "" and
                op == "interval_task" and probe == surface.get("probe") == "interval:create" and
                surface.get("scope") in ("native-interval-chart/v1", "native-interval-chart/v2") and
                surface.get("name") == "Studio design review" and surface.get("persistenceProved") is False and
                type(surface.get("startIndex")) is int and 0 <= surface["startIndex"] < 400 and
                type(surface.get("duration")) is int and 1 <= surface["duration"] <= 365 and
                _inside(surface["resultROI"], surface.get("barROI")) and
                _inside(surface["resultROI"], surface.get("labelROI")))
    return False


def qualify(step, clip):
    """Return a deterministic binding, not authorization or proof of new pixels.

    The caller must only use fresh captured narrative evidence after independent
    positive/negative verification. The renderer must additionally verify the
    file hashes, chronology and final decoded native result as usual.
    """
    if (not isinstance(step, dict) or not isinstance(clip, dict) or
            type(step.get("id")) is not int or step["id"] != 0 or
            step.get("linkage") != "pinned_verified_seed" or not _proof(step.get("proof")) or
            type(step.get("pixels")) is not int or step["pixels"] < 16 or
            clip.get("file") != "take00.clip" or not _sha(clip.get("sha256"))):
        return None
    surface = step.get("surface")
    if (not isinstance(surface, dict) or not isinstance(surface.get("kind"), str) or not bound(surface) or step.get("resultKind") != surface["kind"] or
            not _sha(surface.get("beforeSig")) or not _sha(surface.get("afterSig")) or
            surface["beforeSig"] == surface["afterSig"] or
            not _same_roi(step.get("resultROI"), surface.get("resultROI")) or
            type(step.get("resultIsLiteralText")) is not bool or
            step["resultIsLiteralText"] != (surface.get("literalText") is True)):
        return None
    visible = step.get("visibleResult")
    if (not isinstance(visible, str) or not visible.strip() or len(visible) > 180 or
            step["resultIsLiteralText"] and visible != surface.get("value")):
        return None

    clocks = tuple(step.get(k) for k in ("beginSec", "actionSec", "firstResultSec", "resultSec", "endSec"))
    if not all(_finite(t) for t in clocks):
        return None
    begin, main, observed, result, end = clocks
    if not (0 <= begin < main < observed <= result == end <= 120):
        return None

    actions = step.get("actions")
    if not isinstance(actions, list) or not 2 <= len(actions) <= 5:
        return None
    previous = begin
    boxes = []
    for i, a in enumerate(actions):
        if (not isinstance(a, dict) or a.get("setupOnly") is not (i < len(actions)-1) or
                not isinstance(a.get("op"), str) or not isinstance(a.get("probe"), str) or len(a["probe"]) > 65 or
                not _finite(a.get("atSec")) or not previous < a["atSec"] <= main or
                not _roi(a.get("nativeControlROI")) or any(_coincident(a["nativeControlROI"], b) for b in boxes)):
            return None
        boxes.append(a["nativeControlROI"])
        previous = a["atSec"]
    if not (abs(previous-main) <= _TIME_EPS and _same_roi(step.get("control"), boxes[-1]) and
            _complete(surface, actions)):
        return None

    times, sources = clip.get("seconds"), clip.get("frameSources")
    start, stop = step.get("beginFrameIndex"), step.get("resultFrameIndex")
    if (not isinstance(times, list) or not isinstance(sources, list) or
            not 5 <= len(times) == len(sources) <= 135 or type(start) is not int or type(stop) is not int or
            not 0 <= start < stop < len(times) or
            (start, stop) != (0, len(times)-1) or step.get("endFrameIndex") != stop or
            not all(_finite(t) for t in times) or any(a >= b for a,b in zip(times,times[1:])) or
            any(tag not in ("cdp", "screenshot") for tag in sources) or
            not sources[start] == sources[stop] == "screenshot" or
            abs(times[start]-begin) > _TIME_EPS or abs(times[stop]-result) > _TIME_EPS):
        return None
    native = [i for i in range(start+1, stop) if sources[i] == "cdp"]
    before_main = [i for i in native if actions[0]["atSec"] <= times[i] < main]
    after_main = [i for i in native if main < times[i] < observed]
    if (type(step.get("rawCDPFrames")) is not int or step["rawCDPFrames"] != len(native) or
            type(clip.get("totalNativeIntermediateFrames")) is not int or clip["totalNativeIntermediateFrames"] != len(native) or
            not before_main or not after_main or len(native) < 3):
        return None
    # The last witness may be another pre-settlement frame. It is not claimed
    # as the outcome itself; the proven settled sample is stop below.
    witnesses = sorted({before_main[-1], after_main[0]})
    witnesses.append(next(i for i in reversed(native) if i not in witnesses))
    witnesses.sort()
    contract = dict(schema=SCHEMA, kind=surface["kind"], actionIndices=list(range(len(actions))),
                    mainActionIndex=len(actions)-1, nativeFrameIndices=witnesses, resultFrameIndex=stop)
    data = [
        contract, clip["sha256"], times, sources, clocks, step["surface"], step["resultROI"], visible,
        [(a["op"], a["probe"], a["atSec"], a["nativeControlROI"]) for a in actions],
        step["proof"]["controlFrame"], step["proof"]["replayFrame"],
    ]
    try:
        encoded = json.dumps(data, sort_keys=True, ensure_ascii=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError):
        return None
    return dict(contract, sha256=hashlib.sha256(encoded.encode("ascii")).hexdigest())


def matches_contract(step, clip, contract):
    if not isinstance(contract, dict):
        return False
    result = qualify(step, clip)
    # Type-sensitive equality prevents bool/float substitution for frame indices.
    try:
        return result is not None and json.dumps(contract, sort_keys=True) == json.dumps(result, sort_keys=True)
    except (TypeError, ValueError):
        return False
