import hashlib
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
        locks={}
        recipes={}
        for folder,name,names in (('vendor_local_react','INSTALLED_LOCK',launch._REACT_FILES),
                                  ('vendor_local_react18','REACT18_LOCK',launch._REACT_FILES),
                                  ('vendor_local_react18','REACT18_DOM_EXTENSION',launch._REACT_EXTENSION)):
            recipes[name]={}
            for asset in sorted(names):
                rel='tools/'+folder+'/'+asset
                path=self.root/rel
                path.parent.mkdir(parents=True,exist_ok=True)
                data=('fixture for '+rel).encode('ascii')
                path.write_bytes(data)
                recipes[name][asset]=locks[rel]=hashlib.sha256(data).hexdigest()
        self.asset_paths=set(locks)
        (self.root/'tools/vendor_local_react/not-approved.js').write_text('must not be copied')
        (self.root/'tools/launchkit_doctor.py').write_text(
            '_RENDER_LOCKS = '+repr({k:v for k,v in locks.items() if k in launch._RENDER_PATHS})
            +'\nraise AssertionError("never import fixture doctor")\n',encoding='utf-8')
        (self.root/'tools/offline_react.py').write_text(
            ''.join(k+' = '+repr(v)+'\n' for k,v in recipes.items())
            +'raise AssertionError("never import fixture React recipe")\n',encoding='utf-8')
        self.git('add','backend/main.py','tools/launchkit_doctor.py','tools/offline_react.py')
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

        for asset in self.asset_paths:
            self.assertEqual((dest/asset).read_bytes(),(self.root/asset).read_bytes())

        self.assertFalse((dest/'tools/vendor_local_react/not-approved.js').exists())
        self.assertEqual(len(self.asset_paths),14)

    def test_required_lock_refuses_missing_or_wrong_bytes_before_staging(self):
        path=self.root/sorted(self.asset_paths-launch._RENDER_PATHS)[0]
        data=path.read_bytes()
        path.unlink()
        with self.assertRaisesRegex(ValueError,'Required locked renderer asset'):
            launch.stage(self.root,self.commit)
        path.write_bytes(b'x'*len(data))
        with self.assertRaisesRegex(ValueError,'Required locked renderer asset'):
            launch.stage(self.root,self.commit)
        self.assertFalse((self.root/'workbench').exists())

    def test_recipe_disagreement_cannot_publish(self):
        p=self.root/'tools/launchkit_doctor.py'
        text=p.read_text(encoding='utf-8')
        actual=hashlib.sha256((self.root/sorted(launch._RENDER_PATHS)[0]).read_bytes()).hexdigest()
        self.assertIn(actual,text)
        p.write_text(text.replace(actual,'9'*64,1),encoding='utf-8')
        self.git('add','tools/launchkit_doctor.py')
        with self.assertRaisesRegex(ValueError,'asset locks disagree'):
            launch.stage(self.root,self.commit_tree())
        self.assertFalse((self.root/'workbench').exists())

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

    def test_already_installed_pinned_css_compiler_is_local_only(self):
        data=b'owned binary-shaped fixture, not an executable'
        recipe=self.root/launch._TAILWIND_RECIPE
        recipe.write_text('VERSION = "3.4.19"\nEXE_SHA = '+repr(hashlib.sha256(data).hexdigest())+
                          '\nraise AssertionError("must not import the reviewed lock")\n',encoding='ascii')
        self.git('add',launch._TAILWIND_RECIPE)
        rev=self.commit_tree()
        dest=launch.stage(self.root,rev)
        self.assertFalse((dest/launch._TAILWIND_ON_DISK).exists())
        binary=self.root/launch._TAILWIND_ON_DISK
        binary.parent.mkdir()
        binary.write_bytes(data)
        second=launch.stage(self.root,rev)
        self.assertEqual((second/launch._TAILWIND_ON_DISK).read_bytes(),data)
        binary.write_bytes(b'unknown')
        with self.assertRaisesRegex(ValueError,'exact reviewed release'):
            launch.stage(self.root,rev)
        self.assertEqual((second/launch._TAILWIND_ON_DISK).read_bytes(),data)
        self.git('add',launch._TAILWIND_ON_DISK)
        with self.assertRaisesRegex(ValueError,'must not be committed'):
            launch.stage(self.root,self.commit_tree())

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
