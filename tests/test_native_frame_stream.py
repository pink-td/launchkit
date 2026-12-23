import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from PIL import Image
from backend.cinema.frame_check import verify_encoded


class NativeFrameStreamTest(unittest.TestCase):
    def test_exact_color_bytes_and_order_with_shared_frames(self):
        ff=os.environ.get('FFMPEG') or shutil.which('ffmpeg')
        if not ff:
            self.skipTest('FFmpeg is required for the native decode integration test')
        flags=getattr(subprocess,'CREATE_NO_WINDOW',0)
        with tempfile.TemporaryDirectory(prefix='native-proof-fixture-') as folder:
            work=Path(folder);film=work/'film.mp4'
            subprocess.run([ff,'-hide_banner','-nostdin','-loglevel','error','-f','lavfi','-i',
                            'testsrc2=size=1920x1080:rate=30','-frames:v','12','-an','-threads','1',
                            '-pix_fmt','yuv420p','-c:v','libx264','-preset','ultrafast',str(film)],
                           check=True,timeout=20,creationflags=flags,stderr=subprocess.PIPE)
            samples=[];hashes=[]
            for i,(frame,roi) in enumerate(((9,(260,145,1100,550)),(3,(140,122,1240,600)),(9,(442,320,911,480)))):
                x,y,w,h=roi
                filt='select=eq(n'+chr(92)+','+str(frame)+'),format=rgb24,crop='+f'{w}:{h}:{x}:{y}'
                raw=subprocess.check_output([ff,'-hide_banner','-nostdin','-loglevel','error','-i',str(film),
                                             '-vf',filt,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','pipe:1'],
                                            timeout=10,creationflags=flags)
                hashes.append(hashlib.sha256(raw).hexdigest())
                image=Image.frombytes('RGB',(w,h),raw)
                name=f'original-{i}.png';image.save(work/name)
                samples.append({'frame':frame,'scene':i,'screenROI':roi,'ref':name})
            checked=verify_encoded(ff,work,samples)
            self.assertEqual([(x['frame'],x['scene']) for x in checked],[(9,0),(3,1),(9,2)])
            self.assertEqual([x['decodedPatchSha256'] for x in checked],hashes)
            self.assertTrue(all(x['correlation']==1. for x in checked))
            with self.assertRaisesRegex(ValueError,'outside the finished film'):
                verify_encoded(ff,work,[dict(samples[0],screenROI=(1910,9,40,30))])
            with self.assertRaisesRegex(ValueError,'Failed to decode'):
                verify_encoded(ff,work,[dict(samples[0],frame=99)])


if __name__=='__main__':
    unittest.main()
