"""Negative cases for shared production state. No remote model or untrusted source is executed."""
from unittest import TestCase,IsolatedAsyncioTestCase
from unittest.mock import patch,AsyncMock
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from zipfile import ZipFile
import json
from hub import Ledger,sha,save,digest
from studio_room import feasible_vote
from blocking import resolve
from phrasing import conform,constraints,options
from groove import pulse_map
from projector import at
from integrity import approved_media, archive_print
from working_set import Workspace,inspect_entries,readable
from showcase import candidates,browser_bundle,launch
from sequence import verified_mount,editorial_ids
import service


def cut():
    plan={"frames":600,"scenes":[],"clips":[],"events":[]}
    for i in range(4):
        a=i*150
        e=dict(id=i,op="click",time=a/30+.5,begin=a,stop=a+150)
        plan["scenes"].append(dict(id=i,start=a,end=a+150,seconds=5,events=[e]))
        plan["clips"].append([a,a+150,i*3,i*3+3])
        plan["events"].append(e.copy())
    return plan


class Clock(TestCase):
    def test_last_action_requires_explicit_retiming(self):
        raw=cut()
        s=raw["scenes"][0]
        s["attention"]=dict(readFrames=34)
        first=s["events"][0]
        first["stop"]=75
        s["events"].append(dict(id=19,op="click",time=4,begin=75,stop=150))
        raw["clips"][:1]=[[0,75,0,1.5],[75,150,1.5,3]]
        bounds=constraints(raw)
        lo=bounds[0][2]
        self.assertGreater(lo,150)
        with self.assertRaisesRegex(ValueError,"explicit choice"):
            feasible_vote(dict(adopt=[]),bounds,{})
        with self.assertRaisesRegex(ValueError,"evidence limits"):
            conform(raw,dict(timing=dict(before=[150]*4,frames=[lo-1,150,150,150])))
        choices=options(bounds,{"music":dict(edits=[[0,lo,"let result land"]])},[
            dict(sender="motion",receiver="builder",response=dict(decision="reject",edits=[[0,lo+1,"no"]]))])
        self.assertEqual(list(choices),["music.0"])
        timing=feasible_vote(dict(adopt=["music.0"]),bounds,choices)
        after=conform(raw,dict(timing=timing))
        result=after["scenes"][0]["events"][-1]
        self.assertGreaterEqual(result["stop"]-30*result["time"],34-0.001)
        self.assertEqual(raw["scenes"][0]["end"],150)
        s["attention"]["readFrames"]=80
        with self.assertRaisesRegex(ValueError,"new cut"):
            constraints(raw)

    def test_sparse_identifiers(self):
        from studio_room import identifiers
        from intent import steady_rows
        ctx=dict(events=[dict(id=1),dict(id=8)],scenes=[[0],[1],[2]])
        self.assertIn("[1, 8]",identifiers(ctx))
        with self.assertRaisesRegex(ValueError,"choose once"):
            steady_rows(dict(steady=[[2,"wrong field"]]),ctx)

    def test_counter_moves_exposure_and_audio(self):
        raw=cut()
        b=constraints(raw)
        picks=options(b,{"music":dict(edits=[[0,126,"rest"]])},[
            dict(sender="motion",receiver="builder",response=dict(edits=[[1,135,"motion"]]))])
        vote={"adopt":["music.0","reply-motion.1"]}
        outcome=feasible_vote(vote,b,picks)
        p=conform(raw,dict(timing=outcome))
        self.assertEqual(p["frames"],561)
        self.assertEqual(raw["frames"],600)
        self.assertEqual([e["begin"] for e in p["events"]],[0,126,261,411])
        for e in p["events"]:
            self.assertAlmostEqual(at(p,e["time"]*30),3*e["id"]+.3,places=4)
        self.assertEqual(p["scenes"][1]["events"][0],p["events"][1])
        self.assertEqual(p["events"][2]["time"],9.2)
        self.assertEqual(at(p,561),12)

    def test_reject_low_priority_without_padding(self):
        b=constraints(cut())
        available=options(b,dict(music=dict(edits=[[i,90,"acceleration"] for i in range(4)])),[])
        v={"adopt":["music.2","music.3","music.0","music.1"]}
        outcome=feasible_vote(v,b,available)
        self.assertEqual(outcome["frames"],[150,150,90,90])
        self.assertEqual(v["durationVeto"],["music.0","music.1"])
        with self.assertRaises(ValueError):feasible_vote({"adopt":["unapproved"]},b,available)

    def test_forbid_unavailable_material(self):
        with self.assertRaises(ValueError):
            options(constraints(cut()),dict(motion=dict(edits=[[0,3,"fast"]])),[])
        with self.assertRaises(ValueError):resolve([],cut())
        self.assertEqual(editorial_ids(dict(events=[dict(id=1,op="click",changed=[],motion=0)]),[1]),[])

    def test_musical_phrase_follows_action_and_break(self):
        s=cut()["scenes"][0]
        s["events"][0]["time"]=1.07
        part=dict(cycle=4,tracks=dict(piano=[[0,60,1,.7],[2,64,1,.8]]))
        score=dict(sync=[0],turns={"0":62})
        warp,rows=pulse_map(s,part,score,0,.5,0)
        self.assertAlmostEqual(warp(1.0),1.07)
        self.assertAlmostEqual(warp(2.0),62/30)
        self.assertEqual(len(rows),2)
        self.assertTrue(all(warp(i/100)<warp((i+1)/100) for i in range(500)))
        self.assertEqual((warp(0),warp(5)),(0,5))
        part["break"]=[.15,.50]
        self.assertFalse(pulse_map(s,part,score,0,.5,0)[1])


