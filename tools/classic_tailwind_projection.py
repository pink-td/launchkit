"""Bounded reconstruction of classic browser Tailwind declarations using a local compiler.

The original declaration was unversioned; this is a versioned offline substitute,
not byte equivalence with a remote script or proof of rendered visual fidelity.
"""
from __future__ import annotations

from hashlib import sha256
from html.parser import HTMLParser
from pathlib import PurePosixPath
import re

from tools import offline_tailwind, tailwind_class_facts, tailwind_theme_facts

CDN='https://cdn.tailwindcss.com'
DIRECTIVES=b'@tailwind base;\n@tailwind components;\n@tailwind utilities;\n'
_PATH=re.compile(r'[A-Za-z0-9_@.+-]+(?:/[A-Za-z0-9_@.+-]+){0,16}\Z')
_CDN_OPEN=re.compile(r"""<script\s+src\s*=\s*(["'])https://cdn\.tailwindcss\.com\1\s*>""",re.I)
_SCRIPT_CLOSE=re.compile(r'</script\s*>',re.I)
_CONFIG=re.compile(r'\s*tailwind\.config\s*=\s*(\{[\s\S]*\})\s*;\s*\Z')
_INERT={'application/json','application/ld+json'}
_CLASSIC={'','text/javascript','application/javascript'}
_TOKEN_REASON=re.compile(r'(?:theme|class|tailwind)_[a-z_]{1,65}\Z')
_MAX_HTML=262144
_MAX_LOCAL=12
_MAX_TOTAL=1024*1024


