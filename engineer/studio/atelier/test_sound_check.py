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

    def test_written_arrangement_preserves_required_actions(self):
        from score import check_score
        from source import load
        self.scene["events"].append(dict(id=3,time=1.5,op="click"))
        self.score["ensemble"]=True
        part=self.score["parts"][0]
        import intent
        options=intent.sound_offers(dict(scenes=[self.scene]),dict(music=dict(
            soundSpace=[[0,"asWritten","preserve the solo"],[0,"essentialOnly","one contact"]])),[])
        votes=intent.sound_vote(dict(soundVotes={k:[True,"protect the solo"] for k in options}),options)
        intent.apply_sound(self.score,votes)
        part["tracks"]["bass"]=[[0,40,2,.6]]
        check_score(self.score,1)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)
            result=session(folder,self.plan,self.score,"B")
            record=load(folder/"timingB.json")
            self.assertTrue(verified_mix(folder,"B",result,self.plan))
            self.assertEqual(record["omittedActions"],[3])
            self.assertEqual(record["ensemble"],[])
            self.assertEqual(record["actions"],[[.5,"press",2]])
            self.assertEqual(record["asWritten"],[0])
        for key in ("asWritten","essentialOnly"):
            with self.assertRaises(ValueError):
                check_score(dict(self.score,parts=[dict(part,**{key:"false"})]),1)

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


    def test_equal_length_recuts_and_bad_master(self):
        from copy import deepcopy
        from source import sha
        with TemporaryDirectory() as tmp:
            f = Path(tmp)
            rec = session(f,self.plan,self.score,"A")
            self.assertTrue(verified_mix(f,"A",rec,self.plan))
            moved = deepcopy(self.plan)
            moved["scenes"][0]["events"][0]["time"] += .1
            self.assertFalse(verified_mix(f,"A",rec,moved))
            master = f/"masterA.wav"
            original = master.read_bytes()
            for offset, value in ((-4,8000),(-16000,32767)):
                data = bytearray(original)
                data[offset:offset+2] = value.to_bytes(2,"little")
                master.write_bytes(data)
                self.assertFalse(verified_mix(f,"A",dict(rec,hash=sha(master)),self.plan))
            master.write_bytes(original)
            (f/"timingA.json").write_text("{}")
            self.assertFalse(verified_mix(f,"A",rec,self.plan))

    def test_focus_mix_is_local_and_deterministic(self):
        from mastering import focus_mix
        base = np.zeros((SR,2),dtype="float32")
        fx = base.copy()
        fx[SR//2]=.5
        def mix(hit):
            return focus_mix(base,fx,[[.5,"tap",3]],[],hit)
        self.assertGreater(mix([3])[SR//2,0],mix([])[SR//2,0])
        np.testing.assert_array_equal(mix([3]),mix([3]))
        self.assertFalse(mix([3])[:SR//2].any())


    def test_masked_actions_get_headroom_without_pumping_gaps(self):
        from mastering import cue_balance, focus_mix
        music = np.random.default_rng(4).normal(0,.06,(SR,2)).astype("float32")
        silent = np.zeros_like(music)
        cue=[[.5,"press",7]]
        self.assertEqual(cue_balance(music,silent,.5,True),(0,0))
        np.testing.assert_array_equal(focus_mix(music,silent,cue,[],[7]),
                                      focus_mix(music,silent,[],[],[]))
        faint = cue_balance(music,music*.08,.5,True)
        clear = cue_balance(music,music*4,.5,True)
        self.assertEqual(clear[0],0)
        self.assertGreater(faint[0],clear[0])
        self.assertGreater(faint[1],clear[1])
        self.assertLessEqual(faint[0],.67)
        self.assertLessEqual(faint[1],.66)
        single=focus_mix(music,music*.08,cue,[],[7])
        np.testing.assert_array_equal(single,focus_mix(music,music*.08,cue*2,[],[7]))
        self.assertTrue(np.isfinite(single).all())

    def test_recurrence_keeps_solo_chords_sync_and_cadence(self):
        from arrangement import phrase_dynamics
        plan=dict(scenes=[dict(id=4,start=0,end=120,events=[dict(id=2,time=2)])])
        def score(tracks):
            return dict(parts=[dict(cycle=4,tracks=tracks)],sync=[2])
        line=[[i,62+2*i,.4,.6] for i in range(4)]
        part=score(dict(keys=line,harp=line))
        def gains(data):
            return phrase_dynamics(plan,data,.5,0)
        adjusted=gains(part)
        self.assertTrue(adjusted)
        self.assertEqual(adjusted,gains(score(dict(harp=line,keys=line))))
        self.assertTrue(all(2<t<3.5 for _,_,t in adjusted))
        self.assertEqual(len(adjusted),len({t for _,_,t in adjusted}))
        self.assertFalse(gains(score(dict(keys=line))))
        self.assertFalse(gains(dict(part,licensed="local")))
        self.assertFalse(gains(dict(part,preserveDynamics=True)))
        self.assertFalse(gains(score(dict(keys=line,harp=[]))))
        chord=line+[[i,70+i,.5,.5] for i in range(4)]
        self.assertFalse(gains(score(dict(keys=chord,harp=chord))))
