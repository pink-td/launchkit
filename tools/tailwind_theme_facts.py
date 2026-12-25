"""Read literal Tailwind configuration facts. Never import or run the config."""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess

ROOT=Path(__file__).resolve().parents[1]
SCRIPT=ROOT/'tools'/'tailwind_theme_ast.cjs'
TEMP=ROOT/'workbench'/'tmp'
SCRIPT_SHA='f22a20c89bd642c30cb9d595df90ee1f523ea03e3d650aba7cda53e76646e2b2'
REASON=re.compile(r'theme_[a-z_]{1,60}')
KEY=re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_.-]{0,47}')
GLOB=re.compile(r'\./[A-Za-z0-9_./*{},+@-]{1,155}')
TOKEN=re.compile(r'[A-Za-z0-9_\-:!./%\[\]#&,+=~>*$]{1,160}')
HEX=re.compile(r'#(?:[a-fA-F0-9]{3}|[a-fA-F0-9]{4}|[a-fA-F0-9]{6}|[a-fA-F0-9]{8})')
VAR=re.compile(r'(?:var\(--[a-zA-Z0-9_-]{1,42}\)|(?:hsl|rgb)\(var\(--[a-zA-Z0-9_-]{1,42}\)(?: / <alpha-value>)?\))')
UNIT=re.compile(r'(?:0|[0-9]{1,4}(?:\.[0-9]{1,4})?(?:px|rem|em|ch|vh|vw|vmin|vmax|%))')
COLORS={'black','white','transparent','currentColor','inherit','gray','grey','red','green','blue',
        'orange','yellow','purple','pink','cyan','teal','navy','silver','maroon','lime','aqua','fuchsia'}

def _owned(file):
    return (file.resolve(strict=True)==file and file.is_relative_to(ROOT)
            and all(not x.is_symlink() and not getattr(x,'is_junction',lambda:False)()
                    and not (getattr(x.lstat(),'st_file_attributes',0) & getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0))
                    for x in (file,*[p for p in file.parents if p.is_relative_to(ROOT)])))

def _require(test, reason):
    if not test:raise ValueError(reason)

def _safe_colors(obj,depth=0):
    _require(type(obj) is dict and len(obj)<=80 and depth<=1,'theme_colors_shape_not_supported')
    for key,value in obj.items():
        _require(KEY.fullmatch(key),'theme_color_key_not_supported')
        if type(value) is dict:_safe_colors(value,depth+1)
        else:
            _require(type(value) is str and (value in COLORS or HEX.fullmatch(value) or VAR.fullmatch(value)),
                     'theme_color_value_not_supported')
    return obj

def _safe_units(obj):
    _require(type(obj) is dict and len(obj)<=80,'theme_units_shape_not_supported')
    for key,value in obj.items():
        _require(re.fullmatch(r'[a-zA-Z0-9_.-]{1,48}',key) and type(value) is str and (UNIT.fullmatch(value) or re.fullmatch(r'var\(--[a-zA-Z0-9_-]{1,42}\)',value)),
                 'theme_units_value_not_supported')
    return obj

def _interpret(doc):
    _require(type(doc) is dict and set(doc)<={'content','darkMode','safelist','plugins','theme'},'theme_unknown_config_rule')
    content=doc.get('content',[])
    _require(type(content) is list and len(content)<=60 and all(
        type(x) is str and GLOB.fullmatch(x) and all(y and y not in ('.','..') for y in x[2:].split('/'))
        and x.count('{')==x.count('}')<=1 for x in content),'theme_content_glob_not_supported')
    _require(doc.get('plugins',[])==[],'theme_plugins_not_supported')
    dark=doc.get('darkMode')
    if dark==['class']:dark='class'
    _require(dark is None or dark in ('media','class'),'theme_dark_mode_not_supported')
    safelist=doc.get('safelist',[])
    _require(type(safelist) is list and len(safelist)<=220 and all(
        type(x) is str and TOKEN.fullmatch(x) and x.count('[')==x.count(']') and '//' not in x and
        not re.search(r'(?:^|[^a-z])(?:https?:|data:|file:|url(?=[-:]))',x,re.I) for x in safelist
    ),'theme_safelist_not_supported')
    base=doc.get('theme',{})
    _require(type(base) is dict and set(base)<={'extend'},'theme_only_extend_supported')
    theme=base.get('extend',{})
    _require(type(theme) is dict and set(theme)<={'colors','spacing','borderRadius'},'theme_extension_not_supported')
    for section,obj in theme.items():
        if section=='colors':_safe_colors(obj)
        else:_safe_units(obj)
    return dict(theme=theme,darkMode=dark,safelist=sorted(set(safelist)),contentPatternCount=len(content),
                configCodeExecuted=False,unresolved=[])

def extract_theme(raw:bytes) -> dict:
    """Return only trusted values; no config path/glob is sent downstream."""
    try:
        _require(type(raw) is bytes and 0<len(raw)<48*1024,'theme_literal_budget')
        raw=raw.decode('utf-8-sig').encode('utf8')
        from tools.offline_react import _ast_tool
        pinned=_ast_tool()
        _require(pinned and _owned(SCRIPT) and _owned(TEMP) and TEMP.is_dir()
                 and hashlib.sha256(SCRIPT.read_bytes()).hexdigest()==SCRIPT_SHA,'theme_ast_unavailable')
        env={k:v for k,v in os.environ.items() if k.upper() in ('SYSTEMROOT','WINDIR','SYSTEMDRIVE')}
        env.update({k:str(TEMP) for k in ('TEMP','TMP','TMPDIR')})
        p=subprocess.run([str(pinned[0]),str(SCRIPT)],cwd=ROOT,env=env,input=raw,capture_output=True,
            timeout=6,shell=False,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if p.returncode:raise ValueError(p.stderr.decode('ascii','replace').strip())
        _require(not p.stderr and len(p.stdout)<64*1024,'theme_ast_unavailable')
        return _interpret(json.loads(p.stdout))
    except (ValueError,OSError,subprocess.TimeoutExpired) as exc:
        code=str(exc)
        return dict(theme={},darkMode=None,safelist=[],contentPatternCount=0,configCodeExecuted=False,
                    unresolved=[code if REASON.fullmatch(code) else 'theme_ast_unavailable'])
