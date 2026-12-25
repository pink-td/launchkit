"""Qualified dependency-free React client preview on the existing offline browser.

Only fixed local or exact official production package bytes are linked.
Repository modules never enter a host resolver and are submitted as stdin for
a transform. No server emulation, launch scripts or data synthesis.
"""
from __future__ import annotations

import hashlib
from contextvars import ContextVar
import json
import os
from pathlib import Path, PurePosixPath
import posixpath
import re
import subprocess
import time
from collections.abc import Mapping
try:
    from . import offline_ts as ts
except ImportError:
    import offline_ts as ts

EXT = (".tsx", ".ts", ".jsx", ".js", ".mjs")
DOTTED_MODULE_STEMS=frozenset((".actions",".client",".component",".constants",".context",".hooks",
                               ".model",".reducer",".schema",".selectors",".slice",".store",
                               ".style",".styles",".types",".utils"))
PREFIX = "__studio_vendor__/"
VENDOR = ("react-runtime.mjs", "react.mjs", "react-dom-client.mjs", "jsx-runtime.mjs")
VERSION = {"react":"19.2.4", "react-dom":"19.2.4", "scheduler":"0.27.0"}
MIT = "da6d3703ed11cbe42bd212c725957c98da23cbff1998c05fa4b3d976d1a58e93"
METADATA = {
    "react":"e60b92f6031f023907bbfab8f96e63e44307776ec1488f310ba61d41b8cda8cc",
    "react-dom":"b8448092689c7e6191595a98526ced808288f35138d97fbce5801a94922e3c36",
    "scheduler":"393bb96b7e481bf50189a1a02c7e0e7f4d01acba5abc6fbe7d214638624462fc",
}
LOCK = {
    "react":("react/cjs/react.production.js","6a3554a5287116df819640334924348287618dcdcd7124a05eb126dcbbecd5f9",()),
    "react-dom":("react-dom/cjs/react-dom.production.js","7a5e56724be242e34ddc14f9d0dc7fc6a32f1367ae994f02d3699b00c085eff4",("react",)),
    "react-dom/client":("react-dom/cjs/react-dom-client.production.js","764ffa6adc2c9b02b4dc00f4a58ef13d050e7825898bd9e5dc808d3a3f9d4bb9",("scheduler","react","react-dom")),
    "scheduler":("scheduler/cjs/scheduler.production.js","679adff761d31e9426604f80c0e99be44a3e6f4c6834b0218ecf0312a67c171f",()),
    "react/jsx-runtime":("react/cjs/react-jsx-runtime.production.js","1e46f15002696985e80c61d47aaa30dabb03c954270a690f5f7dfbbacfa9002b",()),
}
BARE = {"react":VENDOR[1],"react-dom/client":VENDOR[2],"react/jsx-runtime":VENDOR[3]}
BLOCKED = {"require","__require","module","eval","Function","Bun","Deno","XMLHttpRequest",
           "WebSocket","EventSource","fetch","WebTransport","Worker","SharedWorker","ServiceWorker",
           "importScripts","sendBeacon","showOpenFilePicker","showDirectoryPicker"}
MAX_FILES = 42
MAX_VENDOR_BYTES = 1050000
SECONDS = 33

Unsupported = ts.Unsupported

def _sha(b):
    return hashlib.sha256(b).hexdigest()

def _locked(rel, digest, limit):
    root=ts.DEPENDENCIES/"node_modules"
    path=root/rel
    try:
        if path.resolve(strict=True)!=path or not path.is_relative_to(root):
            raise Unsupported("react_vendor_path_not_pinned")
        for folder in (path,*path.parents):
            if folder.is_symlink() or getattr(folder,"is_junction",lambda:False)():
                raise Unsupported("react_vendor_path_not_pinned")
            if folder==ts.DEPENDENCIES:
                break
        if not 0<path.stat().st_size<=limit:
            raise Unsupported("react_vendor_input_size")
        raw=path.read_bytes()
    except OSError:
        raise Unsupported("react_vendor_source_unavailable") from None
    if _sha(raw)!=digest:
        raise Unsupported("react_vendor_source_hash_mismatch")
    return raw

