"""Integrity-checked, in-memory npm browser ESM admission. No npm or host code execution."""
from __future__ import annotations

import base64
from dataclasses import dataclass
import gzip
import hashlib
import io
import json
import posixpath
import re
import sys
import tarfile
import urllib.request
import zlib

REGISTRY = "https://registry.npmjs.org"
MAX_LOCK = 2 * 1024**2
MAX_ARCHIVE = 3 * 1024**2
MAX_EXPANDED = 32 * 1024**2
MAX_TOTAL = 64 * 1024**2  # compact resident members and index, not decompression work
MAX_VALIDATION_EXPANDED = 128 * 1024**2
MAX_PACKAGES = 16
MAX_MODULES = 240  # individual bodies also have a verified graph byte budget
MAX_FILES = 14000
MAX_SOURCE = 256 * 1024
MAX_MANIFEST = 256 * 1024
NAME = re.compile(r"(?:@[a-z0-9][a-z0-9._-]{0,48}/)?[a-z0-9][a-z0-9._-]{0,69}")
VERSION = re.compile(r"(?:0|[1-9]\d{0,6})\.(?:0|[1-9]\d{0,6})\.(?:0|[1-9]\d{0,6})(?:-[a-zA-Z0-9][a-zA-Z0-9.-]{0,35})?")
PART = re.compile(r"[A-Za-z0-9._-]{1,90}")
BAD_WIN = re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?",re.I)
DEP_FIELDS = ("dependencies","optionalDependencies","peerDependencies")
# This profile never opts into repo-supplied condition names. The publisher's
# declared order matters within the only active browser ES-module conditions.
CONDITIONS = {"browser","import","default"}
_TOKEN_RULE = re.compile(r"(?:@[A-Za-z0-9][A-Za-z0-9_.-]{0,38}/)?[A-Za-z][A-Za-z0-9_.:-]{0,62}(?:@[<>~=]*[0-9]{1,4}(?:\.[0-9]{1,4}){0,3})?")
CJS = re.compile(rb"\b(?:module\s*(?:\.\s*exports|\[\s*['\"]exports['\"]\s*\])|exports\s*(?:\.|\[|=(?!=))|(?:require|__require)\s*\()")


class Unsupported(ValueError):
    def __init__(self, reason):
        self.reason=reason
        super().__init__(reason)


def _check(ok,reason):
    if not ok:raise Unsupported(reason)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def _json(raw,cap,reason):
    def unique(items):
        out={}
        for k,v in items:
            if k in out:raise ValueError("duplicate key")
            out[k]=v
        return out
    _check(isinstance(raw,bytes) and 0<len(raw)<=cap,reason)
    try:m=json.loads(raw,object_pairs_hook=unique)
    except (ValueError,UnicodeError,RecursionError):raise Unsupported(reason) from None
    _check(isinstance(m,dict),reason)
    return m


def _is(pattern,s):
    return isinstance(s,str) and bool(pattern.fullmatch(s))


def _name(s):
    _check(_is(NAME,s) and '..' not in s and all(not x.endswith('.') for x in s.split('/')), "invalid_locked_package_name")
    return s


def _version(s):
    _check(_is(VERSION,s),"locked_package_requires_exact_version")
    return s


def _file(path):
    _check(isinstance(path,str) and 0<len(path)<=220,"invalid_browser_package_path")
    bits=path.split('/')
    _check(len(bits)<=18 and all(_is(PART,x) and x not in ('.','..') and not x.endswith('.') and not _is(BAD_WIN,x) for x in bits),
           "invalid_browser_package_path")
    return path


def _relative(base,ref):
    _check(isinstance(ref,str) and ref.startswith(('./','../')) and len(ref)<=220,"browser_package_relative_only")
    tokens=ref.split('/')
    for piece in tokens:
        if piece not in ('.','..'):_file(piece)
    return _file(posixpath.normpath(posixpath.join(posixpath.dirname(base),ref)))


