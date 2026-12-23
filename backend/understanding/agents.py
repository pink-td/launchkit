"""Explicit bounded agent loops with verifiable evidence references."""
from pydantic import BaseModel,Field,ValidationError
from backend.core import digest,cached,save
from backend.providers import provider
from typing import Literal
import re
class Step(BaseModel):
    step:str=Field(min_length=1,max_length=220)
    refs:list[str]=Field(min_length=1)
class Feature(BaseModel):
    title:str
    value:str
    refs:list[str]=Field(min_length=1)
class Relation(BaseModel):
    trigger:str
    result:str
    link:Literal['explicit','separate']
    refs:list[str]=Field(min_length=1)
class Study(BaseModel):
    relations:list[Relation]=Field(default_factory=list)
    identity:str=Field(min_length=3)
    user:str
    context:str
    before:str
    after:str
    journey:list[Step]=Field(min_length=2,max_length=9)
    technical:list[Step]=Field(min_length=1,max_length=10)
    features:list[Feature]=Field(min_length=1,max_length=16)
    limits:list[str]
    questions:list[str]
    sources:list[str]
class Strategy(BaseModel):
    scope:Literal['product','feature']='product'
    argument:list[str]=Field(default_factory=list)
    audience:str
    problem:str
    promise:str
    object:str
    alternatives:list[str]=Field(min_length=2)
    angle:str
    why:str
    hero:list[str]=Field(min_length=1)
    support:list[str]
    omit:dict[str,str]
    proof:list[str]
    cta:str
    caveats:list[str]
TOOLS="""你是产品研究员，先独立研究此仓库。首轮核对定位、目标用户和主要业务领域，次轮优先补查跨功能的真实状态变化与可见结果，排除部署、项目托管和贡献者流程。可以调用以下只读工具：
files 按领域词匹配路径，search 在源码搜实际符号或多关键词，docs 查文档，definition 查定义，callers 查调用点，read 按精确路径和行号向后读22行，function 读 Python 函数。工具 query 只填短关键词或符号，空格分开，path 除 read/function 外可选作范围过滤。搜索英文代码用英文名。返回 {"question":"需要查明的事实","actions":[{"tool":"search","query":"...","path":"","line":1}]}。一次并行最多5项，避免重复。优先找用户触发、最终落点、外部集成和有说服力的例子，覆盖开头提到的重要功能。不要只查实现入口。"""
RESEARCH="""整理已核实产品事实。用通俗语言，用户路径与技术执行路径分开。用户路径点名实际对象、入口、动作、用户可见结果和交付位置，覆盖日常工作最后一公里。保持不同触发路径的输出区别。能力列表保留主要价值和所有重要协同能力（同类渠道合并列全名称），不要将测试降级机制当主功能。证据仅可用提供的 E 编号，分别区分官方声明和实际实现，不得声称运行验证。返回
{"identity":"产品品类与用途","user":"谁","context":"在哪里用","before":"原有痛点","after":"可见改变","journey":[{"step":"用户行为或可见结果","refs":["E1"]}],"technical":[{"step":"调用或输出","refs":["E1"]}],"features":[{"title":"短名","value":"对用户的价值与实际支持范围","refs":["E1"]}],"sources":["真实界面、演示或文档线索"],"limits":["证据边界"],"questions":["仍缺的关键事实"]}。每条最多3个证据，核心用户路径完整后才停止。另须输出 relations 数组，每项 {"trigger":"上游动作","result":"下游用户可见的状态","link":"explicit 或 separate","refs":["E1"]}。只有实现或文档明确支持因果才选 explicit。相邻独立功能用 separate，不能声称自动联动。技术路径引用实现代码。"""
MARKET="""你是软件产品营销策划。默认是整体产品发布，只有用户明确聚焦单功能时才是功能介绍。自动识别受众时选择实际使用产品的人。提炼一个用户能复述的核心收益，先描述一个具体使用困境和产品出现后的可见变化。核心功能只作证据，无须凑数。选择最能兑现主张的能力，其余可省略。不得暗示证据未证明的联动。比较至少两个不同角度，依目标受众、痛点、使用前后变化、差异性、可感知性、证据和演示可行性选出一个值得看完的主题。删去工程流水账。从用户想完成的一件事出发，找出最能证明产品独特价值的一次可见变化。只强调与这件事有关的功能。区分产品实际使用场景和仓库托管、贡献指南。proof写出输入与可核实结果，渠道仅在确实重要时涉及。15秒突出一次价值兑现，30秒演一条线并组合亮点，更长可多场景，不按功能数填满。用户指定重点优先。每个 F 功能编号必须且只能归到 hero、support 或 omit 之一，omit 逐条给理由。返回
{"scope":"product 或 feature","argument":["场景","关键变化","用户最终得到的好处"],"audience":"谁","problem":"具体痛点","promise":"一句话主张","object":"贯穿的具体对象","alternatives":["方向1","方向2"],"angle":"主张","why":"为什么能吸引用户","hero":["F1"],"support":["F2"],"omit":{"F3":"原因"},"proof":["需要出现的具体真实画面"],"cta":"短行动召唤","caveats":["事实边界"]}。若关键产品证据不足会改变选择，可只返回 {"investigate":"疑问","actions":[{"tool":"search","query":"英文关键词"}]}，一次最多3项，由研究员补查。"""
def run_tools(index,actions,run,seen):
    reply=[]
    for a in actions[:5]:
        if not isinstance(a,dict) or digest(a) in seen:continue
        seen.add(digest(a));run.check()
        rows=index.tool(a)
        reply.append([a,rows])
        run.log('只读调查 · '+str(a.get('tool'))[:25]+' '+str(a.get('query') or a.get('path',''))[:76]+' · '+str(len(rows))+' 项')
    return reply
