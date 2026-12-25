"""Exact archive references for old shared snapshots and published homepage jobs."""
from pathlib import Path
import re

from backend.github_reference import parse
from backend.runtime_evidence import inspect_snapshot_bytes
from tools.local_public_resume import ARCHIVE_LIMIT, Rejected, _read

_DID=re.compile(r'diag-[a-f0-9]{18}')
_SHA=re.compile(r'[a-f0-9]{64}')
_REV=re.compile(r'[a-f0-9]{40}')


def reference(doc,did,*,implicit_shared=False):
    """Return (basename, task_owned); receipts cannot borrow another task's ZIP."""
    if (not isinstance(doc,dict) or not isinstance(did,str) or not _DID.fullmatch(did)
            or doc.get('id')!=did):
        raise Rejected('source_archive_invalid_task')
    sha=doc.get('archiveSha256')
    if not isinstance(sha,str) or not _SHA.fullmatch(sha):
        raise Rejected('source_archive_invalid_digest')
    name=doc.get('archiveName')
    if name==sha+'.zip' or (implicit_shared and not name):
        return sha+'.zip',False
    acquisition=doc.get('snapshotAcquisition')
    if (not isinstance(name,str) or not re.fullmatch('owned-'+did+r'-[a-f0-9]{24}\.zip',name)
            or not isinstance(acquisition,dict) or acquisition.get('snapshotIsTaskOwned') is not True
            or acquisition.get('terminal')!='verified_complete_snapshot'
            or doc.get('parent') or doc.get('reusedSnapshotFrom')
            or doc.get('authorRelease') or doc.get('recoveryMode')):
        raise Rejected('source_archive_task_ownership_unproven')
    return name,True


def read_owned(root,doc,did):
    """Read the exact regular C-copy ZIP and verify the original public archive."""
    name,owned=reference(doc,did)
    if not owned:
        raise Rejected('source_archive_not_task_owned')
    repo,rev=doc.get('repo'),doc.get('revision')
    size=doc.get('archiveBytes')
    if (doc.get('schema')!='studio/public-github-diagnosis/v1' or doc.get('sourceClass')!='public-github'
            or not isinstance(repo,str) or not isinstance(rev,str) or not _REV.fullmatch(rev)
            or doc.get('officialSource')!=f'https://codeload.github.com/{repo}/zip/{rev}'
            or type(size) is not int or not 0<size<=ARCHIVE_LIMIT):
        raise Rejected('source_archive_public_identity_unproven')
    try:
        source=parse(f'https://github.com/{repo}/commit/{rev}')
        if source.repo!=repo or source.revision!=rev:
            raise ValueError()
    except ValueError:
        raise Rejected('source_archive_public_identity_unproven') from None
    root=Path(root)
    path=root/'workbench'/'holdouts'/'input'/name
    packet=_read(path,root,ARCHIVE_LIMIT)
    if len(packet)!=size:
        raise Rejected('source_archive_task_size_mismatch')
    acquisition=doc['snapshotAcquisition']
    if 'archiveBytes' in acquisition and (type(acquisition['archiveBytes']) is not int
                                           or acquisition['archiveBytes']!=size):
        raise Rejected('source_archive_task_size_mismatch')
    inspected=inspect_snapshot_bytes(packet,repo=repo,revision=rev,archive_sha256=doc['archiveSha256'])
    if inspected['stages']['metadata']!='observed':
        raise Rejected('source_archive_task_zip_identity_mismatch')
    return path,packet,inspected
