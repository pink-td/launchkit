import io
import shutil
import subprocess
import unittest
from PIL import Image,ImageDraw
from tools import native_dated_record_proof as P

K='id:history'
B=[520,120,480,350]
FIRST='2026-12-20'
SECOND='2026-12-23'


def row(day,val,y):
    return dict(key=day,date=day,value=val,unit='kg',box=[532,y,450,42],
                dateBox=[551,y+5,124,29],valueBox=[735,y+5,84,28])


def im(*rows):
    a=Image.new('L',(1600,1000),255)
    draw=ImageDraw.Draw(a)
    for r in rows:
        for key in ('dateBox','valueBox'):
            x,y,w,h=r[key]
            for j in range(8,w-8,12):
                draw.rectangle((x+j,y+5,x+j+4,y+h-6),fill=15)
                draw.rectangle((x+j,y+h//2,x+j+7,y+h//2+2),fill=15)
    o=io.BytesIO();a.save(o,'PNG');return o.getvalue()


def run(stamp,before,after,wrong_picture=False):
    def obs(rows):
        return [dict(kind=P.KIND,key=K,stamp=stamp,box=B,rows=rows)]
    a=im(*before); b=a if wrong_picture else im(*after)
    return dict(surfaces=[obs(before),obs(after),obs(after)],frames=[(0,a),(1,b),(2,b)])


def plan(event,field=None):
    r=dict(datedRecordKey=K,box=[50,110,100,28])
    p=dict(row=r,datedIntent={k:event[k] for k in ('date','value','unit')})
    if field is not None:p['datedFieldBoxes']=[field]
    return [p]


class NativeHistoryProof(unittest.TestCase):
    def test_cold_addition_and_history_preservation(self):
        node=shutil.which('node')
        if node:
            subprocess.run([node,'--check'],input=('const observe='+P.OBSERVE_JS).encode(),
                           check=True,capture_output=True,timeout=5)
            date_piece=P.OBSERVE_JS.split(' const months=',1)[1].split(' function id(',1)[0]
            name_piece=P.OBSERVE_JS.split(' const history=',1)[1].split('\n',1)[0]
            program=('const months='+date_piece+'const history='+name_piece+'\n'
                     "global.document={documentElement:{lang:'en-US'}};"
                     "if(iso('Wed, Dec 23, 2026')!=='2026-12-23'||"
                     "iso('Wednesday, December 23, 2026')!=='2026-12-23'||"
                     "iso('Tue, Dec 23, 2026')!==null||"
                     "!history.test('Full Weight Log')||history.test('My Full Weight Log'))process.exit(1);")
            wrapper=P.OBSERVE_JS.split(' function tableInScrollWrapper',1)[1].split(' function named(',1)[0]
            program+=('function tableInScrollWrapper'+wrapper+
                      r'''
const input='form,button,input,a[href]';
global.getComputedStyle=()=>({overflowX:'auto',overflowY:'visible'});
const table={};
function co(tag,token,blocked){return {matches:s=>s===tag,classList:{contains:t=>t===token},
                                       querySelector:()=>blocked?{}:null,get innerText(){throw Error('text');}};}
const yes=co('div','empty-state',false), bad=co('div','log-empty',true), unknown=co('div','emptyish',false);
function wrap(...children){return {children,matches:s=>s==='div,section'};}
if(!tableInScrollWrapper(table,wrap(table,yes))||!tableInScrollWrapper(table,wrap(table))||
   tableInScrollWrapper(table,wrap(table,bad))||tableInScrollWrapper(table,wrap(table,unknown))||
   tableInScrollWrapper(table,wrap(table,yes,unknown)))process.exit(1);
''')
            subprocess.run([node],input=program.encode(),check=True,capture_output=True,timeout=5)
        first=row(FIRST,'76.4',172); second=row(SECOND,'77.3',231)
        v,n=P.verify(run(1,[],[]),run(2,[],[first]),run(3,[],[first]),plan(first))
        self.assertGreater(n,0)
        self.assertTrue(v['surface']['associationOnly'])
        v2,n=P.verify(run(1,[first],[first]),run(2,[first],[first,second]),
                      run(3,[first],[first,second]),plan(second))
        self.assertGreater(n,0)
        self.assertEqual(v['surface']['afterSig'],v2['surface']['beforeSig'])
        self.assertEqual(P.state_at(run(4,[first],[first,second])['surfaces'][2],v2),v2['surface']['afterSig'])
        neg=run(1,[first],[first]); ok=run(2,[first],[first,second])
        good=run(3,[first],[first,second])
        overlapping=plan(second,[555,235,50,20])
        shifted=[dict(overlapping[0],datedViewportShift=[0,-1000])]
        self.assertGreater(P.verify(neg,ok,good,shifted)[1],0)
        for shift in ([0,0],[0,40001],[True,0],[0],['0','1']):
            bad=[dict(overlapping[0],datedViewportShift=shift)]
            self.assertEqual(P.verify(neg,ok,good,bad),(None,0))
        for b,what in (
            (run(3,[first],[second]),plan(second)),
            (run(3,[first],[first,second],wrong_picture=True),plan(second)),
            (run(3,[first],[first,second]),plan(second,[555,235,50,20])),
            (run(3,[first],[first,dict(second,unit='lb')]),plan(second)),
        ):
            self.assertEqual(P.verify(neg,ok,b,what),(None,0))
