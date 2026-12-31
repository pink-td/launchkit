import unittest
from reel import response_wait


class ResponseWait(unittest.TestCase):
    def test_static_blink_and_old_frames_do_not_delay_capture(self):
        for stamps in ([],[.2],[.1,.2,.3],[.2,.8,1.2]):
            state=dict(start=10,frames=[[t,10] for t in stamps])
            self.assertEqual(response_wait(state,11.23,14.23,False,None)[0],"idle")

    def test_real_motion_gets_a_tail_but_loops_are_bounded(self):
        state=dict(start=10,frames=[[t,10] for t in [1.1,1.18,1.21]])
        status,last=response_wait(state,11.23,14.23,False,None)
        self.assertEqual(status,"wait")
        self.assertEqual(response_wait(state,11.65,14.23,False,last)[0],"wait")
        self.assertEqual(response_wait(state,12,14.23,False,last)[0],"idle")
        self.assertEqual(response_wait(state,13,14.23,True,None)[0],"wait")
        self.assertEqual(response_wait(state,14.24,14.23,True,None)[0],"limit")

    def test_clock_preserves_measured_motion_until_a_readable_result(self):
        from phrasing import result_window,constraints
        from sequence import compile_cut
        from test_continuous_action import example
        d,assets=example()
        event=assets["events"][0]
        del d["scenes"][0]["landingDetail"]
        event.update(settling=dict(status="idle",lastMotion=2.4))
        plan=compile_cut(d,assets)
        scene=plan["scenes"][0]
        self.assertEqual(result_window(scene,60),11)
        scene["attention"]=dict(readFrames=20)
        with self.assertRaisesRegex(ValueError,"new cut"):
            constraints(plan)
        event["settling"].update(status="limit")
        self.assertNotIn("resultPhase",compile_cut(d,assets)["events"][0])
