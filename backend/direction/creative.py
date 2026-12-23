"""Concept selection is scoped to one brief. Never read the film library."""
from backend.catalog import catalog,THEMES,SCORES,SETS
from backend.core import save
from backend.acquisition.regions import inventory
from backend.direction.objects import ART,Symbol
import re

CONCEPT="""你为开源软件执导发布短片。比较三个不同叙事视角（例如先给结果再倒叙、实时跟随对象、前后反差；也可以自己设计）。不要把示例当规定。选择最能解释产品、最有吸引力且素材可实现的版本。第一眼要看懂它能为谁做什么。围绕一件具体的事展开，有期待、变化和兑现。按时长、受众和 focus 决定组合几个亮点，逐条排除琐碎细节。不要从安装和打开仓库开始。GitHub 是托管地址，除非该项目真正操作 GitHub。素材只作为证据。给出物体、构图、光线、节拍转折的具体调度。音乐与主题从所给目录精确选 ID。严格 JSON：
{"concepts":[{"angle":"一句创意","opening":"首个可见动作","payoff":"观众看到的结果"}],"choice":0,"why":"这个方向更适合的原因","object":"贯穿全片的具体示例","beats":["画面与动作指示"],"palette":"ID","soundtrack":"ID","rhythm":"节奏变化","art":"美术、材质、排版指示","avoid":["不可宣称的效果"]}。choice 从0开始，简洁，不复述简报。"""
def concept(run,agent):
    j=run.j;b=j['brief'];q=run.q
    opts=catalog()
    inp=dict(request=q,identity=b['position'],object=b['object'],problem=b['problem'],promise=b['promise'],
        route=b['route'],proof=b.get('proof',[]),limits=b['limits'][:6],features={k:[b['capabilities'][k]['title'],b['capabilities'][k]['value']] for k in b['hero']+b['support']},
        hero=b['hero'],assets=inventory(j['repo']['media']),themes=opts['palettes'],scores=opts['scores'] if q['track']=='auto' else [q['track']])
    inp.update(scope=b.get('scope'),argument=b.get('argument'),angle=b.get('angle'),relations=b['study'].get('relations',[]))
    r=agent.ask('DIRECTOR',CONCEPT+ART,inp,'创意导演 · 比较叙事、设计对象、音乐和转折',2550)
    r['symbol']=Symbol.model_validate(r.get('symbol',{})).model_dump()
    ideas=r.get('concepts',[])
    if not isinstance(ideas,list) or not 2<=len(ideas)<=5 or not all(isinstance(i,dict) and i.get('angle') and i.get('payoff') for i in ideas):
        raise ValueError('导演未给出可比较的创意和可见成果')
    index=int(r.get('choice',0))
    if index not in range(len(ideas)):raise ValueError('导演未选中有效方案')
    r['choice']=index
    r['selected']=ideas[index]
    if q['track']!='auto':r['soundtrack']=q['track']
    if r.get('palette') not in THEMES or r.get('soundtrack') not in opts['scores'] and q['track']=='auto':
        raise ValueError('导演未选中有效的美术或音乐资源')
    j['creative']=r
    save(run.path/'creative.json',r)
    run.log('导演选案 · '+str(r['selected']['angle'])[:66]+' / '+r['palette']+' / '+r['soundtrack'])
    return r

def supports(a,s,b):
    """A caption or relevant path can support a static illustration, never an inferred click."""
    if a['kind']=='repository':return False
    text=' '.join([s['headline'],s['intent']]+s['items']+[str(b['capabilities'][k]['title']) for k in s['features']])
    if a['kind']=='pulls':
        return bool(re.search(r'\bPR\b|pull requests?|拉取请求|合并请求',text,re.I) and
            re.search(r'github',str([b.get('position'),b.get('route'),b.get('promise')]),re.I)
            and not re.search(r'通知|评论|回写|review result|comment|notify',s['headline'],re.I))
    if a['kind']!='repo':return False
    if s['target'] and not any(reg['label']==s['target'] for reg in a['regions']):return False
    caption=a.get('caption','')+' '+a.get('path','').rsplit('.',1)[0]
    def words(t):
        t=t.lower()
        return set(re.findall('[a-z]{3,}',t)+re.findall(r'(?=([一-鿿]{2}))',t))-{'image','demo','screen','screenshot','preview','example','asset','assets','docs','readme'}
    tokens=words(caption)
    target=next((r.get('text','') for r in a['regions'] if r['label']==s['target']),'')
    return bool((tokens|words(target))&words(text)) and bool(s['intent'].strip())

def brief_for_cut(j,art):
    b=j['brief'];q=j['request'];cats=catalog()
    track=SCORES.get(art['soundtrack'],{})
    ids=b['hero']+b['support']
    return dict(request=q,creative={k:v for k,v in art.items() if k not in ('concepts','symbol')},
        budget={15:'3–4',30:'5–8',45:'8–11',60:'10–14'}[q['seconds']],
        bpm=track.get('bpm'),sets=SETS[list(THEMES).index(art['palette'])].split(),
        tools={k:v for k,v in cats.items() if k not in ('palettes','scores')},hero=b['hero'],route=b['route'],
        highlights={k:b['capabilities'][k] for k in ids},assets=inventory(j['repo']['media']),symbol=art['symbol']['subject'],scope=b.get('scope'),relations=b['study'].get('relations',[]),angle=b.get('angle'),argument=b.get('argument'),
        evidence={f['id']:f['text'] for f in j['repo']['facts'] if f['id'] in {r for k in ids for r in b['capabilities'][k]['refs']}})

