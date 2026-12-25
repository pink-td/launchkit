"""Seal or verify the complete product sources before unseen repositories are disclosed."""
import argparse,hashlib,json,os,re,sys,subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from backend.evidence_reel import secure,sha,tool
from backend.core import DATA,utc

def inventory():
    paths={}
    for group in ('backend','frontend','tests','tools'):
        folder=secure(ROOT,group)
        for p in folder.rglob('*'):
            rp=p.relative_to(ROOT)
            if p.is_file() and '__pycache__' not in rp.parts and p.suffix.lower() in ('.py','.cjs','.js','.mjs','.jsx','.ts','.tsx','.css','.html','.json','.frag','.glsl','.ps1','.wav','.mp3','.ttf','.txt'):
                q=secure(ROOT,*rp.parts);paths[rp.as_posix()]=sha(q)
    for name in ('Motion.cmd','Stop-Motion.cmd','requirements-local.txt','dot-review.env'):
        paths[name]=sha(secure(ROOT,name))
    bins={x:dict(sha256=sha(Path(tool(x))),version=subprocess.check_output([tool(x),'-version'],timeout=7).decode('utf8','replace').splitlines()[0]) for x in ('ffmpeg','ffprobe')}
    from tools.source_preview_dependencies import dependency_root
    home=dependency_root(ROOT)
    compiler=secure(home,'node_modules','@esbuild','win32-x64','esbuild.exe')
    toolsha=sha(compiler)
    if toolsha!='ec02ee9b14ab332416fedd10614dfb80eed5304d94f67745067c011934a8c3c3':raise ValueError('Unexpected optional static-transformer build; do not freeze')
    bins['offlineTypescript']={'sha256':toolsha,'version':'esbuild/0.28.1','mode':'stdin transformation only; never execute repository code'}
    tw=secure(home,"tools","vendor_tailwind","tailwindcss-v3.4.19-windows-x64.exe")
    if tw.is_file():
        tailwind_sha=sha(tw)
        if tw.stat().st_size!=40042568 or tailwind_sha!="a15158c4c5e0e7a75f7229bfe4986fe7710d2edc468b6f96c8981f78ab211347":
            raise ValueError("Official optional Tailwind compiler is not verified; do not freeze")
        bins["offlineTailwind"]={"sha256":tailwind_sha,"version":"Tailwind CSS v3.4.19",
                                "bytes":40042568,"mode":"only copy-owned static inputs and literal config"}
    runtime={}
    for mod in ('playwright','numpy','pillow','fastapi','uvicorn','scipy','pydantic'):
        for meta in secure(home,'.runtime').glob(mod+'-*.dist-info/METADATA'):
            runtime[meta.parent.name]=sha(secure(home,*meta.relative_to(home).parts))
    payload={'sources':dict(sorted(paths.items())),'runtime':runtime,'mediaTools':bins,'python':sys.version.split()[0]}
    fingerprint=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(',',':')).encode()).hexdigest()
    return fingerprint,payload
def load_or_create(tag,verify=False):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{2,50}',tag):raise ValueError('Invalid freeze tag')
    folder=secure(DATA,'acceptance');folder.mkdir(exist_ok=True)
    out=secure(folder,'freeze-'+tag+'.json');digest,data=inventory()
    if verify or out.exists():
        saved=json.loads(out.read_text('utf8'))
        if saved['fingerprint']!=digest:raise ValueError('Product changed after freeze; do not count as blind first pass')
        return saved
    doc=dict(schema='studio-product-freeze/1',tag=tag,created=utc(),fingerprint=digest,inventory=data,
        passRule='Only one unassisted public repository URL/commit, exact source -> local product brief -> causal gate -> continuous native recording and negative control/replay -> encoded video-only H.264 and native ROI matches -> verified output package. A technical candidate is not a commercial release.',
        noneOf=['user-provided recording','archived product recut','repo-specific adapters','paid model calls','running repository code on the host'])
    with out.open('x',encoding='utf8') as f:json.dump(doc,f,ensure_ascii=False,indent=2)
    return doc
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('tag');ap.add_argument('--verify',action='store_true');args=ap.parse_args();m=load_or_create(args.tag,args.verify);print(json.dumps({k:m[k] for k in ('tag','fingerprint','created')}))
