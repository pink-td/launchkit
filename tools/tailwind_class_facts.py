"""Enumerate finite local class tokens without executing application source.

Complete only for the supported syntax, not CSS config/build qualification.
"""
from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import stat
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'tools'/'tailwind_class_ast.cjs'
SCRIPT_SHA='c5c7a57118c52dff836bf3ca96d2c8acefcc69572a776b0d9e541af7fe468fd9'
TEMP=ROOT/'workbench'/'tmp'
MAX_INPUT=1024*1024
MAX_UNRESOLVED=64
MAX_CLASSES=4096
NODE_REASON=re.compile(r'class_[a-z_]{1,60}')
PATH=re.compile(r'[A-Za-z0-9_./@+-]{1,180}')
TOKEN=re.compile(r'[A-Za-z0-9_\-:!./%\[\]#&,+=~>*$]+')
SCRIPT_TYPES={'.tsx','.jsx','.ts','.js','.mjs'}

def _owned(file):
    return (file.resolve(strict=True)==file and file.is_relative_to(ROOT)
            and all(not x.is_symlink() and not getattr(x,'is_junction',lambda:False)()
                    and not (getattr(x.lstat(),'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0))
                    for x in (file,*[p for p in file.parents if p.is_relative_to(ROOT)])))

class _Markup(HTMLParser):
    def __init__(self, add, issue):
        super().__init__(convert_charrefs=True)
        self.add,self.issue=add,issue

    def handle_starttag(self, tag, attrs):
        line=self.getpos()[0]
        found=False
        for key,value in attrs:
            if key in ('class','classname'):
                if found or value is None:self.issue(line,'class_html_attribute_ambiguous')
                else:self.add(line,value)
                found=True
            elif key in (':class','v-bind:class','[class]','[ngclass]','x-bind:class','ng-class'):
                self.issue(line,'class_html_binding_unverified')
        if tag=='script' and not any(k=='src' for k,_ in attrs):
            kind=next((v or '' for k,v in attrs if k=='type'),'')
            if kind.lower() not in ('application/json','application/ld+json','importmap'):
                self.issue(line,'class_html_inline_script_unverified')


def extract(entry_html: bytes, files: dict[str,bytes]) -> dict:
    """Return bounded tokens and issue records; callers must reject unresolved."""
    tokens=set()
    issues=[]
    source_count=0
    def issue(path,line,reason):
        row=dict(path=path,line=line,reason=reason)
        if row not in issues and len(issues)<MAX_UNRESOLVED:issues.append(row)
    def add(path,line,val):
        if not isinstance(val,str) or len(val)>4096:
            issue(path,line,'class_token_budget')
            return
        # The alphabet excludes whitespace inside a candidate, escapings,
        # quotes, code, and CSS functions. No URL-bearing utility may be fed on.
        for token in re.split(r'[\t\n\r\f ]+',val.strip(' \t\r\n\f')):
            if not token:continue
            if (len(token)>160 or not TOKEN.fullmatch(token) or token.count('[')!=token.count(']')
                or re.search(r'(?:^|[^a-z])(?:https?:|data:|file:|url(?=[-:]))',token,re.I) or '//' in token):
                issue(path,line,'class_token_not_admitted')
                continue
            if len(tokens)>=MAX_CLASSES and token not in tokens:
                issue(path,line,'class_token_budget')
                continue
            tokens.add(token)
    def markup(name, raw):
        parser=_Markup(lambda n,v:add(name,n,v),lambda n,r:issue(name,n,r))
        try:parser.feed(raw.decode('utf-8-sig'));parser.close()
        except (ValueError,UnicodeError):issue(name,1,'class_html_decode_failed')

    if not isinstance(entry_html,bytes) or len(entry_html)>262144:
        issue('<entry>',1,'class_source_budget')
    else:
        markup('<entry>',entry_html)
    work=[]
    total=len(entry_html) if isinstance(entry_html,bytes) else 0
    if not isinstance(files,dict) or len(files)>120:
        issue('<batch>',1,'class_source_budget')
        files={}
    for name,data in files.items():
        if (not isinstance(name,str) or not PATH.fullmatch(name) or name.startswith('/') or
            any(x in ('','.','..') for x in name.split('/'))):
            issue('<batch>',1,'class_source_path_not_admitted')
            continue
        ext=PurePosixPath(name).suffix.lower()
        if ext not in SCRIPT_TYPES|{'.html','.htm'}:continue
        if not isinstance(data,bytes) or len(data)>262144 or total+len(data)>MAX_INPUT:
            issue(name,1,'class_source_budget')
            continue
        total+=len(data)
        source_count+=1
        if ext in ('.html','.htm'):
            markup(name,data)
            continue
        try:source=data.decode('utf-8-sig')
        except UnicodeError:issue(name,1,'class_source_decode_failed');continue
        work.append((name,dict(ext=ext,text=source)))
    if work:
        try:
            from tools.offline_react import _ast_tool
            pinned=_ast_tool()
            if not (pinned and _owned(SCRIPT) and _owned(TEMP) and TEMP.is_dir() and
                   hashlib.sha256(SCRIPT.read_bytes()).hexdigest()==SCRIPT_SHA):
                raise ValueError('class_facts_parser_unavailable')
            data=json.dumps([row for _,row in work],ensure_ascii=False).encode('utf8')
            if len(data)>1536*1024:raise ValueError('class_facts_wire_budget')
            env={k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT','SYSTEMDRIVE')}
            env.update({k:str(TEMP) for k in ('TEMP','TMP','TMPDIR')})
            p=subprocess.run([str(pinned[0]),str(SCRIPT)],cwd=ROOT,env=env,input=data,capture_output=True,
                             shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),timeout=8)
            if p.returncode:
                reason=p.stderr.decode('ascii','replace').strip()
                raise ValueError(reason if NODE_REASON.fullmatch(reason) else 'class_facts_parser_failed')
            if p.stderr or len(p.stdout)>512*1024:raise ValueError('class_facts_output_budget')
            rows=json.loads(p.stdout)
            if not isinstance(rows,list) or len(rows)!=len(work):raise ValueError('class_facts_parser_failed')
            if any(not isinstance(r,dict) or not isinstance(r.get('values'),list)
                   or not isinstance(r.get('unresolved'),list) for r in rows):
                raise ValueError('class_facts_parser_failed')
            for (path,_),result in zip(work,rows):
                for r in result['unresolved']+result['values']:
                    if not isinstance(r,dict) or type(r.get('line')) is not int or not 1<=r['line']<=262145:
                        raise ValueError('class_facts_parser_failed')
                    if 'value' in r:add(path,r['line'],r['value'])
                    elif isinstance(r.get('reason'),str) and NODE_REASON.fullmatch(r['reason']):
                        issue(path,r['line'],r['reason'])
                    else:raise ValueError('class_facts_parser_failed')
        except (OSError,ValueError,subprocess.TimeoutExpired) as e:
            code=str(e)
            issue('<batch>',1,code if NODE_REASON.fullmatch(code) else 'class_facts_parser_unavailable')
    return dict(classes=sorted(tokens),unresolved=issues,sourceCount=source_count,
                mode='static-finite-class-facts-v1',projectCodeExecuted=False)
