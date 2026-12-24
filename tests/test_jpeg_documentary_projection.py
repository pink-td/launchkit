import io
import unittest
from PIL import Image
from backend import jpeg_documentary_projection as J


def jpeg(orientation=None):
    with io.BytesIO() as output:
        im=Image.new("RGB",(640,360),(40,70,122))
        e=Image.Exif()
        if orientation is not None:
            e[274]=orientation
            e[270]="Synthetic opaque example field"
        im.save(output,format="JPEG",exif=e if orientation is not None else b"")
        return output.getvalue()


class DocumentJPEG(unittest.TestCase):
    def test_opaque_exif_removed_without_changing_pixels(self):
        source=jpeg(1)
        cleaned,removed=J.project(source)
        self.assertTrue(removed)
        self.assertNotIn(b"Synthetic opaque example field",cleaned)
        self.assertNotIn(b"Exif\x00\x00",cleaned)
        with Image.open(io.BytesIO(source)) as im,Image.open(io.BytesIO(cleaned)) as got:
            self.assertIn("exif",im.info)
            self.assertNotIn("exif",got.info)
            self.assertEqual(im.tobytes(),got.tobytes())
        self.assertEqual(J.project(cleaned),(cleaned,False))

    def test_rotated_compound_and_additional_blocks_rejected(self):
        safe=jpeg(1)
        ex=next(p for p in range(len(safe)) if safe[p:p+2]==b"\xff\xe1")
        end=ex+2+int.from_bytes(safe[ex+2:ex+4],"big")
        for bad in (jpeg(6),safe[:end]+safe[ex:end]+safe[end:],
                    safe[:2]+b"\xff\xe2\x00\x05abc"+safe[2:],
                    safe+safe,safe+b"tail",safe[:-2]+b"\xff\xe1\x00\x05abc\xff\xd9"):
            with self.subTest(left=bad[:5]),self.assertRaises(J.ProjectionBlocked):
                J.project(bad)


if __name__=="__main__":
    unittest.main()
