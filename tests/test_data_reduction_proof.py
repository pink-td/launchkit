import io
import unittest
from PIL import Image,ImageDraw,ImageFont
from tools import data_reduction_proof as P

KEY='id:table'
H=['Item','Team','Status']
ROWS=[['Amber','North','Ready'],['Birch','East','Hold'],['Amber','North','Ready'],['Cedar','West','Ready'],['Dune','North','Hold']]
RED=[ROWS[i] for i in (0,1,3,4)]
FONT=ImageFont.load_default(20)


def cell(i,y,value):
    return dict(value=value,box=[415+130*i,y,115,30],
                textBox=[430+130*i,y+4,round(FONT.getlength(value))+5,23])


def table(stamp,values):
    return dict(kind=P.SOURCE,key=KEY,stamp=stamp,box=[400,220,420,40+40*len(values)],
                headers=[cell(i,222,x) for i,x in enumerate(H)],
                rows=[dict(key='slot:'+str(j),box=[411,260+40*j,382,38],
                           cells=[cell(i,261+40*j,x) for i,x in enumerate(row)])
                      for j,row in enumerate(values)])


def image(state):
    root=Image.new('L',(1600,1000),255); draw=ImageDraw.Draw(root)
    if state:
        for q in [*state['headers'],*(c for row in state['rows'] for c in row['cells'])]:
            x,y,*_=q['textBox']
            draw.text((x+2,y+2),q['value'],font=FONT,fill='black')
    out=io.BytesIO();root.save(out,'JPEG',quality=95);return out.getvalue()


def run(stamp,rows,stale=False,negative=False):
    a=table(stamp,ROWS);b=table(stamp,rows)
    before=image(a); after=before if stale else image(b)
    return dict(surfaces=[[a],[b],[b]],frames=[(0,before),(1,after),(2,after)],
                dataReductionReceipt=dict(stamp=stamp,sameDocument=True,control=negative,sampleSha256='1'*64,
                                          probe=P.PROBE,fileDelivered=False,tableKey=KEY))


def plan():
    return [dict(op=P.OP,value=P.PROBE,row=dict(dataReductionKey=KEY,box=[80,210,180,34]))]


class DataReduction(unittest.TestCase):
    def test_ordered_value_deduplication_and_rendered_changes(self):
        e=dict(headers=H,rows=ROWS,sha256='1'*64)
        n,a,b=run(1,ROWS,negative=True),run(2,RED),run(3,RED)
        check,px=P.verify(n,a,b,plan(),e)
        self.assertGreater(px,0)
        self.assertEqual(check['surface']['beforeCount'],5)
        self.assertEqual(check['surface']['afterCount'],4)
        self.assertFalse(check['surface']['literalText'])
        self.assertEqual(P.state_at(a['surfaces'][0],check),check['surface']['beforeSig'])
        self.assertEqual(P.state_at(b['surfaces'][-1],check),check['surface']['afterSig'])
        for bad in (run(3,RED,stale=True),run(3,RED[::-1]),run(3,[*RED[:-1],['Dune','West','Hold']]),a):
            self.assertEqual(P.verify(n,a,bad,plan(),e),(None,0))
        self.assertEqual(P.verify(run(1,RED,negative=True),a,b,plan(),e),(None,0))
        missing=run(3,RED)
        missing['surfaces'][-1][0]['rows'][0]['cells'][0].pop('textBox')
        self.assertEqual(P.verify(n,a,missing,plan(),e),(None,0))
        unrelated=run(3,RED)
        unrelated['surfaces'][-1][0]['rows'][0]['cells'][0]['textBox']=[140,330,33,14]
        self.assertEqual(P.verify(n,a,unrelated,plan(),e),(None,0))

        def imported(stamp,negative=False,stale=False,already=False):
            a=table(stamp,ROWS) if already else None
            b=None if negative else table(stamp,ROWS)
            x=image(a);y=x if stale else image(b)
            return dict(surfaces=[[a] if a else [],[b] if b else [],[b] if b else []],
                        frames=[(0,x),(1,y),(2,y)],
                        dataReductionReceipt=dict(stamp=stamp,sameDocument=True,control=negative,sampleSha256='1'*64,
                                                  probe='import',fileDelivered=not negative))
        load=[dict(op='choose_sample',value='sample:csv-dedup',row=dict(box=[90,130,150,32]))]
        n0,a0,b0=imported(4,True),imported(5),imported(6)
        first,n=P.verify_import(n0,a0,b0,load,e)
        self.assertGreater(n,0)
        self.assertEqual(first['surface']['afterSig'],check['surface']['beforeSig'])
        self.assertEqual(first['surface']['sourceSampleSha256'],check['surface']['sourceSampleSha256'])
        self.assertEqual(P.state_at([],first),first['surface']['beforeSig'])
        for other in (imported(6,stale=True),imported(6,already=True),a0):
            self.assertEqual(P.verify_import(n0,a0,other,load,e),(None,0))
        a0['dataReductionReceipt']['fileDelivered']=False
        self.assertEqual(P.verify_import(n0,a0,b0,load,e),(None,0))