def _specifier(text):
    _check(isinstance(text,str) and 0<len(text)<=200 and not text.startswith(('.', '/', '\\')), "only_bare_browser_package_import_allowed")
    parts=text.split('/')
    n=2 if text.startswith('@') else 1
    name=_name('/'.join(parts[:n]))
    trail='/'.join(parts[n:])
    return name,("./"+_file(trail)) if len(parts)>n else "."


def _key(slot):
    _check(isinstance(slot,str) and slot.startswith("node_modules/") and 0<len(slot)<=380,"invalid_npm_lock_slot")
    names=slot.removeprefix("node_modules/").split("/node_modules/")
    _check(1<=len(names)<=6,"npm_dependency_depth_budget")
    return tuple(_name(n) for n in names)


def _slot(chain):
    return "node_modules/"+"/node_modules/".join(chain)


def _url(name,version):
    last=name.rsplit('/',1)[-1]
    return REGISTRY+'/'+name+'/-/'+last+'-'+version+'.tgz'


def _official(url):
    _check(isinstance(url,str) and url.startswith(REGISTRY+'/') and len(url)<=260,"official_npm_registry_only")
    pair=url[len(REGISTRY)+1:].split('/-/')
    _check(len(pair)==2,"canonical_official_tarball_required")
    n=_name(pair[0]);prefix=n.rsplit('/',1)[-1]+'-'
    _check(pair[1].startswith(prefix) and pair[1].endswith('.tgz'),"canonical_official_tarball_required")
    v=_version(pair[1][len(prefix):-4])
    _check(_url(n,v)==url,"canonical_official_tarball_required")
    return url


def _sri(text):
    _check(isinstance(text,str) and bool(re.fullmatch(r'sha512-[A-Za-z0-9+/]{86}==',text)),"single_sha512_npm_integrity_required")
    try:b=base64.b64decode(text[7:],validate=True)
    except ValueError:raise Unsupported("single_sha512_npm_integrity_required") from None
    _check(len(b)==64 and "sha512-"+base64.b64encode(b).decode('ascii')==text,
           "single_sha512_npm_integrity_required")
    return b


def _decl(m):
    ans={}
    for field in DEP_FIELDS:
        d=m.get(field,{})
        _check(isinstance(d,dict) and len(d)<=150,"invalid_locked_dependency_declarations")
        for k,v in d.items():
            _name(k)
            _check(isinstance(v,str) and 0<len(v)<=100,"invalid_locked_dependency_requirements")
            _check(k not in ans or ans[k]==v,"conflicting_dependency_declarations")
            ans[k]=v
    return ans


def _trip(v):
    return tuple(int(n) for n in v.split('+')[0].split('-')[0].split('.'))


def _matches(declaration,actual):
    if declaration==actual:return True
    if '-' in actual:return False
    found=_trip(actual)
    for part in declaration.split('||'):
        q=part.strip()
        if q in ('*','x','X'):return True
        if _is(VERSION,q):
            if q==actual:return True
            continue
        if len(q)>1 and q[0] in ('^','~') and _is(VERSION,q[1:]) and '-' not in q[1:]:
            a,b,c=_trip(q[1:]);lo=(a,b,c)
            upper=(a,b+1,0) if q[0]=='~' else ((a+1,0,0) if a else (0,b+1,0) if b else (0,0,c+1))
            if lo<=found<upper:return True
            continue
        if re.fullmatch(r'\d{1,7}(?:\.(?:\d{1,7}|[xX*])){0,2}',q):
            fields=q.split('.')
            fixed=[int(n) for n in fields if n.isdigit()]
            if len(fixed)<3 and not any(not n.isdigit() for n in fields[:len(fixed)]) and found[:len(fixed)]==tuple(fixed):
                return True
            continue
        chunks=q.split()
        if 0<len(chunks)<=4 and all(re.fullmatch(r'(?:>=|<=|>|<|=)(?:0|[1-9]\d{0,6})\.(?:0|[1-9]\d{0,6})\.(?:0|[1-9]\d{0,6})',x) for x in chunks):
            valid=True
            for x in chunks:
                token=re.match(r'^([<>]=?|=)',x).group()
                v=_trip(x[len(token):])
                valid=valid and {'>=': found>=v,'<=': found<=v,'>':found>v,'<':found<v,'=':found==v}[token]
            if valid:return True
    return False


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*_):
        raise Unsupported("npm_redirect_not_allowed")


