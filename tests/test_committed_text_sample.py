import unittest
from unittest.mock import patch

from tools import committed_text_sample as A


HTML = ("<!doctype html><title>Word Counter</title><h1>Text statistics</h1>"
        '<textarea id="entry" placeholder="Start typing here or paste your text\u2026">\r\n'
        "An ordinary example article has a few words &amp; sentences.</textarea>").encode()


class Page:
    url="https://preview.invalid/index.html"
    def __init__(self,bad_before=False,bad_after=False):
        self.bad_before=bad_before
        self.bad_after=bad_after
        self.calls=[]
        self.current=None
    def locator(self,_):return self
    def count(self):return 1
    def element_handle(self,**_):return self
    def dispose(self):pass
    def evaluate(self,_,p):
        if not p['after']:
            return None if self.bad_before or (self.current is not None and self.current not in (p['original'],p['alternate'])) else 12
        return 12
    def wait_for_timeout(self,_):pass
    def fill(self,value,**_):self.calls.append(value)


class CommittedTests(unittest.TestCase):
    def test_default_is_canonical_and_no_text_in_receipt(self):
        self.assertEqual(A._example(HTML)[2],"An ordinary example article has a few words & sentences.")
        self.assertIsNotNone(A._example(HTML.replace('\u2026'.encode(),b'...')))
        with patch.object(A,'_observe',lambda p:dict(stamp=12,input={'key':'id:entry','value':''},
                metrics=[{'value':'0'},{'value':'1' if p.bad_after else '0'}])):
            p=Page();r=A.prepare(p,HTML)
            self.assertEqual(p.calls,[''])
            self.assertTrue(r['defaultCleared'] and r['readoutReset'])
            self.assertNotIn('ordinary',str(r))
            p=Page(bad_before=True)
            self.assertIsNone(A.prepare(p,HTML));self.assertFalse(p.calls)
            with self.assertRaises(A.CommittedSampleRejected):
                A.prepare(Page(bad_after=True),HTML)
        for altered in (HTML.replace(b'ordinary example',b'account foo@example.com'),
                        HTML.replace(b'id="entry"',b'id="entry" id="other"'),
                        HTML.replace(b'an ordinary',b'an ordinary')+b'<textarea></textarea>',
                        HTML.replace(b'example article',b'example <b>article</b>'),
                        HTML.replace(b'<textarea', b'<form><textarea')+b'</form>'):
            self.assertIsNone(A._example(altered))


    def test_inline_runtime_requires_unique_direct_native_binding(self):
        author='The author provides a deliberately ordinary\nsample paragraph here.'
        tick=chr(96)
        approved=("const editor=document.getElementById('entry');\n"
                  "const sampleText="+tick+author+tick+";\n"
                  "editor.value=sampleText;\n")
        def source(script,attrs=''):
            return HTML+('<script '+attrs+'>'+script+'</script>').encode()
        self.assertEqual(A._example(source(approved))[3],author)
        helpers="function clearText(){editor.value='';} function loadExample(){editor.value=sampleText;}"
        self.assertEqual(A._example(source(approved+helpers))[3],author)
        self.assertIsNone(A._example(source(approved+helpers+helpers))[3])
        for case in (source('//'+approved.replace('\n',' ')),
                     source("const decoy="+repr(approved.replace('\n',' '))+";"),
                     source(approved,'src="/remote.js"'),
                     source(approved.replace("'entry'","'other'")),
                     source(approved.replace(author,author+' $'+'{extra}')),
                     source(approved+"editor.value=dynamic;"),
                     source(approved+"function change(){editor.value=dynamic;}"),
                     source(approved+"function mutate(){editor.defaultValue=sampleText;}"),
                     source(approved+"function mutate(){editor.value+='';}"),
                     source(approved+"editor.value=sampleText;"),
                     source(approved+"const exampleText="+tick+author+tick+";")):
            self.assertIsNone(A._example(case)[3])
        with patch.object(A,'_observe',lambda p:dict(stamp=12,input={'key':'id:entry','value':''},
                metrics=[{'value':'0'},{'value':'0'}])):
            good=Page();good.current=author
            self.assertTrue(A.prepare(good,source(approved))['defaultCleared'])
            bad=Page();bad.current='Unknown runtime draft never authorized.'
            self.assertIsNone(A.prepare(bad,source(approved)))
            self.assertEqual(bad.calls,[])
