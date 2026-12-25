"""Opt-in candidate: one explicitly pinned Vue 2.6.14 in-DOM app, compiled offline.

The original app is never evaluated by the eligibility check or compiler. Package
downloads/cache and serving the resulting trusted in-memory projection are caller
responsibilities; this module performs no network or filesystem writes.
"""
from __future__ import annotations

import base64
from collections import Counter
from dataclasses import dataclass
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import subprocess
import tarfile


VERSION="2.6.14"
DECLARED="https://cdn.jsdelivr.net/npm/vue@2.6.14/dist/vue.min.js"
ORIGIN="https://preview.invalid"
RUNTIME_ROUTE="__launchkit_vue2/vue-2.6.14.min.js"
RESERVED_DIRS=frozenset(("__launchkit_vue2","__launchkit_vue2_compile"))
PENDING="vue_isolated_compile_pending"
RELEASE_COMMIT="612fb89547711cacb030a3893a0065b785802860"
RELEASE_LOCK_SHA256="b20a1b49d4e6419011dfb2afce962196cad90ce57e975932e7b5bba63b459b05"
PROFILE="vue-2.6.14-official-production-compile-v1"
# vue/compiler tar data comes from npm exact-version metadata; he/de-indent
# versions and release artifacts also come from the fixed Vue release yarn.lock.
PACKAGES={
    "vue":(VERSION,"package/dist/vue.min.js",848560,
           "330a8750c598b5a16dd20b5813ff95601e59635053071eb34c7b78f00c82526e",
           "x2284lgYvjOMj3Za7kqzRcUSxBboHqtgRE2zlos1qWaOye5yUmHn42LB1250NJBLRwEcdrB0JRwyPTEPhfQjiQ==",
           "9174c425c445377df4562ad9165ea08fdf9433a808296d7de5f619791df10e17"),
    "vue-template-compiler":(VERSION,"package/build.js",120669,
           "113d6feb3aca001da81115d0162740f0295b4bc45887a76ca479c76db104e1be",
           "ODQS1SyMbjKoO1JBJZojSw6FE4qnh9rIpUZn2EUT86FKizx9uH5z6uXiIrm4/Nb/gwxTi/o17ZDEGWAXHvtC7g==",
           "c3513f4d8564444f8b4b5ce4039ccf08c3026bae302fa1a7441b61020e4c4f5e"),
    "he":("1.2.0","package/he.js",40278,
           "777a7c030c1b6c0bbe8638136dcc5cedbb36b1082f821b06648de5d7d11c1b68",
           "F/1DnUGPopORZi0ni+CvrCgHQ5FyEAHRLSApuYWMmrbSwoN2Mn/7k+Gl38gJnR7yyDZk6WLXwiGod1JOWNDKGw==",
           "76c554d5bbfd032fe620595076a50abea5124b9cbd4e9ffe6ac94a4f855aeceb"),
    "de-indent":("1.0.2","package/index.js",1065,
           "d347c00d8980c918099dae8def07ebc9f4659149570b1653c5e1af0b266cd57d",
           "e/1zu3xH5MQryN2zdVaF0OrdNLUbvWxzMbi+iNA6Bky7l1RoP8a2fIbRocyHclXt/arDrrR6lL3TqFD9pMQTsg==",
           "6cfabc60c7a069b9ca720c15be6a33a05c7913655c837102e9f10c10c81880db"),
}
HEX=re.compile(r"[0-9a-f]{64}\Z")
ID=re.compile(r"[A-Za-z][A-Za-z0-9_-]{0,47}\Z")
NAME=r"[A-Za-z_][A-Za-z0-9_]{0,47}"
NAME_RE=re.compile(NAME)
PATH_RE=re.compile(rf"{NAME}(?:\.{NAME}){{0,3}}")
LOOP=re.compile(rf"(?:({NAME})|\(\s*({NAME})\s*,\s*({NAME})\s*\))\s+in\s+({NAME})")
CLICK=re.compile(rf"({NAME})(?:\(\s*({NAME})?\s*\))?")
NO_NAMES=frozenset(("__proto__","prototype","constructor","eval","Function","window","document","fetch","globalThis",
                    "arguments","global","location","parent","opener","top","postMessage","WebSocket","XMLHttpRequest"))
