"""Rebuild strictly pinned LaunchKit browser assets from the project's local tools.

This is a LaunchKit installation command, not a compiler for an input GitHub
project. It does not fetch packages, start the workbench or execute package code.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import stat
import os
from pathlib import Path
import socket
import tempfile
import time
from urllib import error

from tools import offline_react as react
from tools import offline_ts as ts

ROOT = Path(__file__).resolve().parents[1]
VERSION = "0.28.1"
CAP = 1_050_000
REACT18_SOURCE_SHA="b30a99b27c89486c4386a3c8eb8c6b4d858c4792f088b2f0f34f640d06fc7f55"


class RestoreBlocked(ValueError):
    pass


def _require(test, reason):
    if not test:
        raise RestoreBlocked(reason)


def _hash(data):
    return hashlib.sha256(data).hexdigest()


def _path(path):
    _require(ROOT.resolve(strict=True)==ROOT and path.is_relative_to(ROOT)
             and path.resolve()==path, "runtime_restore_path_not_local")
    for part in (path,*path.parents):
        try:
            flag=getattr(part.lstat(),"st_file_attributes",0)
        except FileNotFoundError:
            flag=0
        _require(not part.is_symlink() and not getattr(part,"is_junction",lambda:False)()
                 and not (flag & stat.FILE_ATTRIBUTE_REPARSE_POINT),"runtime_restore_linked_output")
        if part==ROOT:
            break
    return path


def react19():
    """Generate the exact installed profile from the audited compiler/source pins."""
    binary=ts._trusted_bin()
    out,inputs=react._vendor(binary,time.monotonic()+16)
    files={key.removeprefix(react.PREFIX):value for key,value in out.items()}
    files["LICENSE.txt"]=react._locked("react/LICENSE",react.MIT,3000)
    manifest=dict(schema="studio/browser-runtime-lock/1",licenses="MIT",
                  source="already installed copy dependencies / exact production CJS files",
                  method="closed fixed CJS table; local esbuild single stdin; browser ESM; no repository sources",
                  versions=react.VERSION,compilerVersion=VERSION,compilerSha256=_hash(binary.read_bytes()),
                  inputs=inputs,outputs={k:dict(bytes=len(v),sha256=_hash(v)) for k,v in files.items() if k in react.VENDOR})
    files["PROVENANCE.json"]=(json.dumps(manifest,sort_keys=True,indent=2)+"\n").encode("ascii")
    return files,react.INSTALLED_LOCK


def extended_dom(files):
    """Project one fixed extension from an already verified base bundle only."""
    source=files["react-runtime.mjs"]
    _require(_hash(source)==react.REACT18_LOCK["react-runtime.mjs"],"runtime_restore_react18_base_mismatch")
    prior=b'gf=zl("react/jsx-runtime");export{yf as C,gf as J,hf as R};\n'
    replaced=b'gf=zl("react/jsx-runtime"),studioDOM=zl("react-dom");export{yf as C,gf as J,hf as R,studioDOM as D};\n'
    _require(source.endswith(prior) and source.count(prior)==1,"runtime_restore_react18_extension_shape_changed")
    return {
        "react-runtime-dom.mjs":source[:-len(prior)]+replaced,
        "react-dom.mjs":b"""// ReactDOM 18 browser entry. MIT; see LICENSE.txt and pinned base PROVENANCE.json.
