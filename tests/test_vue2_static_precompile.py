"""Conservative static fixture tests, no services or arbitrary repository script."""
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
import json
import os
import sys
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/".runtime")]
from tools import vue2_static_precompile as V

SRC=("<!doctype html><html><head><title>Test</title><script src=\""+V.DECLARED+"\"></script></head>"
     "<body><div id=app><h2>{{title}}</h2><textarea v-model=\"note.text\"></textarea>"
     "<button @click=\"addNote\">Submit</button><p v-for=\"(note,index) in notes\">{{note.text}}</p></div>"
     "<script>var app = new Vue({el:'#app',data:{title:'hello',note:{text:''},notes:[]},methods:{addNote(){}}});"
     "</script></body></html>")
EXP="with(this){return _c('div',[_v(_s(title)),_l((notes),function(note,index){return _c('p',[_v(_s(note.text))])})],2)}"


def plan_source(src):
    b=src.encode()
    return V.plan(b,source_sha256=sha256(b).hexdigest())


@unittest.skipUnless(os.name=="nt" and (ROOT/"node_modules/typescript/lib/typescript.js").is_file(),
                     "uses the existing pinned Windows parser")
class VuePlanner(unittest.TestCase):
    def test_exact_unique_root_binding_and_bytes(self):
        text=SRC.replace("<title>Test</title>","<title>旅程🚩</title>").replace(
            "var app =","/* 🚩 */ var app =")
        p=plan_source(text)
        self.assertEqual(p.root,"app")
        self.assertEqual(p.html[p.script_at:p.script_at+len(p.script)],p.script)
        self.assertEqual(p.html[p.lib_at:p.lib_at+len(V.DECLARED)],V.DECLARED.encode())
        self.assertEqual(p.script[p.insert-1:p.insert],b"{")
        self.assertIn("{{note.text}}",p.template)

    def test_unknown_versions_and_templates_refuse(self):
        mutations=[
            SRC.replace("2.6.14","2.5.16"), SRC.replace("2.6.14","latest"),
            SRC.replace(V.DECLARED,"https://else.invalid/vue.js"),
            SRC.replace("<div id=app>","<div id=app><p id=app>duplicate</p>"),
            SRC.replace("el:'#app'","el:'#wrong'"),
            SRC.replace("el:'#app'","el:'#app',render(){return document.body}"),
            SRC.replace("new Vue(","window.Vue("),
            SRC.replace("{{title}}","{{note.constructor}}"),
            SRC.replace("{{title}}","{{Math.random()}}"),
            SRC.replace("{{title}}","{{otherData}}"),
            SRC.replace('v-model="note.text"','v-model="note.text.constructor"'),
            SRC.replace('@click="addNote"','@click="addNote(window)"'),
            SRC.replace('@click="addNote"','@click="otherMethod"'),
            SRC.replace('@click="addNote"','@click.once="addNote"'),
            SRC.replace("<h2>","<h2 v-html='note.text'>"),
            SRC.replace("<h2>","<h2 :class='note.text'>"),
            SRC.replace("<h2>","<h2 onclick='console.log(1)'>"),
            SRC.replace("<h2>","<h2 href='https://else.invalid'>"),
            SRC.replace("<h2>","<h2><script>window.foo=1</script>"),
            SRC.replace("</h2>","</h3>"),
            SRC.replace("<body>","<body><base href='https://else.invalid'>"), 
            SRC.replace("<body>","<body><meta http-equiv='Refresh ' content='0; url=https://else.invalid'>"),
            SRC.replace("<body>","<body onload='test()'>"),
            SRC.replace("<h2>{{title}}</h2>","<p><div>{{title}}</div></p>"),
            SRC.replace("<textarea v-model=\"note.text\"></textarea>","<textarea v-model=\"note.text\"><p>hidden</p></textarea>"),
            SRC.replace("<button @click=\"addNote\">Submit</button>","<button @click=\"addNote\"><div>Submit</div></button>"),
            SRC.replace("<p v-for=\"(note,index) in notes\">{{note.text}}</p>","<li v-for=\"(note,index) in notes\">{{note.text}}</li>"),

        ]
        for i,src in enumerate(mutations):
            with self.subTest(case=i),self.assertRaises(V.Rejected):plan_source(src)

    def test_parse_generated_statements_and_preserve_original_options(self):
        p=plan_source(SRC)
        def add(render):
            return p.script[:p.insert]+("render:function(){"+render+"},staticRenderFns:[],").encode()+p.script[p.insert:]
        assert V._ast(p.script,root=p.root,projected=add(EXP))["ok"]
        for projected in (add(EXP).replace(b"title:'hello'",b"title:'other'"),
                          add(EXP.replace("_s(title)","_s(document.body)")),
                          add(EXP.replace("_s(title)","_s(fetch('http://else.invalid'))")),
                          add(EXP.replace("_s(title)","_s(note.constructor)")),
                          add(EXP.replace("_s(title)","_s(missing)")),
                          add(EXP[:-1])):
            with self.subTest(projected=projected), self.assertRaises(V.Rejected):
                V._ast(p.script,root=p.root,projected=projected)

    def test_forged_template_never_reaches_the_compiler_context(self):
        from unittest.mock import Mock
        pending=plan_source(SRC)
        browser=Mock()
        with self.assertRaisesRegex(V.Rejected,"plan_required"):
            V.compile_original(browser,replace(pending,template="<script>test()</script>"),{})
        browser.new_context.assert_not_called()

    def test_weakened_csp_refuses_before_browser_start(self):
        from unittest.mock import Mock
        from tools.offline_trial import HEADERS
        pending=plan_source(SRC)
        browser=Mock()
        with patch.dict(HEADERS,{"content-security-policy":HEADERS["content-security-policy"]+" 'unsafe-eval'"}):
            with self.assertRaisesRegex(V.Rejected,"policy_changed"):
                V.compile_original(browser,pending,{})
        browser.new_context.assert_not_called()

    def test_compiler_never_accepts_diagnostics_or_policy_events(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        pending=plan_source(SRC)
        for fault in ("diagnostics","policy"):
            with self.subTest(fault=fault):
                payload=dict(raw=dict(render=EXP,staticRenderFns=[],errors=[],tips=[]),policy=[])
                if fault=="diagnostics":payload["raw"]["errors"]=["real template error"]
                else:payload["policy"]=[["eval","script-src"]]
                browser,ctx,page=Mock(),Mock(),Mock()
                browser.new_context.return_value=ctx
                ctx.new_page.return_value=page
                def goto(url,**_):
                    page.url=url
                    for path in ("/index.html","/compiler.js"):
                        event=Mock()
                        event.request=SimpleNamespace(url=V.ORIGIN+"/__launchkit_vue2_compile"+path,method="GET")
                        ctx.route.call_args.args[1](event)
                page.goto.side_effect=goto
                page.locator.return_value.filter.return_value.text_content.return_value=json.dumps(payload)
                with patch.object(V,"_compiler_program",return_value=b"// harmless fixture"), patch(
                        "tools.offline_browser_capabilities.install_disabled_capabilities"), patch.object(V,"_project") as project:
                    with self.assertRaisesRegex(V.Rejected,"diagnostics|policy"):
                        V.compile_original(browser,pending,{})
                    project.assert_not_called()
                ctx.close.assert_called_once()

    def test_compiler_rejects_unverified_members_without_running_a_browser(self):
        with self.assertRaisesRegex(V.Rejected,"members"):
            V._compiler_program({name:b"not an admitted package" for name in V.PACKAGES})
        with self.assertRaisesRegex(V.Rejected,"integrity"):
            V.verified_member("vue",{"name":"vue","version":"2.6.14","dist":{}},b"junk")
        with self.assertRaisesRegex(V.Rejected,"integrity"):
            V.plan(SRC.encode(),source_sha256="0"*64)


if __name__=="__main__":
    unittest.main()
