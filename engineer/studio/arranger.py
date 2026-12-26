"""Compose the final cue sheet against the locked edit. Preserve the rough mix."""
from production import *
def validate(x,plan):
    if len(x['energy'])!=len(plan['shots']):raise ValueError(f"能量值数量错误，收到{len(x['energy'])}个，应为{len(plan['shots'])}个")
    x['energy']=[max(0,min(float(v),1)) for v in x['energy']]
    x['starts']=[s['from']/30 for s in plan['shots']]
    if x['lead'] not in ('mallet','reed','pluck','keys'):raise ValueError('lead')
    for name in ['kick','notes']:
        if not re.fullmatch('[01]{16}',x[name]) or '1' not in x[name]:raise ValueError(name)
    if len(x['motif'])!=8 or any(type(i)!=int or not 0<=i<6 for i in x['motif']):raise ValueError('motif')
    x['fx']=[[float(s),k] for s,k in x['fx'] if k in ('tap','rise','impact','shimmer') and 0<=float(s)<plan['seconds']]
    return x
async def arrange_cut(t):
    f=t.path
    if (f/'cue.json').exists():return
    plan=load(f/'timeline.json')
    if not plan:return
    request="""现在对锁定的影片做最终原创编曲。按镜头决定收放、低鼓律动、主乐器和音色，避开均匀铺满，设计呼吸和高潮。仅输出JSON：energy每镜头一个0至1数字；lead从mallet、reed、pluck、keys选择；kick与notes分别是长度16仅含01的字符串，对应四拍内十六分音符是否下低鼓和旋律，至少一处为1；motif为8个0至5的整数数组表示原创和弦音序号；fx为动作拟音数组，每项是[全片秒数,音色]，音色仅选tap、rise、impact、shimmer，按实际动作精确给出。"""+J(plan)+J(load(f/'music.json'))+(f/'animation.js').read_text('utf8')[:5500]
    request+=' 本片镜头总数为'+str(len(plan['shots']))+'，energy长度必须完全相同，逐项填写：'+J([s['from']/30 for s in plan['shots']])
    for _ in range(3):
        answer=await t.ask('music',request,'motion',turns=1)
        try:x=validate(parse(answer),plan)
        except (TypeError,ValueError,KeyError) as e:
            request+=' 修复上次格式错误 '+str(e)+answer[:900];continue
        t.store('cue.json',J(x));return
    raise ValueError('invalid cue')
async def main():
    for batch in sys.argv[1:]:
        if not re.fullmatch('[a-zA-Z0-9_-]+',batch):raise ValueError()
        for f in (DATA/'films'/batch).iterdir():
            if not (f/'master.json').exists() or (f/'cue.json').exists():continue
            url=load(f/'source.json')['url']
            t=Team(url,f,source(url.removeprefix('https://github.com/')))
            try:await arrange_cut(t);print(f.name,flush=True)
            finally:t.db.close();t.z.close();await t.client.aclose()
if __name__=='__main__':asyncio.run(main())
