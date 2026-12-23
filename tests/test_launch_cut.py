"""Timing stays derived from the same original capture and reserves a readable result."""
import copy
import unittest

from backend.cinema.action_clock import markers,position
from backend.cinema.launch_cut import select


class LaunchCutTests(unittest.TestCase):
    def _readout(self):
        rows=[]
        for i,phase in enumerate(('text-metrics:first','text-metrics:contrast')):
            surf=dict(kind='native-text-metrics',key='metric-lens',inputKey='text',resultKey='metric-output',labelKey='metric-label',
                      probe=phase,beforeSig=str(i)*64,afterSig=str(i+1)*64)
            rows.append(dict(proved=True,op='text_metrics_step',file='capture.clip',hash='a'*64,
                             sourceFrames=[22*i,22*i+21],sourceClock=dict(act=.18,settle=.7,recordedSeconds=1.6),surface=surf))
        return rows

    def test_short_initial_view_and_exact_clock_hold(self):
        rows=self._readout();plan=select(rows,30)
        self.assertEqual(plan[0],'launch-native-metrics')
        self.assertGreaterEqual(sum(plan[1])/30,15)
        self.assertLess(plan[1][0]/30,1.7)
        clock=markers(rows[0],dict(frames=plan[1][1],start=plan[1][0]/30,visibleStoryPacing=plan[0]),108,30)
        self.assertLess(clock['actionSec'],2.5)
        self.assertAlmostEqual(position(clock,clock['actionFrame']),.18)
        self.assertAlmostEqual(position(clock,clock['revealFrame']),.70)
        self.assertGreaterEqual(sum(plan[1][:2])/30-clock['lockedSec'],1.3)
        for attr,val in (('mediaSource','operator_recording_matched_to_verified_step'),('proved',False),('sourceFrames',[0,21]),('hash','b'*64)):
            fake=copy.deepcopy(rows)
            fake[1][attr]=val
            self.assertIsNone(select(fake,30))
        fake=copy.deepcopy(rows);fake[1]['surface']['beforeSig']='unlinked'
        self.assertIsNone(select(fake,30))
