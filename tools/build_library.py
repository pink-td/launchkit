"""Regenerate local GPU thumbnails and 15 second audition clips."""
from pathlib import Path
import os,sys,subprocess,tempfile,json
root=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(root),str(root/'backend/editing')]
from backend.catalog import *
from backend.editing.score import compose
from stage import *
import imageio_ffmpeg
folder=root/'frontend/dist/look'
folder.mkdir(exist_ok=True,parents=True)
U['energy'].value=.72
for i,(key,spec) in enumerate(THEMES.items()):
    paper,ink,hot,spill,name=spec.split()
    for k,c in [('paper',paper),('accent',hot),('spill',spill)]:U[k].value=rgb(c)
    grid=Image.new('RGB',(1600,180))
    for j in range(5):
        U['scene'].value=i*5+j;U['beat'].value=1.36
        draw(blank,960,540,W,H,mode=20)
        img=Image.frombytes('RGB',(W,H),fb.read(components=3,alignment=1))
        assert img.convert('L').getextrema()[0]!=img.convert('L').getextrema()[1],(key,j)
        grid.paste(img.resize((320,180),Image.Resampling.LANCZOS),(j*320,0))
    grid.save(folder/(key+'.jpg'),quality=94)
(root/'frontend/catalog.json').write_text(json.dumps(dict(**catalog(),sets=[s.split() for s in SETS]),ensure_ascii=False,indent=2),'utf8')
if '--music' in sys.argv:
    target=root/'backend/editing/listen';target.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        song=Path(d)/'clip.wav'
        for k in SCORES:
            compose({'soundtrack':k},15,song)
            subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(),'-v','error','-y','-i',str(song),'-b:a','128k',str(target/(k+'.mp3'))],check=True)
