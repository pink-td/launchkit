import os
import unittest
from tools import native_fragment_palette as proof
from tools.numeric_panel_transport import Rejected


def fixture(mode='normal',shift=0,layout='sections'):
    tones=['#904626','#1646b0','#61931a','#343584','#7f244c','#588a93']
    colors=tones[shift:]+tones[:shift]
    if layout=='sections':
        controls='<label>Colors<input type="range" min="3" max="10" value="5"></label>'
        button='<button>Generate Palette <kbd>Space</kbd></button>'
        group='<section><h2>Palette</h2><div id="strip"></div><div id="details"></div></section>'
    else:
        controls='<div><label>Palette count</label><input type="range" min="2" max="8" value="5"></div>'
        button='<button>Generate</button>'
        group='<article><h3>Color Palette</h3><ol id="strip"></ol><ul id="details"></ul></article>'
    side=("fetch('/other.json').catch(()=>{});" if mode=='request' else
          "window.open('about:blank');" if mode=='popup' else
          "history.replaceState(null,'','?view=wide'+location.hash);" if mode=='query' else '')
    texture="""
<style>
main{font:20px Arial;width:1000px;padding:20px}
#strip,#details{display:flex;gap:12px; padding:0;list-style:none}
#strip div{width:146px;height:76px}
#details div.item{background:#eef0f4;width:142px;border:1px solid #aaa;padding:4px}
#details div.paint{width:132px;height:40px}
#details code,#details span{display:block;color:#111;padding:3px;font:13px monospace}
</style>
"""
    script=f"""
const color={colors!r};
const bar=document.querySelector('#strip'), detail=document.querySelector('#details'), slider=document.querySelector('input');
function draw(n){{
 bar.textContent=detail.textContent='';
 for(const x of color.slice(0,n)){{
   const r=x.slice(1).match(/../g).map(a=>parseInt(a,16));
   const cell=document.createElement('div');cell.style.backgroundColor=x;bar.append(cell);
   const chip=document.createElement('div');chip.className='item';
   chip.innerHTML='<div class="paint" style="background:'+x+'"></div><code>'+x+'</code><span>rgb('+r.join(', ')+')</span>';
   detail.append(chip);
 }}
 const names=color.slice(0,n).map(x=>x.slice(1));
 if('{mode}'==='wrong-order')names.reverse();
 if('{mode}'==='wrong-hex')names[0]='ffffff';
 if('{mode}'==='non-color')names[0]='extra';
 history.replaceState(null,'','#'+names.join('-'));
}}
draw(5);
const action=document.querySelector('button');
action.onclick=()=>{{draw(+slider.value);{side}}};
if('{mode}'==='hover-commit')action.onmouseenter=()=>draw(+slider.value);
"""
    return f'<main>{controls}{button}{group}</main>{texture}<script>{script}</script>'


@unittest.skipUnless(os.name=='nt','Windows isolated Edge fixture')
class NativeFragmentPalette(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        pw=sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,
          args=['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND',
                '--proxy-server=http://preview-deny.invalid:9','--proxy-bypass-list=<-loopback>'])
        cls.addClassCleanup(cls.browser.close)

    def do(self,control=False,mode='normal',shift=0,layout='sections',only_candidates=False):
        with self.browser.new_context(viewport={'width':1600,'height':1000},offline=True,permissions=[],
                                      accept_downloads=False,service_workers='block') as ctx:
            url='https://preview.invalid/index.html'
            source=fixture(mode,shift,layout)
            ctx.route('**/*',lambda r:r.fulfill(status=200,content_type='text/html',body=source)
                      if r.request.url==url and r.request.resource_type=='document' else r.abort())
            ctx.route_web_socket('**/*',lambda s:s.close())
            page=ctx.new_page()
            page.goto(url)
            rows=proof.candidate_rows(page)
            if only_candidates:return rows
            self.assertEqual(len(rows),1)
            return proof.perform(page,rows[0],proof.PROBE,control=control),rows[0]

    def test_counted_resize_from_same_document_in_two_cold_contexts(self):
        for layout in ('sections','lists'):
            with self.subTest(layout=layout):
                negative,row=self.do(True,layout=layout)
                one,_=self.do(False,shift=1,layout=layout)
                two,_=self.do(False,shift=0,layout=layout)
                plan=[dict(op=proof.OP,value=proof.PROBE,row=row)]
                outcome,pixels=proof.verify(negative,one,two,plan)
                self.assertTrue(outcome)
                self.assertGreaterEqual(pixels,18)
                self.assertEqual(outcome['matched'],['4 colors'])
                self.assertEqual(len(outcome['surface']['witnesses']),4)
                self.assertEqual(proof.verify(negative,one,one,plan),(None,0))

    def test_wrong_or_noncolor_fragment_cannot_bind(self):
        for mode in ('wrong-order','wrong-hex','non-color'):
            with self.subTest(mode=mode):
                self.assertEqual(self.do(mode=mode,only_candidates=True),[])

    def test_query_popup_request_and_hover_commit_are_not_supported(self):
        for mode in ('query','popup','request','hover-commit'):
            with self.subTest(mode=mode),self.assertRaises(Rejected):
                self.do(control=mode=='hover-commit',mode=mode)


if __name__=='__main__':
    unittest.main()
