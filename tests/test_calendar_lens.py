from copy import deepcopy
import unittest

from PIL import Image, ImageDraw
from backend.cinema import calendar_lens as lens
from backend.cinema.comparison_lens import NATIVE, _view


class CalendarLensTest(unittest.TestCase):
    def test_opaque_date_title_and_independently_mapped_date_header(self):
        rows = []
        for i, probe in enumerate(("calendar:commit", "calendar:day")):
            roi = ([.42, .42, .12, .13], [.75, .47, .27, .06])[i]
            surface = dict(kind="native-calendar", key="/", date="2026-12-24",
                           scope="studio/calendar/v1", phase=probe, beforeSig=str(i) * 64,
                           afterSig=str(i + 1) * 64, linkedCommit="1" * 64 if i else None,
                           resultROI=roi, sameDocVerified=True)
            surface.update(headerROI=[.65, .31, .18, .08]) if i else surface.update(nativeDayBeforeROI=roi)
            rows.append(dict(proved=True, mediaSource=next(iter(NATIVE)), resultKind="native-calendar",
                             file="take00.clip", hash="a" * 64, sourceFrames=[i * 7, i * 7 + 6],
                             actions=[dict(op="calendar_step", probe=probe)], surface=surface,
                             resultROI=roi, linkage=("same_native_calendar_date_retained_event_for_readback"
                                                    if i else "pinned_verified_seed")))
        plan = lens.select(rows)
        self.assertEqual(plan["date"], "2026-12-24")

        class Clip:
            def __init__(self, index):
                self.index = index

            def get(self, pos):
                im = Image.new("RGB", (1600, 1000), (236, 224, 212))
                d = ImageDraw.Draw(im)
                d.rectangle((600, 320, 774 + 101 * self.index, 590), outline=(43, 47, 49), width=6)
                return im, self.index * 7 + (6 if pos == 1 else 0)

        clips = [Clip(0), Clip(1)]
        _, hook = lens.opening({}, clips, rows, plan, .5)
        self.assertEqual(hook["layers"][0]["sourceFrame"], 0)
        self.assertTrue(hook["layers"][0]["controlROI"])
        for u in (0, 1):
            im, proof = lens.closing({}, clips, rows, plan, u)
            self.assertTrue(proof["qualifiedForDecode"])
            title = proof["layers"][1]
            header = proof["headerLayer"]
            self.assertEqual(header["sourceResultROI"], rows[1]["surface"]["headerROI"])
            for key in ("sourceFrame", "sourceCrop", "targetRect"):
                self.assertEqual(header[key], title[key])
            self.assertNotEqual(header["resultROI"], title["resultROI"])
            for clip, layer in zip(clips, proof["layers"]):
                src, index = clip.get(1)
                x, y, w, h = layer["targetRect"]
                self.assertEqual(layer["sourceFrame"], index)
                self.assertEqual(layer["opacity"], 1.)
                self.assertEqual(im.crop((x, y, x + w, y + h)).tobytes(),
                                 _view(src, layer["sourceCrop"], layer["targetRect"]).tobytes())
        invalid = deepcopy(rows)
        invalid[1]["surface"]["date"] = "2026-12-25"
        self.assertIsNone(lens.select(invalid))
        invalid = deepcopy(rows)
        invalid[1]["surface"]["linkedCommit"] = "z" * 64
        self.assertIsNone(lens.select(invalid))


if __name__ == "__main__":
    unittest.main()
