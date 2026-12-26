"""Independent editorial pass. Use only evidence and the previous generated artifacts."""
from team import *
from campaign_film import api
async def polish(t,p,unit):
 f=t.path
 if (f/'art.json').exists():return await validate(t,load(f/'art.json'))
 root=t.find('readme.md')
 doc=t.read(root[0]) if root else ''
 task="""对成片做终审与精剪。重新检查仓库README产品定位，不能以子模块替代产品。根据已有代码回答纯JSON。
键名为 in,end,intro,closing,hook,win,tag,beats,style,reason。reason写决策理由。必须根据产品具体动作独立决定入场、光影风格、音效时间、配器，不要用默认值。产品出现在全片的12%-84%，以此映射p到秒。全片实长见下。
in和end是 product(ctx,p) 真实可用进度的开始和结束。逐行看动画代码，内部假如在某个p出现品牌、消散、淡黑或退场，务必把end选择在这些发生之前，确保有明确操作结果、没有二次落版；没有就设为1。非空开场。intro根据内容选择split（左文右图）、macro（从产品中心特写打开）、type（有冲击力的超大短句变焦转入界面）、rise（从下方立起），closing可选flare（亮）、ink（极暗）、pearl（瓷白）。开场文案要自然、明确、最多九个中文字，避免英文及数字；win最多12字，tag最多16字；紧扣呈现出来的操作，找真实收益，不要无据承诺。beats是根据产品状态变化调整音效的秒数。style从pulse、chime、drift、drive选一合适节奏。"""
 raw=await t.ask('director',task+str(p.get('duration',22))+'秒。'+doc[:1600]+J(p)+unit,'review',turns=1)
 x=json.loads(raw[raw.index('{'):raw.rindex('}')+1])
 x['end']=min(1,max(.35,float(x['end'])))
 x['in']=min(.25,max(0,float(x['in'])))
 t.store('art.json',J(x))
 return await validate(t,x)

async def validate(t,x):
    def flagged(v):
        return re.search(r'(?:[0-9几数一两三四五十]+[毫分]?秒|秒出|百分百|零延迟|100%)',str(v))
    for k in ('hook','tag','win'):
        if flagged(x[k]):
            revised=await t.ask('review','删除这句中未实测的时间、速度或性能承诺。只返回一句12字以内具体的产品用途短句，纯文本，不得给时间数字或夸张用语。'+x[k]+(t.path/'facts.md').read_text('utf8')[:450],turns=1)
            if flagged(revised) or len(revised)>22:raise ValueError('unverified performance claim')
            x[k]=revised.strip()
            t.store('art.json',J(x))
    return x
