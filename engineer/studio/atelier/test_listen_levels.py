from unittest import TestCase
from listening_review import corrections


class MatchedLevels(TestCase):
    def test_only_attenuate_louder_candidate(self):
        self.assertEqual(corrections([[-16,-1.5],[-15.7,-2]]),[0,-.3])
        self.assertEqual(corrections([[-15.7,-1.5],[-16,-2]]),[-.3,0])
        self.assertEqual(corrections([[-16,-1.5],[-16,-2]]),[0,0])

    def test_clipping_or_out_of_range_cannot_be_hidden(self):
        for row in [[-16,0],[-16,1],[-30,-1],[-9,-1]]:
            with self.assertRaises(ValueError):
                corrections([[-16,-2],row])

    def test_real_aac_pair_one_silent_picture(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        import subprocess
        from listening_review import export_pair, FF
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            picture=root/"silent.mp4"
            def render(src,target):
                subprocess.run([FF,"-v","error","-f","lavfi","-i",src,str(target)],check=True)
            render("color=black:s=160x90:r=30:d=3",picture)
            masters={tag:root/(tag+".wav") for tag in "AB"}
            for tag,gain in (("A",.19),("B",.23)):
                render(f"anoisesrc=d=3:c=white:a={gain}:s=9:r=48000",masters[tag])
            rows=export_pair(picture,masters,root/"matched",90)
            self.assertLess(rows["B"]["gain"],0)
            self.assertEqual(rows["A"]["gain"],0)
            with self.assertRaisesRegex(ValueError,"duration"):
                export_pair(picture,masters,root/"wrong",89)
