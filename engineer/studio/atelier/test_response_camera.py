"""Exercise the production camera with synthetic dimensions, without running scene code."""
from pathlib import Path
import subprocess
import unittest


class ResponseCamera(unittest.TestCase):
    def test_live_span_limits_and_missing_evidence(self):
        import numpy as np
        from picture import visible_span
        image = np.full((50,400,3),255, dtype=np.uint8)
        self.assertIsNone(visible_span(image))
        image[5:45,15:145] = [245,38,22]
        image[6,355] = 0
        self.assertEqual(visible_span(image), [15/400,145/400,True])
        image[5:45,150:290] = 20
        self.assertFalse(visible_span(image)[2])

    def test_contact_handoff_and_seek(self):
        here = Path(__file__).parent
        stage = (here / "stage.js").read_text("utf8")
        math = stage[stage.index("const W="):stage.index("function blendInk")]
        camera = (here / "follow.js").read_text("utf8")
        subprocess.run(["node", "-"], input=math + camera + r"""
const assert=require('node:assert/strict');
const plan={paths:{3:{turn:23,poses:[[.25,.4,.65],[.8,.7,.85],[.42,.6,.8]]}}};
const input=[10,80,280,36], result=[40,180,1260,120];
const e={id:3,x:264,time:.33,begin:0,stop:90,changed:[210,182,980,292]};
function at(i){
 const clock=exposure({},i/30,e);
 return responseShot(input,result,e,clock,850)
}
const end=at(89);
for(let i=0;i<90;i++){
 const {x,y,k,alpha,rx,ry,zoom}=at(i);
 assert.ok([x,y,k,alpha,rx,ry,zoom].every(Number.isFinite));
 if(i<=10){
   assert.equal(alpha,1);
   assert.ok(x>=140*k && x+140*k<=W && y>=18*k);
 }
 if(i>35) assert.equal(alpha,0);
 assert.ok(ry-60*zoom>=0 && ry+60*zoom<=850);
}
assert.deepEqual(at(89),end);
assert.ok(end.rx-630*end.zoom>=0 && end.rx+630*end.zoom<=W);
assert.ok(at(21).zoom>end.zoom);
e.stop=35;
assert.equal(at(21).zoom,end.zoom);
assert.equal(exposure({},0,{id:42}),null);
e.stop=90;
e.liveSpan=[[.05,.99,true],[.06,.45,true]];
const reduced=at(89);
assert.ok(reduced.zoom>end.zoom*1.7);
assert.ok(reduced.rx+(.06-.5)*result[2]*reduced.zoom>=0);
assert.ok(reduced.rx+(.45-.5)*result[2]*reduced.zoom<=W);
assert.equal(reduced.alpha,0);
""", text=True, check=True)


    def test_change_follows_actual_pixels(self):
        from picture import response_path
        import numpy as np
        still = np.full((24,256,3),255,dtype="uint8")
        frames = [(0,still)]
        for i in range(1,7):
            img = still.copy()
            img[:,i*30:i*30+25,:]=40
            frames.append((i*4,img))
        points = response_path(frames)
        self.assertGreater(points[-1][1]-points[0][1],.3)
        self.assertEqual(response_path([(i,still) for i in range(5)]),[])
        self.assertEqual(points,response_path(frames))

    def test_tracking_releases_to_unmodified_view(self):
        here = Path(__file__).parent
        stage = (here / "stage.js").read_text("utf8")
        math = stage[stage.index("const W="):stage.index("function blendInk")]
        keys = stage[stage.index("function keys("):stage.index("function image(")]
        camera = (here / "follow.js").read_text("utf8")
        subprocess.run(["node","-"],input=math+keys+camera+r"""
const assert=require('node:assert/strict');
const path=[[5,.2,.1],[24,.6,.15],[36,.8,.1]];
const base={rx:960,ry:620,zoom:1.3};
const at=(pass,settle,duration=2,data=path)=>trackResponse([0,0,1400,95],
 {responsePath:data},{turn:.3,end:duration,pass,settle},940,.8,base);
assert.deepEqual(at(0,0),base);
assert.deepEqual(at(1,1),base);
assert.deepEqual(at(1,.3,1),base);
assert.deepEqual(at(1,.3,2,[]),base);
const mid=at(1,.3);
assert.ok(mid.rx<960 && mid.zoom>1.3 && mid.roll>0);
assert.deepEqual(at(1,.3),mid);
""",text=True,check=True)


    def test_source_fragments_require_real_gutters(self):
        import numpy as np
        from picture import study_regions
        rgb = np.full((120,280,3),255,dtype="uint8")
        box = [16,10,248,100]
        self.assertFalse(study_regions(rgb,box))
        for x in (26,94,191):
            rgb[20:86,x:x+60]=[42,80,230]
        self.assertEqual(study_regions(rgb,box),[[x,20,60,66] for x in (26,94,191)])
        rgb[32:34,26:251]=0
        self.assertFalse(study_regions(rgb,box))

    def test_vertical_and_grid_fragments_use_measured_background(self):
        import numpy as np
        from picture import study_regions, visible_span
        for background in ([8,13,31],[248,241,230]):
            rgb=np.full((200,160,3),background,dtype=np.uint8)
            for y in (10,70,130):
                rgb[y:y+50,10:50]=[210,85,25]
            self.assertEqual(study_regions(rgb,[0,0,60,200]),[[10,y,40,50] for y in (10,70,130)])
            self.assertEqual(visible_span(rgb),[10/160,50/160,True])
            for y in (10,70,130):
                rgb[y:y+50,70:110]=[210,85,25]
            self.assertEqual(study_regions(rgb,[0,0,160,200]),
                             [[x,y,40,50] for y in (10,70,130) for x in (10,70)])
            rgb[0]=[90,90,90]
            self.assertFalse(study_regions(rgb,[0,0,160,200]))
            self.assertIsNone(visible_span(rgb))

    def test_ambiguous_strokes_and_old_layout_do_not_supply_objects(self):
        import numpy as np
        from picture import study_regions, measure_responses
        rgb=np.full((110,240,3),12,dtype=np.uint8)
        for x in (10,90,170):
            rgb[10:90,x:x+50]=230
            rgb[12:88,x+2:x+48]=12
        self.assertFalse(study_regions(rgb,[0,0,240,110]))
        rgb[15:85:8,10:220]=235
        self.assertFalse(study_regions(rgb,[0,0,240,110]))
        event=dict(splitBySpace=False,liveSpan=[[0,1,True]],responsePath=[[0,.5,.1]])
        scene=dict(events=[event],study=dict(frame=0,boxes=[[0,0,100,100]]))
        measure_responses(None,dict(scenes=[scene]))
        self.assertNotIn("study",scene)
        self.assertEqual(event,dict(splitBySpace=False))

    def test_visual_tasks_can_share_a_scene(self):
        from choreography import check_keyframes
        rows = [dict(task=k,scene=i//2,productObject="recorded controls",
                     painPointOrResultBasis="search time",compositionAndGazeHandoff="follow input")
                for i,k in enumerate(("opening","change","peak","ending"))]
        check_keyframes(dict(keyframes=rows),2)
        for bad in (rows[:-1], rows[:-1]+[dict(rows[-1],scene=2)],
                    rows[:-1]+[dict(rows[-1],productObject=" ")]):
            with self.assertRaises(ValueError):
                check_keyframes(dict(keyframes=bad),2)

    def test_source_overlap_visits_each_action_once(self):
        from projector import at, join_windows
        import json
        events=[dict(id=i,begin=i*30,stop=i*30+30,time=i+.25) for i in range(3)]
        p=dict(scenes=[dict(events=events)],clips=[[0,30,0,1.3],[30,60,1.,2.3],[60,90,2.,3.]])
        before=[at(p,i) for i in range(90)]
        self.assertGreater(before[29],before[30])
        joins=join_windows(p,{"0":dict(turn=17),"1":dict(turn=49)})
        self.assertEqual([j["cut"] for j in joins],[30,60])
        after=[at(p,i) for i in range(90)]
        self.assertEqual(after,sorted(after))
        self.assertEqual(after,[at(json.loads(json.dumps(p)),i) for i in reversed(range(90))][::-1])
        for i in (7,8,17,37,38,49,67,68):
            self.assertEqual(before[i],after[i])
        self.assertEqual(join_windows(p,{}),[])
        self.assertEqual(before,[at(p,i) for i in range(90)])
        events[0]["id"]=4
        self.assertEqual(join_windows(p,{"4":dict(turn=17)}),[])
        events[0]["id"]=0
        p["clips"][1][2]=1.6
        self.assertEqual(join_windows(p,{"0":dict(turn=17)}),[])

    def test_projection_crosses_only_matching_source_windows(self):
        here=Path(__file__).parent
        stage=(here/"stage.js").read_text("utf8")
        math=stage[stage.index("const W="):stage.index("function blendInk")]
        subprocess.run(["node","-"],input=math+(here/"follow.js").read_text("utf8")+r"""
const assert=require("node:assert/strict");
const result=[15,180,520,94];
const events=[{id:7,splitBySpace:true},{id:11,splitBySpace:true}];
const seam={cut:50,first:34,last:57,events:[7,11]};
const plan={sourceJoins:[seam],scenes:[{events}],paths:{7:{turn:34},11:{turn:64}},
            details:{7:[null,[result]],11:[null,[result.slice()]]}};
function get(i){
 const left=i<50,top=left?0:220;
 const move={rx:left?940:1430,ry:left?560:500,zoom:left?1.2:5,roll:.12};
 const view=joinResponse(result,events[left?0:1],{},top,i/30,move);
 return [view.rx,view.ry+top,view.zoom,view.roll,view.entrance];
}
assert.deepEqual(get(49).slice(0,4),get(50).slice(0,4));
assert.equal(get(50)[4],0);
assert.equal(get(57)[4],1);
const saved=Array.from({length:40},(_,j)=>get(j+30));
for(let i=69;i>=30;i--)assert.deepEqual(saved[i-30],get(i));
plan.details[11][1][0][0]+=1;
assert.equal(get(49)[2],1.2);
plan.details[11][1][0][0]-=1;
seam.last=50;
assert.equal(get(50)[2],5);
seam.last=57;
events[0].splitBySpace=false;
assert.equal(get(50)[2],5);
""",text=True,check=True)

    def test_display_titles_keep_words_and_graphemes(self):
        here=Path(__file__).parent
        stage=(here/"stage.js").read_text("utf8")
        fonts=stage[stage.index("function displayFont("):stage.index("function entity(")]
        kit=(here/"motionkit.js").read_text("utf8")
        runs=kit[kit.index("const titleSegments="):kit.index("function kinetic(")]
        subprocess.run(["node","-"],input=fonts+runs+r"""
const assert=require("node:assert/strict");
let scale;
const C={save(){},restore(){},translate(){},scale(x,y){scale=[x,y]},fillText(){},
 measureText(t){return {width:Array.from(t).length*100}}};
const glyphs=[],color=()=>{};
assert.deepEqual(titleRuns("Cafe\u0301 中文 V2.0"),["Cafe\u0301"," ","中","文"," ","V2.0"]);
assert.equal(titleRuns("👩‍💻").length,1);
assert.equal(titleWidth("",140,700),0);
assert.ok(titleWidth("确认。",140,700)<300);
assert.equal(titleLayout("API中文",100,700).runs[0].em,106);
assert.equal(titleLayout("API",100,700).runs[0].em,100);
type("A".repeat(50),0,0,200,"white",700,"center",1500);
assert.deepEqual(scale,[.3,.3]);
assert.equal(glyphs[0][3],60);
""",text=True,check=True)

    def test_clean_pass_rejects_camera_drift_and_reports_clipping(self):
        from title_review import review
        clean=dict(i=4,time=.2,media=7,used=True,objects={},marks=[[0,2,5,8]])
        title=dict(title="Words",bounds=[-1,20,300,65],alpha=1)
        written=dict(clean,marks=clean["marks"]+[title])
        report=review([written],[clean],960)
        self.assertEqual(report["outside"],[[4,"Words"]])
        self.assertEqual(report["visibleFrames"],{"Words":1})
        for bad in ([],[written],[dict(clean,media=8)],[dict(clean,marks=[])],[dict(clean,i=5)]):
            with self.assertRaises(ValueError):
                review([written],bad,960)


    def test_title_runs_keep_duplicates_and_gaps(self):
        from title_review import review
        clean=[dict(i=i,time=i/30,media=i,used=True,objects={},marks=[]) for i in range(5)]
        token=dict(title="试",bounds=[10,20,40,60],alpha=1)
        written=[dict(a,marks=[token,token] if a["i"]!=2 else []) for a in clean]
        result=review(written,clean,960)
        self.assertEqual(result["runs"],[dict(tokens=["试","试"],start=i,end=i+2) for i in [0,3]])

    def test_reading_time_preserves_the_fade_and_groups_latin_words(self):
        here=Path(__file__).parent
        kit=(here/"motionkit.js").read_text("utf8")
        camera=(here/"follow.js").read_text("utf8")
        code=kit[kit.index("const titleSegments="):kit.index("function titleLayout(")]
        code+=camera[camera.index("function readingWindow"):camera.index("function liveLabel")]
        subprocess.run(["node","-"],input=code+r"""
const assert=require("node:assert/strict");
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
assert.ok(readingWindow("文".repeat(10),3)>1.8);
assert.ok(readingWindow("A".repeat(10),3)<readingWindow("文".repeat(10),3));
assert.ok(readingWindow("长".repeat(100),1.1)<=.781);
assert.ok(readingWindow("é",2)===readingWindow("e\u0301",2));
""",text=True,check=True)
