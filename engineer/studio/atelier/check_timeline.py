"""Offline, isolated 52-second clock fixture using an existing long capture."""
from projector import Reader,setup,vm,encode_range,FF,sha,load,save
from timeline_lock import seal,verify
from hub import digest
from sequence import compile_cut
import subprocess
from pathlib import Path


def check(r,out):
    m=load(r/'diagnostic.json')
    raw=r/m['source']['folder']
    assert sha(raw/"video.bin")==m["source"]["raw"]
    rd=Reader(raw)
    out.mkdir(exist_ok=True,parents=True)
    if not rd.times or rd.times[-1] < 14.5:
        rd.file.close()
        raise ValueError("fixture needs at least 14.5 seconds of source")
    p=compile_cut(dict(brand='clock',idea='testing',art={},scenes=[
        dict(seconds=n,use=u,purpose="result",visual="proof") for n,u in [(25,[0]),(2,[]),(25,[1])]]),
        dict(duration=rd.times[-1],events=[dict(id=0,op="click",at=.3,until=7.3),dict(id=1,op="click",at=7.7,until=14.5)]))
    js='function paint(t){image(0,0,1536,864,0,0,W,H)}'
    clock=seal(p,dict(source=m["source"]["raw"],program=digest(js)),rd.index)
    try:
        with vm(1360) as v:
            setup(v,out,p,js)
            path=encode_range(v,rd,out,p,0,1560,digest([p,js,clock]),320)
    finally:
        rd.file.close()
    rows=load(path.with_suffix('.json'))['frames']
    proof=verify(clock,rows)
    assert all(row["used"] for row in rows)
    assert proof['fixedSourceFrames']==60
    assert len({row['media'] for row in rows[750:810]})==1
    frames=subprocess.check_output([FF,'-v','error','-i',str(path),'-map','0:v:0','-vf','scale=80:45','-pix_fmt','gray','-fps_mode','passthrough','-f','rawvideo','-'])
    assert len(frames)==1560*80*45
    print(proof)
    save(out/'proof.json',dict(verified=proof,lock=clock,video=path.name,sha=sha(path),decoded=len(frames)//3600))


if __name__ == "__main__":
    import sys
    check(Path(sys.argv[1]).resolve(),Path(sys.argv[2]).resolve())
