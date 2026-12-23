"""A compact second cut. Review the actual ordered events, not another abstract pitch."""
from copy import deepcopy
from backend.core import save

RULES="""你是商业短片终审导演。你得到按时间排序的实际画面文字，不是剧本。逐镜检查前后因果、措词和画面。观众只看这些内容，能马上知道产品解决什么吗？禁止生硬短句、空话、技术参数轮播、虚构数据和未经证明的宣传。先讲痛点或直接演示，聚焦一件顺畅的事，把同一个例子带到结果。无须让每一个镜头都有字幕。删掉重复和次要功能，删去未验证界面。注意中文口语自然，品牌正文只用给定语言，保留代码。保留主要事实及真正有用的界面素材。输出 JSON {"notes":"发现的关键问题","edits":[{"i":0,"op":"可选，替换指令","a":"可选","b":"可选","caption":"可选","object":"可选","action":"镜头目的和实际动作","drop":false}]}，i从0开始，只返回要改变的字段，每个镜头最多修改一次，不要改seal的品牌。
禁止用安装、导入或依赖配置代替真实使用，保留产品动作、示例和结果。不要添加说明性文字。只允许seal有caption。canvas是美术师按action绘制的分层动画，保留无字动作和细节。全片演示主线仅一两个原文例子，其余优先视觉。kinetic只给a一个短句。若有多张真实截图，可用gallery，a按观看顺序填写真实编号以|分隔，b空；scan时a为一个真实编号，b为该图内要聚焦的区域编号如r1,r2。无图禁止scan和gallery。rewrite逐字演出a到b，sculpt是实物拉开揭示b。至少保留四镜。"""
def apply_edits(score,review):
    out=deepcopy(score)
    rows=out['shots'];remove=set()
    for p in review.get('edits',[]):
        if not isinstance(p,dict):continue
        i=p.get('i')
        if not isinstance(i,int) or not 0<=i<len(rows):continue
        r=rows[i]
        if (p.get('drop') is True or p.get('op')=='drop') and r.get('op')!='seal':
            remove.add(i);continue
        for key in ('op','a','b','caption','object','action','style','transition','camera'):
            if key=='op':
                from backend.motion.production import OPS
                if p.get(key) not in OPS or r.get('op')=='seal':continue
            if key in p and isinstance(p[key],str) and len(p[key])<160:
                if key in ('a','b','caption') or p[key]:r[key]=p[key]
    out['shots']=[r for i,r in enumerate(rows) if i not in remove]
    return out

def review(run,agent,draft,raw):
    from backend.motion.production import compile_edit
    j=run.j
    visible=compile_edit(j,draft,raw)
    scenes=visible['studio']['scenes']
    # Operate on emitted ids so a missing screenshot cannot shift the edit indices.
    material={a['name'].split('.')[0]:[a['path'][-48:],{r['label']:r.get('text','')[:32] for r in a.get('regions',[])[:11]}] for a in j['repo']['media']}
    from backend.core import load
    from backend.motion.production import unsupported
    evidence=load(run.path/'brief.json')['evidence']
    data=dict(facts=[str(e.get('text',''))[:160] for e in evidence.values() if e.get('kind')=='doc'][:45],examples=load(run.path/'motion-input.json').get('examples',[]),product=j['repo']['name'],language=run.q['language'],intent=run.q['focus'],identity=j['brief']['position'],
              story=draft.get('story'),limits=j['brief']['limits'][:3],assets=material,
              ordered=[[i,s.get('op'),s.get('object',''),s.get('a',''),s.get('b',''),s.get('caption',''),s.get('action','')] for i,s in enumerate(raw['shots']) if isinstance(s,dict)],
              missing=visible['issues'][:3],cutCount=len(scenes))
    edit=agent.ask('DIRECTOR',RULES+' 排查无文档支持的权限、速度、安全或效果承诺，换成具体用途。不能引入原始方案以外的函数名，禁用没有文档依据的调用。不要将具体动作换成看不懂的抽象图标。保持原镜头数量，宁可改写也不要大量删除。',data,'导演终审 · 对照实际分镜和上屏文字',min(4600,1500+50*run.q['seconds']))
    save(run.path/'editorial.json',edit)
    try:
        adjusted=apply_edits(raw,edit)
        plan=compile_edit(j,draft,adjusted)
        from backend.motion.production import critique
        if unsupported(plan,evidence):raise ValueError('unknown symbol')
        if len(plan['shots'])<min(len(visible['shots']),int(run.q['seconds']/3.75)+1):raise ValueError('cut count')
        if set(critique(plan).split('。'))-{''}-set(critique(visible).split('。')):raise ValueError('copy density')
        if any(r['op']=='scan' for r in scenes) and not any(r['op']=='scan' for r in plan['studio']['scenes']):raise ValueError('missing footage')
    except (TypeError,KeyError,ValueError) as err:
        plan=visible
        save(run.path/'editorial-state.json',dict(accepted=False,reason=str(err)[:200]))
        return plan
    save(run.path/'editorial-state.json',dict(accepted=True))
    return plan
