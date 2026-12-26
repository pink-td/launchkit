import sys,os,json,time,base64,datetime,argparse,hashlib,collections,concurrent.futures,threading,re
from pathlib import Path
from PIL import Image,ImageChops,ImageStat
from machine import VM
from artifacts import Assets
from brain import loop,assess,settings,clean
from source import DATA,BASE,save,load,listing,get,safe,sha
def at():return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')
def difference(a,b):
    with Image.open(a) as im,Image.open(b) as out:
        if im.size!=out.size or im.size!=(1366,820):return 0
        return round(ImageStat.Stat(ImageChops.difference(im.convert('RGB'),out.convert('RGB')).convert('L')).mean[0],4)
class Job:
    def __init__(self,root,row,n):
        category,repo,ref=row;self.repo=safe(repo);self.row=row
        self.folder=root/f'{n:03}'
        self.folder.mkdir(exist_ok=True,parents=True)
        self.data=dict(index=n,repo=repo,category=category,requestedRef=ref,prompt='',start=at(),calls=[],tools=[],frames=[],stage='boot',level=0)
    def save(self):save(self.folder/'result.json',self.data)
    def log(self,name,args,result):
        self.data['tools'].append(dict(at=at(),tool=name,args=json.loads(clean(json.dumps(args,ensure_ascii=False))),result=result))
        self.save()
    def execute(self,name,args):
        if name=='note':return dict(saved=args['fact'])
        if name=='retrieve':return self.assets.retrieve(**args)
        if name=='release':return self.assets.release(**args)
        if name=='image':return self.assets.image(**args)
        if name=='shell':
            command=args.get('command','')
            if not isinstance(command,str) or len(command)>9000:raise ValueError('command')
            return self.vm.shell(command,seconds=max(1,min(55,int(args.get('seconds',12)))),background=args.get('background') is True)
        if name!='browser':raise ValueError('unknown tool')
        frames=self.data['frames']
        result=self.vm.rpc('browser',steps=args['steps'])
        if 'frame' in result:
            raw=base64.b64decode(result.pop('frame'),validate=True)
            k=len(frames);filename=f'frame-{k:02}.jpg';p=self.folder/filename
            p.write_bytes(raw)
            with Image.open(p) as im:
                if im.size!=(1366,820) or im.format!='JPEG':raise ValueError('bad frame')
                im.verify()
            diff=difference(self.folder/frames[-1]['file'],p) if frames else 0
            steps=args['steps']
            visible=result.get('url','').startswith(('http://127.0.0.1','http://localhost')) and bool(result.get('text') or result.get('controls'))
            frames.append(dict(file=filename,hash=sha(p),delta=diff,visible=visible,act=any(s['op'] in ('click','drag','fill','key','type') for s in steps),url=result['url'][:160]))
            result['frameIndex']=k;result['pixelChange']=diff
            if visible:self.data['level']=max(2,self.data['level'])
        return result
    def judge(self):
        d=self.data;frames=d['frames']
        d['stage']='review';self.save()
        if not frames:return
        actions=[dict(step=t['args'],visible=t['result'][:1510]) for t in d['tools'] if t['tool']=='browser']
        startup=[t['args']['command'][:300] for t in d['tools'] if t['tool']=='shell' and 'command' in t['args']]
        payload=dict(repo=self.repo,assets=d.get('assets'),operations=actions[-9:],commands=startup[-14:])
        result=assess(payload,d['calls'])
        d['review']=result
        if result.get('app') is True and any(f['visible'] for f in frames):
            d['level']=3
            if any(f['act'] and f['delta']>.015 and f['visible'] for f in frames[1:]):
                d['level']=4
                if result.get('passed') is True and not d.get('finish',{}).get('blocked',True):
                    d['level']=5
    def run(self,turns,limit,fixture=None):
        d=self.data
        try:
            src=DATA/'sources'/self.repo/self.row[2]
            meta=load(src/'info.json');path=src/'source.zip'
            d.update(source=meta,stage='vm');self.save()
            with VM() as vm:
                self.vm=vm
                d.update(kernel=vm.info['version'],stage='load')
                self.save()
                if path.is_file() and meta.get('hash') and sha(path)==meta['hash']:
                    raw=vm.load(path)
                    if raw.get('status')==0:d['level']=1
                    self.initial=json.dumps(raw,ensure_ascii=False)[:1600]+('。部分工程，大文件详见 /work/.lk-omitted；需要时用 retrieve 获取。' if meta.get('filtered') else '')
                else:
                    self.initial='完整源码未能取得。可查官方 release。'+str(meta.get('errors',[]))[:210]
                self.assets=Assets(self.repo,path,vm,d)
                vm.serve()
                if fixture:fixture(self)
                d.update(stage='explore');self.save()
                loop(self,turns,limit)
                d['packages']=vm.broker.count
                self.judge()
            d['stage']='complete'
        except Exception as e:
            import traceback
            d.update(error=clean(type(e).__name__+' '+str(e))[:450],where=[(Path(t.filename).name,t.lineno) for t in traceback.extract_tb(e.__traceback__)[-4:]])
        finally:
            d['end']=at();self.save()
        print(d['index'],self.repo,d['level'],len(d['calls']),d.get('error','')[:130],flush=True)
        return d
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('list');ap.add_argument('run')
    ap.add_argument('--parallel',type=int,default=3)
    ap.add_argument('--turns',type=int,default=17)
    ap.add_argument('--limit',type=int,default=310)
    ap.add_argument('--start',type=int,default=1)
    ap.add_argument('--end',type=int,default=100)
    opts=ap.parse_args()
    settings()
    rows=listing(opts.list)
    root=DATA/'tests'/opts.run
    if (root/'set.json').is_file():assert load(root/'set.json')==rows
    else:save(root/'set.json',rows)
    def run(args):
        i,row=args
        p=root/f'{i:03}'/'result.json'
        if p.exists():return
        Job(root,row,i).run(opts.turns,opts.limit)
    with concurrent.futures.ThreadPoolExecutor(opts.parallel) as pool:
        list(pool.map(run,list(enumerate(rows,1))[opts.start-1:opts.end]))
if __name__=='__main__':main()
