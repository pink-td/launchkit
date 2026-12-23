import copy
import unittest

from backend.cinema.shadow_lens import select


class ShadowLens(unittest.TestCase):
    def rows(self):
        result,paint,css=[.55,.50,.65,.40],[.55,.40,.45,.20],[.55,.65,.50,.07]
        values=[]
        for i,(probe,old,new) in enumerate((('shadow:first',0,-36),('shadow:contrast',-36,36))):
            v=dict(kind='native-box-shadow',scope='native-box-shadow/v1',key='id:workspace',rangeKey='id:x',
                targetKey='id:tile',resultKey='id:css',probe=probe,oldX=str(old),newX=str(new),
                beforeSig=str(i)*64,afterSig=str(i+1)*64,horizontalTranslationProved=True,
                resultROI=result,paintROI=paint,cssROI=css,value=f'box-shadow: {new}px 4px 10px 6px rgba(0, 0, 0, 0.5);')
            values.append(dict(file='raw.clip',hash='f'*64,proved=True,resultKind='native-box-shadow',
                op='shadow_step',sourceFrames=[i*6,i*6+3],resultROI=result,surface=v))
        return values

    def test_requires_distinct_linked_native_picture_and_css(self):
        r=self.rows();x=select(r)
        self.assertEqual(x['sourceResultFrames'],[3,9])
        self.assertEqual(x['views'][1]['css'],r[1]['surface']['value'])
        for key,value in (('beforeSig','x'*64),('value',r[0]['surface']['value']),
                          ('cssROI',r[0]['surface']['paintROI']),('targetKey','replaced')):
            bad=copy.deepcopy(r);bad[1]['surface'][key]=value
            self.assertIsNone(select(bad))
        bad=copy.deepcopy(r);bad[1]['mediaSource']='operator_recording_matched_to_verified_step'
        self.assertIsNone(select(bad))
        bad=copy.deepcopy(r);bad[1]['sourceFrames']=[0,4]
        self.assertIsNone(select(bad))
