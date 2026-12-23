import io
import unittest
from PIL import Image,ImageDraw
from tools import native_calendar_proof as P

DATE='2026-12-24'
KEY='/calendar'
CELL=[200,200,90,85]
MARK=[230,242,12,10]
TITLE_BOX=[300,202,145,32]
HEADER=[300,125,145,35]


def record(stage,mark=False,title=P.TITLE,date=DATE):
    return dict(kind=P.KIND,key=KEY,stamp=1,stage=stage,month=DATE[:7],date=date,
                cells=[dict(date=DATE,ord=24,dayBox=CELL,markBox=MARK if mark else None,
                            markKey='event' if mark else None)],
                titleBox=TITLE_BOX,visibleTitle=title,headerBox=HEADER)


def pic(mode):
    im=Image.new('RGB',(1600,1000),'white')
    x=ImageDraw.Draw(im)
    if mode in ('mark','day'):x.ellipse((231,243,239,249),fill='blue')
    if mode=='global':x.rectangle((200,200,290,285),fill='blue')
    if mode=='day':
        x.text((303,205),P.TITLE,fill='black')
        x.text((305,128),'December 24',fill='black')
    o=io.BytesIO(); im.save(o,'PNG');return o.getvalue()


def run(records,pictures,commit=False):
    r=dict(surfaces=[[q] for q in records],frames=list(enumerate(pictures)))
    if commit:r['calendarBefore']={'record':record('grid'),'image':pictures[0]}
    return r


def plan(action):
    return [{'op':'calendar_step','value':action,'row':{'calendarKey':KEY,'calendarDate':DATE}}]


class CalendarProofTest(unittest.TestCase):
    def test_connected_two_results(self):
        blank,mark,day=(pic(z) for z in ('blank','mark','day'))
        form=record('form'); marked=record('grid',True); read=record('day',True)
        hover=run([form]*3,[blank]*3,True)
        success=run([form,marked,marked],[blank,mark,mark],True)
        commit,n=P.verify(hover,success,success,plan('calendar:commit'))
        self.assertGreater(n,0)
        self.assertEqual(commit['resultROI'],P._roi(CELL))
        self.assertEqual(commit['surface']['nativeDayBeforeROI'],P._roi(CELL))
        self.assertEqual(commit['surface']['month'],DATE[:7])
        self.assertTrue(commit['surface']['sameDocVerified'])
        changed_stamp=dict(success,calendarBefore={'record':dict(record('grid'),stamp=2),'image':blank})
        self.assertEqual(P.verify(hover,success,changed_stamp,plan('calendar:commit')),(None,0))
        already=dict(success,calendarBefore={'record':marked,'image':mark})
        for bad in (already,run([form,marked,marked],[blank,blank,blank],True),
                    run([form,marked,marked],[blank,pic('global'),pic('global')],True)):
            self.assertEqual(P.verify(hover,success,bad,plan('calendar:commit')),(None,0))
        idle=run([marked]*3,[mark]*3)
        reveal=run([marked,read,read],[mark,day,day])
        verified,n=P.verify(idle,reveal,reveal,plan('calendar:day'),prior=commit)
        self.assertGreater(n,0)
        self.assertTrue(P.shows(read,verified))
        self.assertTrue(P.linked(commit,verified))
        self.assertFalse(verified['persistenceProved'])
        bad=run([marked,record('day',True,title='Original event'),read],[mark,day,day])
        self.assertEqual(P.verify(idle,reveal,bad,plan('calendar:day'),prior=commit),(None,0))
