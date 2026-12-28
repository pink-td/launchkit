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


class Alignment(TestCase):
    def test_clock_layout_state_and_pixels(self):
        from plates import align, save
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root/"layers"/"anchor"
            folder.mkdir(parents=True)
            ref = folder/"before.png"
            image = Image.new("RGB",(384,216),"white")
            image.paste("navy",(10,40,80,65))
            image.save(ref)
            original = ref.read_bytes()
            image.paste("red",(10,40,80,65))
            image.save(root/"other.png")
            other = (root/"other.png").read_bytes()
            (root/"video.bin").write_bytes(original+other)
            save(root/"time.json",dict(frames=[[1,len(original)],[2,len(other)]]))
            row = dict(url="/items",text="ready",inputs=["active"],nodes=[["button","OK",45,52,70,25]])
            event = dict(id=1, at=.9, until=1.6, nodes=row["nodes"])
            obj = dict(id="anchor", source=sha(ref),
                       meta=dict(box=[10,40,80,65],viewport=[384,216]))
            self.assertEqual(align(root,event,row,row,obj)["frame"],0)
            with self.assertRaisesRegex(ValueError,"recorded point"):
                anchor = folder.rename(folder.parent/"anchor-1-0")
                try:
                    align(root,dict(event,x=200,y=50),row,row,dict(obj,id=anchor.name))
                finally:
                    anchor.rename(folder)
            for change in (dict(url="/other"),dict(inputs=["pending"]),dict(text="waiting"),
                           dict(nodes=[["button","OK",48,52,70,25]])):
                with self.assertRaisesRegex(ValueError,"layout"):
                    align(root,event,row,dict(row,**change),obj)
            with self.assertRaisesRegex(ValueError,"clock|anchor"):
                align(root,dict(event,at=1.2),row,row,obj)
            with self.assertRaisesRegex(ValueError,"pixel drift"):
                align(root,dict(event,until=2),row,row,obj)
