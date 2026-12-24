"""Select one explicitly documented, anonymous CSV from a verified snapshot."""
import csv
import hashlib
import io
import json
from pathlib import PurePosixPath
import re
import stat
from zipfile import ZipInfo

from tools.native_table_sort_rules import order, DIRECTIONS

KEY='sample:committed-sort-csv'
_HEADERS=set('item title product task category status type group priority team region color size label price cost score rating quantity count stock units value points weight length'.split())
_LITERALS=set('amber birch cedar dune violet indigo maple willow oak pine spruce aspen alpha beta gamma delta echo foxtrot red blue green orange yellow purple circle square triangle dove notebook pencil eraser ruler marker binder desk chair lamp shelf keyboard mouse monitor speaker bottle mug plate spoon apple banana pear lemon cherry peach plum grape bread milk rice tea coffee north south east west ready hold done open closed pending active inactive small medium large high low'.split())
_NAME=re.compile(r'(?:sample|demo|example|item|widget|product|task|team|type|group) (?:[a-z]|[1-9][0-9]?)\Z',re.I)
_NUM=re.compile(r'-?(?:0|[1-9][0-9]{0,3})(?:\.[0-9]{1,3})?\Z')
_PATH=re.compile(r'[A-Za-z0-9_-][A-Za-z0-9_.-]{0,79}(?:/[A-Za-z0-9_-][A-Za-z0-9_.-]{0,79}){0,7}\Z')
_LINK=re.compile(r'(?<!!)\[([A-Za-z0-9 ,._-]{1,65})\]\(([^()\s]{1,160})\)')
_LABEL=re.compile(r'(?:(?:download |try |use )?(?:sample|demo|example)(?: [a-z]+){0,4} csv(?: file)?|csv (?:sample|demo|example))\Z',re.I)
_CSV_LIMIT=8192
_DOC_LIMIT=65536


def _path(p):
    return type(p) is str and len(p)<=160 and bool(_PATH.fullmatch(p))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _member_name(snapshot,meta,p):
    name=meta.filename
    if getattr(meta,'orig_filename',name)!=name:return False
    repo=getattr(snapshot,'repo',None)
    if repo is None:
        return name==p and not hasattr(snapshot,'z')
    if type(repo) is not str or not re.fullmatch(r'[A-Za-z0-9_.-]{1,100}/[A-Za-z0-9_.-]{1,100}',repo):
        return False
    root,separator,relative=name.partition('/')
    basename=repo.split('/',1)[1]
    return bool(separator and relative==p and re.fullmatch(re.escape(basename)+r'-[0-9a-f]{40}',root))


def _bytes(snapshot,members,p,limit):
    meta=members.get(p)
    if (not isinstance(meta,ZipInfo) or not _member_name(snapshot,meta,p) or meta.is_dir() or
            (meta.create_system==3 and stat.S_IFMT(meta.external_attr>>16) not in (0,stat.S_IFREG)) or
            (meta.external_attr&0x400) or not 0<meta.file_size<=limit):
        raise ValueError('inadmissible archive member')
    data=snapshot.peek(p,meta.file_size+1)
    if type(data) is not bytes or len(data)!=meta.file_size or b'\0' in data:
        raise ValueError('bad scoped source byte count')
    return data


def _links(doc):
    fence=None
    comment=False
    for line in doc.splitlines():
        if '<!--' in line or comment:
            comment='-->' not in line
            continue
        m=re.match(r'^[ ]{0,3}(' + r'\x60{3,}|~{3,})',line)
        if m:
            token=m[1]
            if fence is None:fence=token
            elif token[0]==fence[0] and len(token)>=len(fence):fence=None
            continue
        if fence or line.startswith(('    ','\t','>')) or '\x60' in line or '<' in line or '>' in line:
            continue
        for match in _LINK.finditer(line):
            if _LABEL.fullmatch(match[1].strip()):yield match[2]
    if fence or comment:
        raise ValueError('ambiguous README markup')


def _table(raw):
    text=raw.decode('utf-8-sig')
    if '\r' in text.replace('\r\n','') or len(text.splitlines())>25:return None
    parsed=list(csv.reader(io.StringIO(text,newline=''),strict=True))
    if not 4<=len(parsed)<=19:return None
    headers,*rows=parsed
    if not 2<=len(headers)<=6 or any(h.lower() not in _HEADERS for h in headers):return None
    if len({x.lower() for x in headers})!=len(headers):return None
    if any(len(row)!=len(headers) or any(
            v.lower() not in _LITERALS and not _NAME.fullmatch(v) and not _NUM.fullmatch(v) for v in row) for row in rows):
        return None
    before=tuple(map(tuple,rows))
    if len({tuple(x.lower() for x in row) for row in rows})!=len(rows):return None
    for col in range(len(headers)):
        if all(_NUM.fullmatch(row[col]) for row in rows):
            variants=[order(rows,col=col,direction=d) for d in DIRECTIONS]
            if all(v is not None and v!=before for v in variants):return headers,rows
    return None