TAGS=frozenset("div section main article p span i em strong h1 h2 h3 h4 h5 h6 textarea label input button ul ol li br".split())
VOID=frozenset("area base br col embed hr img input link meta param source track wbr".split())
ATTRS=frozenset("id class title type value for role placeholder autofocus required disabled checked readonly name rows cols maxlength tabindex".split())
CSS_CONTROL=re.compile(r"[^A-Za-z0-9 _.-]")
PREFLIGHT=Path(__file__).with_name("vue2_static_ast.cjs")


class Rejected(ValueError):
    pass


def _deny(reason):
    raise Rejected(reason)


def _sha(b):
    return hashlib.sha256(b).hexdigest()


def registry_requests():
    return {n:dict(version=v,metadata=f"https://registry.npmjs.org/{n}/{v}",
                   archive=f"https://registry.npmjs.org/{n}/-/{n}-{v}.tgz",maxBytes=size)
            for n,(v,_,size,*_) in PACKAGES.items()}


def verified_member(name, metadata, blob):
    if name not in PACKAGES or not isinstance(metadata,dict) or not isinstance(blob,bytes):
        _deny("vue_package_profile")
    v,k,size,s256,s512,expected=PACKAGES[name]
    dist=metadata.get("dist")
    if (metadata.get("name")!=name or metadata.get("version")!=v or not isinstance(dist,dict) or
        dist.get("tarball")!=registry_requests()[name]["archive"] or dist.get("integrity")!="sha512-"+s512 or
        len(blob)!=size or _sha(blob)!=s256 or base64.b64encode(hashlib.sha512(blob).digest()).decode()!=s512):
        _deny("vue_package_integrity")
    try:
        with tarfile.open(fileobj=io.BytesIO(blob),mode="r:gz") as tar:
            items=[m for m in tar.getmembers() if m.name==k]
            if len(items)!=1 or not items[0].isfile() or not 0<items[0].size<=280000:
                _deny("vue_member_shape")
            result=tar.extractfile(items[0]).read()
    except (tarfile.TarError,OSError):
        _deny("vue_archive_read")
    if _sha(result)!=expected:_deny("vue_member_integrity")
    return result


@dataclass(frozen=True)
class Plan:
    html:bytes
    source_sha256:str
    root:str
    template:str
    script:bytes
    script_at:int
    insert:int
    lib_at:int
    declared:str=DECLARED


class _HTML(HTMLParser):
    def __init__(self, source):
        super().__init__(convert_charrefs=False)
        self.source=source
        self.lines=[0]+[m.end() for m in re.finditer("\n",source)]
        self.ids=[]
        self.spans={}
        self.open_tags=[]
        self.scripts=[]
        self.library=None

    def at(self):
        y,x=self.getpos()
        return self.lines[y-1]+x

    def start(self,tag,attrs,self_closed=False):
        raw=self.get_starttag_text()
        start=self.at()
        d=dict(attrs)
        if len(d)!=len(attrs):_deny("vue_duplicate_attribute")
        if re.search(r"\x00",raw):_deny("vue_html_controls")
        ident=d.get("id")
        if ident is not None:self.ids.append(ident)
        if (tag in ("base","iframe","frame","object","embed","template","noscript") or
            tag=="meta" and (d.get("http-equiv") or "").strip().lower() in ("refresh","content-security-policy") or
            any(k.startswith("on") or k=="srcdoc" for k in d) or tag=="script" and self_closed):
            _deny("vue_html_ambiguous_structure")
        if tag=="script":
            if "src" in d:
                if d!={"src":DECLARED} or self.library is not None or self.scripts or raw.count(DECLARED)!=1:
                    _deny("vue_script_version_or_shape")
                self.library=start+raw.index(DECLARED)
            else:
                if d or self.library is None or self.scripts:_deny("vue_script_version_or_shape")
                self.scripts.append([start+len(raw),None])
        if tag not in VOID:
            if self_closed:_deny("vue_html_ambiguous_structure")
            self.open_tags.append((tag,ident,start))

    def handle_starttag(self,tag,attrs):
        self.start(tag,attrs)

    def handle_startendtag(self,tag,attrs):
        self.start(tag,attrs,True)

    def handle_endtag(self,tag):
        if not self.open_tags or self.open_tags[-1][0]!=tag:_deny("vue_html_ambiguous_structure")
        _,ident,start=self.open_tags.pop()
        end=self.at()
        if ident is not None:
            tag_end=self.source.find(">",end,end+120)
            if tag_end<0:_deny("vue_html_ambiguous_structure")
            self.spans[ident]=(tag,start,tag_end+1)
        if tag=="script" and self.scripts and self.scripts[-1][1] is None:
            self.scripts[-1][1]=end


