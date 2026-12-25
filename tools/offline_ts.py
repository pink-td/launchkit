"""Dependency-free TypeScript module transformation for the offline browser.

Project bytes are passed only as stdin to a pinned single-file transformer.
Its output is returned as bytes, never evaluated here and never written to disk.
The strict import graph is admission control, not a browser security sandbox.
"""
from __future__ import annotations

from collections.abc import Mapping
import hashlib
from html.parser import HTMLParser
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import time

ROOT = Path(__file__).resolve().parents[1]
from tools.source_preview_dependencies import dependency_root
DEPENDENCIES = dependency_root(ROOT)
BIN = DEPENDENCIES / "node_modules" / "@esbuild" / "win32-x64" / "esbuild.exe"
DIGEST = "ec02ee9b14ab332416fedd10614dfb80eed5304d94f67745067c011934a8c3c3"
VERSION = "0.28.1"
MAX_HTML = 256 * 1024
MAX_FILE = 160 * 1024
MAX_TOTAL = 512 * 1024
MAX_OUTPUT = 1024 * 1024
MAX_FILES = 12
TOTAL_SECONDS = 15
FILE_SECONDS = 3

class Unsupported(ValueError):
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)

def _sha(b):
    return hashlib.sha256(b).hexdigest()

def _path(s):
    if not isinstance(s, str) or not 0 < len(s) <= 180:
        raise Unsupported("invalid_static_module_path")
    parts = s.split("/")
    if len(parts) > 14 or any(
        not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}", p) or p.endswith(".")
        or re.fullmatch(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?", p, re.I)
        or re.fullmatch(r"(?:node_modules|vendor|test|tests|fixtures?|secrets?|credentials?)(?:\..*)?", p,re.I)
        for p in parts
    ):
        raise Unsupported("invalid_static_module_path")
    return s

def _relative(owner, ref):
    if not isinstance(ref, str) or not ref.startswith("./"):
        raise Unsupported("relative_explicit_module_required")
    ref = _path(ref[2:])
    value = _path((owner.rpartition("/")[0] + "/" + ref).lstrip("/"))
    if PurePosixPath(value).suffix not in (".ts", ".js") or value.endswith(".d.ts"):
        raise Unsupported("only_ts_or_js_modules_allowed")
    return value

def _bytes(files, path, maximum):
    try:
        data = files.get(path) if isinstance(files, Mapping) else files(path)
    except (KeyError, OSError, ValueError):
        raise Unsupported("static_module_missing") from None
    if not isinstance(data, bytes) or not data:
        raise Unsupported("static_module_missing")
    if len(data) > maximum:
        raise Unsupported("static_module_file_budget")
    return data

