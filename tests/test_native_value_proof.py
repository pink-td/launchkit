"""Independent synthetic images for the native numeric-field proof."""
from __future__ import annotations
from copy import deepcopy
from decimal import Decimal
import importlib.util
import io
from pathlib import Path
import sys
import unittest

BASE=Path(__file__).resolve().parents[1]
SRC=BASE/"backend"/"cinema"/"native_value_proof.py"
S=importlib.util.spec_from_file_location("native_value_proof",SRC)
native=importlib.util.module_from_spec(S)
S.loader.exec_module(native)
try:
    from PIL import Image,ImageDraw,ImageFont
except ImportError:
    sys.path.insert(0,str(BASE/".runtime"))
    from PIL import Image,ImageDraw,ImageFont

A=[120,200,180,52]
B=[430,200,210,52]
FONT=ImageFont.load_default(size=30)
AK="native-field:input:source"
BK="native-field:input:result"


def glyph(value, box):
    if not value:
        return None
    l,t,w,h=box
    length=FONT.getlength(value)
    return [l+10,t+7,length+5,min(36,h-12)]


def record(name,value,*,focus=False,tag="input",label=None):
    box=A if name=="source" else B
    label=label or ("From" if name=="source" else "Converted result")
    key="native-field:"+tag+":"+name
    return {
        "kind":"native-field","key":key,"id":key,"fieldId":name,"tag":tag,
        "inputType":"number" if tag=="input" else "output","label":label,
        "value":value,"box":box,"valueBox":glyph(value,box),"focused":focus,
    }


def view(a,b,*,border="#7c8fa0",result_back="white",mask=False):
    im=Image.new("RGB",(1600,1000),"#f6f8fa")
    d=ImageDraw.Draw(im)
    for box,text in ((A,a),(B,b)):
        x,y,w,h=box
        d.rectangle((x,y,x+w,y+h),fill=result_back if box is B else "white",
                    outline=border if box is B else "#708397",width=3)
        if text and (box is A or not mask):
            d.text((x+12,y+7),text,font=FONT,fill="#20252a")
    f=io.BytesIO();im.save(f,"JPEG",quality=94)
    return f.getvalue()


def run(inp="42",out="84",alt="8",alt_out="16",*,before="0",visual=None,after_focus=False,tag="input"):
    initial=[record("source","0"),record("result",before,tag=tag)]
    ending=[record("source",inp,focus=True),record("result",out,focus=after_focus,tag=tag)]
    change=[record("source",alt,focus=True),record("result",alt_out,tag=tag)]
    jpeg=visual if visual is not None else view(inp,out)
    return {
      "surfaces":[initial,ending,deepcopy(ending)],
      "frames":[(0.,view("0",before)),(.42,jpeg),(.92,jpeg)],
      "alternate":{"probe":alt,"surfaces":[change,deepcopy(change)]},
    }


def control(before="0",tag="input"):
    r=run("0",before,before=before,tag=tag)
    r.pop("alternate")
    return r


def plan(inp="42"):
    return [{"op":"fill","value":inp,"row":{"id":"source","label":"From","tag":"input","type":"number","box":A}}]


def verify(sample,plus=None,neg=None,steps=None):
    return native.verify_fields(neg or control(sample["surfaces"][0][1]["value"],sample["surfaces"][0][1]["tag"]),
                                sample,plus or deepcopy(sample),steps or plan())


