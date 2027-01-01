from unittest import TestCase
from PIL import Image
from carry_track import clear, pose, box, prove


class Carry(TestCase):
    def test_out_and_back_is_absolute_and_smooth(self):
        track=dict(home=[250,300,80,30],rise=65,depart=17,land=117,travel=22,scale=1.2)
        frames=[pose(track,i) for i in range(135)]
        for i in (0,17,117,134):
            self.assertEqual(frames[i],track["home"])
        self.assertEqual(frames[60],[250,365,96,36])
        for i in (17,35,39,80,100,117):
            self.assertEqual(pose(track,i),frames[i])
            for a,b,c in zip(frames[i-1],frames[i],frames[i+1]):
                self.assertLess(abs(c-2*b+a),1)
        self.assertEqual(box(frames[60]),(202,347,298,383))

    def test_blank_space_must_exclude_neighbours(self):
        im=Image.new("RGB",(140,100),"white")
        home=(15,44,55,68)
        im.paste("blue",home)
        self.assertTrue(clear(im,home,(15,30,55,54),(255,)*3))
        im.putpixel((25,32),(0,0,0))
        self.assertFalse(clear(im,home,(15,30,55,54),(255,)*3))
        im.putpixel((56,50),(0,0,0))
        self.assertFalse(clear(im,home,(13,42,57,70),(255,)*3))

    def test_missing_evidence_cannot_authorise_motion(self):
        event=dict(id=1,op="click")
        scene=dict(events=[event])
        earlier=dict(events=[dict(id=0)])
        obj=dict(event=1)
        cases=[([scene],obj,"need two"),([scene]*3,dict(obj,foreground="portal"),"clean layer"),
               ([dict(events=[]),earlier,scene],obj,"titles"),
               ([dict(earlier,words="instruction"),earlier,scene],obj,"captions"),
               ([dict(events=[dict(id=0)])]*2+[scene],obj,"landing result")]
        for scenes,actor,reason in cases:
            with self.assertRaisesRegex(ValueError,reason):
                prove(dict(scenes=scenes),actor,None,"explanation",None)