def select(snapshot):
    """Return typed internal bytes and claims only, or None when ambiguous."""
    try:
        members=snapshot.files
        if type(members) is not dict or not 1<=len(members)<=5000:return None
        paths={p for p in members if _path(p) and p.lower().endswith('.csv')}
        if not paths:return None
        parents={directory for p in paths for directory in PurePosixPath(p).parents}
        docs=[p for p in members if _path(p) and PurePosixPath(p).name.lower() in ('readme.md','readme.markdown')
              and PurePosixPath(p).parent in parents]
        if not 1<=len(docs)<=4:return None
        refs=[]
        for doc in docs:
            raw=_bytes(snapshot,members,doc,_DOC_LIMIT)
            for target in _links(raw.decode('utf-8-sig')):
                rel=target[2:] if target.startswith('./') else target
                if not _path(rel) or not rel.lower().endswith('.csv'):return None
                resolved=(PurePosixPath(doc).parent/rel).as_posix()
                if resolved not in paths:return None
                refs.append((doc,_sha(raw),resolved))
        if len(refs)!=1:return None
        doc,doc_sha,sample=refs[0]
        raw=_bytes(snapshot,members,sample,_CSV_LIMIT)
        checked=_table(raw)
        if not checked:return None
        headers,rows=checked
        digest=_sha(raw)
        bound=_sha(json.dumps([KEY,sample,doc,doc_sha,digest,headers,rows],ensure_ascii=True,
                              separators=(',',':')).encode('ascii'))
        return dict(archivePath=sample,documentPath=doc,key=KEY,sha256=digest,bindingSha256=bound,
                    headers=headers,rows=rows,buffer=raw,name=PurePosixPath(sample).name,mimeType='text/csv')
    except (AttributeError,KeyError,ValueError,OSError,TypeError,csv.Error):
        return None

BUILTIN_KEY='sample:studio-sort-csv'
AUTHOR_CLASS='committed-anonymous-example'
BUILTIN_CLASS='studio-generated-anonymous-example'
PROBES=(KEY,BUILTIN_KEY)


def builtin():
    """Return only the product's existing immutable anonymous CSV."""
    from tools import demo_inputs
    packet=demo_inputs.media('sample:csv')
    b=packet.get('buffer')
    if type(b) is not bytes or packet.get('name')!='studio-example.csv' or not (1<=len(b)<=2048):
        return None
    evidence=_table(b)
    if evidence is None:return None
    headers,rows=evidence
    if (tuple(headers),*(tuple(row) for row in rows))!=demo_inputs._ROWS:return None
    sha=_sha(b)
    return dict(archivePath=None,documentPath=None,sourceClass=BUILTIN_CLASS,key=BUILTIN_KEY,sha256=sha,
                bindingSha256=_sha(json.dumps([BUILTIN_KEY,sha,headers,rows],
                                      ensure_ascii=True,separators=(',',':')).encode('ascii')),
                headers=headers,rows=rows,buffer=b,name=packet['name'],mimeType='text/csv')


_LOCAL_TABLE_PURPOSE=r"""()=>{
  const topScope=window===window.top&&location.origin==='https://preview.invalid'&&innerWidth===1600&&innerHeight===1000;
  if(!topScope)return false;
  const safe=[
    ...document.querySelectorAll('h1,h2,header p,main > p,[role=main] > p')
  ].slice(0,24).map(e=>{
    const r=e.getBoundingClientRect(),s=getComputedStyle(e);
    if(e.closest('form,nav,dialog,[inert],[hidden],[aria-hidden=true]')||r.width<12||r.height<8||
        r.left<0||r.top<0||r.right>innerWidth+.2||r.bottom>innerHeight+.2||
        s.display==='none'||s.visibility!=='visible'||Number(s.opacity)<.9)return '';
    return String(e.innerText||'').trim().slice(0,200);
  });
  const title=String(document.title||'').slice(0,150);
  const facts=[title,...safe].join(' ').slice(0,2500);
  if(/\b(?:healthcare|hospital|banking|payroll|patient|contact list|employee|account|credential|password|authentication|email address|sign in|login|private key)\b/i.test(facts))return false;
  const declared=/\bcsv\b|comma[- ]separated/i.test(title+' '+safe.join(' '))&&
        /\b(?:sort(?:ing)?|spreadsheet|table|view(?:er|ing)?|column|filter)\b/i.test(facts);
  return declared&&!!document.querySelector('input[type=file][accept*=".csv" i],input[type=file][accept*="text/csv" i]');
}"""


def for_page(page,snapshot):
    # Author-provided bytes still have priority where their privacy and exact
    # README/ZIP linkage qualify. Never fall back to reading the author's
    # unqualified data. The builtin is already used by the generic sample UI.
    chosen=select(snapshot)
    if chosen is not None:return dict(chosen,sourceClass=AUTHOR_CLASS)
    try:
        return builtin() if page.evaluate(_LOCAL_TABLE_PURPOSE) is True else None
    except (ValueError,AttributeError,TypeError,RuntimeError):
        return None
