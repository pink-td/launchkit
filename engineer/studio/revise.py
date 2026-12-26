"""New cut from immutable research & capture. Keep the earlier render for comparison."""
from production import *
import shutil
async def revise(repo,old,new):
    sub=safe(repo).replace('/','--')
    prev=DATA/'films'/old/sub
    dest=DATA/'films'/new/sub
    if not (prev/'materials.json').exists():raise ValueError('acquisition incomplete '+repo)
    dest.mkdir(exist_ok=True,parents=True)
    for file in ['source.json','report.md','brief.md','choice.md','request.md','capture.md','materials.json','files.json']:
        if file=='materials.json' and load(prev/file).get('route')=='C':continue
        if (prev/file).exists() and not (dest/file).exists():shutil.copyfile(prev/file,dest/file)
    if load(prev/'materials.json').get('frames') and (prev/'capture').is_dir() and not (dest/'capture').exists():shutil.copytree(prev/'capture',dest/'capture')
    if (prev/'editorial.md').exists() and not (dest/'previous-review.md').exists():
        (dest/'previous-review.md').write_text(J(load(prev/'master.json').get('alerts',[]))+' '+(prev/'editorial.md').read_text('utf8'),'utf8')
    await run(repo,new)
async def batch():
 ap=argparse.ArgumentParser()
 ap.add_argument('--source',default='ensemble');ap.add_argument('--run',default='edition')
 ap.add_argument('--jobs',type=int,default=2);ap.add_argument('repos',nargs='*')
 args=ap.parse_args()
 for name in [args.source,args.run]:
    if not re.fullmatch(r'[\w-]+',name):raise ValueError()
 if args.jobs<1 or args.source==args.run:ap.error('use positive jobs and a separate run')
 pool=asyncio.Semaphore(args.jobs)
 async def task(repo):
    async with pool:
        try:await revise(repo,args.source,args.run)
        except Exception as err:print(repo,repr(err)[:330],flush=True);return True
 if any(await asyncio.gather(*(task(x) for x in args.repos or (BASE/'batch.txt').read_text().split()))):raise SystemExit(1)
if __name__=='__main__':asyncio.run(batch())
