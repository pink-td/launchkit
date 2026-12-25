"""Bounded required ESM closure from effective browser assets; never fetches."""
from collections import deque
from hashlib import sha256
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import threading
from queue import Queue, Empty
from time import monotonic
from urllib.parse import quote

from tools.archive_route import route_path
from tools.pinned_node_runtime import PinnedNodeError

ROOT=Path(__file__).resolve().parents[1]
_LEGACY_NODE=Path('D:/nodejs/node.exe')
TOOL=ROOT/'tools'/'module_preflight_ast.cjs'
TOOL_SHA='96edbba9b1f7eda18ced6a416d850b533507c485ab3ab064e003c1033f75adcb'
MAX_HTML=1024*1024
MAX_SOURCE=1024*1024
MAX_GRAPH=5*1024*1024
MAX_MODULE=96
MAX_EDGES=420
TIMEOUT=8
PATH_SEG=re.compile(r'[A-Za-z0-9_.@-]{1,100}')
BARE=re.compile(r'(?:@[A-Za-z0-9_.-]+/)?[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_.-]+){0,12}')
SCHEME=re.compile(r'[A-Za-z][A-Za-z0-9+.-]*:')
UNCERTAINTY=frozenset(('attributes','syntax','typescript','edges','nodes'))


class _Problem(Exception):
    pass


class _HTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.entries=[]; self.mapping=None; self.current=None; self.flags=set();self.inert=[]
    def handle_starttag(self,tag,attributes):
        if tag in ('template','noscript'):
            self.inert.append(tag);return
        if self.inert:return
        if tag=='base':self.flags.add('html_base')
        if tag!='script':return
        pairs=dict(attributes)
        op=(pairs.get('type') or '').strip().lower()
        if op not in ('module','importmap'):return
        if len(pairs)!=len(attributes):
            self.flags.add('ambiguous_html_attributes');return
        if len(self.entries)>=48:
            self.flags.add('html_module_budget');return
        self.current=(op,'src' in pairs,pairs.get('src'),[])
    def handle_data(self,data):
        if self.current is not None:self.current[-1].append(data)
    def handle_startendtag(self,tag,attributes):
        if tag in ('script','template','noscript'):
            if not self.inert:self.flags.add('unsupported_html_self_closing')
            return
        self.handle_starttag(tag,attributes)
    def handle_endtag(self,tag):
        if self.inert:
            if self.inert[-1]==tag:self.inert.pop()
            return
        if tag!='script' or self.current is None:return
        op,is_source,uri,data=self.current
        self.current=None
        text=''.join(data)
        if op=='importmap':
            if self.mapping is not None or self.entries or is_source:
                self.flags.add('unsupported_import_map')
            if self.mapping is None:self.mapping=text
        elif is_source:
            if not isinstance(uri,str) or not uri.strip():self.flags.add('invalid_module_script_source')
            else:self.entries.append((uri,None))
        else:
            self.entries.append((None,text))


def _unique(pairs):
    found={}
    for k,v in pairs:
        if k in found:raise ValueError()
        found[k]=v
    return found


def _resolve(uri,base,html=False):
    if not isinstance(uri,str) or len(uri)>320 or not uri:return 'ambiguous',None
    uri=uri.strip(' \t\n\r\f')
    if uri.startswith(('//','#')) or SCHEME.match(uri):return 'absolute',None
    if not uri or any(ord(c)<=32 or ord(c)>=127 for c in uri) or '%' in uri or '\\' in uri or '?' in uri or '#' in uri:
        return 'ambiguous',None
    if not html and not uri.startswith(('./','../','/')):
        if not BARE.fullmatch(uri) or any(x in ('.','..') for x in uri.split('/')):return 'ambiguous',None
        return 'bare',uri
    if uri.endswith('/') or '//' in uri:return 'ambiguous',None
    out=[] if uri.startswith('/') else list(base)
    for x in uri.lstrip('/').split('/'):
        if x=='.':continue
        if x=='..':
            if not out:return 'escape',None
            out.pop();continue
        if not PATH_SEG.fullmatch(x) or x.endswith('.'):return 'ambiguous',None
        out.append(x)
    if not out:return 'ambiguous',None
    return 'local','/'.join(out)


def _map(text,doc_base):
    if len(text)>65000:raise ValueError()
    q=json.loads(text,object_pairs_hook=_unique)
    if not isinstance(q,dict) or set(q)!={'imports'} or not isinstance(q['imports'],dict) or len(q['imports'])>96:raise ValueError()
    final={}
    for key,target in q['imports'].items():
        kind,bare=_resolve(key,[])
        target_kind,res=_resolve(target,doc_base)
        if kind!='bare' or target_kind!='local':raise ValueError()
        final[bare]=res
    return final


