"""Read exact official production files for a repository-locked React 19 client.

This is not a package installer, a repo build, or a general CommonJS fallback.
Only the project's lock's three official matching runtime packages are read;
the admitted browser-only glue and repository modules execute in Chromium.
"""
from __future__ import annotations

import gzip
import hashlib
import io
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import time

from tools.browser_vendor import _matches
from tools.browser_vendor_link import BrowserLink,LinkRejected

ROOT=Path(__file__).resolve().parents[1]
PARSER=ROOT/'tools/react_npm_runtime_ast.cjs'
PARSER_SHA='19728ea0c44e68c881b19093caa307172e84f9cdee06ad7d85ed8532b083a3ef'
LIMIT=620000
STABLE_REACT=re.compile(r"19\.(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]{0,3})")
STABLE_SCHEDULER=re.compile(r"0\.(?:0|[1-9][0-9]{0,2})\.(?:0|[1-9][0-9]{0,3})")
MODULES={
    'react':('react','cjs/react.production.js',()),
    'react-dom':('react-dom','cjs/react-dom.production.js',('react',)),
    'react-dom/client':('react-dom','cjs/react-dom-client.production.js',('scheduler','react','react-dom')),
    'scheduler':('scheduler','cjs/scheduler.production.js',()),
    'react/jsx-runtime':('react','cjs/react-jsx-runtime.production.js',()),
}
REQUIRED={
    'react':frozenset(('createElement','useState','Fragment','version')),
    'react-dom':frozenset(('createPortal','flushSync','version')),
    'react-dom/client':frozenset(('createRoot','hydrateRoot','version')),
    'scheduler':frozenset(('unstable_scheduleCallback','unstable_cancelCallback')),
    'react/jsx-runtime':frozenset(('jsx','jsxs','Fragment')),
}
WRAPPERS={'react':('react.mjs','R'),'react-dom':('react-dom.mjs','D'),
          'react-dom/client':('react-dom-client.mjs','C'),'react/jsx-runtime':('jsx-runtime.mjs','J')}
INACTIVE_SLOTS=('node_modules/react/node_modules/scheduler','node_modules/react-dom/node_modules/react',
                'node_modules/react-dom/node_modules/scheduler')
NAME=re.compile(r'[A-Za-z_$][A-Za-z0-9_$]{0,100}')
RESERVED=frozenset('await break case catch class const continue debugger default delete do else enum export extends false finally for function if implements import in instanceof interface let new null package private protected public return static super switch this throw true try typeof var void while with yield arguments eval'.split())


class Refused(ValueError):
    pass


def need(v,reason):
    if not v:raise Refused(reason)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def version_profile(packages,deps):
    """Return only the bounded npm version family, not an authorization to fetch."""
    if not isinstance(packages,dict) or not isinstance(deps,dict):return None
    entries={}
    for name in ('react','react-dom','scheduler'):
        row=packages.get('node_modules/'+name)
        if (not isinstance(row,dict) or any(row.get(k) for k in ('link','dev','optional','hasInstallScript','inBundle')) or
                not isinstance(row.get('version'),str)):return None
        entries[name]=row['version']
    if (not STABLE_REACT.fullmatch(entries['react']) or entries['react']!=entries['react-dom'] or
            not STABLE_SCHEDULER.fullmatch(entries['scheduler']) or any(x in packages for x in INACTIVE_SLOTS)):
        return None
    if not all(isinstance(deps.get(n),str) and _matches(deps[n],entries[n]) for n in ('react','react-dom')):
        return None
    edge=packages['node_modules/react-dom'].get('dependencies')
    if not isinstance(edge,dict) or set(edge)!={'scheduler'} or not isinstance(edge['scheduler'],str) or not _matches(edge['scheduler'],entries['scheduler']):
        return None
    return entries


