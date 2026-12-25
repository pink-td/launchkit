from unittest import TestCase, mock
from hashlib import sha256

from tools import classic_tailwind_projection as project


CDN=b'<script src="https://cdn.tailwindcss.com"></script>'
CONFIG=b'<script>tailwind.config = {theme:{extend:{colors:{accent:"#123456"}}}};</script>'
APP=b'<script src="./src/app.js" defer></script>'
PANEL=b'<main class="grid"><h1>Untouched</h1></main>'
CSS=b'.grid{display:grid}'


def wrap(head,body=PANEL):
    return b'<!doctype html><html><head>'+head+b'</head><body>'+body+b'</body></html>'


class Project(TestCase):
    def test_replaces_only_transport_and_accepted_literal(self):
        theme=dict(theme={'colors':{'accent':'#123456'}},darkMode='class',
                   safelist=['hidden'],configCodeExecuted=False,unresolved=[])
        facts=dict(classes=['grid','flex'],projectCodeExecuted=False,unresolved=[])
        result=dict(version='3.4.19',outputSha256=sha256(CSS).hexdigest(),
                    projectConfigExecuted=False,projectScriptsExecuted=False,projectPluginsLoaded=False)
        reader=mock.Mock(return_value=b'const item = "<div class=\\"flex\\"></div>";')
        with mock.patch.object(project.tailwind_class_facts,'extract',return_value=facts) as classify, \
             mock.patch.object(project.tailwind_theme_facts,'extract_theme',return_value=theme) as parse, \
             mock.patch.object(project.offline_tailwind,'compile_tailwind',return_value=(CSS,result)) as compile_:
            value=project.project('pages/index.html',wrap(CDN+CONFIG+APP),reader)
        reader.assert_called_once_with('pages/src/app.js')
        self.assertTrue(parse.call_args.args[0].startswith(b'module.exports = {'))
        self.assertEqual(classify.call_args.args[0],wrap(APP))
        self.assertEqual(value['html'],wrap(('<link rel="stylesheet" href="./'+value['cssName']+'">').encode()+APP))
        self.assertEqual(value['cssPath'],'pages/'+value['cssName'])
        self.assertFalse(value['receipt']['originalTransportFetched'])
        compile_.assert_called_once_with(project.DIRECTIVES,['flex','grid','hidden'],
                                         theme=theme['theme'],dark_mode='class')

    def test_rejects_unpinned_executables_queries_and_paths_before_any_read(self):
        unsafe=[CDN.replace(b'.com"',b'.com?plugins=forms"'),
                CDN.replace(b'</script>',b'alert(1)</script>'),
                CDN+CDN,CDN+b'<script src="../outside.js"></script>',
                CDN+b'<script src="%2e%2e/x.js"></script>',
                CDN+b'<script src="app.js" type="module"></script>',
                CDN+b'<script>window.business()</script>',
                CDN+b'<style type="text/tailwindcss">@apply flex;</style>']
        for head in unsafe:
            reader=mock.Mock()
            with self.assertRaises(project.ProjectionRefused):project.project('index.html',wrap(head),reader)
            reader.assert_not_called()

    def test_literal_parser_and_class_unknown_stop_before_compiler(self):
        with mock.patch.object(project.tailwind_theme_facts,'extract_theme',return_value={'unresolved':['theme_nonliteral_value']}),\
             mock.patch.object(project.offline_tailwind,'compile_tailwind') as compiler:
            with self.assertRaisesRegex(project.ProjectionRefused,'theme_nonliteral_value'):
                project.project('index.html',wrap(CDN+b'<script>tailwind.config = {plugins: load()};</script>'),mock.Mock())
            compiler.assert_not_called()
        with mock.patch.object(project.tailwind_class_facts,'extract',return_value={'unresolved':[{'reason':'class_dynamic_value'}]}),\
             mock.patch.object(project.offline_tailwind,'compile_tailwind') as compiler:
            with self.assertRaisesRegex(project.ProjectionRefused,'class_dynamic_value'):
                project.project('index.html',wrap(CDN+APP),mock.Mock(return_value=b'const a=classNames(state)'))
            compiler.assert_not_called()

    def test_compiler_refusal_propagates_as_fixed_reason(self):
        facts=dict(classes=['grid'],projectCodeExecuted=False,unresolved=[])
        with mock.patch.object(project.tailwind_class_facts,'extract',return_value=facts),\
             mock.patch.object(project.offline_tailwind,'compile_tailwind',
                               side_effect=project.offline_tailwind.Refuse('tailwind_compiler_hash_mismatch')):
            with self.assertRaisesRegex(project.ProjectionRefused,'tailwind_compiler_hash_mismatch'):
                project.project('index.html',wrap(CDN),mock.Mock())



class BrowserArchiveAsset(TestCase):
    def snapshot(self, *, collision=False):
        from io import BytesIO
        from zipfile import ZipFile
        from tools.offline_trial import Snapshot
        z=BytesIO()
        rev="a"*40
        leaf="__studio_tailwind_classic_"+sha256(CSS).hexdigest()[:20]+".css"
        with ZipFile(z,"w") as output:
            output.writestr("tool-"+rev+"/index.html",wrap(CDN))
            output.writestr("tool-"+rev+"/other.html",wrap(b""))
            output.writestr("tool-"+rev+"/style.css",b".note{margin:2px}")
            if collision:output.writestr("tool-"+rev+"/"+leaf.upper(),CSS)
        snap=Snapshot(z,"owner/tool",rev)
        self.addCleanup(snap.z.close)
        return snap,leaf

    def test_only_hash_bound_style_of_this_entry_is_routable(self):
        s,path=self.snapshot()
        facts=dict(classes=["grid"],projectCodeExecuted=False,unresolved=[])
        result=dict(version="3.4.19",outputSha256=sha256(CSS).hexdigest(),
                    projectConfigExecuted=False,projectScriptsExecuted=False,projectPluginsLoaded=False)
        self.assertIsNone(s.route_asset("index.html",path))
        with mock.patch.object(project.tailwind_class_facts,"extract",return_value=facts), \
             mock.patch.object(project.offline_tailwind,"compile_tailwind",return_value=(CSS,result)):
            self.assertIsNone(s.references("index.html"))
        self.assertEqual(s.route_asset("index.html",path),path)
        self.assertEqual(s.content_type(path,"index.html"),"text/css")
        self.assertEqual(s.read(path,"index.html"),CSS)
        self.assertEqual(s.route_asset("index.html","style.css"),"style.css")
        for route in ("pages/"+path,path.upper(),path.replace(".css",".js")):
            self.assertIsNone(s.route_asset("index.html",route))
        self.assertIsNone(s.route_asset("other.html",path))
        s.generated["index.html"][path]=CSS+b" changed"
        self.assertIsNone(s.route_asset("index.html",path))
        other,_=self.snapshot(collision=True)
        self.assertIsNone(other.route_asset("index.html",path.upper()))
