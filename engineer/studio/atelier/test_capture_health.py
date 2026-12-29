from unittest import TestCase
from record import capture_health


class CaptureHealth(TestCase):
    def test_freeze_dialog_and_missing_intermediate(self):
        data = dict(events=[dict(time=1,input=dict(op="drag"))],
                    gestures=[dict(start=1,end=1.32)],start=0,end=3)
        stamps=[0,.98,1.02,1.08,1.15,1.21,1.28,1.33,1.5]
        def check(t,frames):
            return capture_health(data,t,frames)
        healthy=check(stamps,list(range(len(stamps))))
        self.assertFalse(healthy["blocked"])
        self.assertTrue(healthy["holds"])
        self.assertTrue(check(stamps,[0]*len(stamps))["blocked"])
        self.assertTrue(check([0,1.01,1.31,2],[0,1,2,3])["blocked"])
        self.assertTrue(check([],[])["blocked"])
        data["dialogs"]=[dict(time=1.2,kind="confirm")]
        self.assertTrue(check(stamps,list(range(len(stamps))))["blocked"])

    def test_long_pause_not_a_failed_drag(self):
        data=dict(events=[dict(time=1,input=dict(op="wait"))],start=0,end=6)
        m=capture_health(data,[0,1,5],[1,1,1])
        self.assertFalse(m["blocked"])
        self.assertEqual(m["encodedFrames"],180)
        self.assertEqual(m["repeatedSource"],2)
        self.assertGreater(m["repeatedOutput"],170)

    def test_cache_cannot_bypass_retake(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from record import save
        from writers import recorded_motion_ok
        with TemporaryDirectory() as tmp:
            f=Path(tmp)
            save(f/"time.json",dict(events=[dict(input=dict(op="drag"))]))
            self.assertFalse(recorded_motion_ok(f,{}))
            save(f/"time.json",dict(events=[],dialogs=[dict(kind="confirm")]))
            self.assertFalse(recorded_motion_ok(f,{}))

    def test_coalesced_motion_never_leads_input(self):
        from sequence import pointer_path
        frames=[[i/30,4] for i in range(12)]
        g=dict(start=0,end=.30,points=[["move",i/60,i*10,20] for i in range(1,18)])
        samples=pointer_path(frames,g)
        self.assertGreater(len(samples),4)
        self.assertTrue(all(0<=lag<.1 and x/600<=frames[i][0] for i,x,y,lag in samples))
        self.assertEqual(samples[-1][1],170)

    def test_intermediate_changes_lost_at_delivery_rate(self):
        timing = dict(start=0,end=1,events=[dict(input=dict(op="drag"))],
                      gestures=[dict(start=.1,end=.9)])
        times = [i/60 for i in range(60)]
        values = [0 if 16<=i<=42 and i%2==0 else i for i in range(60)]
        report = capture_health(timing,times,values)
        span = report["gestures"][0]
        self.assertGreater(span["displayedStates"],3)
        self.assertLess(span["maxGap"],.1)
        self.assertGreater(span["displayedMaxGap"],.35)
        self.assertTrue(report["blocked"])
        self.assertEqual(report["sourceFrames"],60)
