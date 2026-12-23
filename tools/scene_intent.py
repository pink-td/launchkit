"""Prioritize already-approved native plans by product research. Never generate actions from documentation."""
from __future__ import annotations
import re
from collections import Counter

# Controlled product concepts, phrasing gathered only from bounded public metadata.
# A concept cannot supply a selector, URL, path, value, or new operation.
TOPICS={
 'compare':r'\bcompar(?:e|es|ing|ison|isons)\b|比较|对比',
 'calculate':r'\b(?:calculat(?:e|es|or|ors|ions?)|comput(?:e|es|ed|ation)|estimat(?:e|es|or|ion))\b|计算|估算',
 'convert':r'\b(?:convert(?:er|ers|s|ing)?|conversion|units?|ratios?)\b|换算|转换|单位',
 'filter':r'\b(?:filter(?:s|ed|ing)?|search(?:es|ing)?|find|lookup)\b|筛选|过滤|搜索|查找',
 'organize':r'\b(?:organi[sz](?:e|er|ing)|track(?:er|ing)?|tasks?|projects?|boards?|checklists?)\b|项目|任务|看板|管理',
 'preview':r'\b(?:previews?|render(?:s|ing)?|live preview|wysiwyg|format(?:ter|ting)?|markdown)\b|预览|格式化',
 'edit':r'\b(?:edit(?:or|s|ing)?|write|draft|text|content|documents?)\b|编辑|文档|写作',
 'visualize':r'\b(?:visuali[sz](?:e|ation)|draw(?:ing)?|layouts?|charts?|graphs?|diagrams?|plots?)\b|可视化|图表|布局|绘制',
 'import':r'\b(?:imports?|load|files?|paste|tables?|datasets?|records?)\b|导入|载入|文件|表格|数据集|记录',
 'create':r'\b(?:creat(?:e|es|ing|ion)|add(?:ing)?|append|new|insert)\b|创建|新增|新建|添加',
 'sequence':r'\b(?:sequences?|events?|timelines?|schedules?|dates?)\b|顺序|时间线|日程|安排',
 'color':r'\b(?:colou?rs?|palette|contrast|readability|legibility|accessibility)\b|颜色|配色|对比度|可读性',
 'measure':r'\b(?:measure(?:ments?|d)?|quantit(?:y|ies)|amounts?|totals?|metrics?|values?)\b|测量|数量|合计|总计',
 'sort':r'\b(?:sort(?:ing|ed|s)?|order(?:ing)?|reorder(?:ing)?)\b|排序|重排',
 'state':r'\b(?:complet(?:e|ed|ion)|progress|finish(?:ed)?|status|check(?:ed)?|mark)\b|完成|进度|标记',
}
COMPILED={k:re.compile(v,re.I) for k,v in TOPICS.items()}
def concepts(text):
    return [k for k,v in COMPILED.items() if v.search(str(text or '')[:360])]

def from_document(doc):
    refs=[];counts=Counter()
    def include(s,role):
        if not isinstance(s,dict):return
        m=concepts(s.get('excerpt',''));source=s.get('source');line=s.get('line')
        if not m or not isinstance(source,str) or len(source)>130 or any(c in source for c in ('\\','..',':')):return
        key=(source,line,role)
        if any((r['source'],r.get('line'),r['basis'])==key for r in refs):return
        n=4 if role=='documented-use' else 3 if role=='position' else 2
        counts.update({k:n for k in m})
        refs.append(dict(source=source,line=line if isinstance(line,int) else None,basis=role,topics=m))
    for s in (doc.get('documentedUseCases') or [])[:3]:include(s,'documented-use')
    for s in (doc.get('sources') or [])[:6]:
        kind=s.get('kind') if isinstance(s,dict) else None
        if kind in ('document_title','title','meta_description','document_claim'):include(s,'title' if kind in ('document_title','title') else 'position')
    return dict(schema='studio/research-guided-capture/v1',topics={k:min(v,12) for k,v in counts.items()},references=refs,
                mode='documented-topics-rank-existing-native-plans' if refs else 'native-candidate-order-no-document-overlap',
                changesAllowedActions=False,generatesInputs=False,provesAnyOutcome=False)
def rank(plans,intent):
    weights=intent.get('topics',{}) if isinstance(intent,dict) else {}
    ranked=[]
    for i,plan in enumerate(plans):
        hits=set();direct=set()
        for step in plan:
            row=step.get('row',{});seen=set(concepts(row.get('label','')))
            # Explicitly supported synthetic data attachment is an import, not arbitrary disk input.
            if step.get('op') in ('seedfile','paste_sample','choose_sample'):seen.add('import')
            target=seen|set(concepts(row.get('hint','')))
            hits|=target.intersection(weights);direct|=seen.intersection(weights)
        # Stable tie-break: never drop a valid candidate. Parent policy, controls, probes and proof are immutable.
        score=sum(weights[t] for t in hits)+sum(min(4,weights[t]) for t in direct)
        rr=[dict(source=r['source'],line=r.get('line'),basis=r['basis']) for r in intent.get('references',[])
            if hits.intersection(r['topics'])][:2] if hits else []
        note=dict(originalPosition=i+1,topics=sorted(hits),score=score,documentRefs=rr,
                  why='documented product topic overlaps a visible control' if hits else 'ordinary local candidate; no document match')
        ranked.append((i,plan,note))
    ranked.sort(key=lambda x:(-x[2]['score'],x[0]))
    return [(plan,note) for _,plan,note in ranked]
