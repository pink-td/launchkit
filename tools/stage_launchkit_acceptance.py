"""Stage a local, inert copy of one reviewed object; never launch or delete it."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import stat
import subprocess
import tarfile

WORKSPACE = Path(__file__).resolve().parents[1]
PORT = 44329
MARKER = '.launchkit-acceptance.json'
MIB = 1024**2
MIN_FREE = 320*MIB
EXTRA = 64*MIB
PIN = re.compile(r'[a-f0-9]{40}')
DEPENDENCIES = ('.runtime','node_modules')
_RENDER_DOCTOR = 'tools/launchkit_doctor.py'
_RENDER_PATHS = frozenset({
    'tools/vendor_local_react/PROVENANCE.json',
    'tools/vendor_local_react18/PROVENANCE.json',
    'tools/vendor_local_react18/react-runtime-dom.mjs',
    'tools/vendor_local_react18/react-dom.mjs',
})
_REACT_RECIPE = 'tools/offline_react.py'
_REACT_FILES = frozenset({'PROVENANCE.json','LICENSE.txt','jsx-runtime.mjs','react-dom-client.mjs',
                          'react-runtime.mjs','react.mjs'})
_REACT_EXTENSION = frozenset({'react-runtime-dom.mjs','react-dom.mjs'})
_LOCK_LIMIT = 4*MIB
_TAILWIND_RECIPE='tools/offline_tailwind.py'
_TAILWIND_ON_DISK='tools/vendor_tailwind/tailwindcss-v3.4.19-windows-x64.exe'
_TAILWIND_LIMIT=56*MIB
_RESERVED = re.compile(r'(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:\..*)?',re.I)
_BAD_NAMES = {'.git','.ssh','.aws','.npmrc','.netrc','.pypirc','credentials.json',
              'direct_url.json','debug.log','secrets.json','token.json','pip.conf','pip.ini',
              'launchkit-acceptance.json',MARKER}
_CACHE = {'__pycache__','.cache','.npm','.pytest_cache','_cacache','logs','.logs','.mypy_cache','.ruff_cache'}
_BLOCKED_SUFFIXES = {'.env','.log','.pem','.pfx','.key','.p12','.pyc','.pyo'}


def _regular(path, *, directory=False):
    st=path.lstat()
    mode=stat.S_ISDIR if directory else stat.S_ISREG
    if not mode(st.st_mode) or getattr(st,'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0):
        raise ValueError('Not a plain local filesystem entry')
    return st


def _part(value):
    if (not value or value in ('.','..') or value[-1] in '. ' or _RESERVED.fullmatch(value)
            or any(ord(c)<32 or c in '<>:"|?*\\' for c in value)):
        raise ValueError('Unsafe archive or dependency name')
    return value


def _private(name):
    low=name.casefold()
    return (low in _BAD_NAMES or low in _CACHE or low=='.env' or low.startswith('.env.')
            or PurePosixPath(low).suffix in _BLOCKED_SUFFIXES
            or bool(re.fullmatch(r'(?:id_rsa|id_ed25519|access[-_]?token)(?:\..*)?',low)))


def _parts(name):
    pieces=tuple(_part(x) for x in name.split('/'))
    if any(_private(x) for x in pieces) or pieces[0].casefold() in ('workbench',*DEPENDENCIES):
        raise ValueError('Reviewed archive includes data or private material')
    return pieces


def _git(root,*args):
    # No alternate repositories, credentials, replacement objects or lazy network fetches.
    env={k:v for k,v in os.environ.items() if not k.upper().startswith('GIT_')}
    env.update(GIT_NO_REPLACE_OBJECTS='1',GIT_NO_LAZY_FETCH='1',GIT_TERMINAL_PROMPT='0',
               GIT_CONFIG_NOSYSTEM='1',GIT_CONFIG_GLOBAL=os.devnull)
    return ['git','--no-optional-locks','-C',str(root),*args],env


def _read_git(root,*args):
    argv,env=_git(root,*args)
    return subprocess.run(argv,env=env,check=True,timeout=35,stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL,stdin=subprocess.DEVNULL).stdout


def _tracked(root,commit):
    if _read_git(root,'cat-file','-t',commit).strip()!=b'commit':
        raise ValueError('The supplied full object must itself be a local commit')
    inventory={}
    spelling={}
    for entry in _read_git(root,'ls-tree','-rlz','--full-tree',commit).split(b'\0'):
        if not entry:
            continue
        info,name=entry.split(b'\t',1)
        mode,kind,oid,size=info.split()
        if mode not in (b'100644',b'100755') or kind!=b'blob' or not size.isdigit():
            raise ValueError('Archived links, submodules and other special entries are refused')
        parts=_parts(name.decode('utf-8'))
        for i in range(1,len(parts)+1):
            prefix=parts[:i]
            folded=tuple(x.casefold() for x in prefix)
            if spelling.setdefault(folded,prefix)!=prefix:
                raise ValueError('Case-insensitive archive path collision')
        if parts in inventory:
            raise ValueError('Duplicate archive path')
        inventory[parts]=int(size)
    if not inventory:
        raise ValueError('Reviewed object has no files')
    return inventory


def _recipe(root,commit,tracked,path):
    if not 0 < tracked.get(tuple(path.split('/')),0) <= 512*1024:
        raise ValueError('Reviewed asset lock recipe is missing: '+path)
    try:
        return ast.parse(_read_git(root,'show',commit+':'+path),filename=path)
    except (SyntaxError,ValueError,TypeError,RecursionError):
        raise ValueError('Reviewed asset lock recipe is not valid Python: '+path) from None


def _literal_lock(tree,variable,names):
    try:
        assignments=[statement.value for statement in tree.body if isinstance(statement,ast.Assign)
                     and any(isinstance(t,ast.Name) and t.id==variable for t in statement.targets)]
        value=assignments[0] if len(assignments)==1 else None
        if not isinstance(value,ast.Dict) or len(value.keys)!=len(names):
            raise ValueError()
        locks=ast.literal_eval(value)
        if not isinstance(locks,dict) or set(locks)!=names or not all(
                isinstance(x,str) and re.fullmatch(r'[0-9a-f]{64}',x) for x in locks.values()):
            raise ValueError()
        return locks
    except (ValueError,TypeError,SyntaxError,RecursionError):
        raise ValueError('Reviewed asset lock is not the exact approved literal: '+variable) from None


def _read_approved_asset(root,rel,digest,limit,*,optional=False):
    path=root.joinpath(*rel)
    for parent in reversed(path.parents):
        if parent.is_relative_to(root) and parent!=root:
            try:_regular(parent,directory=True)
            except FileNotFoundError:
                if optional:return None
                raise
    try:st=_regular(path)
    except FileNotFoundError:
        if optional:return None
        raise
    if st.st_nlink!=1 or not 0 < st.st_size <= limit:
        raise ValueError()
    with path.open('rb') as file:
        opened=os.fstat(file.fileno())
        if (opened.st_ino,opened.st_dev,opened.st_size)!=(st.st_ino,st.st_dev,st.st_size):
            raise ValueError()
        contents=file.read(limit+1)
    if len(contents)!=st.st_size or hashlib.sha256(contents).hexdigest()!=digest:
        raise ValueError()
    return contents


def _optional_css_compiler(root,commit,tracked):
    if tuple(_TAILWIND_RECIPE.split('/')) not in tracked:
        return []
    rel=_parts(_TAILWIND_ON_DISK)
    if any(tuple(x.casefold() for x in k)==tuple(x.casefold() for x in rel) for k in tracked):
        raise ValueError('CSS compiler must not be committed as part of the project')
    recipe=_recipe(root,commit,tracked,_TAILWIND_RECIPE)
    def constant(name):
        rows=[statement.value for statement in recipe.body if isinstance(statement,ast.Assign) and
              any(isinstance(t,ast.Name) and t.id==name for t in statement.targets)]
        return rows[0].value if len(rows)==1 and isinstance(rows[0],ast.Constant) else None
    digest=constant('EXE_SHA')
    if constant('VERSION')!='3.4.19' or not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest):
        raise ValueError('Reviewed CSS compiler lock is invalid')
    try:contents=_read_approved_asset(root,rel,digest,_TAILWIND_LIMIT,optional=True)
    except (ValueError,OSError):
        raise ValueError('Local CSS compiler present but does not match the exact reviewed release') from None
    return [(rel,contents)] if contents is not None else []


def _locked_render_files(root,commit,tracked):
    doctor=_recipe(root,commit,tracked,_RENDER_DOCTOR)
    launch_locks=_literal_lock(doctor,'_RENDER_LOCKS',_RENDER_PATHS)
    react=_recipe(root,commit,tracked,_REACT_RECIPE)
    locks={}
    for subdir,variable,names in (
            ('vendor_local_react','INSTALLED_LOCK',_REACT_FILES),
            ('vendor_local_react18','REACT18_LOCK',_REACT_FILES),
            ('vendor_local_react18','REACT18_DOM_EXTENSION',_REACT_EXTENSION)):
        locks.update({'tools/'+subdir+'/'+name:digest
                      for name,digest in _literal_lock(react,variable,names).items()})
    if any(locks.get(name)!=digest for name,digest in launch_locks.items()):
        raise ValueError('Reviewed rendering and React asset locks disagree')
    results=[]
    for name,digest in sorted(locks.items()):
        rel=_parts(name)
        try:contents=_read_approved_asset(root,rel,digest,_LOCK_LIMIT)
        except (ValueError,OSError):
            raise ValueError('Required locked renderer asset absent or invalid: '+name) from None
        results.append((rel,contents))
    return results


def _copy_render(dest,assets):
    for rel,contents in assets:
        target=dest.joinpath(*rel)
        target.parent.mkdir(parents=True,exist_ok=True)
        if target.exists():
            if _regular(target).st_size!=len(contents) or target.read_bytes()!=contents:
                raise ValueError('Reviewed archive disagrees with required locked renderer asset')
            continue
        with target.open('xb') as stream:
            stream.write(contents)


def _dependencies(root,groups):
    dirs=[]
    files=[]
    def visit(source,relative):
        _regular(source,directory=True)
        dirs.append(relative)
        seen=set()
        for q in source.iterdir():
            label=_part(q.name)
            if label.casefold() in seen:
                raise ValueError('Case-insensitive dependency path collision')
            seen.add(label.casefold())
            st=q.lstat()
            if (stat.S_ISLNK(st.st_mode)
                or getattr(st,'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0)):
                raise ValueError('Dependency reparse points are not allowed')
            if _private(label):
                continue
            if stat.S_ISDIR(st.st_mode):
                visit(q,relative+(label,))
            else:
                _regular(q)
                if st.st_nlink!=1:
                    raise ValueError('Dependency hardlinks are not allowed')
                files.append((relative+(label,),st.st_size,st.st_dev,st.st_ino,st.st_mtime_ns))
    for name in groups:
        visit(root/name,(name,))
    return dirs,files


def _check_space(root,size):
    if shutil.disk_usage(root).free < size+MIN_FREE+EXTRA:
        raise ValueError('Not enough local disk space while preserving the 320 MiB system reserve')


def _unpack(root,commit,dest,tracked):
    argv,env=_git(root,'archive','--format=tar',commit)
    proc=subprocess.Popen(argv,env=env,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                          stdin=subprocess.DEVNULL)
    seen=set()
    prefixes={parts[:i] for parts in tracked for i in range(1,len(parts))}
    try:
        with tarfile.open(fileobj=proc.stdout,mode='r|') as archive:
            for item in archive:
                rel=_parts(item.name.rstrip('/'))
                target=dest.joinpath(*rel)
                if item.isdir() and rel in prefixes:
                    target.mkdir(parents=True,exist_ok=True)
                    continue
                if not item.isreg() or rel not in tracked or rel in seen or item.size!=tracked[rel]:
                    raise ValueError('Archive member does not match the reviewed Git tree')
                seen.add(rel)
                target.parent.mkdir(parents=True,exist_ok=True)
                with archive.extractfile(item) as inp,target.open('xb') as out:
                    shutil.copyfileobj(inp,out,1024**2)
                if target.stat().st_size!=item.size:
                    raise ValueError('Incomplete reviewed archive file')
        # Read to EOF so git cannot block on trailing tar padding.
        while proc.stdout.read(65536):
            pass
        if proc.wait(timeout=30) or seen!=set(tracked):
            raise ValueError('Reviewed Git archive was incomplete')
    finally:
        if proc.poll() is None:
            proc.kill()
            proc.wait()
        proc.stdout.close()


def _copy_dependency(root,dest,entry):
    rel,size,dev,ino,mtime=entry
    src=root.joinpath(*rel)
    for parent in (src,*src.parents):
        if parent==root:
            break
        _regular(parent,directory=parent!=src)
    with src.open('rb') as incoming:
        st=os.fstat(incoming.fileno())
        stamp=lambda x:(x.st_size,x.st_dev,x.st_ino,x.st_mtime_ns,x.st_nlink)
        expected=(size,dev,ino,mtime,1)
        if stamp(st)!=expected:
            raise ValueError('Installed dependency changed before copying')
        with dest.joinpath(*rel).open('xb') as out:
            remaining=size
            while remaining:
                data=incoming.read(min(remaining,1024**2))
                if not data:
                    raise ValueError('Installed dependency became shorter')
                out.write(data)
                remaining-=len(data)
            if incoming.read(1) or stamp(os.fstat(incoming.fileno()))!=expected:
                raise ValueError('Installed dependency changed during copying')


def stage(root,commit):
    root=Path(root)
    if not root.is_absolute() or root.resolve()!=root:
        raise ValueError('Use the exact local workspace path')
    _regular(root,directory=True)
    if not isinstance(commit,str) or not PIN.fullmatch(commit):
        raise ValueError('Pass the exact reviewed 40-character local commit')
    tracked=_tracked(root,commit)
    render_assets=_locked_render_files(root,commit,tracked)+_optional_css_compiler(root,commit,tracked)
    dirs,files=_dependencies(root,DEPENDENCIES)
    total=sum(tracked.values())+sum(x[1] for x in files)+sum(len(data) for _,data in render_assets)
    # Include realistic block rounding and directory metadata, not just logical length.
    _check_space(root,total+8192*(len(tracked)+len(files)+len(dirs)))
    base=root/'workbench'/'release-builds'
    for current in (base.parent,base):
        current.mkdir(exist_ok=True)
        _regular(current,directory=True)
    dest=base/('accept-'+commit[:12]+'-'+secrets.token_hex(4))
    dest.mkdir()
    _unpack(root,commit,dest,tracked)
    _copy_render(dest,render_assets)
    _check_space(root,sum(x[1] for x in files)+8192*(len(files)+len(dirs)))
    for rel in dirs:
        dest.joinpath(*rel).mkdir()
    for i,entry in enumerate(files):
        if i%256==0:
            _check_space(root,0)
        _copy_dependency(root,dest,entry)
    with (dest/'dot-review.env').open('xb') as config:
        config.write(b'# This acceptance instance has no provider credentials.\nLK_AUTO_PULL=0\n')
    payload=dict(schema='launchkit.local-acceptance/v1',workspace=str(root),commit=commit,port=PORT)
    with (dest/(MARKER+'.pending')).open('xb') as stream:
        stream.write((json.dumps(payload,ensure_ascii=True)+'\n').encode('ascii'))
        stream.flush()
        os.fsync(stream.fileno())
    (dest/(MARKER+'.pending')).replace(dest/MARKER)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--commit',required=True,help='Exact reviewed 40-character local commit')
    args=p.parse_args()
    try:
        folder=stage(WORKSPACE,args.commit)
    except (ValueError,OSError,subprocess.SubprocessError,tarfile.TarError) as exc:
        p.exit(2,'Acceptance not staged: '+str(exc)+'\n')
    print(str(folder))


if __name__=='__main__':
    main()