def _run(binary,data,ext,deadline,vendor=False,*,production_vendor=False,jsx_source="react"):
    if time.monotonic()>=deadline:
        raise Unsupported("react_transform_deadline")
    cmd=[str(binary),"--loader="+ext.lstrip("."),"--format=esm","--target=es2020",
         "--charset=ascii","--log-level=error",
         '--tsconfig-raw={"compilerOptions":{"verbatimModuleSyntax":true}}']
    if ext in (".tsx",".jsx"):
        if not isinstance(jsx_source,str) or not re.fullmatch(r"(?:@[a-z0-9][a-z0-9_.-]*/)?[a-z0-9][a-z0-9_.-]{0,75}",jsx_source):
            raise Unsupported("invalid_static_jsx_import_source")
        cmd+=["--jsx=automatic","--jsx-import-source="+jsx_source]
    if vendor:
        cmd+=["--minify","--legal-comments=inline"]
    if production_vendor:
        if vendor or ext!=".js":raise Unsupported("conflicting_trusted_transform_profiles")
        cmd+=['--define:process.env.NODE_ENV="production"',"--ignore-annotations","--tree-shaking=false"]
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR")}
    env.update(GOMAXPROCS="2",GOMEMLIMIT="96MiB")
    try:
        p=subprocess.run(cmd,input=data,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
            cwd=binary.parent,env=env,timeout=min(5 if vendor else 3,deadline-time.monotonic()),
            shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    except subprocess.TimeoutExpired:
        raise Unsupported("react_transform_deadline") from None
    except OSError:
        raise Unsupported("pinned_transformer_unavailable") from None
    if p.returncode or not p.stdout.strip():
        raise Unsupported("react_module_transform_failed")
    return p.stdout

def _vendor(binary,deadline):
    locks=[]
    for pkg,wanted in VERSION.items():
        rel=pkg+"/package.json"; data=_locked(rel,METADATA[pkg],8000)
        md=json.loads(data)
        if md.get("version")!=wanted or md.get("license")!="MIT":
            raise Unsupported("react_vendor_package_not_qualified")
        locks.append({"path":rel,"sha256":METADATA[pkg]})
        rel=pkg+"/LICENSE"; lic=_locked(rel,MIT,3000);locks.append({"path":rel,"sha256":MIT})
    notice="/*! React 19.2.4; ReactDOM 19.2.4; Scheduler 0.27.0. "+lic.decode("ascii").replace("*/","* /")+" */\n"
    pieces=[notice,"const modules=Object.create(null),loaded=Object.create(null);\n"]
    allowed={}
    exports={}
    for name,(rel,digest,edges) in LOCK.items():
        raw=_locked(rel,digest,550000);text=raw.decode("utf8")
        deps=tuple(re.findall(r'\brequire\("([^"]+)"\)',text))
        if deps!=edges:
            raise Unsupported("react_vendor_dependency_graph_changed")
        locks.append({"path":rel,"sha256":digest,"requires":list(deps)})
        allowed[name]=list(edges)
        exports[name]=sorted(set(re.findall(r'\bexports\.([A-Za-z_$][\w$]*)\s*=',text)))
        pieces.append("modules["+json.dumps(name)+"]=function(module,exports,require){\n"+text+"\n};\n")
    pieces.append("const edges="+json.dumps(allowed,separators=(",",":"))+";\n")
    pieces.append("""function take(name){
  if(loaded[name])return loaded[name].exports;
  if(!Object.hasOwn(edges,name))throw Error("Unavailable local React component");
  const cell={exports:{}};loaded[name]=cell;
  modules[name](cell,cell.exports,next=>{
    if(!edges[name].includes(next))throw Error("Unavailable local React edge");
    return take(next);
  });
  return cell.exports;
}
const R=take("react"),C=take("react-dom/client"),J=take("react/jsx-runtime");
export {R,C,J};""")
    runtime=_run(binary,"".join(pieces).encode(),".js",deadline,True)
    if len(runtime)>MAX_VENDOR_BYTES or b"Permission is hereby granted" not in runtime:
        raise Unsupported("react_vendor_output_not_qualified")
    out={PREFIX+VENDOR[0]:runtime}
    for key,name,sym in (("react",VENDOR[1],"R"),("react-dom/client",VENDOR[2],"C"),("react/jsx-runtime",VENDOR[3],"J")):
        names=','.join(exports[key])
        if not names:
            raise Unsupported("react_vendor_exports_not_qualified")
        # Wrapper and transpiled JSX always import the very same runtime module.
        out[PREFIX+name]=(f'import {{{sym}}} from "./{VENDOR[0]}";\n'
                          f'export const {{{names}}}={sym};\nexport default {sym};\n').encode()
    return out,locks


INSTALLED_LOCK = {
    "LICENSE.txt": "da6d3703ed11cbe42bd212c725957c98da23cbff1998c05fa4b3d976d1a58e93",
    "PROVENANCE.json": "398688f20b3e603fc8e02c42a5a391a0a7fdcd650d33aa493d321ef6c4da84d8",
    "jsx-runtime.mjs": "d85009cfd3498f28cc36dc316824a85080dd6f79abc46bf061c15489dff0ee85",
    "react-dom-client.mjs": "819d31bdc1b3331e5fcd68fa194db8131ae680dbd63ebc10f4fd2028af16571f",
    "react-runtime.mjs": "94595611eda4805dad2986ea04087da928d1e2e24010c59f1778d3f201a8fb6c",
    "react.mjs": "aed9cab748ccac867b58ddfdde71e91c97d23e2523bb1acd4f2dc571f10e864c"
}
VENDOR_HOME=ts.DEPENDENCIES/"tools"/"vendor_local_react"
CSS_CAP=80*1024
MAX_CSS=6

def runtime_profiles():
    base=[(VERSION,VENDOR_HOME,INSTALLED_LOCK)]
    newer=ts.DEPENDENCIES/"tools"/"vendor_local_react18"
    if REACT18_LOCK:base.append(({"react":"18.3.1","react-dom":"18.3.1","scheduler":"0.23.2"},newer,REACT18_LOCK))
    return base

# Exact audited hash profile, installed only when the four generated wrappers and
# the attribution/official package provenance have been frozen in this copy.
REACT18_LOCK={
    "react-runtime.mjs":"9d95f54fb2bb7ef36fb2d560a9cb3d0b5080c99cb982fcef5a8ff75990f2cfb1",
    "react.mjs":"0b697bc60e6244effe551851fd7bc0a7f75ddbd83d841e55da392a962bd0871c",
    "react-dom-client.mjs":"962ddd6f21001f6496352dba3425d7b5e3f2288ad0fb8ccb431e05cc801095b4",
    "jsx-runtime.mjs":"d85009cfd3498f28cc36dc316824a85080dd6f79abc46bf061c15489dff0ee85",
    "LICENSE.txt":"52412d7bc7ce4157ea628bbaacb8829e0a9cb3c58f57f99176126bc8cf2bfc85",
    "PROVENANCE.json":"d4f2212df00144098b874b6ca39dc28c52a71041cc4beb943d5d83f63f404572"
}

REACT18_DOM_EXTENSION={
    "react-runtime-dom.mjs":"d5946acd5543cfaf97f06fdd7669d5c2f82be51027b7f68d8ad8982aa933eb97",
    "react-dom.mjs":"563c2e164468b29220ddcbd2908e5373f2e49462acef3dc87916ed834c06e042"
}

def _installed_vendor(home,locks):
    if set(locks) != set(VENDOR+("LICENSE.txt","PROVENANCE.json")):
        raise Unsupported("local_react_runtime_not_provisioned")
    out={}
    for name,digest in locks.items():
        f=home/name
        try:
            if f.resolve(strict=True)!=f or f.is_symlink() or getattr(home,"is_junction",lambda:False)():
                raise Unsupported("react_runtime_path_not_pinned")
            if not 0<f.stat().st_size<=MAX_VENDOR_BYTES:
                raise Unsupported("react_runtime_size_invalid")
            raw=f.read_bytes()
        except OSError:
            raise Unsupported("local_react_runtime_unavailable") from None
        if _sha(raw)!=digest:
            raise Unsupported("local_react_runtime_hash_mismatch")
        if name in VENDOR:
            out[PREFIX+name]=raw
    if home.name=='vendor_local_react18':
        for name,digest in REACT18_DOM_EXTENSION.items():
            f=home/name
            if (f.resolve(strict=True)!=f or f.is_symlink() or f.stat().st_size>MAX_VENDOR_BYTES
                    or getattr(home,'is_junction',lambda:False)()):
                raise Unsupported('react_dom_extension_path_invalid')
            raw=f.read_bytes()
            if _sha(raw)!=digest:raise Unsupported('react_dom_extension_hash_mismatch')
            # All default wrappers import the exact same virtual singleton.
            virtual_name=VENDOR[0] if name=='react-runtime-dom.mjs' else name
            out[PREFIX+virtual_name]=raw
    return out


def _mapping_json(raw,reason):
    def unique(pairs):
        ans={}
        for k,v in pairs:
            if k in ans:raise ValueError("duplicate key")
            ans[k]=v
        return ans
    try:obj=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,UnicodeError):raise Unsupported(reason) from None
    if not isinstance(obj,dict):raise Unsupported(reason)
    return obj


def _compatible(decl,current):
    if decl==current:return True
    if not isinstance(decl,str) or not re.fullmatch(r"[~^]\d+\.\d+\.\d+",decl):return False
    lower=tuple(map(int,decl[1:].split('.')));want=tuple(map(int,current.split('.')))
    return want>=lower and (want[:1]==lower[:1] if decl[0]=='^' and lower[0]>=1 else want[:2]==lower[:2])


def _pinned_runtime_provenance(profile):
    _,home,locks=profile
    prov=home/'PROVENANCE.json'
    try:
        if (not prov.is_file() or prov.resolve(strict=True)!=prov or not prov.is_relative_to(ts.ROOT) or
                any(x.is_symlink() or getattr(x,'is_junction',lambda:False)()
                    for x in (prov,home,home.parent,ts.ROOT)) or not 1<=prov.stat().st_size<=MAX_VENDOR_BYTES):
            raise Unsupported('react_runtime_provenance_unavailable')
        ancestry=prov.read_bytes()
    except OSError:
        raise Unsupported('react_runtime_provenance_unavailable') from None
    if _sha(ancestry)!=locks.get('PROVENANCE.json'):
        raise Unsupported('react_runtime_provenance_mismatch')
    return _mapping_json(ancestry,'react_runtime_provenance_invalid')


