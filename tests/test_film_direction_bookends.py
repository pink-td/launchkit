"""Supported prompt instructions may independently tune opening and result hold."""
import unittest
from backend import film_direction as D


class FilmBookendTests(unittest.TestCase):
    def test_main_home_suggested_prompt_tunes_both_bookends(self):
        direction=D.from_prompt("\u8282\u594f\u5feb\u4e00\u70b9\uff0c\u628a\u6210\u54c1\u591a\u7559\u51e0\u79d2")
        self.assertEqual(direction['pacing'],'quick-start-result-hold')
        frames=[dict(role='hook',frames=56),dict(role='turn',frames=200,sourceStart=12),
                dict(role='end',frames=105,nativeHoldFrames=82)]
        steps=dict(frames[1])
        D.apply_timing(frames,direction,30)
        self.assertEqual(frames[0]['frames'],44)
        self.assertEqual(frames[1],steps)
        self.assertEqual(frames[-1]['frames'],138)
        self.assertEqual(frames[-1]['nativeHoldFrames'],115)

    def test_ambiguous_global_pacing_is_not_silently_reinterpreted(self):
        self.assertIsNone(D.from_prompt("Fast-paced and slow-paced")['pacing'])

    def test_final_length_and_original_opening_floor(self):
        direction=D.from_prompt("quick opening; hold the result")
        frames=[dict(role='hook',frames=29),dict(role='turn',frames=795),
                dict(role='end',frames=72,nativeHoldFrames=60)]
        D.apply_timing(frames,direction,30)
        self.assertEqual(frames[0]['frames'],29)
        self.assertEqual(frames[1]['frames'],795)
        self.assertEqual(sum(s['frames'] for s in frames),900)
        self.assertEqual(frames[-1]['nativeHoldFrames'],64)


if __name__=='__main__':
    unittest.main()
