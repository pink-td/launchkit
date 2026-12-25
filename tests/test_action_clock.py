import unittest
from backend.cinema.action_clock import markers,position
class ClockTests(unittest.TestCase):
 def test_observed_source_points_land_on_named_frames(self):
    row={'sourceClock':{'act':.07,'settle':.64},'actions':[{}],'resultKind':'svg'}
    s={'start':4.12,'end':9.12,'frames':150}
    m=markers(row,s,115)
    self.assertAlmostEqual(position(m,0),0);self.assertAlmostEqual(position(m,m['actionFrame']),.07)
    self.assertAlmostEqual(position(m,m['revealFrame']),.64)
    vals=[position(m,k) for k in range(150)]
    self.assertEqual(vals,sorted(vals));self.assertTrue(all(x==1 for x in vals[round(150*.78):]))
    self.assertLess(abs(m['actionSec']-(s['start']+m['actionFrame']/30)),1e-5)
 def test_first_actual_file_import_is_not_stretched_while_original_frames_are_retained(self):
    s=dict(role="setup",start=2.22,frames=149,visibleStoryPacing="object-journey")
    source=dict(act=.12,settle=.67,recordedSeconds=1.21,verifiedFileArrivalSamples=[.18,.27,.36,.52,.60])
    row=dict(sourceClock=source,resultKind="native-raster",actions=[{}])
    old=markers(row,s,100)
    new=markers(row,s,100,video_only=True)
    self.assertGreaterEqual(old["revealFrame"]-new["revealFrame"],15)
    self.assertEqual((new["actionFrame"],new["lockedFrame"]),(old["actionFrame"],old["lockedFrame"]))
    self.assertGreaterEqual(new["resultSec"]-new["actionSec"],(.67-.12)*1.21)
    self.assertEqual([v for _,v in new["originalFileArrivalKnots"]],[.12,.18,.27,.36,.52,.60,.67])
    for k,p in new["originalFileArrivalKnots"]:self.assertAlmostEqual(position(new,k),p)
    seq=[position(new,k) for k in range(s["frames"])]
    self.assertEqual(seq,sorted(seq))
    self.assertTrue(all(p==1. for p in seq[round(149*.78):]))
    self.assertEqual(markers(row,dict(s,role="result"),100,video_only=True),old)
    self.assertEqual(markers(row,s,100,video_only=False),old)
 def test_late_or_untrustworthy_arrival_is_not_retimed(self):
    s=dict(role="setup",start=2.22,frames=149,visibleStoryPacing="object-journey")
    for samples,span in (([.32,.29],1),([.2,.3],9),([.2,.8],1),([.25,.3],.1),([],2)):
        row=dict(sourceClock=dict(act=.12,settle=.67,recordedSeconds=span,verifiedFileArrivalSamples=samples))
        self.assertEqual(markers(row,s,100),markers(row,s,100,video_only=True))
 def test_no_fake_event_for_missing_clock(self):
    self.assertIsNone(markers({},dict(frames=120,start=2),95))
    with self.assertRaises(ValueError):markers({'sourceClock':{'act':.9,'settle':.3}},dict(frames=120,start=2),95)
