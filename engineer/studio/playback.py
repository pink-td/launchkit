from team import *
from export import render,sema
from campaign_film import api
from pathlib import Path
import subprocess, imageio_ffmpeg
BASE=Path(__file__).parent
def compose(plan,unit,js):
 stage=(BASE/'stage.js').read_text('utf8').replace('/*TRACK*/',J(plan['shots']))
 # Restore the caller's transform even if generated layers have unbalanced save/restore.
 return unit,js+'\n'+stage
def quality(stats,plan):
 bad=[];events=[]
 for s in plan['shots']:
    rows=[row for row in stats if s['from']/30<=row[2]<s['to']/30]
    events.append([s['action'][:48],len(rows),sum(x[0]<.22 for x in rows),sum(x[1]>10 for x in rows)])
    if len(rows)>=3 and sum(x[0]<.22 for x in rows)>=len(rows)-1:bad.append('缺少前景细节 '+s['action'])
    if len(rows)>=5 and max(x[1] for x in rows[1:])<.22:bad.append('连续停滞 '+s['action'])
 if sum(x[1] for x in stats[1:])/(len(stats)-1)<5:
    bad.append('画面变化极弱，主体太小或动作过于缓慢。把当前画面改为明确的特写与全景接力，突出单个关键物体，扩大运动幅度并在操作后形成强烈视觉对比。')
 if max(x[1] for x in stats if x[2]<2.3)<4:
    bad.append('前两秒没有有效视觉变化，重排开场，用具象物体撞入、变形或直接动作让陌生观众秒懂产品。')
 return bad,events
async def complete(t,plan,unit,js,material):
 f=t.path;D=plan['seconds']
 for i in range(4):
    try:
        async with sema:stats=await asyncio.to_thread(render,f,D,*compose(plan,unit,js),True)
        bad,measures=quality(stats,plan)
        t.store('probe.json',J(dict(stats=stats,shots=measures,alerts=bad)))
        if material['frames'] and not any(load(f/'used.json')):
            bad.append('没有使用可用原始帧。请选择和动作相关的stills[0]作为真实证据，局部放大，与其他镜头联动。')
        trace=[]
        for shot in plan['shots']:
            samples=[(row[2],labels,use) for row,labels,use in zip(stats,load(f/'labels.json'),load(f/'used.json')) if shot['from']<=row[2]*30<shot['to']]
            if samples:
                sec,labels,use=samples[len(samples)//2]
                trace.append([sec,sorted(labels,key=lambda v:-v[-1])[:5],use])
        t.store('render-trace.json',J(trace))
        if i==0 or not (f/'editorial.md').exists():
            audit=await t.ask('review','逐镜核对计划及代码，检查视觉结果证据（各镜头的采样数/低细节帧数/强变化帧数），指针错位、卡片遮挡、纯文字静止、演示与事实冲突。不得假称观看。存在必须修改的问题以FIX开头，否则以KEEP开头，限250字。 各镜中间采样包括秒数、绘制文字及坐标[文字,左,基线,右,高]、素材调用数，检查1280x720范围和文案的因果关系，注意绘制后有可能被覆盖。'+J(trace)+J(plan)+J(measures)+J(material)+unit+js,'director',turns=1)
            decision=await t.ask('director','审片并作最终决定。发现实际故障、丢失核心意思请以 FIX 开头写可执行的动画修改要求，否则 KEEP。保留原计划时长。'+J(plan)+audit+J(bad),'review',turns=1)
            t.store('editorial.md',audit+'\n'+decision)
            if decision.strip().startswith('FIX') or audit.strip().startswith('FIX'):
                bad.append(audit[:480]+decision[:180])
        if material['frames'] and not any(load(f/'used.json')) and i<3:
            bad.insert(0,'必须在一个动作镜头中直接调用ctx.drawImage(stills[0],0,0,1280,720)，在此基础上裁切或配合动效，保持可读至少一秒。')
            raise ValueError(J(bad))
        if bad and i<2:raise ValueError(J(bad))
        if bad:t.store('flags.json',J(bad))
        print(f.name,'preview',flush=True)
        if os.getenv('PROOF'):return
        async with sema:await asyncio.to_thread(render,f,D,*compose(plan,unit,js),False)
        break
    except ValueError as error:
        t.emit('renderer','review','error',str(error))
        if i==3:raise
        is_layer=str(error).startswith('layers.js') or any(('at '+n+' (') in str(error) for n in re.findall(r'function\s+(\w+)',unit))
        name='layers.js' if is_layer else 'animation.js'
        goal='返回所有图层函数（不含shot）' if is_layer else '仅返回完整function shot(ctx,i,u,t,D)，i从0起、u仅本镜进度、t全片秒，保留所有分镜'
        code=await t.ask('builder' if is_layer else 'motion','修复以下问题。'+goal+'。只返回代码，不包含其他函数副本。'+api+str(error)[:1200]+J(plan)+unit+js,'director',turns=1,code=True)
        t.store('before-'+str(i)+'-'+name,unit if is_layer else js)
        result=t.artifact(name,code)
        if is_layer:unit=result
        else:js=result
 t.store('master.json',J(dict(seconds=D,digest=sha(f/'master.mp4'),source=material['route'],assetFrames=sum(bool(x) for x in load(f/'used.json')),alerts=bad)))
 print(f.name,'film',flush=True)