def selected_members(raw,pkg,names):
    """Inspect a few exact regular members after the ordinary graph validated the tar."""
    need(isinstance(raw,bytes) and type(pkg.expanded) is int and 0<pkg.expanded<=32*1024**2,
         'react_official_tarball_shape_invalid')
    with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
        data=f.read(pkg.expanded+1)
    need(len(data)==pkg.expanded,'react_official_tarball_size_changed')
    expected={'package/'+x:x for x in (*names,'LICENSE')}
    kept={}
    with tarfile.open(fileobj=io.BytesIO(data),mode='r:',errorlevel=2) as archive:
        for item in archive:
            if item.name not in expected:continue
            name=expected[item.name]
            want=3200 if name=='LICENSE' else LIMIT
            need(name not in kept and item.isfile() and 0<item.size<=want and
                 0<=item.offset_data<=item.offset_data+item.size<=len(data),'react_official_runtime_member_refused')
            kept[name]=data[item.offset_data:item.offset_data+item.size]
    need(set(kept)==set(expected.values()),'react_official_runtime_member_missing')
    return kept


def static_shape(source,*,deadline):
    from tools.offline_react import _ast_tool
    node_info=_ast_tool()
    need(node_info,'react_runtime_trusted_parser_unavailable')
    remaining=deadline-time.monotonic()
    need(remaining>0,'react_runtime_transform_deadline')
    try:
        info=PARSER.lstat()
        need(PARSER.resolve(strict=True)==PARSER and stat.S_ISREG(info.st_mode) and
             not getattr(info,'st_file_attributes',0)&0x400 and digest(PARSER.read_bytes())==PARSER_SHA,
             'react_runtime_parser_hash_mismatch')
        env={k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT')}
        for k in ('TEMP','TMP','TMPDIR'):env[k]=str(ROOT/'workbench'/'tmp')
        rr=subprocess.run([str(node_info[0]),str(PARSER)],input=source,cwd=PARSER.parent,env=env,timeout=min(7.,remaining),
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,shell=False,
                          creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except (OSError,subprocess.TimeoutExpired):
        raise Refused('react_runtime_trusted_parser_unavailable') from None
    need(rr.returncode==0 and not rr.stderr and 0<len(rr.stdout)<10000,'react_official_source_layout_not_admitted')
    row=json.loads(rr.stdout)
    need(isinstance(row,dict) and set(row)=={'requires','exports'} and
         all(isinstance(row[k],list) and all(isinstance(x,str) for x in row[k]) for k in row),
         'react_official_static_shape_invalid')
    return row


def _package_production_versions(link,versions,lock,*,load_one=None):
    src={};notices={};records=[]
    for name in ('react','react-dom','scheduler'):
        pin=link.graph._pin('node_modules/'+name,name)
        need(pin.version==versions[name] and (name=='scheduler' or link.graph.plan(name)==pin),'react_runtime_official_pin_mismatch')
        raw,pkg=(load_one or link._react_production_archive)(pin)
        md=pkg.manifest
        need(md.get('name')==name and md.get('version')==pin.version and md.get('license')=='MIT' and
             md.get('type','commonjs')=='commonjs','react_runtime_official_manifest_mismatch')
        if name=='react-dom':
            edge=md.get('dependencies');peer=md.get('peerDependencies')
            need(isinstance(edge,dict) and edge==lock['packages'][pin.slot]['dependencies'] and
                 isinstance(peer,dict) and set(peer)=={'react'} and isinstance(peer['react'],str) and
                 _matches(peer['react'],versions['react']),'react_runtime_official_manifest_mismatch')
        else:
            need(not md.get('dependencies') and not md.get('peerDependencies'),'react_runtime_official_manifest_mismatch')
        names=[path for owner,path,_ in MODULES.values() if owner==name]
        body=selected_members(raw,pkg,names)
        license=body.pop('LICENSE')
        need(len(license)>=500 and license.isascii() and b'Permission is hereby granted' in license and b'MIT License' in license,
             'react_runtime_official_license_unverified')
        notices[name]=license
        src[name]=body
        records.append(dict(name=name,version=pin.version,officialTarball=pin.url,integrity=pin.integrity,
                            archiveSha256=pkg.archive_sha,licenseSha256=digest(license),publishedManifestSha256=pkg.manifest_sha))
    return src,notices,records


def wrap_sources(src,notices,records,*,shape,minify,deadline):
    facts={};parts=[]
    for n in ('react','react-dom','scheduler'):
        text=notices[n].decode('ascii').replace('*/','* /')
        parts.append('/*! '+n+'\n'+text+' */\n')
    parts.append('const modules=Object.create(null),loaded=Object.create(null);\n')
    edges={}
    for name,(pkg,path,needed) in MODULES.items():
        data=src[pkg][path]
        need(isinstance(data,bytes) and 0<len(data)<=LIMIT and data.isascii(),'react_runtime_official_source_budget')
        evidence=shape(data,deadline=deadline);names=evidence['exports']
        need(tuple(evidence['requires'])==needed and len(set(names))==len(names) and REQUIRED[name]<=set(names) and
             all(NAME.fullmatch(x) and x not in RESERVED for x in names),'react_runtime_official_dependencies_or_exports_changed')
        facts[name]=dict(path=path,package=pkg,sourceSha256=digest(data),exports=names,requires=list(needed))
        edges[name]=list(needed)
        parts.append('modules['+json.dumps(name)+']=function(module,exports,require,process){\n'+data.decode('ascii')+'\n};\n')
    parts.append('const edges='+json.dumps(edges,separators=(',',':'))+';\n')
    parts.append("""function take(name){
  if(loaded[name])return loaded[name].exports;
  if(!Object.hasOwn(edges,name))throw Error('Unavailable local React module');
  const cell={exports:{}};loaded[name]=cell;
  modules[name](cell,cell.exports,next=>{
    if(!edges[name].includes(next))throw Error('Unavailable local React import');
    return take(next);
  },undefined);
  return cell.exports;
}
const R=take('react'),D=take('react-dom'),C=take('react-dom/client'),J=take('react/jsx-runtime');
export {R,D,C,J};
""")
    flattened=''.join(parts).encode('ascii')
    need(0<len(flattened)<=680000,'react_runtime_official_source_budget')
    content=minify(flattened)
    need(isinstance(content,bytes) and 0<len(content)<=1_050_000 and b'Permission is hereby granted' in content,
         'react_runtime_official_wrapper_not_verified')
    assets={'react-runtime.mjs':content}
    for name,(path,sym) in WRAPPERS.items():
        names=','.join(facts[name]['exports'])
        assets[path]=(f'import {{{sym}}} from "./react-runtime.mjs";\nexport const {{{names}}}={sym};\nexport default {sym};\n').encode('ascii')
    receipt=dict(schema='launchkit/official-react19-browser-runtime/v1',officialPackages=records,modules=facts,
                 fixedProductionFiles=True,authorInstallScriptsExecuted=False,ranDependenciesOnHost=False,
                 sharedReactRuntimeSha256=digest(content),knownAstSha256=PARSER_SHA,
                 licenseDigests={n:digest(text) for n,text in notices.items()})
    return assets,receipt


def build(lock,project,versions,*,binary,deadline,allow_registry,transform):
    need(version_profile(lock.get('packages'),project.get('dependencies'))==versions,'react_runtime_profile_disagrees_with_lock')
    try:
        link=BrowserLink(lock,project,allow_registry=allow_registry)
        src,notices,records=_package_production_versions(link,versions,lock)
        return wrap_sources(src,notices,records,shape=static_shape,deadline=deadline,
                            minify=lambda all_data:transform(binary,all_data,'.js',deadline,True))
    except Refused:raise
    except (LinkRejected,OSError,ValueError,ImportError,KeyError,RuntimeError,TypeError,tarfile.TarError) as exc:
        code=str(exc)
        raise Refused(code if re.fullmatch(r'[a-z][a-z0-9_]{2,81}',code) else 'react_runtime_official_package_unavailable') from None
