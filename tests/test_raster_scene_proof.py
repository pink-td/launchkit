import base64
import io
import unittest
from unittest import mock
from PIL import Image
from tools import local_image_sample, raster_scene_proof as raster

BOX=[375,235,480,320]


def scene(stamp,*images,receipt=False,prior=None,other=None):
    states=[];frames=[]
    for i,image in enumerate(images):
        bg=Image.new('RGB',(1600,1000),'#25262b')
        bg.paste((other[i] if other else image),BOX[:2])
        frame=io.BytesIO()
        bg.save(frame,format='JPEG',quality=95)
        frames.append((1+i*.33,frame.getvalue()))
        sample=image.resize(raster.GRID,Image.Resampling.BILINEAR).convert('RGBA')
        states.append([dict(kind='native-raster',key='id:canvas',documentStamp=stamp,box=BOX,
                            size=list(image.size),grid=list(sample.size),
                            rgba=base64.b64encode(sample.tobytes()).decode())])
    return dict(surfaces=states,surfaceFrames=frames,previousRaster=prior,
                sceneReceipt={'nativeChooser':True,'sha256':raster.ASSET_SHA} if receipt else None)


class RasterSceneProof(unittest.TestCase):
    def test_visible_asset_import_and_same_document_grayscale(self):
        d=local_image_sample.sample(local_image_sample.KEY)
        self.assertEqual(d['sha256'],raster.ASSET_SHA)
        im=Image.open(io.BytesIO(d['buffer'])).convert('RGB').resize((480,320))
        gray=im.convert('L').convert('RGB')
        blank=Image.new('RGB',im.size,'#526070')
        plan=lambda i:[dict(op=raster.OP,value=raster.PROBES[i],row={'rasterKey':'id:canvas'})]
        n=scene(10,blank,blank,blank)
        x=scene(11,blank,im,im,receipt=True)
        y=scene(12,blank,im,im,receipt=True)
        proof,_=raster.verify(n,x,y,plan(0))
        self.assertIsNotNone(proof)
        n=scene(13,blank,im,im,receipt=True)
        proofs=[raster.present(z,proof) for z in (n,x,y)]
        self.assertTrue(all(proofs))
        n=scene(13,im,im,im,prior=proofs[0])
        a=scene(11,im,gray,gray,prior=proofs[1])
        b=scene(12,im,gray,gray,prior=proofs[2])
        edit,_=raster.verify(n,a,b,plan(1),prior=proof)
        self.assertIsNotNone(edit)
        self.assertTrue(raster.linked(a,proof,edit))
        self.assertFalse(raster.linked(dict(a,previousRaster=proofs[2]),proof,edit))
        # Authored backing with unchanged native screenshot is not evidence.
        fake=scene(12,im,gray,gray,prior=proofs[2],other=(im,im,im))
        self.assertIsNone(raster.verify(n,a,fake,plan(1),prior=proof)[0])
        blank_gray=Image.new('RGB',im.size,'#606060')
        self.assertIsNone(raster.verify(n,a,scene(12,im,blank_gray,blank_gray,prior=proofs[2]),plan(1))[0])


    def test_observer_requires_one_producer_validated_chooser(self):
        class Page:
            url='https://preview.invalid/'
            called=False
            def evaluate(self,script):
                self.called=True
                return []
        page=Page()
        with mock.patch.object(local_image_sample,'candidate_rows',return_value=[]):
            self.assertEqual(raster.observe(page),[])
            self.assertFalse(page.called)
        with mock.patch.object(local_image_sample,'candidate_rows',return_value=[{},{}]):
            self.assertEqual(raster.observe(page),[])
            self.assertFalse(page.called)
        with mock.patch.object(local_image_sample,'candidate_rows',return_value=[{}]):
            self.assertEqual(raster.observe(page),[])
            self.assertTrue(page.called)


    def test_only_blank_margin_can_be_missing(self):
        im=Image.open(io.BytesIO(local_image_sample.sample(local_image_sample.KEY)['buffer'])).convert('RGB')
        blank=Image.new('RGB',(480,320),'#526070')
        crop=blank.copy()
        crop.paste(im.resize((490,342)),(3,5))
        gray=crop.convert('L').convert('RGB')
        plan=lambda i:[dict(op=raster.OP,value=raster.PROBES[i],row={'rasterKey':'id:canvas'})]
        n=scene(20,blank,blank,blank)
        x=scene(21,blank,crop,crop,receipt=True)
        y=scene(22,blank,crop,crop,receipt=True)
        proof,_=raster.verify(n,x,y,plan(0))
        self.assertIsNotNone(proof)
        s=proof['surface']
        self.assertGreaterEqual(s['observedCoverage'],.88)
        self.assertLess(s['observedCoverage'],.95)
        self.assertLess(s['visibleAssetRect'][3],s['projectedAssetRect'][3])
        self.assertLessEqual(sum(s['visibleAssetRect'][1::2]),BOX[1]+BOX[3])
        x0=raster.present(x,proof)
        y0=raster.present(y,proof)
        n0=raster.present(scene(20,blank,crop,crop,receipt=True),proof)
        edit,_=raster.verify(scene(20,crop,crop,crop,prior=n0),
                             scene(21,crop,gray,gray,prior=x0),
                             scene(22,crop,gray,gray,prior=y0),plan(1),prior=proof)
        self.assertIsNotNone(edit)
        self.assertEqual(edit['surface']['observedCoverage'],s['observedCoverage'])
        broken=blank.copy()
        broken.paste(im.resize((480,320)),(0,-32)) # 90% retained, but cuts off the fiducial/navy reference.
        self.assertIsNone(raster.verify(n,x,scene(22,blank,broken,broken,receipt=True),plan(0))[0])
        sx,sy=256/343,192/227 # All painted landmarks remain in this smaller region.
        self.assertIsNone(raster._visible_projection((sx,sy,-17*sx,-6*sy)))
