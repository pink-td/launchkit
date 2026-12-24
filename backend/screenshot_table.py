"""Narrow validator for upstream screenshot release tables.

All documents must be supplied as verified, tracked text from one pinned archive.
The caller must verify raster bytes against each claim before using them. These
are documentary material claims, not proof of a new application run or rights
clearance of everything visible in the resulting frames.
"""
from __future__ import annotations

from dataclasses import dataclass
import re

_ALLOWED_TABLES = frozenset({
    "docs/images/README.md", "docs/screenshots/README.md", "screenshots/README.md",
})
_MAX_DOC = 128 * 1024
_MAX_TABLE = 24 * 1024
_MAX_ROWS = 40
_CC_URL = "https://creativecommons.org/licenses/by/4.0/"
_REL_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,79}(?:/[A-Za-z0-9][A-Za-z0-9_.-]{0,79}){0,3}")
_RESERVED = re.compile(r"(?:con|prn|aux|nul|com[1-9]|lpt[1-9])(?:\.|$)", re.I)
_RISK = re.compile(
    r"\b(?:patient(?:s)?|medical|clinical|conference|meeting|organis[ez]er|contact|"
    r"credential(?:s)?|logo(?:s)?|trademark(?:s)?|identity|identit(?:ies)|portrait|photos?|"
    r"third[- ]party|personal|private|identity|authenticat(?:ion|ed)|accounts?|billing|"
    r"surger(?:y|ical)|in[- ]vivo|lab|datasets?|paper[- ]review|evidence|frames?|annotator)\b",
    re.I,
)
_HEADER = re.compile(r"^\|\s*File\s*\|\s*View\s*\|\s*SHA-256\s*\|$")
_RULE = re.compile(r"^\|\s*:?-{3,}:?\s*\|\s*:?-{3,}:?\s*\|\s*:?-{3,}:?\s*\|$")
_ROW = re.compile(r"^\|\s*([^\s|]+)\s*\|\s*([^|]{1,200}?)\s*\|\s*([^\s|]+)\s*\|$")
_VIEW = re.compile(r"[\w][\w ,().&+/-]{1,199}")
_SAFE_TEXT = re.compile(r"[\w][\w .,&'()©:/+-]{1,139}")
_SAFE_NAME = re.compile(r"[^\W\d_][\w .,&'()©+-]{1,89}")
_DIMENSIONS = re.compile(r"\b(\d{2,4})\s*(?:by|x|×)\s*(\d{2,4})\b", re.I)
_ROOT_GRANT = re.compile(
    r"\b(?:original|project-authored|author-created|our original) [^.!?]{0,210}?"
    r"\brepository screenshots? (?:are|is) licensed under "
    r"\[(?:cc[- ]by[- ]4\.0|creative commons attribution 4\.0(?: international)?)\]"
    r"\((?:\./)?content-license\.md\)",
    re.I,
)
_TABLE_GRANT = re.compile(
    r"\b(?:the |these |all )?(?:repository )?screenshots? (?:are|is) "
    r"(?:(?:original )?project documentation covered by (?:the )?repository['’]s |"
    r"(?:licensed under |covered by (?:the )?(?:repository['’]s )?)?)"
    r"(?:a )?cc[- ]by[- ]4\.0\b",
    re.I,
)
_SAFE_CAPTURE = re.compile(
    r"\b(?:the |these |all )?(?:screenshots?|captures) (?:use|show|depict|contain) "
    r"[^.!?]{0,120}\b(?:default empty (?:project|workspace)|"
    r"synthetic (?:project|data|workspace)|fictitious (?:project|data|workspace))\b",
    re.I,
)
_NO_PRIVATE = re.compile(
    r"\b(?:no|without) (?P<terms>[\w,\-\u2011\u2013 ]{10,260}) "
    r"(?:appear(?:s)?|(?:are|is) (?:included|present|shown)|(?:was|were) captured)\b",
    re.I,
)
_RESTRICTION = re.compile(
    r"\b(?:all rights reserved|non[- ]commercial|no derivatives|may not (?:be )?(?:use|copied|"
    r"reused|distributed|modify|modified)|(?:not|aren't|isn't) licensed|not covered|"
    r"separate (?:permission|licen[sc]e)|unless otherwise|license exception|licence exception|"
    r"exclude[ds]? from|outside the scope|with permission only|"
    r"permission (?:is )?required|cc[- ]by[- ](?:nc|nd|sa)|cc[- ]by[- ](?:2|3)\.\d)\b",
    re.I,
)
_SUBSET = re.compile(r"\b(?:except|only|unless|excluding|applies solely|part of the image)\b", re.I)
_RESTRICTION_TARGET = re.compile(r"\b(?:repository screenshots?|project screenshots?|screenshots?|captures?|figure assets?|images?)\b", re.I)
_THIRD_PARTY_SCOPE = re.compile(r"\b(?:third[- ]party|external|retained external|copied|retrieved)\b", re.I)
_ATTR = re.compile(
    r"(?im)^Suggested attribution:\s*\n\s*>\s*([^!\r\n]{4,230}?) by ([^,\r\n]{2,90}), "
    r"((?:19|20)\d{2}), licensed under CC BY 4\.0\.?\s*$",
)