// Serve react-runtime-dom.mjs as react-runtime.mjs for this entire profile.
import {D} from "./react-runtime.mjs";
export const {createPortal,createRoot,findDOMNode,flushSync,hydrate,hydrateRoot,render,unmountComponentAtNode,unstable_batchedUpdates,unstable_renderSubtreeIntoContainer,version}=D;
export default D;
""",
    }


def _get_release(package, fetch):
    """One bounded retry for an explicit temporary service or connection error."""
    for attempt in range(2):
        try:
            return fetch(package)
        except error.HTTPError as exc:
            if exc.code not in (500,502,503,504) or attempt:
                raise RestoreBlocked("runtime_restore_official_npm_response_unavailable") from None
        except (error.URLError, TimeoutError, ConnectionResetError) as exc:
            reason=exc.reason if isinstance(exc,error.URLError) else exc
            transient=(isinstance(reason,(TimeoutError,ConnectionResetError)) or
                       isinstance(reason,socket.gaierror) and reason.errno in (socket.EAI_AGAIN,11002))
            if not transient or attempt:
                raise RestoreBlocked("runtime_restore_official_npm_unreachable") from None
        time.sleep(.4)


def react18():
    """Explicitly requested, approved full fixed npm transport; package code is data."""
    recipe_path=_path(ROOT/"tools"/"react18_package_projection.py")
    _require(recipe_path.stat().st_size<=24_000 and
             _hash(recipe_path.read_bytes().replace(b"\r\n",b"\n"))==REACT18_SOURCE_SHA,
             "runtime_restore_react18_source_mismatch")
    from tools import react18_package_projection as P
    binary=ts._trusted_bin()
    compiler_hash=_hash(binary.read_bytes())
    _require(compiler_hash==P.ESBUILD_SHA,"runtime_restore_react18_compiler_mismatch")
    packages={}
    receipts=[]
    try:
        for name in P.PACKAGES:
            content,proof=_get_release(name,P.get_package)
            packages[name]=content
            receipts.append(proof)
        base,edges=P.closure(packages,binary)
    except P.Refuse:
        raise RestoreBlocked("runtime_restore_react18_release_or_projection_mismatch") from None
    ancestry=dict(schema="studio/browser-runtime-lock/1",scope="React 18 standard browser client",licenses="MIT",
                  versions={k:v["version"] for k,v in P.PACKAGES.items()},compilerVersion=P.ESBUILD_VERSION,
                  compilerSha256=compiler_hash,origin="fixed public official npm release tarballs",
                  dependencies=receipts,productionEdges=edges,sourceRebuildSha256=REACT18_SOURCE_SHA,
                  buildMode="closed in-memory fixed CJS closure followed by pinned esbuild single stdin; no package install or project script",
                  serverModulesIncluded=False,hostExecutedPackageCode=False,licensesSha256=P.LICENSE_SHA,
                  outputs={k:dict(bytes=len(v),sha256=_hash(v)) for k,v in sorted(base.items())})
    base["PROVENANCE.json"]=(json.dumps(ancestry,ensure_ascii=True,sort_keys=True,indent=2)+"\n").encode("ascii")
    base["LICENSE.txt"]=packages["react"]["LICENSE"]
    base.update(extended_dom(base))
    return base,{**react.REACT18_LOCK,**react.REACT18_DOM_EXTENSION}


def installed_status(home, locks):
    missing=[]
    for name,digest in locks.items():
        p=_path(home/name)
        if p.exists():
            _require(p.is_file() and 0<p.stat().st_size<=CAP and _hash(p.read_bytes())==digest,
                     "runtime_restore_existing_asset_mismatch")
        else:
            missing.append(name)
    return missing


def validate(files, locks):
    _require(set(files)==set(locks),"runtime_restore_manifest_mismatch")
    for name,digest in locks.items():
        buf=files[name]
        _require(len(buf)<=CAP and _hash(buf)==digest,"runtime_restore_rebuild_hash_mismatch")


def inspect(home, files):
    missing=[]
    for name,data in files.items():
        p=_path(home/name)
        if p.exists():
            _require(p.is_file() and p.stat().st_size==len(data) and p.read_bytes()==data,
                     "runtime_restore_existing_asset_mismatch")
        else:
            missing.append(name)
    return missing


def provision(home, files, locks, *, apply=False):
    validate(files,locks)
    _path(home)
    _require(home.parent.is_dir() and (not home.exists() or home.is_dir()),"runtime_restore_home_unavailable")
    missing=inspect(home,files)
    if not apply or not missing:
        return missing,[]
    if not home.exists():
        home.mkdir()
    restored=[]
    for name in missing:
        dst=_path(home/name)
        fd,temp=tempfile.mkstemp(prefix=".runtime-build-",dir=home)
        staging=_path(Path(temp))
        try:
            with os.fdopen(fd,"wb") as handle:
                handle.write(files[name])
            # Hard link with a new destination name: atomic, no overwrite.
            os.link(staging,dst)
            restored.append(name)
        finally:
            _path(staging).unlink()
    _require(not inspect(home,files),"runtime_restore_post_write_verification_failed")
    return [],restored


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--profile",choices=("react19","react18"),default="react19")
    p.add_argument("--apply",action="store_true",help="restore missing files only; verifies exact bytes beforehand")
    p.add_argument("--official-npm",action="store_true",help="allow the three fixed public React 18 npm packages; no install")
    args=p.parse_args(argv)
    profile=args.profile
    if args.official_npm and profile!="react18":
        p.error("--official-npm is only for the pinned React 18 profile")
    try:
        home=ROOT/"tools"/("vendor_local_react18" if profile=="react18" else "vendor_local_react")
        locks={**react.REACT18_LOCK,**react.REACT18_DOM_EXTENSION} if profile=="react18" else react.INSTALLED_LOCK
        if profile=="react18" and not args.official_npm:
            missing=installed_status(home,locks)
            restored=[]
            _require(not (args.apply and missing),"runtime_restore_react18_needs_explicit_official_npm")
            verified=len(locks)-len(missing)
        else:
            files,locks=(react18 if profile=="react18" else react19)()
            missing,restored=provision(home,files,locks,apply=args.apply)
            verified=len(files)
        print(json.dumps(dict(profile=profile,status="missing" if missing else "ready",verified=verified,
                              missing=missing,restored=restored),ensure_ascii=True))
    except (RestoreBlocked,ts.Unsupported) as exc:
        print(json.dumps(dict(profile=profile,status="blocked",reason=str(exc)),ensure_ascii=True))
        return 2
    except (OSError,ValueError):
        print(json.dumps(dict(profile=profile,status="blocked",reason="local_runtime_restore_unavailable")))
        return 2
    return 2 if missing else 0


if __name__=="__main__":
    raise SystemExit(main())
