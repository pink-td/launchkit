"""Synthetic native-viewport fixtures only; no browser, repository or network."""
from __future__ import annotations
from copy import deepcopy
import importlib.util
import io
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"backend"/"cinema"/"surface_proof.py"
SPEC=importlib.util.spec_from_file_location("surface_proof",SCRIPT)
surface=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(surface)
try:
    from PIL import Image,ImageDraw
except ImportError:
    sys.path.insert(0,str(ROOT/".runtime"))
    from PIL import Image,ImageDraw


def view(marks=(),text=(),background="#f6f8fb",focus=None):
    image=Image.new("RGB",(800,500),background)
    d=ImageDraw.Draw(image)
    for x,y,w,h,color in marks:
        d.rounded_rectangle((x//2,y//2,(x+w)//2,(y+h)//2),radius=3,fill=color)
    for x,y,s in text:
        d.text((x//2,y//2),s,fill="black")
    if focus:
        x,y,w,h=focus
        d.rectangle((x//2,y//2,(x+w)//2,(y+h)//2),outline="red",width=1)
    f=io.BytesIO()
    image.save(f,"JPEG",quality=95)
    return f.getvalue()


def action(label,op="click",probe=""):
    return [{"op":op,"value":probe,"row":{"label":label,"tag":"input" if op=="fill" else "button",
                                            "box":[20,20,80,24]}}]


def run(before,after,one,two,*,early_structure=None,early_image=None,retained=None):
    return {"frames":[(0.,one),(.45,two if early_image is None else early_image),(.98,two)],
            "surfaces":[before,after if early_structure is None else early_structure,after],
            "retained":retained or []}


def compare(before,after,first,second,plan,**kw):
    no=run(before,before,first,first)
    yes=run(before,after,first,second,**kw)
    twin=deepcopy(yes)
    return surface.verify_surface(no,yes,twin,plan)


def mark(id_,x,y,w,h):
    return {"id":id_,"tag":"rect","box":[x,y,w,h],"attrs":{"x":str(x),"y":str(y),"width":str(w),"height":str(h)}}


def svg(*geometry):
    return [{"id":"svg:graph","kind":"svg","box":[150,155,430,280],"geometry":list(geometry)}]


def list_row(key,text,status,x,y):
    return {"id":key,"text":text,"state":status,"box":[x,y,350,36]}


def items(*rows, height=280):
    return [{"id":"list:tasks","kind":"list","box":[150,155,430,height],"rows":list(rows)}]


def amber(text,state,native=True,status="",status_box=None):
    r=list_row("amber",text,state,170,200)
    r["box"][2]=410
    if native:
        r["checkbox"]={"id":"mark-amber","box":[174,205,21,21]}
    if status:
        r["statusState"]=status
        r["statusBox"]=status_box or [462,205,108,24]
    return r


def amber_scene(checked=False, status="", title="Amber review", tint="#f6f8fb",
                global_tint="#f6f8fb"):
    # Synthetic marker is deliberately drawn as an actual glyph, not a
    # color-only whole rectangle or an annotation outside the native crop.
    im=Image.new("RGB",(800,500),global_tint)
    d=ImageDraw.Draw(im)
    d.rectangle((84,99,261,118),fill=tint)
    d.rectangle((87,102,97,112),fill="white" if not checked else "#15765f",outline="#25303a")
    if checked:
        d.line([(89,107),(91,110),(95,104)],fill="white",width=2)
    d.text((104,104),title,fill="black")
    if status:
        d.text((232,103),status,fill="black")
    f=io.BytesIO()
    im.save(f,"JPEG",quality=95)
    return f.getvalue()


def canvas(text=None):
    return [{"id":"canvas:preview","kind":"canvas","box":[150,155,430,280],
        "witness":[] if text is None else
        [{"id":"computed-result","source":"adjacent-structured","text":text,"box":[150,445,350,28]}]}]


class SurfaceProof(unittest.TestCase):
    def setUp(self):
        self.base=view([(210,220,80,76,"#283aff"),(370,220,82,76,"#ad2911")])
        self.delta=view([(210,220,80,119,"#283aff"),(370,220,82,76,"#ad2911")])
        self.pre=svg(mark("one",210,220,80,76),mark("two",370,220,82,76))
        self.post=svg(mark("one",210,220,80,119),mark("two",370,220,82,76))

    def test_structural_svg_and_state_fingerprint(self):
        c,p=compare(self.pre,self.post,self.base,self.delta,action("Calculate geometry"))
        self.assertIsNotNone(c)
        self.assertGreater(p,30)
        self.assertEqual(c["surface"]["evidence"],"native_mark_geometry")
        self.assertEqual(c["surface"]["beforeSig"],surface.state_at(self.pre,c))
        self.assertEqual(c["surface"]["afterSig"],surface.state_at(self.post,c["surface"]))
        self.assertNotEqual(c["surface"]["beforeSig"],c["surface"]["afterSig"])
        self.assertTrue(c["negativeExcluded"])
        self.assertIsNone(surface.state_at([],c))
        self.assertEqual(c["targetROI"],c["resultROI"])

    def test_theme_and_focus_only_fail(self):
        changed=view([(210,220,80,76,"white"),(370,220,82,76,"#3c9372")],background="black")
        self.assertIsNone(compare(self.pre,self.pre,self.base,changed,action("Recalculate"))[0])
        self.assertIsNone(compare(self.pre,self.post,self.base,self.delta,action("Switch dark mode"))[0])
        focused=view([(210,220,80,76,"#283aff"),(370,220,82,76,"#ad2911")],focus=[205,215,90,90])
        self.assertIsNone(compare(self.pre,self.post,self.base,focused,action("Recalculate"))[0])

    def test_negative_reaching_same_visual_or_structure_fails(self):
        for shadow in (run(self.pre,self.post,self.base,self.delta),
                       run(self.pre,self.pre,self.base,self.delta)):
            yes=run(self.pre,self.post,self.base,self.delta)
            self.assertIsNone(surface.verify_surface(shadow,yes,yes,action("Calculate"))[0])

    def test_animation_and_mismatched_replays_fail(self):
        bounce=view([(210,220,80,158,"#283aff"),(370,220,82,76,"#ad2911")])
        self.assertIsNone(compare(self.pre,self.post,self.base,self.delta,action("Calculate"),early_image=bounce)[0])
        no=run(self.pre,self.pre,self.base,self.base)
        yes=run(self.pre,self.post,self.base,self.delta)
        other=run(self.pre,svg(mark("one",210,220,80,158),mark("two",370,220,82,76)),self.base,bounce)
        self.assertIsNone(surface.verify_surface(no,yes,other,action("Calculate"))[0])

    def test_uniform_camera_translation_not_native_shape_change(self):
        moved=svg(mark("one",235,235,80,76),mark("two",395,235,82,76))
        image=view([(235,235,80,76,"#283aff"),(395,235,82,76,"#ad2911")])
        self.assertIsNone(compare(self.pre,moved,self.base,image,action("Apply"))[0])

    def test_canvas_has_no_pixel_only_bypass(self):
        self.assertIsNone(compare(canvas(),canvas(),self.base,self.delta,action("Generate preview"))[0])
        before,after=canvas("Surface area: 21 units"),canvas("Surface area: 84 units")
        c,p=compare(before,after,self.base,self.delta,action("Generate preview"))
        self.assertIsNotNone(c)
        self.assertEqual(c["kind"],"canvas")
        self.assertGreater(p,30)
        self.assertIn("84 units",c["claim"])
        self.assertIn("witnessROI",c["surface"])
        self.assertIsNone(compare(before,canvas("Echo: Sample 42"),self.base,self.delta,
                                  action("Preview input","fill","Sample 42"))[0])
        self.assertIsNone(compare(canvas("FPS: 30"),canvas("FPS: 60"),self.base,self.delta,
                                  action("Generate preview"))[0])

    def test_list_same_business_object_state(self):
        a=items(amber("Amber review","unchecked"))
        b=items(amber("Amber review","checked"))
        plan=[{"op":"toggle","value":"on","row":{"label":"Complete item","tag":"input","box":[174,205,21,21]}}]
        c,_=compare(a,b,amber_scene(),amber_scene(True),plan)
        self.assertIsNotNone(c)
        self.assertEqual(c["surface"]["evidence"],"same_item_state")
        self.assertEqual(c["surface"]["scope"],"in_session")
        self.assertEqual(c["surface"]["localMarkEvidence"],["checkbox"])
        self.assertNotIn("保存",c["claim"])

    def test_native_checkbox_and_visible_changed_status_same_object(self):
        a=items(amber("Amber review / In progress","unchecked",status="status:active"))
        b=items(amber("Amber review / Complete","checked",status="status:done",status_box=[465,205,85,24]))
        plan=[{"op":"toggle","value":"on","row":{"label":"Complete item","tag":"input","box":[174,205,21,21]}}]
        pre=amber_scene(status="In progress")
        post=amber_scene(True,"Complete")
        c,_=compare(a,b,pre,post,plan)
        self.assertIsNotNone(c)
        self.assertEqual(c["surface"]["localMarkEvidence"],["checkbox","status_text"])
        self.assertEqual(c["surface"]["after"]["stateWitnesses"],["native_checkbox_and_visible_status"])
        replaced=items(amber("Blue review / Complete","checked",status="status:done"))
        self.assertIsNone(compare(a,replaced,pre,amber_scene(True,"Complete",title="Blue review"),plan)[0])
        no_native=items(amber("Amber review / Complete","checked",native=False,status="status:done"))
        self.assertIsNone(compare(a,no_native,pre,post,plan)[0])
        self.assertIsNone(compare(a,b,pre,amber_scene(False,"In progress",tint="#b5eea2"),plan)[0])
        self.assertIsNone(compare(a,b,pre,amber_scene(False,"Complete",tint="#b5eea2"),plan)[0])
        self.assertIsNone(compare(a,b,pre,amber_scene(True,"In progress",tint="#b5eea2"),plan)[0])
        self.assertIsNone(compare(a,b,pre,amber_scene(True,"Complete",global_tint="#25303c"),plan)[0])

    def test_natural_list_height_growth_keeps_existing_rows_and_two_reopens(self):
        a=items(list_row("old","Existing","",170,180),height=80)
        b=items(list_row("old","Existing","",170,180),list_row("new","Added","",170,224),height=124)
        initial=view([(170,180,310,30,"#eeeeee")],[(185,188,"Existing")])
        final=view([(170,180,310,30,"#eeeeee"),(170,224,310,30,"#9dbfee")],
                   [(185,188,"Existing"),(185,235,"Added")])
        plan=action("Add item")
        c,_=compare(a,b,initial,final,plan,retained=b)
        self.assertIsNotNone(c)
        self.assertTrue(c["surface"]["naturalListGrowth"])
        self.assertEqual(c["surface"]["scope"],"verified_after_reopen")
        self.assertIsNone(compare(a,b,initial,final,plan)[0])
        jump=items(list_row("old","Existing","",170,189),list_row("new","Added","",170,224),height=124)
        self.assertIsNone(compare(a,jump,initial,final,plan,retained=jump)[0])
        reorder=items(list_row("new","Added","",170,180),list_row("old","Existing","",170,224),height=124)
        self.assertIsNone(compare(a,reorder,initial,final,plan,retained=reorder)[0])
        repaint=items(list_row("old","Existing","",170,180),list_row("new","Added","",170,224),height=225)
        self.assertIsNone(compare(a,repaint,initial,final,plan,retained=repaint)[0])
        ctrl=run(a,a,initial,initial)
        pending=run(a,b,initial,final)
        retained=run(a,b,initial,final,retained=b)
        self.assertIsNone(surface.verify_surface(ctrl,pending,retained,plan)[0])

    def test_list_raw_echo_requires_reopen_evidence_from_both_replays(self):
        a=items(list_row("one","Existing","",170,200))
        b=items(list_row("one","Existing","",170,200),list_row("two","Sample 42","",170,245))
        original=view([(170,200,310,30,"#eeeeee")],[(185,208,"Existing")])
        added=view([(170,200,310,30,"#eeeeee"),(170,245,310,30,"#bbb4ee")],[(185,208,"Existing"),(185,254,"Sample 42")])
        plan=action("Add item","click","Sample 42")
        self.assertIsNone(compare(a,b,original,added,plan)[0])
        neg=run(a,a,original,original)
        p=run(a,b,original,added,retained=b)
        without=run(a,b,original,added)
        self.assertIsNone(surface.verify_surface(neg,p,without,plan)[0])
        c,_=surface.verify_surface(neg,p,p,plan)
        self.assertIsNotNone(c)
        self.assertEqual(c["surface"]["scope"],"verified_after_reopen")

    def test_list_filters_existing_rows_without_claim_of_persistence(self):
        rows=[list_row("one","Alpha","",170,200),list_row("two","Beta","",170,245),
              list_row("three","Gamma","",170,290)]
        a,b=items(*rows),items(rows[0])
        initial=view([(170,200,310,30,"#ef6"),(170,245,310,30,"#d7f"),(170,290,310,30,"#a9e")],
                     [(185,208,"Alpha"),(185,254,"Beta"),(185,298,"Gamma")])
        final=view([(170,200,310,30,"#ef6")],[(185,208,"Alpha")])
        c,_=compare(a,b,initial,final,action("Filter items","fill","Alpha"))
        self.assertIsNotNone(c)
        self.assertEqual(c["surface"]["scope"],"in_session")
        self.assertEqual(c["surface"]["after"]["itemCount"],1)
        self.assertIsNone(compare(a,b,initial,final,action("Apply"))[0])

    def test_fail_closed_on_invalid_spatial_or_time_layout(self):
        untouched=deepcopy(self.post)
        untouched[0]["box"]=[0,0,430,280]
        self.assertIsNone(compare(self.pre,untouched,self.base,self.delta,action("Calculate"))[0])
        yes=run(self.pre,self.post,self.base,self.delta)
        no=run(self.pre,self.pre,self.base,self.base)
        yes["frames"][2]=(.46,self.delta)
        self.assertIsNone(surface.verify_surface(no,yes,yes,action("Calculate"))[0])
        self.assertEqual(surface.verify_surface(None,None,None,[]),(None,0))
