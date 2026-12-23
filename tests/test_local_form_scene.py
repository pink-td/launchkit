"""One in-memory contract for new local forms; never opens a real page or account."""
import unittest

from tools.local_form_scene import allowed_live, bind, plans


def control(i,tag,typ,label):
    return dict(i=i,tag=tag,type=typ,label=label,hint='',id=f'in-{i}',form=True,
                box=[220,90+48*i,210,37])


def fact(row,required):
    return dict(i=row['i'],tag=row['tag'],type=row['type'],label=row['label'],
                role='field' if required else 'button',required=required,
                empty=required,valid=not required)


class NativeFormContract(unittest.TestCase):
    def test_before_after_scoped_native_submit(self):
        rows=[control(0,'input','text','Description'),control(1,'input','number','Amount'),
              control(2,'button','submit','Add expense')]
        f=[fact(row,i<2) for i,row in enumerate(rows)]
        f[1].update(min='1',max='20',step='1')
        form=dict(key='form-0',label='Local expense ledger',status='local',members=f)
        choices=plans(rows,[form])
        self.assertEqual(len(choices),1)
        self.assertEqual([x['op'] for x in choices[0]],['fill','fill','click'])
        fields, amount, commit=choices[0]
        self.assertEqual(amount['value'],'8')
        self.assertTrue(allowed_live(form,fields['row'],'fill',fields['value']))
        self.assertFalse(allowed_live(form,amount['row'],'fill','-1'))
        self.assertFalse(allowed_live(form,fields['row'],'fill','personal information'))
        self.assertFalse(allowed_live(form,commit['row'],'click','',commit=True))
        completed={**form,'members':[{**m,'empty':False,'valid':True} for m in f]}
        self.assertTrue(allowed_live(completed,commit['row'],'click','',commit=True))
        self.assertFalse(allowed_live({**completed,'key':'form-1'},commit['row'],'click','',commit=True))
        self.assertFalse(allowed_live(completed,commit['row'],'click','',commit=False))
        for status in ('explicit_native_form_transport','hidden_owned_control','sensitive_or_overridden_form'):
            self.assertEqual(plans(rows,[{**form,'status':status}]),[])
        self.assertEqual(plans([*rows[:2],{**rows[2],'label':'Pay now'}],[form]),[])
        unrelated=[{**rows[0],'form':False},*rows[1:]]
        self.assertNotIn('formKey',bind(unrelated,[form])[0])
        self.assertEqual(plans(unrelated,[form]),[])
        own_number=control(1,'input','number','Quantity')
        calc=control(2,'button','submit','Calculate total')
        calculator={'key':'form-1','status':'local','members':[fact(own_number,True),fact(calc,False)]}
        pending=plans([own_number,calc],[calculator])
        self.assertEqual([s['op'] for s in pending[0]],['fill','click'])
