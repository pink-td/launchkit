"""Use line-addressed E2E test intent only to rank already-safe browser plans.

This owns a read-only view of test source, separate from all served assets.
There is no command execution, import, test invocation, selector replay,
input extraction, assertion trust, or proof. Scores are advisory tie-breaks.
"""
import hashlib
import re
import stat
from collections import Counter

LIMIT=64*1024
SOURCE=re.compile(r'\A(?:[A-Za-z0-9_.@-]+/){1,10}(?:[A-Za-z0-9_.-]+[.-](?:spec|test)|test[-_.][A-Za-z0-9_.-]+)\.[cm]?[jt]sx?\Z',re.I)
SCOPE=re.compile(r'(?:^|/)(?:e2e|playwright|cypress|browser|integration|tests?|__tests__)(?:/|$)',re.I)
DENY_PATH=re.compile(r'(?:^|/)(?:fixture[s]?|config|data|vendor|node_modules|secrets?|credentials?|snapshots?|reports?|support|generated|coverage|[.][^/]+)(?:/|$)|password|secret|cookie|auth|security|upload|intrusion',re.I)
DENY_LABEL=re.compile(r'password|user ?name|sign.?in|login|token|secret|authorize|account|delete|payment|submit|install|credential|upload|private|登录|用户|密码|删除|上传|付款',re.I)
NAME=re.compile(r'[\w][\w .:/&+()²°–-]{0,63}\Z',re.UNICODE)
TOKENS=re.compile(r"""(?P<space>\s+)|(?P<line>//[^\n]*)|(?P<comment>/\*[\s\S]*?(?:\*/|\Z))|(?P<string>'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*")|(?P<template>\x60(?:\\.|[^\x60\\])*\x60)|(?P<ident>[$A-Za-z_][$\w]*)|(?P<symbol>.)""",re.UNICODE)
ROLE_OPS={'button':{'click'},'textbox':{'fill'},'searchbox':{'fill'},'spinbutton':{'fill'},'checkbox':{'toggle'},'switch':{'toggle'}}
ACTION={'fill':'fill','click':'click','check':'toggle','uncheck':'toggle'}

def normalize(v):
    return ' '.join(str(v or '').casefold().split())

def key(v):
    return hashlib.sha256(normalize(v).encode('utf8')).hexdigest()

def tokens(s):
    out=[];line=1
    for m in TOKENS.finditer(s):
        k=m.lastgroup;value=m.group(0)
        if k in ('ident','symbol','string','template'):
            if len(out)>=12000:return []
            out.append((k,value,line))
        line+=value.count('\n')
    return out

def literal(t):
    if t[0]!='string':return ''
    p=t[1][1:-1]
    if '\\' in p or not NAME.fullmatch(p) or DENY_LABEL.search(p):return ''
    return p

def recognize(src):
    t=tokens(src); vals=[x[1] for x in t];out=[];scope=[];depth=0;prior=[]
    for i,val in enumerate(vals):
        if val=='{':
            depth+=1
            if vals[max(0,i-2):i]==['=','>'] or vals[max(0,i-1):i]==['>']:
                look=0
                nest=0
                for q in range(i-1,max(-1,i-50),-1):
                    if vals[q] in (')','}',']'):nest+=1
                    elif vals[q] in ('(','{','['):
                        if nest:nest-=1
                        elif vals[q]=='(' and q>0 and vals[q-1] in ('it','test'):
                            look=q;break
                        else:break
                    elif not nest and vals[q]==';':break
                if look:scope.append((depth,t[look][2]));prior=[]
        elif val=='}':
            if scope and scope[-1][0]==depth:
                if len(prior)>1:
                    for j in range(min(len(prior)-1,8)):
                        if len(out)<20:out.append(prior[j:j+min(3,len(prior)-j)])
                scope.pop();prior=[]
            depth-=1
        if not scope or i==0 or vals[i-1]!='.' or val not in ('getByRole','getByLabel') or vals[i+1:i+2]!=['('] or i+5>=len(vals):
            continue
        if val=='getByRole' and i+12<len(t):
            role=literal(t[i+2])
            if (role not in ROLE_OPS or vals[i+3:i+7]!=[',','{','name',':'] or vals[i+8:i+11]!=['}',')','.'] or vals[i+12]!='('):
                continue
            name=literal(t[i+7]);op=ACTION.get(vals[i+11])
            if op not in ROLE_OPS[role]:continue
        elif val=='getByLabel':
            if vals[i+3:i+5]!=[')', '.'] or vals[i+6:i+7]!=['(']:continue
            name=literal(t[i+2]);op=ACTION.get(vals[i+5]);role=None
            if op is None:continue
        else:continue
        if not name:continue
        step=dict(key=key(name),op=op,role=role,line=t[i][2])
        if len(prior)<12 and (not prior or (prior[-1]['key'],prior[-1]['op'])!=(step['key'],step['op'])):prior.append(step)
    return out