class Evidence(IsolatedAsyncioTestCase):
    async def test_trial_uses_repo_files_and_refs(self):
        with TemporaryDirectory() as folder:
            with ZipFile(Path(folder)/"repo.zip","w") as z:
                z.writestr("r/ui/start.html",'<input><script src="missing.js"></script>')
                z.writestr("r/dist/demo.js","function action(){}")
                z.writestr("r/README.md","not source")
                team=SimpleNamespace(z=z,files=readable(z.infolist()),emit=lambda *a:None,
                    llm=AsyncMock(return_value=dict(content='{"select":[[0,"action"],[999,"no"]]}')))
                ws=Workspace(team)
                result=await inspect_entries(team,ws,"demo")
                self.assertEqual(len(result),1)
                self.assertNotIn("README.md",result[0])
                self.assertTrue(ws.refs)
                pages,bundles=candidates(team)
                self.assertEqual(pages,[("ui/start.html",1,1,1,False)])
                self.assertEqual(browser_bundle(bundles),"dist/demo.js")
                self.assertIsNone(browser_bundle(bundles+["dist/other.js"]))
                mount=dict(page=pages[0][0],bundle=bundles[0])
                cmd,url=launch(**mount)
                recipe=dict(mount=mount,commands=[dict(command=cmd)],actions=[dict(op="open",url=url)])
                self.assertEqual(len(verified_mount(team,dict(mount=mount),recipe)["sources"]),2)
                recipe["commands"][0]["command"]="other"
                self.assertIsNone(verified_mount(team,dict(mount=mount),recipe))


