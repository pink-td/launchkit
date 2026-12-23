"""Independent follow-up checks. Surface additional implementation evidence without treating it as a live test."""
from backend.core import save
from backend.understanding.repository import CODE,SECRET
import re
OUTPUT=re.compile(r'\b(?:return|yield|render|show|draw|write|save|send|publish|display|emit|export|insert|update|respond|notify|output|print|execute)\w*\b',re.I)
def verify(run,idx):
    j=run.j;b=j['brief']
    # A second independent pass prioritises outward effects under implementation directories.
    terms=set(re.findall(r'[a-z]{4,}',str([idx.facts[x]['text'] for k in b['hero'] for x in b['capabilities'][k]['refs']]).lower()))
    results=[];seen=set()
    for p in idx.paths[:1200]:
        if not CODE.search(p) or re.search('test|spec|example|fixtures',p,re.I):continue
        hits=[]
        for line,s in enumerate(idx.lines(p),1):
            if len(s)>290 or SECRET.search(s):continue
            m=OUTPUT.search(s)
            if not m or s.lstrip().startswith(('#','//','*','import ')):continue
            score=len(terms.intersection(re.findall(r'[a-z]{4,}',(p+' '+s).lower())))
            hits.append((-score,p,line,s))
        results+=sorted(hits)[:4]
    keys=[]
    for _,p,line,s in sorted(results):
        if s in seen:continue
        seen.add(s)
        if k:=idx.row(p,line,s):keys.append(k)
        if len(keys)>=40:break
    meta=idx.report()
    j['repo']['facts']=meta['facts'];j['repo']['coverage']=meta['coverage']
    levels={}
    for code,f in b['capabilities'].items():
        tags={idx.facts[r]['kind'] for r in f['refs']}
        levels[code]='实现引用' if 'implementation' in tags else '用例引用' if 'example' in tags else '文档声明'
    j['audit']=dict(outputs=keys,levels=levels,limitations=['源码与截图仅说明实现或界面，不能证明已运行。'])
    save(run.path/'brief.json',dict(version=1,commit=idx.ref,request=run.q,brief=b,evidence=idx.facts,audit=j['audit']))
    run.log('交付位置复核 · '+str(len(keys))+' 条实现线索，记录功能依据等级')
