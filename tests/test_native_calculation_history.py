import copy
import os
import unittest

from tools import native_calculation_history as calc
from tools.numeric_panel_transport import Rejected


def html(structure,operation='valid',old=''):
    buttons=''.join(f'<button type="button" data-k="{v}">{v}</button>' for v in '0123456789+=')
    if structure=='compact':
        panel=f'<section><label for="formula">Expression</label><input id="formula"><output id="reading">0</output><div>{buttons}</div></section>'
        hist=f'<section><h2>History</h2><ol id="history">{old}</ol></section>'
        line="li.innerHTML='<button type=button>'+v+'</button><button type=button>= '+sum+'</button>';"
    else:
        panel=f'<div><input aria-label="Arithmetic expression" id="formula"><div aria-live="polite" id="reading">0</div><div>{buttons}</div><label>Precision<select><option>Standard</option></select></label></div>'
        hist=f'<article><header><h3>Recent calculations</h3></header><ul id="history">{old}</ul></article>'
        line="li.innerHTML='<span>'+v+'</span><output>'+sum+'</output>';"
    if operation=='split':
        line="li.innerHTML='<span>'+v+'</span>';const second=document.createElement('li');second.innerHTML='<output>'+sum+'</output>';history.append(second);"
    commit="out.textContent=sum;const li=document.createElement('li');"+line+"history.prepend(li);"
    if operation=='fake':
        commit="out.textContent=sum;"
    style="""main{width:1400px;padding:10px;font:24px Arial;color:#111}
    .layout{display:grid;grid-template-columns:560px 410px;gap:25px}
    input,output,#reading{display:block;width:390px;height:36px;font:24px Arial}
    button{min-width:55px;height:44px;font:22px Arial}button[data-k="="]{width:420px}
    li{display:flex;gap:65px;height:54px;align-items:center}li > *{font:bold 26px Arial}
    ol,ul{min-height:120px;background:#f7f8fa;padding:15px 35px}
    button[data-k="="]:hover{filter:brightness(1.07)}"""
    script=r"""const input=document.querySelector('#formula'),out=document.querySelector('#reading'),
      history=document.querySelector('#history');
      const compute=v=>{if(!/^\d\+\d$/.test(v))return null;return (+v[0])+(+v[2]);};
      for(const button of document.querySelectorAll('button[data-k]'))button.onclick=()=>{
        const t=button.dataset.k;
        if(t!=='='){input.value+=t;const v=input.value, s=compute(v);out.textContent=s===null?(v.endsWith('+')?'':v):'= '+s;return;}
        const v=input.value,sum=compute(v); if(sum===null)return;
        """+commit+"""};"""
    if operation=='hover_commits':
        script+="const eq=Array.from(document.querySelectorAll('button')).find(b=>b.dataset.k==='=');eq.onmouseenter=()=>eq.click();"
    return '<!doctype html><style>'+style+'</style><main><h1>Basic Calculator</h1><div class="layout">'+panel+hist+'</div></main><script>'+script+'</script>'


@unittest.skipUnless(os.name=='nt','Windows isolated Edge fixture')
class CalculationHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        pw=sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        cls.browser=pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,
            args=['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND',
                  '--proxy-server=http://preview-deny.invalid:9','--proxy-bypass-list=<-loopback>'])
        cls.addClassCleanup(cls.browser.close)

    def case(self,structure,probe,negative=False,operation='valid',old=''):
        with self.browser.new_context(viewport={'width':1600,'height':1000},offline=True,
             accept_downloads=False,permissions=[],service_workers='block') as ctx:
            url='https://preview.invalid/calculator.html'
            ctx.route('**/*',lambda r:r.fulfill(status=200,content_type='text/html',
                body=html(structure,operation,old)) if r.request.url==url and r.request.resource_type=='document' else r.abort())
            ctx.route_web_socket('**/*',lambda ws:ws.close())
            page=ctx.new_page()
            page.goto(url)
            rows=calc.candidate_rows(page)
            self.assertEqual(len(rows),1)
            return calc.perform(page,rows[0],probe,control=negative),rows[0]

    def test_independent_replays_two_native_layouts_two_different_sums(self):
        for structure,probe,want in (('compact','calculation:add',['2+3','5']),
                                     ('split','calculation:contrast',['7+4','11'])):
            with self.subTest(structure=structure):
                n,row=self.case(structure,probe,negative=True)
                one,_=self.case(structure,probe)
                two,_=self.case(structure,probe)
                plan=[{'op':calc.OP,'value':probe,'row':row}]
                proof,pixels=calc.verify(n,one,two,plan)
                self.assertIsNotNone(proof)
                self.assertEqual([want[-1]],proof['matched'])
                self.assertEqual(want[0],proof['surface']['operation'])
                self.assertGreater(pixels,20)
                self.assertTrue(proof['surface']['hoverKeptHistory'])
                self.assertEqual(len(proof['surface']['witnesses']),2)
                self.assertEqual(calc.verify(n,one,one,plan),(None,0))
                fake=copy.deepcopy(two)
                fake['frames']=one['frames']
                self.assertEqual(calc.verify(n,one,fake,plan),(None,0))

    def test_fake_result_wrong_row_hover_commits_and_preexisting_value_are_rejected(self):
        cases=[('fake',False,''),('split',False,''),('hover_commits',True,''),
               ('valid',False,'<li><span>1+4</span><output>5</output></li>')]
        for operation,negative,old in cases:
            with self.subTest(operation=operation,old=old),self.assertRaises(Rejected):
                self.case('compact','calculation:add',negative,operation,old)


if __name__=='__main__':
    unittest.main()



class ContrastBinding(unittest.TestCase):
    def test_a_second_history_needs_a_separate_same_scope_capture(self):
        surfaces=[]
        evidence=[]
        for i,(probe,(expr,value)) in enumerate(calc.PROBES.items()):
            s=dict(kind=calc.KIND,scope=calc.SCOPE,key='id:calculator',historyKey='id:history',
                   initialSig='b'*64,afterSig=str(i+1)*64,beforeSig=str(i+2)*64,
                   independentPositiveReplays=2,hoverKeptHistory=True,probe=probe,operation=expr,value=value)
            surfaces.append(s)
            evidence.append(dict(entry='index.html',matched=[value],previewReplay={'bound':True},
                                 sha256=str(i+4)*64,surface=s))
        trial={'evidence':evidence}
        self.assertTrue(calc.paired_source_evidence(trial,surfaces[0]))
        other=dict(evidence[1],sha256=evidence[0]['sha256'])
        self.assertFalse(calc.paired_source_evidence({'evidence':[evidence[0],other]},surfaces[0]))
        other=dict(evidence[1],entry='example.html')
        self.assertFalse(calc.paired_source_evidence({'evidence':[evidence[0],other]},surfaces[0]))
        self.assertFalse(calc.paired_source_evidence({'evidence':[evidence[0]]},surfaces[0]))
