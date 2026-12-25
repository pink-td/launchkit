import shutil
import unittest
from pathlib import Path

from tools.optional_display import qualify

NODE = shutil.which("node")


@unittest.skipUnless(NODE, "requires pinned local JS parser and Node")
class OptionalDisplay(unittest.TestCase):
    def check(self, body, *, lib="highlight.js", script="highlight.min.js", html_extra=""):
        html = (f"<script src='local.js'></script><!-- Optional syntax highlighting using {lib} -->"
                f"<script src='//cdnjs.cloudflare.com/ajax/libs/{lib.lower()}/11.8.0/{script}'></script>"
                + html_extra).encode()
        return qualify(html, "index.html", {"local.js": body.encode()}, node=str(Path(NODE).resolve()))

    def test_two_bounded_library_contracts(self):
        self.assertEqual(self.check("function update(){try{hljs.highlightElement(node)}catch(e){}}")["guardedCalls"], 1)
        self.assertEqual(self.check("try{Prism.highlightAll()}catch{}", lib="Prism", script="prism.min.js")["library"], "prism")

    def test_cannot_use_return_unguarded_or_alias(self):
        for text in ("hljs.highlightElement(node)", "try{return hljs.highlightAll()}catch{}",
                     "try{const x=hljs}catch{}", "try{window['hljs'].highlightAll()}catch{}",
                     "try{hljs.highlightAll()}catch(e){broken()}",
                     "async function f(){try{hljs.highlightAll()}catch{}}",
                     "try{hljs.highlightAll(); update()}catch{}",
                     "try{hljs.highlightAll()}catch{};import('./f.js')"):
            with self.subTest(text=text):
                self.assertIsNone(self.check(text))

    def test_reject_additional_external_script(self):
        self.assertIsNone(self.check("try{hljs.highlightAll()}catch{}",
                                    html_extra="<script src='https://third.invalid/script.js'></script>"))

    def test_inline_handlers_count_as_author_code(self):
        self.assertIsNone(self.check("try{hljs.highlightAll()}catch{}",
                                    html_extra="<button onclick='hljs.highlightAll()'>x</button>"))

    def test_reject_additional_external_stylesheet(self):
        self.assertIsNone(self.check("try{hljs.highlightAll()}catch{}",
                                    html_extra="<link rel='stylesheet' href='//third.invalid/theme.css'>"))