class _Entry(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.scripts = []
        self.blocked = False

    def handle_starttag(self, tag, attrs):
        if tag == "base":
            self.blocked = True
        if tag != "script":
            return
        a = dict(attrs)
        if len(attrs) != len(a):
            self.blocked = True
        typ = (a.get("type") or "").strip().lower()
        if typ in ("application/json", "application/ld+json") and "src" not in a:
            return
        if typ != "module" or not a.get("src") or any(
            k in a for k in ("integrity", "nomodule", "crossorigin")
        ):
            self.blocked = True
            return
        self.scripts.append(a["src"])

    def handle_startendtag(self, tag, attrs):
        if tag in ("base", "script"):
            self.blocked = True

def _root_module(entry, html):
    p = _Entry()
    try:
        p.feed(html.decode("utf-8-sig"))
        p.close()
    except (UnicodeError, ValueError, AssertionError):
        raise Unsupported("invalid_static_html") from None
    if p.blocked or len(p.scripts) != 1:
        raise Unsupported("one_external_es_module_entry_required")
    ref = p.scripts[0]
    if not ref.startswith((".", "/")) and ":" not in ref:
        ref = "./" + ref
    result = _relative(entry, ref)
    if not result.endswith(".ts"):
        raise Unsupported("direct_typescript_entry_required")
    return result

def _trusted_bin():
    # Check every ancestor for reparse points (including Windows junctions).
    if BIN.resolve() != BIN or not BIN.is_file():
        raise Unsupported("pinned_transformer_unavailable")
    for p in (BIN, *BIN.parents):
        if p.is_symlink() or getattr(p, "is_junction", lambda: False)():
            raise Unsupported("pinned_transformer_unavailable")
        if p == DEPENDENCIES:
            break
    try:
        if not 1_000_000 < BIN.stat().st_size < 16_000_000:
            raise Unsupported("pinned_transformer_hash_mismatch")
        with BIN.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != DIGEST:
                raise Unsupported("pinned_transformer_hash_mismatch")
    except OSError:
        raise Unsupported("pinned_transformer_unavailable") from None
    return BIN

def _transform(binary, data, ext, timeout):
    # No entry file, bundle, resolver, source map, plugins or discovered config.
    # In transform mode the current directory never contains repository files.
    cmd = [str(binary), "--loader=" + ext[1:], "--format=esm", "--target=es2020",
           "--charset=ascii", "--log-level=error",
           '--tsconfig-raw={"compilerOptions":{"verbatimModuleSyntax":true}}']
    env = {k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR")}
    env.update(GOMAXPROCS="2", GOMEMLIMIT="96MiB")
    try:
        r = subprocess.run(cmd, input=data, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                           cwd=ROOT, env=env, timeout=timeout,
                           shell=False, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise Unsupported("static_transform_deadline") from None
    except OSError:
        raise Unsupported("pinned_transformer_unavailable") from None
    if r.returncode or not r.stdout.strip():
        raise Unsupported("static_module_transform_failed")
    return r.stdout

# After esbuild normalization the scanner intentionally rejects ambiguous JS
# constructs. It never reads source paths from regex, templates or escaped
# specifiers. Restriction is preferable to guessing at an import graph.
_TOKEN = re.compile(
    r"""(?P<space>\s+)|(?P<comment>//[^\r\n]*|/\*[\s\S]*?\*/)|"""
    r"""(?P<str>"(?:\\[\s\S]|[^"\\\r\n])*"|'(?:\\[\s\S]|[^'\\\r\n])*')|"""
    r"""(?P<name>[A-Za-z_$][A-Za-z0-9_$]*)|(?P<punct>.)""",
    re.ASCII,
)
def _imports(output):
    try:
        source = output.decode("ascii")
    except UnicodeError:
        raise Unsupported("unrecognized_static_module_syntax") from None
    tokens = []
    for m in _TOKEN.finditer(source):
        kind, v = m.lastgroup, m.group()
        if kind in ("space", "comment"):
            continue
        if kind == "punct" and v in ("/", "\\", chr(96), '"', "'"):
            raise Unsupported("unrecognized_static_module_syntax")
        tokens.append((kind, v))
        if len(tokens) > 120_000:
            raise Unsupported("static_module_token_budget")
    out = []
    for i, (kind, v) in enumerate(tokens):
        if kind != "name":
            continue
        if v in ("require", "module", "__require", "eval", "Function"):
            raise Unsupported("runtime_module_loading_not_supported")
        if v == "import":
            j = i + 1
            if j >= len(tokens):
                raise Unsupported("static_import_syntax_required")
            if tokens[j][0] != "str":
                # Matches ordinary named/default/namespace forms emitted by esbuild.
                if tokens[j][0] != "name" and tokens[j][1] not in ("{", "*"):
                    raise Unsupported("runtime_module_loading_not_supported")
                braced = 0
                while j < min(len(tokens), i+300):
                    token = tokens[j][1]
                    if token == "{":
                        braced += 1
                    elif token == "}":
                        braced -= 1
                    elif token == "from" and braced == 0:
                        break
                    if braced < 0 or token in ("(", ")") or tokens[j][0] == "str" and braced == 0:
                        raise Unsupported("static_import_syntax_required")
                    if token == ";":
                        raise Unsupported("static_import_syntax_required")
                    j += 1
                if j >= len(tokens) or tokens[j][1] != "from" or braced:
                    raise Unsupported("static_import_syntax_required")
                j += 1
            if j+1 >= len(tokens) or tokens[j][0] != "str" or tokens[j+1][1] != ";":
                raise Unsupported("static_import_syntax_required")
            ref = tokens[j][1][1:-1]
            if "\\" in ref:
                raise Unsupported("relative_explicit_module_required")
            out.append(ref)
        if v == "export" and i+1 < len(tokens) and tokens[i+1][1] == "*":
            # Normalizer can keep export-star. No assertions or dynamic specifiers.
            if i+4 >= len(tokens) or tokens[i+2][1] != "from" or tokens[i+3][0] != "str" or tokens[i+4][1] != ";":
                raise Unsupported("static_reexport_syntax_required")
            out.append(tokens[i+3][1][1:-1])
    return tuple(dict.fromkeys(out))

def compile_static(entry, files):
    """Return ({canonical virtual JS path: bytes}, evidence receipt).

    files is a validated ZIP-member mapping or a callback taking one canonical
    relative path. Unreachable members and files on disk are never opened.
    Serve only the returned graph as JS under the existing offline browser
    with the unchanged routing/CSP limits. Raises Unsupported(reason) on refusal.
    """
    entry = _path(entry)
    if not entry.endswith(".html"):
        raise Unsupported("static_html_entry_required")
    html = _bytes(files, entry, MAX_HTML)
    head = _root_module(entry, html)
    binary = _trusted_bin()
    pending = [head]
    transformed = {}
    seen_case = {}
    evidence = []
    total_in = len(html)
    total_out = 0
    deadline = time.monotonic() + TOTAL_SECONDS
    while pending:
        path = pending.pop(0)
        if path in transformed:
            continue
        if len(transformed) >= MAX_FILES:
            raise Unsupported("static_module_graph_budget")
        key = path.casefold()
        if key in seen_case and seen_case[key] != path:
            raise Unsupported("ambiguous_static_module_case")
        seen_case[key] = path
        content = _bytes(files, path, MAX_FILE)
        total_in += len(content)
        if total_in > MAX_TOTAL:
            raise Unsupported("static_module_total_input_budget")
        remain = deadline - time.monotonic()
        if remain <= 0:
            raise Unsupported("static_transform_deadline")
        ext = PurePosixPath(path).suffix
        result = _transform(binary, content, ext, min(FILE_SECONDS, remain))
        total_out += len(result)
        if total_out > MAX_OUTPUT:
            raise Unsupported("static_module_total_output_budget")
        imports = [_relative(path, ref) for ref in _imports(result)]
        transformed[path] = result
        pending.extend(x for x in imports if x not in transformed and x not in pending)
        evidence.append(dict(path=path, loader=ext[1:], inputSha256=_sha(content),
                             outputSha256=_sha(result), inputBytes=len(content),
                             outputBytes=len(result), imports=imports))
    return transformed, dict(schema="studio/static-ts-transform/v1", entry=entry, moduleEntry=head,
                             htmlSha256=_sha(html), transformer="esbuild/" + VERSION,
                             toolSha256=DIGEST, compilerSha256=DIGEST, mode="stdin-single-file", transformMode="stdin-single-file", bundled=False,
                             projectConfigRead=False, projectCodeExecutedOnHost=False, hostExecutedProjectCode=False,
                             sourceFiles=evidence, totalInputBytes=total_in, totalOutputBytes=total_out,
                             limits=dict(maxFiles=MAX_FILES, maxFileBytes=MAX_FILE,
                                         maxInputBytes=MAX_TOTAL, maxOutputBytes=MAX_OUTPUT,
                                         deadlineSeconds=TOTAL_SECONDS))
