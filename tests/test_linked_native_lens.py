import unittest
from copy import deepcopy
from backend.cinema.linked_native_lens import HOLD_FRAMES,select,tighten,verified_frame


def pair(kind):
    def row(i):
        a,b=("a","b") if i==0 else ("b","c")
        surface=dict(kind=kind,key="native-work-area",beforeSig=a*64,afterSig=b*64)
        if kind=="native-timer":
            surface["phase"]=("timer:start","timer:pause")[i]
            linkage="same_native_clock_started_advanced_then_held"
        else:
            surface.update(labelROI=(.55,.5,.12,.04),barROI=(.35,.5,.20,.045),duration=3+i,startIndex=14)
            linkage="same_named_native_task_keeps_start_and_extends_its_actual_bar"
        return dict(proved=True,hash="f"*64,file="result.clip",sourceFrames=(4+10*i,10+10*i),
            firstVerifiedSourceFrame=6+10*i,resultROI=(.5,.5,.5,.12),sourceRange=(0.,.5),
            times=[x*.05 for x in range(21)],surface=surface,linkage=linkage if i else "pinned_verified_seed")
    return [row(0),row(1)]


class LinkedNativeTest(unittest.TestCase):
    def test_same_verified_result_identity_or_leave_original(self):
        for kind in ("native-timer","native-interval-chart"):
            rows=pair(kind)
            self.assertEqual(select(rows),kind)
            for bad in ("wrong_surface","segmented_clips","first_frame_missing","wrong_order","operator_media"):
                q=deepcopy(rows)
                if bad=="wrong_surface":q[1]["surface"]["beforeSig"]="c"*64
                if bad=="segmented_clips":q[0]["file"]="other.clip"
                if bad=="first_frame_missing":q[1]["firstVerifiedSourceFrame"]=None
                if bad=="wrong_order":q[1]["sourceFrames"]=(3,23)
                if bad=="operator_media":q[1]["mediaSource"]="operator_recording_matched_to_verified_step"
                with self.subTest(kind=kind,bad=bad):self.assertIsNone(select(q))

    def test_minimum_duration_and_compact_opening(self):
        for kind in ("native-timer","native-interval-chart"):
            seg=[{"frames":n} for n in (66,149,148,100)]
            tighten(seg,kind,30)
            self.assertLessEqual(seg[0]["frames"],38)
            self.assertGreaterEqual(sum(x["frames"] for x in seg),451)
            self.assertEqual(seg[1]["frames"],149)

    def test_real_time_reveal_cannot_round_earlier_than_source(self):
        row=pair("native-timer")[0]
        clock=dict(realTimeStartFrame=7,realTimeFrameCount=100,actionFrame=27)
        s=dict(frames=130,actionClock=clock)
        self.assertEqual(verified_frame(row,s),67) # First source index 6 at .30 in .00-.50 real time.
        s["frames"]=67+HOLD_FRAMES
        self.assertIsNone(verified_frame(row,s))


if __name__=="__main__":
    unittest.main()
