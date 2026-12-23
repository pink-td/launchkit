"""Local-only audio regressions, no repositories, model calls or GPU needed."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import wave

import numpy as np
from backend.editing.score import SR, compose


def make_clip(events):
    plan = {
        'studio': {}, 'soundtrack': 'Pivot', 'bpm': 114, 'events': events,
        'shots': [dict(start=i*3, end=i*3+3, energy=.25+i*.17,
                       visual='motion', beats=[], role='peak' if i==3 else 'build')
                  for i in range(5)],
    }
    with TemporaryDirectory() as tmp:
        out = Path(tmp)/'take.wav'
        compose(plan,15,out)
        with wave.open(str(out)) as file:
            assert file.getframerate()==SR and file.getnchannels()==2
            return np.frombuffer(file.readframes(file.getnframes()),'<i2').reshape(-1,2).astype(float)/32768.


class TestStudioScore(unittest.TestCase):
    def test_dynamics_and_codec_margin(self):
        actions = 'tap tick key press ping drop slide sweep win switch reverse stop'.split()
        audio = make_clip([dict(time=.5+i,action=x,gain=.25) for i,x in enumerate(actions)])
        self.assertEqual(audio.shape,(SR*15,2))
        self.assertLess(abs(audio).max(),.80)
        self.assertGreater(np.mean(audio**2)**.5,.085)
        self.assertGreater(np.mean(audio[6*SR:9*SR]**2),np.mean(audio[:3*SR]**2)*1.5)
        self.assertLess(np.max(np.abs(audio[-16:])),.002)

    def test_non_grid_tap_and_exact_repeat(self):
        event = dict(time=3.713,action='tap',gain=.55)
        a = make_clip([event])
        b = make_clip([])
        self.assertTrue(np.array_equal(a,make_clip([event])))
        n = round(SR*event['time'])
        diff = abs(a-b)
        self.assertGreater(diff[n:n+960].max(),.15)
        self.assertLess(diff[n-9600:n-4000].max(),.02)
