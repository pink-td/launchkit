import copy
import unittest
from unittest.mock import patch
from tools import native_interval_action as act


def row(n,name,start=2,d=2):
    return dict(key=f'row:{n}',name=name,start={'index':start},duration=d,
                nameControl=dict(key=f'id:title{n}',box=[350,300+n*40,180,30]),
                durationControl=dict(key=f'id:duration{n}',box=[640,300+n*40,50,30],min=1,max=6,step=None),
                bar=dict(box=[720,300+n*40,100,30],labelBox=[725,300+n*40,45,24],visible=True),barLabel=name)


class IntervalTransport(unittest.TestCase):
    def test_owned_native_creation_and_extension_vs_hover_and_preexisting_name(self):
        class Page:
            url='https://preview.invalid/chart.html'
            def __init__(self,name='Existing local row'):
                self.data=dict(kind='native-interval-chart',key='id:chart',stamp=91,
                               box=[120,120,1050,650],add={'key':'id:add','box':[340,200,90,30]},
                               rows=[row(1,name)])
                self.data['rows'][0]['bar'].update(box=[-35,340,100,30],labelBox=[-30,340,52,22],visible=False)
                self.ops=[]
            def wait_for_timeout(self,_):pass
        class Target:
            def __init__(self,p,k):
                self.p,self.k=p,k
            def evaluate(self,js,arg=None):return True
            def click(self,timeout):
                self.p.ops.append(('click',self.k))
                if self.k=='id:add':
                    self.p.data['draft']=row(2,'')
                    self.p.data['draft'].pop('bar')
            def hover(self,timeout):self.p.ops.append(('hover',self.k))
            def fill(self,value,timeout):
                self.p.ops.append(('fill',self.k,value))
                if self.k=='id:title2':
                    r=self.p.data.pop('draft');r['name']=value
                    r['bar']={'box':[720,380,100,30],'labelBox':[725,380,58,24],'visible':True}
                    r['barLabel']=value;self.p.data['rows'].append(r)
                elif self.k=='id:duration2':self.p.data['rows'][-1]['duration']=int(value)
            def press(self,key,timeout):self.p.ops.append(('press',self.k,key))
        def observe(p,allow_draft=False):
            return copy.deepcopy(p.data) if allow_draft or not p.data.get('draft') else None
        with patch.object(act,'_observe',side_effect=observe),patch.object(act,'_locator',side_effect=Target):
            p,n,s=Page(),Page(),Page(act.NAME)
            self.assertEqual(act.candidate_rows(s),[])
            start=act.candidate_rows(p)[0]
            self.assertEqual(start['intervalChartKey'],start['intervalKey'])
            ctrl=act.perform(n,start,act.PROBES[0],control=True)
            self.assertIsNone(ctrl['rowKey'])
            self.assertEqual(n.ops,[('hover','id:add')])
            before=act.perform(p,start,act.PROBES[0])
            self.assertEqual(before['rowKey'],'row:2')
            self.assertEqual(p.data['rows'][0]['name'],'Existing local row')
            extend=act.candidate_rows(p)[0]
            held=act.perform(p,extend,act.PROBES[1],control=True)
            result=act.perform(p,extend,act.PROBES[1])
            self.assertEqual(held['beforeDuration'],held['afterDuration'])
            self.assertEqual((result['beforeDuration'],result['afterDuration']),('2','3'))
            self.assertEqual(result['rowKey'],before['rowKey'])
            owned=p.data['rows'][-1]
            saved=owned['bar']['visible'];owned['bar']['visible']=False
            self.assertEqual(act.candidate_rows(p),[])
            owned['bar']['visible']=saved;owned['durationControl']['step']='any'
            self.assertEqual(act.candidate_rows(p),[])
            owned['durationControl']['step']=''
            self.assertEqual(act.candidate_rows(p),[])
            owned['durationControl']['step']=None;owned['durationControl']['max']=None
            self.assertEqual(act.candidate_rows(p),[])
            self.assertNotIn('id:title1',[a[1] for a in p.ops])




        class Deep:
            def locator(self,selector):
                self.selector=selector
                return self
            def count(self):return 1
        page=Deep()
        self.assertEqual(act._locator(page,'dom:0/1/2/3/4/5/6/7/8/9'),page)
        self.assertTrue(page.selector.endswith(' > :nth-child(10)'))
        with self.assertRaises(act.Rejected):
            act._locator(page,'dom:0/1/2/3/4/5/6/7/8/9/10')