class _Template(HTMLParser):
    def __init__(self,data,methods,root):
        super().__init__(convert_charrefs=False)
        self.data=set(data);self.methods=set(methods);self.root=root
        self.stack=[];self.elements=0;self.bound=0

    def _expr(self,s,aliases,model=False):
        s=(s or "").strip()
        parts=s.split(".")
        if not PATH_RE.fullmatch(s) or NO_NAMES.intersection(parts) or parts[0] not in (self.data if model else self.data|aliases):
            _deny("vue_template_expression")

    def handle_starttag(self,tag,attrs):
        self._start(tag,attrs,False)

    def handle_startendtag(self,tag,attrs):
        self._start(tag,attrs,True)

    def _start(self,tag,attrs,closed):
        self.elements+=1
        if tag not in TAGS or self.elements>100 or len(self.stack)>12 or (closed and tag not in VOID):
            _deny("vue_template_tag")
        d=dict(attrs)
        if len(d)!=len(attrs) or (not self.stack and (self.elements!=1 or tag not in ("div","main","section") or d.get("id")!=self.root)):
            _deny("vue_template_root")
        if self.stack:
            parent=self.stack[-1][0]
            inline=frozenset(("span","i","em","strong","br"))
            if (parent in ("textarea","input") or parent in ("p","h1","h2","h3","h4","h5","h6","label","button") and tag not in inline or
                parent in ("ol","ul") and tag!="li" or tag=="li" and parent not in ("ol","ul")):
                _deny("vue_template_browser_reparenting")
        aliases=set(self.stack[-1][1]) if self.stack else set()
        if "v-for" in d:
            m=LOOP.fullmatch((d["v-for"] or "").strip())
            if not self.stack or tag not in ("div","li","p") or not m or m[4] not in self.data or m[4] in NO_NAMES:
                _deny("vue_template_loop")
            names=[x for x in m.groups()[:3] if x]
            if len(set(names))!=len(names) or NO_NAMES.intersection(names) or aliases.intersection(names):
                _deny("vue_template_loop")
            aliases.update(names)
            self.bound+=1
        for k,val in d.items():
            if k=="v-for":continue
            if k=="v-model":
                if not self.stack or tag not in ("textarea","input") or d.get("type","text")!="text":
                    _deny("vue_template_model")
                self._expr(val,aliases,model=True);self.bound+=1
            elif k=="@click":
                m=CLICK.fullmatch((val or "").strip())
                if (tag!="button" or not m or m[1] not in self.methods or
                    m[2] is not None and m[2] not in aliases):
                    _deny("vue_template_click")
                self.bound+=1
            elif (k not in ATTRS and not re.fullmatch(r"aria-[a-z-]{2,32}",k)) or (
                    val is not None and (len(val)>180 or "{{" in val or any(ord(x)<32 for x in val))):
                _deny("vue_template_attribute")
            elif k=="type" and val not in ("text","button"):
                _deny("vue_template_attribute")
            elif k=="id" and (not isinstance(val,str) or not ID.fullmatch(val)):
                _deny("vue_template_attribute")
            elif k=="class" and (not isinstance(val,str) or CSS_CONTROL.search(val)):
                _deny("vue_template_attribute")
        if tag not in VOID:self.stack.append((tag,aliases))

    def handle_endtag(self,tag):
        if not self.stack or self.stack[-1][0]!=tag:_deny("vue_template_structure")
        self.stack.pop()

    def handle_data(self,data):
        if not self.stack:
            if data.strip():_deny("vue_template_structure")
            return
        if self.stack[-1][0] in ("ol","ul","textarea") and data.strip():
            _deny("vue_template_browser_reparenting")
        parts=re.split(r"({{.*?}})",data,flags=re.S)
        for p in parts:
            if p.startswith("{{") and p.endswith("}}"):
                self._expr(p[2:-2],self.stack[-1][1]);self.bound+=1
            elif "{{" in p or "}}" in p or "\x00" in p:_deny("vue_template_expression")

    def handle_comment(self,data):
        if "--" in data:_deny("vue_template_comment")

    def handle_decl(self,decl):
        _deny("vue_template_structure")

    def handle_pi(self,data):
        _deny("vue_template_structure")


