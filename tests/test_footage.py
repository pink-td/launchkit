import tempfile, unittest, zipfile
from pathlib import Path
from PIL import Image
from backend.acquisition.footage import retain

class Footage(unittest.TestCase):
    def test_reference_timing(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'animated.gif'
            imgs=[Image.new('RGB',(100,60),x) for x in ('red','green','blue','white')]
            imgs[0].save(f,'GIF',save_all=True,append_images=imgs[1:],duration=[200,110,150,100])
            entry=dict(name='asset2.img')
            with Image.open(f) as im:retain(im,entry,Path(d))
            self.assertEqual(entry['footage']['times'],[0,.2,.31,.46])
            self.assertAlmostEqual(entry['footage']['duration'],.56)
            with zipfile.ZipFile(Path(d)/'asset2.clip') as z:
                self.assertEqual(z.namelist(),['0.jpg','1.jpg','2.jpg','3.jpg'])
    def test_still_not_interactive(self):
        entry=dict(name='asset0.img')
        with tempfile.TemporaryDirectory() as d:
            retain(Image.new('RGB',(130,54)),entry,Path(d))
        self.assertNotIn('footage',entry)

