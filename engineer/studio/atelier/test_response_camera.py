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
