"""Pinned Tailwind 3 browser CSS; input project data, never project JS/config.

This is a deliberate subset, not a faithful reconstruction of arbitrary projects.
The caller must reject unknown plugins, dynamic class construction and config
semantics it cannot prove, and must validate rendered styling in isolated Edge.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
from tools.source_preview_dependencies import dependency_root
DEPENDENCIES = dependency_root(ROOT)
VENDOR = DEPENDENCIES / "tools" / "vendor_tailwind"
EXE = VENDOR / "tailwindcss-v3.4.19-windows-x64.exe"
VERSION = "3.4.19"
EXE_SHA = "a15158c4c5e0e7a75f7229bfe4986fe7710d2edc468b6f96c8981f78ab211347"
SOURCE = "https://github.com/tailwindlabs/tailwindcss/releases/download/v3.4.19/tailwindcss-windows-x64.exe"
MAX_INPUT = 160 * 1024
MAX_OUTPUT = 2 * 1024**2
MAX_CLASSES = 1400
TOKEN = re.compile(r"[A-Za-z0-9!_-][A-Za-z0-9!_:/.-]{0,119}")
ARBITRARY = re.compile(r"[A-Za-z0-9!_-][A-Za-z0-9!_:-]{0,95}-\[[#%A-Za-z0-9_.,() /-]{1,48}\](?:/[0-9]{1,3})?")
AT = re.compile(r"@([A-Za-z_-][A-Za-z0-9_-]*)")
FUN = re.compile(r"(?<![\w-])([A-Za-z_-][A-Za-z0-9_-]*)\(")
COMMENT = re.compile(r"/\*.*?\*/", re.S)
ESC = re.compile(r"\\(?:([0-9a-fA-F]{1,6})(?:\r\n|[ \n\r\t\f])?|([^\r\n\f]))")
SAFE_AT = set("media supports keyframes -webkit-keyframes container layer starting-style".split())
BUILD_AT = set("tailwind apply screen".split())
SAFE_FUN = set(("active any-link autofill calc clamp closest color color-mix counter counters cubic-bezier "
                "dir drop-shadow env first-child focus focus-visible focus-within from has hsl hsla hwb is lang last-child "
                "linear linear-gradient matrix matrix3d max min not nth-child nth-last-child nth-last-of-type nth-of-type "
                "oklab oklch only-child opacity perspective placeholder radial-gradient repeating-linear-gradient "
                "repeating-radial-gradient rgb rgba rotate rotate3d rotatex rotatey rotatez saturate scale scale3d "
                "scalex scaley scalez selector skew skewx skewy steps translate translate3d translatex translatey "
                "translatez var where abs sin cos tan circle ellipse inset polygon path brightness contrast blur "
                "hue-rotate invert grayscale sepia fit-content minmax repeat round device-cmyk lab lch "
                "conic-gradient repeating-conic-gradient").split())
SAFE_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,35}")
SAFE_COLOR = re.compile(r"(?:#[0-9a-fA-F]{3,8}|transparent|currentColor|[A-Za-z]{3,24}|"
                        r"(?:rgb|rgba|hsl|hsla)\([A-Za-z0-9 %,./+-]{1,65}\)|"
                        r"(?:rgb|hsl)\(var\(--[A-Za-z0-9_-]{1,40}\)(?: / <alpha-value>)?\)|"
                        r"var\(--[A-Za-z0-9_-]{1,40}\))")
SAFE_DIM = re.compile(r"(?:0|[0-9]{1,4}(?:\.[0-9]{1,3})?(?:px|rem|em|%|ch|vh|vw|vmin|vmax)|var\(--[A-Za-z0-9_-]{1,40}\))")
SAFE_SECTIONS = {"colors":SAFE_COLOR,"spacing":SAFE_DIM,"borderRadius":SAFE_DIM,
                 "width":SAFE_DIM,"height":SAFE_DIM,"maxWidth":SAFE_DIM,"minHeight":SAFE_DIM}


class Refuse(ValueError):
    def __init__(self,code):
        self.code=code
        super().__init__(code)


def need(ok,code):
    if not ok:
        raise Refuse(code)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def _text(v,limit):
    if type(v) is str:
        try: v=v.encode("ascii")
        except UnicodeError as exc: raise Refuse("tailwind_ascii_required") from exc
    need(type(v) is bytes and 0<len(v)<=limit and all(x in (9,10,13) or 32<=x<127 for x in v),
         "tailwind_ascii_or_css_budget")
    return v.decode("ascii")


def _inspect(text, *, emitted):
    # Strip well-formed comments before evaluation. Never forward source maps or
    # CSS comments from a foreign repository to the host compiler.
    s=COMMENT.sub("",text)
    need("/*" not in s and "*/" not in s,"tailwind_css_comment")
    if emitted:
        def one(m):
            v=int(m[1],16) if m[1] else ord(m[2])
            need(0<v<127,"tailwind_css_escape")
            return chr(v)
        s=ESC.sub(one,s)
        need("\\" not in s,"tailwind_css_escape")
    else:
        need("\\" not in s,"tailwind_css_escape")
    need(not re.search(r"(?:https?\s*:|\b(?:file|data|blob|javascript)\s*:|//|expression\s*\(|"
                       r"(?:^|[;{])\s*(?:-moz-binding|behavior)\s*:)",s,re.I),
         "tailwind_external_or_active_css")
    # No unknown at-rules/functions accepted; this covers @import, @config,
    # package/plugin directives, src(), url(), image()/image-set() and variants.
    allow=SAFE_AT|(set() if emitted else BUILD_AT)
    need(all(m[1].lower() in allow for m in AT.finditer(s)),"tailwind_unknown_or_external_at_rule")
    need(len(re.findall("@",s))==len(list(AT.finditer(s))),"tailwind_unknown_or_external_at_rule")
    functions=SAFE_FUN|(set() if emitted else {"theme","screen"})
    need(all(m[1].lower() in functions for m in FUN.finditer(s)),"tailwind_unknown_or_external_css_function")
    need(not re.search(r"(?:^|[;{])\s*@\s*(?:charset|namespace|font-face)",s,re.I),
         "tailwind_unknown_or_external_at_rule")
    # CSS keywords cannot be split by comments: submit the exact inspected
    # comment-free input. The compiler itself parses and verifies CSS grammar.
    return s


def _classes(classes):
    need(type(classes) in (list,tuple) and 0<len(classes)<=MAX_CLASSES,"tailwind_class_budget")
    result=set()
    for v in classes:
        need(type(v) is str and len(v)<=120 and (TOKEN.fullmatch(v) or ARBITRARY.fullmatch(v))
             and " " not in v and "//" not in v and re.search(r"(?:https?|data|blob|file|javascript):",v,re.I) is None,
             "tailwind_class_not_literal")
        if "[" in v:
            # Only value forms, not arbitrary variants/properties or injected
            # functions. Pass candidate values through the same output policy.
            _inspect(v[v.index("[")+1:v.index("]")],emitted=False)
        result.add(v)
    return sorted(result)


def _theme(theme):
    if theme is None:return {}
    need(type(theme) is dict and set(theme)<=set(SAFE_SECTIONS),"tailwind_theme_not_literal")
    budget=0
    data={}
    def walk(obj, validator, level):
        nonlocal budget
        need(type(obj) is dict and len(obj)<=100 and level<=2,"tailwind_theme_budget")
        result={}
        for key,val in obj.items():
            budget+=1
            need(type(key) is str and SAFE_KEY.fullmatch(key) and key.lower() not in {"constructor","prototype","__proto__"}
                 and budget<=180, "tailwind_theme_key_not_allowed")
            if isinstance(val,dict):
                need(validator is SAFE_COLOR,"tailwind_theme_not_literal")
                result[key]=walk(val,validator,level+1)
            else:
                need(type(val) is str and len(val)<=95 and validator.fullmatch(val),"tailwind_theme_value_not_allowed")
                result[key]=val
        return result
    for key,val in theme.items():data[key]=walk(val,SAFE_SECTIONS[key],1)
    return data


def _safe_dir(d):
    anchor=DEPENDENCIES if d==VENDOR else ROOT
    return d.is_relative_to(anchor) and d.is_dir() and d.resolve(strict=True)==d and all(
        not p.is_symlink() and not getattr(p,"is_junction",lambda:False)() and
        not getattr(p.lstat(),"st_file_attributes",0)&stat.FILE_ATTRIBUTE_REPARSE_POINT
        for p in (d,*[x for x in d.parents if x.is_relative_to(anchor)]))


def _verified_exe():
    need(os.name=="nt" and _safe_dir(VENDOR) and EXE.is_file() and EXE.resolve(strict=True)==EXE and
         not EXE.is_symlink() and not EXE.lstat().st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT,
         "tailwind_pinned_compiler_unavailable")
    with EXE.open("rb") as f:
        need(os.fstat(f.fileno()).st_size==40_042_568 and
             hashlib.file_digest(f,"sha256").hexdigest()==EXE_SHA,"tailwind_compiler_sha_mismatch")
    return EXE


def _run(exe, scratch, config, data):
    env={k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT","WINDIR")}
    env.update({k:str(scratch) for k in ("TEMP","TMP","TMPDIR","HOME","USERPROFILE")})
    env.update(NODE_ENV="production", BROWSERSLIST_DISABLE_CACHE="1",
               BROWSERSLIST_IGNORE_OLD_DATA="1", NO_COLOR="1", FORCE_COLOR="0", JITI_CACHE="false")
    # No --postcss, --content, --watch, --minify or repository cwd. Project
    # CSS is bounded textual data and has already passed the @config/import gate.
    command=[str(exe),"--input","-","--config",str(config),"--no-autoprefixer"]
    p=subprocess.Popen(command,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                       shell=False,env=env,cwd=scratch,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    output={};flags=[]
    def receive(key,pipe,budget):
        with pipe:
            try:
                out=pipe.read(budget+1)
                if len(out)>budget:
                    flags.append("tailwind_compiler_output_budget")
                    p.kill()
                else:output[key]=out
            except OSError:flags.append("tailwind_compiler_pipe_failed")
    def send():
        try:
            with p.stdin:p.stdin.write(data)
        except OSError:pass
    threads=[threading.Thread(target=receive,args=("out",p.stdout,MAX_OUTPUT),daemon=True),
             threading.Thread(target=receive,args=("err",p.stderr,48*1024),daemon=True),
             threading.Thread(target=send,daemon=True)]
    for t in threads:t.start()
    try:p.wait(timeout=25)
    except subprocess.TimeoutExpired as exc:
        p.kill();p.wait()
        raise Refuse("tailwind_compile_timeout") from exc
    finally:
        for t in threads:t.join(timeout=2)
    need(not flags,flags[0] if flags else "tailwind_compiler_error")
    need(not any(t.is_alive() for t in threads) and p.returncode==0 and output.get("out"),
         "tailwind_compiler_rejected_css")
    need(b"No utility classes were detected" not in output.get("err",b""),"tailwind_no_detected_utility")
    return output["out"]


def _config_bytes(tokens, values, dark_mode):
    need(dark_mode is None or type(dark_mode) is str and dark_mode in ("media","class"),
         "tailwind_dark_mode_not_literal")
    config_data={"content":[{"raw":" ".join(tokens),"extension":"html"}],"safelist":tokens,
                 "theme":{"extend":values},"plugins":[]}
    if dark_mode is not None:config_data["darkMode"]=dark_mode
    return (json.dumps(config_data,sort_keys=True,ensure_ascii=True,
                       separators=(",",":"))+"\n").encode("ascii")


def compile_tailwind(css, classes, *, theme=None, dark_mode=None):
    """Compile admitted v3 CSS and return (bytes, provenance receipt)."""
    text=_text(css,MAX_INPUT)
    data=_inspect(text,emitted=False).encode("ascii")
    directives=re.findall(r"(?i)@tailwind\s+([a-z_-]+)\s*;",data.decode("ascii"))
    need(directives and "utilities" in directives and len(set(directives))==len(directives)
         and set(directives)<={"base","components","utilities"},"tailwind_v3_directives_required")
    tokens=_classes(classes); values=_theme(theme)
    cfg=_config_bytes(tokens,values,dark_mode)
    exe=_verified_exe()
    need(shutil.disk_usage(VENDOR).free>350*1024**2,"tailwind_scratch_budget")
    try:
        scratch=Path(tempfile.mkdtemp(prefix="build-",dir=VENDOR))
        config=scratch/"trusted-config.json"
        try:
            need(_safe_dir(scratch),"tailwind_local_scratch_required")
            with config.open("xb") as f:f.write(cfg)
            result=_run(exe,scratch,config,data)
        finally:
            if _safe_dir(scratch):
                if config.is_file() and config.resolve(strict=True)==config and not config.is_symlink():
                    config.unlink()
                try:scratch.rmdir()
                except OSError:pass # Never recursively delete compiler-created material.
    except OSError as exc:
        raise Refuse("tailwind_compiler_or_scratch_failed") from exc
    _inspect(_text(result,MAX_OUTPUT),emitted=True)
    need(not re.search(rb"@\s*(?:tailwind|apply|screen|config|import)\b",result,re.I),
         "tailwind_unresolved_compiler_directive")
    return result,{
         "mode":"tailwind-v3-pinned-literal-compiler","version":VERSION,"compilerSha256":EXE_SHA,
         "compilerSource":SOURCE,"inputSha256":sha(text.encode("ascii")),"outputSha256":sha(result),
         "compiledInputSha256":sha(data),"configSha256":sha(cfg),"darkMode":dark_mode,
         "classCount":len(tokens),"classSetSha256":sha(
             json.dumps(tokens,separators=(",",":")).encode("ascii")),
         "themeSha256":sha(json.dumps(values,sort_keys=True,separators=(",",":")).encode("ascii")),
         "projectConfigExecuted":False,"projectScriptsExecuted":False,"projectPluginsLoaded":False,
         "defaultBundledAutoprefixerUsed":False,"commercialVisualsVerified":False,
    }