def _ast(script,*,root=None,projected=None):
    from tools.pinned_node_runtime import select,PinnedNodeError
    work=PREFLIGHT.parent.parent.resolve()
    args={"script":script.decode("utf8")}
    if root is not None:args["root"]=root
    if projected is not None:args["projected"]=projected.decode("utf8")
    try:
        node=select(work,legacy=Path("D:/nodejs/node.exe"))
        if not node or not PREFLIGHT.is_file() or PREFLIGHT.is_symlink():_deny("vue_trusted_parser_missing")
        output=subprocess.check_output([str(node),str(PREFLIGHT)],input=json.dumps(args).encode(),
                                       cwd=work,stderr=subprocess.DEVNULL,timeout=9)
        doc=json.loads(output)
    except (OSError,subprocess.SubprocessError,PinnedNodeError,UnicodeError,TypeError,ValueError) as e:
        if isinstance(e,Rejected):raise
        _deny("vue_trusted_parser_failed")
    if not isinstance(doc,dict) or doc.get("ok") is not True:
        detail=doc.get("reason","unknown") if isinstance(doc,dict) else "unknown"
        _deny("vue_ast_"+str(detail)[:90])
    return doc


def plan(raw,*,source_sha256):
    if (not isinstance(raw,bytes) or not 0<len(raw)<=256000 or not isinstance(source_sha256,str) or
        not HEX.fullmatch(source_sha256) or _sha(raw)!=source_sha256):
        _deny("vue_original_html_integrity")
    try:text=raw.decode("utf8")
    except UnicodeError:_deny("vue_html_encoding")
    if "\x00" in text:_deny("vue_html_controls")
    scan=_HTML(text)
    scan.feed(text);scan.close()
    if scan.open_tags or scan.library is None or len(scan.scripts)!=1 or None in scan.scripts[0]:
        _deny("vue_original_structure")
    k,z=scan.scripts[0]
    script=text[k:z].encode()
    bind=_ast(script)
    root=bind["root"]
    if Counter(scan.ids)[root]!=1 or root not in scan.spans:_deny("vue_ambiguous_root")
    tag,a,b=scan.spans[root]
    if not scan.library<a<b<k:_deny("vue_root_order")
    template=text[a:b]
    if len(template.encode())>16000:_deny("vue_template_budget")
    p=_Template(bind["data"],bind["methods"],root)
    p.feed(template);p.close()
    if p.stack or not 1<=p.bound<=80:_deny("vue_template_structure")
    at=bind.get("insert")
    if type(at) is not int or not 0<at<len(script) or script[at-1:at]!=b"{":_deny("vue_init_insertion")
    return Plan(raw,source_sha256,root,template,script,len(text[:k].encode()),at,len(text[:scan.library].encode()))




@dataclass(frozen=True)
class Projection:
    html:bytes
    resources:dict[str,bytes]
    receipt:dict