def _package(base,files,has):
    names=('react','react-dom')
    manifest=posixpath.join(base,'package.json')
    lockpath=posixpath.join(base,'package-lock.json')
    yarnpath=posixpath.join(base,'yarn.lock')
    raw=ts._bytes(files,manifest,80*1024);obj=_mapping_json(raw,'invalid_react_dependency_manifest')
    deps=obj.get('dependencies')
    if not isinstance(deps,dict) or not set(names)<=set(deps) or len(deps)>180:
        raise Unsupported('explicit_react_dom_client_dependencies_required')
    if any(k in deps for k in ("next","react-server-dom-webpack","react-native","gatsby","@remix-run/node","@react-router/node")):
        raise Unsupported("react_server_or_native_project_not_client_static")
    locksha=None;basis='exact package.json declarations';profile=None;lock=None;yarn_receipt={};binding='manifest-version-only'
    if has(lockpath):
        lockraw=ts._bytes(files,lockpath,350*1024);lock=_mapping_json(lockraw,'invalid_react_npm_lock')
        if lock.get('lockfileVersion') not in (2,3):
            raise Unsupported('unsupported_react_npm_lock_version')
        packages=lock.get('packages') or {}
        if not isinstance(packages,dict) or not isinstance(packages.get(''),dict) or packages[''].get('dependencies')!=deps:
            raise Unsupported('react_lock_does_not_match_manifest')
        for possible in runtime_profiles():
            versions=possible[0]
            include=(*names,'scheduler')
            if any(not isinstance(packages.get('node_modules/'+n),dict) or
               packages['node_modules/'+n].get('version')!=versions[n] or
               packages['node_modules/'+n].get('link') is True for n in include):continue
            if any(not _compatible(deps.get(n),versions[n]) for n in names):continue
            profile=possible;break
        if any(has(posixpath.join(base,n)) for n in ('pnpm-lock.yaml','yarn.lock','bun.lock','bun.lockb','npm-shrinkwrap.json')):
            raise Unsupported('multiple_react_lock_formats')
        locksha=_sha(lockraw);basis='npm package-lock and compatible declared versions';binding='npm-version-only'
        if profile is None:
            from tools.react_npm_runtime import version_profile
            versions=version_profile(packages,deps)
            if not versions:raise Unsupported('react_npm_lock_has_no_qualified_runtime_profile')
            profile=(versions,None,{})
            basis='npm package-lock and exact official React 19 browser production members'
            binding='exact-official-react19-runtime'
        versions,home,_=profile
        if home is not None and home.name=='vendor_local_react18':
            from tools.yarn_lock_view import verify_runtime_package_pins,require_runtime_scheduler_edge
            verify_runtime_package_pins(packages,_pinned_runtime_provenance(profile),versions)
            require_runtime_scheduler_edge(packages['node_modules/react-dom'].get('dependencies'),versions['scheduler'])
            basis='npm package-lock and exact official React runtime tarball pins'
            binding='exact-official-npm-runtime'
    elif has(yarnpath):
        if any(has(posixpath.join(base,n)) for n in ('pnpm-lock.yaml','bun.lock','bun.lockb','npm-shrinkwrap.json')):
            raise Unsupported('multiple_react_lock_formats')
        from tools.yarn_lock_view import parse_yarn_classic,verify_stock_react18
        view=parse_yarn_classic(obj,ts._bytes(files,yarnpath,350*1024))
        profile=next((x for x in runtime_profiles() if x[1].name=='vendor_local_react18'),None)
        if profile is None:raise Unsupported('yarn_classic_react18_local_runtime_unavailable')
        versions,home,locks=profile
        lock=verify_stock_react18(view,_pinned_runtime_provenance(profile))
        binding='exact-official-yarn-runtime'
        if any(not _compatible(deps.get(n),versions[n]) for n in names):
            raise Unsupported('yarn_classic_react18_manifest_mismatch')
        locksha=view.original_sha256;basis='Yarn Classic exact official React 18 runtime pins; cache only'
        yarn_receipt=dict(lockType='yarn-classic-v1',lockAdapter=view.adapter,
                          originalLockSha256=view.original_sha256,derivedLockSha256=view.derived_sha256,
                          verifiedOfficialRuntimePins=dict(versions),registryCacheOnly=True)
    else:
        # If another authoritative lock exists we do not silently override it.
        if any(has(posixpath.join(base,n)) for n in ('pnpm-lock.yaml','yarn.lock','bun.lock','bun.lockb','npm-shrinkwrap.json')):
            raise Unsupported('unsupported_react_lock_format')
        profile=next((x for x in runtime_profiles() if all(deps.get(n)==x[0][n] for n in names)),None)
        if not profile:raise Unsupported('exact_react_versions_or_supported_npm_lock_required')
    assert profile
    return dict(manifest=manifest,manifestSha256=_sha(raw),lockSha256=locksha,basis=basis,
                declared={n:deps[n] for n in names},additionalDeclaredButNotLoaded=len(set(deps)-set(names)),
                resolved=dict(profile[0]),runtimePackageBinding=binding,**yarn_receipt),profile,lock,obj


TAILWIND_DIRECTIVE=re.compile(rb"@(?:tailwind|apply|screen|config|theme|utility|source|plugin)\b",re.I)


def _css(source,*,qualified=False):
    try:text=source.decode('utf-8-sig')
    except UnicodeError:raise Unsupported('react_css_utf8_required') from None
    stripped=re.sub(r'/\*[\s\S]*?\*/',' ',text)
    if not qualified and TAILWIND_DIRECTIVE.search(stripped.encode("utf8")):
        raise Unsupported("stylesheet_requires_qualified_tailwind_compiler")
    if not qualified:
        from tools.inline_svg_style import mask_verified_icons_for_static_check
        inspected=mask_verified_icons_for_static_check(stripped)
        if re.search(r'\\|</|@import|(?:url|expression)\s*\(|behavior\s*:|-moz-binding\s*:',inspected,re.I):
            raise Unsupported('react_css_external_references_or_escapes_not_supported')
    data=json.dumps(text,ensure_ascii=True)
    return ("const node=document.createElement('style');\nnode.textContent="+data+
            ";\ndocument.head.appendChild(node);\nexport {};\n").encode('ascii')


def _tailwind_style(entry,html,base,files,has,sources,source):
    from tools import tailwind_class_facts as class_facts
    from tools import tailwind_theme_facts as theme_facts
    from tools import offline_tailwind
    candidates=[posixpath.join(base,n) for n in ("tailwind.config.js","tailwind.config.cjs",
                                               "tailwind.config.mjs","tailwind.config.ts")]
    options=[p for p in candidates if has(p)]
    if len(options)>1:raise Unsupported("ambiguous_local_tailwind_configuration")
    details={"theme":{},"darkMode":None,"safelist":[],"configSha256":None}
    if options:
        try:
            layout=ts._bytes(files,options[0],48*1024)
            details=theme_facts.extract_theme(layout)
            details["configSha256"]=_sha(layout)
        except (ValueError,OSError) as exc:
            e=Unsupported(getattr(exc,"code","unqualified_static_tailwind_theme"))
            e.blockAt={"importer":options[0],"requested":"literal local Tailwind theme"};raise e from None
    if details.get("unresolved"):
        e=Unsupported("tailwind_theme_or_config_not_proven")
        e.blockAt={"importer":options[0],"requested":"literal local Tailwind theme"};raise e
    visible=class_facts.extract(html,sources)
    if not isinstance(visible,dict) or visible.get("unresolved"):
        hints=visible.get("unresolved",[]) if isinstance(visible,dict) else []
        e=Unsupported("tailwind_dynamic_class_or_utility_not_proven")
        if hints and isinstance(hints[0],dict):
            e.blockAt={"importer":hints[0].get("path"),"requested":hints[0].get("reason")}
        raise e
    classes=sorted(set([*visible["classes"],*details.get("safelist",[])]))
    try:compiled,receipt=offline_tailwind.compile_tailwind(source,classes,theme=details.get("theme") or None,
                                                          dark_mode=details.get("darkMode") or None)
    except (ValueError,OSError) as exc:
        raise Unsupported(getattr(exc,"code","qualified_tailwind_compile_failed")) from None
    receipt.update(classFactCount=len(visible["classes"]),themeConfigSha256=details.get("configSha256"),
                   rootHtml=entry,projectConfigExecuted=False,projectPluginsExecuted=False,
                   dynamicClassesAssumed=False)
    # Compiler's returned bytes have passed its independent output parser,
    # including URL, import and unresolved directive rules. Only a production
    # browser can verify actual styling/legibility in final frames.
    return _css(compiled,qualified=True),receipt


def _project_path(s):
    s=ts._path(s)
    if any(part.casefold()==PREFIX[:-1].casefold() for part in s.split("/")):
        raise Unsupported("reserved_react_vendor_path")
    return s

def _entry(entry,html):
    p=ts._Entry()
    try:
        p.feed(html.decode("utf-8-sig"));p.close()
    except (ValueError,UnicodeError,AssertionError):
        raise Unsupported("invalid_react_html") from None
    if p.blocked or len(p.scripts)!=1:
        raise Unsupported("one_external_react_module_required")
    ref=p.scripts[0]
    # Permit conventional /src/main.tsx only at the ZIP's root HTML.
    if ref.startswith("/") and not ref.startswith("//") and "/" not in entry:
        ref="."+ref
    if not ref.startswith((".", "/")) and ":" not in ref:
        ref="./"+ref
    base=posixpath.dirname(entry)
    rel=_resolve(entry,ref,base)
    if PurePosixPath(rel).suffix not in EXT or re.search(r"(?:^|/)(?:test[s]?|scripts|build|node_modules)(?:/|$)|(?:^|/)\w+[.]config[.]",rel,re.I):
        raise Unsupported("direct_static_react_browser_module_required")
    return rel

def _resolve(owner,ref,base,*,allow_dotted_stem=False):
    if not isinstance(ref,str) or not ref.startswith(("./","../")) or len(ref)>165:
        raise Unsupported("unapproved_react_import")
    bits=ref.split("/")
    if any(not n or ("."==n and i!=0) for i,n in enumerate(bits)):
        raise Unsupported("invalid_react_import_path")
    for bit in bits:
        if bit not in (".",".."):
            _project_path(bit)
    dest=posixpath.normpath(posixpath.join(posixpath.dirname(owner),ref))
    dest=_project_path(dest)
    if base and not dest.startswith(base+"/"):
        raise Unsupported("react_import_outside_entry_tree")
    suffix=PurePosixPath(dest).suffix
    if (suffix not in (*EXT,".css","") and not
            (allow_dotted_stem and suffix in DOTTED_MODULE_STEMS)) or dest.endswith(".d.ts"):
        error=Unsupported("unsupported_relative_react_source_extension")
        error.blockAt={"importer":owner,"requested":ref}
        raise error
    return dest

