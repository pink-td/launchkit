import copy
import io
import unittest
from PIL import Image, ImageDraw
from tools import native_task_lanes as K


def snapshots(t,added=False):
    lane=lambda token,name,words:dict(token=token,name=name,box=[30,50,480,800],headingBox=[40,50,120,20],cards=[
        {'text':x,'box':[100,80+i*70,140,20]} for i,x in enumerate(words)])
    return dict(stamp=t,opener='button',dialog=None,
                lanes=[lane('todo','To Do',['Standing task']),lane('progress','In Progress',['Old work']+([K.SAMPLE] if added else [])),
                       lane('done','Done',['Completed'])])


def frame(show=False):
    pic=Image.new('RGB',(1600,1000),'black')
    ImageDraw.Draw(pic).rectangle((45,53,135,66),fill='white')
    if show:ImageDraw.Draw(pic).rectangle((108,153,226,166),fill='white')
    f=io.BytesIO();pic.save(f,'JPEG',quality=92);return f.getvalue()


def run(t,control):
    return dict(origin='https://preview.invalid/index.html',base=snapshots(t),live=snapshots(t,not control),
                reopened=snapshots(t+1,not control),target='progress',control=control,
                startShot=frame(),liveShot=frame(not control),reopenedShot=frame(not control))


class VerifyTaskLane(unittest.TestCase):
    def test_compare_exact_lanes_and_retained_card(self):
        cases=[run(100,True),run(200,False),run(300,False)]
        plan=[dict(op=K.OP,value=K.PROBE,row=dict(id='button',taskLaneKey='progress'))]
        proof,count=K.verify(*cases,plan)
        self.assertGreater(count,65)
        self.assertEqual(proof['surface']['lane'],'In Progress')
        self.assertEqual(proof['surface']['independentPositiveReloads'],2)
        for kind in ('wrong_lane','old_card_removed','negative_persisted','no_reload','not_retained','wrong_view','duplicate','invisible'):
            with self.subTest(kind=kind):
                a,b,c=copy.deepcopy(cases)
                if kind=='wrong_lane':
                    b['live']['lanes'][0]['cards'].append(b['live']['lanes'][1]['cards'].pop())
                elif kind=='old_card_removed':
                    b['live']['lanes'][0]['cards'].clear()
                elif kind=='negative_persisted':
                    a['reopened']['lanes'][1]['cards'].append(b['live']['lanes'][1]['cards'][-1])
                elif kind=='no_reload':
                    c['reopened']['stamp']=c['base']['stamp']
                elif kind=='not_retained':
                    c['reopened']['lanes'][1]['cards'].pop()
                elif kind=='wrong_view':
                    c['reopened']['lanes'][1]['name']='New progress'
                elif kind=='duplicate':
                    b['live']['lanes'][1]['cards'].append(b['live']['lanes'][1]['cards'][-1])
                else:
                    c['reopenedShot']=frame()
                self.assertEqual(K.verify(a,b,c,plan),(None,0))