class Approval(TestCase):
    def test_archive_is_immutable_and_legacy_is_marked(self):
        target=archive_print(self.f,self.f/"spot.mp4",self.audit["sha"])
        with patch.object(service,"ROOT",self.f.parent),patch.object(service,"find",return_value=dict(path=str(self.f))):
            self.assertIn("历史",service.cuts("id")[0]["disclosure"])
        (self.f/"spot.mp4").write_bytes(b"new edit")
        self.assertEqual(sha(target),self.audit["sha"])
        with self.assertRaises(ValueError):
            archive_print(self.f,self.f/"spot.mp4",self.audit["sha"])
        self.assertEqual(sha(target),self.audit["sha"])

    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.f=Path(self.tmp.name)
        l=self.l=Ledger(self.f)
        (self.f/"raw-a").mkdir()
        def make(name):
            path=self.f/name
            path.write_bytes(name.encode())
            return sha(path)
        l.put("take",dict(folder="raw-a",raw=make("raw-a/video.bin"),events=make("raw-a/time.json"),
                          measure=dict(digest=make("raw-a/operation.mp4"))))
        l.put("cut",{"frames":470},["take"])
        for k in "AB":
            l.put("mix"+k,dict(hash=make("master"+k+".wav")),["cut"])
        l.put("soundLock",dict(choose="B"),["mixA","mixB"])
        (self.f/"raw-a/layers/obj").mkdir(parents=True)
        l.put("plates",dict(objects=[dict(id="obj",subject=make("raw-a/layers/obj/object.png"),
              plate=make("raw-a/layers/obj/plate.png"),source=make("raw-a/layers/obj/before.png"))]),["take"])
        make("program.js")
        l.put("assembly",dict(file="rehearsal",program="program.js",codeHash=digest("program.js")),["soundLock","plates"])
        a=dict(assembly=l.head("assembly"),score=l.head("soundLock"),cut=l.head("cut"))
        ver=l.put("candidate",a,["assembly","soundLock","cut"])
        self.audit=dict(verified=True,recorded=True,version=ver,approval=a,sha=make("spot.mp4"),
                        mainCapture="raw-a/operation.mp4")
        save(self.f/"audit.json",self.audit)
        l.put("reviewFile",self.audit,["candidate"])

    def tearDown(self):
        self.l.db.close()
        self.tmp.cleanup()

    def test_source_boundary_version_and_cross_project(self):
        from fastapi.testclient import TestClient
        self.audit.update(route=dict(paths=["B","C"],boundary="仅演示"),humanReview="pending")
        self.l.put("reviewFile",self.audit,["candidate"])
        save(self.f/"audit.json",self.audit)
        with patch.object(service,"find",return_value=dict(path=str(self.f))),TestClient(service.app) as c:
            path="/projects/job/media/spot.mp4"
            row=service.cuts("job")[0]
            self.assertIn("模拟服务",row["disclosure"])
            self.assertIn("概念示意",row["disclosure"])
            self.assertEqual(row["stage"],"待审片")
            self.assertEqual(c.get(path+"?v=expired").status_code,409)
            self.assertEqual(c.get(path+"?v="+row["version"]).content,b"spot.mp4")
            self.assertEqual(c.get("/projects/job/media/raw-b/operation.mp4").status_code,404)
        for bad in ("../spot.mp4","/spot.mp4","raw-a/../spot.mp4"):
            self.assertIsNone(service.local_asset(self.f,bad))

    def test_review_gap_uses_verified_facts_not_internal_messages(self):
        p=dict(state="incomplete",path=str(self.f))
        for evidence,expected in [(dict(usable=[]),"证据不足"),(dict(pickup="private"),"补拍")]:
            self.l.put("inspection",evidence)
            message=service.review_gap(p)
            self.assertIn(expected,message)
            self.assertNotIn("private",message)
        self.l.put("inspection",{})
        self.l.put("take",dict(unavailable=True))
        self.assertIn("拍法不可行",service.review_gap(p))

    def test_payload_swap_and_legacy_preview(self):
        with patch.object(service,"find",return_value=dict(path=str(self.f))):
            save(self.f/"review-print/review.json",dict(assembly=self.l.head("assembly"),movie="early"))
            self.assertEqual(service.cuts("id")[0]["file"],"spot.mp4")
            for name in ("masterA.wav","masterB.wav","raw-a/video.bin","raw-a/time.json","raw-a/operation.mp4","spot.mp4",
                         "program.js","raw-a/layers/obj/object.png","raw-a/layers/obj/plate.png","raw-a/layers/obj/before.png"):
                path=self.f/name;payload=path.read_bytes()
                path.write_bytes(b"old")
                self.assertEqual(service.cuts("id"),[])
                path.write_bytes(payload)
            self.assertFalse(approved_media(self.f,dict(self.audit,version="wrong")))
            self.assertFalse(approved_media(self.f,dict(self.audit,diagnostic=True)))

    def test_creative_head_change_without_graph_edge_blocks_playback(self):
        l=self.l
        for scope in ("story","cameraRepair","artDirection","blocking","typeMap"):
            with self.subTest(scope=scope):
                head=l.put(scope,dict(choice="first"))
                clock=dict(version=head,frames=470,heads={scope:head})
                a=dict(self.audit["approval"],timeline=clock)
                ver=l.put("candidate",a,["assembly","soundLock","cut"])
                audit=dict(self.audit,version=ver,approval=a,verifiedClock=dict(version=head,frames=470),
                           media=dict(frames=470))
                save(self.f/"audit.json",audit)
                l.put("reviewFile",audit,["candidate"])
                self.assertTrue(approved_media(self.f,audit))
                archive_print(self.f,self.f/"spot.mp4",audit["sha"])
                l.put(scope,dict(choice="revised"))
                self.assertFalse(approved_media(self.f,audit))
                from integrity import prior_prints
                self.assertEqual(prior_prints(self.f)[0]["version"],ver)

    def test_timeline_invalidates_old_approval(self):
        self.assertTrue(approved_media(self.f,self.audit))
        archive_print(self.f,self.f/"spot.mp4",self.audit["sha"])
        old=self.l.head("candidate")
        self.l.put("cut",{"frames":510},["take"])
        self.assertFalse(approved_media(self.f,self.audit))
        with patch.object(service,"find",return_value=dict(path=str(self.f))):
            item=service.history("id")[0]
            self.assertEqual(item["version"],old)
            self.assertIn("失效",item["disclosure"])
            self.assertEqual(sha(service.prior_movie("id",item["sha"]).path),self.audit["sha"])
            self.assertFalse(service.cuts("id"))
        for key in ("candidate","assembly","soundLock","reviewFile"):
            self.assertFalse(self.l.head(key))
        self.assertTrue(self.l.db.execute("select content from versions where hash=?",(old,)).fetchone())


class Separation(TestCase):
    def test_click_row_next_to_response(self):
        import numpy as np
        from framing import separate_action
        a=np.full((432,768),255,dtype=np.uint8)
        a[30:41,10:200]=65
        a[43:90,10:460]=110
        b=a.copy()
        b[43:90,150:460]=255
        e=dict(x=98,y=73,changed=[20,78,920,180])
        control,result=separate_action(a,b,e)
        self.assertLessEqual(control[0][1]+control[0][3],result[0][1])
        self.assertGreater(result[0][2],800)
        self.assertIsNone(separate_action(a,b,dict(e,op="drag")))
        a[41:43,10:40]=10
        self.assertIsNone(separate_action(a,b,e))