def _compiler_program(verified):
    if (not isinstance(verified,dict) or set(verified)!=set(PACKAGES) or
        any(not isinstance(v,bytes) or _sha(v)!=PACKAGES[n][-1] for n,v in verified.items())):
        _deny("vue_compiler_members")
    def wrap(source,args):
        # Deliberately literal trusted CJS wrappers around reviewed static NPM
        # member bytes. No require fallback, runtime eval, Function or source file.
        return ("(function("+args+"){\n").encode()+source+b"\n})"
    he=wrap(verified["he"],"module,exports")
    indent=wrap(verified["de-indent"],"module,exports")
    compiler=wrap(verified["vue-template-compiler"],"module,exports,require,process")
    left=b"""(() => {
'use strict';
const h={exports:{}}, d={exports:{}}, c={exports:{}};
"""
    tail=b"""
const template=document.querySelector('#template'),out=document.querySelector('#out');
const policy=[];
document.addEventListener('securitypolicyviolation', e=>policy.push([e.blockedURI,e.effectiveDirective]));
document.querySelector('#compile').onclick=()=>{
  try{
    const q=c.exports.compile(template.value);
    const raw={render:q.render,staticRenderFns:q.staticRenderFns,errors:q.errors,tips:q.tips};
    setTimeout(()=>out.textContent=JSON.stringify({raw,policy}),150);
  }catch(e){out.textContent=JSON.stringify({exception:String(e && e.message).slice(0,140),policy});}
};
})();
"""
    return (left+he+b"(h,h.exports);\n"+indent+b"(d,d.exports);\n"+
            b"""const dep=n=>{if(n==='he')return h.exports;if(n==='de-indent')return d.exports;throw Error('undeclared compiler dependency');};
const mode=Object.freeze({env:Object.freeze({NODE_ENV:'production'})});
"""+compiler+b"(c,c.exports,dep,mode);\n"+tail)


def compile_original(browser, pending, verified):
    """Run the official compiler in a disconnected, separate browser context.

    No candidate script/DOM is served in this context; the admitted template is
    given only as plain text to a native textarea. The caller must already have
    launched the trusted Chromium/Edge sandbox as normal for offline previews.
    """
    from tools.offline_trial import HEADERS
    from tools.offline_browser_capabilities import install_disabled_capabilities
    from playwright.sync_api import Error
    if (not isinstance(pending,Plan) or plan(pending.html,source_sha256=pending.source_sha256)!=pending):
        _deny("vue_compiler_plan_required")
    csp=HEADERS.get("content-security-policy","")
    if ("'unsafe-eval'" in csp or "script-src 'self' 'unsafe-inline'" not in csp or
        any(f"{name}-src 'none'" not in csp for name in ("connect","object","worker","frame"))):
        _deny("vue_compiler_preview_policy_changed")
    program=_compiler_program(verified)
    path="/__launchkit_vue2_compile/index.html";js="/__launchkit_vue2_compile/compiler.js"
    html=(b'<!doctype html><meta charset=utf-8><textarea id="template"></textarea><button id="compile">Compile</button>'
          b'<pre id="out"></pre><script src="'+js.encode()+b'"></script>')
    route_table={ORIGIN+path:(html,"text/html; charset=utf-8"),ORIGIN+js:(program,"text/javascript; charset=utf-8")}
    expected=set(route_table)
    saw=[];fault=[]
    ctx=browser.new_context(service_workers="block",accept_downloads=False)
    try:
        def request(r):
            u=r.request.url
            if r.request.method!="GET" or u not in expected or u in saw:
                fault.append("unexpected_route");r.abort();return
            saw.append(u)
            payload,typ=route_table[u]
            r.fulfill(body=payload,content_type=typ,headers=HEADERS)
        ctx.route("**/*",request)
        ctx.route_web_socket("**/*",lambda ws:(fault.append("websocket"),ws.close()))
        page=ctx.new_page()
        page.on("pageerror",lambda e:fault.append("pageerror"))
        page.on("popup",lambda p:(fault.append("popup"),p.close()))
        page.on("dialog",lambda d:(fault.append("dialog"),d.dismiss()))
        page.on("download",lambda d:(fault.append("download"),d.cancel()))
        install_disabled_capabilities(page,HEADERS["content-security-policy"])
        page.goto(ORIGIN+path,wait_until="domcontentloaded",timeout=4000)
        page.locator("#template").fill(pending.template,timeout=1800)
        page.locator("#compile").click(timeout=1800)
        text=page.locator("#out").filter(has_text="{").text_content(timeout=2500)
        if fault or set(saw)!=expected or page.url!=ORIGIN+path or not text or len(text)>110000:
            _deny("vue_compiler_isolation_or_output")
        payload=json.loads(text)
        if not isinstance(payload,dict) or set(payload)!={"raw","policy"} or payload["policy"]!=[]:
            _deny("vue_compiler_policy_or_exception")
        q=payload["raw"]
        if not isinstance(q,dict) or set(q)!={"render","staticRenderFns","errors","tips"}:
            _deny("vue_compiler_output")
        if q["errors"]!=[] or q["tips"]!=[]:_deny("vue_compiler_diagnostics")
        return _project(pending,verified,q["render"],q["staticRenderFns"])
    except (Error,UnicodeError,json.JSONDecodeError):
        _deny("vue_compiler_unavailable")
    finally:
        ctx.close()


