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
 def test_no_fake_event_for_missing_clock(self):
    self.assertIsNone(markers({},dict(frames=120,start=2),95))
    with self.assertRaises(ValueError):markers({'sourceClock':{'act':.9,'settle':.3}},dict(frames=120,start=2),95)
