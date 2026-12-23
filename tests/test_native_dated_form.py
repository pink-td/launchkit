import copy
from datetime import date
from decimal import Decimal
import unittest
from unittest.mock import patch
from tools import native_dated_form as d


def facts():
    return dict(key='id:measure',stamp=100,noteKey='id:note',
                date=dict(key='id:date',label='Record date',box=[100,100,120,30],min='2024-12-01',max='2025-01-01',step='2'),
                value=dict(key='id:weight',label='Weight (kg)',box=[100,150,120,30],min='60.1',max='79.9',step='.2',example='74.1',empty=True),
                submit=dict(key='id:add',label='Add measurement',box=[100,200,120,30],enabled=True))


class NativeDatedForm(unittest.TestCase):
    def test_same_fixture_controls_use_hover_only_and_only_known_fields(self):
        class Page:
            url='https://preview.invalid/index.html'
            def __init__(self):self.s=facts();self.vals={};self.ops=[]
            def evaluate(self,code):return 100 if code=='() => performance.timeOrigin' else [copy.deepcopy(self.s)]
            def wait_for_timeout(self,ms):pass
        class Bound:
            def __init__(self,p,k):self.p,self.k=p,k
            def fill(self,v,timeout):
                self.p.vals[self.k]=v
                if self.k=='id:weight':self.p.s['value']['empty']=False
            def evaluate(self,src,arg):
                return arg['owners']==4 and (arg['type']=='submit' or self.p.vals.get(self.k)==arg['value'])
            def click(self,timeout):self.p.ops.append(('click',self.k))
            def hover(self,timeout):self.p.ops.append(('hover',self.k))
        old,new,alt=Page(),Page(),Page()
        row=d.candidate_rows(old)[0]
        with patch.object(d,'_locator',side_effect=Bound):
            x=d.perform(old,row,d.PROBES[0])
            n=d.perform(new,row,d.PROBES[0],control=True)
            y=d.perform(alt,row,d.PROBES[1])
        self.assertEqual(x['intent'],n['intent'])
        self.assertNotEqual(x['intent']['date'],y['intent']['date'])
        self.assertNotEqual(x['intent']['value'],y['intent']['value'])
        self.assertEqual(x['intent']['unit'],'kg')
        self.assertEqual((Decimal(x['intent']['value'])-Decimal('60.1'))%Decimal('.2'),0)
        self.assertEqual(old.ops,[('click','id:add')])
        self.assertEqual(new.ops,[('hover','id:add')])
        self.assertEqual(set(new.vals),{'id:date','id:weight'})
        today=date(2024,12,25)
        scoped=dict(facts(),unit='kg')
        self.assertEqual(d._values(scoped,today)[0]['date'],'2024-12-23')
        p=Page()
        p.s['value']['label']='Unspecified measurement'
        self.assertEqual(d.candidate_rows(p),[])
        p.url+='?outside'
        self.assertEqual(d.candidate_rows(p),[])
