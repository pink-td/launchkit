import unittest

from tools import native_local_tabs as tabs


class Page:
    def __init__(self):
        self.url='https://preview.invalid/index.html'
        self.mouse=self
        self.active=0
        self.stamp=123
        self.mode='normal'
        self.events=[]

    def evaluate(self, source):
        return dict(kind='native-local-tabs',key='id:tabs',stamp=self.stamp,active=self.active,
                    tabs=[dict(slot=0,id='id:first',target='first-panel',label='Overview',box=[50,50,100,25]),
                          dict(slot=1,id='id:second',target='second-panel',label='Workbench',box=[160,50,100,25])])

    def move(self,x,y):
        self.events.append(('hover',x,y))
        if self.mode=='hover-activates':
            self.active=1

    def click(self,x,y):
        self.events.append(('click',x,y))
        if self.mode=='rewrite':
            self.stamp+=1
        if self.mode=='navigate':
            self.url+='?different'
        if self.mode!='no-change':
            self.active=1

    def wait_for_timeout(self,ms):
        pass


class LocalTabs(unittest.TestCase):
    def test_reacquisition_native_action_and_guard(self):
        p=Page()
        row,=tabs.candidate_rows(p)
        self.assertEqual((row['i'],row['value']),(54001,'tab:1'))
        self.assertTrue(tabs.hover(p,row,'tab:1'))
        self.assertTrue(tabs.apply(p,row,'tab:1'))
        self.assertEqual(p.events,[('hover',210,62.5),('click',210,62.5)])
        for mode in ('rewrite','navigate','no-change','hover-activates'):
            p=Page();p.mode=mode
            with self.assertRaises(tabs.TabRejected):
                (tabs.hover if mode=='hover-activates' else tabs.apply)(p,row,'tab:1')
        p=Page()
        with self.assertRaises(tabs.TabRejected):
            tabs.apply(p,dict(row,localTabTarget='forged'),'tab:1')
        self.assertEqual(p.events,[])
        self.assertIn("b.parentElement!==g",tabs.SOURCE)
        self.assertIn("!aria&&!e.matches(paneSelector)",tabs.SOURCE)
        self.assertIn("aria-current",tabs.SOURCE)
