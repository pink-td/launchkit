"""Exact example pairs with source location, without importing repository code."""
import re
from backend.understanding.repository import SECRET
def examples(facts,runtime=None):
    out={}
    def add(src,a,b,origin):
        a=a.strip().rstrip(';')
        b=b.strip()
        if origin!='runtime' and len(b)>1 and b[0]==b[-1] and b[0] in ("'",'"'):b=b[1:-1]
        if not a or not b or a==b or SECRET.search(a+' '+b):return
        if len(a)>73 or len(b)>108 or any(len(l)>58 for l in (a+'\n'+b).splitlines()):return
        if re.search(r'(?:^|\s)(?:install|npm i |pip |curl |sudo |https?://)',a,re.I):return
        if any(row['input']==a and row['output']==b for row in out.values()):return
        out['X'+str(len(out)+1)]=dict(source=src,input=a,output=b,origin=origin)
    if runtime:add('runtime',runtime['command'],runtime['output'],'runtime')
    lines={(v['file'],v['line']):(k,v['text'].strip()) for k,v in facts.items() if v.get('kind')=='doc' and v.get('line')}
    for (fn,line),(src,s) in lines.items():
        if len(out)>=20:break
        row=lines.get((fn,line-1))
        m=re.search(r'\x60([^\x60]+)\x60\s*(?:→|=>|->|⟶)\s*\x60([^\x60]+)\x60',s)
        if m:add(src,*m.groups(),'inline')
        m=re.match(r'^(?://|#)\s*(?:=>|→|->)\s*(.+)',s)
        if m and row and re.search(r'[\)\]\};]$',row[1]):add(row[0],row[1],m[1],'snippet')
        m=re.match(r'^(.+\))\s*;?\s*(?://|#)\s*(?:=>|→|->)\s*(.+)',s)
        if m:add(src,*m.groups(),'snippet')
        if row and row[1].startswith('>>> ') and not s.startswith(('>>>','...','Traceback','~~~',chr(96))):add(row[0],row[1][4:],s,'doctest')
    return out
