from copy import deepcopy
import unittest

from PIL import Image
from backend.cinema import raster_lens
from backend.cinema.comparison_lens import NATIVE, _view


class RasterLensTest(unittest.TestCase):
    def test_two_proved_native_panes(self):
        rows = []
        for i, phase in enumerate(("raster:import", "raster:grayscale")):
            surface = dict(kind="native-raster", scope="synthetic-raster-affine-v1", phase=phase,
                           assetSha256=raster_lens.SHA256, blankMarginsOnly=True, key="canvas:editor",
                           size=[1600, 1000], documentStamp=3, beforeSig=str(i) * 64,
                           afterSig=str(i + 1) * 64, visibleAssetRect=[340, 200, 900, 600])
            rows.append(dict(proved=True, mediaSource=next(iter(NATIVE)), resultKind="native-raster",
                             file="take00.clip", hash="a" * 64, sourceFrames=[i * 7, i * 7 + 6],
                             actions=[dict(op="raster_scene", probe=phase)], surface=surface,
                             resultROI=[.49375, .5, .5625, .6], linkage=(
                                 "same_native_imported_image_changed_in_place" if i else "pinned_verified_seed")))
        plan = raster_lens.select(rows)
        self.assertIsNotNone(plan)

        class Clip:
            def __init__(self, color, index):
                self.image = Image.new("RGB", (1600, 1000), color)
                self.index = index

            def get(self, position):
                if position != 1:
                    raise AssertionError("Only proved result frames may be used")
                return self.image, self.index

        clips = [Clip((237, 106, 69), 6), Clip((164, 164, 164), 13)]
        proofs=[]
        for u in (0, .18, .30, .48, .63, .80, .94, 1):
            im, mapping = raster_lens.closing({}, clips, rows, plan, u)
            self.assertEqual(mapping["qualifiedForDecode"],u>=.30)
            actual=mapping["layers"]
            self.assertEqual([x["sourceFrame"] for x in actual],[6,13] if u>=.30 else [13])
            proofs.append([x["targetRect"] for x in actual])
            for layer in actual:
                expected=layer["sourceFrame"];clip=clips[0 if expected==6 else 1]
                x, y, w, h = layer["targetRect"]
                self.assertEqual(layer["opacity"], 1.)
                self.assertEqual(layer["sourceFrame"], expected)
                self.assertEqual(im.crop((x, y, x + w, y + h)).tobytes(),
                                 _view(clip.image, layer["sourceCrop"], layer["targetRect"]).tobytes())
        self.assertNotEqual(proofs[0],proofs[1])
        self.assertNotEqual(proofs[2],proofs[4])
        self.assertEqual(proofs[4],proofs[5])
        self.assertEqual(proofs[5],proofs[6])
        self.assertEqual(proofs[6],proofs[7])
        class WrongClip(Clip):
            pass
        with self.assertRaisesRegex(ValueError,"exact recorded outcome"):
            raster_lens.closing({},[clips[0],WrongClip((164, 164, 164),12)],rows,plan,.1)
        _, opening = raster_lens.opening({}, clips, rows, plan, .5)
        self.assertEqual(opening["layers"][0]["sourceFrame"], 6)
        light=deepcopy(rows)
        light[1]["surface"].update(phase="raster:brightness",brightnessControl="native-range-100-to-80")
        light[1]["actions"][-1]["probe"]="raster:brightness"
        light_plan=raster_lens.select(light)
        self.assertEqual(light_plan["kind"],"native-raster-brightness")
        _, bright_view=raster_lens.closing({}, [clips[0],Clip((190,85,55),13)], light, light_plan,1)
        self.assertEqual([k["sourceFrame"] for k in bright_view["layers"]],[6,13])
        light[1]["surface"]["brightnessControl"]="unverified"
        self.assertIsNone(raster_lens.select(light))
        invalid = deepcopy(rows)
        invalid[1]["surface"]["documentStamp"] = 4
        self.assertIsNone(raster_lens.select(invalid))
        invalid = deepcopy(rows)
        invalid[1]["surface"]["visibleAssetRect"][0] += 1
        self.assertIsNone(raster_lens.select(invalid))


if __name__ == "__main__":
    unittest.main()