def fetch_official(pin,limit=MAX_ARCHIVE):
    """An explicit trusted PRE-FLIGHT action; never called by resolve()/relative()."""
    _check(isinstance(pin,PackagePin) and _key(pin.slot)[-1]==pin.name,"invalid_official_npm_pin")
    url=_official(pin.url)
    _check(_url(_name(pin.name),_version(pin.version))==url,"npm_locked_tarball_identity_mismatch")
    _sri(pin.integrity)
    _check(type(limit) is int and 1<=limit<=MAX_ARCHIVE,"npm_fetch_budget_invalid")
    op=urllib.request.build_opener(urllib.request.ProxyHandler({}),_NoRedirect())
    req=urllib.request.Request(url,headers={"User-Agent":"Studio-static-NPM-snapshot/1","Accept":"application/octet-stream","Accept-Encoding":"identity"})
    with op.open(req,timeout=15) as r:
        _check(r.status==200 and r.geturl()==url,"unexpected_official_npm_response")
        data=r.read(limit+1)
    _check(0<len(data)<=limit,"npm_tarball_byte_budget")
    _check(hashlib.sha512(data).digest()==_sri(pin.integrity),"npm_tarball_integrity_mismatch")
    return data


@dataclass(frozen=True)
class PackagePin:
    slot:str
    name:str
    version:str
    url:str
    integrity:str

    @property
    def resolved(self):return self.url


@dataclass(frozen=True)
class BrowserModule:
    pin:PackagePin
    path:str
    data:bytes
    sha256:str
    basis:str

    @property
    def slot(self):return self.pin.slot

    @property
    def name(self):return self.pin.name

    @property
    def version(self):return self.pin.version


class _TarMembers:
    # Only previously eligible source/manifest members may persist beyond the
    # one archive being validated. Each member decompresses independently.
    def __init__(self,budget):
        self._items={}
        self._oversized_sources=set()
        self.budget=budget
        self.retained=2048  # package/container baseline, charged before admission
        _check(self.retained<=budget,"npm_graph_retained_budget")

    def add(self,name,data):
        packed=zlib.compress(data,3)
        compressed=len(packed)<len(data)
        payload=packed if compressed else data
        # Conservative per-member allowance for keys, tuples and dict slots.
        self._charge(len(payload)+384+4*len(name))
        self._items[name]=(compressed,len(data),payload)

    def note_oversized_source(self,name):
        self._charge(384+4*len(name))
        self._oversized_sources.add(name)

    def contains_source_path(self,name):
        return name in self._items or name in self._oversized_sources

    def _charge(self,cost):
        _check(self.retained+cost<=self.budget,"npm_graph_retained_budget")
        self.retained+=cost

    def account_metadata(self,*roots):
        pending=list(roots);seen=set()
        while pending:
            item=pending.pop()
            if id(item) in seen:continue
            seen.add(id(item))
            self._charge(sys.getsizeof(item))
            if isinstance(item,dict):
                pending.extend(item.keys());pending.extend(item.values())
            elif isinstance(item,(tuple,list)):
                pending.extend(item)

    def get(self,name):
        item=self._items.get(name)
        if item is None:return None
        compressed,size,payload=item
        cap=MAX_MANIFEST if name=='package.json' else MAX_SOURCE
        _check(0<=size<=cap,"invalid_npm_compacted_module")
        if not compressed:
            _check(len(payload)==size,"invalid_npm_compacted_module")
            return payload
        try:
            decoder=zlib.decompressobj()
            data=decoder.decompress(payload,size+1)
        except zlib.error:raise Unsupported("invalid_npm_compacted_module") from None
        _check(len(data)==size and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail,
               "invalid_npm_compacted_module")
        return data

