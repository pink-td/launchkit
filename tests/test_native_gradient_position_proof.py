import unittest
from tools.native_gradient_position_proof import gradient,observation,verify

def state(pos, css_pos=None, color='993300', angle=90, other=70):
    css=f"linear-gradient({angle}deg, /* Native output */ #001122 0%, #{color} {css_pos or pos}%, #536590 {other}%, #ccaacc 100%)"
    rgb=tuple(int(color[i:i+2],16) for i in (0,2,4))
    rgb='rgb('+', '.join(map(str,rgb))+')'
    paint=f"linear-gradient({angle}deg, rgb(0, 17, 34) 0%, {rgb} {pos}%, rgb(83, 101, 144) {other}%, rgb(204, 170, 204) 100%)"
    return observation(paint,css,str(pos)+" %")


class GradientPositionTest(unittest.TestCase):
    def test_exact_two_witnesses_and_cold_replays(self):
        a,b=state(32),state(43.5)
        self.assertEqual(verify((a,a),(a,b),(a,b)),
                         {'selectedColor':'#993300','fromPercent':'32','toPercent':'43.5'})

    def test_only_one_stop_and_both_native_witnesses(self):
        a,b=state(32),state(43.5)
        for wrong in (state(43.5,css_pos=44), state(43.5,color='982255'),
                      state(43.5,other=76),state(43.5,angle=91)):
            self.assertIsNone(verify((a,a),(a,b),(a,wrong)))
        self.assertIsNone(verify((a,b),(a,b),(a,b)))

    def test_parse_ambiguity_or_non_gradient(self):
        g='linear-gradient(90deg, #112233 0%, #334455 32%, #443399 100%)'
        self.assertIsNotNone(gradient(g))
        for bad in (g+', url(test)', g.replace('32','0'),g.replace('90deg','to right'),
                    g.replace('32%','calc(32%)'),g.replace('100%','100%,')):
            self.assertIsNone(gradient(bad))
        self.assertIsNone(observation(g,g,'31%'))
