"""Non-destructive shot-level retakes, with unchanged source and a preview gate."""
from production import *
from playback import compose,render,quality,sema

import shutil
def metrics(stats,plan):
 out=[]
 for i,s in enumerate(plan['shots']):
    rows=[x for x in stats if s['from']<=round(x[2]*30)<s['to']]
    out.append(dict(index=i,change=round(sum(x[1] for x in rows[1:])/max(1,len(rows)-1),2),detail=round(sum(x[0] for x in rows)/max(1,len(rows)),2)))
 return out
def splice(js,patch):
 return 'const originalShot=(()=>{\n'+js+'\nreturn shot;})();\nfunction shot(ctx,i,u,t,D){switch(i){\n'+''.join('case '+str(k)+':return (function(){\n'+v+'\nreturn retake(ctx,u,t,D);})();\n' for k,v in patch.items())+'default:return originalShot(ctx,i,u,t,D)}}'
async def polish(t):
 f=t.path;plan=load(f/'timeline.json');mat=load(f/'materials.json')
 unit=(f/'layers.js').read_text('utf8');base=(f/'animation.js').read_text('utf8')
 stats=load(f/'probe.json')['stats']
 before=metrics(stats,plan)
 brief=J(plan)+J(before)+J(load(f/'render-trace.json'))[:3200]+J(mat)
 advice=await t.ask('review','复核实际采样，change为同镜画面平均变化，detail为细节强度。结合分镜和文字记录找最严重的无信息、重复、远景、开场无冲击力问题。勿自称看过画面。向导演提出最值得局部返工的镜头建议。'+brief,'director',turns=2)
 decision=await t.ask('director','保留整体故事和时长，选最值得返工的1至3镜，若已足够好可不选。不要只拍界面或控件。把产品带来的改变设计成有感染力的广告视觉，开场尤其重要，文字少但必须解释用途。每镜交代起始、运动轨迹、结果、下镜衔接。仅交JSON，edits数组每项index从0开始，goal字符串。'+brief+advice,'review',turns=2)
 try:changes=json.JSONDecoder().raw_decode(decision[decision.index('{'):])[0]['edits'][:3]
 except (ValueError,KeyError,TypeError):
    repair=await t.ask('director','只提供合法JSON，edits数组，最多三项index从0开始、goal字符串，不含其他字段。'+decision[:1800],'review',turns=1)
    changes=parse(repair)['edits'][:3]
 t.store('retakes.json',J(dict(before=before,notes=advice,orders=changes)))
 approved={};current=before
 for item in changes:
    k=item['index']
    if type(k)!=int or not 0<=k<len(before) or k in approved:continue
    goal=item['goal'];name=f'shot-{k}.js'
    problem='初剪未使用可用实拍，优先在此镜用ctx.drawImage配合该镜目标呈现关键局部。' if mat['frames'] and not approved and not any(load(f/'used.json') or []) else ''
    for attempt in range(2):
        prompt="""仅负责指定一镜的局部返工。只写function retake(ctx,u,t,D)，u本镜0到1，t全片秒。使用全幅1280×720精细场景，主体占大部分画面，镜头内物体要发生明确的连续变化，强色彩、速度反差、局部微距、形状转化，不要给截图套框，不要靠标题解释。此镜务必重做美术设计，删除大片浅灰白空白和固定窗口，按产品本身选择饱和的对比色。必须有巨大且易辨认的关键对象占屏幕60%以上。不要整屏贴入网页，提取关键局部重构。前1秒用正在变化的用户成果抓住观众，同时简洁说明它是什么，片尾清楚传达品牌。禁用卡片轮播。可绘制真实stills，索引按frames数组从0起。可调用originalShot(ctx,镜头序号,u,t,D)以便无缝接回下一镜。每帧画满画布。禁止外部资源。有证据价值时使用ctx.drawImage展示原始素材中的关键状态，不必每镜贴图。只给本镜完整代码，不要输出其他镜头。"""+api+brief+J(item)+unit+problem
        code=t.artifact(name,await t.ask('motion',prompt,'director',turns=1,code=True))
        candidate={**approved,k:code}
        try:
            async with sema:probe=await asyncio.to_thread(render,f,plan['seconds'],*compose(plan,unit,splice(base,candidate)),True)
            after=metrics(probe,plan)
            if after[k]['detail']<.25 or after[k]['change']<min(10,current[k]['change']*.8):raise ValueError('主体细节或运动过弱，请调整为全幅大动作')
            if mat['frames'] and not any(load(f/'used.json')):raise ValueError('丢失所有实拍，请使用stills[0]')
            approved=candidate;current=after
            t.emit('motion','director','retake',dict(index=k,before=before[k],after=after[k]));break
        except ValueError as e:
            problem='上次被拒绝，必须修复：'+str(e)[:450]
            t.emit('review','motion','reject',dict(index=k,reason=problem))
 if not approved:
    print(f.name,'no approved changes',flush=True);return
 js=splice(base,approved)
 t.store('original.js',base);t.store('animation.js',js)
 t.store('retakes.json',J(dict(before=before,after=current,notes=advice,orders=changes,applied=list(approved))))
 async with sema:
    stats=await asyncio.to_thread(render,f,plan['seconds'],*compose(plan,unit,js),True)
    alerts,measures=quality(stats,plan)
    t.store('probe.json',J(dict(stats=stats,shots=measures,alerts=alerts)))
    await asyncio.to_thread(render,f,plan['seconds'],*compose(plan,unit,js),False)
 t.store('master.json',J(dict(seconds=plan['seconds'],digest=sha(f/'master.mp4'),source=mat['route'],assetFrames=sum(bool(x) for x in load(f/'used.json')),alerts=alerts)))
 print(f.name,list(approved),flush=True)
async def one(repo,src,dst):
 d=safe(repo).replace('/','--');old=DATA/'films'/src/d;f=DATA/'films'/dst/d
 if not (old/'master.json').exists():return
 if (f/'master.json').exists():
    if load(f/'source.json')!=load(old/'source.json') or not (f/'original.js').exists() or sha(f/'original.js')!=sha(old/'animation.js'):raise ValueError('different source in destination')
    return
 f.mkdir(exist_ok=True,parents=True)
 for n in ['materials.json','files.json','timeline.json','animation.js','layers.js','music.json','source.json','probe.json','render-trace.json','cue.json','work.json']:
    if (old/n).exists():shutil.copyfile(old/n,f/n)
 if (old/'capture').exists():shutil.copytree(old/'capture',f/'capture',dirs_exist_ok=True)
 z=source(repo)
 if sha(z)!=load(f/'source.json')['archive']:raise ValueError('source changed')
 t=Team('https://github.com/'+repo,f,z)
 try:await polish(t)
 finally:t.db.close();t.z.close();await t.client.aclose()
async def main():
 p=argparse.ArgumentParser()
 p.add_argument('src');p.add_argument('dst');p.add_argument('repos',nargs='*')
 a=p.parse_args()
 if a.src==a.dst or not all(re.fullmatch(r'[\w-]+',s) for s in (a.src,a.dst)):raise ValueError()
 pool=asyncio.Semaphore(2)
 async def work(repo):
    if a.repos and repo not in a.repos:return
    async with pool:await asyncio.wait_for(one(repo,a.src,a.dst),1800)
 results=await asyncio.gather(*(work(load(d/'source.json')['url'].removeprefix('https://github.com/')) for d in (DATA/'films'/a.src).iterdir() if (d/'master.json').exists()),return_exceptions=True)
 for err in results:
    if err:print(repr(err)[:300])
 if any(results):raise SystemExit(1)
if __name__=='__main__':asyncio.run(main())
