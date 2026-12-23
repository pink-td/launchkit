"""One synthetic-only contract; no projects, browser profiles, or egress."""
import unittest
from tools.local_collection_cluster import SAMPLES, allowed_live, intent, plans


class CollectionContract(unittest.TestCase):
    def test_disabled_add_is_only_inert_until_the_same_sample_pair_is_visible(self):
        labels=['Código de artículo','Nombre del artículo','Añadir artículo']
        roles=['code','name','add']
        members=[]
        for i,(label,slot) in enumerate(zip(labels,roles)):
            add=slot=='add'
            row=dict(i=i,id=f'node{i}',label=label,tag='button' if add else 'input',
                     type='submit' if add else 'text',box=[230,140+i*50,195,25],form=False,hint='')
            members.append(dict(i=i,slot=slot,empty=not add,disabled=add,variant=-1,
                                valid=not add,minLength=None,maxLength=40,row=row))
        group=dict(key='collection-0.2.1',status='local_collection',
                   context='visible_collection_language',members=members)
        actual=[m['row'] for m in members[:2]]  # existing controls omit disabled Add
        steps=plans(actual,[group],variant=0)[0]
        other=plans(actual,[group],variant=1)[0]
        self.assertNotEqual(intent(steps),intent(other))
        self.assertEqual(intent(steps),{'op':'add','code':SAMPLES[0][0],'name':SAMPLES[0][1]})
        for s in steps[:2]:self.assertTrue(allowed_live(group,s['row'],'fill',s['value']))
        self.assertFalse(allowed_live(group,steps[2]['row'],'click','',commit=True))
        after={**group,'members':[{**m,'empty':False,'disabled':False,'valid':True,'variant':0} for m in members]}
        self.assertTrue(allowed_live(after,steps[2]['row'],'click','',commit=True))
        self.assertFalse(allowed_live(after,other[2]['row'],'click','',commit=True))
        self.assertFalse(allowed_live({**after,'key':'collection-2'},steps[2]['row'],'click','',commit=True))
        self.assertFalse(allowed_live(after,steps[2]['row'],'click','',commit=False))
        self.assertEqual(plans(actual,[{**group,'status':'untrusted'}]),[])
        self.assertIsNone(intent([*steps[:2],{**steps[2],'value':'unexpected'}]))