def validated(agent,role,prompt,data,label,model,verify):
    for n in range(2):
        raw=agent.ask(role,prompt,data,label,3000)
        try:
            obj=model.model_validate(raw).model_dump()
            problem=verify(obj)
            if not problem:return obj
        except ValidationError as e:problem=str([(x['loc'],x['type']) for x in e.errors()][:4])
        data={**data,"correction":"重新输出完整对象，修正 "+str(problem)[:430]}
    raise ValueError(label+' 未通过检查 '+str(problem)[:230])
def verify_study(obj,index):
    bad=[r for node in obj['journey']+obj['technical']+obj['features']+obj.get('relations',[]) for r in node['refs'] if r not in index.facts]
    if bad:return '无效证据 '+str(bad)
    if 'relations' in obj and not obj['relations']:return '缺少带证据的行为关系'
def assignment(market,features):
    ids=market['hero']+market['support']+list(market['omit'])
    if set(ids)!=set(features) or len(ids)!=len(features):return '能力有遗漏或重复，需要分别归类 '+','.join(features)
def investigate(run,agent,index):
    key=digest(['study5.1',index.repo,index.ref,provider(run.config,'PRODUCT')[:2],run.q['language']])
    previous=cached(key)
    if previous and not run.q.get('refresh'):
        run.log('复用相同提交的研究与证据，跳过仓库研究请求')
        index.facts=previous['facts']
        index.terms={(f['file'],f['line']):k for k,f in index.facts.items()}
        index.visited.update(f['file'] for f in index.facts.values())
        index.prior_scanned=previous['scanned']
        return previous['study']
    data={'language':run.q['language'],'repository':index.overview()}
    if run.q['language']=='中文':
        local=next((p for p in index.paths if re.search('^readme[_.-](?:zh|cn)',p,re.I)),None)
        if local and local!=index.readme:
            data['localDoc']=index.view(index.read(local,1,30))[:12]
    seen=set();data['investigations']=[]
    for i in range(2):
        plan=agent.ask('PRODUCT',TOOLS+('已做第一轮。优先补查遗漏证据。若已充分则 actions 为空。' if i else ''),data,'研究员 · 规划补查' if i else '研究员 · 建立假设',850)
        if not plan.get('actions'):break
        run.log(str(plan.get('question','调查交付位置'))[:135])
        results=run_tools(index,plan['actions'],run,seen)
        if not results:break
        data['investigations'].append(results)
    if not any(f['kind']!='doc' for f in index.facts.values()):
        run_tools(index,[dict(tool='search',query='main export return render')],run,seen)
    data.pop('investigations')
    data['evidence']=index.view(list(index.facts)[len(data['repository']['intro']):])[:105]
    study=validated(agent,'PRODUCT',RESEARCH,data,'研究员 · 核对触发、产物、去向',Study,lambda obj:verify_study(obj,index))
    cached(key,dict(study=study,facts=index.facts,scanned=len(index.texts)))
    return study
def plan_market(run,agent,index,study):
    feats={'F'+str(i+1):f for i,f in enumerate(study['features'])}
    data={'request':{k:run.q[k] for k in ('seconds','language','focus','audience','breadth')},'study':{**study,'features':feats},'declared':index.view([k for k,f in index.facts.items() if f['file']==index.readme][:23])}
    prompt=MARKET
    response=agent.ask('MARKETING',prompt,data,'策划 · 比较主题及取舍',2000)
    if response.get('investigate'):
        run.log('策划请求补查 · '+str(response['investigate'])[:160])
        data['extra']=run_tools(index,response.get('actions',[])[:3],run,set())
        prompt+=' 补查已结束，现必须给出方案。'
    else:
        try:
            m=Strategy.model_validate(response).model_dump()
            if not assignment(m,feats):return m
        except ValidationError:pass
        prompt+=' 重新检查分类，所有 F 编号必须各出现一次。'
    return validated(agent,'MARKETING',prompt,data,'策划 · 核对价值与证据覆盖',Strategy,lambda obj:assignment(obj,feats))
def contract(run,study,m,index):
    features={f'F{i+1}':{**f,'source':f['refs'][0]} for i,f in enumerate(study['features'])}
    report=index.report()
    report['coverage']['searched']=max(report['coverage']['searched'],getattr(index,'prior_scanned',0))
    hard=[]
    if not any(index.facts[r]['kind']=='implementation' for g in study['journey']+study['technical'] for r in g['refs']):hard.append('用户路径缺少实现证据，请确认文档与项目一致。')
    targets=set(m['hero']+m['support'])
    if any(not features[k]['value'].strip() for k in targets):hard.append('缺少关键用户价值')
    if not all(study[k].strip() for k in ['identity','context','user','before','after']):hard.append('用户场景不完整')
    brief={**m,'position':study['identity'],'features':list(features.values()),'route':study['journey'],'limits':study['limits']+m['caveats'],'study':study,'capabilities':features,'checks':hard}
    run.j.update(brief=brief,repo=report)
    save(run.path/'brief.json',{'version':1,'commit':index.ref,'request':run.q,'brief':brief,'evidence':index.facts})
    run.log('宣传简报 · '+m['promise'][:100])
    return brief