@dataclass
class _Package:
    pin:PackagePin
    manifest:dict
    declarations:dict
    files:_TarMembers
    expanded:int
    archive_sha:str
    manifest_sha:str


def _open_package(pin,raw,*,expand_limit=MAX_EXPANDED,retain_limit=MAX_TOTAL):
    _check(type(expand_limit) is int and 0<expand_limit<=MAX_EXPANDED,"npm_graph_expanded_budget")
    _check(isinstance(raw,bytes) and 0<len(raw)<=MAX_ARCHIVE,"npm_tarball_byte_budget")
    _check(hashlib.sha512(raw).digest()==_sri(pin.integrity),"npm_tarball_integrity_mismatch")
    try:
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as g: expanded=g.read(expand_limit+1)
        expanded_size=len(expanded)
        _check(1<=expanded_size<=expand_limit,
               "npm_tarball_expanded_budget" if expand_limit==MAX_EXPANDED else "npm_graph_expanded_budget")
        with tarfile.open(fileobj=io.BytesIO(expanded),mode='r:',errorlevel=2) as t:
            files=_TarMembers(retain_limit);seen=set();count=0
            for m in t:
                count+=1
                _check(count<=MAX_FILES and (m.isfile() or m.isdir()) and m.size>=0,"npm_archive_unsupported_member")
                if m.name=="package" and m.isdir():continue
                _check(m.name.startswith('package/'),"npm_archive_unexpected_root")
                n=_file(m.name.removeprefix('package/'))
                _check(n.casefold() not in seen,"npm_archive_ambiguous_member")
                seen.add(n.casefold())
                _check(not (n.lower().endswith(('.node','.wasm')) or n.split('/')[-1]=='binding.gyp'),"native_or_wasm_package_not_supported")
                if m.isfile() and (n=='package.json' or n.endswith(('.js','.mjs','.cjs'))):
                    cap=MAX_MANIFEST if n=='package.json' else MAX_SOURCE
                    if m.size>cap:
                        if n!='package.json':files.note_oversized_source(n)
                        continue
                    _check(0<=m.offset_data<=m.offset_data+m.size<=expanded_size,"truncated_npm_package_module")
                    files.add(n,expanded[m.offset_data:m.offset_data+m.size])
        del expanded
    except (tarfile.TarError,OSError,EOFError,ValueError,zlib.error) as x:
        if isinstance(x,Unsupported):raise
        raise Unsupported("invalid_npm_package_archive") from None
    manifest_raw=files.get('package.json')
    manifest=_json(manifest_raw,MAX_MANIFEST,"npm_publish_manifest_invalid")
    _check(manifest.get('name')==pin.name and manifest.get('version')==pin.version,"npm_package_identity_mismatch")
    _check(not manifest.get('gypfile') and not any(k in manifest for k in ('os','cpu','libc')),"platform_specific_npm_package_not_supported")
    scripts=manifest.get('scripts',{})
    _check(isinstance(scripts,dict) and not {"preinstall","install","postinstall"}.intersection(scripts),"npm_install_hook_package_not_supported")
    declarations=_decl(manifest)
    files.account_metadata(manifest,declarations)
    return _Package(pin,manifest,declarations,files,expanded_size,_sha(raw),_sha(manifest_raw))

def _condition_target(value,depth,branches):
    if isinstance(value,str):
        return value,branches
    _check(depth<4 and isinstance(value,dict) and 1<=len(value)<=12
           and all(isinstance(k,str) and _TOKEN_RULE.fullmatch(k) for k in value),
           "uncontrolled_npm_exports_conditions")
    for name,target in value.items():
        if name not in CONDITIONS:
            # An unenrolled condition is just syntax; never open its target.
            continue
        hit=_condition_target(target,depth+1,branches+(name,))
        if hit is not None:return hit
    return None


