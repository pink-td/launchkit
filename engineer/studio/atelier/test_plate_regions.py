from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image
from plates import assess, load, sha


class Reconstruction(TestCase):
    def setUp(self):
        self.plate = Image.new("RGBA", (300,200), "white")
        self.obj = Image.new("RGBA", self.plate.size)
        self.box = (50,50,250,150)
        self.obj.paste((25,33,44,255), self.box)
        self.obj.putpixel((50,100), (20,30,100,128))
        self.ref = Image.alpha_composite(self.plate, self.obj)

    def test_maps(self):
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            assess(self.ref, self.plate, self.obj, self.box, out)
            report = load(out/"errors.json")
            self.assertEqual(set(report), {"edge","target","background"})
            for row in report.values():
                self.assertGreater(row["pixels"],0)
                self.assertEqual(row["peak"],0)
                self.assertEqual(sha(out/row["file"]),row["sha"])

    def test_local_damage(self):
        for point in ((50,100),(150,100),(45,90)):
            damaged = self.ref.copy()
            damaged.putpixel(point,(210,77,53,255))
            with self.assertRaisesRegex(ValueError, "local reconstruction"):
                assess(damaged, self.plate, self.obj, self.box)
