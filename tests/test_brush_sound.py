"""A synthetic in-memory timing test; it never reads a capture/job or plays audio."""
import bisect
import unittest

import numpy as np
from PIL import Image, ImageDraw

from backend.cinema.action_clock import position
from backend.cinema.brush_sound import cue, texture


class LocalClip:
    def __init__(self,appear,color,width):
        self.frames=[]
        self.times=[i/10 for i in range(11)]
        for extension in appear:
            frame=Image.new('RGB',(640,400),'white')
            if extension:
                ImageDraw.Draw(frame).line((174,185,174+extension,202),fill=color,width=width)
            self.frames.append(frame)

    def get(self,f):
        index=max(0,bisect.bisect_right(self.times,f+1e-8)-1)
        return self.frames[index],index


def prepared(reveal,clip):
    return dict(proved=True,op='ink',surface={'kind':'ink-canvas'},resultROI=[.51,.48,.58,.26],
                times=clip.times,sourceRange=[0.,1.]), dict(role='result',start=2.,frames=86,
                actionClock=dict(actionFrame=10,revealFrame=reveal,lockedFrame=reveal+4,
                                 actionSource=0.,firstStableSource=1.,resultSec=2.+reveal/30))


class BrushTest(unittest.TestCase):
    def test_motion_and_sound_follow_source_not_static_result(self):
        c=LocalClip((0,0,0,15,35,56,86,111,150,188,220),'#205486',7)
        row,seg=prepared(33,c);short=cue(c,row,seg,position)
        self.assertEqual(short['harmony']['voicing'],'cool')
        self.assertEqual(short['harmony']['time'],3.1)
        f=short['friction']
        self.assertGreater(f['time'],seg['start']+10/30)
        self.assertLessEqual(f['until'],short['harmony']['time'])
        long=LocalClip((0,0,12,22,51,74,105,139,178,220,249),'#a53e18',16)
        rr,ss=prepared(51,long);slow=cue(long,rr,ss,position)
        self.assertEqual(slow['harmony']['voicing'],'warm')
        g=slow['friction']
        self.assertGreater(g['until']-g['time'],f['until']-f['time'])
        self.assertGreater(float(np.mean(g['energy'])),float(np.mean(f['energy'])))
        for e in (f,g):
            signal=texture(e,48000)
            self.assertEqual(signal.shape,(round((e['until']-e['time'])*48000),2))
            self.assertEqual(signal.dtype,np.float32)
            self.assertTrue(np.array_equal(signal,texture(e,48000)))
            self.assertTrue(np.all(signal[[0,-1]]==0))
            self.assertGreater(float(np.sqrt(np.mean(signal**2))),.003)
            self.assertLess(float(np.max(np.abs(signal))),.14)
        frozen=LocalClip((0,)*11,'#111111',16)
        rr,ss=prepared(51,frozen)
        self.assertIsNone(cue(frozen,rr,ss,position)['friction'])
        flash=LocalClip((0,)*10+(225,),'#111111',16)
        rr,ss=prepared(51,flash)
        self.assertEqual(cue(flash,rr,ss,position),{'friction':None,'harmony':None})
        rr,ss=prepared(51,long);rr['mediaSource']='operator_recording_matched_to_verified_step'
        self.assertIsNone(cue(long,rr,ss,position)['friction'])


if __name__=='__main__':
    unittest.main()
