from unittest import TestCase
from PIL import Image, ImageDraw
from reorder import confirm, identify


class ListProof(TestCase):
    def setUp(self):
        self.event=dict(op="drag",releaseAt=2.8,x=500,y=150,x2=500,y2=230)
        def state(labels):
            return dict(url="local",scrollY=0,groups=[[[label,500,150+i*40] for i,label in enumerate(labels)]])
        self.before=state("ABC")
        self.after=state("BCA")
        self.first=Image.new("RGB",(1536,864),"white")
        self.last=self.first.copy()
        self.match=identify(self.event,self.before,self.after)

    def test_require_visible_change_at_both_slots(self):
        self.assertIsNone(confirm(self.match,self.first,self.last))
        draw=ImageDraw.Draw(self.last)
        draw.rectangle((100,150,106,158),fill="black")
        self.assertIsNone(confirm(self.match,self.first,self.last))
        draw.rectangle((100,230,106,238),fill="black")
        proof=confirm(self.match,self.first,self.last)
        self.assertEqual(proof["moved"],"A")
        self.assertEqual(proof["destination"],2)

    def test_refuse_ambiguous_or_unrelated_moves(self):
        for event in [dict(self.event,cancel=True),dict(self.event,cancelFrame=0),
                      dict(self.event,x2=490),dict(self.event,op="scroll")]:
            self.assertIsNone(identify(event,self.before,self.after))
        for after in [self.before,dict(self.after,url="another"),dict(self.after,scrollY=3),
                      dict(self.after,groups=self.after["groups"]*2)]:
            self.assertIsNone(identify(self.event,self.before,after))
        self.after["groups"][0][1][0]="B"
        self.assertIsNone(identify(self.event,self.before,self.after))