class ProjectionRefused(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def _require(ok,code):
    if not ok:raise ProjectionRefused(code)


def _digest(data):
    return sha256(data).hexdigest()


def _safe_path(name):
    return (isinstance(name,str) and 0<len(name)<=160 and _PATH.fullmatch(name)
            and all(x not in ('.','..') and not x.startswith('.') and not x.endswith('.')
                    for x in name.split('/')))


def _attrs(attrs):
    out=dict(attrs)
    _require(len(attrs)==len(out),'tailwind_duplicate_tag_attribute')
    return out


def _reason(result,fallback):
    if not isinstance(result,dict):raise ProjectionRefused(fallback)
    errors=result.get('unresolved')
    if not isinstance(errors,list):raise ProjectionRefused(fallback)
    if errors:
        first=errors[0].get('reason') if isinstance(errors[0],dict) else errors[0]
        raise ProjectionRefused(first if isinstance(first,str) and _TOKEN_REASON.fullmatch(first) else fallback)


class _Scanner(HTMLParser):
    def __init__(self,source):
        super().__init__(convert_charrefs=False)
        self.source=source
        self.lines=[0]+[match.end() for match in re.finditer('\n',source)]
        self.pending=None
        self.scripts=[]
        self.head=False
        self.had_head=False
        self.inert=[]

    def source_offset(self):
        n,c=self.getpos()
        return self.lines[n-1]+c

    def handle_starttag(self,tag,attrs):
        values=_attrs(attrs)
        _require(not any(k.startswith('on') for k in values),'tailwind_inline_event_handler_unverified')
        _require(tag not in ('base','iframe','object','embed'),'tailwind_altered_or_embedded_document')
        _require(not(tag=='meta' and str(values.get('http-equiv','')).strip().lower()=='refresh'),
                 'tailwind_altered_or_embedded_document')
        if tag=='style':
            _require((values.get('type') or '').strip().lower() in ('','text/css'),
                     'tailwind_custom_browser_style_not_admitted')
        if tag in ('template','noscript'):
            self.inert.append(tag)
        if tag=='head':
            _require(not self.had_head and not self.inert,'tailwind_ambiguous_document_head')
            self.head=True
            self.had_head=True
        if tag=='script':
            _require(not self.pending and not self.inert and len(self.scripts)<24,
                     'tailwind_classic_script_structure_unverified')
            start=self.source_offset()
            raw=self.get_starttag_text()
            self.pending=(start,start+len(raw),raw,values,self.head)

    def handle_startendtag(self,tag,attrs):
        _require(tag not in ('script','head','template','noscript'),'tailwind_classic_script_structure_unverified')
        self.handle_starttag(tag,attrs)

    def handle_endtag(self,tag):
        if tag=='head':
            _require(self.head,'tailwind_ambiguous_document_head')
            self.head=False
        if tag in ('template','noscript'):
            _require(self.inert and self.inert[-1]==tag,'tailwind_classic_script_structure_unverified')
            self.inert.pop()
        if tag=='script':
            _require(self.pending is not None,'tailwind_classic_script_structure_unverified')
            start,body,raw,attrs,head=self.pending
            end=self.source_offset()
            close=_SCRIPT_CLOSE.match(self.source,end)
            _require(close and end>=body,'tailwind_classic_script_structure_unverified')
            self.scripts.append((start,close.end(),raw,attrs,head,self.source[body:end]))
            self.pending=None


def project(entry,html,read_local):
    """Return {'html','css','cssName','cssPath','receipt'}; no network fetches.

    The caller owns archive confinement, collision checks and preview transport.
    read_local receives only canonical relative POSIX paths for admitted JS tags.
    """
    _require(_safe_path(entry) and PurePosixPath(entry).suffix.lower() in ('.html','.htm')
             and callable(read_local),'tailwind_invalid_projection_entry')
    _require(type(html) is bytes and 0<len(html)<=_MAX_HTML and b'\0' not in html,'tailwind_invalid_projection_html')
    try:
        source=html.decode('utf-8')
        sc=_Scanner(source)
        sc.feed(source)
        sc.close()
    except ProjectionRefused:
        raise
    except (UnicodeError,ValueError,IndexError,AssertionError) as exc:
        raise ProjectionRefused('tailwind_invalid_projection_html') from exc
    _require(not sc.pending and not sc.inert and not sc.head,'tailwind_classic_script_structure_unverified')
    cdn=None;config=None;paths=[];last_exec=None
    parent=PurePosixPath(entry).parent
    for start,end,raw,attrs,head,body in sc.scripts:
        kind=(attrs.get('type') or '').strip().lower()
        if 'src' in attrs:
            src=attrs['src']
            if src==CDN:
                _require(cdn is None and last_exec is None and head and set(attrs)=={'src'}
                         and _CDN_OPEN.fullmatch(raw) and not body.strip(),
                         'tailwind_classic_cdn_tag_not_exact')
                cdn=(start,end)
                last_exec='cdn'
                continue
            _require(isinstance(src,str) and cdn is not None and not body.strip() and kind in _CLASSIC
                     and set(attrs)<={'src','type','defer'} and attrs.get('defer') in (None,'','defer'),
                     'tailwind_classic_script_not_local')
            rel=src[2:] if src.startswith('./') else src
            _require(_safe_path(rel) and PurePosixPath(rel).suffix.lower()=='.js',
                     'tailwind_classic_script_not_local')
            path=(parent/rel).as_posix()
            _require(_safe_path(path) and path not in paths and len(paths)<_MAX_LOCAL,
                     'tailwind_classic_script_inventory_ambiguous')
            paths.append(path)
            last_exec='local'
            continue
        if kind in _INERT:
            _require(set(attrs)<={'type','id'},'tailwind_inert_script_not_admitted')
            continue
        m=_CONFIG.fullmatch(body)
        _require(m and cdn is not None and config is None and head and last_exec=='cdn'
                 and kind in _CLASSIC and set(attrs)<={'type'} and len(body.encode('utf-8'))<45*1024,
                 'tailwind_executable_inline_script_unverified')
        config=(start,end,m.group(1))
        last_exec='config'
    _require(cdn is not None,'tailwind_classic_cdn_tag_missing')

    theme={};dark=None;safelist=[]
    if config:
        result=tailwind_theme_facts.extract_theme(('module.exports = '+config[2]+';\n').encode('utf-8'))
        _reason(result,'tailwind_theme_facts_unavailable')
        _require(result.get('configCodeExecuted') is False and isinstance(result.get('theme'),dict)
                 and isinstance(result.get('safelist'),list) and result.get('darkMode') in (None,'media','class'),
                 'tailwind_theme_facts_unavailable')
        theme,dark,safelist=result['theme'],result['darkMode'],result['safelist']

    def render(link):
        edits=[(cdn[0],cdn[1],link)]
        if config:edits.append((config[0],config[1],''))
        patched=source
        for x,y,v in sorted(edits,reverse=True):
            patched=patched[:x]+v+patched[y:]
        return patched.encode('utf-8')

    admitted=render('')
    local={};total=len(admitted)
    for path in paths:
        try:
            data=read_local(path)
        except (OSError,KeyError,ValueError,TypeError) as exc:
            raise ProjectionRefused('tailwind_classic_source_unavailable') from exc
        _require(type(data) is bytes and 0<len(data)<=_MAX_HTML and total+len(data)<=_MAX_TOTAL,
                 'tailwind_classic_source_budget')
        local[path]=data
        total+=len(data)
    facts=tailwind_class_facts.extract(admitted,local)
    _reason(facts,'tailwind_class_facts_unavailable')
    tokens=facts.get('classes')
    _require(facts.get('projectCodeExecuted') is False and isinstance(tokens,list)
             and all(isinstance(v,str) for v in tokens+safelist) and 0<len(tokens+safelist)<=4200,
             'tailwind_class_facts_unavailable')
    try:
        css,compiler=offline_tailwind.compile_tailwind(DIRECTIVES,sorted(set(tokens+safelist)),
                                                       theme=theme,dark_mode=dark)
    except offline_tailwind.Refuse as exc:
        code=getattr(exc,'code','')
        raise ProjectionRefused(code if _TOKEN_REASON.fullmatch(code) else 'tailwind_local_compiler_unavailable') from exc
    _require(type(css) is bytes and len(css)>0 and isinstance(compiler,dict) and
             compiler.get('version')==offline_tailwind.VERSION and compiler.get('outputSha256')==_digest(css) and
             all(compiler.get(k) is False for k in ('projectConfigExecuted','projectScriptsExecuted','projectPluginsLoaded')),
             'tailwind_local_compiler_receipt_invalid')
    digest=_digest(css)
    css_name='__studio_tailwind_classic_'+digest[:20]+'.css'
    css_path=(parent/css_name).as_posix()
    _require(_safe_path(css_path),'tailwind_generated_path_unadmitted')
    changed=render('<link rel="stylesheet" href="./'+css_name+'">')
    receipt=dict(mode='classic-tailwind-offline-reconstruction-v1',entry=entry,cssPath=css_path,
                 compilerVersion=compiler['version'],compilerSha256=compiler.get('compilerSha256'),
                 originalHtmlSha256=_digest(html),reconstructedHtmlSha256=_digest(changed),cssSha256=digest,
                 sources=[dict(path=k,sha256=_digest(v)) for k,v in local.items()],
                 literalConfigReconstructed=config is not None,originalTransportVersion='unversioned',
                 originalTransportFetched=False,appCodeExecuted=False,projectConfigExecuted=False,
                 projectPluginsLoaded=False,pixelEquivalenceVerified=False,commercialVisualsVerified=False)
    return dict(html=changed,css=css,cssName=css_name,cssPath=css_path,receipt=receipt)
