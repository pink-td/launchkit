from pathlib import Path
from types import SimpleNamespace
from unittest import TestCase, mock
import hashlib, stat, tempfile

from tools import launchkit_doctor as d


class Doctor(TestCase):
    def test_node_checks_bytes_does_not_run_or_fall_back_to_host(self):
        fake=b"MZ"+b"A"*192
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            self.assertEqual(d._portable_node(root),"missing")
            p=root/".runtime"/"studio-tools"/"node.exe"
            p.parent.mkdir(parents=True)
            p.write_bytes(fake)
            self.assertEqual(d._portable_node(root),"wrong-digest")
            with mock.patch.object(d,"_NODE_SHA256",hashlib.sha256(fake).hexdigest()):
                self.assertEqual(d._portable_node(root),"present-pinned")
                p.write_bytes(fake[:-1]+b"B")
                self.assertEqual(d._portable_node(root),"wrong-digest")
            p.write_bytes(b"X"+fake[1:])
            self.assertEqual(d._portable_node(root),"invalid")

    def test_exact_metadata_version_and_escaped_pins(self):
        root=Path('sample')
        pins=d._requirements(b'FastAPI==0.2.1\n')
        with mock.patch.object(d,'_small',return_value=b'Name: FASTAPI\nVersion: 0.2.0\n\nUnrelated description.'):
            self.assertEqual(d._dependencies(root,pins),([
                {'package':'fastapi','status':'version-or-metadata-mismatch'}],{}))
        with mock.patch.object(d,'_small',return_value=b'Name: FASTAPI\nVersion: 0.2.1\n\n'):
            self.assertEqual(d._dependencies(root,pins),([],{}))
        with self.assertRaises(ValueError):d._requirements(b'FastAPI>=0.2.1\n')
        with self.assertRaises(ValueError):d._requirements(b'FastAPI==0.2.1\nFASTAPI==0.2.1\n')

    def test_missing_static_prerequisite_and_disk_floors_without_side_effects(self):
        def fake_text(_root,rel,_max,**kw):
            return b'fastapi==0.2.1\n' if rel=='requirements-local.txt' else b'Name: fastapi\nVersion: 0.2.1\n'
        with mock.patch.object(d,'_root',return_value=Path('copy')), \
             mock.patch.object(d,'_small',side_effect=fake_text), \
             mock.patch.object(d,'_kind',side_effect=lambda r,path,t:path not in ('workbench','frontend/dist/app.js')) as files, \
             mock.patch.object(d,'_ffmpeg',return_value=False), \
             mock.patch.object(d,'_exe',return_value=True), \
             mock.patch.object(d,'_edge',return_value=None), \
             mock.patch.object(d.sys,'version_info',d.PYTHON), \
             mock.patch.object(d.shutil,'disk_usage',return_value=SimpleNamespace(free=324*d.MIB)), \
             mock.patch('os.mkdir',side_effect=AssertionError('doctor must not create directories')):
            report=d.inspect('copy')
            result={c['id']:c for c in report['checks']}
            self.assertEqual(report['status'],'missing')
            self.assertEqual(report['disk']['freeMiB'],324)
            self.assertEqual(report['disk']['renderRequiredMiB'],385)
            self.assertEqual(result['workspace-space']['status'],'missing')
            self.assertIn('385',result['workspace-space']['nextStep'])
            self.assertEqual(result['workbench']['status'],'optional')
            self.assertEqual(result['ffmpeg']['status'],'missing')
            self.assertEqual(result['edge']['status'],'unknown')
            self.assertEqual(result['frontend-and-core-assets']['missing'],['frontend/dist/app.js'])
            self.assertFalse(report['binariesExecuted'])
            self.assertFalse(report['runtimeVerified'])
            self.assertIn(mock.call(Path('copy'),'workbench','dir'),files.call_args_list)

    def test_unimported_portable_wrapper_requires_a_single_literal_version(self):
        def files(root,rel,limit,**kw):
            if rel.endswith('/METADATA'):raise FileNotFoundError
            self.assertEqual(rel,'.runtime/imageio_ffmpeg/_definitions.py')
            return source[0]
        source=[b'__version__ = "0.8.2"\n']
        pins={'imageio-ffmpeg':'0.8.2'}
        with mock.patch.object(d,'_kind',return_value=True), mock.patch.object(d,'_small',side_effect=files):
            missing,witness=d._dependencies(Path('copy'),pins)
            self.assertEqual(missing,[])
            self.assertIn('imageio-ffmpeg',witness)
            for invalid in (b'__version__ = make_version()\n',b'__version__="0.7.0"\n',
                            b'__version__="0.8.2"\nif FLAG: __version__="0.7.0"'):
                source[0]=invalid
                missing,witness=d._dependencies(Path('copy'),pins)
                self.assertEqual(witness,{})
                self.assertEqual(missing[0]['status'],'expected-pinned-metadata-missing')

    def test_film_recipe_reports_missing_and_mismatched_without_reading_anything_else(self):
        from hashlib import sha256
        expected={'tools/vendor_local_react/PROVENANCE.json':sha256(b'known').hexdigest(),
                  'tools/vendor_local_react18/react-dom.mjs':sha256(b'original').hexdigest(),
                  'tools/vendor_local_react18/PROVENANCE.json':sha256(b'whole').hexdigest()}
        def item(root,name,limit):
            self.assertEqual(root,Path('copy'))
            self.assertEqual(limit,1024*1024)
            if name.endswith('react-dom.mjs'):return b'wrong'
            if '/vendor_local_react/' in name:return b'known'
            raise FileNotFoundError
        with mock.patch.object(d,'_RENDER_LOCKS',expected), mock.patch.object(d,'_small',side_effect=item) as files:
            self.assertEqual(d._render_assets(Path('copy')),
                             (['tools/vendor_local_react18/PROVENANCE.json'],['tools/vendor_local_react18/react-dom.mjs']))
            self.assertEqual(files.call_count,3)

    def test_recipe_inventory_checks_real_runtime_entry_without_imports(self):
        vendor='tools/vendor_local_react/PROVENANCE.json'
        main=(f"def signature():\n files=('tools/capture.py','backend/render.py',{vendor!r})\n"
              " return unknown_runtime()\n").encode()
        reads=[]
        def bounded(root,rel,budget,**kw):
            reads.append((rel,budget))
            if rel==d._RECIPE_SOURCE:return main
            if rel=='requirements-local.txt':return b'fastapi==0.2.1\n'
            return b'Name: fastapi\nVersion: 0.2.1\n'
        with (mock.patch.object(d,'_root',return_value=Path('copy')),
              mock.patch.object(d,'_small',side_effect=bounded),
              mock.patch.object(d,'_kind',side_effect=lambda _,p,t:p not in ('tools/capture.py',vendor)),
              mock.patch.object(d,'_render_assets',return_value=([vendor],[])),
              mock.patch.object(d,'_ffmpeg',return_value=True),
              mock.patch.object(d,'_exe',return_value=True),
              mock.patch.object(d,'_edge',return_value=True),
              mock.patch.object(d.sys,'version_info',d.PYTHON),
              mock.patch.object(d.shutil,'disk_usage',return_value=SimpleNamespace(free=600*d.MIB)),
              mock.patch('os.mkdir',side_effect=AssertionError('doctor must not write'))):
            result=d.inspect('copy')
        check=next(x for x in result['checks'] if x['id']=='capture-and-render-source-files')
        self.assertEqual(check['missing'],['tools/capture.py'])
        self.assertEqual(check['bundledRenderPaths'],1)
        self.assertEqual(next(x['missing'] for x in result['checks'] if x['id']=='film-recipe-locked-assets'),[vendor])
        self.assertIn((d._RECIPE_SOURCE,d._RECIPE_LIMIT),reads)
        self.assertEqual(result['status'],'missing')
        self.assertFalse(result['runtimeVerified'])
        self.assertFalse(result['binariesExecuted'])

    def test_desktop_sources_are_reported_separately_from_media_and_runtime(self):
        missing=('Verify-LaunchKit.cmd','tools/private_evidence_finish.py')
        def fake_text(_root,rel,_max,**kw):
            if rel=='requirements-local.txt':return b'fastapi==0.2.1\n'
            if rel==d._RECIPE_SOURCE:return b"def signature():\n files=('backend/render.py',)\n"
            return b'Name: fastapi\nVersion: 0.2.1\n'
        with (mock.patch.object(d,'_root',return_value=Path('copy')),
              mock.patch.object(d,'_small',side_effect=fake_text),
              mock.patch.object(d,'_kind',side_effect=lambda _,p,t:p not in missing),
              mock.patch.object(d,'_render_assets',return_value=([],[])),
              mock.patch.object(d,'_ffmpeg',return_value=True),
              mock.patch.object(d,'_exe',return_value=True),
              mock.patch.object(d,'_edge',return_value=True),
              mock.patch.object(d.sys,'version_info',d.PYTHON),
              mock.patch.object(d.shutil,'disk_usage',return_value=SimpleNamespace(free=600*d.MIB))):
            report=d.inspect('copy')
        check=next(x for x in report['checks'] if x['id']=='desktop-and-continuation-source-files')
        self.assertEqual(report['status'],'missing')
        self.assertEqual(check['parts']['verification-window']['missing'],[missing[0]])
        self.assertEqual(check['parts']['private-verified-finish']['missing'],[missing[1]])
        self.assertEqual(check['parts']['repository-cli']['status'],'present')
        self.assertFalse(check['tclTkRuntimeVerified'])

    def test_recipe_does_not_evaluate_dynamic_or_outside_paths(self):
        dynamic=b"def signature():\n files=compute_external_paths()\n"
        outside=b"def signature():\n files=('backend/../private.py',)\n"
        for value in (dynamic,outside):
            with self.subTest(value=value), mock.patch.object(d,'_small',return_value=value) as read:
                with self.assertRaises(ValueError):d._recipe_sources(Path('copy'))
                read.assert_called_once_with(Path('copy'),d._RECIPE_SOURCE,d._RECIPE_LIMIT)

    def test_reparse_rejected_at_lstat(self):
        with mock.patch('pathlib.Path.lstat',return_value=SimpleNamespace(st_mode=stat.S_IFDIR,
                        st_file_attributes=d._REPARSE)):
            with self.assertRaises(d._Unsafe):d._plain(Path('reparse'))
