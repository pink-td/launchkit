import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from backend import partial_native_preview as partial
from tools import isolated_runtime_handoff as handoff
from tools import source_archive_reference as ref

DID='diag-'+'a'*18
REV='b'*40
REPO='sample-owner/sample-project'
NAME='owned-'+DID+'-'+'c'*24+'.zip'


class OwnedReference(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.input=self.root/'workbench'/'holdouts'/'input'
        self.input.mkdir(parents=True)
        self.path=self.input/NAME
        self.write_zip(self.path)
        self.data=self.path.read_bytes()
        self.doc=dict(schema='studio/public-github-diagnosis/v1',id=DID,repo=REPO,
                      revision=REV,officialSource=f'https://codeload.github.com/{REPO}/zip/{REV}',
                      sourceClass='public-github',archiveName=NAME,archiveBytes=len(self.data),
                      archiveSha256=hashlib.sha256(self.data).hexdigest(),
                      stage='startup',status='failed',filmPass=False,
                      reason='project_requires_isolated_service',
                      snapshotAcquisition={'snapshotIsTaskOwned':True,
                                           'terminal':'verified_complete_snapshot',
                                           'archiveBytes':len(self.data)})

    def write_zip(self,path,root='sample-project-'+REV):
        with ZipFile(path,'w') as z:
            z.writestr(root+'/Dockerfile','FROM scratch\n')
            z.writestr(root+'/README.md','Test repository fixture')

    def record(self,doc):
        diagnoses=self.root/'workbench'/'diagnoses'
        diagnoses.mkdir(exist_ok=True)
        receipt=diagnoses/(DID+'.json')
        raw=json.dumps(doc).encode('utf8')
        receipt.write_bytes(raw)
        return hashlib.sha256(raw).hexdigest()

    def test_preview_and_handoff_select_checked_exact_task_archive(self):
        path,data,info=ref.read_owned(self.root,self.doc,DID)
        self.assertEqual((path,data),(self.path,self.data))
        self.assertTrue(info['requiresVerifiedIsolation'])
        result=handoff.prepare(DID,self.record(self.doc),root=self.root)
        self.assertEqual(result['source']['archiveSha256'],self.doc['archiveSha256'])
        self.assertFalse(result['executionAttempted'])
        doc=dict(self.doc,stage='capture',singleActionVerified=True,receiptSha256='d'*64,runnerSha256='e'*64)
        jobs=self.input.parent/DID
        with patch.multiple(partial,ROOT=self.root,DATA=self.root/'workbench'), \
             patch.object(partial.E,'read',return_value=doc), \
             patch.object(partial,'_package'), \
             patch.object(partial,'archive_path',return_value=self.path), \
             patch.object(partial,'job_dir',return_value=jobs), \
             patch.object(partial,'_render',return_value='verified-boundary') as render:
            self.assertEqual(partial.render(DID),'verified-boundary')
            render.assert_called_once_with(DID,doc,jobs,self.path)
            doc['archiveName']=NAME.replace(DID,'diag-'+'f'*18)
            with self.assertRaises(partial.PartialBlocked):
                partial.render(DID)

    def test_old_digest_name_and_no_owner_flag_remain_supported(self):
        shared=dict(self.doc,archiveName=self.doc['archiveSha256']+'.zip')
        shared.pop('snapshotAcquisition')
        (self.input/shared['archiveName']).write_bytes(self.data)
        self.assertEqual(handoff.prepare(DID,self.record(shared),root=self.root)['source']['archiveBytes'],len(self.data))
        shared.pop('archiveName')
        with self.assertRaises(ref.Rejected):
            handoff.prepare(DID,self.record(shared),root=self.root)

    def test_owner_must_be_exact_and_confirmed(self):
        for patch_fields in ({'archiveName':'../'+NAME},
            {'archiveName':NAME.replace(DID,'diag-'+'f'*18)},
            {'parent':'diag-'+'f'*18},{'reusedSnapshotFrom':'diag-'+'f'*18},
            {'snapshotAcquisition':{'snapshotIsTaskOwned':1,'terminal':'verified_complete_snapshot'}},
            {'snapshotAcquisition':{'snapshotIsTaskOwned':True,'terminal':'partial'}}):
            with self.subTest(patch_fields=patch_fields),self.assertRaises(ref.Rejected):
                ref.read_owned(self.root,dict(self.doc,**patch_fields),DID)

    def test_size_digest_and_zip_root_are_rechecked(self):
        for change in ({'archiveBytes':len(self.data)-1},{'archiveSha256':'0'*64},
                       {'officialSource':'https://example.invalid/source.zip'}):
            with self.subTest(change=change),self.assertRaises(ref.Rejected):
                ref.read_owned(self.root,dict(self.doc,**change),DID)
        self.write_zip(self.path,'different-project-'+REV)
        data=self.path.read_bytes()
        doc=dict(self.doc,archiveBytes=len(data),archiveSha256=hashlib.sha256(data).hexdigest(),
                 snapshotAcquisition=dict(self.doc['snapshotAcquisition'],archiveBytes=len(data)))
        with self.assertRaisesRegex(ref.Rejected,'zip_identity'):
            ref.read_owned(self.root,doc,DID)

    def test_no_alias_or_alternate_location(self):
        alt=self.root/NAME
        os.link(self.path,alt)
        with self.assertRaises(ref.Rejected):
            ref.read_owned(self.root,self.doc,DID)
        self.path.unlink()
        with self.assertRaises((OSError,ref.Rejected)):
            ref.read_owned(self.root,self.doc,DID)


if __name__=='__main__':
    unittest.main()
