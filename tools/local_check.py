"""Report dependency origins, never configuration secrets. Run via Motion.cmd --diagnose."""
import sys, os, shutil, subprocess
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from backend.core import DATA,cfg
from backend.providers import roles
import fastapi, uvicorn, PIL, numpy, httpx, moderngl, imageio_ffmpeg, playwright
def contained(p):
    p=Path(p).resolve(strict=True)
    if not p.is_relative_to(ROOT):raise ValueError('Outside installation: '+str(p))
for key in ('LK_CONFIG','PYTHONPATH','FFPROBE','FFMPEG','LK_NODE_ROOT','LAUNCHKIT_DATA'):
    contained(os.environ[key])
for mod in (fastapi,uvicorn,PIL,numpy,httpx,moderngl,imageio_ffmpeg,playwright):
    contained(mod.__file__)
for p in ('backend/cinema/camera.py','backend/cinema/visible.js','backend/cinema/observe.js','backend/editing/take.frag','frontend/dist/app.js','frontend/dist/app.css','node_modules/esbuild','node_modules/react','backend/editing/space.frag','library','workspace'):
    contained(ROOT/p)
for key in ('FFMPEG','FFPROBE'):
    subprocess.run([os.environ[key],'-version'],check=True,capture_output=True,timeout=7)
assert DATA==ROOT/"workbench"
print('Root:',ROOT)
print('Local dependencies and media tools OK. Python:',sys.executable)
print('Models:',[(r['name'],r['model'],r['ready']) for r in roles(cfg())])
print('Offline review branch: global container service and paid providers disabled.')
