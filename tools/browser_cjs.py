"""Narrow acyclic browser CommonJS bridge; static admission, never host eval.

This neither sandboxes nor proves behavior. Execute only in the existing isolated
browser, with independently admitted/pinned assets and a complete known DAG.
Use only under caller policy accepting eager ESM dependency initialization and
fixed production; requested named exports are end-of-evaluation snapshots.
"""
from __future__ import annotations

import functools
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

ROOT = Path(__file__).resolve().parents[1]
AST_PATH = ROOT / "tools" / "browser_cjs_ast.cjs"
AST_SHA = "5a581eb5cf78762693a936162ede2df896b415b05b0f6c1d35fe40d340e56c3a"
MAX_SOURCE = 256 * 1024
NAME = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]{0,127}")
REL = re.compile(r"(?:\./|(?:\.\./)+)(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*")
VIRTUAL = re.compile(r"\./(?:[A-Za-z0-9_-][A-Za-z0-9_.-]*/)*[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(?:m?js)")
BARE = re.compile(r"(?:@[a-z0-9][a-z0-9._-]*/)?[a-z0-9][a-z0-9._-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*")
HOST_MODULES = frozenset("assert async_hooks buffer child_process cluster console constants crypto dgram dns domain events fs http http2 https module net os path perf_hooks process punycode querystring readline repl sqlite stream string_decoder sys test timers tls trace_events tty url util v8 vm wasi worker_threads zlib".split())
IDENT = re.compile(r"[A-Za-z0-9@/_.:-]{1,220}")