def scan(snapshot):
    options=[]
    for z in snapshot.z.infolist():
        path=z.filename.partition('/')[2]
        if (not SOURCE.fullmatch(path) or not SCOPE.search(path) or DENY_PATH.search(path) or z.flag_bits&1 or z.is_dir()
                or not 0<z.file_size<=LIMIT or z.file_size>120*max(1,z.compress_size) or stat.S_IFMT(z.external_attr>>16) not in (0,stat.S_IFREG)):
            continue
        options.append((not bool(re.search(r'/(?:e2e|playwright|cypress)/',('/'+path).lower())),len(path),path,z))
    options.sort(key=lambda a:a[:3])
    out=[];rows=[];bytes_read=0
    for _,__,name,inf in options[:12]:
        if bytes_read+inf.file_size>4*LIMIT:continue
        try:
            with snapshot.z.open(inf) as fd: raw=fd.read(LIMIT+1)
            if len(raw)!=inf.file_size:continue
            bytes_read+=len(raw)
            parsed=recognize(raw.decode('utf-8-sig'))
        except (ValueError,OSError,RuntimeError,UnicodeError):continue
        if not parsed:continue
        fp=hashlib.sha256(raw).hexdigest()
        for seq in parsed[:8]:
            if len(out)>=30:break
            out.append({'source':name,'sha256':fp,'steps':seq})
        rows.append({'source':name,'sha256':fp,'sequenceCount':min(8,len(parsed))})
    return {'stats':{'schema':'studio/static-e2e-hints/v1','matchedSources':rows,'sourcesReadBytes':bytes_read,
                     'sequenceCount':len(out),'executesTests':False,'providesSelectors':False,'changesAllowedActions':False,'provesAnyOutcome':False},
            'hints':out}

def observed_role(row):
    role=row.get('role') or '';tag=row.get('tag');typ=row.get('type')
    if role:return role
    if tag=='button' or tag=='input' and typ=='button':return 'button'
    if tag=='textarea' or tag=='input' and typ=='text':return 'textbox'
    if tag=='input':
        return {'number':'spinbutton','search':'searchbox','checkbox':'checkbox'}.get(typ)
    return None

def matched_plan(plan,research,visible):
    if len(plan)<2 or len(plan)>3:return None
    duplicates=Counter((key(row.get('label')),observed_role(row)) for row in visible if row.get('label'))
    for r in research.get('hints',[]):
        hints=r['steps']
        if len(hints)!=len(plan):continue
        for p,h in zip(plan,hints):
            row=p.get('row',{});label=key(row.get('label'));role=observed_role(row)
            if p.get('op')!=h['op'] or label!=h['key'] or h['role'] and role!=h['role']:break
            if (duplicates[label,role] if h['role'] else sum(v for (lab,_),v in duplicates.items() if lab==label))!=1:break
        else:return {'source':r['source'],'sha256':r['sha256'],'lines':[h['line'] for h in hints],
                     'mode':'rank-previously-validated-plan-only'}
    return None
