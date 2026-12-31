import unittest
import numpy as np

from reading import change_box, interval, match_pixels, probes
from phrasing import decide


class Reading(unittest.TestCase):
    def test_obstruction_and_crops(self):
        old = np.zeros((864,1536,3),dtype=np.uint8)
        new = old.copy()
        new[30:90,48:80] = 240
        pts = probes(old,new,[0,0,96,96])
        full = dict(projection=1,crop=[0,0,1536,864],matrix=[1.25,0,0,1.25,0,0])
        self.assertEqual(match_pixels(pts,new,[full],1),1)
        self.assertEqual(match_pixels(pts,old,[full],1),0)
        self.assertEqual(match_pixels(pts,new,[full],2),0)
        self.assertEqual(match_pixels(pts,new,[dict(full,crop=[0,0,30,60])],1),0)
        self.assertEqual(match_pixels(pts,new,[dict(full,matrix=[1,0,0,1,2000,0])],1),0)
        self.assertIsNone(probes(old,old,[0,0,120,120]))

    def test_gaps_and_late_native_result(self):
        s = dict(attention=dict(readFrames=8),events=[dict(id=2,time=.2,begin=0,stop=30)])
        rows = [dict(i=i,used=True,media=i,resultMatch=1 if i!=15 else 0)
                for i in [0,3,6,9,12,15,18,21,27]]
        info = interval(s,rows,3)
        self.assertEqual((info["first"],info["last"],info["span"]),(6,12,7))
        self.assertEqual(info["review"],"short")
        self.assertEqual(interval(s,rows,1)["span"],1)
        self.assertEqual(interval(s,[],3)["review"],"unmeasured")

    def test_both_delivery_limits_without_padding(self):
        for frames in (450,3600):
            self.assertEqual(decide(dict(adopt=[]),[[0,frames,frames,frames]],{})["frames"],[frames])
        for frames in (449,3601):
            with self.assertRaises(ValueError):
                decide(dict(adopt=[]),[[0,frames,frames,frames]],{})

    def test_new_output_beyond_old_detail_and_inverted_ink(self):
        old = np.full((864,1536,3),255,np.uint8)
        new = old.copy()
        new[480:492,100:199]=0
        box = change_box(old,new,[50,380,260,150])
        bounded = change_box(old,new,[50,478,260,70],[50,438,260,40])
        self.assertEqual(bounded[1],478)
        distant = change_box(old,new,[50,478,260,70],[50,120,260,40])
        self.assertEqual(distant[1],478)
        overflow = change_box(old,new,[50,486,260,70],[50,120,260,40])
        self.assertLessEqual(overflow[1],480)
        self.assertTrue(box[1] < 480 < box[3] and box[2] >= 199)
        points = probes(old,new,box)
        mark = dict(projection=4,crop=[0,0,1536,864],matrix=[1.25,0,0,1.25,0,0],lightInk=True)
        self.assertEqual(match_pixels(points,255-new,[mark],4),1)
        self.assertEqual(match_pixels(points,255-old,[mark],4),0)
        self.assertIsNone(change_box(old,new,[0,0,100,100]))

    def test_result_window_cannot_include_next_input(self):
        from test_continuous_action import example
        from sequence import compile_cut
        shot,assets = example()
        del shot["scenes"][0]["landingDetail"]
        self.assertLessEqual(compile_cut(shot,assets)["clips"][0][3],assets["events"][0]["until"])

    def test_review_has_to_account_for_frozen_or_short_results(self):
        from reading import questions,verify_response,unresolved
        rows = [dict(scene=0,resultWindow=dict(review="short",samples=8,nativeFrames=4)),
                dict(scene=1,resultWindow=dict(review="check meaning",samples=8,nativeFrames=1))]
        flags=questions(rows)
        answer=dict(returnTo="none",readingReview={"0":dict(decision="unresolved",reason="late result")})
        with self.assertRaises(ValueError):
            verify_response(answer,flags)
        answer["readingReview"]["1"]=dict(decision="keep",reason="read a static receipt")
        verify_response(answer,flags)
        self.assertEqual(unresolved(answer),[dict(kind="reading",scene=0,unresolved="late result")])
        answer["readingReview"]["0"]["decision"]="revise"
        with self.assertRaises(ValueError):
            verify_response(answer,flags)

    def test_unsettled_native_result_is_not_a_motion_reconstruction(self):
        from premiere import classify_repair
        material = dict(resultWindow=dict(event=7,required=28,review="short"))
        request = dict(kind="story",returnTo="motion",task="animate missing outcome")
        routed = classify_repair(request,dict(events=[dict(id=7)]),material,None)
        self.assertEqual(routed["returnTo"],"director")
        self.assertNotIn("animate",routed["task"])
        self.assertIn("28",routed["task"])
        self.assertEqual(classify_repair(dict(request,kind="camera"),{},material,None)["returnTo"],"motion")

    def test_graphic_padding_needs_an_editorial_change(self):
        from phrasing import check_story_time
        card=dict(use=[],purpose="read the outcome",visual="summary",words="done",focus="value")
        draft=dict(durationReason="leave room for the result",scenes=[card,dict(card,seconds=12)])
        with self.assertRaises(ValueError):
            check_story_time(draft)
        draft["scenes"][1]["purpose"]="resolve the musical pause with the brand"
        check_story_time(draft)
        draft["durationReason"]=" "
        with self.assertRaises(ValueError):
            check_story_time(draft)