class Refuse(ValueError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


def need(ok, code):
    if not ok:
        raise Refuse(code)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def libpath(p):
    return (isinstance(p, str) and len(p) <= 165 and
            (REL.fullmatch(p) or BARE.fullmatch(p)) and (p.startswith(".") or p.split("/",1)[0] not in HOST_MODULES))


def source_bytes(source):
    if type(source) is str:
        try:
            source = source.encode("ascii")
        except UnicodeError as e:
            raise Refuse("cjs_source_ascii_required") from e
    need(type(source) is bytes and 0 < len(source) <= MAX_SOURCE and
         all(b in (9,10,13) or 32 <= b < 127 for b in source), "cjs_source_ascii_or_budget")
    return source


@functools.lru_cache(maxsize=16)
def analyze(source, *, isolated_dom_feature=False):
    """Analyze once before dependency resolution with the fixed local parser."""
    need(type(isolated_dom_feature) is bool,"cjs_invalid_isolation_profile")
    data = source_bytes(source)
    from tools.offline_react import _ast_tool
    node_info=_ast_tool()
    need(node_info, "cjs_trusted_node_unavailable")
    node=node_info[0]
    temporary=ROOT/"workbench"/"tmp"
    need(temporary.resolve(strict=True)==temporary and temporary.is_dir(),"cjs_copy_temp_required")
    try:
        need(AST_PATH.resolve(strict=True) == AST_PATH and AST_PATH.is_file() and AST_PATH.stat().st_size == 17_596 and
             all(not p.is_symlink() and not getattr(p, "is_junction", lambda: False)()
                 for p in (ROOT, AST_PATH.parent, AST_PATH)) and
             not (getattr(AST_PATH.lstat(), "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) and
             digest(AST_PATH.read_bytes()) == AST_SHA, "cjs_ast_identity_changed")
        env = {k:v for k,v in os.environ.items() if k.upper() in ("WINDIR","SYSTEMROOT")}
        env.update({k:str(temporary) for k in ("TEMP","TMP","TMPDIR")})
        cmd=[str(node),str(AST_PATH)]
        if isolated_dom_feature:cmd.append("--isolated-dom-feature-probe")
        run = subprocess.run(cmd, input=data, capture_output=True, shell=False,
                             cwd=AST_PATH.parent, env=env, timeout=7,
                             creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise Refuse("cjs_ast_unavailable") from e
    if run.returncode:
        message = run.stderr.strip().decode("ascii", errors="replace")
        raise Refuse(message if re.fullmatch(r"[a-z][a-z0-9_]{1,90}",message) else "cjs_ast_failed")
    need(len(run.stdout)<32_768 and not run.stderr, "cjs_ast_bad_response")
    try:
        a = json.loads(run.stdout)
    except ValueError as e:
        raise Refuse("cjs_ast_bad_response") from e
    need(type(a) is dict and set(a) in ({"requires","namedExports","selectors","wholeExport"},
         {"requires","namedExports","selectors","wholeExport","productionRedirect"}) and
         type(a.get("requires")) is list and len(a["requires"])<=32 and all(libpath(x) for x in a["requires"]),
         "cjs_require_path_not_admitted")
    return a


def ident(s):
    return isinstance(s,str) and bool(IDENT.fullmatch(s))


def verify_graph(graph, module_id, direct):
    """Require complete graph and reject reachable cycles. Graph provenance is caller-owned."""
    need(type(graph) is dict and 0 < len(graph)<=100 and ident(module_id) and module_id in graph,
         "cjs_closed_dependency_graph_required")
    for parent, edges in graph.items():
        need(ident(parent) and type(edges) in (list,tuple) and len(edges)<=32 and
             all(ident(x) and x in graph for x in edges) and len(set(edges))==len(edges),
             "cjs_closed_dependency_graph_required")
    need(set(graph[module_id])==set(direct),"cjs_graph_edges_mismatch")
    visited, active = set(),set()
    def visit(m):
        need(m not in active,"cjs_dependency_cycle")
        if m in visited:return
        active.add(m)
        for x in graph[m]:visit(x)
        active.remove(m)
        visited.add(m)
    visit(module_id)


def wrap(source,resolved_map,exported_named_requests,*,graph=None,module_id=None,isolated_dom_feature=False):
    """Return wrapped browser ESM bytes and receipt.

    resolved_map exactly covers analyze(source).requires; each row uses path/kind.
    Paths are caller-owned relative virtual sibling/child ESM routes, not hosts.
    cjs-default additionally requires moduleId and complete acyclic graph.
    Selector mode forwards names only from verifiedNamedExports on the target's
    trusted row, not from caller spelling alone.
    """
    data = source_bytes(source)
    a = analyze(data,isolated_dom_feature=isolated_dom_feature)
    deps = a["requires"]
    need(type(resolved_map) is dict and set(resolved_map)==set(deps),"cjs_resolved_edges_mismatch")
    need(type(exported_named_requests) in (list,tuple) and len(exported_named_requests)<=100 and
         all(isinstance(x,str) and NAME.fullmatch(x) for x in exported_named_requests) and
         len(set(exported_named_requests))==len(exported_named_requests), "cjs_named_request_invalid")
    requested=[x for x in exported_named_requests if x!="default"]
    imports, rows, cjs_edges, paths = [],[],[],{}
    for i, name in enumerate(deps):
        row=resolved_map[name]
        need(type(row) is dict and set(row)<= {"path","kind","moduleId","verifiedNamedExports"},
             "cjs_invalid_resolved_dependency")
        path,kind=row.get("path"),row.get("kind")
        need(isinstance(path,str) and len(path)<=165 and VIRTUAL.fullmatch(path) and
             kind in ("cjs-default","esm-default","esm-namespace") and
             (path not in paths or paths[path]==(kind,row.get("moduleId"))),
             "cjs_invalid_resolved_dependency")
        paths[path]=(kind,row.get("moduleId"))
        symbol=f"__studioCjs_dep{i}"
        if kind=="cjs-default":
            dep=row.get("moduleId")
            need(ident(dep),"cjs_closed_dependency_graph_required")
            cjs_edges.append(dep)
        else:
            need("moduleId" not in row,"cjs_invalid_resolved_dependency")
        imports.append(f'import {"* as " if kind=="esm-namespace" else ""}{symbol} from {json.dumps(path)};')
        rows.append((name,path,kind,symbol))
    if cjs_edges or graph is not None:
        verify_graph(graph,module_id,cjs_edges)
    redirect=a.get("productionRedirect")
    source_text=data.decode("ascii")
    requested=sorted(requested)
    if redirect:
        entry=resolved_map[redirect]
        need(entry["kind"]=="cjs-default","cjs_selector_target_not_cjs")
        proof=entry.get("verifiedNamedExports",[])
        need(type(proof) in (list,tuple) and len(proof)<=100 and
             all(isinstance(x,str) and NAME.fullmatch(x) for x in proof) and
             set(requested)<=set(proof), "cjs_named_export_not_proven")
        out=imports+["const __studioCjs_result = __studioCjs_dep0;"]
    else:
        need(set(requested)<=set(a["namedExports"]), "cjs_named_export_not_proven")
        for x in reversed(a["selectors"]):
            source_text=source_text[:x["lo"]]+'"production"'+source_text[x["hi"]:]
        out=imports+["function __studioCjs_require(key) { switch(key) {"]
        out += [f"case {json.dumps(name)}: return {symbol};" for name,path,kind,symbol in rows]
        out += ["default: throw new Error('Unmapped CommonJS dependency');", "} }",
                "const __studioCjs_module = {exports:{}};",
                "(function(exports, require, module) {",source_text,
                "}).call(__studioCjs_module.exports, __studioCjs_module.exports, __studioCjs_require, __studioCjs_module);",
                "const __studioCjs_result = __studioCjs_module.exports;"]
    out.append("export default __studioCjs_result;")
    for i,name in enumerate(requested):
        out+= [f"const __studioCjs_named{i} = __studioCjs_result[{json.dumps(name)}];",
               f"export {{__studioCjs_named{i} as {name}}};"]
    encoded=("\n".join(out)+"\n").encode("ascii")
    return encoded, {
        "mode":"browser-cjs-production-selector" if redirect else "browser-cjs-strict-acyclic",
        "productionRedirect":redirect, "hostExecutedPackageCode":False, "liveNamedExports":False,
        "sourceSha256":digest(data), "outputSha256":digest(encoded), "parserSha256":AST_SHA,
        "requires":[dict(specifier=n,path=p,kind=k) for n,p,k,_s in rows],
        "exportedNamed":requested, "browserIsolationRequired":True,"exactNativeDomFeatureProbe":isolated_dom_feature,
    }
