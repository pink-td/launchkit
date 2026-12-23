import hashlib
from io import BytesIO
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from PIL import Image
from tools import local_image_sample as raster


class RasterSampleTest(unittest.TestCase):
    def test_bytes_and_native_chooser_contract(self):
        data = raster.sample()
        self.assertEqual(hashlib.sha256(data["buffer"]).hexdigest(), raster.SHA256)
        with Image.open(BytesIO(data["buffer"])) as image:
            self.assertEqual((image.mode, image.size), ("RGB", (384, 256)))
            for a in data["anchors"]:
                x, y = int(a["x"] * 384), int(a["y"] * 256)
                radius = a["half_size"]
                self.assertEqual(set(image.crop((x - radius, y - radius, x + radius + 1, y + radius + 1)).getdata()), {a["rgb"]})
            self.assertEqual(image.getpixel((316, 24)), (245, 231, 198))
            self.assertEqual(image.getpixel((335, 25)), (24, 34, 56))
        fact = dict(index=3, fieldIndex=0, fieldId="picker", triggerId="open",
                    kind="button", label="Open image", box=[10, 20, 30, 40], direct=False, stamp=123)
        calls = []
        trigger = SimpleNamespace(evaluate=lambda js: fact, click=lambda **_: calls.append("click"),
                                  hover=lambda **_: calls.append("hover"))
        loc = SimpleNamespace(evaluate_all=lambda js: [fact],
                              nth=lambda index: SimpleNamespace(element_handle=lambda **_: trigger))
        page = SimpleNamespace(url="https://preview.invalid/index.html", locator=lambda _: loc)
        actual = dict(fact, index=-1)
        chooser = SimpleNamespace(page=page, element=SimpleNamespace(evaluate=lambda *_: actual),
                                  set_files=lambda payload, **_: calls.append(payload))

        class Event:
            def __enter__(self):
                return SimpleNamespace(value=chooser)

            def __exit__(self, *_):
                pass

        page.expect_file_chooser = lambda **_: Event()
        row, = raster.candidate_rows(page)
        self.assertEqual((row["i"], row["tag"]), (50003, "native-raster-picker"))
        raster.hover_sample(page, row)
        self.assertEqual(calls, ["hover"])
        with patch.dict(sys.modules, {"playwright.sync_api": SimpleNamespace(TimeoutError=TimeoutError)}):
            actual["fieldId"] = "wrong"
            with self.assertRaises(raster.Rejected):
                raster.apply_sample(page, row)
            self.assertEqual(calls, ["hover", "click"])
            actual["fieldId"] = "picker"
            self.assertIs(raster.apply_sample(page, row)["proof"], False)
            self.assertEqual(calls[-1], {k: data[k] for k in ("name", "mimeType", "buffer")})
        page.url = "https://example.invalid/"
        with self.assertRaises(raster.Rejected):
            raster.candidate_rows(page)
        page.url = "https://preview.invalid/index.html"
        loc.evaluate_all = lambda _: [fact, dict(fact, index=4, fieldIndex=1)]
        self.assertEqual(raster.candidate_rows(page), [])
        script = raster._FACTS + r"""
const assert = require('node:assert/strict');
const mock=(innerText,title,aria='')=>({
  innerText, localName:'label',matches:()=>true,
  getAttribute(name){return {'title':title,'aria-label':aria}[name]||null;}
});
assert.equal(triggerLabel(mock('Open','Open Image')), 'Open Image');
assert.equal(triggerLabel(mock('Open','Import Image')), '');
assert.equal(triggerLabel(mock('Open','Open Image from remote')), '');
assert.equal(triggerLabel(mock('Open','Open Image','Open Account')), '');
assert.equal(triggerLabel(mock('Open','','Open Image')), '');
"""
        subprocess.run(["node", "-"], input=script, text=True, check=True, timeout=5)


if __name__ == "__main__":
    unittest.main()