def _project(pending,verified,render,static):
    """Construct the admitted projection after compiler isolation has passed."""
    if (_sha(pending.html)!=pending.source_sha256 or
        pending.html[pending.script_at:pending.script_at+len(pending.script)]!=pending.script or
        pending.html[pending.lib_at:pending.lib_at+len(DECLARED)]!=DECLARED.encode() or
        not isinstance(verified,dict) or _sha(verified.get("vue",b""))!=PACKAGES["vue"][-1]):
        _deny("vue_projection_identity")
    if (not isinstance(render,str) or not isinstance(static,list) or len(static)>20 or
        any(not isinstance(t,str) or not 0<len(t)<=32000 or re.search(r"[<>\x00]",t) for t in [render,*static])):
        _deny("vue_generated_script_shape")
    addition=("render:function(){"+render+"},staticRenderFns:["+
              ",".join("function(){"+t+"}" for t in static)+"],").encode()
    at=pending.insert
    projected=pending.script[:at]+addition+pending.script[at:]
    _ast(pending.script,root=pending.root,projected=projected)
    lib="/"+RUNTIME_ROUTE
    source_at=pending.script_at+at
    # Apply offsets from right to left so original byte positions do not move.
    final=pending.html[:source_at]+addition+pending.html[source_at:]
    final=final[:pending.lib_at]+lib.encode()+final[pending.lib_at+len(DECLARED):]
    return Projection(final,{lib:verified["vue"]},dict(
        schema=PROFILE,sourceSha256=pending.source_sha256,
        templateSha256=_sha(pending.template.encode()),generatedSha256=_sha(addition),
        reconstructedHtmlSha256=_sha(final),version=VERSION,releaseCommit=RELEASE_COMMIT,
        compilerMode="original-official-compiler-production",ranRepositoryCodeDuringCompile=False,
        independentSyntaxParser=True,compilerDiagnostics=0,unmappedSourceBytesUnchanged=True,
        lockedMembers={k:v[-1] for k,v in PACKAGES.items()}))




def possible(raw):
    """Cheap read-only readiness hint: one actual exact external script tag."""
    if not isinstance(raw,bytes) or not 0<len(raw)<=256000 or DECLARED.encode() not in raw:
        return False
    class Hint(HTMLParser):
        count=0
        def handle_starttag(self,tag,attrs):
            if tag=="script" and attrs==[("src",DECLARED)]:self.count+=1
    try:
        q=Hint()
        q.feed(raw.decode("utf8"));q.close()
        return q.count==1
    except (ValueError,UnicodeError,AssertionError):
        return False
