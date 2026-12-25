"""Prefer checked result pixels only when the genuine first view is sparse."""
import unittest
from PIL import Image, ImageChops, ImageDraw

from backend.cinema import complete_workflow_lens as lens, default_native_hook as teaser
from backend.cinema.comparison_lens import _view


ROW=dict(proved=True,mediaSource="native_capture", file="take00.clip",hash="3"*64,
         sourceFrames=[2,7],resultROI=[.72,.58,.23,.14],controlROI=[.16,.16,.22,.12],
         resultKind="native-body-only-note")


class Clip:
    def __init__(self,row=ROW,flat=False,full=False):
        self.row=dict(row)
        self.first=Image.new("RGB",(800,500),"#f6f4ee")
        if not flat:
            pen=ImageDraw.Draw(self.first)
            if full:
                for y in range(12,500,22):
                    for x in range(9,800,34):
                        pen.rectangle((x,y,x+12,y+9),fill="#223841")
            else:
                pen.rectangle((32,43,224,77),outline="#1a2e39",width=4)
                pen.rectangle((37,86,214,125),outline="#1a2e39",width=5)
                for x in range(53,185,8):
                    pen.rectangle((x,57,x+3,68),fill="#2d4045")
        self.last=self.first.copy()
        pen=ImageDraw.Draw(self.last)
        for y in (272,289,304):
            for k,x in enumerate(range(500,647,8)):
                pen.rectangle((x,y+1,x+2+k%3,y+8),fill="#253842")

    def get(self,t):
        return (self.first,2) if t==0 else (self.last,7)


class SparseCamera(unittest.TestCase):
    def test_sparse_workspace_previews_only_the_exact_bound_terminal_frame(self):
        clip=Clip()
        whole=lens.select(ROW,clip)
        self.assertIsNotNone(whole)
        approach=lens.sparse_result_preview(ROW,clip,whole)
        self.assertIsNotNone(approach)
        image,m=teaser.frame(clip,ROW,approach,0.)
        expected=_view(clip.last,approach["crop"],approach["rect"])
        x,y,w,h=approach["rect"]
        self.assertIsNone(ImageChops.difference(image.crop((x,y,x+w,y+h)),expected).getbbox())
        self.assertEqual(m["layers"][0]["sourceFrame"],7)
        self.assertIsNone(lens.sparse_result_preview(dict(ROW,hash="6"*64),clip,whole))

    def test_original_continuous_capture_without_optional_media_label_remains_native(self):
        row=dict(ROW)
        del row['mediaSource']
        clip=Clip(row=row)
        self.assertIsNotNone(lens.sparse_result_preview(row,clip,lens.select(row,clip)))

    def test_dense_blank_external_or_large_state_keeps_normal_opening(self):
        for args in (dict(flat=True),dict(full=True),
                    dict(row=dict(ROW,mediaSource="operator_recording_matched_to_verified_step"))):
            clip=Clip(**args)
            with self.subTest(args=args):
                self.assertIsNone(lens.sparse_result_preview(clip.row,clip,lens.select(clip.row,clip)))
        table=dict(ROW,resultKind="native-table-sort",surface=dict(kind="native-table-sort"))
        clip=Clip(row=table)
        self.assertIsNone(lens.sparse_result_preview(table,clip,lens.select(table,clip)))

    def test_existing_short_openings_remain_and_both_phases_have_time(self):
        self.assertEqual(lens.preview_window(29,30),0)
        for frames in (44,49,61,70):
            result=lens.preview_window(frames,30)
            self.assertGreaterEqual(result,20)
            self.assertLessEqual(result,25)
            self.assertGreaterEqual(frames-result,24)


if __name__ == "__main__":
    unittest.main()
