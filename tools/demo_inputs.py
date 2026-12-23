"""Finite public demo data, never host paths, network URLs or real user data."""
from __future__ import annotations
import hashlib,json,re
# These are the only bytes the static sandbox can receive through a file control.
_ROWS=(("Category","Units","Region"),("Amber","12","North"),("Birch","7","South"),("Cedar","24","North"),("Dove","15","West"))
_SOURCES={
 'sample:csv':('studio-example.csv','text/csv',('\n'.join(','.join(r) for r in _ROWS)+'\n').encode()),
 'sample:tsv':('studio-example.tsv','text/tab-separated-values',('\n'.join('\t'.join(r) for r in _ROWS)+'\n').encode()),
 'sample:json':('studio-example.json','application/json',json.dumps([dict(zip(_ROWS[0],r)) for r in _ROWS[1:]],separators=(',',':')).encode()),
}
def files_for(c):
    if c.get('tag')!='input' or c.get('type')!='file' or c.get('form'):return []
    accepts={p.strip().lower() for p in c.get('accept','').split(',') if p.strip()}
    labels=' '.join(str(c.get(n,'')) for n in ('label','hint'))
    if re.search(r'upload|sync|publish|post|avatar|photo|image|medical|patient|invoice|credential|backup|上传|同步|发布|凭证|备份',labels,re.I):return []
    out=[]
    for key,(_,mime,_) in _SOURCES.items():
        ext='.'+key.split(':')[1]
        if ext in accepts or mime in accepts:out.append(key)
    return out[:1]
def media(key):
    if key not in _SOURCES:raise ValueError('Only labelled built-in synthetic sample bytes may be passed to this offline page')
    name,mime,payload=_SOURCES[key]
    return {'name':name,'mimeType':mime,'buffer':payload}
def identity(key):
    data=media(key);return {'source':'studio-generated-synthetic-input','filename':data['name'],'bytes':len(data['buffer']),'sha256':hashlib.sha256(data['buffer']).hexdigest()}
_HEX=re.compile(r'#[0-9a-fA-F]{3}(?:[0-9a-fA-F]{3})?$')
def numeric_choices(c):
    current=str(c.get('value','')).strip()
    try:lo,hi=float(c.get('min') or -10**6),float(c.get('max') or 10**6)
    except (TypeError,ValueError):return []
    try:v0=float(current)
    except (TypeError,ValueError):v0=None
    return [v for v in ('42','8','2','1','0','-1') if lo<=int(v)<=hi and v0!=int(v)]

def numeric_hint(c):
    actual=str(c.get('value','')).strip();label=str(c.get('label','')).strip()
    hint=str(c.get('placeholder','')).strip()
    return (c.get('type')=='number' or c.get('inputmode') in ('decimal','numeric') or
        bool(re.fullmatch(r'-?\d{1,8}(?:\.\d{1,6})?',actual)) or
        bool(re.fullmatch(r'(?:e\.?g\.?\s*)?[-+]?\d+(?:[.,]\d+)?',hint,re.I)) or
        bool(re.search(r'\\d|\[0-9\]',str(c.get('pattern',''))[:90])) or
        bool(re.fullmatch(r'(?:input|output|source|target|amount|quantity|value|number|total|rate|duration|length|mass|weight|volume)(?:\s+(?:amount|value|quantity|total|number|input|output))?',label,re.I)))

def fill_options(c):
    typ=c.get('type','');value=str(c.get('value','')).strip()
    if typ=='color' or (typ in ('text','textarea') and _HEX.fullmatch(value)):
        return [v for v in ('#285a70','#e7c86e') if value.casefold()!=v]
    if typ in ('text','number') and numeric_hint(c):return numeric_choices(c)
    if typ not in ('text','search','textarea'):return []
    if c.get('searchSeed') and re.fullmatch(r'[A-Za-z][A-Za-z0-9-]{2,21}|[\u3400-\u9fff]{2,8}',c['searchSeed']) and c['searchSeed']!=value:
        return [c['searchSeed'],'Sample 42']
    label=str(c.get('label',''))
    # Prefer a plausible synthetic object in clearly-labelled local creation fields; never read user files.
    if re.search(r'\b(?:add|new|create)\b|新增|创建|添加|新建',label,re.I):
        for pat,opts in ((r'\b(?:projects?|boards?)\b|项目|看板',('Launch checklist','Autumn release')), (r'\b(?:tasks?|items?|entries)\b|条目|任务',('Draft the release notes','Review color swatches')), (r'\b(?:notes?|documents?)\b|笔记|文档',('Ideas for the launch','Sketch the storyboard'))):
            if re.search(pat,label,re.I): return [v for v in opts if v!=value]
    return [v for v in ('Sample 42','Sample 8') if v!=value]
def choose_search_seeds(controls,surfaces):
    # Candidate strings are already visible in this browser's *public snapshot*.
    # Copy only a short plain token from a real multi-row list; never a user file.
    words=[]
    for s in surfaces:
        if s.get('kind')!='list' or not 2<=len(s.get('rows',[]))<=100:continue
        for row in s['rows'][:12]:
            for word in re.findall(r'[A-Za-z][A-Za-z0-9-]{2,21}|[\u3400-\u9fff]{2,8}',str(row.get('text',''))[:145]):
                if word.casefold() not in {'item','items','edit','open','done','delete','pending','active','completed','sample','data'}:
                    words.append(word);break
    for c in controls:
        if words and re.search(r'\b(search|filter|find)\b|查找|筛选|搜索',str(c.get('label','')),re.I):
            c['searchSeed']=words[0]
    return controls
