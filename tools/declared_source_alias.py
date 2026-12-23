"""Read only an explicitly declared, small project-local Vite/TS paths profile."""
from dataclasses import dataclass
import json
import re

_CAP=64*1024
_IDENT=r'[A-Za-z_$][A-Za-z0-9_$]{0,63}'
_PART=r'[A-Za-z0-9_][A-Za-z0-9_-]{0,63}'
_NAME=re.compile(r'(?:@'+_PART+r'/)?'+_PART+r'(?:/'+_PART+r'){0,12}')
_TARGET=re.compile(r'\./src(?:/'+_PART+r'){1,12}')
_JSONC=re.compile(r'"(?:[^"\\\x00-\x1f]|\\.)*"|//[^\r\n]*|/\*[\s\S]*?\*/|\s+|true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?|[{},:\[\]]')
_VITE_TOKEN=re.compile(r'\s+|//[^\r\n]*|/\*[\s\S]*?\*/|["\'][A-Za-z0-9@/_-]+["\']|'+_IDENT+r'|=>|[{},:;()\[\]]')
_PLUGINS=frozenset(('vite-tsconfig-paths','@vitejs/plugin-react','@vitejs/plugin-react-swc'))


def _decode(raw):
    if not isinstance(raw,bytes) or not 0<len(raw)<=_CAP:raise ValueError()
    return raw.decode('utf-8-sig')


def _object(items):
    result={}
    for k,v in items:
        if k in result:raise ValueError()
        result[k]=v
    return result


def _jsonc(text):
    tokens=[]
    p=0
    while p<len(text):
        m=_JSONC.match(text,p)
        if m is None:raise ValueError()
        t=m[0]; p=m.end()
        if t.isspace() or t.startswith(('//','/*')):continue
        if t in ('}',']') and tokens and tokens[-1]==',':
            if len(tokens)<2 or tokens[-2] in ('{','[',',',':'):raise ValueError()
            tokens.pop()
        tokens.append(t)
    # A separator prevents a comment turning e.g. 1/**/2 into 12.
    return json.loads(' '.join(tokens),object_pairs_hook=_object,
                      parse_constant=lambda _:_invalid())


def _invalid():
    raise ValueError()


def _vite(text):
    pos=0; tokens=[]
    while pos<len(text):
        m=_VITE_TOKEN.match(text,pos)
        if m is None:raise ValueError()
        token=m[0]; pos=m.end()
        if token.isspace() or token.startswith(('//','/*')):continue
        if token[0] in ('"',"'") and token[0]!=token[-1]:raise ValueError()
        tokens.append(token)
        if len(tokens)>160:raise ValueError()
    pos=0
    def take(expected=None):
        nonlocal pos
        if pos>=len(tokens):raise ValueError()
        v=tokens[pos]; pos+=1
        if expected is not None and v!=expected:raise ValueError()
        return v
    def eat(word):
        if pos<len(tokens) and tokens[pos]==word:
            take(word); return True
        return False
    imports={}; config=None
    while eat('import'):
        named=eat('{')
        binding=take()
        if not re.fullmatch(_IDENT,binding) or binding in imports or binding==config:raise ValueError()
        if named:
            if binding!='defineConfig':raise ValueError()
            take('}')
        take('from'); spec=take()
        if spec[0] not in ('"',"'"):raise ValueError()
        spec=spec[1:-1]
        if named:
            if config is not None or spec!='vite':raise ValueError()
            config=binding
        else:
            if spec not in _PLUGINS or spec in imports.values():raise ValueError()
            imports[binding]=spec
        eat(';')
    if config is None:raise ValueError()
    for tok in ('export','default',config,'('):
        take(tok)
    arrow=eat('(')
    if arrow:
        take(')'); take('=>'); take('(')
    for tok in ('{','plugins',':','['):
        take(tok)
    calls=[]; jsx_import_source=None
    while not eat(']'):
        binding=take()
        if binding not in imports or binding in calls:raise ValueError()
        calls.append(binding)
        take('(')
        if eat('{'):
            if imports[binding] not in ('@vitejs/plugin-react','@vitejs/plugin-react-swc') or jsx_import_source is not None:raise ValueError()
            take('jsxImportSource'); take(':')
            quoted=take()
            if quoted[0] not in ('"',"'") or quoted[1:-1]!='@emotion/react':raise ValueError()
            jsx_import_source=quoted[1:-1]
            eat(','); take('}')
        take(')')
        if not eat(','):
            take(']');break
    eat(',')
    take('}')
    if arrow:take(')')
    take(')'); eat(';')
    if pos!=len(tokens) or set(calls)!=set(imports) or 'vite-tsconfig-paths' not in imports.values():raise ValueError()
    if sum(p!='vite-tsconfig-paths' for p in imports.values())>1:raise ValueError()
    return jsx_import_source


@dataclass(frozen=True)
class SourceAliases:
    exact: tuple
    prefixes: tuple
    jsx_import_source: str | None = None

    def mapped(self,specifier):
        if not isinstance(specifier,str) or len(specifier)>240 or not _NAME.fullmatch(specifier):return None
        for k,v in self.exact:
            if k==specifier:return v
        for prefix,dest in self.prefixes:
            if specifier.startswith(prefix) and len(specifier)>len(prefix):
                target=dest+specifier[len(prefix):]
                return target if _TARGET.fullmatch(target) else None
        return None


def parse_source_alias(tsconfig_bytes,vite_bytes):
    try:
        jsx_import_source=_vite(_decode(vite_bytes))
        config=_jsonc(_decode(tsconfig_bytes))
        if not isinstance(config,dict) or {'extends','references'}&config.keys():return None
        opts=config.get('compilerOptions')
        if not isinstance(opts,dict) or opts.get('baseUrl','.')!='.':return None
        paths=opts.get('paths')
        if not isinstance(paths,dict) or not 0<len(paths)<=32:return None
        exact=[]; prefixes=[]
        for key,values in paths.items():
            if not isinstance(values,list) or len(values)!=1 or not isinstance(values[0],str):return None
            target=values[0]
            if key=='*' or key.endswith('/*'):
                if key!='*' and not _NAME.fullmatch(key[:-2]):return None
                if not target.endswith('/*') or (target[:-2]!='./src' and not _TARGET.fullmatch(target[:-2])):return None
                prefixes.append((key[:-1],target[:-1]))
            else:
                if not _NAME.fullmatch(key) or not _TARGET.fullmatch(target):return None
                exact.append((key,target))
        return SourceAliases(tuple(sorted(exact)),tuple(sorted(prefixes,key=lambda x:(-len(x[0]),x[0]))),jsx_import_source)
    except (ValueError,RecursionError):
        return None
