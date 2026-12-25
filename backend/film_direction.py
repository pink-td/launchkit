"""A local film preference, never a repository or browser instruction.

Only the recognized visual and pacing preferences are recorded. Free text
does not leave the local HTTP handler or enter any child process, URL, or title.
"""
from __future__ import annotations

import re
import unicodedata

SCHEMA = "launchkit/film-direction/v1"
MAX_PROMPT = 360
_PALETTES = {
    "warm": ("624333", "ebba92", "fabf77"),
    "cool": ("273d64", "83c4f0", "c6b6ff"),
    "neutral": ("343e46", "acd4cc", "f1e7d5"),
}
_TONE = {
    "warm": r"\u6696\u8272|\u6e29\u6696|\b(?:warm|warmth|amber)\b",
    "cool": r"\u51b7\u8272|\u51b7\u8c03|\u79d1\u6280\u611f|\b(?:cool|icy|futuristic)\b",
    "neutral": r"\u514b\u5236|\u6781\u7b80|\u6c89\u7a33|\b(?:minimal|understated|neutral)\b",
}
_PACE = {
    "quick-start": r"\u8282\u594f\u5feb|\u5feb\u8282\u594f|\u5feb\u4e00\u70b9|\u5feb\u4e00\u4e9b|\u7d27\u51d1|\u76f4\u5165\u4e3b\u9898|\b(?:fast-paced|snappy|quick opening)\b",
    "result-hold": r"\u8282\u594f\u6162|\u6162\u4e00\u70b9|\u591a\u770b.{0,8}\u7ed3\u679c|(?:\u7ed3\u679c|\u6210\u54c1|\u6700\u7ec8\u753b\u9762).{0,10}(?:\u591a\u505c|\u770b\u6e05|\u7559\u4e45)|\b(?:unhurried|slow-paced|hold (?:the )?result)\b",
}
_SECRET = re.compile(r"(?i)\b(?:github_pat_|gh[pousr]_|sk-(?:proj-)?)[a-z0-9_-]{12,}|\bAKIA[A-Z0-9]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----")


def _preference(text, patterns):
    found = [key for key, expression in patterns.items() if re.search(expression,text,re.I)]
    return found[0] if len(found)==1 else None


def from_prompt(value):
    if not isinstance(value,str) or len(value)>MAX_PROMPT or any(
        unicodedata.category(c) in ("Cc","Cf","Cs") and c not in "\r\n\t" for c in value):
        raise ValueError("invalid_film_prompt")
    if not value.strip():
        return None
    if _SECRET.search(value):
        raise ValueError("film_prompt_does_not_need_credentials")
    value = unicodedata.normalize("NFKC",value)
    return dict(schema=SCHEMA,palette=_preference(value,_TONE),pacing=_preference(value,_PACE))


def validated(value):
    if value is None:
        return None
    if (not isinstance(value,dict) or set(value)!={"schema","palette","pacing"} or value["schema"]!=SCHEMA or
        value["palette"] not in (None,*_PALETTES) or value["pacing"] not in (None,*_PACE)):
        raise ValueError("invalid_saved_film_direction")
    return dict(value)


def colors(value, default):
    value=validated(value)
    return _PALETTES.get(value["palette"],default) if value else default


def apply_timing(segments, value, fps):
    """Tune the bookends only; never shorten or accelerate verified actions."""
    value = validated(value)
    if not value or len(segments)<3 or segments[0]["role"]!="hook" or segments[-1]["role"]!="end":
        return
    opening, closing = segments[0], segments[-1]
    if value["pacing"]=="quick-start":
        delta=min(round(.40*fps),opening["frames"]-round(.95*fps))
        if delta<=0:return
        opening["frames"]-=delta
    elif value["pacing"]=="result-hold":
        delta=min(round(.70*fps),30*fps-sum(s["frames"] for s in segments))
        if delta<=0:return
    else:
        return
    closing["frames"]+=delta
    if "nativeHoldFrames" in closing:
        closing["nativeHoldFrames"]+=delta
