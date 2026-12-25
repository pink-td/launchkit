"""Static LaunchKit copy preflight. Does not import or start the workspace."""
from __future__ import annotations

import argparse
import ast
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys

SCHEMA='launchkit.doctor/static-v1'
MIB=1024*1024
BASE_MIB=324
RENDER_MIB=385
PYTHON=(3,14,2)
# This is the AST/ESM parser runtime, not the Node used to build the frontend.
_NODE_REL='.runtime/studio-tools/node.exe'
_NODE_RELEASE='24.20.0'
_NODE_OFFICIAL='https://nodejs.org/dist/v24.20.0/win-x64/node.exe'
_NODE_SHA256='5c976096e04e5c2c1f091938926234cc9fbebfe9787ddd149351b3b0ecc707b5'
_NODE_MAX=160*1024*1024
_REQ=re.compile(r'([A-Za-z][A-Za-z0-9_.-]{0,50})==([A-Za-z0-9][A-Za-z0-9.+!-]{0,59})\Z')
_REQ_MAX=8192
_META_MAX=4096
_REPARSE=getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400)
_MODULES=('fastapi/__init__.py','uvicorn/__main__.py','PIL/__init__.py','numpy/__init__.py',
          'httpx/__init__.py','moderngl/__init__.py','imageio_ffmpeg/__init__.py','playwright/__init__.py',
          'pydantic/__init__.py','dotenv/__init__.py','playwright/driver/node.exe','playwright/driver/package/cli.js')
_FRONTEND=('frontend/dist/app.js','frontend/dist/app.css')
_DESKTOP_ENTRY={
 'verification-window':('Verify-LaunchKit.cmd','tools/repository_desktop.py','tools/desktop_repository_runner.py'),
 'repository-cli':('tools/run_public_repository.py','tools/local_public_resume.py','tools/isolated_runtime_handoff.py'),
 'private-verified-finish':('tools/private_evidence_finish.py','tools/evidence_check.py'),
}
_HOST_SOURCES=('backend/api.py','backend/github_trial.py','backend/github_snapshot_transfer.py','backend/github_reference.py',
               'backend/diagnosis_context.py','backend/runtime_evidence.py','backend/git_ref_transport.py','tools/preview_contract.py',
               'backend/automatic_recovery.py','backend/fallback_assets.py','backend/editorial_render.py','backend/partial_native_preview.py',
               'frontend/launch.html','frontend/launch-ui.js','frontend/launch.css','tools/owned_source_zip.py','backend/film_direction.py','backend/launch_profile.py',
               'frontend/review.html','frontend/reel-ui.js')
_RECIPE_SOURCE='backend/product_campaign.py'
_RECIPE_LIMIT=250_000
_RECIPE_FILES_LIMIT=180
_SOURCE_PATH=re.compile(r'(?:backend|frontend|tools)/(?:[A-Za-z0-9_-]+/)*[A-Za-z0-9_.-]+\.(?:py|cjs|mjs|js|json|html|css|frag|glsl)\Z')
# Required when the shipped film recipe computes provenance, even for a
# fully static website. These ignored assets do not come with a Git clone.
_RENDER_LOCKS={
 'tools/vendor_local_react/PROVENANCE.json':'398688f20b3e603fc8e02c42a5a391a0a7fdcd650d33aa493d321ef6c4da84d8',
 'tools/vendor_local_react18/PROVENANCE.json':'d4f2212df00144098b874b6ca39dc28c52a71041cc4beb943d5d83f63f404572',
 'tools/vendor_local_react18/react-runtime-dom.mjs':'d5946acd5543cfaf97f06fdd7669d5c2f82be51027b7f68d8ad8982aa933eb97',
 'tools/vendor_local_react18/react-dom.mjs':'563c2e164468b29220ddcbd2908e5373f2e49462acef3dc87916ed834c06e042',
}
_STATIC_ASSETS=('backend/cinema/camera.py','backend/cinema/visible.js','backend/cinema/observe.js',
                'backend/editing/take.frag','backend/editing/space.frag')
_EDGE=(r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
       r'C:\Program Files\Microsoft\Edge\Application\msedge.exe')


class _Unsafe(ValueError):
    pass


def _plain(path):
    st=path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st,'st_file_attributes',0)&_REPARSE:
        raise _Unsafe('reparse')
    return st


