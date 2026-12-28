from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
import subprocess as sp
from audit import FF, check_delivery


class Delivery(TestCase):
    def test_joint_mux_failures(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)
            def ff(*args):
                sp.run([FF,"-nostdin","-loglevel","error",*map(str,args)],check=True)
            master=f/"master.wav"
            ff("-f","lavfi","-i","anoisesrc=color=pink:d=1:r=48000:seed=41:amplitude=0.3","-ac",2,master)
            clip=f/"source.mp4"
            ff("-f","lavfi","-i","testsrc2=s=1920x1080:r=30:d=1","-preset","ultrafast",clip)
            with self.assertRaisesRegex(ValueError,"audio"):
                check_delivery(clip,master,30)
            for name,opts in [
                ("clean",["-c:v","copy"]),
                ("black",["-vf","drawbox=color=black:t=fill:enable=eq(n\\,15)","-preset","ultrafast"]),
                ("short",["-c:v","copy","-t","0.7"]),
                ("tail",["-c:v","copy","-af","atrim=end=0.7"]),
                ("swap",["-c:v","copy","-af","areverse"]),
                ("mono",["-c:v","copy","-ac","1"])]:
                target=f/(name+".mp4")
                ff("-i",clip,"-i",master,*opts,"-c:a","aac","-b:a","256k",target)
                if name=="clean":
                    self.assertEqual(check_delivery(target,master,30)["frames"],30)
                else:
                    with self.subTest(name=name), self.assertRaises(ValueError):
                        check_delivery(target,master,30)

    def test_clock_keeps_frame_numbers_and_pts(self):
        from audit import frame_clock
        rows = ["frame:0 pts:0 pts_time:0","frame:1 pts:3000 pts_time:0.0333333"]
        self.assertTrue(frame_clock("\n".join(rows),2))
        for second in ("","frame:0 pts:3000 pts_time:0.0333333",
                       "frame:1 pts:3200 pts_time:0.0355556"):
            self.assertFalse(frame_clock(rows[0]+"\n"+second,2))
