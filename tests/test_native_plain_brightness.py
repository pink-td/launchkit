"""Explicit opt-in: real Edge native slider plus existing imported-canvas verifier."""
import os
from pathlib import Path
import sys
import unittest
from time import monotonic

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT),str(ROOT/".runtime")]
from tools import native_raster_range as R, raster_scene_proof as P, local_image_sample as I

URL="https://preview.invalid/index.html"
CSP="default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src blob:; connect-src 'none'; form-action 'none'; worker-src 'none'"
SLIDER='<input id=level type=range min=0 max=200 value=100>'
MARKUP="""<!doctype html><meta charset=utf-8>
<style>body{background:#25262b;color:white} canvas{margin:165px 0 0 367px;width:480px;height:320px;display:block} canvas[hidden]{display:none}
#panel{position:absolute;left:950px;top:140px;width:250px} #level{width:200px;HEIGHT}
#pick{display:inline-block;padding:8px;background:#505465} #local{display:none}</style>
<label id=pick for=local>Choose Image</label><input id=local type=file accept="image/*">
<canvas id=canvas hidden></canvas><section id=panel>CONTROL</section>
<script>
const picker=document.querySelector('#local'), out=document.querySelector('#canvas');
const ctx=out.getContext('2d'); let art;
picker.onchange=()=>{art=new Image();art.onload=()=>{
 out.width=art.width;out.height=art.height;out.hidden=false;ctx.drawImage(art,0,0);
};art.src=URL.createObjectURL(picker.files[0]);};
document.querySelector('#level').addEventListener('input',(e)=>{
 if(!art)return;
 ctx.clearRect(0,0,out.width,out.height);
 ctx.filter=FILTER;
 ctx.drawImage(art,0,0);
});
</script>"""


@unittest.skipUnless(os.name=="nt" and os.environ.get("STUDIO_TEST_BRIGHTNESS_EDGE")=="1","opt in to isolated real Edge")
class NativeBrightness(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        p=sync_playwright().start();self.addCleanup(p.stop)
        self.browser=p.chromium.launch(channel="msedge",headless=True,chromium_sandbox=True,
            args=["--disable-background-networking","--disable-sync","--disable-extensions",
                  "--host-resolver-rules=MAP * ~NOTFOUND","--proxy-server=http://preview-deny.invalid:9"])
        self.addCleanup(self.browser.close)

    def page(self,control,*,thin=True,wrong=False):
        html=MARKUP.replace("CONTROL",control).replace("HEIGHT","height:3px" if thin else "height:16px").replace(
            "FILTER", "'grayscale(100%)'" if wrong else "'brightness('+e.target.value+'%)'")
        c=self.browser.new_context(service_workers="block",accept_downloads=False,viewport={"width":1600,"height":1000})
        self.addCleanup(c.close)
        c.route_web_socket("**/*",lambda s:s.close())
        def route(r):
            if r.request.url==URL:r.fulfill(body=html,content_type="text/html; charset=utf-8",headers={"content-security-policy":CSP})
            else:r.abort()
        c.route("**/*",route)
        p=c.new_page();p.goto(URL)
        return p

    def evidence(self,markup,*,thin=True,control=False,wrong=False):
        page=self.page(markup,thin=thin,wrong=wrong)
        def take():
            return P.observe(page),(monotonic(),page.screenshot(type="jpeg",quality=95))
        blank,blank_frame=take()
        picker=I.candidate_rows(page)[0]
        receipt=I.apply_sample(page,picker)
        page.locator("#canvas").wait_for(state="visible")
        page.wait_for_timeout(90)
        before,frame=take()
        again,frame_next=take()
        seed=dict(surfaces=[blank,before,again],surfaceFrames=[blank_frame,frame,frame_next],sceneReceipt={**receipt, "nativeChooser":True})
        prior=P.present(seed,dict(scope=P.SCOPE,phase=P.PROBES[0],assetSha256=P.ASSET_SHA,key="id:canvas"))
        self.assertIsNotNone(prior)
        row=R.candidate_rows(page,mode="brightness")[0]
        actor=R.perform(page,row,control=control,mode="brightness")
        early,early_frame=take()
        after,finished=take()
        self.assertEqual(prior["elementStamp"],after[0]["elementStamp"])
        self.assertEqual(actor["after"],100 if control else 80)
        return dict(surfaces=[before,early,after],surfaceFrames=[frame,early_frame,finished],previousRaster=prior,
                    rasterRangeReceipt=actor)

    def test_unchanged_hover_and_two_edit_replays_same_imported_canvas(self):
        for name,markup,thin in (
            ("plain tight","<div><p>Brightness</p>"+SLIDER+"</div>",True),
            ("plain explicit group","<section><label>Brightness:</label>"+SLIDER+"</section>",False),
        ):
            with self.subTest(layout=name):
                neg=self.evidence(markup,thin=thin,control=True)
                a=self.evidence(markup,thin=thin)
                b=self.evidence(markup,thin=thin)
                plan=[dict(op=P.OP,value="raster:brightness",row={"rasterKey":"id:canvas"})]
                proof,n=P.verify(neg,a,b,plan)
                self.assertGreater(n,90)
                self.assertEqual(proof["visibleResult"],"Visible artwork darkened")
                self.assertFalse(a["surfaces"][0][0]["brightnessRange"]["visibleLivePercent"])
                self.assertIsNone(P.verify(neg,a,a,plan)[0])
                self.assertIsNone(P.verify(neg,a,neg,plan)[0])
                wrong=self.evidence(markup,thin=thin,wrong=True)
                self.assertIsNone(P.verify(neg,a,wrong,plan)[0])

    def test_refuses_ambiguity_wrong_start_and_no_exact_name(self):
        cases=[
            "<div><p>Brightness</p>"+SLIDER.replace("100","93")+"</div>",
            "<div><p>Contrast</p>"+SLIDER+"</div>",
            "<div><p>Brightness</p>"+SLIDER.replace('type=range','type=range aria-label=Contrast')+"</div>",
            "<div><p>Brightness</p><p>Contrast</p>"+SLIDER+"</div>",
            "<div><p>Brightness</p>"+SLIDER+"</div><div><p>Brightness</p>"+SLIDER.replace("id=level","id=second")+"</div>",
        ]
        for markup in cases:
            with self.subTest(markup=markup):
                self.assertEqual(R.candidate_rows(self.page(markup),mode="brightness"),[])


if __name__=="__main__":
    unittest.main()