def _root(candidate):
    r=Path(os.path.abspath(os.fspath(candidate)))
    if os.name=='nt' and (not re.fullmatch(r'[A-Za-z]:',r.drive) or r.drive.upper()=='D:'):
        raise _Unsafe('volume_not_checked')
    st=_plain(r)
    if not stat.S_ISDIR(st.st_mode) or r.resolve(strict=True)!=r:
        raise _Unsafe('unsafe_root')
    return r


def _scope(root,relative):
    names=relative.split('/')
    if not names or any(not n or n in ('.','..') or any(c in n for c in '\\:/\0') for n in names):
        raise _Unsafe('unsafe_relative')
    p=root
    try:
        st=_plain(p)
        if not stat.S_ISDIR(st.st_mode):raise _Unsafe('unsafe_root')
        for i,part in enumerate(names):
            p=p/part
            st=_plain(p)
            if i+1<len(names) and not stat.S_ISDIR(st.st_mode):raise _Unsafe('non_directory_parent')
        return p,st
    except FileNotFoundError:
        return None,None


def _kind(root,rel,typ):
    _,st=_scope(root,rel)
    return st is not None and (stat.S_ISREG(st.st_mode) and st.st_size>0 if typ=='file' else stat.S_ISDIR(st.st_mode))


def _small(root,rel,n,*,whole=True):
    p,st=_scope(root,rel)
    if st is None or not stat.S_ISREG(st.st_mode):
        raise FileNotFoundError
    if whole and st.st_size>n:raise _Unsafe('text_budget')
    with p.open('rb') as f:
        data=f.read(n+1) if whole else f.read(n)
    if len(data)>n:raise _Unsafe('text_budget')
    return data


def _canon(name):
    return re.sub(r'[-_.]+','-',name).lower()


def _requirements(raw):
    decoded=raw.decode('ascii')
    expected={}
    for line in decoded.splitlines():
        line=line.strip()
        if not line or line.startswith('#'):continue
        m=_REQ.fullmatch(line)
        if not m:raise ValueError('unpinned_requirement')
        k=_canon(m[1])
        if k in expected or len(expected)>=64:raise ValueError('ambiguous_requirement')
        expected[k]=m[2]
    if not expected:raise ValueError('empty_requirements')
    return expected


def _metadata(raw):
    start=raw.replace(b'\r\n',b'\n').split(b'\n\n',1)[0]
    parsed={}
    for row in start.split(b'\n'):
        matched=re.fullmatch(rb'(Name|Version): ([a-zA-Z0-9_.!+-]{1,80})[ \t]*',row)
        if not matched:continue
        k=matched[1].decode('ascii').lower()
        if k in parsed:raise ValueError('ambiguous_metadata')
        parsed[k]=matched[2].decode('ascii')
    return parsed


def _portable_wrapper_version(root):
    """The copy-shipped FFmpeg wrapper can omit wheel metadata; never import it."""
    if not all(_kind(root,'.runtime/imageio_ffmpeg/'+p,'file') for p in (
            '__init__.py','_definitions.py','_io.py','_parsing.py','_utils.py')):
        return None
    script=ast.parse(_small(root,'.runtime/imageio_ffmpeg/_definitions.py',_META_MAX))
    writes=[n for n in ast.walk(script) if isinstance(n,ast.Name) and n.id=='__version__' and isinstance(n.ctx,ast.Store)]
    if len(writes)!=1:return None
    found=[x.value.value for x in script.body if isinstance(x,ast.Assign) and x.targets==[writes[0]] and
           isinstance(x.value,ast.Constant) and isinstance(x.value.value,str)]
    return found[0] if len(found)==1 else None


def _dependencies(root,pins):
    blocked=[]; wrapper_versions={}
    for pkg,want in sorted(pins.items()):
        dist=f".runtime/{pkg.replace('-','_')}-{want}.dist-info/METADATA"
        try:
            meta=_metadata(_small(root,dist,_META_MAX,whole=False))
            if _canon(meta.get('name',''))!=pkg or meta.get('version')!=want:
                blocked.append(dict(package=pkg,status='version-or-metadata-mismatch'))
        except FileNotFoundError:
            try:
                packaged=_portable_wrapper_version(root) if pkg=='imageio-ffmpeg' else None
            except (ValueError,OSError,SyntaxError):
                packaged=None
            if packaged==want:
                wrapper_versions[pkg]='accepted-copy-vendored-literal-version-not-imported'
            else:
                blocked.append(dict(package=pkg,status='expected-pinned-metadata-missing'))
        except (OSError,ValueError):
            blocked.append(dict(package=pkg,status='metadata-unreadable'))
    return blocked,wrapper_versions


