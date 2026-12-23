from dataclasses import dataclass
import unittest

from PIL import Image, ImageDraw

from backend.cinema import default_native_hook as hook
from backend.cinema.comparison_lens import NATIVE, _bbox_px, _view


@dataclass
class Clip:
    row: dict
    before: Image.Image
    after: Image.Image
    final: int = 12

    def get(self, p):
        return (self.after, self.final) if p == 1 else (self.before, 4)


class DefaultHookTest(unittest.TestCase):
    def test_real_original_regions_or_no_teaser(self):
        bare = dict(proved=True, mediaSource=next(iter(NATIVE)), file="take00.clip",
                    hash="e" * 64, sourceFrames=[4, 12])
        for box in ((1570, 18, 1599, 49), (3, 740, 1599, 808)):
            with self.subTest(box=box):
                x1, y1, x2, y2 = box
                roi = [(x1 + x2) / 3200, (y1 + y2) / 2000, (x2 - x1) / 1600, (y2 - y1) / 1000]
                before = Image.new("RGB", (1600, 1000), (238, 237, 236))
                after = before.copy()
                ImageDraw.Draw(after).rectangle((x1+3, y1+2, min(x1+36, x2-1), y1+20), fill=(31, 74, 111))
                row = dict(bare, resultROI=roi)
                clip = Clip(row, before, after)
                plan = hook.select(row, clip)
                self.assertIsNotNone(plan)
                output, proof = hook.frame(clip, row, plan, .5)
                self.assertEqual(proof["kind"], "native-default-result-preview")
                self.assertTrue(proof["qualifiedForDecode"])
                layer, = proof["layers"]
                self.assertEqual(layer["sourceFrame"], 12)
                self.assertEqual(layer["sourceResultROI"], roi)
                x0, y0, x3, y3 = _bbox_px(roi, after.size)
                l, t, r, b = layer["sourceCrop"]
                self.assertTrue(l <= x0 and t <= y0 and r >= x3 and b >= y3)
                x, y, w, h = layer["targetRect"]
                self.assertEqual(output.crop((x, y, x + w, y + h)).tobytes(),
                                 _view(after, layer["sourceCrop"], layer["targetRect"]).tobytes())
                self.assertIsNone(hook.select(row, Clip(row, before, before)))
                self.assertIsNone(hook.select(row, Clip(row, before, after, final=13)))
                self.assertIsNone(hook.select(row, Clip(dict(row, hash="f" * 64), before, after)))
                self.assertIsNone(hook.select(dict(row, proved=False), clip))
                # A second ROI only enters the crop through explicit trusted identity metadata.
                identity = [.17, .60, .11, .12]
                with_id = dict(row, identityVerified=True, verifiedIdentityROI=identity)
                linked = hook.select(with_id, Clip(with_id, before, after))
                self.assertIsNotNone(linked)
                _, layer_map = hook.frame(Clip(with_id, before, after), with_id, linked, 1)
                self.assertEqual(layer_map["identityLayer"]["sourceResultROI"], identity)


if __name__ == "__main__":
    unittest.main()
