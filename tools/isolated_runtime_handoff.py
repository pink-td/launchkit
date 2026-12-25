"""Prepare a public, fixed-source handoff; never start or contact a runner."""
from __future__ import annotations

import hashlib
import json

from backend.github_reference import parse
from backend.runtime_evidence import inspect_snapshot_bytes
from tools.local_public_resume import (
    ARCHIVE_LIMIT, COMMIT, DIGEST, RECEIPT_LIMIT, ROOT, TASK, Rejected, _matches, _read, _strict,
)

from tools.source_archive_reference import reference, read_owned


_BLOCKING_STAGES = frozenset({'build', 'startup', 'action', 'result'})
_TRACE_FIELDS = frozenset({
    'project_requires_isolated_service',
    'project_requires_declared_offline_build',
    'unbuilt_or_missing_script',
    'no_offline_html_entry',
    'no_entry_with_bundled_dependencies',
    'only_reference_pages_not_product',
    'ready_preview_contract_missing',
    'no_supported_safe_native_action',
    'no_repeatable_visible_business_result',
})


def prepare_saved(did, *, root=ROOT):
    """Bind the user's selected saved receipt at click time, with no historical rewrite."""
    if not _matches(TASK, did):
        raise Rejected('runtime_handoff_invalid_receipt_reference')
    try:
        raw = _read(root / 'workbench' / 'diagnoses' / (did + '.json'), root, RECEIPT_LIMIT)
    except (OSError, ValueError, RuntimeError):
        raise Rejected('runtime_handoff_receipt_not_verifiable') from None
    return prepare(did, hashlib.sha256(raw).hexdigest(), root=root)


def prepare(did, expected_sha, *, root=ROOT):
    """Use copy-local preserved public bytes, not a default branch or any commands.

    The resulting descriptor contains only public provenance and observed files.
    A separate, independently verified isolated runner is still required.
    """
    if not _matches(TASK, did) or not _matches(DIGEST, expected_sha):
        raise Rejected('runtime_handoff_invalid_receipt_reference')
    try:
        raw = _read(root / 'workbench' / 'diagnoses' / (did + '.json'), root, RECEIPT_LIMIT)
    except (OSError, ValueError, RuntimeError):
        raise Rejected('runtime_handoff_receipt_not_verifiable') from None
    if hashlib.sha256(raw).hexdigest() != expected_sha:
        raise Rejected('runtime_handoff_receipt_changed')
    try:
        d = json.loads(raw.decode('utf-8-sig'), object_pairs_hook=_strict)
        if not isinstance(d, dict):
            raise ValueError
        repo = d.get('repo')
        rev = d.get('revision')
        if not isinstance(repo, str) or not _matches(COMMIT, rev):
            raise ValueError
        selected = parse(f'https://github.com/{repo}/commit/{rev}')
        if selected.repo != repo or selected.revision != rev:
            raise ValueError
    except (UnicodeError, ValueError, RecursionError):
        raise Rejected('runtime_handoff_requires_pinned_public_source') from None
    url = f'https://codeload.github.com/{repo}/zip/{rev}'
    sha = d.get('archiveSha256')
    stage, reason = d.get('stage'), d.get('reason')
    if (
        d.get('schema') != 'studio/public-github-diagnosis/v1'
        or d.get('id') != did
        or d.get('sourceClass') != 'public-github'
        or d.get('officialSource') != url
        or d.get('authorRelease') is not None
        or not _matches(DIGEST, sha)
        or d.get('status') != 'failed'
        or d.get('filmPass') is not False
        or not isinstance(stage, str) or stage not in _BLOCKING_STAGES
    ):
        raise Rejected('runtime_handoff_requires_pinned_public_source')
    try:
        name,owned=reference(d,did)
    except Rejected:
        raise Rejected('runtime_handoff_requires_pinned_public_source') from None
    try:
        if owned:
            _,packet,info=read_owned(root,d,did)
        else:
            archive=root/'workbench'/'holdouts'/'input'/name
            packet=_read(archive,root,ARCHIVE_LIMIT)
            info=inspect_snapshot_bytes(packet,revision=rev,archive_sha256=sha,repo=repo)
    except (OSError,ValueError,RuntimeError):
        raise Rejected('runtime_handoff_copy_source_missing_or_unsafe') from None
    if info['stages']['metadata'] != 'observed':
        raise Rejected('runtime_handoff_source_identity_mismatch')
    if info['requiresVerifiedIsolation'] is not True:
        raise Rejected('runtime_handoff_no_nonstatic_candidate')
    if stage in {'action', 'result'} and not any(fact['kind'] == 'container_declaration' for fact in info['facts']):
        # Do not send garden-variety interaction failures to a new machine.
        raise Rejected('runtime_handoff_prior_interaction_failure_not_runtime')
    return {
        'schema': 'launchkit.isolated-runtime-handoff/v1',
        'status': 'waiting-for-verified-runner',
        'original': {
            'diagnosis': did,
            'receiptSha256': expected_sha,
            'stage': stage,
            'reason': reason if isinstance(reason, str) and reason in _TRACE_FIELDS else 'see_original_local_receipt',
        },
        'source': {'repository': repo, 'revision': rev, 'officialArchive': url,
                   'archiveSha256': sha, 'archiveBytes': len(packet)},
        'discovery': {'candidate': info['candidate'], 'observedDeclarationFiles': info['facts']},
        'requiredIsolation': {
            'disposablePerTask': True, 'noHostMountsOrCredentials': True,
            'previewAccessibleOnlyToVerificationBrowser': True,
            'sandboxAndAllowedNetworkVerifiedBeforeExecution': True,
        },
        'executionAuthorized': False, 'executionAttempted': False,
        'backendVerified': False, 'previewReady': False, 'filmPass': False,
    }