@dataclass(frozen=True, slots=True)
class Claim:
    path: str
    sha256: str
    credit: str
    license: str
    source: str
    view_kind: str


def _plain(text, *, keep_quotes=False):
    """Remove fenced blocks, comments and HTML tags without following links."""
    out, fence, comment = [], None, False
    for line in text.splitlines():
        stripped = line.strip()
        if comment:
            comment = "-->" not in line
            continue
        if "<!--" in line:
            comment = "-->" not in line.split("<!--", 1)[1]
            continue
        mark = re.match(r"^ {0,3}(\x60{3,}|~{3,})", line)
        if mark:
            if fence and mark[1][0] == fence[0] and len(mark[1]) >= len(fence):
                fence = None
            elif not fence:
                fence = mark[1]
            continue
        if fence or (stripped.startswith(">") and not keep_quotes):
            continue
        out.append(line)
    return "\n".join(out)


def _sentences(text):
    return re.split(r"(?<=[.!?])\s+(?=[A-Z])|\n\s*\n+", text.replace("\r", ""))


def _scope_restricted(text, candidate_paths=()):
    for sentence in _sentences(text):
        clean = " ".join(sentence.split())
        by_path = any(path.casefold() in clean.casefold() for path in candidate_paths)
        if not (by_path or _RESTRICTION_TARGET.search(clean)):
            continue
        if (_RESTRICTION.search(clean) or
                (_SUBSET.search(clean) and (_TABLE_GRANT.search(clean) or _ROOT_GRANT.search(clean)))):
            if not by_path and re.match(r"(?i)^(?:this notice does not relicense third[- ]party|"
                                        r"external (?:papers|assets)|third[- ]party (?:papers|assets|screenshots))\b", clean):
                continue
            return True
    return False


def _permissions(preamble, readme, license_doc):
    legal = _plain(license_doc)
    if not (_ROOT_GRANT.search(" ".join(readme.split())) and
            _TABLE_GRANT.search(" ".join(preamble.split())) and
            re.search(r"\]\(" + re.escape(_CC_URL.rstrip("/")) + r"/?\)", legal) and
            re.search(r"\boriginal\b[\s\S]{0,200}\blicen[sc]ed under\b", legal, re.I)):
        return None
    eligible_privacy_clause = False
    for paragraph in re.split(r"\n[ \t]*\n", preamble):
        flat = " ".join(paragraph.split())
        if not _SAFE_CAPTURE.search(flat):
            continue
        for match in _NO_PRIVATE.finditer(flat):
            terms = match["terms"].casefold().replace("\u2011", "-").replace("\u2013", "-")
            # A real assurance must cover all three categories for the same capture scope.
            if (re.search(r"\b(?:private (?:\w+ ){0,2}(?:data|material|information|content)|"
                          r"personal (?:data|information|content)|patient data)\b", terms) and
                    re.search(r"\b(?:credentials?|passwords?|secrets?)\b", terms) and
                    re.search(r"\b(?:(?:unresolved|unlicensed|unauthori[sz]ed|unapproved) )?"
                              r"third[- ]party (?:media|assets|content|material)\b", terms) and
                    not re.search(r"\b(?:except|only|possibly|may|some)\b", terms)):
                eligible_privacy_clause = True
    attribs = list(_ATTR.finditer(_plain(license_doc, keep_quotes=True)))
    if not eligible_privacy_clause or len(attribs) != 1:
        return None
    work, person, year = attribs[0].groups()
    if not (_SAFE_TEXT.fullmatch(work) and _SAFE_NAME.fullmatch(person)
            and work.strip() == work and person.strip() == person):
        return None
    return f"{work} by {person}, {year}, licensed under CC BY 4.0."


