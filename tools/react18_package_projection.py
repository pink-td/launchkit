#!/usr/bin/env python3
"""Rebuild the fixed React 18 browser runtime from pinned public npm release bytes.

None of the downloaded scripts are evaluated by this process. The npm packages
are bounded and inspected in memory; only fixed production files go into the
already-pinned esbuild binary through stdin, without bundle/resolver/plugin mode.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tarfile
import urllib.request

HOME=Path(__file__).resolve().parent
ROOT=HOME.parent.parent
BIN=ROOT/"node_modules"/"@esbuild"/"win32-x64"/"esbuild.exe"
ESBUILD_VERSION="0.28.1"
ESBUILD_SHA="ec02ee9b14ab332416fedd10614dfb80eed5304d94f67745067c011934a8c3c3"
REGISTRY="https://registry.npmjs.org"
LICENSE_SHA="52412d7bc7ce4157ea628bbaacb8829e0a9cb3c58f57f99176126bc8cf2bfc85"
PACKAGES={
 "react":dict(version="18.3.1", integrity="sha512-wS+hAgJShR0KhEvPJArfuPVN1+Hz1t0Y6n5jLrGQbkb4urgPE/0Rve+1kMB1v/oWgHgm4WIcV+i7F2pTVj+2iQ==",archiveSHA="8d9bed01a672e7eaf387942d781ad47c6a43089a30a0306060f9fd5ac7870347",manifestSHA="d4e68a5c96babb20cad1daafea8b78822eae45b341552cf5418d06a5304fa64c"),
 "react-dom":dict(version="18.3.1", integrity="sha512-5m4nQKp+rZRb09LNH59GM4BxTh9251/ylbKIbpe7TpGxfJ+9kv6BLkLBXIjjspbgbnIBNqlI23tRnTWT0snUIw==",archiveSHA="031d4427a99f2f3f6cac18bbbf308594a67e4f47d10f4896fdec446505b040e0",manifestSHA="d2f29e31bd48b833e48cd7bbf41f192e8ee4ff8da249fdbe10d4ac4114b8b12e"),
 "scheduler":dict(version="0.23.2", integrity="sha512-UOShsPwz7NrMUqhR6t0hWjFduvOzbtv7toDH1/hIrfRNIDBnnBWd0CwJTGvTpngVlmwGCdP9/Zl/tVrDqcuYzQ==",archiveSHA="e4f1d8fe63a9ab93ef66c92b0ad1af9c1326adbf7f1bd5e9053cac0fee6f26ae",manifestSHA="0893643a24576d727174e639586b8833a53f2a7b4a2199a719b9cfcebe9bae88")
}
MODULES={
 "react":("react","cjs/react.production.min.js","4b35e378f469c4f492c7514bb106b5833746dbbae80496bd4aa9acc6e9ac4b42",()),
 "react-dom":("react-dom","cjs/react-dom.production.min.js","cbf7fe6b9726ee65f8bcd5715289cc5161c8dacf74d0b8aaa0d29412516f5f47",("react","scheduler")),
 "react-dom/client":("react-dom","client.js","a510041dfc40d69b3aa574e5e111864186c711fbeb3db41aa2f27196b27c429f",("react-dom",)),
 "scheduler":("scheduler","cjs/scheduler.production.min.js","f6cb8cf42696980c702f6b879417ab8bd489660485eb012b46f67e92e18a78ee",()),
 "react/jsx-runtime":("react","cjs/react-jsx-runtime.production.min.js","76e3364c46895ed2c4a8d5cc332e5e4ef31d6f732d35b1e56826dc5895245452",("react",)),
}

class Refuse(ValueError):pass

def sha(x):return hashlib.sha256(x).hexdigest()

def require(condition,reason):
    if not condition:raise Refuse(reason)

def local_safe(p):
    require(p.resolve()==p and p.is_relative_to(ROOT),"Non-local or linked compiler/output")
    require(all(not n.is_symlink() and not getattr(n,"is_junction",lambda:False)() for n in (p,*p.parents) if n.is_relative_to(ROOT)),"Linked compiler/output")
    return p

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a):raise Refuse("Official endpoint attempted a redirect")

def public_get(path,limit):
    require(re.fullmatch(r"/(?:react|react-dom|scheduler)/(?:\d+\.\d+\.\d+|-/[a-z-]+-\d+\.\d+\.\d+\.tgz)",path),"Unexpected network endpoint")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),NoRedirect())
    req=urllib.request.Request(REGISTRY+path,headers={"User-Agent":"Studio-local-runtime-lock/1",
        "Accept":"application/json,application/octet-stream","Accept-Encoding":"identity"})
    with op.open(req,timeout=20) as r:
        require(r.geturl()==REGISTRY+path and r.status==200,"Official response location/format changed")
        out=r.read(limit+1)
    require(0<len(out)<=limit,"Official response exceeded budget")
    return out

def exact_tar(archive,requested):
    result={};seen=set();size=0;count=0
    with tarfile.open(fileobj=io.BytesIO(archive),mode="r:gz",errorlevel=2) as t:
        for item in t:
            count+=1
            name=item.name
            pp=PurePosixPath(name)
            require(count<=400 and len(name)<=180 and item.size>=0 and
                    pp.parts and pp.parts[0]=="package" and all(x not in ("..",".","") for x in name.split("/"))
                    and not pp.is_absolute() and not re.search(r"[\\:\x00-\x1f]",name)
                    and (item.isfile() or item.isdir()),"Invalid tar member or oversized package inventory")
            require(name.casefold() not in seen,"Duplicate or ambiguous package member")
            seen.add(name.casefold())
            size+=item.size
            require(size<=16*1024**2,"Uncompressed official package exceeded budget")
            rel=name.removeprefix("package/")
            if rel not in requested:continue
            require(item.isfile() and 0<item.size<=250000,"Unexpected production module size")
            with t.extractfile(item) as f:
                b=f.read(250001)
            require(len(b)==item.size,"Truncated production module")
            result[rel]=b
    require(set(result)==set(requested),"Missing declared source member")
    return result

def get_package(n):
    pin=PACKAGES[n];v=pin["version"]
    meta_path=f"/{n}/{v}";dist_path=f"/{n}/-/{n}-{v}.tgz"
    metadata=public_get(meta_path,320000)
    m=json.loads(metadata);dist=m.get("dist") or {}
    require(m.get("name")==n and m.get("version")==v and m.get("license")=="MIT"
            and dist.get("tarball")==REGISTRY+dist_path and dist.get("integrity")==pin["integrity"],
            "Official version, tarball URL or SRI is not the pinned release")
    raw=public_get(dist_path,6*1024**2)
    sri="sha512-"+base64.b64encode(hashlib.sha512(raw).digest()).decode("ascii")
    require(sri==pin["integrity"] and sha(raw)==pin["archiveSHA"],"Official tarball does not match its release pin")
    wanted={"LICENSE","package.json"}|{row[1] for row in MODULES.values() if row[0]==n}
    files=exact_tar(raw,wanted)
    require(sha(files["LICENSE"])==LICENSE_SHA and b"Permission is hereby granted" in files["LICENSE"],"MIT license changed")
    installed=json.loads(files["package.json"])
    require(installed.get("name")==n and installed.get("version")==v and installed.get("license")=="MIT"
            and sha(files["package.json"])==pin["manifestSHA"],"Tar manifest does not match the pinned public release")
    return files,dict(name=n, version=v, officialMetadata=REGISTRY+meta_path, tarball=REGISTRY+dist_path,
                      npmDistIntegrity=sri,tarballSha256=sha(raw),tarballBytes=len(raw),packageJsonSha256=sha(files["package.json"]),
                      licenseSha256=LICENSE_SHA)

def compiler():
    binary=local_safe(BIN)
    require(binary.is_file() and 1_000_000<binary.stat().st_size<16_000_000,"Unexpected compiler asset")
    with binary.open("rb") as f:
        require(hashlib.file_digest(f,"sha256").hexdigest()==ESBUILD_SHA,"Compiler identity changed")
    return binary

def run_transform(binary,source):
    cmd=[str(binary),"--loader=js","--format=esm","--target=es2020","--charset=ascii","--log-level=error",
         "--minify","--legal-comments=inline",'--define:process.env.NODE_ENV="production"']
    env={k:v for k,v in os.environ.items() if k.upper() in ("WINDIR","SYSTEMROOT")}
    env.update(GOMAXPROCS="2",GOMEMLIMIT="80MiB")
    q=subprocess.run(cmd,input=source,stdout=subprocess.PIPE,stderr=subprocess.PIPE,shell=False,env=env,cwd=binary.parent,timeout=10,
                     creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    require(q.returncode==0 and 90_000<=len(q.stdout)<=800_000 and b"Permission is hereby granted" in q.stdout,"Pinned compiler rejected the immutable production graph")
    return q.stdout

def closure(all_files,binary):
    license_text=all_files["react"]["LICENSE"].decode("ascii").replace("*/","* /")
    parts=["/*! React 18.3.1, ReactDOM 18.3.1, Scheduler 0.23.2.\n"+license_text+" */\n",
           "const modules=Object.create(null),loaded=Object.create(null);\n"]
    graph={};exports={};audit=[]
    for name,(pkg,rel,digest,edges) in MODULES.items():
        data=all_files[pkg][rel]
        require(sha(data)==digest,"Production landmark changed")
        text=data.decode("utf8")
        deps=tuple(sorted(set(re.findall(r"""\brequire\s*\(\s*["']([^"']+)["']\s*\)""",text))))
        require(deps==tuple(sorted(edges)),"Production dependency graph changed")
        graph[name]=list(edges)
        exports[name]=sorted(set(re.findall(r'\bexports\.([A-Za-z_$][\w$]*)\s*=',text)))
        audit.append(dict(module=name,package=pkg,officialPath=rel,sha256=sha(data),bytes=len(data),directRequires=deps))
        parts.append("modules["+json.dumps(name)+"]=function(module,exports,require){\n"+text+"\n};\n")
    parts += ["const edges="+json.dumps(graph,separators=(",",":"))+";\n", """function take(name){
 if(loaded[name])return loaded[name].exports;
 if(!Object.prototype.hasOwnProperty.call(edges,name))throw Error("Unavailable bundled React component");
 const cell={exports:{}};loaded[name]=cell;
 modules[name](cell,cell.exports,next=>{
   if(!edges[name].includes(next))throw Error("Unavailable bundled React edge");
   return take(next);
 });
 return cell.exports;
}
const R=take("react"),C=take("react-dom/client"),J=take("react/jsx-runtime");
export {R,C,J};"""]
    result={"react-runtime.mjs":run_transform(binary,"".join(parts).encode("utf8"))}
    defs=(("react","react.mjs","R",{"useState","createElement","Fragment"}),
          ("react-dom/client","react-dom-client.mjs","C",{"createRoot","hydrateRoot"}),
          ("react/jsx-runtime","jsx-runtime.mjs","J",{"jsx","jsxs","Fragment"}))
    for ident,name,sym,core in defs:
        wanted=exports[ident]
        require(core.issubset(wanted),"Required public browser exports did not match the pinned package")
        result[name]=(f'import {{{sym}}} from "./react-runtime.mjs";\n'
                      f'export const {{{",".join(wanted)}}}={sym};\nexport default {sym};\n').encode("ascii")
    return result,audit

def build():
    binary=compiler()
    folders={};packages=[]
    for k in PACKAGES:
        files,proof=get_package(k)
        folders[k]=files;packages.append(proof)
    out,edges=closure(folders,binary)
    source=dict(schema="studio/browser-runtime-lock/1",scope="React 18 standard browser client",licenses="MIT",
                versions={k:v["version"] for k,v in PACKAGES.items()},compilerVersion=ESBUILD_VERSION,compilerSha256=ESBUILD_SHA,
                origin="fixed public official npm release tarballs",dependencies=packages,productionEdges=edges,
                sourceRebuildSha256=sha(local_safe(HOME/"build.py").read_bytes()),
                buildMode="closed in-memory fixed CJS closure followed by pinned esbuild single stdin; no package install or project script",
                serverModulesIncluded=False,hostExecutedPackageCode=False,licensesSha256=LICENSE_SHA,
                outputs={k:dict(sha256=sha(v),bytes=len(v)) for k,v in sorted(out.items())})
    out["PROVENANCE.json"]=(json.dumps(source,ensure_ascii=True,sort_keys=True,indent=2)+"\n").encode("ascii")
    out["LICENSE.txt"]=folders["react"]["LICENSE"]
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--emit",action="store_true",help="initially create the fixed assets; refuses to overwrite")
    opts=p.parse_args()
    require(HOME.name=="vendor_local_react18" and HOME.parent.name=="tools" and local_safe(HOME).is_dir(),
            "Use this builder in the Studio checkout")
    assets=build()
    if opts.emit:
        require(not any(local_safe(HOME/k).exists() for k in assets),"Will not overwrite provisioned assets")
        for name,blob in assets.items():
            with local_safe(HOME/name).open("xb") as f:f.write(blob)
    else:
        for name,blob in assets.items():require(local_safe(HOME/name).read_bytes()==blob,"Existing browser runtime did not rebuild byte-for-byte")
    print(json.dumps({k:dict(bytes=len(v),sha256=sha(v)) for k,v in assets.items()},sort_keys=True))

if __name__=="__main__":main()
