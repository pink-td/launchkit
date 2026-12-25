"""Read-only isolated runner handoff boundaries."""
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from tools.isolated_runtime_handoff import prepare
from tools.local_public_resume import Rejected


REPO = 'some-org/browser-service'
REV = 'f' * 40
DID = 'diag-' + 'a' * 18
SOURCE = f'https://codeload.github.com/{REPO}/zip/{REV}'


class HandoffTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.receipt = self.root / 'workbench' / 'diagnoses' / (DID + '.json')
        self.caches = self.root / 'workbench' / 'holdouts' / 'input'
        self.receipt.parent.mkdir(parents=True)
        self.caches.mkdir(parents=True)

    def fixture(self, declarations, **changes):
        data = io.BytesIO()
        with ZipFile(data,'w') as zip:
            for name, body in declarations.items():
                zip.writestr(f'browser-service-{REV}/{name}', body)
        packet = data.getvalue()
        sha = hashlib.sha256(packet).hexdigest()
        self.archive = self.caches / (sha + '.zip')
        self.archive.write_bytes(packet)
        raw = {
            'schema':'studio/public-github-diagnosis/v1', 'id':DID, 'repo':REPO,
            'revision':REV, 'sourceClass':'public-github', 'officialSource':SOURCE,
            'archiveName':sha+'.zip', 'archiveSha256':sha, 'status':'failed', 'stage':'build',
            'reason':'unbuilt_or_missing_script', 'filmPass':False,
            'unrelatedSentinel':'do not propagate local details',
        }
        raw.update(changes)
        body = json.dumps(raw).encode()
        self.receipt.write_bytes(body)
        return hashlib.sha256(body).hexdigest()

    def test_verified_plan_is_not_allowed_to_launch(self):
        digest = self.fixture({'Dockerfile':'FROM scratch\n', 'package.json':'{}',
                               'docs/sample.html':'example only'})
        result = prepare(DID, digest, root=self.root)
        self.assertEqual(result['source']['officialArchive'],SOURCE)
        self.assertEqual(result['source']['revision'],REV)
        self.assertEqual(result['original']['reason'],'unbuilt_or_missing_script')
        self.assertEqual(result['discovery']['candidate'],'repository_declaration')
        for key in ('executionAuthorized','executionAttempted','backendVerified','previewReady','filmPass'):
            self.assertFalse(result[key])
        self.assertNotIn('do not propagate',json.dumps(result))
        self.assertNotIn('sample.html',json.dumps(result))
        self.assertEqual(hashlib.sha256(self.receipt.read_bytes()).hexdigest(),digest)

    def test_wrong_expected_receipt_and_tampered_zip_are_refused(self):
        digest = self.fixture({'pyproject.toml':'[project]\nname="app"'})
        with self.assertRaisesRegex(Rejected,'runtime_handoff_receipt_changed'):
            prepare(DID,'0'*64,root=self.root)
        self.archive.write_bytes(self.archive.read_bytes()+b'altered')
        with self.assertRaisesRegex(Rejected,'runtime_handoff_source_identity_mismatch'):
            prepare(DID,digest,root=self.root)

    def test_artifact_or_wrong_source_is_not_reused(self):
        declarations = {'Dockerfile':'FROM scratch'}
        for override in ({'officialSource':'https://github.example/foreign.zip'},
                         {'authorRelease':{'revision':REV}}, {'revision':None},
                         {'archiveName':'elsewhere.zip'}):
            digest = self.fixture(declarations,**override)
            with self.assertRaisesRegex(Rejected,'runtime_handoff_requires_pinned_public_source'):
                prepare(DID,digest,root=self.root)

    def test_pure_static_browser_and_unrelated_interaction_failure_do_not_dispatch(self):
        for docs, override, reason in [
            ({'index.html':'<title>Hello</title>'},{},'no_nonstatic_candidate'),
            ({'package.json':'{}'},{'stage':'action'},'prior_interaction_failure_not_runtime'),
        ]:
            digest = self.fixture(docs,**override)
            with self.assertRaisesRegex(Rejected,reason):
                prepare(DID,digest,root=self.root)


if __name__ == '__main__':
    unittest.main()