def _same_path(p):
    try:return p.resolve(strict=True)==p and not any(q.is_symlink() for q in (p,*p.parents))
    except OSError:return False


def _pinned_parser_node():
    from tools.pinned_node_runtime import select
    if not _same_path(ROOT) or not _same_path(TOOL):return None
    try:
        if TOOL.stat().st_size!=4479 or sha256(TOOL.read_bytes()).hexdigest()!=TOOL_SHA:return None
    except OSError:return None
    return select(ROOT,legacy=_LEGACY_NODE)


class _Ast:
    def __init__(self):
        node=_pinned_parser_node()
        if node is None:raise _Problem()
        temp=ROOT/'workbench'/'tmp'
        if not _same_path(temp) or not temp.is_dir():raise _Problem()
        env={k:v for k,v in os.environ.items() if k.upper() in ('WINDIR','SYSTEMROOT','SYSTEMDRIVE')}
        env.update({k:str(temp) for k in ('TEMP','TMP','TMPDIR')})
        self.p=subprocess.Popen([str(node),str(TOOL)],cwd=ROOT,env=env,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        self.pending=Queue(maxsize=1); self.done=Queue(maxsize=1)
        self.worker=threading.Thread(target=self._run,daemon=True)
        self.worker.start()
    def _run(self):
        while True:
            payload=self.pending.get()
            if payload is None:
                try:self.p.stdin.close()
                except OSError:pass
                return
            try:
                self.p.stdin.write(struct.pack('>I',len(payload))+payload);self.p.stdin.flush()
                h=self.p.stdout.read(4)
                if len(h)!=4:raise _Problem()
                n,=struct.unpack('>I',h)
                if not 1<=n<=220000:raise _Problem()
                body=self.p.stdout.read(n)
                if len(body)!=n:raise _Problem()
                self.done.put(json.loads(body),block=False)
            except (OSError,ValueError,_Problem):
                self.done.put(None,block=False);return
    def analyze(self,text,deadline):
        remaining=deadline-monotonic()
        if remaining<=0:raise _Problem()
        request=json.dumps({'source':text},ensure_ascii=True,separators=(',',':')).encode('ascii')
        if len(request)>6*1024*1024:raise _Problem()
        self.pending.put(request,block=False)
        try: answer=self.done.get(timeout=remaining)
        except Empty:raise _Problem() from None
        if (not isinstance(answer,dict) or set(answer)!={'links','uncertain','dynamic','meta'} or
            not isinstance(answer['links'],list) or len(answer['links'])>96 or any(not isinstance(x,str) or len(x)>320 for x in answer['links']) or
            answer['uncertain'] not in ({None}|UNCERTAINTY) or
            any(type(answer[z]) is not int or not 0<=answer[z]<=150000 for z in ('dynamic','meta'))):raise _Problem()
        return answer
    def close(self):
        try:self.pending.put(None,block=False)
        except Exception:pass
        try:
            self.p.wait(timeout=.3)
        except subprocess.TimeoutExpired:
            self.p.kill()
            try:self.p.wait(timeout=1)
            except subprocess.TimeoutExpired:pass
        self.worker.join(timeout=.4)
        if not self.worker.is_alive():
            self.p.stdin.close()
            self.p.stdout.close()


def _document_base(entry):
    # Omitted entry is the old stand-alone root replay helper. For the
    # real sandbox, require an exact canonical archive document path.
    if entry is None:return []
    if not isinstance(entry,str) or not 0<len(entry)<=239:return None
    try:canonical=route_path("/"+quote(entry))
    except UnicodeError:return None
    return entry.split("/")[:-1] if canonical==entry else None


def preflight(html_bytes,read_asset,*,entry=None,cloudflare_scripts=None):
    """Inspect effective bytes. read_asset(rel) must use the existing archive policy."""
    counts={'documentModuleScripts':0,'parsedModuleSources':0,'resolvedStaticEdges':0,
            'lazyImportsNotFollowed':0,'importMetaObserved':0,'localImportMappings':0}
    flags=set()
    def result(reason=None):
        return {'reason':reason,'receipt':{'scope':'effective-browser-required-static-modules/v1',
                'status':'blocked' if reason else 'uncertain' if flags else 'verified',
                'uncertainty':sorted(flags),**counts}}
    if not isinstance(html_bytes,bytes) or len(html_bytes)>MAX_HTML or not callable(read_asset):
        flags.add('document_budget_or_input');return result()
    doc_base=_document_base(entry)
    if doc_base is None:return result('invalid_static_module_archive_entry')
    # Existing browser policy blocks authored <base>. Never resolve using
    # it; _HTML still leaves an explicit html_base uncertainty marker.
    h=_HTML()
    try:
        h.feed(html_bytes.decode('utf-8-sig'));h.close()
    except (ValueError,RecursionError):
        flags.add('document_parse');return result()
    flags.update(h.flags)
    if h.current is not None:flags.add('incomplete_script')
    if cloudflare_scripts is not None:
        from tools import cloudflare_optional_beacon as optional
        # Recheck the original bytes and all available executable members.
        # Remove the one disabled declaration from the *required module
        # graph*, never from the served document or the offline route.
        proof=optional.qualify(entry,html_bytes,cloudflare_scripts,read_asset)
        if proof is not None and h.entries.count((optional.URL,None))==1:
            h.entries.remove((optional.URL,None))
            counts["originalAnalyticsModuleNotFetched"]=1
    counts['documentModuleScripts']=len(h.entries)
    aliases={}
    if h.mapping is not None and 'unsupported_import_map' not in flags:
        try:aliases=_map(h.mapping,doc_base)
        except (ValueError,RecursionError):flags.add('unsupported_import_map')
    counts['localImportMappings']=len(aliases)
    queue=deque(); seen=set()
    def enqueue(kind,ref):
        if kind=='absolute':return 'required_static_module_url_not_pinned_to_asset'
        if kind=='escape':return 'required_static_module_escapes_entry_asset_root'
        if kind=='ambiguous':
            flags.add('unsupported_local_module_reference');return None
        if kind=='bare':
            if ref not in aliases:
                if 'unsupported_import_map' in flags:
                    flags.add('unresolved_unsupported_bare_mapping');return None
                return 'required_static_module_bare_specifier_unmapped'
            ref=aliases[ref]
        if ref not in seen:
            if len(seen)>=MAX_MODULE:flags.add('static_module_budget')
            else:
                queue.append((ref,None));seen.add(ref)
        return None
    for uri,inline in h.entries:
        if inline is not None:
            if inline.strip():queue.append((None,inline))
        else:
            issue=enqueue(*_resolve(uri,doc_base,html=True))
            if issue:return result(issue)
    ast=None;total=edges=0;deadline=monotonic()+TIMEOUT
    try:
        while queue:
            if monotonic()>deadline or counts['parsedModuleSources']>=MAX_MODULE:
                flags.add('static_module_budget');break
            ref,text=queue.popleft()
            if ref is not None:
                try:data=read_asset(ref)
                except (OSError,ValueError,LookupError,TypeError):
                    flags.add('archive_asset_read_unavailable');continue
                if data is None:return result('required_static_module_missing_from_entry_assets')
                if not isinstance(data,bytes) or len(data)>MAX_SOURCE:
                    flags.add('module_source_budget_or_type');continue
                total+=len(data)
                if total>MAX_GRAPH:flags.add('static_module_byte_budget');break
                try:text=data.decode('utf-8-sig')
                except UnicodeError:flags.add('module_source_encoding');continue
            else:
                total+=len(text.encode('utf-8'))
                if total>MAX_GRAPH:flags.add('static_module_byte_budget');break
            if not text.strip():
                counts['parsedModuleSources']+=1;continue
            try:
                if ast is None:ast=_Ast()
                q=ast.analyze(text,deadline)
            except PinnedNodeError:
                return result('pinned_static_parser_runtime_invalid')
            except (OSError,ValueError,TypeError,_Problem):
                flags.add('trusted_static_parser_unavailable');break
            counts['parsedModuleSources']+=1
            counts['lazyImportsNotFollowed']+=q['dynamic']
            counts['importMetaObserved']+=q['meta']
            if q['uncertain']:flags.add('module_'+q['uncertain'])
            base=ref.split('/')[:-1] if ref else doc_base
            for link in q['links']:
                edges+=1
                if edges>MAX_EDGES:
                    flags.add('static_module_edge_budget');return result()
                kind,next_path=_resolve(link,base)
                reason=enqueue(kind,next_path)
                if reason:return result(reason)
                if kind in ('local','bare'):counts['resolvedStaticEdges']+=1
        return result()
    finally:
        if ast is not None:ast.close()