def _conditions(value):
    found=_condition_target(value,0,())
    if found is None:raise Unsupported("npm_browser_import_condition_missing")
    return found


def _browser_local(pkg,source):
    browser=pkg.manifest.get("browser")
    if browser is None or isinstance(browser,str):
        return source
    _check(isinstance(browser,dict) and len(browser)<=160,"unsupported_npm_browser_path_mapping")
    paths={}
    for a,b in browser.items():
        # Do not replace bare imports, supply empty shims, or read a host path.
        _check(isinstance(a,str) and isinstance(b,str) and a.startswith("./") and b.startswith("./"),
               "unsupported_npm_browser_path_mapping")
        left=_file(a[2:]);right=_file(b[2:])
        _check(left.endswith((".mjs",".js")) and right.endswith((".mjs",".js")),
               "unsupported_npm_browser_path_mapping")
        paths[left]=right
    dest=paths.get(source,source)
    _check(dest==source or paths.get(dest,dest)==dest,"unsafe_npm_browser_mapping_chain")
    return dest


def _classic_source(pkg,path):
    if path.endswith((".js",".cjs",".mjs")):
        return path
    options=[p for p in (path+".js",path+".cjs",path+"/index.js",path+"/index.cjs") if isinstance(pkg.files.get(p),bytes)]
    _check(len(options)==1,"ambiguous_commonjs_package_path")
    return options[0]


_QUALIFIED_ESM_BASIS=frozenset(("published_mjs","package_type_module","npm_module_field",
                                "npm_explicit_browser_esm_export","npm_module_field_matches_import_export"))


def _relative_esm_source(pkg,path):
    options=[p for p in (path+".js",path+".mjs",path+"/index.js",path+"/index.mjs")
             if pkg.files.contains_source_path(p)]
    _check(bool(options),"extensionless_relative_npm_esm_source_missing")
    _check(len(options)==1,"extensionless_relative_npm_esm_source_ambiguous")
    return _file(options[0])


def _public(pkg,subpath,*,allow_cjs=False):
    manifest=pkg.manifest
    require_esm=False
    if "exports" in manifest:
        exports=manifest["exports"]
        if isinstance(exports,dict) and any(x.startswith(".") for x in exports):
            _check(1<=len(exports)<=1024,"npm_public_exports_budget")
            for key in exports:
                if key==".":continue
                # Wildcards are never matched. A different declared wildcard must
                # not invalidate an explicit public entry such as the root.
                if "*" in key:
                    _check(key.startswith("./") and key.count("*")==1,"npm_uncontrolled_public_export")
                    continue
                _check(key.startswith("./") and _file(key[2:]),"npm_uncontrolled_public_export")
            _check(subpath in exports,"npm_package_subpath_not_public")
            exports=exports[subpath]
        else:
            _check(subpath==".","npm_package_subpath_not_public")
        target,branches=_conditions(exports)
        basis="npm_explicit_browser_esm_export" if "browser" in branches and "import" in branches else "npm_browser_import_default_export"
        _check(isinstance(target,str) and target.startswith("./"),"static_package_export_target_required")
        source=_file(target[2:])
        # Recognize the publisher's *same* explicitly declared ESM file,
        # not any default/require export or any different mapped file.
        # All usual tar integrity, strict ESM AST and dependency checks apply.
        if (subpath=="." and "import" in branches and manifest.get("browser") is None and
                source.endswith(".js") and manifest.get("module") in (target,source)):
            basis="npm_module_field_matches_import_export"
    else:
        if subpath!=".":
            _check(allow_cjs and subpath.startswith("./"),"npm_package_subpath_not_public")
            source=_classic_source(pkg,_file(subpath[2:]));basis="npm_commonjs_lexical_candidate"
        else:
            target=manifest.get("module")
            if isinstance(target,str) and target:
                source=_file(target.removeprefix("./"));basis="npm_module_field"
                if "." not in posixpath.basename(source):
                    source=_relative_esm_source(pkg,source)
                    require_esm=True
            else:
                target=manifest.get("main","index.js")
                _check(allow_cjs and isinstance(target,str) and target,"published_browser_esm_entry_required")
                source=_classic_source(pkg,_file(target.removeprefix("./")));basis="npm_commonjs_lexical_candidate"
    browser=manifest.get("browser")
    if isinstance(browser,str) and subpath==".":
        hint=_file(browser.removeprefix("./"))
        share=(source.endswith(".mjs") and hint==source[:-4] and
               (bool(pkg.files.get(source)) and bool(pkg.files.get(hint+".js"))))
        _check(hint==source or share,"unsupported_npm_browser_path_mapping")
    return _browser_local(pkg,source),basis,require_esm