def _exe(root,rel):
    p,st=_scope(root,rel)
    if st is None or not stat.S_ISREG(st.st_mode) or st.st_size<64:return False
    # Read only the binary header; this does not attest identity or execute it.
    with p.open('rb') as f:return f.read(2)==b'MZ'


def _portable_node(root):
    p,st=_scope(root,_NODE_REL)
    if st is None:return 'missing'
    if not stat.S_ISREG(st.st_mode) or not 64<=st.st_size<=_NODE_MAX:return 'invalid'
    identity=lambda q:(q.st_dev,q.st_ino,q.st_size,q.st_mtime_ns)
    stamp=lambda q:(*identity(q),q.st_ctime_ns)
    h=sha256()
    fd=os.open(p,os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0))
    with os.fdopen(fd,'rb') as f:
        opened=os.fstat(f.fileno())
        # On Windows, lstat and CRT fstat may describe ctime differently.
        # Compare file identity across APIs and the complete stamps within each.
        if identity(opened)!=identity(st):return 'changed'
        first=f.read(2)
        if first!=b'MZ':return 'invalid'
        h.update(first);size=2
        while buf:=f.read(min(1024*1024,st.st_size+1-size)):
            size+=len(buf)
            if size>st.st_size:return 'changed'
            h.update(buf)
        if stamp(os.fstat(f.fileno()))!=stamp(opened):return 'changed'
    current,again=_scope(root,_NODE_REL)
    if current!=p or again is None or size!=st.st_size or stamp(again)!=stamp(st):return 'changed'
    return 'present-pinned' if h.hexdigest()==_NODE_SHA256 else 'wrong-digest'


def _ffmpeg(root):
    rel='.runtime/imageio_ffmpeg/binaries'
    p,st=_scope(root,rel)
    if st is None or not stat.S_ISDIR(st.st_mode):return False
    exe=[]
    with os.scandir(p) as entries:
        for i,entry in enumerate(entries):
            if i>=40:raise _Unsafe('tool_directory_budget')
            if entry.name.lower().endswith('.exe'):
                if not re.fullmatch(r'[A-Za-z0-9_.-]{5,120}',entry.name):raise _Unsafe('unsafe_tool_name')
                exe.append(entry.name)
    return len(exe)==1 and _exe(root,rel+'/'+exe[0])


def _render_assets(root):
    unavailable=[]; changed=[]
    for name,digest in _RENDER_LOCKS.items():
        try:
            raw=_small(root,name,1024*1024)
        except (OSError,ValueError):
            unavailable.append(name)
        else:
            if sha256(raw).hexdigest()!=digest:changed.append(name)
    return unavailable,changed


def _recipe_sources(root):
    """Read the production signature inventory without importing the service."""
    parsed=ast.parse(_small(root,_RECIPE_SOURCE,_RECIPE_LIMIT))
    signers=[x for x in parsed.body if isinstance(x,ast.FunctionDef) and x.name=='signature']
    if len(signers)!=1:raise ValueError('recipe-signature-unavailable')
    assignments=[x.value for x in signers[0].body if isinstance(x,ast.Assign) and len(x.targets)==1
                 and isinstance(x.targets[0],ast.Name) and x.targets[0].id=='files']
    if len(assignments)!=1 or not isinstance(assignments[0],ast.Tuple):
        raise ValueError('recipe-inventory-must-be-literal')
    entries=assignments[0].elts
    if not 1<=len(entries)<=_RECIPE_FILES_LIMIT or any(
            not isinstance(x,ast.Constant) or not isinstance(x.value,str) for x in entries):
        raise ValueError('recipe-inventory-size-or-shape')
    names=[x.value for x in entries]
    if len(set(names))!=len(names) or not all(len(p)<=180 and _SOURCE_PATH.fullmatch(p) and
            all(q not in ('.','..') for q in p.split('/')) for p in names):
        raise ValueError('recipe-inventory-invalid-paths')
    return sorted(set(names).union(_HOST_SOURCES,(_RECIPE_SOURCE,)))


