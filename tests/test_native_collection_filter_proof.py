import io
import unittest
from PIL import Image,ImageDraw,ImageFont
from tools import native_collection_filter_proof as P

KEY='id:filter'
ROWS=[('Amber','Done'),('Birch','Open'),('Cedar','Done'),('Dune','Open')]
FONT=ImageFont.load_default(20)
FIELD=[130,140,170,32]


def cell(text,j,y):
    return dict(text=text,box=[430+140*j,y,120,32],
                textBox=[440+140*j,y+3,round(FONT.getlength(text))+5,24])


def native(stamp,v,rows,kept=False):
    return dict(kind=P.KIND,key=KEY,stamp=stamp,box=[80,110,790,430],
                field=dict(key='id:query',box=FIELD,label='Filter by status',tag='select',type='select-one',value=v,
                           options=[{'value':'all','label':'All statuses'},{'value':'done','label':'Done'},{'value':'open','label':'Open'}]),
                collection=dict(key='id:rows',box=[415,200,360,42+len(rows)*40],column=1,headers=[cell('Item',0,201),cell('Status',1,201)],
                                totalBodyRows=len(ROWS) if kept else len(rows),hiddenBodyRows=len(ROWS)-len(rows) if kept else 0,
                                rows=[dict(box=[420,241+i*40,322,36],cells=[cell(x,j,242+i*40) for j,x in enumerate(r)])
                                      for i,r in enumerate(rows)]))


def shot(state,whole_tint=False):
    a=Image.new('L',(1600,1000),255);x=ImageDraw.Draw(a)
    if whole_tint:x.rectangle((415,200,775,430),fill=170)
    d=state['collection']
    for v in [*d['headers'],*(q for r in d['rows'] for q in r['cells'])]:
        px,py,*_=v['textBox'];x.text((px+1,py+1),v['text'],font=FONT,fill='black')
    out=io.BytesIO();a.save(out,'JPEG',quality=96);return out.getvalue()


def trial(stamp,stage,control=False,refuse=None):
    oldv='all' if stage==P.FIRST else 'done'
    goal='done' if stage==P.FIRST else 'open'
    before=ROWS if oldv=='all' else ROWS[::2]
    after=ROWS[::2] if goal=='done' else ROWS[1::2]
    if refuse=='bad-values':after=list(reversed(after))
    if refuse=='personal':after=[('Alice email','Done'),after[1]]
    baseline=native(stamp,'all',ROWS)
    a=native(stamp,oldv,before,oldv!='all')
    b=a if control else native(stamp,goal,after,True)
    if refuse=='unseen':b['collection']['hiddenBodyRows']+=1
    x=shot(a);y=x if refuse=='fake' else shot(b)
    return dict(surfaces=[[a],[b],[b]],frames=[(0,x),(1,y),(2,y)],
                filterReceipt=dict(sameDocument=True,control=control,stamp=stamp,key=KEY,phase=stage,
                                   valueBefore=oldv,valueAfter=oldv if control else goal,
                                   probeValue=goal,probeLabel=goal.title(),baseline=baseline))


def plan(stage):
    return [dict(op=P.OP,value=stage,row=dict(filterKey=KEY,box=FIELD))]


class NativeFilter(unittest.TestCase):
    def test_bound_two_filters_real_subset_and_pixels(self):
        self.assertEqual([x['value'] for x in P.probes(native(1,'all',ROWS))],['done','open'])
        n,a,b=trial(1,P.FIRST,True),trial(2,P.FIRST),trial(3,P.FIRST)
        v,px=P.verify(n,a,b,plan(P.FIRST))
        self.assertGreater(px,0)
        self.assertEqual(v['surface']['afterCount'],2)
        self.assertEqual(P.state_at(b['surfaces'][-1],v),v['surface']['afterSig'])
        q,px=P.verify(trial(4,P.CONTRAST,True),trial(5,P.CONTRAST),trial(6,P.CONTRAST),plan(P.CONTRAST),prior=v)
        self.assertGreater(px,0)
        self.assertEqual(q['surface']['beforeSig'],v['surface']['afterSig'])
        self.assertEqual(q['surface']['baselineSig'],v['surface']['baselineSig'])
        for bad in ('bad-values','personal','fake','unseen'):
            self.assertEqual(P.verify(n,a,trial(3,P.FIRST,refuse=bad),plan(P.FIRST)),(None,0))
        self.assertEqual(P.verify(n,a,a,plan(P.FIRST)),(None,0))
        self.assertEqual(P.probes(native(1,'all',[*ROWS[:3],('Handle','No Such Status')])),[])
