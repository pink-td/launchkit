import copy
import io
import unittest
from functools import lru_cache
from unittest.mock import patch

from PIL import Image,ImageDraw
from tools import native_keypad as K


@lru_cache(maxsize=8)
def shot(text):
    segments={"0":"abcdef","3":"abgcd","4":"fgbc","5":"afgcd","8":"abcdefg","1":"bc","2":"abged"}
    strokes=dict(a=(0,0,16,2),b=(15,2,17,12),c=(15,13,17,23),d=(0,23,16,25),
                 e=(0,13,2,23),f=(0,2,2,12),g=(0,11,16,13))
    im=Image.new("RGB",(1600,1000),"#e8e8e8")
    pen=ImageDraw.Draw(im)
    pen.rectangle((101,101,199,153),fill="#ffffff")
    for i,char in enumerate(text):
        for part in segments[char]:
            x,y,r,b=strokes[part]; left=125+i*24; top=115
            pen.rectangle((left+x,top+y,left+r,top+b),fill="#141414")
    out=io.BytesIO(); im.save(out,format="JPEG",quality=92)
    return out.getvalue()


def fact(shown,stamp):
    return dict(kind=K.KIND,key="id:keypad",box=[95,90,180,280],stamp=stamp,
                keys={key:dict(key=f"id:d{i}",box=[100+i%4*38,170+i//4*43,28,28],token=key)
                      for i,key in enumerate("0123456789+*=")},
                result=dict(key="id:display",box=[101,101,99,53],shown=shown))


def run(stamp,negative=False,contrast=False):
    probe=K.PROBES[contrast]
    tokens="4*3" if contrast else "2+3"
    expected="12" if contrast else "5"
    initial=fact("0",stamp); pre=fact("3",stamp)
    done=fact("3" if negative else expected,stamp)
    return dict(surfaces=[[initial],[done],[copy.deepcopy(done)]],
                frames=[(1,shot("0")),(9,shot(done['result']['shown'])),(11,shot(done['result']['shown']))],
                keypadBeforeCommitFrame=(6,shot("3")),
                keypadReceipt=dict(key=initial['key'],resultKey="id:display",stamp=stamp,probe=probe,
                    control=negative,clicked=not negative,sameDocument=True,initial=initial,
                    beforeCommit=pre,expected=expected,at=7,
                    setup=[dict(probe=t,at=i+2,box=initial["keys"][t]["box"]) for i,t in enumerate(tokens)]))


def check(*runs,contrast=False):
    return K.verify(*runs,[dict(op=K.OP,value=K.PROBES[contrast],row=dict(keypadKey="id:keypad"))])


class KeypadTests(unittest.TestCase):
    def test_both_distinct_exact_results(self):
        for contrast,expected in ((False,"5"),(True,"12")):
            cases=(run(10,True,contrast),run(11,False,contrast),run(12,False,contrast))
            result,pixels=check(*cases,contrast=contrast)
            self.assertGreater(pixels,20)
            self.assertEqual(result["matched"],[expected])
            self.assertEqual(K.claim_replay(cases[2],result["surface"]),result["surface"]["afterSig"])

    def test_workflow_needs_both_distinct_replays_from_the_same_display(self):
        base,_=check(run(10,True),run(11),run(12))
        contrast,_=check(run(20,True,True),run(21,False,True),run(22,False,True),contrast=True)
        trial={"evidence":[dict(base,sha256="1"*64),dict(contrast,sha256="2"*64)]}
        self.assertTrue(K.paired_source_evidence(trial,base["surface"]))
        self.assertTrue(K.paired_source_evidence(trial,contrast["surface"]))
        negative=copy.deepcopy(trial)
        negative["evidence"][1]["surface"]["resultKey"]="id:unrelated"
        self.assertFalse(K.paired_source_evidence(negative,base["surface"]))
        self.assertFalse(K.paired_source_evidence({"evidence":trial["evidence"][:1]},base["surface"]))

    def test_reject_mislabeled_arithmetic_or_glyph_frozen(self):
        for mutation in ("echoed_operand","not_painted","hover_fired","same_session","missing_premoment","scope_changed"):
            n,a,b=run(10,True),run(11),run(12)
            if mutation=="echoed_operand":
                a["surfaces"][-1][0]["result"]["shown"]="2+3"
            if mutation=="not_painted":
                a["frames"][1:]=[(9,shot("3")),(11,shot("3"))]
            if mutation=="hover_fired":
                n["surfaces"][-1][0]["result"]["shown"]="5"
            if mutation=="same_session":
                b=run(11)
            if mutation=="missing_premoment":
                del b["keypadBeforeCommitFrame"]
            if mutation=="scope_changed":
                b["surfaces"][-1][0]["keys"]["="]["key"]="id:other"
            with self.subTest(mutation=mutation):
                self.assertEqual(check(n,a,b),(None,0))

    def test_stable_right_readout_rail_still_needs_same_scope_and_visible_math(self):
        cases=[run(10,True),run(11),run(12)]
        def with_rail(case):
            for frame in case['surfaces']:
                frame[0]['result']['rightRailKey']='id:rail'
            for key in ('initial','beforeCommit'):
                case['keypadReceipt'][key]['result']['rightRailKey']='id:rail'
        for c in cases:
            with_rail(c)
        good,pixels=check(*cases)
        self.assertEqual(good['matched'],['5'])
        self.assertGreater(pixels,20)
        self.assertEqual(K.claim_replay(cases[2],good['surface']),good['surface']['afterSig'])
        for key in ('id:other-rail','id:display',None):
            changed=copy.deepcopy(cases)
            changed[2]['surfaces'][-1][0]['result']['rightRailKey']=key
            self.assertEqual(check(*changed),(None,0))
        shifted=copy.deepcopy(cases)
        shifted[2]['surfaces'][-1][0]['result']['box'][0]+=4
        self.assertEqual(check(*shifted),(None,0))

    def test_bound_real_transport_never_clicks_equals_in_control(self):
        class Page:
            url="https://preview.invalid/calculator.html"
            shown="0"
            calls=[]
            def wait_for_timeout(self,ms):
                pass
        page=Page()
        by_id={d["key"]:t for t,d in fact("0",1)["keys"].items()}
        class Pressable:
            def __init__(self,key):
                self.t=by_id[key]
            def inner_text(self,**kw):
                return self.t
            def evaluate(self,*a):
                return True
            def click(self,**kw):
                page.calls.append(("click",self.t))
                if self.t.isdigit():
                    page.shown=self.t
            def hover(self,**kw):
                page.calls.append(("hover",self.t))
        with patch.object(K,"observe",side_effect=lambda _:fact(page.shown,1)), \
             patch.object(K,"_locator",side_effect=lambda _,key:Pressable(key)):
            [row]=K.candidate_rows(page)
            K.perform(page,row,K.PROBES[0],control=True,before_commit=lambda:page.calls.append(("snap",page.shown)))
        self.assertEqual(page.calls,[("click","2"),("click","+"),("click","3"),("snap","3"),("hover","=")])
