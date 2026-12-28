from unittest import TestCase
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
from instruments import Mixer, SR
from score import session, verified_mix
from arrangement import shape_phrases


class SoundCheck(TestCase):
    def setUp(self):
        self.scene = dict(id=0,start=0,end=60,events=[dict(id=2,time=.5,op="click")])
        self.plan = dict(frames=60,scenes=[self.scene])
        self.score = dict(sync=[2], turns={"2":30}, idea="test", bpm=120, ensemble=False,
                          parts=[dict(cycle=4,tracks=dict(felt=[[0,60,3,.8]]))])

    def test_missing_stem_and_truncated_tail(self):
        with TemporaryDirectory() as tmp:
            f=Path(tmp)
            rec=session(f,self.plan,self.score,"A")
            self.assertTrue(verified_mix(f,"A",rec))
            self.assertEqual([s["file"] for s in rec["rights"]["samples"]],["0.wav"])
            self.assertFalse(verified_mix(f,"A",dict(rec,frames=90)))
            master=f/"masterA.wav"
            raw=master.read_bytes()
            master.write_bytes(raw[:-2000])
            self.assertFalse(verified_mix(f,"A",rec))
            master.write_bytes(raw)
            (f/"effectsA.wav").unlink()
            self.assertFalse(verified_mix(f,"A",rec))

    def test_edit_invalidates_both_tracks_and_approval(self):
        from hub import Ledger
        with TemporaryDirectory() as tmp:
            ledger=Ledger(Path(tmp))
            try:
                ledger.put("cut",self.plan)
                ledger.put("blocking",{"turn":30},["cut"])
                for tag in "AB":
                    ledger.put("mix"+tag,{"frames":60},["blocking","cut"])
                ledger.put("soundLock",{"choose":"A"},["mixA","mixB"])
                ledger.put("candidate",{"review":True},["soundLock"])
                self.scene["end"]+=6
                ledger.put("cut",dict(self.plan,frames=66))
                for key in ("blocking","mixA","mixB","soundLock","candidate"):
                    self.assertFalse(ledger.head(key))
            finally:
                ledger.db.close()

    def test_answer_keeps_written_rest(self):
        m=Mixer(2)
        m.buf[:]=.1
        self.score["parts"][0]["break"]=[.4,.65]
        marks=shape_phrases(m,self.plan,self.score,[[.2,0,"felt",60,.4]],[],.5)
        self.assertEqual(marks,[])
        self.assertLess(np.max(np.abs(m.buf[SR:SR+200])),.001)
        self.assertGreater(np.max(np.abs(m.buf[:200])),.01)

    def test_no_duplicate_answer(self):
        notes=[[.2,0,"felt",60,.4]]
        m=Mixer(2)
        marks=shape_phrases(m,self.plan,self.score,notes,[],.5)
        self.assertEqual(len(marks),1)
        self.assertGreater(np.max(np.abs(m.buf[SR:SR+2000])),.01)
        self.assertFalse(m.buf[:SR].any())
        self.assertEqual(shape_phrases(Mixer(2),self.plan,self.score,notes,[[2,"answer",.92,1]],.5),[])
