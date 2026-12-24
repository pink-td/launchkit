import unittest
from unittest.mock import patch

from tools import native_raster_range as R


def native(value=0,stamp=1,role="native-label",step="1"):
    return dict(kind=R.KIND,key="id:gray",stamp=stamp,box=[100,110,150,18],
                value=value,step=step,min=0,max=100,labelKey="id:grayLabel",labelBoundBy=role)


class Page:
    url="https://preview.invalid/local.html"

    def __init__(self, *, block=False, move=False):
        self.value=0
        self.block=block
        self.move=move
        self.stamp=1
        self.actions=[]

    def evaluate(self,script,mode):
        return native(self.value,self.stamp)

    def wait_for_timeout(self,_ms):
        pass

    def element(self):
        transport=self

        class Element:
            def evaluate(self,script,data):
                return data["value"]==transport.value and data["stamp"]==transport.stamp

            def press(self,key,**kwargs):
                transport.actions.append(key)
                if not transport.block:
                    transport.value=100
                if transport.move:
                    transport.stamp=2

            def hover(self,**kwargs):
                transport.actions.append("hover")

        return Element()


class GrayscaleTransport(unittest.TestCase):
    def test_exact_endpoint_and_replay_only_uses_real_end(self):
        p=Page()
        [row]=R.candidate_rows(p)
        before=R.observe(p)
        with patch.object(R,"_locator",return_value=p.element()):
            r=R.perform(p,row)
        self.assertEqual(p.actions,["End"])
        self.assertEqual((r["before"],r["after"],r["applied"]),(0,100,True))
        self.assertEqual(r["beforeFingerprint"],before["fingerprint"])
        self.assertEqual(r["afterFingerprint"],R.observe(p)["fingerprint"])
        self.assertEqual(R.candidate_rows(p),[])

    def test_matched_hover_is_untouched(self):
        p=Page(); [row]=R.candidate_rows(p)
        with patch.object(R,"_locator",return_value=p.element()):
            r=R.perform(p,row,control=True)
        self.assertEqual(p.actions,["hover"])
        self.assertEqual((r["before"],r["after"],r["applied"]),(0,0,False))
        self.assertEqual(r["beforeFingerprint"],r["afterFingerprint"])

    def test_blocked_end_and_changed_document_are_not_applied(self):
        for p in (Page(block=True),Page(move=True)):
            with self.subTest(p=p), patch.object(R,"_locator",return_value=p.element()):
                with self.assertRaisesRegex(R.Rejected,"endpoint"):
                    R.perform(p,R.candidate_rows(p)[0])

    def test_fact_rejects_invalid_step_and_role(self):
        self.assertIsNone(R._fact(native(step="any")))
        self.assertIsNone(R._fact(native(step="3")))
        self.assertIsNone(R._fact(native(value=1,step="2")))
        self.assertIsNone(R._fact(native(role="inferred-from-css")))
        self.assertTrue(R._fact(native(value=100,step="0.5")))

    def test_wrong_row_never_looks_up_element(self):
        p=Page(); [row]=R.candidate_rows(p)
        row["rasterRangeKey"]="id:brightness"
        with patch.object(R,"_locator") as locate, self.assertRaises(R.Rejected):
            R.perform(p,row)
        locate.assert_not_called()


class BrightnessTransport(unittest.TestCase):
    def test_brightness_contract_and_hover_with_one_key_only(self):
        class P(Page):
            def __init__(self):
                super().__init__()
                self.value=100

            def evaluate(self,script,mode):
                if mode!="brightness":
                    return None
                return dict(native(self.value,self.stamp),kind=R.KIND_BRIGHTNESS,max=200,mode=mode)

            def wait_for_timeout(self,ms):
                if self.actions==["PageDown"]:
                    self.value=80

        for control,expected in ((False,80),(True,100)):
            p=P()
            self.assertEqual(R.candidate_rows(p),[])
            [row]=R.candidate_rows(p,mode="brightness")
            self.assertEqual(row["i"],R.INDEX_BRIGHTNESS)
            self.assertEqual(row["rasterRangeMode"],"brightness")
            fake=p.element()
            with patch.object(fake,"evaluate",return_value=True),patch.object(R,"_locator",return_value=fake):
                receipt=R.perform(p,row,control=control,mode="brightness")
            self.assertEqual((receipt["mode"],receipt["kind"],receipt["before"],receipt["after"]),(
                "brightness",R.KIND_BRIGHTNESS,100,expected))
            self.assertEqual(p.actions,["hover"] if control else ["PageDown"])

    def test_mode_range_and_unreliable_steps_do_not_mix(self):
        self.assertIsNone(R._fact(dict(native(),max=360)))
        self.assertIsNone(R._fact(dict(native(),mode="brightness",max=200)))
        brightness=dict(native(100),kind=R.KIND_BRIGHTNESS,max=200,mode="brightness")
        self.assertIsNone(R._fact(brightness))
        self.assertIsNone(R._fact(dict(brightness,max=360),mode="brightness"))
        self.assertIsNone(R._fact(dict(brightness,step="1.0"),mode="brightness"))
        self.assertIsNone(R._fact(dict(brightness,value=101.5),mode="brightness"))

    def test_brightness_requires_exact_terminal_not_uncertain_motion(self):
        class P(Page):
            def evaluate(self,script,mode):
                return dict(native(self.value,self.stamp),kind=R.KIND_BRIGHTNESS,max=200,mode="brightness")

        p=P()
        p.value=100
        [row]=R.candidate_rows(p,mode="brightness")
        fake=p.element()
        with patch.object(fake,"evaluate",return_value=True),patch.object(R,"_locator",return_value=fake), \
             self.assertRaisesRegex(R.Rejected,"endpoint"):
            R.perform(p,row,mode="brightness")


    def test_thin_brightness_track_requires_full_bounds_and_visible_current_percent(self):
        base=dict(native(100),kind=R.KIND_BRIGHTNESS,max=200,mode="brightness",
                  box=[100,110,150,3],visibleLivePercent=True)
        self.assertTrue(R._fact(base,mode="brightness"))
        for invalid in (dict(box=[100,110,150,2.9]),dict(box=[1530,110,80,3]),
                        dict(box=[100,998,150,3]),dict(box=[100,110,79,3]),
                        dict(visibleLivePercent=False)):
            with self.subTest(invalid=invalid):
                self.assertIsNone(R._fact(base|invalid,mode="brightness"))
        self.assertIsNone(R._fact(dict(native(),box=[100,110,150,3],visibleLivePercent=True)))