def _legacy_imports(raw):
    """Span map for the declared static graph of normalized ESM."""
    try:
        text=raw.decode("ascii")
    except UnicodeError:
        raise Unsupported("unrecognized_react_module_syntax") from None
    toks=[]
    for m in ts._TOKEN.finditer(text):
        k,v=m.lastgroup,m.group()
        if k in ("space","comment"):
            continue
        if k=="punct" and v in ("/","\\",chr(96),'"',"'"):
            raise Unsupported("unrecognized_react_module_syntax")
        toks.append((k,v,m.start(),m.end()))
        if len(toks)>100000:
            raise Unsupported("react_module_token_budget")
    specifiers=[]
    for i,(k,v,_,_) in enumerate(toks):
        if k!="name":
            continue
        if v in BLOCKED:
            raise Unsupported("react_host_or_remote_runtime_dependency")
        if v not in ("import","export") or i+1>=len(toks):
            continue
        j=i+1
        side_effect=(v=="import" and toks[j][0]=="str")
        if v=="export":
            if toks[j][1]=="*":
                if j+1>=len(toks) or toks[j+1][1]!="from":
                    raise Unsupported("react_static_export_required")
                j+=2
            elif toks[j][1]=="{":
                while j<len(toks) and toks[j][1]!="}":
                    j+=1
                j+=1
                if j>=len(toks) or toks[j][1]!="from":
                    continue
                j+=1
            else:
                continue
        elif toks[j][0]!="str":
            if toks[j][0]!="name" and toks[j][1] not in ("{","*"):
                raise Unsupported("react_static_import_required")
            depth=0;stop=min(len(toks),i+300)
            while j<stop:
                sym=toks[j][1]
                if sym=="from" and depth==0:break
                if sym=="{":depth+=1
                if sym=="}":depth-=1
                if depth<0 or sym in (";","(",")"):
                    raise Unsupported("react_static_import_required")
                j+=1
            if j>=stop or depth or toks[j][1]!="from":
                raise Unsupported("react_static_import_required")
            j+=1
        if j+1>=len(toks) or toks[j][0]!="str" or toks[j+1][1]!=";":
            raise Unsupported("react_static_import_required")
        _,value,lo,hi=toks[j]
        value=value[1:-1]
        if "\\" in value or not 1<=len(value)<=165:
            raise Unsupported("invalid_react_import_path")
        specifiers.append((value,lo,hi,side_effect))
    return text,specifiers

AST_READER_SHA256='12fea6da36883469befa5ff9c6f7dba0194d8a024b9131bca8178a04da6869f3'
_LEGACY_NODE=Path('D:/nodejs/node.exe')


def _ast_tool():
    from tools.pinned_node_runtime import select, PinnedNodeError
    tool=ts.ROOT/'tools'/'react_module_map.cjs'
    try:
        if tool.resolve(strict=True)!=tool or tool.is_symlink() or tool.is_junction():
            raise Unsupported('react_ast_reader_path_not_qualified')
        if _sha(tool.read_bytes())!=AST_READER_SHA256:
            raise Unsupported('react_ast_reader_hash_mismatch')
    except OSError:
        return None
    try:
        node=select(ts.ROOT,legacy=_LEGACY_NODE)
    except PinnedNodeError as exc:
        raise Unsupported(exc.code) from None
    return (node,tool) if node is not None else None


def _imports(raw,deadline):
    tools=_ast_tool()
    if tools is None:
        # A missing optional trusted parser never runs a replacement and never
        # lets a rejected AST slip through a less restrictive scanner.
        return _legacy_imports(raw)
    node,tool=tools
    try:text=raw.decode('ascii')
    except UnicodeError:raise Unsupported('unrecognized_react_module_syntax') from None
    scratch=ts.ROOT/'workbench'/'tmp'
    if scratch.resolve(strict=True)!=scratch or not scratch.is_dir() or not scratch.is_relative_to(ts.ROOT):
        raise Unsupported('react_ast_requires_copy_local_temp')
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE')}
    env.update({name:str(scratch) for name in ('TEMP','TMP','TMPDIR')})
    if time.monotonic()>=deadline:
        raise Unsupported('react_transform_deadline')
    try:
        proc=subprocess.run([str(node),str(tool)],cwd=ts.ROOT,env=env,input=raw,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                            timeout=max(.05,min(3.5,deadline-time.monotonic())),shell=False,
                            creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.TimeoutExpired):
        raise Unsupported('trusted_react_ast_failed_to_start') from None
    if proc.returncode:
        reason=proc.stderr.decode('ascii','ignore').strip()
        if reason in ('runtime_import_not_supported','host_or_remote_runtime_dependency','module_map_parse_failed','module_map_edge_budget'):
            raise Unsupported(reason)
        raise Unsupported('react_ast_validation_failed')
    if len(proc.stdout)>35000:raise Unsupported('react_ast_output_budget')
    try:parts=json.loads(proc.stdout)
    except ValueError:raise Unsupported('react_ast_output_invalid') from None
    result=[];last=0
    if not isinstance(parts,list) or len(parts)>100:raise Unsupported('react_ast_output_invalid')
    for r in parts:
        if not isinstance(r,dict):raise Unsupported('react_ast_output_invalid')
        val=r.get('value');lo=r.get('lo');hi=r.get('hi');side=r.get('sideEffect')
        if (not isinstance(val,str) or not 1<=len(val)<=165 or '\\' in val or type(lo) is not int or type(hi) is not int
                or type(side) is not bool or not last<=lo<hi<=len(text) or text[lo:hi] not in (chr(34)+val+chr(34),chr(39)+val+chr(39))):
            raise Unsupported('react_ast_specifier_span_invalid')
        result.append((val,lo,hi,side));last=hi
    return text,result


EXPORT_TOOL_SHA256='e0412b4c1d7c47bc41e6c52eda6dc9663adea4d5792dff4ce0355eedc7e0586b'
LINK_SCOPE=ContextVar('studio_trusted_browser_link_scope',default=None)


def _export_tools():
    shared=_ast_tool()
    if not shared:return None
    tool=ts.ROOT/'tools'/'react_export_slice.cjs'
    if tool.resolve(strict=True)!=tool or tool.stat().st_size!=26368 or _sha(tool.read_bytes())!=EXPORT_TOOL_SHA256:
        raise Unsupported('react_export_tool_hash_mismatch')
    return shared[0],tool