def _cell(raw):
    if raw.startswith("\x60") and raw.endswith("\x60"):
        return raw[1:-1]
    return raw


def _kind(path, view):
    if "/" in path or _RISK.search(path.replace("_", " ")) or _RISK.search(view):
        return None
    if re.search(r"\b(?:mobile|tablet|responsive|phone|narrow)\b", path.replace("_", " ") + " " + view, re.I):
        return None
    dims = _DIMENSIONS.findall(view)
    if dims and any(int(w) < 768 or int(h) < 400 or int(w) <= int(h) for w, h in dims):
        return None
    home = bool(re.search(r"\b(?:homepage|home page|product overview|application overview|app overview)\b", view, re.I))
    work = bool(re.search(r"\b(?:project workspace|default workspace|empty workspace|workspace view)\b", view, re.I))
    return "homepage" if home and not work else "workspace" if work and not home else None


def claims(table_text, root_readme, content_license, table_path) -> list[Claim]:
    """Return unique homepage and workspace claims, or no claims on ambiguity."""
    if not isinstance(table_path, str) or table_path not in _ALLOWED_TABLES or any(
        not isinstance(value, str) or "\x00" in value or len(value) > limit
        for value, limit in ((table_text, _MAX_TABLE), (root_readme, _MAX_DOC), (content_license, _MAX_TABLE))
    ):
        return []
    table = _plain(table_text).splitlines()
    readme = _plain(root_readme)
    heads = [i for i, line in enumerate(table) if _HEADER.fullmatch(line.strip())]
    if len(heads) != 1 or heads[0] + 2 >= len(table):
        return []
    pos = heads[0]
    if not _RULE.fullmatch(table[pos + 1].strip()):
        return []
    preamble = "\n".join(table[:pos])
    credit = _permissions(preamble, readme, content_license)
    if not credit:
        return []
    accepted = {}
    names, digests = set(), set()
    directory = table_path.rpartition("/")[0]
    end = pos + 2
    for i, line in enumerate(table[pos + 2:], start=pos + 2):
        line = line.strip()
        if not line.startswith("|"):
            break
        end = i + 1
        match = _ROW.fullmatch(line)
        if not match or i - pos > _MAX_ROWS + 1:
            return []
        name, view, digest = match.groups()
        name, digest = _cell(name), _cell(digest)
        if (not _REL_NAME.fullmatch(name) or
                any(part.endswith(".") or _RESERVED.match(part) for part in name.split("/")) or
                not re.fullmatch(r"[0-9a-fA-F]{64}", digest) or
                not _VIEW.fullmatch(view) or name.casefold() in names or digest.lower() in digests):
            return []
        names.add(name.casefold())
        digests.add(digest.lower())
        if not re.search(r"\.(?:png|jpe?g|webp)\Z", name, re.I):
            continue
        role = _kind(name, view)
        if role:
            if role in accepted:
                return []
            accepted[role] = Claim(f"{directory}/{name}", digest.lower(), credit, "CC-BY-4.0", table_path, role)
    if set(accepted) != {"homepage", "workspace"}:
        return []
    paths = tuple(claim.path for claim in accepted.values())
    # Additional restrictions can be project-authored anywhere, even after the table.
    for text in (preamble + "\n" + "\n".join(table[end:]), readme, _plain(content_license)):
        if _scope_restricted(text, paths + tuple(path.rpartition("/")[2] for path in paths)):
            return []
    return [accepted["homepage"], accepted["workspace"]]
