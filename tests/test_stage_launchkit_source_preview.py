"""Only synthetic Git objects inside the approved copy are staged in these tests."""
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import stage_launchkit_source_preview as S


class SourcePreview(unittest.TestCase):
    def fixture(self,files):
        test_temp=S.WORKSPACE/'workbench'/'tmp'
        self.assertEqual(test_temp.resolve(),test_temp)
        self.assertTrue(test_temp.is_dir())
        root=Path(tempfile.mkdtemp(prefix='source-stage-test-',dir=test_temp)).resolve()
        (root/'workbench'/'release-builds').mkdir(parents=True)
        subprocess.run(['git','-C',str(root),'init','--quiet'],check=True)
        for rel,b in files.items():
            p=root/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        self.cmd(root,'add','--all')
        self.cmd(root,'-c','user.name=Synthetic Test','-c','user.email=fixture@example.invalid',
                 'commit','-m','Source stage test','--quiet')
        return root,self.cmd(root,'rev-parse','HEAD').decode().strip()

    def cmd(self,root,*args):
        return subprocess.run(['git','--no-optional-locks','-C',str(root),*args],check=True,
                              stdout=subprocess.PIPE,stderr=subprocess.DEVNULL).stdout

    def test_exact_commit_only_two_unique_stages_and_never_copy_runtime(self):
        root,commit=self.fixture({'start.py':b'print("original")\n','frontend/index.html':b'<main>untouched</main>\n'})
        (root/'start.py').write_bytes(b'print("modified")\n')
        for name in ('.runtime','node_modules','vendor'):
            d=root/name;d.mkdir();(d/'source.py').write_bytes(b'print("not for staging")\n')
        (root/S.CONFIG).write_bytes(b'never read or copy this\n')
        a=S.stage(root,commit);b=S.stage(root,commit)
        self.assertNotEqual(a,b)
        for p in (a,b):
            self.assertTrue(re.fullmatch('source-'+commit[:12]+'-[a-f0-9]{8}',p.name))
            self.assertEqual((p/'start.py').read_bytes(),b'print("original")\n')
            self.assertEqual(sorted(q.name for q in p.iterdir()),
                sorted(['start.py','frontend','workbench',S.CONFIG,S.MARKER]))
            self.assertEqual((p/S.CONFIG).read_bytes(),S.INERT)
            self.assertEqual(json.loads((p/S.MARKER).read_text(encoding='ascii')),
                dict(schema='launchkit.local-source-preview/v1',workspace=str(root),commit=commit,port=44330))
            self.assertFalse(any((p/'workbench').iterdir()))

    def test_reject_named_media_vendor_private_and_binary_before_stage(self):
        for path,contents in (
            ('assets/sample.mp4',b'not an actual video file'),
            ('theme.tune',b'not a source suffix'),
            ('assets/lying.py',b'\0not textual'),
            ('vendor_state/code.js',b'0;'),
            ('secrets.py',b'0'),
            ('config/settings.txt',b'fixture='+b'ghp_'+b'A'*38),
        ):
            with self.subTest(path=path):
                r,c=self.fixture({path:contents})
                with self.assertRaises(ValueError):S.stage(r,c)
                self.assertFalse(any((r/'workbench'/'release-builds').iterdir()))

    def test_archive_derived_content_is_never_signed_as_exact(self):
        root,c=self.fixture({'.gitattributes':b'start.py export-subst\n',
                             'start.py':b'# $Format:%H$\n'})
        with self.assertRaises((ValueError,subprocess.SubprocessError)):
            S.stage(root,c)
        self.assertFalse(list((root/'workbench'/'release-builds').glob('*/'+S.MARKER)))

    def test_write_failure_and_partial_object_cannot_leave_ready_marker(self):
        r,c=self.fixture({'start.py':b'1\n'})
        with self.assertRaises(ValueError): S.stage(r,c[:12])
        with patch.object(S,'_unpack',side_effect=OSError('local file write denied')):
            with self.assertRaises(OSError):S.stage(r,c)
        self.assertFalse(list((r/'workbench'/'release-builds').glob('*/'+S.MARKER)))

    def test_boot_verifier_accepts_exact_source_only_and_ignores_job_tree(self):
        from tools.source_preview_dependencies import profile
        root,commit=self.fixture({'start.py':b'one = 1\n','routes/home.py':b'home = 1\n'})
        (root/'.runtime').mkdir();(root/'node_modules').mkdir()
        staged=S.stage(root,commit)
        data=staged/'workbench'/'local jobs'
        data.mkdir();(data/'private runtime data.bin').write_bytes(b'\x00\xff')
        self.assertTrue(S.verify_staged_source(staged,profile(staged)))

    def test_boot_verifier_rejects_mutation_extras_hardlinks_or_changed_config(self):
        import os
        from tools.source_preview_dependencies import profile
        root,commit=self.fixture({'routes/home.py':b'home = 1\n'})
        (root/'.runtime').mkdir();(root/'node_modules').mkdir()
        for mode in ('source','extra-file','empty-directory','missing','inert-config','marker','hardlink'):
            with self.subTest(mode=mode):
                staged=S.stage(root,commit);checked=profile(staged)
                file=staged/'routes'/'home.py'
                if mode=='source':file.write_bytes(b'home = 2\n')
                elif mode=='extra-file':(staged/'routes'/'other.py').write_bytes(b'value=1\n')
                elif mode=='empty-directory':(staged/'empty').mkdir()
                elif mode=='missing':file.unlink()
                elif mode=='marker':(staged/S.MARKER).write_bytes((staged/S.MARKER).read_bytes().replace(b'44330',b'44339'))
                elif mode=='hardlink':os.link(file,staged/'workbench'/'linked')
                else:(staged/S.CONFIG).write_bytes(S.INERT.replace(b'LK_AUTO_PULL=0',b'LK_AUTO_PULL=1'))
                with self.assertRaises(ValueError):S.verify_staged_source(staged,checked)
