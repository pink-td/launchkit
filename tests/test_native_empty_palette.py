import os
import unittest

from tools import native_empty_palette as tool
from tools.numeric_panel_transport import Rejected


def fixture(seed,kind='native',style='different'):
    background=['#b02763','#1a6770','#5c39c3','#672f17','#0c534e','#784f00','#a91318','#103faa']
    colors=background[seed:]+background[:seed]
    script=f"""
let colors={colors!r}, input=document.querySelector('input'),
 space=document.querySelector('[aria-label="Generated palette"]');
const draw=()=>{{ const z=Number(input.value)||5; let n={('5' if kind=='fixed' else 'z')};
 for(let i=0;i<n;i++){{
   const cell=document.createElement('div'), text=document.createElement('span');
   text.innerText=colors[i];cell.style.backgroundColor={('colors[(i+1)%8]' if kind=='mismatch' else 'colors[i]')};
   cell.appendChild(text);space.appendChild(cell);
 }}
}};
const button=document.querySelector('button');
button.onclick=draw;
{('button.onmouseenter=draw;' if kind=='hover' else '')}
{('draw();' if kind=='preexisting' else '')}
"""
    tag='section' if style=='different' else 'div'
    field=(f'<label>Number of colors <input type="number" min="1" max="20"></label>' if style=='different'
           else '<input type="number" placeholder="Enter number of colours" min="1" max="20">')
    return f"""<!doctype html><style>
html {{ font:20px Arial; }} {tag} {{width:1170px;padding:12px;}}
[aria-label="Generated palette"] {{ display:flex;gap:12px;margin:20px 0; }}
[aria-label="Generated palette"] > div {{width:150px;height:126px;display:grid;place-items:center;}}
span {{ color:white;font:bold 20px Arial; }} button {{ font:20px Arial; margin-left:18px; }}
</style><{tag}><h1>Colour Palette Generator</h1><div>{field}<button>Generate Colour</button></div>
<div aria-label="Generated palette"></div></{tag}><script>{script}</script>"""


@unittest.skipUnless(os.name=='nt','Windows isolated Edge test')
class EmptyPalette(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        pw=sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,
           args=['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND',
                 '--proxy-server=http://preview-deny.invalid:9','--proxy-bypass-list=<-loopback>'])
        cls.addClassCleanup(cls.browser.close)

    def session(self,probe,seed=0,control=False,kind='native',style='different',restore=False):
        with self.browser.new_context(viewport={'width':1600,'height':1000},offline=True,
                                      permissions=[],accept_downloads=False,service_workers='block') as ctx:
            url='https://preview.invalid/index.html'
            source=fixture(seed,kind,style)
            ctx.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html',body=source)
                if route.request.url==url and route.request.resource_type=='document' else route.abort())
            ctx.route_web_socket('**/*',lambda conn:conn.close())
            page=ctx.new_page()
            page.goto(url)
            found=tool.candidate_rows(page)
            if not found:
                raise Rejected('fixture_no_candidate')
            if restore:
                from tools import narrative_capture as n, offline_trial as gate
                candidate=found[0]
                plan=[p for p in gate.plans(gate.available_controls(page))
                      if p[0]['op']==tool.OP]
                self.assertEqual(len(plan),1)
                specs=n.checked_specs(n.to_specs(plan[0]))
                spec=specs[0]
                self.assertTrue(n.matches(candidate,spec))
                bound,locator=n.restore_step(page,spec)
                self.assertEqual(bound,candidate)
                self.assertIsNone(locator)  # The module binds its own physical controls.
                self.assertFalse(n.matches({k:v for k,v in candidate.items() if k!='hint'},spec))
                for wrong in (dict(spec,emptyPaletteKey='id:unrelated'),dict(spec,id='id:other-button')):
                    with self.assertRaisesRegex(n.Stop,'previously_verified_control_no_longer_visible'):
                        n.restore_step(page,wrong)
                with self.assertRaisesRegex(n.Stop,'action_not_in_offline_native_policy'):
                    n.restore_step(page,dict(spec,probe='palette:unapproved'))
                return
            return tool.perform(page,found[0],probe,control=control),found[0]

    def test_native_count_and_actual_different_paints_in_two_cold_replays(self):
        for probe,n,style in (('palette:count-four',4,'original'),('palette:count-six',6,'different')):
            with self.subTest(probe=probe):
                negative,row=self.session(probe,control=True,style=style)
                one,_=self.session(probe,0,style=style)
                two,_=self.session(probe,2,style=style)
                self.assertNotEqual([e['rgb'] for e in one['final']['entries']],
                                    [e['rgb'] for e in two['final']['entries']])
                plan=[{'op':tool.OP,'value':probe,'row':row}]
                outcome,pixels=tool.verify(negative,one,two,plan)
                self.assertIsNotNone(outcome)
                self.assertGreater(pixels,50)
                self.assertEqual(outcome['matched'],[f'{n} colors'])
                self.assertEqual(len(outcome['surface']['witnesses']),n)
                self.assertTrue(outcome['surface']['hoverStayedEmpty'])
                self.assertEqual(tool.verify(negative,one,one,plan),(None,0))

    def test_recording_rebinds_exact_candidate_and_rejects_misbound_controls(self):
        self.session('palette:count-four',restore=True)

    def test_preexisting_wrong_count_mismatched_hex_and_hover_mutation_reject(self):
        for kind,control in (('fixed',False),('mismatch',False),('hover',True),('preexisting',False)):
            with self.subTest(kind=kind),self.assertRaises(Rejected):
                self.session('palette:count-four',0,control,kind)


if __name__=='__main__':
    unittest.main()
