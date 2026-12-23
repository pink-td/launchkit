import unittest
import numpy as np
from backend.cinema.sound_check import summarize
class AudioQCTests(unittest.TestCase):
    def test_good_and_missing_or_silent(self):
        x=np.rint(4200*np.sin(np.arange(16000*4)*.18)).astype('<i2')
        meter={'input_i':'-14','input_tp':'-2.2','input_lra':'3'}
        self.assertTrue(summarize(meter,x.tobytes(),4)['humanMusicalReviewRequired'])
        for opts in ({'input_i':'-inf'},{'input_tp':'.5'},{'input_lra':'nan'}):
            with self.assertRaises(ValueError):summarize({**meter,**opts},x.tobytes(),4)
        x[16000:36000]=0
        with self.assertRaises(ValueError):summarize(meter,x.tobytes(),4)
        with self.assertRaises(ValueError):summarize(meter,x.tobytes(),3)
