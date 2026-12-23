from copy import deepcopy
import unittest

from tools import native_numeric_panel as panel


def field(key,label,min_,max_,step,hint=''):
    return dict(key='id:'+key,label=label,box=[20,20,50,25],min=min_,max=max_,
                step=step,placeholder=hint,required=True)


def fixture():
    return dict(kind=panel.TAG,key='id:estimate',owner='form',
                button=dict(key='id:calculate',label='Calculate',box=[20,200,150,30],enabled=False),
                fields=[
                    field('amount','Principal amount','10000','200000','1000','e.g. 45500'),
                    field('years','Years','5','30','5','20'),
                    field('rate','Interest rate','0.125','15','0.25','2.42'),
                ])


class Plan(unittest.TestCase):
    def test_three_required_fields_and_nonzero_step_origin(self):
        specimen=fixture()
        plans=panel.plans([specimen])
        self.assertEqual(len(plans),2)
        first, second=(p[0] for p in plans)
        self.assertEqual(first['op'],panel.OP)
        self.assertEqual(panel.binding([specimen], first['row']),specimen)
        self.assertEqual(panel.values(specimen,first['value']),
                         {'id:amount':'46000','id:years':'20','id:rate':'2.375'})
        self.assertEqual(panel.values(specimen,second['value']),
                         {'id:amount':'58000','id:years':'20','id:rate':'2.375'})
        specimen['fields'][0].update(max='10000')
        a,b=(panel.values(specimen,probe) for probe in panel.PROBES)
        self.assertEqual([key for key in a if a[key]!=b[key]],['id:years'])

    def test_rejects_ambiguity_bad_constraints_and_sensitive_labels(self):
        specimen=fixture()
        self.assertFalse(panel.plans([specimen,deepcopy(specimen)]))
        for attr,value in (('key','id:years'),('label','Years'),('step','0'),
                           ('min','200001'),('max','garbage'),('label','Account number')):
            bad=fixture()
            bad['fields'][0][attr]=value
            self.assertFalse(panel.plans([bad]),(attr,value))
        first=panel.plans([specimen])[0][0]
        bad=dict(first['row'],numericPanelKey='id:other')
        self.assertIsNone(panel.binding([specimen],bad))
        specimen['button']['label']='Submit application'
        self.assertFalse(panel.plans([specimen]))

    def test_named_calculator_keeps_real_label_but_rejects_risky_action(self):
        for label in ('Calculate Distance →','Compute floor area','Evaluate monthly budget'):
            specimen=fixture(); specimen['button']['label']=label
            self.assertEqual(panel.plans([specimen])[0][0]['row']['label'],label)
        for label in ('Calculate pay now','Compute account total','Calculate transfer amount',
                      'Calculate loan application','Calculate payment → Send','Submit total'):
            specimen=fixture(); specimen['button']['label']=label
            self.assertFalse(panel.plans([specimen]),label)

    def test_whole_numeric_placeholder_not_arbitrary_sentence(self):
        specimen=fixture()
        f=specimen['fields']
        f[0].update(min='0',placeholder='example: 5,000')
        f[1].update(placeholder='e.g., 30')
        f[2].update(placeholder='e.g., 5.5')
        result=panel.values(specimen,'numeric:a')
        self.assertEqual(result,{'id:amount':'5000','id:years':'30','id:rate':'5.625'})
        f[0]['placeholder']='example: 50,00'
        f[1]['placeholder']='use e.g., 30 as desired'
        result=panel.values(specimen,'numeric:a')
        self.assertEqual(result['id:amount'],'0')
        self.assertEqual(result['id:years'],'5')
