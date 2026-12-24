"""Only synthetic run receipts and generated JPEG proof fixtures."""
from copy import deepcopy
from io import BytesIO
import unittest

from PIL import Image, ImageDraw, ImageFont
from tools import nested_article_proof as P


KEY="workspace:0/3"
LANE="lane:0/3/1"
ROI=[360,273,220,25]


def frame(text=False):
    im=Image.new("RGB",(1600,1000),(243,244,241))
    draw=ImageDraw.Draw(im)
    draw.rectangle((327,249,602,326),fill=(248,248,245))
    if text:
        draw.text((363,274),P.PROBE,font=ImageFont.load_default(size=19),fill=(19,28,38))
    out=BytesIO()
    im.save(out,format="JPEG",quality=93)
    return out.getvalue()


def state(stamp,count=0,offset=0):
    b=dict(count=count,stamp=str(stamp))
    if count:
        b.update(roi=[ROI[0]+offset,*ROI[1:]],box=[328+offset,250,272,75])
    return b


def fixture():
    n0,n1=frame(),frame(True)
    out=[]
    for i,t in enumerate((1710000000100,1710000000200,1710000000300)):
        c=int(i>0)
        out.append(dict(nestedArticle=dict(protocol=P.SCOPE,key=KEY,columnKey=LANE,workspaceTitle=P.WORKSPACE,
                         heading="In progress",negative=not bool(c),before=state(t),early=state(t,c),settled=state(t,c),
                         retained=state(t+1,c,offset=95),controlBoxes=[[720,140,105,34]]),
                        surfaceFrames=[(0.,n0),(.50,n1 if c else n0),(.85,n1 if c else n0)]))
    return out+[[dict(op=P.OP,value=P.PROBE,row={"nestedArticleKey":KEY})]]


class NativeWorkspaceArticle(unittest.TestCase):
    def test_two_replays_and_two_positive_reopens(self):
        z=fixture()
        check,pixels=P.verify(*z)
        self.assertIsNotNone(check)
        self.assertGreater(pixels,45)
        s=check["surface"]
        self.assertEqual((s["beforeCount"],s["afterCount"]),(0,1))
        self.assertEqual(P.state_at(z[0],s),s["beforeSig"])
        self.assertEqual(P.state_at(z[2],s),s["afterSig"])

    def test_refuses_unbound_or_unpainted_record(self):
        z=fixture()
        for label,fn in (
            ("wrong lane", lambda x:x[2]["nestedArticle"].update(columnKey="lane:0/3/2")),
            ("wrong heading", lambda x:x[2]["nestedArticle"].update(heading="Done")),
            ("wrong workspace", lambda x:x[1]["nestedArticle"].update(workspaceTitle="Personal workspace")),
            ("same epoch", lambda x:x[2]["nestedArticle"]["retained"].update(stamp=x[1]["nestedArticle"]["retained"]["stamp"]+".0")),
            ("same-document reload", lambda x:x[2]["nestedArticle"]["retained"].update(stamp=x[2]["nestedArticle"]["before"]["stamp"])),
            ("lost after reload", lambda x:x[2]["nestedArticle"].update(retained=state(1710000000302))),
            ("negative also adds", lambda x:x[0]["nestedArticle"].update(retained=state(1710000000101,1))),
            ("area covers commit", lambda x:x[2]["nestedArticle"].update(controlBoxes=[ROI])),
            ("area outside card", lambda x:x[2]["nestedArticle"]["settled"].update(roi=[900,273,220,25])),
            ("no new title pixels", lambda x:x[2].update(surfaceFrames=x[0]["surfaceFrames"])),
            ("invalid op", lambda x:x[3][0].update(op="click")),
        ):
            with self.subTest(label=label):
                data=deepcopy(z);fn(data)
                self.assertIsNone(P.verify(*data)[0])


if __name__=="__main__":
    unittest.main()
