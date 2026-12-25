import os
import unittest

from tools import paired_csv_numeric_result as proof


def html(changed=('Lattice 31','Difference','18.00','47.00','+29.00'),
         stable=('Stable 72','Match','12.00','12.00','+0.00'),
         headers=('Key','Status','Value (A)','Value (B)','Value (Diff)'),*,
         duplicate=False):
    cells=lambda tag,items: ''.join(f'<{tag}>{v}</{tag}>' for v in items)
    table='<table><thead><tr>'+cells('th',headers)+'</tr></thead><tbody><tr>'+cells('td',changed)
    table+='</tr><tr>'+cells('td',stable)+'</tr></tbody></table>'
    return '<div style="height:1100px"></div>'+table+(table if duplicate else '')


@unittest.skipUnless(os.name=='nt','Windows isolation test')
class NumericNativeResult(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from playwright.sync_api import sync_playwright
        cls.pw=sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser=cls.pw.chromium.launch(channel='msedge',headless=True,chromium_sandbox=True,
            args=['--disable-background-networking','--host-resolver-rules=MAP * ~NOTFOUND',
                  '--proxy-server=http://preview-deny.invalid:9','--proxy-bypass-list=<-loopback>'])
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        ctx=self.browser.new_context(viewport={'width':1000,'height':700},offline=True,
                                     permissions=[],service_workers='block',accept_downloads=False)
        self.addCleanup(ctx.close)
        address='https://preview.invalid/index.html'
        def route(r):
            if r.request.resource_type=='document' and r.request.url==address:
                return r.fulfill(status=200,content_type='text/html',body='<!doctype html><title>Numeric fixture</title>',
                    headers={'content-security-policy':"default-src 'none'; style-src 'unsafe-inline'; connect-src 'none'; worker-src 'none'"})
            return r.abort()
        ctx.route('**/*',route)
        ctx.route_web_socket('**/*',lambda socket:socket.close())
        self.page=ctx.new_page()
        self.page.goto(address,wait_until='domcontentloaded')

    def test_same_rows_amounts_headings_and_glyphs_below_fold(self):
        self.page.set_content(html())
        result=proof.observe(self.page)
        self.assertIsNotNone(result)
        self.assertEqual(result['changed']['cells']['delta']['text'],'+29.00')
        self.assertEqual(result['stable']['cells']['delta']['text'],'+0.00')
        self.assertGreater(result['resultROI'][1],700)
        self.assertEqual(len(result['witnessBoxes']),15)
        self.assertGreater(result['changed']['cells']['before']['boxes'][0][2],5)

    def test_rejects_wrong_direction_wrong_key_non_numeric_and_wrong_stable(self):
        variants=(html(changed=('Lattice 31','Difference','47','18','-29')),
                  html(changed=('Lattice 31','Difference','18','47','-29')),
                  html(changed=('Lattice 30','Difference','18','47','29')),
                  html(changed=('Lattice 31','Difference','18.0 apples','47','29')),
                  html(changed=('Lattice 31','Difference','18,00','47,00','29,00')),
                  html(stable=('Stable 72','Match','12','13','0')),
                  html(headers=('Key','Status','Value (B)','Value (A)','Value (Diff)')),
                  html(headers=('Key','Status','Value (A)','Value (A)','Value (Diff)')),
                  html(duplicate=True))
        for i,source in enumerate(variants):
            with self.subTest(i=i):
                self.page.set_content(source)
                self.assertIsNone(proof.observe(self.page))


if __name__=='__main__':
    unittest.main()