def _edge():
    if os.name!='nt':return None
    for fixed in _EDGE:
        p=Path(fixed)
        try:
            st=_plain(p)
            if stat.S_ISREG(st.st_mode) and st.st_size>=64 and p.resolve(strict=True)==p:
                return True
        except (OSError,ValueError):
            pass
    return None


def inspect(root):
    """Return JSON-safe static facts with no personal paths or config values."""
    checks=[]
    def finding(i,status,step,**details):
        checks.append(dict(id=i,status=status,nextStep=step,**details))
    def path_check(i,test,next_step):
        try:
            good=test()
            finding(i,'ok' if good else 'missing',next_step if not good else '')
        except (OSError,ValueError):
            finding(i,'missing',next_step,reason='unsafe-or-unreadable')
    result=dict(schema=SCHEMA,status='missing',checks=checks,
                disk=dict(freeMiB=None,baseRequiredMiB=BASE_MIB,renderRequiredMiB=RENDER_MIB,
                          deliveryNeedsOutputSize=True),
                runtimeVerified=False,serviceStarted=False,binariesExecuted=False,networkUsed=False)
    try:
        root=_root(root)
    except (OSError,ValueError,TypeError):
        finding('workspace','missing','Select an existing plain checkout on a supported local volume.')
        return result
    finding('workspace','ok','')
    current=tuple(sys.version_info[:3])
    finding('python','ok' if current==PYTHON else 'missing',
            '' if current==PYTHON else 'Use the documented Python version to run this copy.',
            found='.'.join(map(str,current)),expected='.'.join(map(str,PYTHON)))
    path_check('portable-runtime',lambda:_kind(root,'.runtime','dir'),
               'Restore the approved copy-local Python runtime under .runtime. This check never installs it.')
    try:
        expected=_requirements(_small(root,'requirements-local.txt',_REQ_MAX))
        missing,wrapper_versions=_dependencies(root,expected)
        finding('python-dependencies','missing' if missing else 'ok',
                'Restore the exact pinned distributions in .runtime (see requirements-local.txt).' if missing else '',
                expectedCount=len(expected),missing=missing,bundledVersionFacts=wrapper_versions)
    except (OSError,ValueError):
        finding('python-dependencies','missing','Restore the checked-in pinned requirements list and copy-local runtime.',
                reason='requirements-missing-unsafe-or-unpinned')
    try:
        missing=[p for p in _MODULES if not _kind(root,'.runtime/'+p,'file')]
        finding('runtime-entry-files','missing' if missing else 'ok',
                'Restore the approved .runtime package files and bundled Playwright driver.' if missing else '',
                missing=missing)
    except (OSError,ValueError):
        finding('runtime-entry-files','missing','Restore an unlinked copy-local runtime.',
                reason='unsafe-or-unreadable')
    try:
        missing=[p for p in _FRONTEND+_STATIC_ASSETS if not _kind(root,p,'file')]
        finding('frontend-and-core-assets','missing' if missing else 'ok',
                'Restore the generated frontend and the required project source assets.' if missing else '',missing=missing)
    except (OSError,ValueError):
        finding('frontend-and-core-assets','missing','Restore the unlinked frontend and project source assets.',
                reason='unsafe-or-unreadable')
    try:
        recipe=_recipe_sources(root)
        # The published source and the separately supplied, hash-checked render
        # assets are different prerequisites. Report each missing item once.
        sources=[p for p in recipe if p not in _RENDER_LOCKS]
        missing=[p for p in sources if not _kind(root,p,'file')]
        finding('capture-and-render-source-files','missing' if missing else 'ok',
                'Restore the matching checkout source files before launching the workspace.' if missing else '',
                requiredCount=len(sources),missing=missing,bundledRenderPaths=len(recipe)-len(sources),
                check='static-listed-source-paths-only')
    except (OSError,ValueError,SyntaxError):
        finding('capture-and-render-source-files','missing','Restore the matching product campaign source and its safe static inventory.',
                reason='source-inventory-unavailable-or-unsafe',check='static-listed-source-paths-only')
    entry_parts={}
    for name,paths in _DESKTOP_ENTRY.items():
        missing=[]
        for p in paths:
            try:ok=_kind(root,p,'file')
            except (OSError,ValueError):ok=False
            if not ok:missing.append(p)
        entry_parts[name]={'status':'missing' if missing else 'present','missing':missing}
    need_entry=any(x['missing'] for x in entry_parts.values())
    finding('desktop-and-continuation-source-files','missing' if need_entry else 'ok',
            'Restore the matching desktop and continuation source files; the window, CLI and private finish share the same checkout.' if need_entry else '',
            parts=entry_parts,check='static-source-entries-only',tclTkRuntimeVerified=False)
    absent,changed=_render_assets(root)
    restore_help=('At least one existing browser asset does not match its lock. Preserve it and use a clean checkout.'
                  if changed else 'Restore the missing pinned React profiles with tools.restore_local_browser_runtime. '
                  'See README for the offline React 19 and explicit official npm React 18 commands.' if absent else '')
    finding('film-recipe-locked-assets','missing' if absent or changed else 'ok',restore_help,
            missing=absent,checksumMismatch=changed)
    path_check('ffmpeg',lambda:_ffmpeg(root),
               'Provide exactly one approved Windows FFmpeg executable in .runtime/imageio_ffmpeg/binaries/.')
    path_check('ffprobe',lambda:_exe(root,'node_modules/@remotion/compositor-win32-x64-msvc/ffprobe.exe'),
               'Restore the fixed Remotion compositor ffprobe.exe under the copy-local node_modules/.')
    finding('edge','ok' if _edge() else 'unknown',
            'If needed, verify Edge locally; custom and user-profile installations were not inspected.',
            probe='fixed-machine-file-presence-only',runtimeVerified=False)
    try:
        free=shutil.disk_usage(root).free
        result['disk']['freeMiB']=free//MIB
        if free<BASE_MIB*MIB:
            finding('workspace-space','missing','Free space on this workspace volume to at least the 324 MiB base floor.')
        elif free<RENDER_MIB*MIB:
            finding('workspace-space','missing','Free space on this volume to at least the 385 MiB render floor.')
        else:
            finding('workspace-space','ok','Actual rendering and delivery still depend on output size.')
    except (OSError,ValueError):
        finding('workspace-space','unknown','Check available space on the selected workspace volume manually.')
    try:
        present=_kind(root,'workbench','dir')
        finding('workbench','ok' if present else 'optional',
                '' if present else 'This path may be created by normal startup later; doctor never creates it.')
    except (OSError,ValueError):
        finding('workbench','missing','Use an unlinked workbench directory within this checkout.')
    try:node_state=_portable_node(root)
    except (OSError,ValueError):node_state='unsafe-or-unreadable'
    node_status='ok' if node_state=='present-pinned' else 'optional' if node_state=='missing' else 'missing'
    node_step={'present-pinned':'Verified the fixed copy-local parser bytes; did not execute Node.',
               'missing':'For browser module projects, place official Windows x64 Node 24.20.0 at .runtime/studio-tools/node.exe.'}.get(
                    node_state,'The copy-local parser file is unsafe, changed or does not match the official 24.20.0 bytes. See README; preserve other Node installations.')
    finding('node-feature-tooling',node_status,node_step,copyLocalPresence=node_state not in ('missing','unsafe-or-unreadable'),
            copyLocalReadiness=node_state,hostInstallationChecked=False,expectedVersion=_NODE_RELEASE,
            expectedPath=_NODE_REL,officialSource=_NODE_OFFICIAL,expectedSHA256=_NODE_SHA256)
    if not any(c['status']=='missing' for c in checks):
        result['status']='incomplete' if any(c['status']=='unknown' for c in checks) else 'ready-static'
    return result


def main(argv=None):
    parser=argparse.ArgumentParser(description='Read-only LaunchKit static preflight.')
    parser.add_argument('--json',action='store_true',help='emit a compact JSON report')
    args=parser.parse_args(argv)
    # The unresolved lexical path matters: do not pre-resolve a symlinked launcher.
    root=Path(os.path.abspath(__file__)).parent.parent
    report=inspect(root)
    if args.json:
        print(json.dumps(report,ensure_ascii=True,separators=(',',':')))
    else:
        print('LaunchKit doctor:',report['status'],'(static; no service or tools started)')
        for row in report['checks']:
            print(f"{row['status']:8} {row['id']}: {row['nextStep']}")
        if report['disk']['freeMiB'] is not None:
            print('Workspace free:',report['disk']['freeMiB'],'MiB; base 324 MiB; rendering 385 MiB; delivery size not estimated.')
    return 0 if report['status']=='ready-static' else 2


if __name__=='__main__':
    raise SystemExit(main())
