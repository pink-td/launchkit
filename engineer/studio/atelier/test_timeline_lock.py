from copy import deepcopy
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import AsyncMock, Mock, patch
from projector import at
import premiere
from timeline_lock import seal, verify, match


def fixture(n=1560):
    intervals = [(0,750,0,9),(750,810,9,9),(810,n,9,20)] if n>810 else [(0,n,0,10)]
    return dict(brand="fixture",frames=n,clips=[list(c) for c in intervals],
                scenes=[dict(id=i,start=a,end=b,seconds=(b-a)/30,events=[],words="hold")
                        for i,(a,b,*_) in enumerate(intervals)],
                actorTracks=[],events=[],score="A",cues=[2],direction=dict(version=1))


class Timeline(IsolatedAsyncioTestCase):
    def test_complete_timebase_and_bounds(self):
        for count in (450,1560,3600):
            p=fixture(count)
            lock=seal(p,{},int)
            rows=[dict(i=i,time=at(p,i),media=int(at(p,i))) for i in range(count)]
            self.assertEqual(verify(lock,rows)["fixedSourceFrames"],60 if count>810 else 0)
            if count==1560:
                self.assertEqual(lock["holds"],[[750,810,9]])
                for field in ("i","time","media"):
                    bad=deepcopy(rows)
                    bad[809][field]+=1
                    with self.assertRaisesRegex(ValueError,"SCENE=1"):
                        verify(lock,bad)
            with self.assertRaises(ValueError):
                verify(lock,rows[:-1])
        for n in (449,3601):
            with self.assertRaises(ValueError):
                seal(fixture(n),{},int)

    def test_same_length_is_not_same_decision(self):
        p=fixture()
        lock=seal(p,{},int)
        for mutate in (lambda q:q["scenes"][0].update(words="other"),
                       lambda q:q["scenes"][0].update(transition="jump"),
                       lambda q:q.update(score="B"),
                       lambda q:q.update(actorTracks=[{"x":1}]),
                       lambda q:q.update(paths={"0":{"camera":"locked"}}),
                       lambda q:q["direction"].update(version=2),
                       lambda q:q["clips"][0].__setitem__(2,1)):
            q=deepcopy(p)
            mutate(q)
            with self.assertRaises(ValueError):
                match(lock,seal(q,{},int))
        with self.assertRaises(ValueError):
            match(lock,seal(p,{"mixA":"changed"},int))
        p["sourceJoins"]=[dict(first=749,last=812,source=[8,10])]
        with self.assertRaisesRegex(ValueError,"protected hold"):
            seal(p,{},int)
        p["clips"][1][0]+=1
        with self.assertRaisesRegex(ValueError,"discontinuous"):
            seal(p,{},int)

    async def test_change_during_director_review(self):
        t=SimpleNamespace(snapshot=lambda k:dict(profile={},returnTo="none"),
                          ledger=Mock(head=str),decide=AsyncMock(return_value=dict(releaseBlockers=[])))
        p=fixture()
        with patch.object(premiere,"plan_for",side_effect=[p,dict(p,cues=[4])]):
            with self.assertRaisesRegex(ValueError,"invalidated"):
                await premiere.approve(t,"")
        with patch.object(premiere,"plan_for",return_value=p):
            approval=await premiere.approve(t,"")
        self.assertFalse(approval["humanApproved"])
        t.path=None
        t.snapshot=lambda k:approval if k=="candidate" else {}
        with patch.object(premiere,"plan_for",return_value=dict(p,cues=[7])):
            with self.assertRaisesRegex(ValueError,"invalidated"):
                premiere.output(t)
