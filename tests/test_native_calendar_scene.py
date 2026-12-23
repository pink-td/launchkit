import unittest
from tools import native_calendar_scene as scene


MONTH='2026-12'
DEFAULT=MONTH+'-23'
DAY=MONTH+'-15'
DATE=(410,316,170,27)
TITLE=(420,280,160,30)
COMMIT=(430,350,120,35)
OPEN=(580,115,125,38)

def make_cells(marked=False):
    return [dict(date=f'{MONTH}-{n:02d}',ord=n,dayBox=[320+(n-1)%7*80,210+(n-1)//7*57,70,53],
        markBox=[320+(n-1)%7*80+22,240+(n-1)//7*57,7,7] if n==15 and marked else None,
        markKey='event-dot:span' if n==15 and marked else None) for n in range(1,32)]

class Fake:
    url='https://preview.invalid/app'
    main_frame=object()
    def __init__(self,date=DEFAULT):
        self.events={};self.mode='grid';self.fixture_date=date;self.typed='';self.calls=[]
        class Mouse:
            def click(m,x,y):
                self.calls.append(('click',x,y))
                if self.mode=='grid' and x>=580:
                    self.mode='form'
                elif self.mode=='form' and y>=350:
                    self.mode='committed'
                elif self.mode=='committed':
                    self.mode='day'
            def move(m,x,y):self.calls.append(('hover',x,y))
        class Keyboard:
            def insert_text(k,value):self.typed=value
        self.mouse=Mouse();self.keyboard=Keyboard()
    def locator(self,_selector):
        page=self
        class Locator:
            def count(self):return 1
            def bounding_box(self,timeout):return dict(zip(('x','y','width','height'),DATE))
            def input_value(self,timeout):return page.fixture_date
            def fill(self,value,timeout):page.fixture_date=value;page.calls.append(('fill',value))
        return Locator()
    def on(self,name,f):self.events[name]=f
    def wait_for_timeout(self,ms):pass
    def evaluate(self,script,arg=None):
        if script!=scene.SOURCE:return TITLE
        base=dict(kind='native-calendar',key='/app',stamp=19.,stage=self.mode,month=MONTH)
        if self.mode=='form':
            if not arg or not arg['opening']:return None
            return dict(base,date=self.fixture_date,dateBox=DATE,titleBox=TITLE,commitBox=COMMIT,titleEntered=self.typed==scene.TITLE)
        if self.mode=='day':
            if not arg or not arg['reading']:return None
            return dict(base,date=DAY,titleBox=[347,450,100,22],headerBox=[331,413,160,32],visibleTitle=scene.TITLE)
        return dict(base,stage='grid',openBox=OPEN,cells=make_cells(self.mode=='committed'))

class CalendarScene(unittest.TestCase):
    def test_readback_after_bound_local_form(self):
        kit=scene.discover(Fake())[0]
        self.assertEqual([v['value'] for v in kit],[scene.PROBES[i] for i in (0,4,1,2)])
        self.assertEqual({v['row']['calendarDefaultDate'] for v in kit},{DEFAULT})
        self.assertEqual({v['row']['calendarDate'] for v in kit},{DAY})
        p=Fake()
        found=scene.baseline(p,DAY)
        self.assertIsNone(found['markBox'])
        self.assertEqual(found['date'],DAY)
        self.assertIsNone(scene.candidate_rows(p)[0]['calendarDate'])
        for action in kit[:3]:scene.apply(p,action['row'],action['value'])
        scene.hover(p,kit[3]['row'],kit[3]['value'])
        self.assertEqual(p.mode,'form')
        scene.apply(p,kit[3]['row'],kit[3]['value'])
        after=scene.observe(p)
        self.assertEqual(after['markKey'],'event-dot:span')
        day=scene.route(p)[0][0]
        scene.apply(p,day['row'],day['value'])
        self.assertEqual(scene.observe(p)['headerBox'],[331,413,160,32])
        self.assertEqual(scene.observe(p)['visibleTitle'],scene.TITLE)

    def test_prefilled_change_and_navigation_fail_closed(self):
        kit=scene.discover(Fake())[0]
        wrong=Fake(MONTH+'-24')
        scene.apply(wrong,kit[0]['row'],kit[0]['value'])
        self.assertIsNone(scene.observe(wrong))
        with self.assertRaises(scene.CalendarRejected):
            scene.apply(wrong,kit[1]['row'],kit[1]['value'])
        self.assertEqual(wrong.typed,'')
        p=Fake()
        scene.apply(p,kit[0]['row'],kit[0]['value'])
        p.events['framenavigated'](p.main_frame)
        self.assertIsNone(scene.observe(p))

if __name__=='__main__':
    unittest.main()
