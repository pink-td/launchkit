from copy import deepcopy
import unittest

from PIL import Image, ImageDraw
from backend.cinema import quiz_lens as lens
from backend.cinema.comparison_lens import NATIVE, _view


class QuizLensTest(unittest.TestCase):
    def test_real_opening_and_disjoint_question_results(self):
        rows = []
        for i, probe in enumerate(("quiz:start", "quiz:next")):
            surface = dict(kind="native-quiz", key="quiz:sample", scope="native-local-quiz-v1",
                           phase=probe, ordinal=i + 1, correctnessEvaluated=False,
                           beforeSig=str(i) * 64, afterSig=str(i + 1) * 64)
            rows.append(dict(proved=True, mediaSource=next(iter(NATIVE)), resultKind="native-quiz",
                             file="take00.clip", hash="a" * 64, sourceFrames=[i * 7, i * 7 + 6],
                             actions=[dict(op="quiz_step", probe=probe)], surface=surface,
                             resultROI=[.52, .49, .58, .14], control=[.48, .50, .15, .07], linkage=(
                                 "same_public_quiz_advanced_to_a_distinct_native_question" if i else "pinned_verified_seed")))
        plan = lens.select(rows)
        self.assertEqual(plan["ordinals"], [1, 2])

        class Clip:
            def __init__(self, index):
                self.index = index

            def get(self, position):
                im = Image.new("RGB", (1600, 1000), (238, 239, 247))
                d = ImageDraw.Draw(im)
                d.rectangle((633 + self.index * 15, 421, 945, 545), fill=(36, 46, 78))
                d.text((670, 468), "Actual glyph area", fill=(252, 248, 244))
                return im, self.index * 7 + (6 if position == 1 else 0)

        clips = [Clip(0), Clip(1)]
        _, hook = lens.opening({}, clips, rows, plan, .5)
        self.assertEqual(hook["layers"][0]["sourceFrame"], 0)
        self.assertTrue(hook["layers"][0]["controlROI"])
        for progress in (0, 1):
            output, result = lens.closing({}, clips, rows, plan, progress)
            self.assertTrue(result["qualifiedForDecode"])
            for clip, layer in zip(clips, result["layers"]):
                source, idx = clip.get(1)
                x, y, w, h = layer["targetRect"]
                self.assertEqual(layer["sourceFrame"], idx)
                self.assertTrue(layer["resultROI"])
                self.assertEqual(layer["opacity"], 1.)
                self.assertEqual(output.crop((x, y, x + w, y + h)).tobytes(),
                                 _view(source, layer["sourceCrop"], layer["targetRect"]).tobytes())
        invalid = deepcopy(rows)
        invalid[1]["surface"]["ordinal"] = 3
        self.assertIsNone(lens.select(invalid))
        invalid = deepcopy(rows)
        invalid[1]["surface"]["beforeSig"] = "c" * 64
        self.assertIsNone(lens.select(invalid))


if __name__ == "__main__":
    unittest.main()