class NumericFieldTests(unittest.TestCase):
    def test_variant_input_and_native_output_value_are_verified(self):
        for tag in ("input","output"):
            raw=run(tag=tag)
            c,count=verify(raw)
            self.assertIsNotNone(c)
            self.assertEqual(c["matched"],["84"])
            self.assertEqual(c["surface"]["alternateValue"],"16")
            self.assertEqual(c["surface"]["inputKey"],AK)
            self.assertTrue(c["surface"]["literalText"])
            self.assertEqual(native.state_at(raw["surfaces"][0],c),c["surface"]["beforeSig"])
            self.assertEqual(native.state_at(raw["surfaces"][-1],c["surface"]),c["surface"]["afterSig"])
            self.assertNotEqual(c["surface"]["beforeSig"],c["surface"]["afterSig"])
            self.assertGreater(count,50)
            self.assertLess(c["targetROI"][2],B[2]/1600)
            self.assertEqual(c["targetROI"],c["resultROI"])

    def test_blank_result_becomes_two_visible_non_mirror_numbers(self):
        c,_=verify(run(before=""))
        self.assertIsNotNone(c)
        self.assertEqual(c["surface"]["before"]["value"],"")

    def test_decimal_locale_does_not_pass_equal_mirror(self):
        for v in ("42","042","+42.00","42,00","4.2e1","４２．００"):
            self.assertEqual(native._number(v),Decimal(42))
            self.assertIsNone(verify(run(out=v))[0],v)
        for v in ("1,234","2,000","1.000.000","42 m","$42","NaN","1e100"):
            self.assertIsNone(native._number(v),v)
        self.assertEqual(native._number("1,234.56"),Decimal("1234.56"))
        self.assertEqual(native._number("1.234,56"),Decimal("1234.56"))

    def test_constant_or_unchanged_result_not_qualified(self):
        self.assertIsNone(verify(run(out="0",alt_out="0"))[0])
        self.assertIsNone(verify(run(out="84",alt_out="84"))[0])
        self.assertIsNone(verify(run(alt_out="08"))[0])

    def test_no_alternate_missing_actual_alternate_and_wrong_alternate_probe(self):
        first=run()
        missing=deepcopy(first);missing.pop("alternate")
        self.assertIsNone(verify(first,missing)[0])
        faux=deepcopy(first)
        for s in faux["alternate"]["surfaces"]:
            s[0]=record("source","42")
        self.assertIsNone(verify(first,faux)[0])
        self.assertIsNone(verify(run(alt="042",alt_out="12"))[0])
        wrong=deepcopy(first);wrong["alternate"]["probe"]="2"
        self.assertIsNone(verify(first,wrong)[0])

    def test_alternate_results_or_primary_values_do_not_replay(self):
        first=run()
        self.assertIsNone(verify(first,run(out="88"))[0])
        self.assertIsNone(verify(first,run(alt_out="17"))[0])
        drift=deepcopy(first)
        drift["alternate"]["surfaces"][-1][-1]=record("result","17")
        self.assertIsNone(verify(first,drift)[0])

    def test_both_native_probe_inputs_are_required(self):
        t=run()
        t["surfaces"][1][0]=record("source","13")
        self.assertIsNone(verify(t)[0])
        t=run()
        t["surfaces"][-1]=t["surfaces"][-1][1:]
        self.assertIsNone(verify(t)[0])

    def test_same_editable_field_or_another_touched_field_is_rejected(self):
        t=run()
        for group in (*t["surfaces"],*t["alternate"]["surfaces"]):
            group.pop()
        self.assertIsNone(verify(t,neg=control())[0])
        extra={"op":"click","row":{"id":"result","label":"Converted result","tag":"input","box":B}}
        self.assertIsNone(verify(run(),steps=plan()+[extra])[0])

    def test_visual_border_or_tint_is_not_native_glyph_change(self):
        self.assertIsNone(verify(run(visual=view("42","0",border="red")))[0])
        self.assertIsNone(verify(run(visual=view("42","0",result_back="#b5eeb0")))[0])
        self.assertIsNone(verify(run(visual=view("42","84",mask=True)))[0])
        self.assertIsNone(verify(run(after_focus=True))[0])

    def test_negative_must_not_produce_the_result(self):
        n=control()
        n["surfaces"][2][1]=record("result","84")
        self.assertIsNone(verify(run(),neg=n)[0])

    def test_nonnumeric_masked_missing_or_sensitive_result_fails(self):
        for raw in ("NaN","No result","pending","84 kg"):
            self.assertIsNone(verify(run(out=raw))[0],raw)
        t=run()
        for s in (*t["surfaces"],*t["alternate"]["surfaces"]):
            s[1]["label"]="Account number"
        self.assertIsNone(verify(t)[0])
        t=run()
        t["surfaces"][-1][1]["valueBox"]=[10,10,100,50]
        self.assertIsNone(verify(t)[0])

    def test_incompatible_duration_malformed_inputs_and_duplicate_keys(self):
        first=run()
        first["frames"][-1]=(.46,first["frames"][-1][-1])
        self.assertIsNone(verify(first)[0])
        first=run()
        first["surfaces"][-1].append(first["surfaces"][-1][1].copy())
        self.assertIsNone(verify(first)[0])
        self.assertEqual(native.verify_fields(None,None,None,[]),(None,0))
