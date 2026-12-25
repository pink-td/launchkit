"""Extract one reviewed, already-local Git commit into an inert source-only stage."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import subprocess
import sys
import tarfile

# A direct -ISB invocation has no workspace on sys.path.
if __package__ in (None, ''):
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))

from tools.stage_launchkit_acceptance import (
    WORKSPACE, PIN, MIB, _check_space, _git, _parts, _read_git, _regular, _tracked, _unpack,
)

PORT=44330
MARKER='.launchkit-source-preview.json'
SCHEMA='launchkit.local-source-preview/v1'
LIMIT=16*MIB
MAX_FILE=2*MIB
MAX_ENTRIES=1500
CONFIG='dot-review.env'
INERT=b'# This source preview has no provider credentials.\nLK_AUTO_PULL=0\n'
TEXT={'.py','.cjs','.mjs','.js','.ts','.tsx','.jsx','.css','.html','.md','.txt',
      '.json','.toml','.yml','.yaml','.ini','.frag','.glsl','.sh','.ps1','.cmd'}
SPECIAL={'.gitignore','.gitattributes','.editorconfig','license','copying','makefile','dockerfile'}
PRIVATE={'.runtime','node_modules','workbench','vendor','private','credentials','secrets',
         'accounts','recordings','reels','user-data','user_data','backups','logs',MARKER,
         MARKER+'.pending',CONFIG}
_SECRET=re.compile(rb'-----BEGIN (?:RSA |EC |DSA |OPENSSH |ENCRYPTED )?PRIVATE KEY-----|'
                   rb'\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|\b(?:gh[pousr]_[A-Za-z0-9]{35,}|'
                   rb'github_pat_[A-Za-z0-9_]{55,}|sk-(?:proj-|live-|test-|ant-)?[A-Za-z0-9_-]{30,}|'
                   rb'xox[baprs]-[A-Za-z0-9-]{16,})\b')


def _path_is_source(rel):
    parts=[p.casefold() for p in rel]
    leaf=parts[-1]
    if any(p in PRIVATE or p.startswith('vendor_') or p.startswith('vendor-') for p in parts):
        return False
    if re.search(r'(?:^|[-_.])(?:secrets?|credentials?|localdata|personal|private[-_](?:data|settings|key|token|config))(?:[-_.]|$)',leaf):
        return False
    if PurePosixPath(leaf).stem=='private' or leaf.endswith(('.min.js','.min.css','.bundle.js','.bundle.css','.map')):
        return False
    return leaf in SPECIAL or PurePosixPath(leaf).suffix in TEXT


def _inspect_bytes(blob):
    try:
        t=blob.decode('utf-8-sig',errors='strict')
    except UnicodeDecodeError:
        raise ValueError('Source-only preview refuses unproved binary material') from None
    if any(ord(c)<32 and c not in ('\t','\n','\r','\f') for c in t):
        raise ValueError('Source-only preview refuses binary/control material')
    if _SECRET.search(blob):
        raise ValueError('Source-only preview refuses material resembling live credentials')


def _blobs(root,commit,tracked):
    """Read exact local blob IDs before any stage writes, and attest raw text."""
    index={}
    for row in _read_git(root,'ls-tree','-rz','--full-tree',commit).split(b'\0'):
        if not row:continue
        meta,name=row.split(b'\t',1)
        _,kind,blob=meta.split()
        rel=_parts(name.decode('utf-8'))
        if rel not in tracked or rel in index or kind!=b'blob' or not re.fullmatch(rb'[0-9a-f]{40}',blob):
            raise ValueError('Reviewed object identities disagree')
        index[rel]=blob
    if index.keys()!=tracked.keys():
        raise ValueError('Reviewed object identities are incomplete')
    sizes={index[rel]:size for rel,size in tracked.items()}
    argv,env=_git(root,'cat-file','--batch')
    ids=list(sizes)
    data=subprocess.run(argv,env=env,check=True,timeout=40,stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,input=b'\n'.join(ids)+b'\n').stdout
    if len(data)>LIMIT+MAX_ENTRIES*100:
        raise ValueError('Reviewed source exceeded the preview read budget')
    pos=0; digests={}
    for oid in ids:
        end=data.find(b'\n',pos,pos+101)
        if end<0:raise ValueError('Reviewed local Git blob response is invalid')
        size=sizes[oid]
        if data[pos:end]!=b' '.join((oid,b'blob',str(size).encode('ascii'))):
            raise ValueError('Reviewed local Git blob identity or length changed')
        pos=end+1
        blob=data[pos:pos+size];pos+=size
        if len(blob)!=size or data[pos:pos+1]!=b'\n':
            raise ValueError('Reviewed local Git blob data is incomplete')
        pos+=1
        _inspect_bytes(blob)
        digests[oid]=hashlib.sha256(blob).hexdigest()
    if pos!=len(data):raise ValueError('Unexpected local Git blob data')
    return {rel:digests[oid] for rel,oid in index.items()}


def preflight(root,commit):
    root=Path(root)
    if not root.is_absolute() or root.resolve()!=root:
        raise ValueError('Use the exact checked local workspace path')
    _regular(root,directory=True)
    if not isinstance(commit,str) or not PIN.fullmatch(commit):
        raise ValueError('Pass one complete reviewed local commit')
    tracked=_tracked(root,commit)
    if (len(tracked)>MAX_ENTRIES or sum(tracked.values())>LIMIT or
            any(n>MAX_FILE for n in tracked.values())):
        raise ValueError('Reviewed source exceeds the small preview budget')
    if any(not _path_is_source(rel) for rel in tracked):
        raise ValueError('Reviewed commit contains a non-source or private path')
    return tracked,_blobs(root,commit,tracked)


def _marker_bytes(workspace,commit):
    payload=dict(schema=SCHEMA,workspace=str(workspace),commit=commit,port=PORT)
    return (json.dumps(payload,ensure_ascii=True)+'\n').encode('ascii')


def _checked_bytes(path,size):
    before=_regular(path)
    def stamp(st):return st.st_dev,st.st_ino,st.st_size,st.st_nlink,st.st_mtime_ns
    if before.st_nlink!=1 or before.st_size!=size:
        raise ValueError('Staged source file is linked or has an unexpected size')
    with path.open('rb') as f:
        if stamp(os.fstat(f.fileno()))!=stamp(before):
            raise ValueError('Staged source changed before its boot verification')
        data=f.read(size+1)
        if len(data)!=size or stamp(os.fstat(f.fileno()))!=stamp(before):
            raise ValueError('Staged source changed during its boot verification')
    if stamp(_regular(path))!=stamp(before):
        raise ValueError('Staged source path changed during its boot verification')
    return data


def verify_staged_source(stage_root,source_profile):
    """Read-only boot verification, after source_preview_dependencies.profile()."""
    stage_root=Path(stage_root)
    if source_profile is None:
        raise ValueError('Missing checked source preview profile')
    workspace=Path(source_profile.workspace)
    commit=source_profile.commit
    base=workspace/'workbench'/'release-builds'
    if (source_profile.port!=PORT or not isinstance(commit,str) or not PIN.fullmatch(commit)
            or not stage_root.is_absolute() or stage_root.resolve()!=stage_root
            or stage_root.parent!=base or not re.fullmatch(r'source-'+commit[:12]+r'-[0-9a-f]{8}',stage_root.name)):
        raise ValueError('Staged source is outside its checked workspace')
    for p in (workspace,base.parent,base,stage_root):
        _regular(p,directory=True)
    checked,digests=preflight(workspace,commit)
    expected_dirs={r[:i] for r in checked for i in range(1,len(r))}
    own=('workbench',)
    special={(CONFIG,):INERT,(MARKER,):_marker_bytes(workspace,commit)}
    seen=set()

    def visit(parent,rel=()):
        _regular(parent,directory=True)
        for p in parent.iterdir():
            name=(*rel,p.name)
            if name in seen:
                raise ValueError('Staged source has a duplicate path')
            seen.add(name)
            if name==own:
                # Source boot must never enumerate/read previous verification jobs.
                _regular(p,directory=True)
            elif name in expected_dirs:
                visit(p,name)
            elif name in special:
                expected=special[name]
                if _checked_bytes(p,len(expected))!=expected:
                    raise ValueError('Staged source marker or inert configuration changed')
            elif name in checked:
                if hashlib.sha256(_checked_bytes(p,checked[name])).hexdigest()!=digests[name]:
                    raise ValueError('Staged source bytes differ from the reviewed local commit')
            else:
                raise ValueError('Unexpected entry in the staged source')
    visit(stage_root)
    if seen!=set(checked)|expected_dirs|set(special)|{own}:
        raise ValueError('The staged source is missing a committed or required file')
    return True


def stage(root,commit):
    root=Path(root)
    tracked,digests=preflight(root,commit)
    base=root/'workbench'/'release-builds'
    _regular(base.parent,directory=True)
    _regular(base,directory=True)
    if base.resolve()!=base:
        raise ValueError('The owned release-builds folder must be a plain local directory')
    _check_space(root,sum(tracked.values())+8192*(len(tracked)+5))
    dest=base/('source-'+commit[:12]+'-'+secrets.token_hex(4))
    dest.mkdir()
    _regular(dest,directory=True)
    _unpack(root,commit,dest,tracked)
    for rel,size in tracked.items():
        item=dest.joinpath(*rel)
        for parent in item.parents:
            if parent==dest:break
            _regular(parent,directory=True)
        st=_regular(item)
        with item.open('rb') as f:
            live=os.fstat(f.fileno())
            if (st.st_ino,st.st_dev,st.st_size)!=(live.st_ino,live.st_dev,live.st_size) or live.st_nlink!=1 or live.st_size!=size:
                raise ValueError('Extracted reviewed file is not a fresh exact plain file')
            if hashlib.sha256(f.read(size+1)).hexdigest()!=digests[rel]:
                raise ValueError('Extracted reviewed file bytes differ from the commit')
    (dest/'workbench').mkdir()
    with (dest/CONFIG).open('xb') as cfg:
        cfg.write(INERT)
    _check_space(root,0)
    pending=dest/(MARKER+'.pending')
    with pending.open('xb') as f:
        f.write(_marker_bytes(root,commit))
        f.flush()
        os.fsync(f.fileno())
    pending.rename(dest/MARKER)
    return dest


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--commit',required=True,help='Exact already-local forty-character reviewed commit')
    args=p.parse_args(argv)
    try:folder=stage(WORKSPACE,args.commit)
    except (OSError,ValueError,subprocess.SubprocessError,tarfile.TarError) as exc:
        p.exit(2,'Source preview not staged: '+str(exc)+'\n')
    print(str(folder))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