def _export_check(text,mode,deadline,names=None,sources=None,*,local_fetch_binding=False,local_project_lazy=False,spans=None,authored_kind=None):
    scope=LINK_SCOPE.get()
    # A framed process already running within this compilation was verified at
    # launch. Reuse its pipes, never a cached path for any new launch.
    route=scope.route[:2] if scope is not None and scope.process is not None and scope.route else _export_tools()
    if not route:return None
    node,script=route
    scratch=ts.ROOT/'workbench'/'tmp'
    if scratch.resolve(strict=True)!=scratch or not scratch.is_dir():raise Unsupported('react_export_tool_requires_local_temp')
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE')}
    env.update({k:str(scratch) for k in ('TEMP','TMP','TMPDIR')})
    data={'mode':mode,'source':text}
    if local_fetch_binding:
        if mode!='links':raise Unsupported('local_method_classification_requires_link_mode')
        data['localFetchBinding']=True
    if local_project_lazy:
        if mode!='links' or local_fetch_binding:raise Unsupported('local_lazy_requires_project_link_mode')
        data['localProjectLazy']=True
    if authored_kind is not None:
        if mode!='authored-local-lazy' or authored_kind not in ('js','jsx','ts','tsx'):
            raise Unsupported('invalid_authored_local_lazy_kind')
        data['authoredKind']=authored_kind
    if names is not None:data['names']=sorted(names)
    if sources is not None:data['sources']=sources
    if spans is not None:
        if mode!='esm-comment-spans' or not 1<=len(spans)<=64:raise Unsupported('invalid_esm_comment_classification_request')
        data['spans']=spans
    wire=json.dumps(data,ensure_ascii=True).encode('ascii')
    if len(wire)>7*1024**2:raise Unsupported('public_browser_static_link_request_budget')
    if time.monotonic()>=deadline:raise Unsupported('react_transform_deadline')
    from tools.react_link_worker import LinkWorkerError
    budget=max(.04,min(6. if mode=='star-select' else 4.,deadline-time.monotonic()))
    try:
        if scope is not None:
            status,out=scope.request(node,script,ts.ROOT,env,wire,budget)
            if status and not re.fullmatch(rb'[a-z][a-z0-9_]{1,100}',out):
                scope.close(abort=True)
                raise LinkWorkerError('invalid semantic refusal')
        else:
            proc=subprocess.run([str(node),str(script)],cwd=ts.ROOT,env=env,input=wire,
                stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=budget,
                shell=False,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
            status,out=proc.returncode,proc.stdout
    except (OSError,subprocess.TimeoutExpired,LinkWorkerError):
        raise Unsupported('qualified_export_parser_unavailable') from None
    if status:
        if mode in ('slice','star-index','star-select'):return None
        raise Unsupported('browser_module_static_link_analysis_rejected')
    if len(out)>1500000:raise Unsupported('browser_module_link_analysis_budget')
    try:return json.loads(out)
    except ValueError:raise Unsupported('browser_module_link_analysis_invalid') from None


def _link_failure_at(error, importer, requested):
    """Carry the fixed graph position, not code or an exception traceback."""
    if not isinstance(getattr(error,"blockAt",None),dict):
        error.blockAt={"importer":importer,"requested":requested}
    return error


def _cjs_failure(error,module):
    wrapped=Unsupported(error.code)
    return _link_failure_at(wrapped,module.pin.name+"@"+module.pin.version,module.path)


def _named_links(raw,deadline,*,local_fetch_binding=False,lazy_spans=None):
    text=raw.decode('ascii')
    data=_export_check(text,'links',deadline,local_fetch_binding=local_fetch_binding,
                       local_project_lazy=lazy_spans is not None)
    if data is None:
        t,links=_imports(raw,deadline)
        return t,[(spec,lo,hi,side,('*',)) for spec,lo,hi,side in links]
    if not isinstance(data,list) or len(data)>120:raise Unsupported('browser_module_link_analysis_budget')
    out=[];last=0
    for edge in data:
        if not isinstance(edge,dict):raise Unsupported('browser_module_link_analysis_invalid')
        lo,hi,side,names,v=(edge.get(k) for k in ('lo','hi','sideEffect','importedNames','value'))
        ok_name=lambda x:isinstance(x,str) and (x=='*' or re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]{0,100}',x))
        if (not type(lo) is int or not type(hi) is int or type(side) is not bool or not isinstance(names,list)
                or not 1<=len(names)<=120 or not all(ok_name(x) for x in names) or not isinstance(v,str)
                or not 1<=len(v)<=165 or not last<=lo<hi<=len(text)
                or text[lo:hi] not in (chr(34)+v+chr(34),chr(39)+v+chr(39))):
            raise Unsupported('browser_module_link_span_invalid')
        if 'localLazy' in edge:
            if (edge['localLazy'] is not True or lazy_spans is None or side or names!=['*'] or
                  not re.fullmatch(r'(?:[.]/|(?:[.][.]/){1,8})[A-Za-z0-9_][A-Za-z0-9_./-]{0,147}',v)):
                raise Unsupported('browser_module_local_lazy_span_invalid')
            lazy_spans.add((lo,hi))
        out.append((v,lo,hi,side,tuple(names)));last=hi
    return text,out


VISIBILITY_TOOL_SHA256='41212b752a1a754469dd0dbd2e078278c3a4ccc4fb4526dc32d9a0ebb57b243b'

def _visible_exports(raw,names,deadline,*,production=False):
    # Only a bounded, already transformed module reaches this pure parser.
    # The usual strict scan then checks every node remaining in the closed graph.
    mode_only='*' in names
    if not names or (mode_only and not production) or len(names)>100 or len(raw)>384*1024:return None
    tools=_ast_tool()
    if tools is None:return None
    node=tools[0];script=ts.ROOT/'tools'/'browser_export_visibility.cjs'
    if (script.resolve(strict=True)!=script or not script.is_file() or _sha(script.read_bytes())!=VISIBILITY_TOOL_SHA256):
        raise Unsupported('browser_export_visibility_tool_hash_mismatch')
    scratch=ts.ROOT/'workbench'/'tmp'
    if scratch.resolve(strict=True)!=scratch or not scratch.is_dir():raise Unsupported('react_export_tool_requires_local_temp')
    env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE')}
    env.update({k:str(scratch) for k in ('TEMP','TMP','TMPDIR')})
    remaining=deadline-time.monotonic()
    if remaining<.15:raise Unsupported('react_transform_deadline')
    request={'text':raw.decode('ascii'),'names':['*'] if mode_only else sorted(names)}
    if mode_only:request['modeGuardOnly']=True
    if production:request['productionReactForwardRef']=True
    payload=json.dumps(request,ensure_ascii=True).encode('ascii')
    if len(payload)>1_000_000:return None
    try:
        proc=subprocess.run([str(node),str(script)],cwd=ts.ROOT,env=env,input=payload,
                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=min(4,remaining),shell=False,
                  creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.TimeoutExpired):return None
    if proc.returncode or not 0<len(proc.stdout)<=1_050_000:return None
    try:
        doc=json.loads(proc.stdout)
        required_keys={'source','removedFunctions','removedExports'}
        if production:required_keys.update(('removedFactories','removedFalseGuards','foldedBundlerModeGuards'))
        if type(doc) is not dict or set(doc)!=required_keys:return None
        filtered=doc['source'].encode('ascii')
        removed=doc['removedFunctions']; removed_exports=doc['removedExports']; factories=doc.get('removedFactories',[])
        guards=doc.get('removedFalseGuards',0); folds=doc.get('foldedBundlerModeGuards',0)
        valid=lambda a: type(a) is list and len(a)<=250 and all(isinstance(k,str) and re.fullmatch(r'[A-Za-z_$][A-Za-z0-9_$]{0,100}',k) for k in a) and len(set(a))==len(a)
        if (not 0<len(filtered)<=384*1024 or not valid(removed) or not valid(factories)
            or type(guards) is not int or not 0<=guards<=250 or type(folds) is not int or not 0<=folds<=128
            or not (removed or factories or guards or folds)
            or (mode_only and (removed or removed_exports or factories or guards or folds<1))
            or not valid(removed_exports) or names.intersection(removed_exports) or filtered==raw):
            return None
    except (ValueError,TypeError,UnicodeError,AttributeError):return None
    policy={"process.env.NODE_ENV":"production","sourceAnnotationsTrusted":False,
            "fixedFactory":"audited production React 18.3.1 forwardRef"} if production else None
    return filtered,dict(removedFunctions=removed,removedExports=removed_exports,removedFactories=factories,
                         removedFalsePrimitiveWrites=guards,foldedBundlerModeGuards=folds,
                         normalizedSourceSha256=_sha(raw),projectedSourceSha256=_sha(filtered),
                         projectionToolSha256=VISIBILITY_TOOL_SHA256,modeGuardOnly=mode_only,
                         authorStaticCondition=policy,declaredSideEffectsFalse=True)


def _slice_barrel(raw,names,deadline,*,package=None):
    if not names or '*' in names:return None
    content=raw.decode('ascii')
    data=_export_check(content,'slice',deadline,names=names)
    if data is None and package is not None and 'default' not in names and 'export *' in content:
        linker,module=package
        index=_export_check(content,'star-index',deadline)
        if (isinstance(index,list) and 1<=len(index)<=400 and all(isinstance(x,str) for x in index)):
            inventory=linker.star_sources(module,index)
            data=_export_check(content,'star-select',deadline,names=names,sources=inventory)
    if data is None:return None
    if not isinstance(data,dict) or not isinstance(data.get('source'),str):raise Unsupported('invalid_static_export_slice')
    out=data['source'].encode('ascii')
    if not 0<len(out)<len(raw) or len(out)>250000:return None
    if {p.get('name') for p in data.get('spans',[]) if isinstance(p,dict)}!=names:raise Unsupported('export_slice_changed_requested_names')
    return out


def _dependency(owner,base,value,has):
    path=_resolve(owner,value,base,allow_dotted_stem=True)
    extension=PurePosixPath(path).suffix
    if extension and extension not in DOTTED_MODULE_STEMS:
        return path
    # A dotted descriptive stem such as theme.styles is still an ordinary
    # extensionless local source import, not a custom executable file type.
    candidates=([path+ext for ext in EXT if has(path+ext)]
                if not extension or not has(path) else [])
    if len(candidates)==1:return candidates[0]
    if not extension and not candidates and not has(posixpath.join(path,'package.json')):
        # Standard static local module barrel. Do not execute or infer
        # package mains/custom alias plugins. Same admitted source subtree.
        candidates=[posixpath.join(path,'index'+ext) for ext in EXT if has(posixpath.join(path,'index'+ext))]
        if len(candidates)==1:return candidates[0]
    fail=Unsupported("extensionless_source_missing_or_ambiguous")
    fail.blockAt={'importer':owner,'requested':value}
    raise fail


def _rel_import(target,path):
    url=posixpath.relpath(target,posixpath.dirname(path) or ".")
    return url if url.startswith(".") else "./"+url


def _declared_local_aliases(base,files,has):
    # This does not evaluate Vite config or load its plugins. Reproduce only a
    # declared, narrowly parsed TS source path mapping and literal JSX choice.
    config_ts=posixpath.join(base,"tsconfig.json")
    configs=[posixpath.join(base,x) for x in ("vite.config.ts","vite.config.js","vite.config.mjs","vite.config.mts")]
    found=[x for x in configs if has(x)]
    if not has(config_ts) or len(found)!=1:return None
    from tools.declared_source_alias import parse_source_alias
    compiler_bytes=ts._bytes(files,config_ts,48*1024)
    vite_bytes=ts._bytes(files,found[0],32*1024)
    aliases=parse_source_alias(compiler_bytes,vite_bytes)
    if aliases is None:return None
    return aliases,dict(mode="declarative-local-source-only",tsconfigSha256=_sha(compiler_bytes),
                        viteConfigSha256=_sha(vite_bytes),pluginExecuted=False,packageResolutionWhenNoLocalMatch=True)


def _declared_alias_target(aliases,owner,base,value,has,declared):
    rel=aliases.mapped(value)
    if rel is None:return None
    # Existing project path rules, local browser-only graph, existing namespace.
    # Resolve relative to the config directory, never to arbitrary host paths.
    target=_resolve(posixpath.join(base,"index.html"),rel,base)
    ext=PurePosixPath(target).suffix
    if ext:candidate=[target] if has(target) else []
    else:
        candidate=[target+e for e in EXT if has(target+e)]
        if not candidate and not has(posixpath.join(target,"package.json")):
            candidate=[posixpath.join(target,"index"+e) for e in EXT if has(posixpath.join(target,"index"+e))]
    if not candidate:return None
    root="/".join(value.split("/")[:2]) if value.startswith("@") else value.split("/")[0]
    if len(candidate)!=1 or root in declared:
        error=Unsupported("declared_local_source_alias_ambiguous_with_project_or_package")
        error.blockAt={"importer":owner,"requested":value}
        raise error
    return candidate[0]


def local_only_browser_manifest(root,base,has):
    # A package-manager lock is unnecessary only when the admitted client
    # graph is wholly in the ZIP and no declared runtime/config alters it.
    if not isinstance(root,dict):
        return False
    for key in ("dependencies","optionalDependencies","peerDependencies","imports"):
        if key in root and root[key]!={}:
            return False
    for key in ("bundledDependencies","bundleDependencies","workspaces"):
        if key in root and root[key]!=[]:
            return False
    dev=root.get("devDependencies",{})
    if not isinstance(dev,dict) or set(dev)-{"typescript","vite"} or any(
            not isinstance(v,str) or not re.fullmatch(r"[~^]?[0-9]+(?:[.][0-9]+){1,2}(?:-[a-zA-Z0-9.-]+)?",v)
            for v in dev.values()):
        return False
    return not any(has(posixpath.join(base,prefix+ext))
        for prefix in ("vite.config","webpack.config","rollup.config","postcss.config","babel.config",".postcssrc",".babelrc")
        for ext in ("",".js",".cjs",".mjs",".ts",".cts",".mts",".json",".yml",".yaml"))


def _generic_profile(base,files,has):
    from tools.browser_vendor import LockedBrowserPackages
    manifest=posixpath.join(base,"package.json")
    lockpath=posixpath.join(base,"package-lock.json")
    raw=ts._bytes(files,manifest,80*1024)
    root=_mapping_json(raw,"invalid_browser_client_manifest")
    if not has(lockpath):
        if not local_only_browser_manifest(root,base,has):
            raise Unsupported("local_browser_graph_requires_no_external_runtime_or_custom_build")
        return dict(staticBrowserProfile=True,kind="plain-client-archive-only",
                    manifestSha256=_sha(raw),lockSha256=None,
                    lockPolicy="not-used-no-runtime-dependencies",additionalDeclaredButNotLoaded=0,
                    projectConfigExecuted=False,declaredServerPipelineExecuted=False),None,root
    lock=ts._bytes(files,lockpath,2*1024**2)
    deps=root.get("dependencies",{})
    if (not isinstance(deps,dict) or len(deps)>180 or any(k in deps for k in
          ("react","react-dom","next","nuxt","@sveltejs/kit","@angular/platform-server","express","koa","@remix-run/node"))):
        raise Unsupported("unsupported_framework_or_backend_in_plain_esm_client")
    # Check lock/root agreement even if the graph has no fetched dependencies.
    # No frontend config script, installer, tool plugin or host package loader.
    LockedBrowserPackages(lock,root)
    qualification={"staticBrowserProfile":True,"kind":"plain-client-only",
                   "manifestSha256":_sha(ts._bytes(files,manifest,80*1024)), "lockSha256":_sha(lock),
                   "additionalDeclaredButNotLoaded":len(deps),
                   "projectConfigExecuted":False,"declaredServerPipelineExecuted":False}
    return qualification,lock,root


def compile_react(entry,files,exists=None,*,registry_fetch=False,profile="react"):
    from tools.react_link_worker import LinkScope
    scope=LinkScope()
    restore=LINK_SCOPE.set(scope)
    try:
        return _compile_react(entry,files,exists,registry_fetch=registry_fetch,profile=profile)
    finally:
        LINK_SCOPE.reset(restore)
        scope.close()


def _compile_react(entry,files,exists=None,*,registry_fetch=False,profile="react"):
    """Return (transformed ZIP source map, reserved assets, qualification receipt).

    Only named and bounded ZIP bytes can reach the transformer's stdin. The
    vendor is already built and checked against the exact on-disk asset hashes.
    A relative CSS import may become a side-effect module but cannot load URLs,
    external stylesheets, CSS modules, scripts or arbitrary dependencies.
    """
    entry=_project_path(entry)
    if not entry.endswith(".html"):
        raise Unsupported("static_html_entry_required")
    def raw(path):
        return files.get(path) if isinstance(files,Mapping) else files(path)
    def has(path):
        if exists is not None:return bool(exists(path))
        if isinstance(files,Mapping):return path in files
        return isinstance(raw(path),bytes)
    html=ts._bytes(files,entry,ts.MAX_HTML)
    head=_entry(entry,html)
    base=posixpath.dirname(entry)
    react=(profile=="react")
    if profile not in ("react","browser-esm"):raise Unsupported("unknown_offline_browser_profile")
    binary=ts._trusted_bin()
    official_runtime=None
    if react:
        qualification,(versions,home,locks),external_lock,project_manifest=_package(base,files,has)
        if qualification.get('registryCacheOnly') is True:registry_fetch=False
        deadline=time.monotonic()+(40 if registry_fetch else SECONDS)
        bare=dict(BARE)
        if home is None:
            from tools import react_npm_runtime as runtime
            try:built,official_runtime=runtime.build(external_lock,project_manifest,versions,binary=binary,
                deadline=deadline,allow_registry=registry_fetch,transform=_run)
            except runtime.Refused as exc:raise Unsupported(str(exc)) from None
            vendor={posixpath.join(base,PREFIX+k):v for k,v in built.items()}
            bare["react-dom"]="react-dom.mjs"
        else:
            vendor={posixpath.join(base,k):v for k,v in _installed_vendor(home,locks).items()}
            if home.name=="vendor_local_react18":bare["react-dom"]="react-dom.mjs"
    else:
        qualification,external_lock,project_manifest=_generic_profile(base,files,has)
        if external_lock is None:
            registry_fetch=False
        bare={};vendor={};versions={};locks={}
        deadline=time.monotonic()+(40 if registry_fetch else SECONDS)
    local_view=_declared_local_aliases(base,files,has) if react else None
    manifest_deps=project_manifest.get("dependencies",{})
    jsx_source="react"
    if local_view is not None and local_view[0].jsx_import_source not in (None,"react"):
        jsx_source=local_view[0].jsx_import_source
        if not isinstance(manifest_deps,dict) or jsx_source not in manifest_deps or external_lock is None:
            raise Unsupported("declared_jsx_source_requires_exact_package_lock")
    local_links={};lazy_edges=[]
    fixed_production_18=bool(react and versions.get("react")=="18.3.1" and home is not None
              and home.name=="vendor_local_react18" and locks.get("PROVENANCE.json")==REACT18_LOCK["PROVENANCE.json"])
    found={};style_inputs={};seen_case=set();vendor_used=set();reports=[];pending=[head]
    packages=None;package_modules={};package_pending=[];direct_public=set();demands={};completed={};slices={};visibility={};visibility_runs=0

    locked_module_limit=224 if fixed_production_18 else 112
    locked_module_bytes=0
    comment_receipts={}
    def verify_esm_comments(data,spans,pin,source):
        # ASCII preserves exact byte/TS character offsets. No source edits,
        # no dynamic content, and no admissions from a guessed token scanner.
        if len(comment_receipts)>=16 or not data.isascii():return False
        doc=_export_check(data.decode('ascii'),'esm-comment-spans',deadline,spans=spans)
        if not isinstance(doc,dict) or doc.get('allCommentOnly') is not True or doc.get('spanCount')!=len(spans):
            return False
        comment_receipts[(pin.slot,source)]=dict(package=pin.name,version=pin.version,path=source,
                 officialModuleSha256=_sha(data),fullyInsideAstComments=len(spans),requiresStrictLink=True)
        return True

    def enrolled(dep,importer=None,names=("*",)):
        nonlocal packages,locked_module_bytes
        from tools.browser_vendor_link import BrowserLink,virtual_name
        if external_lock is None:raise Unsupported('browser_runtime_dependency_requires_exact_npm_lock')
        try:
            if packages is None:packages=BrowserLink(external_lock,project_manifest,allow_registry=registry_fetch,allow_cjs=react,
                   verify_esm_comments=verify_esm_comments)
            if dep.startswith(('./','../')) and importer is not None:
                module=packages.relative(importer,dep)
            else:
                module=packages.resolve(dep,importer)
        except (OSError,ValueError,ImportError) as exc:
            why=str(exc)
            if not re.fullmatch(r'[a-z][a-z0-9_-]{2,76}',why):
                why='public_browser_package_not_admitted'
            fail=Unsupported(why)
            if re.fullmatch(r'[@a-zA-Z0-9_./-]{1,130}',dep) and not dep.startswith(('./','../')):
                fail.blockAt={'importer':importer.path if importer else 'entry graph','requested':dep}
            raise fail from None
        target=posixpath.join(base,PREFIX+virtual_name(module))
        if target not in package_modules:
            if len(package_modules)>=locked_module_limit:raise Unsupported('browser_package_module_count_budget')
            locked_module_bytes+=len(module.data)
            if locked_module_bytes>12*1024**2:raise Unsupported('locked_browser_graph_module_bytes_budget')
            package_modules[target]=module;demands[target]=set()
        union=demands[target]|set(names)
        union={'*'} if '*' in union or len(union)>120 else union
        if union!=demands[target]:
            demands[target]=union
            if target not in package_pending:package_pending.append(target)
        return target
    input_total=len(html);output_total=0;project_sources={};deferred_styles={};style_receipts={}
    while pending:
        path=pending.pop(0)
        if path in found:continue
        if len(found)>=MAX_FILES or len(pending)>MAX_FILES:
            raise Unsupported("react_module_graph_budget")
        key=path.casefold()
        if key in seen_case:
            raise Unsupported("ambiguous_react_module_case")
        seen_case.add(key)
        source=ts._bytes(files,path,ts.MAX_FILE);input_total+=len(source)
        project_sources[path]=source
        if input_total>ts.MAX_TOTAL:
            raise Unsupported("react_module_input_budget")
        ext=PurePosixPath(path).suffix
        if not react and ext not in (".js",".mjs",".ts"):
            raise Unsupported("plain_browser_esm_does_not_assume_jsx_runtime")
        loader=(".jsx" if react else ".js") if ext in (".js",".mjs") else ext
        out=_run(binary,source,loader,deadline,jsx_source=jsx_source)
        if len(out)>ts.MAX_OUTPUT:
            raise Unsupported("react_module_output_budget")
        lazy_spans=set()
        try:
            ascii_text,links=_named_links(out,deadline,lazy_spans=lazy_spans)
            if lazy_spans:
                expected=sorted(v for v,lo,hi,_,_ in links if (lo,hi) in lazy_spans)
                authored=_export_check(source.decode('utf-8-sig'),'authored-local-lazy',deadline,
                                       authored_kind=loader[1:])
                if authored!=expected:
                    raise Unsupported('local_lazy_links_changed_by_source_transform')
        except UnicodeError:
            raise _link_failure_at(Unsupported("invalid_authored_module_encoding"),path,"local delayed module links") from None
        except Unsupported as exc:
            raise _link_failure_at(exc,path,"static browser module links") from None
        patches=[];imports=[]
        for dep,lo,hi,side_effect,names in links:
            is_relative=dep.startswith(('./','../'))
            mapped=(_declared_alias_target(local_view[0],path,base,dep,has,set(manifest_deps)|set(bare))
                    if local_view is not None and not is_relative and dep!=jsx_source+"/jsx-runtime" else None)
            if mapped is not None:
                if len(local_links)>=96 and (path,dep) not in local_links:
                    raise Unsupported("declared_local_source_alias_budget")
                local_links[(path,dep)]=mapped
            if is_relative or mapped is not None:
                target=mapped if mapped is not None else _dependency(path,base,dep,has)
                if (lo,hi) in lazy_spans:
                    if (not is_relative or mapped is not None or len(lazy_edges)>=18 or
                        PurePosixPath(target).suffix not in EXT or not has(target)):
                        raise _link_failure_at(Unsupported("local_lazy_target_not_a_bound_project_module"),path,dep)
                    lazy_edges.append(dict(importer=path,requested=dep,target=target,originalDelayPreserved=True))
                if target.endswith(".css"):
                    if not side_effect or target.endswith(".module.css"):
                        raise Unsupported("only_side_effect_local_css_supported")
                    source_name=target
                    if source_name in style_inputs:
                        target=style_inputs[source_name]
                    else:
                        if len(style_inputs)>=MAX_CSS:
                            raise Unsupported("react_css_graph_budget")
                        sheet=ts._bytes(files,source_name,CSS_CAP);input_total+=len(sheet)
                        if input_total>ts.MAX_TOTAL:
                            raise Unsupported("react_module_input_budget")
                        target=posixpath.join(base,PREFIX+"style-"+_sha(source_name.encode()+b"\0"+sheet)[:24]+".mjs")
                        style_inputs[source_name]=target
                        clean_sheet=re.sub(rb"/\*[\s\S]*?\*/",b" ",sheet)
                        if TAILWIND_DIRECTIVE.search(clean_sheet):
                            deferred_styles[source_name]=(target,sheet)
                        else:
                            processed=_css(sheet);output_total+=len(processed)
                            vendor[target]=processed
                            reports.append(dict(path=source_name,inputSha256=_sha(sheet),outputSha256=_sha(processed),
                                                outputPath=target,inputBytes=len(sheet),outputBytes=len(processed),imports=[]))
                elif target not in found and target not in pending:pending.append(target)
            elif dep in bare:
                vendor_used.add(dep)
                target=posixpath.join(base,PREFIX+bare[dep])
            else:
                if external_lock is None:
                    raise _link_failure_at(Unsupported("browser_runtime_dependency_requires_exact_npm_lock"),path,dep)
                target=enrolled(dep,names=names)
                direct_public.add(dep)
            patches.append((lo,hi,json.dumps(_rel_import(target,path))))
            imports.append(target)
        for lo,hi,replacement in reversed(patches):
            ascii_text=ascii_text[:lo]+replacement+ascii_text[hi:]
        out=ascii_text.encode("ascii")
        output_total+=len(out)
        if output_total>ts.MAX_OUTPUT:
            raise Unsupported("react_module_output_budget")
        found[path]=out
        reports.append(dict(path=path,inputSha256=_sha(source),outputSha256=_sha(out),
                            inputBytes=len(source),outputBytes=len(out),imports=imports))
    if react and "react-dom/client" not in vendor_used:
        raise Unsupported("react_client_module_not_linked")
    cjs_receipts={}
    strict_kind="npm_strict_browser_commonjs_pending_ast"
    def wrap_cjs(root,module,requested):
        from tools import browser_cjs as bridge
        if "*" in requested:raise Unsupported("cjs_namespace_or_unproven_side_effect_not_supported")
        edges={};done={};active=set()
        def collect(target,data):
            if time.monotonic()>=deadline:raise Unsupported("react_transform_deadline")
            if target in active or len(active)>=12:raise Unsupported("cjs_dependency_cycle_or_depth")
            if target in done:return done[target]
            active.add(target);edges[target]=[]
            probe=False
            try:facts=bridge.analyze(data.data)
            except bridge.Refuse as exc:
                if (exc.code!="cjs_runtime_reference_not_supported" or not fixed_production_18 or
                        not data.pin.resolved.startswith("https://registry.npmjs.org/") or _sha(data.data)!=data.sha256):
                    raise _cjs_failure(exc,data) from None
                # A published bytes-verified module may keep one audited typeof
                # feature-test in the existing no-network isolated browser. The
                # parser still refuses every broader use of browser/host globals.
                try:
                    facts=bridge.analyze(data.data,isolated_dom_feature=True)
                except bridge.Refuse as refused:
                    raise _cjs_failure(refused,data) from None
                probe=True
            links={}
            for dep in facts["requires"]:
                if dep=="react" and dep in bare:
                    # Only the fixed React singleton is an eligible ESM bridge
                    # dependency. No context-sensitive imports or live binding shims.
                    other=posixpath.join(base,PREFIX+bare[dep])
                    links[dep]={"path":_rel_import(other,target),"kind":"esm-default"}
                    continue
                other=enrolled(dep,data,("default",))
                child=package_modules[other]
                if child.basis!=strict_kind:raise Unsupported("unqualified_cjs_to_esm_dependency")
                verified,_,_=collect(other,child)
                links[dep]={"path":_rel_import(other,target),"kind":"cjs-default","moduleId":other,
                            "verifiedNamedExports":sorted(verified)}
                if other not in edges[target]:edges[target].append(other)
            known=set(facts["namedExports"])
            selector=facts.get("productionRedirect")
            if selector:
                row=links.get(selector) or {}
                if row.get("kind")!="cjs-default":raise Unsupported("cjs_selector_target_not_cjs")
                known=set(row["verifiedNamedExports"])
            active.remove(target);done[target]=(known,links,probe)
            return done[target]
        try:
            _,resolved,probe=collect(root,module)
            out,proof=bridge.wrap(module.data,resolved,sorted(requested),graph=edges,module_id=root,
                                  isolated_dom_feature=probe)
        except bridge.Refuse as exc:raise _cjs_failure(exc,module) from None
        return out,proof
    lib_budget=0;passes=0
    while package_pending:
        target=package_pending.pop(0)
        required=set(demands[target])
        if completed.get(target)==required:continue
        passes+=1
        if passes>(300 if fixed_production_18 else 145):raise Unsupported('public_browser_module_link_pass_budget')
        module=package_modules[target]
        if not 0<len(module.data)<=350*1024:
            raise Unsupported('public_browser_module_byte_budget')
        if module.basis==strict_kind:
            out,proof=wrap_cjs(target,module,required)
            lib_budget+=len(out)-len(vendor.get(target,b''))
            if lib_budget>4*1024**2:raise Unsupported('public_browser_runtime_size_budget')
            vendor[target]=out;completed[target]=required;cjs_receipts[target]=proof
            continue
        cut=None
        if required and '*' not in required and packages.declared_side_effect_free(module):
            # Slice only the publisher's AST while module/export boundaries are
            # intact. The normalizer may otherwise rewrite a pure barrel into
            # thousands of imports plus local exports before we can see it.
            try:cut=_slice_barrel(module.data,required,deadline,package=(packages,module))
            except UnicodeDecodeError:pass
        if cut is not None:
            slices[target]={'sourceSha256':module.sha256,'requested':sorted(required),'publicSideEffectsDeclaration':False}
        elif target in slices:
            del slices[target]
        emitted=_run(binary,cut or module.data,'.js',deadline)
        visibility.pop(target,None)
        local_method=(fixed_production_18 and cut is None and packages.declared_side_effect_free(module))
        try:normalized,edges=_named_links(emitted,deadline,local_fetch_binding=local_method)
        except Unsupported as initial:
            eligible=(cut is None and initial.reason in ('browser_module_static_link_analysis_rejected','host_or_remote_runtime_dependency')
                and packages.declared_side_effect_free(module) and required and ('*' not in required or fixed_production_18) and visibility_runs<8)
            validated=None;failure=initial
            if eligible:
                visibility_runs+=1
                mode_options=(True,) if '*' in required else (False,True) if fixed_production_18 else (False,)
                for prod in mode_options:
                    baseline=_run(binary,module.data,'.js',deadline,production_vendor=True) if prod else emitted
                    projected=_visible_exports(baseline,required,deadline,production=prod)
                    if projected is None:continue
                    admitted,proof=projected
                    try:normalized,edges=_named_links(admitted,deadline,local_fetch_binding=local_method)
                    except Unsupported as err:
                        failure=err
                        continue
                    validated=proof
                    break
            if validated is None:
                failure.blockAt={'importer':module.pin.name+'@'+module.pin.version,'requested':module.path}
                raise failure
            visibility[target]=dict(package=module.pin.name,version=module.pin.version,path=module.path,
                 officialModuleSha256=module.sha256,demand=sorted(required),retainedGraphPassedStrictLink=True,**validated)
        fix=[]
        for dep,lo,hi,only_effect,names in edges:
            if dep in bare:
                other=posixpath.join(base,PREFIX+bare[dep])
            else:
                other=enrolled(dep,module,names)
            fix.append((lo,hi,json.dumps(_rel_import(other,target))))
        for lo,hi,replacement in reversed(fix):
            normalized=normalized[:lo]+replacement+normalized[hi:]
        out=normalized.encode('ascii')
        lib_budget+=len(out)-len(vendor.get(target,b''))
        if lib_budget>4*1024**2:
            raise Unsupported('public_browser_runtime_size_budget')
        vendor[target]=out
        if target in visibility:visibility[target]['servedModuleSha256']=_sha(out)
        completed[target]=required
    if len(deferred_styles)>1:raise Unsupported("multiple_tailwind_roots_not_supported")
    for source_name,(target,sheet) in deferred_styles.items():
        rendered,receipt=_tailwind_style(entry,html,base,files,has,project_sources,sheet)
        output_total+=len(rendered)
        if output_total>ts.MAX_OUTPUT:raise Unsupported("react_module_output_budget")
        vendor[target]=rendered
        style_receipts[target]=receipt
        reports.append(dict(path=source_name,inputSha256=_sha(sheet),outputSha256=_sha(rendered),
                            outputPath=target,inputBytes=len(sheet),outputBytes=len(rendered),imports=[]))
    qualification['additionalDeclaredButNotLoaded']=max(0,qualification['additionalDeclaredButNotLoaded']-len({
        '/'.join(dep.split('/')[:2]) if dep.startswith('@') else dep.split('/')[0] for dep in direct_public}))

    return found,vendor,dict(schema="studio/offline-react/v1" if react else "studio/offline-browser-esm/v1",
        mode="fixed-react-client-stdin" if react else "fixed-browser-esm-client",
        entry=entry,moduleEntry=head,htmlSha256=_sha(html),sourceFiles=reports,packageQualification=qualification,
        compilerSha256=ts.DIGEST,compilerVersion=ts.VERSION,staticImportParser="typescript-5.9.3-ast" if _ast_tool() else "conservative-normalized-token-scan",hostExecutedProjectCode=False,
        projectConfigRead=local_view is not None,networkFetch=False,repositoryScriptsExecuted=False,
        declarativeLocalAliases=(dict(local_view[1],links=[dict(importer=owner,declared=value,target=target)
             for (owner,value),target in local_links.items()],jsxImportSource=jsx_source) if local_view is not None else None),
        trustedRegistryPreflight=bool(registry_fetch),publicBrowserDependencyGraph=packages.receipt() if packages else None,
        **({'exactLocalLazyLinks':lazy_edges} if lazy_edges else {}),
        verifiedStaticReExports=slices,browserCommonJsWrappers=cjs_receipts,qualifiedStyles=style_receipts,
        esmCommentClassifications=list(comment_receipts.values()),
        verifiedFunctionProjections=visibility,
        supportedServer=False,bundledRepository=False,versions=versions,
        vendorProvenanceSha256=locks.get("PROVENANCE.json"),vendorLicenseSha256=locks.get("LICENSE.txt"),
        pinnedReactDomBrowserExtension=REACT18_DOM_EXTENSION if fixed_production_18 else None,
        officialReactRuntime=official_runtime,
        vendorFiles={k:dict(sha256=_sha(v),bytes=len(v)) for k,v in vendor.items()},
        limits=dict(sourceFiles=MAX_FILES,inputBytes=ts.MAX_TOTAL,outputBytes=ts.MAX_OUTPUT,deadlineSeconds=SECONDS))