class LockedBrowserPackages:
    """Preflight cache and offline module resolver. Every identifier is immutable input."""

    def __init__(self,lock,root_manifest=None,*,allow_cjs=False,verify_esm_comments=None):
        self._allow_cjs=allow_cjs is True
        self._verify_esm_comments=verify_esm_comments if callable(verify_esm_comments) else None
        if isinstance(lock,bytes):
            lock_raw=lock
        else:
            try:lock_raw=json.dumps(lock,ensure_ascii=True,separators=(',',':')).encode('ascii')
            except (ValueError,TypeError,RecursionError):raise Unsupported("invalid_npm_lock") from None
        locked=_json(lock_raw,MAX_LOCK,"invalid_npm_lock")
        _check(locked.get("lockfileVersion") in (2,3),"npm_lock_v2_v3_required")
        packages=locked.get("packages")
        _check(isinstance(packages,dict) and 1<=len(packages)<=7000 and isinstance(packages.get(""),dict),
               "invalid_npm_lock_packages")
        self._lock=packages
        self._root_decls=_decl(packages[""])
        if root_manifest is not None:
            if isinstance(root_manifest,bytes):
                rm=_json(root_manifest,MAX_MANIFEST,"npm_root_manifest_invalid")
            else:
                _check(isinstance(root_manifest,dict),"npm_root_manifest_invalid")
                rm=root_manifest
            _check(_decl(rm)==self._root_decls,"npm_root_manifest_lock_disagreement")
        self._packages={}
        self._issued={}
        self._lock_sha=_sha(lock_raw)
        self._expanded=0
        self._retained=0

    def _pin(self,slot,name):
        chain=_key(slot)
        p=self._lock.get(slot)
        _check(chain[-1]==name and isinstance(p,dict) and p.get("name",name)==name and not p.get("link")
               and not p.get("hasInstallScript"),"unsupported_locked_npm_package")
        version=_version(p.get("version"))
        resolved=_official(p.get("resolved"))
        _check(resolved==_url(name,version),"npm_locked_tarball_identity_mismatch")
        integrity=p.get("integrity");_sri(integrity)
        return PackagePin(slot,name,version,resolved,integrity)

    def _known(self,importer):
        _check(isinstance(importer,BrowserModule) and self._issued.get((importer.slot,importer.path)) is importer,
               "unknown_browser_package_importer")
        pkg=self._packages.get(importer.slot)
        _check(pkg is not None,"browser_package_importer_not_primed")
        return pkg

    def plan(self,specifier,importer=None):
        """Determine the exact lock slot and integrity; never fetches anything."""
        name,_=_specifier(specifier)
        if importer is None:
            chain=();decl=self._root_decls
        else:
            owner=self._known(importer)
            if name==owner.pin.name:
                return owner.pin
            chain=_key(owner.pin.slot)
            decl=owner.declarations
            locked_decl=_decl(self._lock[owner.pin.slot])
            _check(name in decl and decl.get(name)==locked_decl.get(name),"published_importer_lock_declaration_mismatch")
        _check(name in decl,"npm_dependency_not_declared_by_importer")
        for k in range(len(chain),-1,-1):
            place=_slot(chain[:k]+(name,))
            if place not in self._lock:continue
            pin=self._pin(place,name)
            _check(_matches(decl[name],pin.version),"npm_locked_dependency_version_outside_declaration")
            return pin
        raise Unsupported("npm_dependency_not_in_validated_lock")

    def prime(self,pin,raw):
        """Accept a caller-supplied/cache tarball only after integrity and shape checks."""
        _check(isinstance(pin,PackagePin) and self._pin(pin.slot,pin.name)==pin,"npm_pin_not_from_this_lock")
        _check(isinstance(raw,bytes) and 0<len(raw)<=MAX_ARCHIVE,"npm_tarball_byte_budget")
        if pin.slot in self._packages:
            _check(hashlib.sha512(raw).digest()==_sri(pin.integrity),"npm_tarball_integrity_mismatch")
            return pin
        _check(len(self._packages)<MAX_PACKAGES,"npm_graph_package_budget")
        _check(hashlib.sha512(raw).digest()==_sri(pin.integrity),"npm_tarball_integrity_mismatch")
        remaining=MAX_VALIDATION_EXPANDED-self._expanded
        _check(remaining>0,"npm_graph_expanded_budget")
        reserved=min(MAX_EXPANDED,remaining)
        self._expanded+=reserved
        # Keep the reserved charge on signed validation failures, which may
        # have already incurred arbitrary work inside this finite reservation.
        pkg=_open_package(pin,raw,expand_limit=reserved,retain_limit=MAX_TOTAL-self._retained)
        self._expanded-=reserved-pkg.expanded
        self._retained+=pkg.files.retained
        self._packages[pin.slot]=pkg
        return pin

    def prefetch(self,specifier,importer=None,*,fetch=fetch_official):
        """Explicit trusted preflight; resolve/relative do not call this."""
        pin=self.plan(specifier,importer)
        if pin.slot not in self._packages:
            _check(len(self._packages)<MAX_PACKAGES,"npm_graph_package_budget")
            self.prime(pin,fetch(pin))
        return pin

    def _module(self,pkg,source,basis,*,require_esm=False):
        if (pkg.pin.slot,source) in self._issued:
            mod=self._issued[(pkg.pin.slot,source)]
            _check(not require_esm or mod.basis in _QUALIFIED_ESM_BASIS,"extensionless_relative_npm_esm_not_qualified")
            return mod
        _check(len(self._issued)<MAX_MODULES,"npm_graph_module_budget")
        data=pkg.files.get(source)
        _check(isinstance(data,bytes) and 0<len(data)<=MAX_SOURCE,"npm_module_missing_or_oversized")
        if source.endswith(".mjs"):
            proven="published_mjs"
        elif source.endswith(".js") and (pkg.manifest.get("type")=="module" or basis in
              ("npm_module_field","npm_explicit_browser_esm_export","npm_module_field_matches_import_export")):
            proven="package_type_module" if pkg.manifest.get("type")=="module" else basis
        elif not require_esm and self._allow_cjs and (source.endswith(".cjs") or (source.endswith(".js") and CJS.search(data))):
            proven="npm_strict_browser_commonjs_pending_ast"
        else:
            raise Unsupported("extensionless_relative_npm_esm_not_qualified" if require_esm else
                              "ambiguous_or_commonjs_npm_output")
        try:data.decode("utf-8-sig")
        except UnicodeError:raise Unsupported("npm_module_utf8_required") from None
        _check(b'\0' not in data,"commonjs_npm_output_not_supported")
        if proven!="npm_strict_browser_commonjs_pending_ast" and CJS.search(data):
            # The normal path is still rejection. Only an explicitly ESM,
            # integrity-enrolled module whose raw markers are all real AST
            # comment trivia can continue to the unchanged strict link gate.
            from itertools import islice
            spans=[m.span() for m in islice(CJS.finditer(data),65)]
            _check(proven in _QUALIFIED_ESM_BASIS and len(spans)<=64
                   and self._verify_esm_comments is not None
                   and self._verify_esm_comments(data,spans,pkg.pin,source) is True,
                   "commonjs_npm_output_not_supported")
        mod=BrowserModule(pkg.pin,source,data,_sha(data),proven)
        self._issued[(pkg.pin.slot,source)]=mod
        return mod

    def resolve(self,specifier,importer=None):
        """Offline bare/public entry lookup, from the bounded validated cache only."""
        _,subpath=_specifier(specifier)
        pin=self.plan(specifier,importer)
        pkg=self._packages.get(pin.slot)
        _check(pkg is not None,"npm_package_requires_preflight_prime")
        source,basis,require_esm=_public(pkg,subpath,allow_cjs=self._allow_cjs)
        return self._module(pkg,source,basis,require_esm=require_esm)

    def relative(self,importer,ref):
        """Offline internal local import; no traversal above the same archive."""
        pkg=self._known(importer)
        path=_relative(importer.path,ref)
        if self._allow_cjs and importer.basis=="npm_strict_browser_commonjs_pending_ast":
            path=_classic_source(pkg,path)
        elif importer.basis in _QUALIFIED_ESM_BASIS and "." not in posixpath.basename(path):
            path=_relative_esm_source(pkg,path)
            return self._module(pkg,_browser_local(pkg,path),importer.basis,require_esm=True)
        return self._module(pkg,_browser_local(pkg,path),importer.basis)

    def star_sources(self,importer,paths):
        pkg=self._known(importer)
        _check(pkg.manifest.get("sideEffects") is False and isinstance(paths,list) and
               0<len(paths)<=400 and len(set(paths))==len(paths),"unqualified_star_source_inventory")
        total=0;out={}
        for ref in paths:
            _check(isinstance(ref,str) and ref.startswith("./") and ref.endswith(".mjs"),"unqualified_star_source_inventory")
            path=_browser_local(pkg,_relative(importer.path,ref))
            raw=pkg.files.get(path)
            _check(path.endswith(".mjs") and isinstance(raw,bytes),"unqualified_star_source_inventory")
            total+=len(raw)
            _check(0<len(raw)<=MAX_SOURCE and total<=3*1024**2,"star_export_source_budget")
            try:out[ref]=raw.decode("utf-8-sig")
            except UnicodeError:raise Unsupported("star_export_utf8_required") from None
        return out

    def declared_side_effect_free(self,importer):
        return self._known(importer).manifest.get("sideEffects") is False

    def receipt(self):
        return dict(schema="studio/locked-browser-packages/v1",packageLockSha256=self._lock_sha,
                    hostExecutedPackageCode=False,installedPackageDependencies=False,compilerNetworkAccess=False,
                    packages=[dict(slot=p.pin.slot,name=p.pin.name,version=p.pin.version,resolved=p.pin.resolved,
                               npmIntegrity=p.pin.integrity,tarballSha256=p.archive_sha,publishedManifestSha256=p.manifest_sha,
                               validationExpandedBytes=p.expanded,compactedRetainedBytes=p.files.retained,
                               declaredLicense=p.manifest.get('license') if isinstance(p.manifest.get('license'),str) else None)
                              for _,p in sorted(self._packages.items())],
                    modules=[dict(slot=m.slot,path=m.path,sha256=m.sha256,basis=m.basis,bytes=len(m.data))
                             for _,m in sorted(self._issued.items())],
                    archiveAccounting=dict(validationExpandedBytesCharged=self._expanded,
                                           compactedRetainedBytes=self._retained),
                    limits=dict(maxPackages=MAX_PACKAGES,maxModules=MAX_MODULES,maxCompressedBytes=MAX_ARCHIVE,
                                maxTotalExpandedBytes=MAX_VALIDATION_EXPANDED,maxArchiveExpandedBytes=MAX_EXPANDED,
                                maxTotalRetainedBytes=MAX_TOTAL,maxModuleBytes=MAX_SOURCE))
