import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import stage_launchkit_acceptance as launch


class LocalStage(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.git('init','-q')
        for folder in ('backend','.runtime','node_modules'):
            (self.root/folder).mkdir()
        (self.root/'backend'/'main.py').write_bytes(b'# reviewed\n')
        for folder in ('.runtime','node_modules'):
            (self.root/folder/'ordinary.txt').write_bytes(b'dependency')
            (self.root/folder/'.env').write_bytes(b'never copied')
            (self.root/folder/'__pycache__').mkdir()
            (self.root/folder/'__pycache__'/'x').write_bytes(b'never copied')
            (self.root/folder/'direct_url.json').write_bytes(b'never copied')
        self.git('add','backend/main.py')
        self.commit=self.commit_tree()
        (self.root/'backend/main.py').write_bytes(b'# dirty\n')
        (self.root/'dot-review.env').write_bytes(b'do not copy this secret')

    def git(self,*args,input=None):
        return subprocess.run(['git','-C',str(self.root),*args],input=input,check=True,
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE).stdout

    def commit_tree(self):
        self.git('-c','user.name=Test','-c','user.email=test@example.invalid',
                 '-c','commit.gpgsign=false','commit','-qm','fixture')
        return self.git('rev-parse','HEAD').decode().strip()

    def test_isolated_archive_ignores_worktree_and_publishes_exact_marker(self):
        dest=launch.stage(self.root,self.commit)
        self.assertEqual(dest.parent,self.root/'workbench'/'release-builds')
        self.assertRegex(dest.name,'^accept-'+self.commit[:12]+r'-[a-f0-9]{8}$')
        self.assertEqual((dest/'backend/main.py').read_bytes(),b'# reviewed\n')
        self.assertEqual((dest/'node_modules/ordinary.txt').read_bytes(),b'dependency')
        self.assertFalse((dest/'node_modules/.env').exists())
        self.assertFalse((dest/'.runtime/direct_url.json').exists())
        self.assertFalse((dest/'.runtime/__pycache__').exists())
        self.assertEqual((dest/'dot-review.env').read_bytes(),
                         b'# This acceptance instance has no provider credentials.\nLK_AUTO_PULL=0\n')
        self.assertEqual(json.loads((dest/launch.MARKER).read_text(encoding='ascii')),
                         dict(schema='launchkit.local-acceptance/v1',workspace=str(self.root),
                              commit=self.commit,port=44329))
        self.assertFalse((dest/'.git').exists())

    def test_low_space_preflight_and_existing_stage_are_not_modified(self):
        dest=launch.stage(self.root,self.commit)
        before=(dest/launch.MARKER).read_bytes()
        with patch.object(launch.shutil,'disk_usage',return_value=type('Disk',(),{'free':launch.MIN_FREE})()):
            with self.assertRaisesRegex(ValueError,'320 MiB'):
                launch.stage(self.root,self.commit)
        with patch.object(launch.secrets,'token_hex',return_value=dest.name[-8:]):
            with self.assertRaises(FileExistsError):
                launch.stage(self.root,self.commit)
        self.assertEqual((dest/launch.MARKER).read_bytes(),before)

    def test_links_and_tracked_private_names_are_refused_before_staging(self):
        (self.root/'.env').write_bytes(b'sensitive fixture')
        self.git('add','.env')
        pinned=self.commit_tree()
        with self.assertRaisesRegex(ValueError,'private material'):
            launch.stage(self.root,pinned)
        blob=self.git('hash-object','-w','--stdin',input=b'backend/main.py').decode().strip()
        self.git('rm','--cached','.env')
        self.git('update-index','--add','--cacheinfo','120000,'+blob+',some-link')
        pinned=self.commit_tree()
        with self.assertRaisesRegex(ValueError,'links'):
            launch.stage(self.root,pinned)
        self.assertFalse((self.root/'workbench').exists())

    def test_dependency_reparse_and_failed_archive_never_publish_marker(self):
        with patch.object(launch,'_unpack',side_effect=ValueError('simulated extraction failure')):
            with self.assertRaisesRegex(ValueError,'simulated'):
                launch.stage(self.root,self.commit)
        self.assertEqual(list(self.root.glob('workbench/release-builds/*/'+launch.MARKER)),[])
        import os
        os.link(self.root/'.runtime/ordinary.txt',self.root/'.runtime/second-link.txt')
        with self.assertRaisesRegex(ValueError,'hardlinks'):
            launch.stage(self.root,self.commit)


if __name__=='__main__':
    unittest.main()
