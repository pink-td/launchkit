"""Offline static application evidence gate. Does not build, install, fetch, or film a story.

Place a reviewed public GitHub codeload ZIP in workbench/holdouts/input. Invoke:
  python -ISB tools/offline_trial.py --archive workbench/holdouts/input/app.zip
      --repo owner/app --revision <40-hex> [--archive-sha256 <64-hex>]
Archive identity is caller-attested; a commit-looking ZIP root is not provenance.
Exit 0: repeatable UI evidence (not a finished-film pass). 1: recorded rejection.
"""
from __future__ import annotations

import argparse
import base64
from collections import Counter
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import io
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import stat
import subprocess
import sys
import time
from urllib.parse import quote, unquote, urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import media_workspace as media_budget
import demo_inputs
HOLDOUTS = ROOT / "workbench" / "holdouts"
sys.path.insert(0,str(ROOT))
from tools import native_empty_palette as empty_palette, native_fragment_palette as fragment_palette
from tools import native_gradient_position_action as gradient_position
from tools import native_empty_markdown as empty_markdown
from tools import native_task_lanes as task_lanes
from tools import native_fixed_lane_task as fixed_task
from tools import native_categorized_note as categorized_note
from tools import job_storage,local_samples,native_paired_table_compare as paired_table,native_saved_document as saved_document,native_note_collection as note_collection,native_calculation_history as calculation_history,native_note_sidebar as note_sidebar
SAMPLE_OPS=("seedfile","paste_sample","choose_sample")
SCHEMA = "launchkit.offline_trial/v1"
ORIGIN = "https://preview.invalid"
W, H = 1600, 1000
CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; "
    "style-src 'self' 'unsafe-inline'; img-src 'self' data: blob:; "
    "font-src 'self' data:; connect-src 'none'; "
    "frame-src 'none'; object-src 'none'; worker-src 'none'; "
    "form-action 'none'; base-uri 'none'"
)
TYPES = {
    ".html": "text/html; charset=utf-8", ".js": "text/javascript", ".mjs": "text/javascript",
    ".css": "text/css", ".json": "application/json", ".svg": "image/svg+xml",
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".gif": "image/gif",
    ".webp": "image/webp", ".ico": "image/x-icon", ".woff": "font/woff",
    ".woff2": "font/woff2", ".ttf": "font/ttf", ".avif": "image/avif"
}
SECRET = re.compile(
    r"(?:[A-Za-z0-9_.+-]+@[a-z0-9.-]+\.[a-z]{2,}|"
    r"(?:sk-|ghp_|github_pat_|xox[baprs]-)[a-z0-9_-]{9,}|"
    r"\b(?:AKIA|ASIA)[A-Z0-9]{16}\b|-----BEGIN [A-Z ]*PRIVATE KEY|"
    r"\bBearer\s+[a-z0-9._=-]{7,}|"
    r"(?:api.?key|token|secret|password)\s*[:=]\s*['\"]?[a-z0-9_.=-]{5,})",
    re.I,
)
DENY = re.compile(
    r"sign[\s-]?(?:in|up|out)|log[\s-]?(?:in|out)|register|onboard|oauth|"
    r"pass(?:word|code)|credential|token|api.?key|email|e-mail|user.?name|"
    r"upload|download|delete|drop |send|pay|transfer|purchase|subscribe|"
    r"\blogin\b|register|clear data|reset (all|account)|share|billing|button.+close|"
    r"登录|注册|密码|密钥|邮箱|用户(名|账号)|上传|下载|付款|删除|退出|开通|清空|分享", re.I)
CLICK = re.compile(
    r"\b(calculate|compute|convert|transform|format|preview|generate|"
    r"increment|decrement|filter|sort|toggle|apply|add|subtract|multiply|rotate|expand|start timer|"
    r"show result|submit answer)\b|^[+−×÷=]$|计算|转换|生成|预览|筛选|排序|增加|减少|换算|格式化", re.I)
SHELL_DISPLAY = re.compile(r"(?:toggle (?:theme|dark mode|light mode)|switch (?:theme|to dark mode|to light mode)|切换(?:主题|深色模式|浅色模式)|切換(?:主題|深色模式|淺色模式))\Z",re.I)
EMPTY_FEEDBACK = re.compile(r"\b(?:no(?:thing)?\s+(?:matches?|matched|found|applicable)|(?:no|zero|0)\s+(?:matching\s+)?(?:items?|rows?|records?|entries|results?|projects?|matches|found)|could(?:n.t| not) find|try (?:another|a different) (?:filter|query)|empty (?:list|board|table))\b|无匹配|暂无(?:结果|数据|项目|记录)|未(?:找到|匹配)|没有(?:匹配|结果|数据)|未添加|空列表",re.I)
ERROR = re.compile(
    r"\b(error|failed|invalid|required|incorrect|unavailable|unauthorized|not found|no results|no matches)\b|"
    r"失败|错误|无结果|无匹配|必填|未授权", re.I)
BORING = re.compile(r"^(ok|done|success|loading|saved|ready|true|false|yes|no|none|"
                    r"working|updated|result|output|preview|结果|完成|成功|加载中|已保存)[.!… ]*$", re.I)
EXCLUDED = re.compile(
    r"(^|/)(\.|node_modules(?:/|$)|test(?:s|ing|data)?(?:/|$)|fixture(?:s)?(?:/|$)|"
    r"coverage(?:/|$)|__\w+__|specs?(?:/|$))|credentials?|secrets?|"
    r"passwd|password|(^|/)(?:con|prn|aux|nul|com\d|lpt\d)(?:[./]|$)|"
    r"(^|/)(?:licen[cs]e|readme|copyright|changelog|notice)(?:\.\w+)?\.html$", re.I
)
SELECT = "button,input,select,textarea,[role=button],[role=listbox] > *,[role=radiogroup] > [role=radio]"
HEADERS = {
    "content-security-policy": CSP,
    "x-content-type-options": "nosniff",
    "x-dns-prefetch-control": "off",
    "referrer-policy": "no-referrer",
    "permissions-policy": "camera=(), microphone=(), geolocation=(), usb=(), clipboard-read=(), clipboard-write=()",
}

class Rejection(Exception):
    def __init__(self, stage, reason):
        self.stage, self.reason = stage, reason
        super().__init__(reason)


def digest(f):
    return hashlib.file_digest(f, "sha256").hexdigest()


def path_ok(s):
    return (
        bool(s) and len(s) < 240 and not EXCLUDED.search(s)
        and not re.search(r'[:\\\x00-\x1f<>"*?|%]', s)
        and all(len(p) > 0 and p not in (".", "..") and not p.endswith((".", " "))
                for p in s.split("/"))
    )


def no_link(p):
    return not p.is_symlink() and not (hasattr(p, "is_junction") and p.is_junction())


def inside(p, base):
    """Reject reparse paths before using them; no recursive writes or deletions."""
    if not p.is_relative_to(base):
        return False
    return all(no_link(d) for d in (p, *p.parents) if d.is_relative_to(base)) and p.resolve().is_relative_to(base)


def json_put(path, data):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(data, f, ensure_ascii=False, indent=2, sort_keys=True)
        f.write("\n")


class ScriptRefs(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.refs = []
        self.modules=[]

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            a = dict(attrs)
            if a.get("src") and a.get("type", "") in ("", "module", "application/javascript", "text/javascript"):
                self.refs.append(a["src"])
                if a.get("type")=="module":self.modules.append(a["src"])

    handle_startendtag = handle_starttag


class Snapshot:
    def __init__(self, f, repo, rev):
        self.z = zipfile.ZipFile(f)
        self.repo = repo
        self.files = {}
        self.virtual = {}
        self.generated = {}
        self.compact_scope = None
        self.compact_omissions = frozenset()
        self.reserved_collisions=set()
        self.build_receipts = {}
        self.build_failures = {}
        self.module_preflights = {}
        self.vue_static_plans = {}
        self._entry_triage = None
        names = set()
        root = (repo.split("/")[1] + "-" + rev).casefold()
        infos = self.z.infolist()
        if len(infos) > 20_000:
            raise Rejection("input", "archive_entry_budget_exceeded")
        for info in infos:
            name = getattr(info, "orig_filename", info.filename)
            if name.partition("/")[0].casefold() != root:
                raise Rejection("input", "archive_root_not_revision_bound")
            p = name.partition("/")[2]
            if any(part.casefold() in ("__studio_vendor__","__studio_cdn__","__launchkit_vue2","__launchkit_vue2_compile") or
                   part.casefold().startswith("__studio_tailwind_classic_") for part in p.split("/")):
                self.reserved_collisions.add(p.casefold())
            if not p or info.is_dir() or not path_ok(p):
                continue
            if stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG):
                continue
            if (info.flag_bits & 1 or info.file_size > 5_000_000
                    or info.file_size > 240 * max(1, info.compress_size)):
                continue
            if p.casefold() in names:
                raise Rejection("input", "ambiguous_archive_paths")
            names.add(p.casefold())
            self.files[p] = info
        if not self.files:
            raise Rejection("build", "no_supported_static_files")

    def bind_public_subset(self,archive,run_id,revision,digest):
        from tools import compact_github_browser_source as compact
        try:
            receipt=compact.scope_for_worker(ROOT,run_id,archive,self.repo,revision,digest)
        except compact.Refused as exc:
            raise Rejection("input",str(exc)) from None
        if receipt:
            self.compact_scope=compact.scope_summary(receipt)
            self.compact_omissions=frozenset(r["path"] for r in receipt["omittedLargeStillImages"])

    def missing_initial_still(self,req,url,rel,entry,page,initial,previous):
        if not (self.compact_omissions and initial and rel and rel not in self.files and
                url.scheme=="https" and url.netloc=="preview.invalid" and not url.query and not url.fragment and
                url.path=="/"+quote(rel,safe="/-_.~") and req.resource_type=="image" and req.method=="GET"):
            return False
        from tools.compact_github_browser_source import missing_initial_image
        return missing_initial_image(paths=self.compact_omissions,entry=entry,requested=rel,method=req.method,
            resource=req.resource_type,main_frame=req.frame==page.main_frame and not req.is_navigation_request(),
            initial=initial,previous=previous)

    def raw(self,p):
        if not path_ok(p) or p not in self.files:return None
        return self.z.read(self.files[p])

    def read(self, p,entry=None):
        generated=self.generated.get(entry,{})
        if p in generated:return generated[p]
        virtual=self.virtual.get(entry,{})
        return virtual[p] if p in virtual else self.z.read(self.files[p])

    def content_type(self,p,entry=None):
        suffix=PurePosixPath(p).suffix.lower()
        if suffix==".css":return TYPES[suffix]
        if p in self.generated.get(entry,{}) or p in self.virtual.get(entry,{}) and suffix in (".ts",".tsx",".jsx",".js",".mjs"):
            return "text/javascript"
        return TYPES[suffix]

    def peek(self, path, limit):
        if path not in self.files or not 1<=limit<=200000:raise ValueError("Invalid bounded source peek")
        with self.z.open(self.files[path]) as fp:return fp.read(limit)

    def entry_triage(self):
        from tools.entry_gate import scan
        if self._entry_triage is None:
            table=scan(self)
            if not table["automatic"]:
                docs=[n for n,i in self.files.items() if n.casefold() in ("readme.md","readme.markdown") and i.file_size<=64000]
                manual=[r["path"] for r in table["rows"] if r["allow"]=="manual-only" and
                        r["reason"]=="example_not_selected_automatically"]
                if len(docs)==1 and "docs/index.html" in manual:
                    from tools.documented_browser_entry import recognize
                    evidence=recognize(self.repo,self.raw(docs[0]),manual,
                                       lambda n:self.raw(n) if n in self.files and self.files[n].file_size<=330000 else None)
                    for row in table["rows"]:
                        if row["path"] in evidence and row["path"] in manual:
                            row.update(kind="documented-browser-workspace",allow="automatic",reason=None,
                                       entryEvidence=evidence[row["path"]])
                    table["automatic"]=sum(r["allow"]=="automatic" for r in table["rows"])
            self._entry_triage=table
        return self._entry_triage

    def entry_record(self, path):
        return next((r for r in self.entry_triage()['rows'] if r['path']==path),None)

    def entries(self,limit=3,manual=False):
        if type(limit) is not int or not 1<=limit<=8:raise ValueError("bounded entry count required")
        acceptable=('automatic','manual-only') if manual else ('automatic',)
        return [r['path'] for r in self.entry_triage()['rows'] if r['allow'] in acceptable][:limit]

    def route_asset(self, entry, route):
        # Browser routes are now archive-root-relative, not re-based on the
        # selected HTML directory. No host files or external origins are used.
        if not isinstance(route,str):return None
        generated=self.generated.get(entry,{})
        if any(p.casefold() in ("__launchkit_vue2","__launchkit_vue2_compile") for p in route.split("/")):
            from tools.vue2_static_precompile import PROFILE,RUNTIME_ROUTE,PACKAGES
            proof=(self.build_receipts.get(entry) or {}).get("vue2StaticProjection")
            item=generated.get(route)
            if (route!=RUNTIME_ROUTE or not isinstance(entry,str) or "/" in entry or not path_ok(entry) or
                self.vue_reserved_collision() or not isinstance(proof,dict) or proof.get("schema")!=PROFILE or
                proof.get("entry")!=entry or not isinstance(item,bytes) or
                hashlib.sha256(item).hexdigest()!=PACKAGES["vue"][-1]):
                return None
            return route
        leaf=route.rsplit("/",1)[-1]
        if leaf.casefold().startswith("__studio_tailwind_classic_"):
            # A browser may see only the exact CSS already generated for this
            # entry. A coincident raw zip member or another entry's stylesheet
            # may never answer this reserved request.
            built=(self.build_receipts.get(entry) or {}).get("classicTailwindProjection")
            if (not isinstance(entry,str) or not path_ok(entry) or not path_ok(route) or
                    route.casefold() in self.reserved_collisions or
                    route.rpartition("/")[0]!=entry.rpartition("/")[0] or
                    not isinstance(built,dict) or built.get("entry")!=entry or built.get("cssPath")!=route):
                return None
            css=generated.get(route)
            if not isinstance(css,bytes) or not 0<len(css)<=1_048_576:
                return None
            digest=hashlib.sha256(css).hexdigest()
            return route if built.get("cssSha256")==digest and leaf=="__studio_tailwind_classic_"+digest[:20]+".css" else None
        if route in generated and route.casefold() not in self.reserved_collisions and isinstance(entry,str) and path_ok(entry):
            # These leaf assets already came from a bounded, hash-validated
            # projection for this exact entry. Raw ZIP paths still use path_ok.
            folder=entry.rpartition('/')[0]
            root=folder+'/' if folder else ''
            for namespace in ('__studio_vendor__','__studio_cdn__'):
                prefix=root+namespace+'/'
                if not route.startswith(prefix):continue
                child=route[len(prefix):]
                if (re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,155}\.(?:mjs|js|css)',child)
                        and path_ok(root+'studio-generated/'+child)):
                    return route
        if not path_ok(route):return None
        if route in self.virtual.get(entry,{}):return route
        if route in self.files:return route if PurePosixPath(route).suffix.lower() in TYPES else None
        aliases=(self.build_receipts.get(entry) or {}).get("declaredPublicImages")
        if isinstance(aliases,dict) and route in aliases:
            from tools.declared_public_image import bound_member
            return bound_member(route,entry,aliases,self.raw)
        return None

    def asset(self, entry, rel):
        root = entry.rpartition("/")[0]
        p = (root + "/" + rel).lstrip("/")
        if p in self.generated.get(entry,{}):return p
        if not path_ok(rel):return None
        return p if p in self.virtual.get(entry,{}) or p in self.files and PurePosixPath(rel).suffix.lower() in TYPES else None

    def vue_reserved_collision(self):
        from tools.vue2_static_precompile import RESERVED_DIRS
        return any(RESERVED_DIRS.intersection(p.split("/")) for p in self.reserved_collisions)

    def _project_vue2(self, entry, raw, browser):
        from tools import vue2_static_precompile as vue,vue2_static_cache
        from tools.locked_cdn_assets import Refuse
        if self.vue_reserved_collision():
            return "vue_reserved_archive_asset_collision"
        if entry in self.build_receipts:
            proof=self.build_receipts[entry].get("vue2StaticProjection")
            return None if isinstance(proof,dict) and proof.get("entry")==entry else "vue_combined_projection_not_supported"
        try:
            original_hash=hashlib.sha256(raw).hexdigest()
            bound=self.vue_static_plans.get(entry)
            if bound is None:
                bound=vue.plan(raw,source_sha256=original_hash)
                self.vue_static_plans[entry]=bound
            elif bound.source_sha256!=original_hash:
                return "vue_original_html_integrity"
            hard_assets=vue2_static_cache.cached() # never download from browser/narrative workers
            if hard_assets is None:return "vue_fixed_release_not_preflighted"
            if browser is None:return vue.PENDING
            projected=vue.compile_original(browser,bound,hard_assets)
            proof=projected.receipt
            resources=projected.resources
            if (not isinstance(proof,dict) or proof.get("schema")!=vue.PROFILE or
                proof.get("sourceSha256")!=original_hash or
                proof.get("templateSha256")!=hashlib.sha256(bound.template.encode()).hexdigest() or
                proof.get("reconstructedHtmlSha256")!=hashlib.sha256(projected.html).hexdigest() or
                proof.get("version")!=vue.VERSION or proof.get("compilerDiagnostics")!=0 or
                proof.get("ranRepositoryCodeDuringCompile") is not False or
                proof.get("independentSyntaxParser") is not True or proof.get("unmappedSourceBytesUnchanged") is not True or
                not re.fullmatch(r"[a-f0-9]{64}",str(proof.get("generatedSha256"))) or
                proof.get("lockedMembers")!={k:v[-1] for k,v in vue.PACKAGES.items()} or
                resources!={"/"+vue.RUNTIME_ROUTE:hard_assets["vue"]}):
                return "vue_projection_receipt_unverified"
            self.virtual[entry]={entry:projected.html}
            self.generated[entry]={vue.RUNTIME_ROUTE:hard_assets["vue"]}
            self.build_receipts[entry]={"mode":"browser-static-with-official-vue2-precompile",
                "hostExecutedProjectCode":False,"runtimeNetworkAccessed":False,
                "vue2StaticProjection":dict(proof,entry=entry)}
            return None
        except (vue.Rejected,Refuse) as exc:
            reason=str(getattr(exc,"code",exc))
            return reason if re.fullmatch(r"vue_[a-zA-Z0-9_]{2,98}",reason) else "vue_static_precompile_rejected"
        except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
            return "vue_static_precompile_unavailable"

    def references(self, entry, *, registry_fetch=False, browser=None):
        from tools.archive_route import referenced_path
        rec=self.entry_record(entry)
        if rec is None:return "entry_not_preflighted"
        if rec["allow"]=="blocked":return rec["reason"]
        page=self.raw(entry)
        cdn=None
        h=ScriptRefs()
        h.feed(page.decode("utf8",errors="replace"))
        if len(h.refs)>60:return "too_many_script_references"
        if (entry not in self.build_receipts and len(page)<=256*1024 and (
                b"data-website-id" in page and any(uri.startswith("https://analytics.") for uri in h.refs) or
                b"google-adsense-account" in page and any(
                    uri.startswith("https://pagead2.googlesyndication.com/pagead/js/adsbygoogle.js?client=") for uri in h.refs))):
            from tools.optional_telemetry import project as without_metrics_telemetry
            optional=without_metrics_telemetry(entry,page,self.raw)
            if optional is not None:
                rendered,notice=optional["html"],optional["receipt"]
                if (type(rendered) is not bytes or not 0<len(rendered)<len(page) or
                        notice.get("entry")!=entry or notice.get("mode") not in ("omits-declared-telemetry","omits-independent-advertising") or
                        notice.get("projectionCount")!=1 or
                        notice.get("sourceSha256")!=hashlib.sha256(page).hexdigest() or
                        notice.get("outputSha256")!=hashlib.sha256(rendered).hexdigest() or
                        any(notice.get(k) is not False for k in ("outgoingRequestMade","hostCodeExecuted",
                            "removedScriptFetched","remoteScriptIdentityVerified","wholeAppBehaviorVerified"))):
                    return "optional_telemetry_projection_unverified"
                self.virtual[entry]={entry:rendered}
                self.build_receipts[entry]={"mode":"committed-static-with-declared-telemetry-omitted",
                    "hostExecutedProjectCode":False,"runtimeNetworkAccessed":False,"omittedTracking":notice}
        if self.build_receipts.get(entry,{}).get("mode")=="committed-static-with-declared-telemetry-omitted":
            page=self.read(entry,entry)
            h=ScriptRefs()
            h.feed(page.decode("utf8",errors="replace"))
        from tools import vue2_static_precompile as vue
        if "/" not in entry and vue.possible(self.raw(entry)):
            issue=self._project_vue2(entry,self.raw(entry),browser)
            if issue:return issue
            page=self.read(entry,entry)
            h=ScriptRefs()
            h.feed(page.decode("utf8"))
        if "https://cdn.tailwindcss.com" in h.refs:
            from tools.classic_tailwind_projection import project as classic_css, ProjectionRefused
            if entry not in self.build_receipts:
                try:
                    result=classic_css(entry,page,self.raw)
                    name,b,css=result["cssPath"],result["html"],result["css"]
                    profile=result["receipt"]
                    if (not isinstance(name,str) or not path_ok(name) or
                            name.rpartition("/")[0]!=entry.rpartition("/")[0] or
                            not re.fullmatch(r"__studio_tailwind_classic_[a-f0-9]{20}\.css",name.rsplit("/",1)[-1]) or
                            name.casefold() in self.reserved_collisions or
                            not isinstance(b,bytes) or not isinstance(css,bytes) or not 0<len(css)<=1_048_576 or
                            not isinstance(profile,dict) or profile.get("cssSha256")!=hashlib.sha256(css).hexdigest() or
                            profile.get("originalTransportFetched") is not False or profile.get("appCodeExecuted") is not False or
                            profile.get("projectConfigExecuted") is not False or profile.get("projectPluginsLoaded") is not False):
                        return "tailwind_classic_projection_receipt_unverified"
                    self.virtual[entry]={entry:b}
                    self.generated[entry]={name:css}
                    self.build_receipts[entry]={"mode":"browser-static-with-reconstructed-local-css",
                        "hostExecutedProjectCode":False,"runtimeNetworkAccessed":False,
                        "classicTailwindProjection":profile}
                except ProjectionRefused as exc:
                    self.build_failures[entry]={"requested":"bounded literal classic Tailwind styling"}
                    return exc.code
                except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):
                    return "tailwind_classic_projection_unavailable"
            page=self.virtual[entry][entry]
            h=ScriptRefs()
            h.feed(page.decode("utf8",errors="replace"))
        if b"cdn.jsdelivr.net/npm/bootstrap" in page.lower():
            from tools import reviewed_vendor_projection as R, locked_cdn_assets as C
            folder=entry.rpartition("/")[0]
            prefix=(folder+"/" if folder else "")+C.PREFIX+"/"
            if any(p.startswith(prefix.casefold()) for p in self.reserved_collisions):return "cdn_reserved_archive_asset_collision"
            if entry in self.build_receipts:return "cdn_reviewed_bootstrap_combined_projection_not_supported"
            try:
                reviewed=R.prepare(page,fetch=registry_fetch)
                if reviewed:
                    page,assets,proof=reviewed
                    self.virtual[entry]={entry:page}
                    self.generated[entry]={(folder+"/"+p).lstrip("/"):b for p,b in assets.items()}
                    self.build_receipts[entry]={"mode":"committed-static-with-reviewed-vendor",
                        "hostExecutedProjectCode":False,"runtimeNetworkAccessed":False,"reviewedBrowserVendor":proof}
                    h=ScriptRefs()
                    h.feed(page.decode("utf8"))
            except C.Refuse as exc:return exc.code
            except (OSError,ValueError,TypeError):return "cdn_reviewed_bootstrap_preflight_unavailable"
        optional_denied=set()
        if entry not in self.build_receipts and b"Optional syntax highlighting using " in page and any(
                u.startswith(("//cdnjs.cloudflare.com/","https://cdnjs.cloudflare.com/")) for u in h.refs):
            from tools.optional_display import qualify
            from tools.pinned_node_runtime import select,PinnedNodeError

            class SmallRawFiles(dict):
                def __missing__(_,path):
                    info=self.files.get(path)
                    if not info or not 0<info.file_size<=160_000:raise KeyError(path)
                    return self.raw(path)

            try: node=select(Path(__file__).resolve().parents[1],legacy=Path("D:/nodejs/node.exe"))
            except (PinnedNodeError,OSError): node=None
            proof=qualify(page,entry,SmallRawFiles(),node=str(node)) if node else None
            if proof is not None:
                optional_denied=set(proof["blockedUrls"])
                self.build_receipts[entry]={"mode":"committed-static-with-optional-display-blocked",
                    "hostExecutedProjectCode":False,"runtimeNetworkAccessed":False,"optionalDisplayBlocked":proof}
        elif (self.build_receipts.get(entry) or {}).get("mode")=="committed-static-with-optional-display-blocked":
            optional_denied=set(self.build_receipts[entry]["optionalDisplayBlocked"]["blockedUrls"])

        cloudflare_scripts=None
        from tools import cloudflare_optional_beacon as beacon
        if (beacon.URL in h.refs and entry not in self.virtual and entry not in self.generated and
                not (self.build_receipts.get(entry) or {}).get("pinnedCdn")):
            scripts=sorted(p for p in self.files if PurePosixPath(p).suffix.lower() in
                           (".js",".mjs",".cjs",".ts",".tsx",".jsx"))
            if len(scripts)<=100 and all(0<self.files[p].file_size<=2*1024**2 for p in scripts):
                witness=beacon.qualify(entry,self.raw(entry),scripts,self.raw)
                if witness is not None:
                    optional_denied.add(beacon.URL)
                    cloudflare_scripts=scripts
                    self.build_receipts[entry]={"mode":"committed-static-with-optional-analytics-blocked",
                        "hostExecutedProjectCode":False,"runtimeNetworkAccessed":False,
                        "optionalCloudflareBlocked":witness}

        def declared_display_blocked(url):
            return ("https:"+url if url.startswith("//") else url) in optional_denied

        if any(isinstance(s,str) and s.startswith("https://cdnjs.cloudflare.com/ajax/libs/") and
               not declared_display_blocked(s) for s in h.refs):
            from tools import locked_cdn_assets as C
            from tools import locked_cdn_fetch
            folder=entry.rpartition("/")[0]
            prefix=(folder+"/" if folder else "")+C.PREFIX+"/"
            if any(p.startswith(prefix.casefold()) for p in self.reserved_collisions):return "cdn_reserved_archive_asset_collision"
            try:
                prepared=locked_cdn_fetch.prepare(page,fetch=registry_fetch)
                if not prepared:return "cdn_original_html_did_not_match_the_classic_script_policy"
                page,assets,cdn=prepared
            except C.Refuse as exc:return exc.code
            except (OSError,ValueError,TypeError):return "cdn_preflight_not_available"
            h=ScriptRefs()
            h.feed(page.decode("utf8",errors="replace"))
            if h.modules:return "mixed_source_modules_and_classic_cdnjs_not_admitted"
            self.virtual[entry]={entry:page}
            self.generated[entry]={(folder+"/"+k).lstrip("/"):v for k,v in assets.items()}
            self.build_receipts[entry]={"mode":"committed-static-with-locked-cdnjs","hostExecutedProjectCode":False,
                                        "runtimeNetworkAccessed":False,"pinnedCdn":cdn}
        for uri in h.refs:
            try:u=urlsplit(uri)
            except ValueError:return "unsupported_script_reference"
            if u.scheme or u.netloc:
                if declared_display_blocked(uri):continue
                return 'external_script_required'
            if PurePosixPath(u.path).suffix.lower() not in ('.ts','.tsx','.jsx'):continue
            p=referenced_path(entry,u.path)
            if not isinstance(p,str) or not path_ok(p) or p not in self.files:return 'unbuilt_or_missing_script'
        react_candidate=any(re.search(r'\.(?:tsx|jsx)(?:[?#]|$)',v,re.I) for v in h.refs)
        plain_candidate=False
        if not react_candidate and len(h.modules)==1:
            manifest=(entry.rpartition('/')[0]+'/package.json').lstrip('/')
            if manifest in self.files and self.files[manifest].file_size<=80*1024:
                try:
                    parsed=json.loads(self.peek(manifest,80*1024))
                    dep=parsed.get("dependencies",{})
                    react_candidate=isinstance(dep,dict) and {"react","react-dom"}<=dep.keys()
                    if not react_candidate and isinstance(dep,dict):
                        base=entry.rpartition("/")[0]
                        physical=referenced_path(entry,urlsplit(h.modules[0]).path) or ""
                        prefix=(base+"/") if base else ""
                        rel=physical[len(prefix):] if physical.startswith(prefix) else ""
                        lock=(base+"/package-lock.json").lstrip("/")
                        conventional=bool(re.fullmatch(r"(?:src/)?(?:app|main|index|client)\.(?:js|mjs|ts)",rel,re.I))
                        dev=parsed.get("devDependencies",{})
                        vanilla_source=conventional and (rel.startswith("src/") or rel.endswith(".ts") or
                                           (isinstance(dev,dict) and "vite" in dev))
                        if vanilla_source:
                            if lock in self.files:
                                plain_candidate=self.files[lock].file_size<=2*1024**2
                            else:
                                from tools.offline_react import local_only_browser_manifest
                                plain_candidate=local_only_browser_manifest(parsed,base,self.files.__contains__)
                except (AttributeError,ValueError,OSError):
                    pass
        if (react_candidate or plain_candidate or any(re.search(r'\.(?:tsx?|jsx)(?:[?#]|$)',v,re.I) for v in h.refs)) and entry not in self.build_receipts:
            try:
                from offline_ts import compile_static
                if react_candidate or plain_candidate:
                    from offline_react import compile_react
                    base=entry.rpartition('/')[0];prefix=(base+'/' if base else '')+'__studio_vendor__/'
                    if any(p.startswith(prefix.casefold()) for p in self.reserved_collisions):return 'react_reserved_asset_collision'
                    profile="react" if react_candidate else "browser-esm"
                    mode="fixed-react-client-stdin" if react_candidate else "fixed-browser-esm-client"
                    made,generated,receipt=compile_react(entry,self.raw,exists=self.files.__contains__,
                                                         registry_fetch=registry_fetch,profile=profile)
                    if not isinstance(receipt,dict) or receipt.get("mode")!=mode or receipt.get("hostExecutedProjectCode") is not False or receipt.get("supportedServer") is not False:return "invalid_offline_browser_client_receipt"
                    refs=receipt.get("vendorFiles") or {}
                    if not isinstance(generated,dict) or not (4 if react_candidate else 0)<=len(generated)<=124 or sum(len(x) for x in generated.values() if isinstance(x,bytes))>6*1024**2 or set(generated)!=set(refs):return "invalid_offline_browser_local_runtime" 
                    for name,buf in generated.items():
                        if plain_candidate and isinstance(name,str) and not name[len(prefix):].startswith(("style-","dependency-")):return "unexpected_framework_runtime_in_plain_esm"
                        if not isinstance(name,str) or not name.startswith(prefix) or not re.fullmatch(r'(?:react-runtime|react|react-dom-client|react-dom|jsx-runtime|(?:style|dependency)-[a-f0-9]{24})\.mjs',name[len(prefix):]) or not isinstance(buf,bytes) or len(buf)>1_100_000 or hashlib.sha256(buf).hexdigest()!=refs[name].get('sha256'):return 'invalid_react_local_runtime'
                    self.generated[entry]=generated
                    from tools.declared_public_image import candidates as exact_public_images
                    # Check size again on the frozen member before reading it.
                    def small_raw(p):
                        info=self.files.get(p)
                        return self.raw(p) if info and 0<info.file_size<=384*1024 else None
                    extras=exact_public_images(entry,page,small_raw,self.files.__contains__)
                    if extras:receipt["declaredPublicImages"]=extras
                else:made,receipt=compile_static(entry,self.raw)
                if not isinstance(made,dict) or not isinstance(receipt,dict) or not 1<=len(made)<=52:return "unsafe_transform_output"
                if any(not isinstance(n,str) or not path_ok(n) or n not in self.files or not isinstance(b,bytes) or len(b)>3_000_000 for n,b in made.items()):return "unsafe_transform_output"
                self.virtual[entry]=made;self.build_receipts[entry]=receipt
            except (ImportError,ValueError,OSError,TimeoutError,subprocess.SubprocessError) as exc:
                msg=str(exc)
                provenance=getattr(exc,'blockAt',None)
                if isinstance(provenance,dict):
                    safe={}
                    for k in ('importer','requested'):
                        v=provenance.get(k)
                        if isinstance(v,str) and 0<len(v)<=145 and re.fullmatch(r'[@a-zA-Z0-9_./ -]+',v) and not SECRET.search(v):
                            safe[k]=v
                    if safe:self.build_failures[entry]=safe
                return ("offline_typescript_"+msg[:72]) if re.fullmatch(r'[a-z_0-9 -]{1,72}',msg) else "offline_typescript_not_supported"
        for source in h.refs[:60]:
            try:
                ref = urlsplit(source)
            except ValueError:
                return "unsupported_script_reference"
            if ref.scheme or ref.netloc:
                if declared_display_blocked(source):continue
                return "external_script_required"
            rel = referenced_path(entry,ref.path)
            if self.route_asset(entry, rel) is None:
                return "unbuilt_or_missing_script"
        from tools.module_preflight import preflight
        def archive_module(rel):
            p=self.route_asset(entry,rel)
            return self.read(p,entry) if p else None
        result=preflight(self.read(entry,entry),archive_module,entry=entry,cloudflare_scripts=cloudflare_scripts)
        self.module_preflights[entry]=result["receipt"]
        return result["reason"]


# Only trusted, fixed observation code; page-authored selectors/commands never reach Python.
AUTH_JS = """
() => Array.from(document.querySelectorAll('input,form')).some(e => {
  const s=getComputedStyle(e);
  if(!e.getClientRects().length || s.visibility!=='visible' || e.closest('[inert],[aria-hidden=true]')) return false;
  const hints=[e.type,e.autocomplete,e.getAttribute('action'),e.getAttribute('aria-label'),e.id,e.name].join(' ');
  return /password|one-time-code|user(name|id)|webauthn|login|sign.?in|register|oauth|credit.?card/i.test(hints);
})
"""
SECRET_JS = """
() => (document.body?.innerText || '').slice(0,180000) + ' ' +
  Array.from(document.querySelectorAll('input,textarea,[contenteditable]')).slice(0,200)
    .map(e=>String(e.value || e.innerText || '').slice(0,400)).join(' ')
"""
from tools.native_action_scope import SCOPE_JS

CONTROLS_JS = """
(nodes) => {
const scopes=(
""" + SCOPE_JS + """\n)(nodes.slice(0,140));
return nodes.slice(0,140).map((e,i)=>{
  const r=e.getBoundingClientRect(), s=getComputedStyle(e), b=document.elementFromPoint(r.x+r.width/2,r.y+r.height/2);
  if(e.disabled || e.readOnly || e.closest('[inert],[aria-hidden=true],[aria-disabled=true],a[href]') ||
      s.visibility!=='visible' || Number(s.opacity)<.75 || !e.contains(b) ||
      r.x<0 || r.y<0 || r.width<10 || r.height<10 || r.right>innerWidth || r.bottom>innerHeight) return null;
  const group=e.parentElement?.closest('[role=listbox],[role=radiogroup]'), opt=group && e.parentElement===group && !group.closest('form') && !e.querySelector('input,textarea,button,a[href],select,iframe') && !e.matches('input,textarea,select,a[href],iframe') && String(e.innerText||'').trim().length<=55;
  const groups=Array.from(document.querySelectorAll('[role=listbox],[role=radiogroup]'));
  const landmark=e.closest('header,nav,main,aside,footer,article,section,[role=banner],[role=navigation],[role=main],[role=region],[role=dialog],[role=toolbar]');
  const shell=!!landmark&&(landmark.matches('header,[role=banner],nav,[role=navigation]'))&&!landmark.closest('main,article,aside,[role=main]');
  const frm=e.form||e.closest('form');const localForm=!!frm&&!frm.getAttribute('action')&&!frm.getAttribute('target')&&!frm.querySelector('input[type=password],input[type=email],input[type=tel],input[type=file],input[autocomplete*=password]');
  return {i,scopeKey:scopes[i]||'',role:e.getAttribute('role')||'',localForm, shellDisplay: shell && !e.hasAttribute('aria-controls') && !e.hasAttribute('data-target') ? (e.getAttribute('aria-label')||'').slice(0,65) : '', choiceGroup:opt?groups.indexOf(group):-1, choiceLabel:opt?(group.getAttribute('aria-label')||''):'', choiceActive:opt&&(e.getAttribute('aria-selected')==='true'||e.getAttribute('aria-checked')==='true'||Array.from(e.classList).some(n=>/^(?:active|selected|chosen|current)(?:$|[-_])|[-_](?:active|selected)$/.test(n))), tag:e.tagName.toLowerCase(), type:e.type||'', inputmode:e.inputMode||'', pattern:e.getAttribute('pattern')||'', placeholder:e.getAttribute('placeholder')||'', form:!!e.form || !!e.closest('form'),
    id:e.id || '', label:[e.getAttribute('aria-label'),e.labels?.[0]?.innerText,
      e.innerText,e.getAttribute('title'),e.getAttribute('placeholder'),e.type==='button'?e.value:e.type==='file'&&e.accept?'Local file ('+String(e.accept).slice(0,45)+')':'']
        .find(x=>x && x.trim())?.slice(0,90) || '',
    hint:[e.name,e.autocomplete,e.id,e.placeholder].join(' ').slice(0,140),
    accept:e.getAttribute('accept')||'', checked:!!e.checked, value:String(e.value||'').slice(0,80),
    opts:Array.from(e.options||[]).slice(0,14).map((o,i)=>({i,disabled:o.disabled||o.hidden,selected:o.selected,
      label:(o.label||'').slice(0,90),value:(o.value||'').slice(0,90)})),
    min:e.min||'', max:e.max||'', box:[r.x,r.y,r.width,r.height]};
}).filter(Boolean)
}
"""
TEXT_JS = """
() => {
  const out=[];
  const tree=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT);
  for(let i=0,n;i<3600 && out.length<300 && (n=tree.nextNode());i++){
    const t=n.textContent.replace(/\\s+/g,' ').trim(), e=n.parentElement;
    if(!e||!t||t.length>240||e.closest('button,textarea,input,select,script,style,template,nav,menu,header,footer,[role=menu],[role=menubar],[role=tooltip],[role=dialog],[role=navigation],[role=alert],.toast,.snackbar,[aria-hidden=true],[contenteditable],[role=button]'))continue;
    const r=document.createRange();r.selectNodeContents(n);
    const b=r.getBoundingClientRect();
    if(b.width<3||b.height<3||b.y<0||b.x<0||b.bottom>innerHeight||b.right>innerWidth)continue;
    const s=getComputedStyle(e);
    if(s.visibility!=='visible' || Number(s.opacity)<.5 || Number(s.fontSize?.replace('px',''))<9 || !e.contains(document.elementFromPoint(b.x+b.width/2,b.y+b.height/2)))continue;
    out.push([t,[b.x,b.y,b.width,b.height]]);
  }
  return out;
}
"""


NATIVE_ENTER=re.compile(r"(?:press|hit|type[, ]+(?:then|and))\s+(?:the\s+)?enter\b|回车(?:确认|添加|提交|保存)?",re.I)
def option_ok(row,value):
    label=row.get('label','')
    return (type(row.get('choiceGroup')) is int and row['choiceGroup']>=0 and value==label and 0<len(label)<=55 and
            not row.get('form') and not row.get('choiceActive') and not DENY.search(label+' '+row.get('choiceLabel','')) and not SECRET.search(label))
WORKFLOW_SCOPE=re.compile(r"(?:form|target|region|cluster|choice):[0-9]{1,4}(?:/[0-9]{1,4}){0,15}\Z")


def workflow_scope(value):
    return isinstance(value,str) and bool(WORKFLOW_SCOPE.fullmatch(value))


def bound_combination(plan,*,basis=None):
    if len(plan)<2:return None
    scopes=[p["row"].get("scopeKey") for p in plan]
    scope=scopes[0]
    if (not workflow_scope(scope) or any(q!=scope for q in scopes) or
        basis is not None and not scope.startswith(basis+":")):return None
    views=[p["row"].get("i") for p in plan]
    if any(type(i) is not int for i in views) or len(set(views))!=len(views):return None
    return [dict(p,workflowScope=scope) for p in plan]


def scoped_click_plans(fill,clicks):
    # A visible safe button is not a commit for every editable field on the page.
    out=[]
    for click in clicks[:8]:
        compatible=[f for f in fill if bound_combination(f+click)]
        if len(compatible)>=2:
            paired=bound_combination(compatible[0]+compatible[1]+click)
            if paired:out.append(paired)
        out.extend(p for f in compatible[:2] if (p:=bound_combination(f+click)))
        if len(out)>=6:break
    return out[:6]


def paired_choice(rows,fill):
    # Two declared listboxes with a shared vocabulary frequently describe a source and destination.
    # Do not guess units, categories or formulas. A configured state must still produce a true native result.
    groups={}
    for r in rows:
        g=r.get('choiceGroup',-1)
        if isinstance(g,int) and g>=0 and r.get('label'):groups.setdefault(g,[]).append(r)
    pairs=[]
    for pos,a in enumerate(groups.values()):
        for b in list(groups.values())[pos+1:]:
            common={r['label'] for r in a}&{r['label'] for r in b}
            shared=a[0].get('scopeKey')
            if len(common)<2 or not workflow_scope(shared) or not shared.startswith('choice:') or any(r.get('scopeKey')!=shared for r in a+b):continue
            used={r['label'] for r in a+b if r.get('choiceActive')}
            # Widgets without aria-selected often default to their first visible option. Do not
            # spend the filming action re-selecting that same idle value on both sides.
            used.update([a[0]['label'],b[0]['label']])
            dest=next((r for r in b if option_ok(r,r['label']) and r['label'] in common-used),None)
            if not dest:continue
            numeric=next((v for v in fill if len(v)==1 and v[0]['row'].get('scopeKey')==shared and re.fullmatch(r'-?\d+(?:\.\d+)?',v[0]['value'])),None)
            paired=bound_combination([{'row':dest,'op':'choose','value':dest['label']},numeric[0]],basis='choice') if numeric else None
            if paired:pairs.append(paired)
    return pairs[:1]

def form_facts(page):
    from tools.local_form_scene import FORM_FACTS_JS
    return page.locator(SELECT).evaluate_all(FORM_FACTS_JS)


def inventory_snapshot(states):
    found=[x.get("inventory") for x in states if isinstance(x,dict) and x.get("kind")=="inventory-collector"]
    return found[0] if len(found)==1 and isinstance(found[0],dict) else {"cards":[],"complete":False}


def local_inventory_plans(page,rows=None,variant=0):
    from tools import local_collection_cluster as C
    if rows is None:rows=page.locator(SELECT).evaluate_all(CONTROLS_JS)
    return C.plans(rows,C.observe(page,SELECT),variant)


QUANTITY_PLUS=re.compile(r"^(?:\+|\+1|increment(?: stock| quantity)?|increase(?: stock| quantity)?|add one(?: unit)?|tambah(?: stok| jumlah)?|sumar(?: unidad)?|agregar unidad|增加库存|增加数量|加一|\+\s*1)$",re.I)


def inventory_quantity_plans(page,rows,observations=None,source=None):
    from tools import inventory_native_proof as I
    if observations is None:observations=page.evaluate(I.OBSERVE_JS)
    if not isinstance(observations,dict) or observations.get("complete") is not True:return []
    choices=[]
    for card in observations.get("cards",[])[:5]:
        if not isinstance(card,dict) or not isinstance(card.get("code"),str):continue
        code=card["code"];name=card.get("name");n=card.get("count")
        if I.SAMPLES.get(code)!=name or type(n) is not int or not 0<=n<9999 or (source and source.get("sampleCode")!=code):continue
        box=card.get("box")
        if not isinstance(box,list) or len(box)!=4:continue
        x,y,w,h=box
        owned=[]
        for r in rows:
            q=r.get("box")
            if (r.get("tag")!="button" or r.get("form") or not isinstance(q,list) or len(q)!=4 or
                not QUANTITY_PLUS.fullmatch(str(r.get("label","")).strip()) or DENY.search(r.get("hint",""))):
                continue
            qx,qy,qw,qh=q
            if x-2<=qx<qx+qw<=x+w+2 and y-2<=qy<qy+qh<=y+h+2:owned.append(r)
        if len(owned)==1:
            owner=dict(owned[0],inventoryQuantity={"op":"quantity","code":code,"name":name,"before":n,"after":n+1})
            choices.append([{"row":owner,"op":"click","value":""}])
    return choices if len(choices)==1 else []


def inventory_intent(plan):
    from tools import local_collection_cluster as C
    if not plan:return None
    if len(plan)==1 and plan[0].get("op")=="click" and not plan[0].get("value"):
        q=plan[0].get("row",{}).get("inventoryQuantity")
        if isinstance(q,dict):return q
    return C.intent(plan)


def inventory_actions(plan):
    return any(x.get("row",{}).get("collectionKey") or x.get("row",{}).get("inventoryQuantity") for x in plan)


def authorize_inventory_step(page,row,op,value,replay):
    from tools import local_collection_cluster as C
    if replay.get("collectionKey"):
        facts=[f for f in C.observe(page,SELECT) if f.get("key")==replay["collectionKey"]]
        pinned=dict(row,collectionKey=replay["collectionKey"],collectionSlot=replay.get("collectionSlot"),
                    collectionVariant=replay.get("collectionVariant"))
        if len(facts)!=1 or not C.allowed_live(facts[0],pinned,op,value,commit=(op=="click")):
            raise Rejection("action","collection_cluster_not_the_same_native_owner_or_not_ready")
        return pinned
    if replay.get("inventoryQuantity"):
        current=inventory_quantity_plans(page,page.locator(SELECT).evaluate_all(CONTROLS_JS))
        if (op!="click" or value or len(current)!=1 or current[0][0]["row"].get("inventoryQuantity")!=replay["inventoryQuantity"] or
            current[0][0]["row"].get("i")!=row.get("i")):
            raise Rejection("action","inventory_quantity_not_same_native_object_control")
        return dict(row,inventoryQuantity=replay["inventoryQuantity"])
    return row


def inventory_retained(page,plan):
    if not inventory_intent(plan):return None
    try:
        q=inventory_snapshot(page._studio_check_retained_state())
        if q.get("complete") is True:return {"sameOrigin":True,"freshDocument":True,"observation":q}
    except (AttributeError,ValueError):pass
    return None


def native_form_plans(page,rows=None):
    if rows is None:
        rows=page.locator(SELECT).evaluate_all(CONTROLS_JS)
    if not any(row.get("form") for row in rows):return []
    from tools.local_form_scene import plans as form_plans
    return form_plans(rows,form_facts(page),budget=4)


def authorize_form_step(page,row,op,value):
    from tools.local_form_scene import allowed_live
    if not row.get("formKey") or not row.get("formDomain") or op not in ("fill","click") or SECRET.search(str(value or "")):
        raise Rejection("action","form_not_in_verified_local_native_policy")
    facts=form_facts(page)
    if isinstance(facts,dict):facts=facts.get("forms",[])
    matching=[f for f in facts if isinstance(f,dict) and (f.get("formKey") or f.get("key"))==row.get("formKey")]
    if len(matching)!=1 or not allowed_live(matching[0],row,op,value,commit=(op=="click")):
        raise Rejection("action","form_native_control_or_submit_not_qualified")


def monitor_form_requests(page,enabled):
    """Notice attempted service submission; the existing browser router still blocks it."""
    watched=[]
    def request(req):
        if req.resource_type in ("document","xhr","fetch","websocket") or req.method not in ("GET","HEAD"):
            watched[:] = [True]
    if enabled:page.on("request",request)
    def stop():
        if enabled:page.remove_listener("request",request)
        return bool(watched)
    stop.pending=lambda:bool(watched)
    return stop


def prepared_text_sample(page, html, intercepted):
    """Baseline setup only: clear a strictly verified committed product example."""
    from tools.committed_text_sample import prepare, CommittedSampleRejected
    before_errors=dict(intercepted)
    monitor=monitor_form_requests(page,True)
    try:
        saved=prepare(page,html)
    except CommittedSampleRejected:
        raise Rejection("action","committed_text_baseline_not_verified") from None
    finally:
        attempted_submission=monitor()
    if attempted_submission or any(intercepted.get(k,0)!=before_errors.get(k,0)
                    for k in ("blocked_active_route","blocked_websocket","blocked_popup","blocked_dialog","page_error")):
        raise Rejection("action","committed_text_baseline_attempted_nonlocal_work")
    if saved is not None:
        verify_document(page)
        if (not isinstance(saved,dict) or saved.get("defaultCleared") is not True or
                saved.get("readoutReset") is not True or saved.get("source")!="committed-static-textarea" or
                not isinstance(saved.get("sampleSourceSha256"),str) or
                not re.fullmatch(r"[a-f0-9]{64}",saved["sampleSourceSha256"])):
            raise Rejection("action","committed_text_baseline_receipt_not_verified")
    return saved


def markdown_drop_rows(page):
    try:
        from tools.native_markdown_drop import candidate_rows
    except ImportError:return []
    return candidate_rows(page)

from tools import native_body_only_note as body_note

def available_controls(page):
    drops=markdown_drop_rows(page)
    try:
        from tools.native_board_proof import candidate_rows as board_rows
    except ImportError:boards=[]
    else:boards=board_rows(page)
    surfaces=surface_samples(page)
    rows=demo_inputs.choose_search_seeds(page.locator(SELECT).evaluate_all(CONTROLS_JS),surfaces)
    # Select a genuinely present, repeated field from the data we supplied, not a generic query or header.
    # Only apply this preference when the whole known synthetic dataset actually appeared.
    sample=local_samples.dataset('sample:csv')['rows'][1:]
    for surf in surfaces:
        rr=[str(r.get('text','')).casefold() for r in surf.get('rows',[])]
        if surf.get('kind')!='list' or not all(any(all(re.search(r'(?<!\w)'+re.escape(v.lower())+r'(?!\w)',r) for v in line) for r in rr) for line in sample):continue
        terms={v for line in sample for v in line if len(v)>=3 and v.isalpha()}
        term=next((v for v in sorted(terms) if 1<sum(v in line for line in sample)<len(sample)),'')
        if term:
            for row in rows:
                if row.get('type') in ('text','search') and re.search(r'\b(?:search|find|filter)\b|搜索|筛选|过滤',row['label'],re.I):row['searchSeed']=term
        break
    pickers=[dict(r,i=10000+r["pickerIndex"],value="",opts=[]) for r in local_samples.picker_candidates(page)]
    try:
        from tools.ink_surface import candidate_rows
        ink=candidate_rows(page)
    except ImportError:ink=[]
    if any(r.get("form") for r in rows):
        from tools.local_form_scene import bind,_forms,_form_domain
        forms=form_facts(page)
        rows=bind(rows,forms)
        domains={f["key"]:_form_domain([r for r in rows if r.get("formKey")==f["key"]],f) for f in _forms(forms)}
        rows=[dict(r,formDomain=domains[r["formKey"]]) if domains.get(r.get("formKey")) else r for r in rows]
    editors=[x for x in surfaces if x.get("kind")=="markup-editor"]
    for row in rows:
        if row.get("tag")!="textarea" or row.get("form"):continue
        peers=[x for x in editors if isinstance(x.get("box"),list) and len(x["box"])==4 and
               max(abs(a-b) for a,b in zip(x["box"],row["box"]))<=2]
        if len(peers)==1:
            editor=peers[0]
            row["markupId"]=editor["id"]
            if editor.get("basis")=="paired-live-preview":
                row.update(markupBasis=editor["basis"],markupPreviewId=editor.get("previewId"))
    from tools.native_timer_proof import candidate_rows as timer_rows
    timers=timer_rows(page)
    # Let the time-based proof own these controls rather than accepting any
    # ordinary click as evidence that the clock changed or was paused.
    if timers:
        rows=[r for r in rows if not any(
            r.get('label','').casefold()==t['label'].casefold()
            and max(abs(a-b) for a,b in zip(r['box'],t['box']))<=2 for t in timers)]
    raster=[x for x in surfaces if x.get("kind") in ("native-raster","native-raster-empty")]
    rasters=[]
    if len(raster)==1:
        from tools.local_image_sample import candidate_rows as image_pickers
        key=raster[0]["key"]
        rasters=[dict(t,rasterKey=key,rasterRole="import") for t in image_pickers(page)]
        if raster[0]["kind"]=="native-raster":
            from tools.native_raster_range import candidate_rows as raster_ranges
            gray=[r for r in rows if r.get("tag")=="input" and r.get("type")=="checkbox" and
                  not r.get("form") and not r.get("checked") and re.fullmatch(r"gr[ae]yscale",r["label"].strip(),re.I)]
            ranges=raster_ranges(page)
            if len(gray)+len(ranges)==1:
                if gray:gray[0].update(rasterKey=key,rasterRole="grayscale")
                else:rasters.append(dict(ranges[0],rasterKey=key,rasterRole="grayscale",hint=""))
            levels=raster_ranges(page,mode="brightness")
            if len(levels)==1:
                rasters.append(dict(levels[0],rasterKey=key,rasterRole="brightness",hint=""))
    from tools.native_quiz_proof import candidate_rows as quiz_rows
    quizzes=quiz_rows(page)
    if quizzes:
        used_ids={q.get("id") for q in quizzes if q.get("id")}
        current_quiz=any(q.get("quizPhase")=="quiz:choose" for q in quizzes)
        rows=[r for r in rows if not (r.get("id") in used_ids or current_quiz and r.get("type")=="radio")]
    from tools.native_calendar_scene import candidate_rows as calendar_rows
    calendars=calendar_rows(page)
    from tools.native_markdown_editor import candidate_rows as native_editor_rows
    native_editors=native_editor_rows(page)
    from tools.native_markup_workspace import candidate_rows as workspace_rows
    workspaces=workspace_rows(page)
    if workspaces:
        # We have a native local draft route; do not guess unrelated file
        # formats for generic picker labels on that same welcome screen.
        pickers=[]
    from tools import native_numeric_panel as NP
    numeric_facts=page.evaluate(NP.OBSERVE_JS)
    recipes=NP.plans(numeric_facts)
    numeric=[recipes[0][0]["row"]] if recipes else []
    if numeric:
        binding=NP.binding(numeric_facts,numeric[0])
        handled=[binding["button"]["box"],*(f["box"] for f in binding["fields"])]
        rows=[r for r in rows if not (len(r.get("box",[]))==4 and any(
            max(abs(a-b) for a,b in zip(r["box"],q))<=2 for q in handled))]
    from tools.native_pixel_grid import candidate_rows as pixel_rows
    pixels=pixel_rows(page)
    if pixels:
        ink=[i for i in ink if not any(max(abs(a-b) for a,b in zip(i["box"],p["box"]))<=4 for p in pixels)]
    from tools.native_local_tabs import candidate_rows as local_tabs
    from tools.native_dated_form import candidate_rows as dated_forms
    date_actions=dated_forms(page)
    routes=local_tabs(page)
    from tools.native_interval_action import candidate_rows as intervals
    jobs=[dict(r,hint="") for r in intervals(page)]
    from tools.native_palette_action import candidate_rows as known_palettes
    jobs += [dict(r,hint="") for r in known_palettes(page)]
    jobs += empty_palette.candidate_rows(page)+fragment_palette.candidate_rows(page)+gradient_position.candidate_rows(page)+empty_markdown.candidate_rows(page)+task_lanes.candidate_rows(page)+fixed_task.candidates(page)+categorized_note.candidate_rows(page)
    from tools.live_numeric_action import candidate_rows as live_calculators
    jobs += [dict(r,hint="") for r in live_calculators(page)]
    from tools.live_text_action import candidate_rows as live_converters
    jobs += [dict(r,hint="") for r in live_converters(page)]
    from tools.text_metrics_action import candidate_rows as local_metrics
    jobs += [dict(r,hint="") for r in local_metrics(page)]
    from tools.data_reduction_action import candidate_rows as clean_tables
    jobs += [dict(r,hint="") for r in clean_tables(page)]
    from tools.native_shadow_action import candidate_rows as shadow_rows
    jobs += [dict(r,hint="") for r in shadow_rows(page)]
    from tools.native_collection_filter_action import candidate_rows as native_filter_rows
    jobs += [dict(r,hint="") for r in native_filter_rows(page)]
    from tools.native_merge_grid_proof import candidate_rows as merge_grid_rows
    jobs += merge_grid_rows(page)
    from tools.native_table_sort_proof import candidate_rows as table_sort_rows
    jobs += table_sort_rows(page)
    from tools.native_typing_completion import candidate_rows as typing_rows
    from tools.native_typing_proof import context_field as typing_field
    typing=typing_rows(page)
    field=typing_field(page) if not typing else typing[0]
    if field:
        # Ordinary fill can only echo the prompt or start a timer. It is never a
        # fallback for an identified practice field without terminal evidence.
        rows=[r for r in rows if not (r.get('tag') in ('textarea','input') and len(r.get('box',[]))==4
                                    and max(abs(a-b) for a,b in zip(r['box'],field['box']))<=2)]
    jobs += typing
    from tools.native_document_title import candidates as document_title_rows
    from tools.native_rich_heading import candidates as rich_heading_rows
    jobs += document_title_rows(page)+rich_heading_rows(page)
    from tools.native_keypad import candidate_rows as keypad_rows
    jobs += keypad_rows(page)+calculation_history.candidate_rows(page)
    from tools.native_svg_series import candidate_rows as svg_series_rows
    series=svg_series_rows(page)
    if series:
        rows=[r for r in rows if not any(c.get("id") and c.get("id")==r.get("id") for c in series)]
        jobs += [dict(c,hint="") for c in series]
    from tools.nested_article_action import candidates as nested_article_rows
    jobs += nested_article_rows(page)
    sample=getattr(page,"_studio_committed_sort_example",None)
    if sample:
        from tools.committed_sort_import_action import candidate_rows as sort_import_rows
        jobs += sort_import_rows(page,sample)
    jobs+=saved_document.candidate_rows(page)+note_collection.candidate_rows(page)+note_sidebar.candidate_rows(page)+body_note.candidate_rows(page)
    pair=paired_table.candidate_rows(page)
    if pair:
        # A verified two-input binding supersedes unpaired generic file imports.
        pickers=[]
        jobs+=pair
    return rows+pickers+ink+drops+boards+timers+rasters+quizzes+calendars+native_editors+numeric+routes+date_actions+pixels+jobs+workspaces

def actual_locator(page,row):
    if row.get("nestedArticleKey") or row.get("pairedTableKey") or row.get("savedDocumentKey") or row.get("noteCollectionKey") or row.get("calculationHistoryKey") or row.get("noteSidebarKey") or row.get("bodyNoteScope"):return None
    if row.get("gradientPositionKey") or row.get("fragmentPaletteKey") or row.get("emptyPaletteKey") or row.get("svgKey") or row.get("workspaceKey") or row.get("rasterRangeKey") or row.get("keypadKey") or row.get("richHeadingKey") or row.get("documentTitleKey") or row.get("typingKey") or row.get("inkKey") or row.get("dropKey") or row.get("boardKey") or row.get("timerKey") or row.get("quizKey") or row.get("calendarKey") or row.get("markupKey") or row.get("imagePicker") or row.get("numericPanelKey") or row.get("localTabKey") or row.get("datedFormKey") or row.get("pixelGridKey") or row.get("intervalChartKey") or row.get("paletteKey") or row.get("liveNumericKey") or row.get("liveTextKey") or row.get("textMetricsKey") or row.get("dataReductionKey") or row.get("shadowKey") or row.get("filterKey") or row.get("mergeGridKey") or row.get("tableSortKey") or row.get("sortImportKey"):return None
    try:return local_samples.picker_locator(page,row) if row.get("samplePicker") else page.locator(SELECT).nth(row["i"])
    except local_samples.Rejected:raise Rejection("action","visible_sample_target_no_longer_matches") from None

def prepare_markup_workspace(page,row):
    from tools import native_markup_workspace as M
    verify_document(page)
    watch=monitor_form_requests(page,True)
    try:
        prepared=M.prepare(page,row)
    except M.Rejected as why:
        raise Rejection("action",str(why)) from None
    finally:
        remote=watch()
    if remote:
        raise Rejection("action","local_markup_workspace_attempted_service_or_navigation")
    verify_document(page)
    observed(page)
    return prepared


def workspace_markup_action(page,row,value,*,control):
    from tools import native_markup_workspace as M
    try:return (M.hover if control else M.apply)(page,row,value)
    except M.Rejected as why:raise Rejection("action",str(why)) from None


def numeric_panel_action(page,row,value,*,control):
    from tools.numeric_panel_transport import perform, Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as e:raise Rejection("action",str(e)) from None


def dated_record_action(page,row,value,*,control):
    from tools.native_dated_form import perform
    try:return perform(page,row,value,control=control)
    except (ValueError,RuntimeError):raise Rejection("action","native_dated_form_no_longer_safe_or_valid") from None


def local_tab_action(page,row,value,*,control):
    from tools import native_local_tabs as T
    try:return (T.hover if control else T.apply)(page,row,value)
    except T.TabRejected:raise Rejection("action","bound_local_tab_did_not_stay_in_original_document") from None


def prepare_dated_camera(page, snap):
    from tools.dated_record_flow import anchor_history,Rejected
    try:return anchor_history(page,surface_samples,snap)
    except Rejected as exc:raise Rejection("result",str(exc)) from None


def position_dated_camera(page, anchor, *, return_to_form=False):
    from tools.dated_record_flow import restore_form_view,view_history,Rejected
    try:return (restore_form_view if return_to_form else view_history)(page,anchor)
    except Rejected as exc:raise Rejection("result",str(exc)) from None


def dated_receipt(result,anchor):
    x,y=anchor["formScroll"];u,v=anchor["historyScroll"]
    return dict(result,historyKey=anchor["key"],datedViewportShift=[x-u,y-v])


def prepare_pixel(page,row,probe):
    from tools import native_pixel_grid as GP
    try:
        visible=GP.prepare(page,row,zoom=True,probe=probe)
        if (not isinstance(visible,dict) or visible.get("key")!=row.get("pixelGridKey") or visible.get("size")!=row.get("pixelGridSize") or visible.get("inputKey")!=row.get("pixelGridInputKey")):
            raise ValueError("pixel-grid identity")
        return dict(row,box=visible["box"])
    except (ValueError,RuntimeError):raise Rejection("action","native_pixel_workspace_not_prepared") from None


def pixel_action(page,row,value,*,control):
    from tools import native_pixel_grid as GP
    try:return GP.perform(page,row,value,control=control)
    except (ValueError,RuntimeError):raise Rejection("action","native_pixel_canvas_not_safely_painted") from None


def text_metrics_action(page,row,value,*,control):
    from tools.text_metrics_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        why=str(exc)
        if not re.fullmatch(r"text_metrics_[a-z_]{5,76}",why):why="text_metrics_native_action_not_available"
        raise Rejection("action",why) from None

def live_text_action(page,row,value,*,control):
    from tools.live_text_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        why=str(exc)
        if not re.fullmatch(r"live_text_[a-z_]{5,76}",why):why="live_text_native_action_not_available"
        raise Rejection("action",why) from None
def live_numeric_action(page,row,value,*,control):
    from tools.live_numeric_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        why=str(exc)
        if not re.fullmatch(r"live_numeric_[a-z_]{5,76}",why):why="live_numeric_native_action_not_available"
        raise Rejection("action",why) from None

def palette_action(page,row,value,*,control):
    from tools.native_palette_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        why=str(exc)
        if not re.fullmatch(r"palette_[a-z_]{5,76}",why):why="palette_native_action_not_available"
        raise Rejection("action",why) from None

def interval_action(page,row,value,*,control):
    from tools.native_interval_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        why=str(exc)
        if not re.fullmatch(r"interval_[a-z_]{5,76}",why):why="interval_native_action_not_available"
        raise Rejection("action",why) from None


def data_reduction_action(page,row,probe,*,control):
    from tools.data_reduction_action import perform,Rejected
    try:return perform(page,row,probe,control=control)
    except Rejected as why:raise Rejection('action',str(why)) from None


def native_shadow_action(page,row,value,*,control):
    from tools.native_shadow_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as why:raise Rejection("action",str(why)) from None


def native_filter_action(page,row,value,*,control):
    from tools.native_collection_filter_action import perform,Rejected
    try:return perform(page,row,value,control=control)
    except Rejected as why:raise Rejection("action",str(why)) from None


def table_import_action(page,row,value,*,control):
    from tools.committed_sort_import_action import Rejected, perform
    from tools.committed_sort_sample import PROBES
    sample=getattr(page,"_studio_committed_sort_example",None)
    if value not in PROBES or (sample or {}).get("key")!=value or row.get("sortImportProbe")!=value:
        raise Rejection("action","approved_sort_import_probe_mismatch")
    try:receipt=perform(page,row,sample,control=control)
    except Rejected as why:raise Rejection("action",str(why)) from None
    if not control:page._studio_committed_sort_delivery=receipt
    return receipt


def table_sort_action(page,row,value,*,control):
    from tools.native_table_sort_widgets import Rejected, perform
    try:return perform(page,row,value,control=control)
    except Rejected as why:raise Rejection("action",str(why)) from None


def merge_grid_action(page,row,value,*,control):
    from tools.native_merge_grid_proof import GridRejected, perform
    try:return perform(page,row,value,control=control)
    except GridRejected as why:raise Rejection("action",str(why)) from None


def native_rich_heading_action(page,row,value,*,control):
    from tools.native_rich_heading import INDEX,PROBE,Rejected,perform
    if row.get("i")!=INDEX or value!=PROBE or not row.get("richHeadingKey") or not row.get("richToggleKey"):
        raise Rejection("action","native_rich_heading_not_bound")
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        code=str(exc)
        code=code if re.fullmatch(r"rich_heading_[a-z0-9_]{5,76}",code) else "rich_heading_preview_not_verified"
        raise Rejection("action",code) from None


def native_document_title_action(page,row,value,*,control):
    from tools.native_document_title import INDEX,OP,PROBE,Rejected,perform
    if row.get("i")!=INDEX or value!=PROBE or not row.get("documentTitleKey") or not row.get("titleToggleKey"):
        raise Rejection("action","native_document_title_not_bound")
    try:return perform(page,row,value,control=control)
    except Rejected as exc:
        reason=str(exc)
        reason=reason if re.fullmatch(r"document_title_[a-z0-9_]{5,76}",reason) else "document_title_preview_not_verified"
        raise Rejection("action",reason) from None


def empty_markdown_action(page,row,probe,*,control,checkpoint=None):
    try:return empty_markdown.perform(page,row,probe,control=control,checkpoint=checkpoint)
    except empty_markdown.Rejected as exc:raise Rejection("action",str(exc)) from None


def fragment_palette_action(page,row,probe,*,control,checkpoint=None):
    try:return fragment_palette.perform(page,row,probe,control=control,checkpoint=checkpoint)
    except fragment_palette.Rejected as exc:raise Rejection("action",str(exc)) from None

def empty_palette_action(page,row,probe,*,control,checkpoint=None):
    try:return empty_palette.perform(page,row,probe,control=control,checkpoint=checkpoint)
    except empty_palette.Rejected as exc:raise Rejection("action",str(exc)) from None

def calculation_history_action(page,row,probe,*,control,checkpoint=None):
    try:return calculation_history.perform(page,row,probe,control=control,checkpoint=checkpoint)
    except calculation_history.Rejected as exc:
        why=str(exc)
        if not re.fullmatch(r"calculation_history_[a-z0-9_]{3,70}",why):why="calculation_history_native_action_not_available"
        raise Rejection("action",why) from None


def keypad_action(page,row,value,*,control,checkpoint):
    from tools.native_keypad import perform, Rejected
    try:return perform(page,row,value,control=control,before_commit=checkpoint)
    except (RuntimeError,ValueError) as exc:
        why=str(exc)
        if not re.fullmatch(r"keypad_[a-z0-9_]{3,72}",why):why="keypad_native_action_not_available"
        raise Rejection("action",why) from None


def typing_completion_action(page,row,value,*,control,checkpoint):
    from tools import native_typing_completion as typing
    try:
        fn=typing.hover if control else typing.apply
        info=fn(page,row,value,checkpoint=checkpoint)
        if not isinstance(info,dict) or not isinstance(info.get('at'),(int,float)):
            raise ValueError('missing_native_typing_action_clock')
        return info
    except (RuntimeError,ValueError) as exc:
        code=str(exc)
        if not re.fullmatch(r'(?:native_typing|typing_completion)_[a-z_]{5,70}',code):code='native_typing_action_not_available'
        raise Rejection('action',code) from None


def raster_range_action(page,row,*,control):
    from tools.native_raster_range import perform,Rejected
    try:
        return perform(page,row,control=control,mode="brightness") if row.get("rasterRole")=="brightness" else perform(page,row,control=control)
    except Rejected as exc:raise Rejection("action",str(exc)) from None


def native_svg_series_action(page,row,probe,*,control):
    from tools.native_svg_series import perform,Rejected
    verify_document(page)
    try:return perform(page,row,probe,control=control)
    except Rejected as exc:raise Rejection("action",exc.code) from None


def save_document_action(page,row,probe,*,control,checkpoint):
    if probe!=saved_document.PROBE:
        raise Rejection("action","saved_document_probe_not_allowed")
    try:return saved_document.perform(page,row,control=control,checkpoint=checkpoint)
    except saved_document.Rejected as e:raise Rejection("action",str(e)) from None


def note_sidebar_action(page,row,probe,*,control,checkpoint=None):
    if probe!=note_sidebar.PROBE:
        raise Rejection("action","note_sidebar_probe_not_allowed")
    try:return note_sidebar.perform_one(page,row,control=control,checkpoint=checkpoint)
    except note_sidebar.Rejected as e:raise Rejection("action",str(e)) from None


def check_note_sidebar(page,receipt,checkpoint):
    result=note_sidebar.retained(page,receipt,checkpoint=checkpoint)
    if result is None:
        raise Rejection("result","note_sidebar_full_body_not_read_back_after_original_page_reopened")
    return result


def add_note_action(page,row,probe,*,control,checkpoint=None):
    if probe!=note_collection.PROBE:
        raise Rejection("action","note_collection_probe_not_allowed")
    try:return note_collection.perform_one(page,row,control=control,checkpoint=checkpoint)
    except note_collection.Rejected as e:raise Rejection("action",str(e)) from None


def body_note_action(page,row,probe,*,control,checkpoint=None):
    if probe!=body_note.PROBE:raise Rejection("action","body_note_probe_not_allowed")
    try:return body_note.perform_one(page,row,control=control,checkpoint=checkpoint)
    except body_note.Rejected as e:raise Rejection("action",str(e)) from None


def check_body_note(page,receipt):
    got=body_note.retained(page,receipt)
    if not got:raise Rejection("result","body_note_same_document_not_retained")
    return got


def check_note_collection(page,receipt):
    result=note_collection.retained(page,receipt)
    if result is None:
        raise Rejection("result","note_card_not_confirmed_after_original_page_reopened")
    return result


def check_saved_document(page,receipt):
    result=saved_document.retained(page,receipt)
    if not isinstance(result,dict):
        raise Rejection("result","saved_document_not_confirmed_after_original_page_reopened")
    return result


def paired_table_action(page,row,probe,*,control,checkpoint):
    if probe not in paired_table.PROBES:
        raise Rejection("action","paired_table_probe_not_allowed")
    try:return paired_table.perform(page,row,control=control,checkpoint=checkpoint,probe=probe)
    except paired_table.Rejected as e:raise Rejection("action",str(e)) from None


def hover_action(page,row,el,op,value):
    if op=="svg_series":return native_svg_series_action(page,row,value,control=True)
    if op=="workspace_markup":return workspace_markup_action(page,row,value,control=True)
    if op=="table_import_step":return table_import_action(page,row,value,control=True)
    if op=="table_sort_step":return table_sort_action(page,row,value,control=True)
    if op=="merge_grid_step":return merge_grid_action(page,row,value,control=True)
    if op=="filter_step":return native_filter_action(page,row,value,control=True)
    if op=="shadow_step":return native_shadow_action(page,row,value,control=True)
    if op=="data_reduction":return data_reduction_action(page,row,value,control=True)
    if op=="choose_sample" and value=="sample:csv-dedup":
        from tools.data_reduction_action import import_control,Rejected
        stamp=page.evaluate('performance.timeOrigin');url=page.url
        el.hover(timeout=1200)
        try:return import_control(page,url,stamp)
        except Rejected as why:raise Rejection('action',str(why)) from None
    if op=="text_metrics_step":return text_metrics_action(page,row,value,control=True)
    if op=="live_text_step":return live_text_action(page,row,value,control=True)
    if op=="live_numeric_step":return live_numeric_action(page,row,value,control=True)
    if op=="palette_step":return palette_action(page,row,value,control=True)
    if op=="interval_task":return interval_action(page,row,value,control=True)
    if op=="pixel_grid":return pixel_action(page,row,value,control=True)
    if op=="dated_record":return dated_record_action(page,row,value,control=True)
    if op=="local_tab":return local_tab_action(page,row,value,control=True)
    if op=="numeric_panel":return numeric_panel_action(page,row,value,control=True)
    if op=="fill_native_markup":
        from tools import native_markdown_editor as M
        try:return M.hover(page,row,value)
        except (RuntimeError,ValueError):raise Rejection("action","native_markdown_editor_control_not_available") from None
    if op=="calendar_step":
        from tools import native_calendar_scene as C
        try:return C.hover(page,row,value)
        except (RuntimeError,ValueError):raise Rejection("action","native_calendar_control_not_available") from None
    if op=="quiz_step":
        from tools import native_quiz_proof as Q
        try:return Q.hover(page,row,value)
        except (RuntimeError,ValueError):raise Rejection("action","native_quiz_control_not_available") from None
    if op=="raster_scene" and value=="raster:import":
        from tools import local_image_sample as R
        try:return R.hover_sample(page,row,R.KEY)
        except R.Rejected as exc:raise Rejection("action",str(exc)) from None
    if op=="raster_scene":
        if value in ("raster:grayscale","raster:brightness") and value=="raster:"+str(row.get("rasterRole")) and row.get("rasterRangeKey"):
            return raster_range_action(page,row,control=True)
        if value!="raster:grayscale" or row.get("rasterRole")!="grayscale" or not el or el.is_checked():
            raise Rejection("action","native_grayscale_control_not_available")
        return el.hover(timeout=1500)
    if op=="timer_transport":
        from tools import native_timer_proof as T
        try:return T.hover(page,row,value)
        except T.TimerRejected:raise Rejection("action","native_timer_target_changed") from None
    if op=="board_play":
        from tools import native_board_proof as B
        try:return B.hover(page,row,value)
        except (RuntimeError,ValueError):raise Rejection("action","native_board_hover_not_available") from None
    if op=="drop_markup":
        from tools import native_markdown_drop as D
        try:return D.hover_drop(page,row,value)
        except (RuntimeError,ValueError):raise Rejection("action","markdown_drop_target_no_longer_safe") from None
    if op=="ink":
        from tools import ink_surface
        try:return ink_surface.hover_ink(page,row,value)
        except (RuntimeError,ValueError):raise Rejection("action","drawing_target_no_longer_safe") from None
    el.hover(timeout=1500)
    return el.focus() if row.get("samplePicker") else el.focus(timeout=1200)


def apply_action(page,row,el,op,probe):
    if op=="svg_series":return native_svg_series_action(page,row,probe,control=False)
    if op=="workspace_markup":return workspace_markup_action(page,row,probe,control=False)
    if op=="table_import_step":return table_import_action(page,row,probe,control=False)
    if op=="table_sort_step":return table_sort_action(page,row,probe,control=False)
    if op=="merge_grid_step":return merge_grid_action(page,row,probe,control=False)
    if op=="filter_step":return native_filter_action(page,row,probe,control=False)
    if op=="shadow_step":return native_shadow_action(page,row,probe,control=False)
    if op=="data_reduction":return data_reduction_action(page,row,probe,control=False)
    if op=="text_metrics_step":return text_metrics_action(page,row,probe,control=False)
    if op=="live_text_step":return live_text_action(page,row,probe,control=False)
    if op=="live_numeric_step":return live_numeric_action(page,row,probe,control=False)
    if op=="palette_step":return palette_action(page,row,probe,control=False)
    if op=="interval_task":return interval_action(page,row,probe,control=False)
    if op=="pixel_grid":return pixel_action(page,row,probe,control=False)
    if op=="dated_record":return dated_record_action(page,row,probe,control=False)
    if op=="local_tab":return local_tab_action(page,row,probe,control=False)
    if op=="numeric_panel":return numeric_panel_action(page,row,probe,control=False)
    if op=="fill_native_markup":
        from tools import native_markdown_editor as M
        try:return M.apply(page,row,probe)
        except (RuntimeError,ValueError):raise Rejection("action","native_markdown_editor_control_not_available") from None
    if op=="calendar_step":
        from tools import native_calendar_scene as C
        try:return C.apply(page,row,probe)
        except (RuntimeError,ValueError):raise Rejection("action","native_calendar_control_not_available") from None
    if op=="quiz_step":
        from tools import native_quiz_proof as Q
        try:return Q.apply(page,row,probe)
        except (RuntimeError,ValueError):raise Rejection("action","native_quiz_control_not_available") from None
    if op=="raster_scene" and probe=="raster:import":
        from tools import local_image_sample as R
        try:receipt=R.apply_sample(page,row,R.KEY)
        except R.Rejected as exc:raise Rejection("action",str(exc)) from None
        if receipt.get("delivery")!="trusted-native-filechooser" or receipt.get("sha256")!=R.SHA256:
            raise Rejection("action","native_raster_file_association_not_verified")
        return dict(nativeChooser=True,sha256=receipt["sha256"],sample=R.KEY,delivery=receipt["delivery"])
    if op=="raster_scene":
        if probe in ("raster:grayscale","raster:brightness") and probe=="raster:"+str(row.get("rasterRole")) and row.get("rasterRangeKey"):
            return raster_range_action(page,row,control=False)
        if (probe!="raster:grayscale" or not row.get("rasterKey") or row.get("rasterRole")!="grayscale"
                or row.get("form") or row.get("tag")!="input" or row.get("type")!="checkbox" or not el or
                not re.fullmatch(r"gr[ae]yscale",row["label"].strip(),re.I) or el.is_checked()):
            raise Rejection("action","native_grayscale_control_not_available")
        el.click(timeout=1500)
        if not el.is_checked(timeout=1200):
            raise Rejection("action","native_grayscale_did_not_engage")
        return None
    if op=="timer_transport":
        from tools import native_timer_proof as T
        try:return T.apply(page,row,probe)
        except T.TimerRejected:raise Rejection("action","native_timer_target_changed") from None
    if op=="board_play":
        from tools import native_board_proof as B
        try:return B.apply(page,row,probe)
        except (RuntimeError,ValueError):raise Rejection("action","native_board_action_not_available") from None
    if op=="drop_markup":
        from tools import native_markdown_drop as D
        spool=os.environ.get("TEMP")
        if not spool:raise Rejection("action","markdown_drop_scratch_not_owned")
        try:return D.apply_drop(page,row,probe,Path(spool))
        except (RuntimeError,ValueError) as exc:
            code=str(exc) if isinstance(exc,D.DropRejected) else ""
            raise Rejection("action",code if re.fullmatch(r"[a-z][a-z0-9_]{5,81}",code) else "native_markdown_drop_not_verified") from None
    if op=="ink":
        from tools import ink_surface
        try:return ink_surface.apply_ink(page,row,probe)
        except (RuntimeError,ValueError):raise Rejection("action","drawing_target_no_longer_safe") from None
    if op=="fill_markup":
        from tools import markup_proof as M
        if not row.get("markupId") or probe not in M.samples_for(row):
            raise Rejection("action","markup_editor_not_explicitly_identified")
        editors=M.candidates(page)
        current=[x for x in editors if x.get("id")==row["markupId"]]
        if (len(current)!=1 or current[0].get("basis")!=row.get("markupBasis")
                or current[0].get("previewId")!=row.get("markupPreviewId")):
            raise Rejection("action","markup_editor_or_rendered_region_identity_changed")
        text=M.sample_text(probe)
        el.fill(text,timeout=1700)
        if el.input_value(timeout=900)!=text:raise Rejection("action","native_markup_sample_not_accepted")
        return None
    if op not in ("choose_sample","paste_sample"):return apply_checked(el,op,probe)
    try:return local_samples.apply_sample(page,row,op,probe)
    except local_samples.Rejected:raise Rejection("action","builtin_sample_not_accepted_by_visible_control") from None

def decorative_shell_display(row):
    """Only screen-theme toggles with reliable native app-chrome semantics."""
    if not isinstance(row,dict) or row.get("form") or row.get("tag")!="button":return False
    code=row.get("shellDisplay")
    label=row.get("label")
    if not isinstance(code,str) or not isinstance(label,str) or len(code)>65 or len(label)>90:return False
    semantic=" ".join(code.split()).casefold()
    return semantic==" ".join(label.split()).casefold() and bool(SHELL_DISPLAY.fullmatch(semantic))


def plans(rows):
    fill, clicks, selections, changes, commits, samples = [], [], [], [], [], []
    svg_series=[];ink=[];markups=[];workspace_markups=[];boards=[];timers=[];rasters=[];numbers=[];dated=[];pixel=[];interval=[];palette=[];live_number=[];live_text=[];text_metrics=[];data_clean=[];shadow=[];native_filter=[];merge_grid=[];table_sort=[];table_import=[];typing=[];document_title=[];rich_heading=[];keypad=[];calculated=[];empty_palettes=[];fragment_palettes=[];gradient_positions=[];empty_markdowns=[];task_lane_options=[];fixed_task_options=[];categorized_note_options=[]
    from tools.native_quiz_proof import plans as quiz_plans
    quizzes=quiz_plans(rows)
    articles=[]
    from tools.native_calendar_scene import plans as calendar_plans
    calendars=calendar_plans(rows)
    compared=[];saved=[];notes=[];side_notes=[];body_notes=[]
    for c in rows:
        if c.get("form") or c.get("quizKey") or c.get("calendarKey"):continue
        if c.get("bodyNoteScope"):
            body_notes.append([{"row":c,"op":body_note.OP,"value":body_note.PROBE}])
            continue
        if c.get("noteSidebarKey"):
            side_notes.append([{"row":c,"op":note_sidebar.OP,"value":note_sidebar.PROBE}])
            continue
        if c.get("noteCollectionKey"):
            notes.append([{"row":c,"op":note_collection.OP,"value":note_collection.PROBE}])
            continue
        if c.get("savedDocumentKey"):
            saved.append([{"row":c,"op":saved_document.OP,"value":saved_document.PROBE}])
            continue
        if c.get("pairedTableKey"):
            choices=paired_table.PROBES if c.get("pairedTableMode")=="semantic" else (paired_table.PROBE,)
            compared.extend([{"row":c,"op":paired_table.OP,"value":probe}] for probe in choices)
            continue
        if c.get("nestedArticleKey"):
            from tools.nested_article_action import OP,PROBE,allowed
            if allowed(c,PROBE):articles.append([{"row":c,"op":OP,"value":PROBE}])
            continue
        if c.get("svgKey"):
            from tools.native_svg_series import OP,PROBE
            svg_series.append([{"row":c,"op":OP,"value":PROBE}])
            continue
        if c.get("calculationHistoryKey"):
            calculated.extend([{"row":c,"op":calculation_history.OP,"value":probe}] for probe in calculation_history.PROBES)
            continue
        if c.get("keypadKey"):
            from tools.native_keypad import OP,PROBES
            keypad.extend([{"row":c,"op":OP,"value":probe}] for probe in PROBES)
            continue
        if c.get("richHeadingKey"):
            from tools.native_rich_heading import OP,PROBE
            rich_heading.append([{"row":c,"op":OP,"value":PROBE}])
            continue
        if c.get("documentTitleKey"):
            from tools.native_document_title import OP,PROBE
            document_title.append([{"row":c,"op":OP,"value":PROBE}])
            continue
        if c.get("typingKey"):
            from tools.native_typing_completion import OP,PROBE
            if c.get("typingProbe")==PROBE:typing.append([{"row":c,"op":OP,"value":PROBE}])
            continue
        if c.get("sortImportKey"):
            from tools.committed_sort_sample import PROBES
            if c.get("sortImportProbe") in PROBES:
                table_import.append([{"row":c,"op":"table_import_step","value":c["sortImportProbe"]}])
            continue
        if c.get("tableSortKey"):
            from tools.native_table_sort_rules import DIRECTIONS
            if c.get("sortDirection") in DIRECTIONS:
                table_sort.append([{"row":c,"op":"table_sort_step","value":c["sortDirection"]}])
            continue
        if c.get("mergeGridKey"):
            from tools.native_merge_grid_proof import DIRECTIONS
            merge_grid.extend([{"row":c,"op":"merge_grid_step","value":probe}] for probe in DIRECTIONS)
            continue
        if c.get("filterKey"):
            if c.get("filterPhase") in ("filter:first","filter:contrast"):
                native_filter.append([{"row":c,"op":"filter_step","value":c["filterPhase"]}])
            continue
        if c.get("shadowKey"):
            if c.get("shadowPhase") in ("shadow:first","shadow:contrast"):
                shadow.append([{"row":c,"op":"shadow_step","value":c["shadowPhase"]}])
            continue
        if c.get("dataReductionKey"):
            data_clean.append([{"row":c,"op":"data_reduction","value":"deduplicate"}])
            continue
        if c.get("textMetricsKey"):
            if c.get("textMetricsPhase") in ("text-metrics:first","text-metrics:contrast"):
                text_metrics.append([{"row":c,"op":"text_metrics_step","value":c["textMetricsPhase"]}])
            continue
        if c.get("liveTextKey"):
            if c.get("liveTextPhase") in ("live-text:first","live-text:contrast"):
                live_text.append([{"row":c,"op":"live_text_step","value":c["liveTextPhase"]}])
            continue
        if c.get("liveNumericKey"):
            if c.get("liveNumericPhase") in ("live-numeric:first","live-numeric:contrast"):
                live_number.append([{"row":c,"op":"live_numeric_step","value":c["liveNumericPhase"]}])
            continue
        if c.get("gradientPositionKey"):
            gradient_positions.append([{"row":c,"op":gradient_position.OP,"value":gradient_position.PROBE}])
            continue
        if c.get("fragmentPaletteKey"):
            fragment_palettes.append([{"row":c,"op":fragment_palette.OP,"value":fragment_palette.PROBE}])
            continue
        if c.get("emptyPaletteKey"):
            empty_palettes.append([{"row":c,"op":empty_palette.OP,"value":"palette:count-four"}])
            continue
        if c.get("tag")==categorized_note.TAG and c.get("i")==categorized_note.SLOT:
            categorized_note_options.append([{"row":c,"op":categorized_note.OP,"value":categorized_note.PROBE}])
            continue
        if c.get("tag")==fixed_task.TAG and c.get("i")==fixed_task.SLOT:
            fixed_task_options.append([{"row":c,"op":fixed_task.OP,"value":fixed_task.PROBE}])
            continue
        if c.get("tag")==task_lanes.TAG and c.get("i")==task_lanes.SLOT:
            task_lane_options.append([{"row":c,"op":task_lanes.OP,"value":task_lanes.PROBE}])
            continue
        if c.get("tag")==empty_markdown.TAG and c.get("i")==empty_markdown.INDEX:
            empty_markdowns.append([{"row":c,"op":empty_markdown.OP,"value":empty_markdown.PROBE}])
            continue
        if c.get("paletteKey"):
            if c.get("palettePhase") in ("palette:generate","palette:resize"):
                palette.append([{"row":c,"op":"palette_step","value":c["palettePhase"]}])
            continue
        if c.get("intervalChartKey"):
            if c.get("intervalPhase") in ("interval:create","interval:extend"):
                interval.append([{"row":c,"op":"interval_task","value":c["intervalPhase"]}])
            continue
        if c.get("pixelGridKey"):
            pixel.extend([[{"row":c,"op":"pixel_grid","value":v}] for v in ("grid:outline","grid:accent")])
            continue
        if c.get("localTabKey"):continue  # navigation alone never qualifies as an outcome.
        if c.get("datedFormKey"):
            from tools.native_dated_form import PROBES
            dated.extend([[{"row":c,"op":"dated_record","value":v}] for v in PROBES])
            continue
        if c.get("numericPanelKey"):
            from tools.native_numeric_panel import PROBES
            numbers.extend([[{"row":c,"op":"numeric_panel","value":v}] for v in PROBES])
            continue
        if c.get("workspaceKey"):
            from tools.markup_proof import SAMPLES
            workspace_markups.extend([[{"row":c,"op":"workspace_markup","value":v}] for v in SAMPLES])
            continue
        if c.get("markupKey"):
            from tools.markup_proof import SAMPLES
            markups.extend([[{"row":c,"op":"fill_native_markup","value":v}] for v in SAMPLES])
            continue
        if c.get("rasterKey") and c.get("rasterRole") in ("import","grayscale","brightness"):
            rasters.append([{"row":c,"op":"raster_scene","value":"raster:"+c["rasterRole"]}])
            continue
        if c.get("timerKey"):
            value=c.get("timerPhase")
            if value in ("timer:start","timer:pause"):
                timers.append([{"row":c,"op":"timer_transport","value":value}])
            continue
        if c.get("boardKey"):
            value=c.get("boardPhase")
            if value in ("board:reveal","board:turn"):boards.append([{"row":c,"op":"board_play","value":value}])
            continue
        if c.get("dropKey"):
            from tools.markup_proof import SAMPLES
            markups.extend([[{"row":c,"op":"drop_markup","value":probe}] for probe in SAMPLES])
            continue
        text = c["label"].strip()
        if not text or DENY.search(text + " " + c["hint"]) or SECRET.search(text):
            continue
        tag, typ = c["tag"], c["type"]
        if c.get("inkKey"):
            from tools import ink_surface
            ink.extend([[{"row":c,"op":"ink","value":v}] for v in ink_surface.VALUES])
            continue
        if c.get("samplePicker"):
            samples.extend([[{"row":c,"op":"choose_sample","value":s}] for s in c["sampleKeys"][:1]])
            continue
        if c.get("markupId"):
            from tools.markup_proof import samples_for
            for sample in samples_for(c):markups.append([{"row":c,"op":"fill_markup","value":sample}])
            continue
        if keys:=local_samples.text_samples(c):
            samples.append([{"row":c,"op":"paste_sample","value":keys[0]}]);continue
        if tag=="input" and typ=="file":
            for sample in demo_inputs.files_for(c):samples.append([{"row":c,"op":"seedfile","value":sample}])
        elif tag=="input" and typ in ("range","checkbox","radio"):
            if re.search(r'consent|terms|privacy|agree|permission|subscribe|enable account|同意|授权|协议|隐私|订阅',text+' '+c['hint'],re.I):continue
            if typ=="range":
                # One native keyboard action requests a visible meaningful endpoint rather than a sub-pixel nudge.
                range_end=bool(re.search(r'completion|progress|percentage|opacity|intensity|zoom|duration|brightness|scale|length|position|完成|进度|缩放|透明度|亮度|时长|长度',text+' '+c['hint'],re.I))
                at_max=str(c.get('value',''))==str(c.get('max') or '100')
                value=('Home' if at_max else 'End') if range_end else 'ArrowLeft' if at_max else 'ArrowRight'
                changes.append([{"row":c,"op":"adjust","value":value}])
            elif typ=="checkbox" or not c.get('checked'):
                changes.append([{"row":c,"op":"toggle","value":"off" if c.get('checked') else "on"}])
        elif tag == "select":
            # value is used only in the same local widget. Reject URL/account-like options.
            for o in c["opts"]:
                if (o["label"] and o["value"] and not o["disabled"] and not o["selected"]
                        and not DENY.search(o["label"] + " " + o["value"])
                        and not SECRET.search(o["label"] + " " + o["value"])
                        and re.fullmatch(r"[\w .-]{1,48}", o["value"])):
                    selections.append([{"row": c, "op": "select", "value": o["value"]}])
                    break
        elif tag in ("input", "textarea") and typ in ("number","color","text","search","textarea"):
            values=demo_inputs.fill_options(c)
            if value := next((s for s in values if s != c["value"]), ""):
                f=[{"row": c, "op": "fill", "value": value}];fill.append(f)
                if tag=="input" and typ in ("search","text") and not c.get("form") and NATIVE_ENTER.search(text+' '+c["hint"]):
                    commits.append(f+[{"row":c,"op":"enter","value":"Enter"}])
        elif CLICK.search(text) and not decorative_shell_display(c) and (typ == "button" or not c["form"] and tag != "input"):
            clicks.append([{"row": c, "op": "click", "value": ""}])
    # The same frozen policy is used for each application; grouping needs a live owner witness.
    combos=scoped_click_plans(fill,clicks)
    apply_buttons=[c for c in rows if c.get("type")=="button" and not c.get("form") and re.fullmatch(r"(?:parse|render|display|view|show|import|load)(?:\s+(?:data|table|preview|sample|dataset))?|解析|显示表格|预览",c["label"].strip(),re.I) and not DENY.search(c.get("hint","")+" "+c["label"])]
    authored_clean_samples=[plan for plan in samples if plan[0]["value"]=="sample:csv-dedup"]
    samples=[plan for plan in samples if plan[0]["value"]!="sample:csv-dedup"]
    scoped_samples=[]
    for plan in samples[:2]:
        possibilities=[p for b in apply_buttons[:8] if (p:=bound_combination(plan+[{"row":b,"op":"click","value":""}]))]
        if len(possibilities)==1:scoped_samples.extend(possibilities)
    samples=authored_clean_samples[:1]+samples[:2]+scoped_samples
    return (side_notes[:1]+notes[:1]+body_notes[:1]+saved[:1]+compared[:2]+articles[:1]+svg_series[:1]+calculated[:2]+keypad[:2]+typing[:1]+document_title[:1]+rich_heading[:1]+empty_markdowns[:1]+task_lane_options[:1]+fixed_task_options[:1]+categorized_note_options[:1]+merge_grid[:4]+table_sort[:1]+table_import[:1]+data_clean[:1]+native_filter[:1]+shadow[:1]+text_metrics[:2]+live_text[:2]+live_number[:2]+empty_palettes[:1]+fragment_palettes[:1]+gradient_positions[:1]+palette[:2]+interval[:2]+pixel[:2]+dated[:2]+numbers[:2]+calendars+quizzes+sorted(rasters,key=lambda x:x[0]["value"]!="raster:import")[:2] + timers[:2] + boards[:1] + ink[:2] + (workspace_markups+markups)[:2] + paired_choice(rows,fill) + samples[:4] + commits[:2] + combos[:1] + clicks[:2] + selections[:1] + changes[:2] + fill[:2] + combos[1:3])[:10]


def label_rows(plan):
    return [{"index": p["row"]["i"], "op": p["op"], "label": p["row"]["label"],
             "probe": p["value"],"tag":p["row"].get("tag"),"type":p["row"].get("type"),"id":p["row"].get("id"),
             **({"workflowScope":p["workflowScope"]} if workflow_scope(p.get("workflowScope")) else {}),
             **{k:p["row"][k] for k in ("recordOpenerKey","recordOwnerKey","formKey","formDomain","collectionKey","collectionSlot","collectionVariant","inventoryQuantity","markupId","markupBasis","markupPreviewId","markupKey","markupPreviewKey","dropKey","workspaceKey","boardKey","boardSlot","boardPhase","timerKey","timerSlot","timerPhase","rasterKey","rasterRole","rasterRangeKey","rasterRangeMode","pickerKey","quizKey","quizSlot","quizPhase","calendarKey","calendarSlot","calendarPhase","calendarDate","calendarDefaultDate","numericPanelKey","numericSlot","datedFormKey","localTabKey","localTabSlot","localTabTarget","pixelGridKey","pixelGridSize","pixelGridInputKey","intervalKey","intervalChartKey","intervalPhase","paletteKey","palettePhase","emptyPaletteKey","fragmentPaletteKey","gradientPositionKey","markdownEditorId","taskLaneKey","fixedBoardKey","localRecordKey","liveNumericKey","liveNumericPhase","liveTextKey","liveTextPhase","textMetricsKey","textMetricsPhase","dataReductionKey","dataReductionSampleSha256","shadowKey","shadowPhase","filterKey","filterPhase","mergeGridKey","tableSortKey","sortButtonKey","sortDirection","sortImportKey","sortImportProbe","typingKey","typingProbe","documentTitleKey","titleToggleKey","richHeadingKey","richToggleKey","keypadKey","svgKey","ownerKey","buttonKey","nestedArticleKey","nestedArticleColumn","pairedTableKey","pairedTableMode","savedDocumentKey","noteCollectionKey","calculationHistoryKey","noteSidebarKey","noteSidebarList","noteSidebarUrl","bodyNoteScope","bodyNoteOwner","bodyNoteButton","url") if k in p["row"] and (k!="url" or p["op"]==body_note.OP)}} for p in plan]


def measure(old, new, boxes):
    from PIL import Image, ImageChops
    from PIL.ImageDraw import Draw
    def scaled(buf):
        with Image.open(io.BytesIO(buf)) as image:
            return image.convert("L").resize((400, 250))
    diff = ImageChops.difference(scaled(old), scaled(new)).point(lambda n: 255 if n > 22 else 0)
    d = Draw(diff)
    for x, y, w, h in boxes:
        d.rectangle((max(0, int(x / 4) - 3), max(0, int(y / 4) - 3),
                     min(399, int((x + w) / 4) + 3), min(249, int((y + h) / 4) + 3)), fill=0)
    return diff


def intersect(*masks):
    from PIL import ImageChops
    a, *rest = masks
    for m in rest:
        a = ImageChops.darker(a, m)
    return a


def stable_pixels(negative, one, two, boxes):
    from PIL import ImageChops
    difference = intersect(
        *(measure(negative["frames"][0][1], p["frames"][-1][1], boxes) for p in (one, two)),
        *(measure(p["frames"][0][1], p["frames"][-1][1], boxes) for p in (one, two)),
    )
    # Exclude pixels that change without the tested action, including hover/focus.
    return ImageChops.subtract(difference, measure(negative["frames"][0][1], negative["frames"][-1][1], []))


def verify_text(negative, one, two, plan):
    rows = [p["row"] for p in plan]
    boxes = [r["box"] for r in rows]
    mask = stable_pixels(negative, one, two, boxes)
    previous = {v for t in negative["visible"] for v, _ in t}
    previous.update(v for p in (one, two) for v, _ in p["visible"][0])
    values = {p["value"].casefold() for p in plan if p["value"]}
    def echo_number(t):
        if not any(re.fullmatch(r'-?\d+(?:\.\d+)?',q) for q in values):return False
        # "42", "42.00 units" and their unambiguous single-number echoes
        # are the user's own input, not a computed native business result.
        terms=re.findall(r'(?<![\w.])-?\d+(?:\.\d+)?(?![\w.])',t)
        return len(terms)==1 and any(re.fullmatch(r'-?\d+(?:\.\d+)?',v) and float(terms[0])==float(v) for v in values)
    # A bare reset reading alone does not establish a product action.
    # Structured proofs can still establish genuine zero on a bound object.
    zero_readout=re.compile(r"(?:[+-]?0+(?:[.,]0+)?\s*%?|0{1,2}:0{2}(?::0{2})?)")
    def fresh(p, i):
        return {t for t, _ in p["visible"][i] if t not in previous and not zero_readout.fullmatch(t.strip()) and
                not SECRET.search(t) and not ERROR.search(t) and not EMPTY_FEEDBACK.search(t) and not BORING.fullmatch(t) and
                t.casefold() not in values and not echo_number(t) and not any(
                    v and v in t.casefold() and not v.isdigit() for v in values)}
    proved = set.intersection(*(fresh(p, i) for p in (one, two) for i in (1, 2)))
    # DOM mutation must agree with a repeatable changed region in the captured pixels.
    matching = []
    for t, (x, y, w, h) in one["visible"][-1]:
        crop = mask.crop((max(0, int(x/4)-2), max(0, int(y/4)-2),
                          min(400, int((x+w)/4)+3), min(250, int((y+h)/4)+3)))
        if t in proved and crop.histogram()[-1] >= 8:
            matching.append(t)
    r = mask.getbbox()
    pixels = mask.histogram()[-1]
    if not matching or not r or pixels < 16:
        return None, pixels
    l, t, u, d = r
    effect = [(l + u) / 800, (t + d) / 500, (u - l) / 400, (d - t) / 250]
    return {"matched": list(dict.fromkeys(matching))[:7], "region": effect, "pixels": pixels}, pixels


def surface_samples(page):
    try:
        from backend.cinema.surface_proof import OBSERVE_JS
        items=page.evaluate(OBSERVE_JS)
        try:
            from backend.cinema.native_value_proof import OBSERVE_FIELDS_JS
            fields=page.evaluate(OBSERVE_FIELDS_JS)
        except ImportError:fields=[]
        if not isinstance(items,list) or not isinstance(fields,list) or len(items)>24 or len(fields)>42:return []
        from tools.native_numeric_result import OBSERVE_JS as RESULT_NUMBERS
        numeric=page.evaluate(RESULT_NUMBERS)
        if not isinstance(numeric,list) or len(numeric)>8:return []
        from tools.native_interval_widgets import observe as native_intervals
        schedule=native_intervals(page)
        if isinstance(schedule,dict):items.append(schedule)
        from tools.native_palette_widgets import observe as native_palette
        palette=native_palette(page)
        if isinstance(palette,dict):items.append(palette)
        from tools.data_reduction_widgets import observe as data_tables
        items.extend(data_tables(page))
        from tools.native_shadow_widgets import observe as native_shadow
        authored_shadow=native_shadow(page)
        if isinstance(authored_shadow,dict):items.append(authored_shadow)
        from tools.native_collection_filter_widgets import observe as native_filter
        authored_filter=native_filter(page)
        if isinstance(authored_filter,dict):items.append(authored_filter)
        from tools.live_numeric_widgets import observe as live_readout
        computed=live_readout(page)
        if isinstance(computed,dict):items.append(computed)
        from tools.live_text_widgets import observe as live_conversion
        converted=live_conversion(page)
        if isinstance(converted,dict):items.append(converted)
        from tools.text_metrics_widgets import observe as stored_metrics
        measured=stored_metrics(page)
        if isinstance(measured,dict):items.append(measured)
        from tools.native_pixel_grid import observe as native_grid
        px=native_grid(page)
        if isinstance(px,dict):items.append(px)
        from tools.native_dated_record_proof import OBSERVE_JS as DATED
        rows=page.evaluate(DATED)
        if not isinstance(rows,list) or len(rows)>8:return []
        from tools.native_merge_grid_view import observe as merge_grid
        grid=merge_grid(page)
        if isinstance(grid,dict):items.append(grid)
        from tools.native_table_sort_widgets import observe as native_sort
        sorted_table=native_sort(page)
        if isinstance(sorted_table,dict):items.append(sorted_table)
        items+=fields+numeric+rows
        wire=json.dumps(items,ensure_ascii=False)
        if len(wire)>52000 or SECRET.search(wire):return []
        try:
            from tools.ink_surface import observe as ink_observe
            items+=ink_observe(page)
        except ImportError:pass
        from tools.inventory_native_proof import OBSERVE_JS as INVENTORY_JS
        inv=page.evaluate(INVENTORY_JS)
        if isinstance(inv,dict):items.append({"kind":"inventory-collector","inventory":inv})
        from tools.markup_proof import observe as markup_observe
        try:
            from tools.native_markdown_drop import anchor_key
        except ImportError:reader=None
        else:reader=anchor_key(page)
        from tools.native_markdown_editor import observe as observe_native_editor
        from tools.native_markup_workspace import binding as workspace_binding
        workspace=workspace_binding(page)
        native=observe_native_editor(page) if not reader and not workspace else None
        if isinstance(native,dict) and not SECRET.search(json.dumps(native,ensure_ascii=False)):
            items.append(native)
        else:native=None
        items.extend(markup_observe(page,reader or (workspace or {}).get("previewKey") or (native or {}).get("previewKey")))
        try:
            from tools.native_board_proof import observe as board_observe
        except ImportError:board=None
        else:board=board_observe(page)
        if isinstance(board,dict):items.append(board)
        from tools.native_timer_proof import observe as timer_observe
        timer=timer_observe(page)
        if isinstance(timer,dict):items.append(timer)
        from tools.raster_scene_proof import observe as observe_raster
        items.extend(observe_raster(page))
        from tools.native_quiz_proof import observe as observe_quiz
        quiz=observe_quiz(page)
        if isinstance(quiz,dict):
            checked_quiz=json.dumps(quiz,ensure_ascii=False)
            if len(checked_quiz)<=14000 and not SECRET.search(checked_quiz):items.append(quiz)
        from tools.native_calendar_scene import observe as observe_calendar
        event=observe_calendar(page)
        if isinstance(event,dict):
            checked_event=json.dumps(event,ensure_ascii=False)
            if len(checked_event)<=16000 and not SECRET.search(checked_event):items.append(event)
        from tools.native_typing_completion import observe as observe_typing_completion
        typing=observe_typing_completion(page)
        if isinstance(typing,dict):
            check=json.dumps(typing,ensure_ascii=False)
            if len(check)<=12000 and not SECRET.search(check):items.append(typing)
        from tools.native_document_title import observe as observe_document_title
        title=observe_document_title(page)
        if isinstance(title,dict):
            wire=json.dumps(title,ensure_ascii=False)
            if len(wire)<=1500 and not SECRET.search(wire):items.append(title)
        from tools.native_rich_heading import observe as observe_rich_heading
        rich_heading=observe_rich_heading(page)
        if isinstance(rich_heading,dict):
            wire=json.dumps(rich_heading,ensure_ascii=False)
            if len(wire)<=1800 and not SECRET.search(wire):items.append(rich_heading)
        from tools.native_keypad import observe as observe_keypad
        keypad=observe_keypad(page)
        if isinstance(keypad,dict):
            wire=json.dumps(keypad,ensure_ascii=False)
            if len(wire)<=6000 and not SECRET.search(wire):items.append(keypad)
        # No external data is introduced by this observation. Table values are
        # compared with the two known synthetic inputs, not copied out whole.
        pair_result=paired_table.observe(page)
        if isinstance(pair_result,dict) and not SECRET.search(json.dumps(pair_result,ensure_ascii=False)):items.append(pair_result)
        return items
    except ImportError:return []
def verify(negative,one,two,plan,*,ink_prior=None,raster_prior=None,quiz_prior=None,calendar_prior=None,pixel_prior=None,interval_prior=None,palette_prior=None,live_numeric_prior=None,live_text_prior=None,text_metrics_prior=None,shadow_prior=None,filter_prior=None):
    if any(p.get("op")==body_note.OP for p in plan):
        return body_note.verify(negative,one,two,plan)
    if any(p.get("op")==note_sidebar.OP for p in plan):
        return note_sidebar.verify(negative,one,two,plan)
    if any(p.get("op")==note_collection.OP for p in plan):
        return note_collection.verify(negative,one,two,plan)
    if any(p.get("op")==saved_document.OP for p in plan):
        return saved_document.verify(negative,one,two,plan)
    if any(p.get("op")==paired_table.OP for p in plan):
        return paired_table.verify(negative,one,two,plan)
    if any(p.get("op")=="nested_article" for p in plan):
        from tools.nested_article_proof import verify as verify_article
        return verify_article(negative,one,two,plan)
    from tools.local_named_collection_action import intent as named_collection_intent
    if named_collection_intent(plan):
        from tools.local_named_collection_flow import verify as verify_named_collection
        return verify_named_collection(negative,one,two,plan)
    if any(s.get("op")=="record_create" for s in plan):
        if len(plan)!=1:return None,0
        from tools import modal_record_action as M,persisted_record_proof as P
        action=plan[0]; identities=M._identity(action.get("row")); probe=action.get("value")
        if not identities or probe!=M.PROBE:return None,0
        runs=(negative,one,two); pictures=[r.get("recordExecution") for r in runs]
        if not all(isinstance(q,dict) and q.get("control") is (i==0) and
                   (q.get("openerKey"),q.get("ownerKey"))==identities for i,q in enumerate(pictures)):
            return None,0
        if not pictures[0].get("witness") or any(q.get("witness")!=pictures[0].get("witness") for q in pictures[1:]):
            return None,0
        if any(q.get("controlBoxes")!=pictures[0].get("controlBoxes") for q in pictures[1:]):
            return None,0
        return P.verify(*runs,{"ownerKey":identities[1],"probe":probe,"controlBoxes":pictures[0]["controlBoxes"]})
    if any(s.get("op")=="svg_series" for s in plan):
        from tools.native_svg_series_proof import verify as verify_svg_series
        return verify_svg_series(negative,one,two,plan)
    if any(s.get("op")==categorized_note.OP for s in plan):
        return categorized_note.verify(*(r.get("categorizedNoteReceipt") for r in (negative,one,two)),plan)
    if any(s.get("op")==fixed_task.OP for s in plan):
        return fixed_task.verify(*(r.get("fixedTaskReceipt") for r in (negative,one,two)),plan)
    if any(s.get("op")==task_lanes.OP for s in plan):
        return task_lanes.verify(*(r.get("taskLanesReceipt") for r in (negative,one,two)),plan)
    if any(s.get("op")==empty_markdown.OP for s in plan):
        return empty_markdown.verify(*(r.get("emptyMarkdownReceipt") for r in (negative,one,two)),plan)
    if any(s.get("op")==gradient_position.OP for s in plan):
        return gradient_position.proof(negative,one,two,plan)
    if any(s.get("op")==fragment_palette.OP for s in plan):
        return fragment_palette.verify(negative,one,two,plan)
    if any(s.get("op")==empty_palette.OP for s in plan):
        return empty_palette.verify(negative,one,two,plan)
    if any(s.get("op")==calculation_history.OP for s in plan):
        return calculation_history.verify(negative,one,two,plan)
    if any(s.get("op")=="keypad_calculate" for s in plan):
        from tools.native_keypad import verify as keypad_verify
        return keypad_verify(negative,one,two,plan)
    if any(s.get("op")=="rich_heading_preview" for s in plan):
        from tools.native_rich_heading_proof import verify as rich_heading_proof
        return rich_heading_proof(negative,one,two,plan)
    if any(s.get("op")=="document_title_preview" for s in plan):
        from tools.native_document_title_proof import verify as verify_document_title
        return verify_document_title(negative,one,two,plan)
    if any(s.get("op")=="typing_complete" for s in plan):
        from tools.native_typing_completion import verify as verify_typing_completion
        return verify_typing_completion(negative,one,two,plan)
    if any(s.get("op")=="table_import_step" for s in plan):
        from tools.committed_sort_import_proof import verify as verify_table_import
        return verify_table_import(negative,one,two,plan)
    if any(s.get("op")=="table_sort_step" for s in plan):
        from tools.native_table_sort_proof import verify as verify_table_sort
        return verify_table_sort(negative,one,two,plan)
    if any(s.get("op")=="merge_grid_step" for s in plan):
        from tools.native_merge_grid_proof import verify as verify_merge_grid
        return verify_merge_grid(negative,one,two,plan)
    if any(s.get("op")=="filter_step" for s in plan):
        from tools.native_collection_filter_proof import verify as verify_filter
        return verify_filter(negative,one,two,plan,prior=filter_prior) if len(plan)==1 else (None,0)
    if any(s.get("op")=="shadow_step" for s in plan):
        from tools.native_shadow_proof import verify as verify_shadow
        return verify_shadow(negative,one,two,plan,prior=shadow_prior) if len(plan)==1 else (None,0)
    if any(s.get("op") in ("live_text_step","text_metrics_step") for s in plan):
        if len(plan)!=1:return None,0
        action=plan[0];op=action["op"];metrics=op=="text_metrics_step"
        if metrics:
            from tools.text_metrics_action import PROBES,SAMPLES
            from tools.text_metrics_proof import verify as text_verify
        else:
            from tools.live_text_action import PROBES,SAMPLES
            from tools.live_text_proof import verify as text_verify
        key=action["row"].get("textMetricsKey" if metrics else "liveTextKey");probe=action.get("value")
        if probe not in PROBES or not key:return None,0
        before,target=("",SAMPLES[0]) if probe==PROBES[0] else tuple(SAMPLES)
        receipts=[r.get("liveTextReceipt") for r in (negative,one,two)]
        if any(not isinstance(q,dict) or q.get("sameDocument") is not True or q.get("op")!=op or
               q.get("key")!=key or q.get("probe")!=probe or q.get("control") is not (i==0) or
               q.get("beforeValue")!=before or q.get("targetValue")!=target or
               q.get("afterValue")!=(before if i==0 else target) or
               any(not isinstance(q.get(k),str) or not q[k] for k in ("inputKey","resultKey"))
               for i,q in enumerate(receipts)):return None,0
        if any(len({q[k] for q in receipts})!=1 for k in ("inputKey","resultKey")):return None,0
        intent={k:receipts[1][k] for k in ("beforeValue","targetValue","inputKey","resultKey")}
        if metrics:
            setups=[r.get("textPreparation") for r in (negative,one,two)]
            if setups[0]!=setups[1] or setups[1]!=setups[2]:return None,0
            src=(setups[0] or {}).get("sampleSourceSha256")
            if text_metrics_prior is not None and text_metrics_prior.get("preparedExampleSha256")!=src:return None,0
            found,pixels=text_verify(negative,one,two,[dict(action,textMetricsIntent=intent)],prior=text_metrics_prior)
            if found and src:found["surface"]["preparedExampleSha256"]=src
            return found,pixels
        return text_verify(negative,one,two,[dict(action,liveTextIntent=intent)],prior=live_text_prior)
    if any(s.get("op")=="live_numeric_step" for s in plan):
        from tools.live_numeric_proof import verify as live_verify
        if len(plan)!=1:return None,0
        action=plan[0]; key=action["row"].get("liveNumericKey");probe=action.get("value")
        checked=[r.get("liveNumericReceipt") for r in (negative,one,two)]
        if (probe not in ("live-numeric:first","live-numeric:contrast") or not key or any(
                not isinstance(q,dict) or q.get("sameDocument") is not True or q.get("op")!="live_numeric_step" or
                q.get("key")!=key or q.get("probe")!=probe or q.get("control") is not (i==0) or
                any(not isinstance(q.get(k),str) or not q[k] for k in ("beforeValue","afterValue","targetValue","resultKey"))
                for i,q in enumerate(checked))):
            return None,0
        original,first,repeat=checked
        if (any(len({q[k] for q in checked})!=1 for k in ("beforeValue","targetValue","resultKey")) or
                original["beforeValue"]!=original["afterValue"] or
                any(q["afterValue"]!=q["targetValue"] or q["beforeValue"]==q["afterValue"] for q in (first,repeat))):
            return None,0
        intent={k:first[k] for k in ("beforeValue","targetValue","resultKey")}
        return live_verify(negative,one,two,[dict(action,liveNumericIntent=intent)],prior=live_numeric_prior)
    if any(s.get("op")=="palette_step" for s in plan):
        from tools.native_palette_proof import verify as palette_verify
        if len(plan)!=1:return None,0
        action=plan[0];key=action["row"].get("paletteKey");probe=action.get("value")
        found=[r.get("paletteReceipt") for r in (negative,one,two)]
        if (probe not in ("palette:generate","palette:resize") or not key or any(
                not isinstance(q,dict) or q.get("sameDocument") is not True or q.get("key")!=key or
                q.get("probe")!=probe or q.get("phase")!=probe or q.get("control") is not (i==0) or
                any(type(q.get(field)) is not int or not 2<=q[field]<=8 for field in
                    ("beforeCount","afterCount","wantedCount")) for i,q in enumerate(found))):
            return None,0
        before={q["beforeCount"] for q in found};requested={q["wantedCount"] for q in found}
        if len(before)!=1 or len(requested)!=1 or found[0]["afterCount"]!=found[0]["beforeCount"] or any(
           q["afterCount"]!=q["wantedCount"] for q in found[1:]):return None,0
        return palette_verify(negative,one,two,[dict(action,paletteIntent={"count":found[1]["afterCount"]})],prior=palette_prior)
    if any(s.get("op")=="interval_task" for s in plan):
        from tools.native_interval_result import verify as interval_verify
        if len(plan)!=1:return None,0
        action=plan[-1]
        key=action["row"].get("intervalChartKey")
        receipts=[r.get("intervalReceipt") for r in (negative,one,two)]
        for i,item in enumerate(receipts):
            if (not isinstance(item,dict) or not key or item.get("key")!=key or not item.get("sameDocument")
                    or item.get("probe")!=action.get("value") or item.get("control") is not (i==0)):
                return None,0
        after=receipts[1].get("afterDuration")
        if after!=receipts[2].get("afterDuration") or not isinstance(after,str) or not re.fullmatch(r"[1-9][0-9]{0,4}",after):
            return None,0
        from tools.native_interval_action import NAME
        if any(x.get("name")!=NAME for x in receipts):return None,0
        intent={"name":NAME,"duration":int(after)}
        return interval_verify(negative,one,two,[dict(action,intervalIntent=intent)],prior=interval_prior)
    if any(s.get("op")=="pixel_grid" for s in plan):
        if len(plan)!=1:return None,0
        from tools.native_pixel_grid_proof import verify as grid_verify
        return grid_verify(negative,one,two,plan,prior=pixel_prior)
    if any(s.get("op") in ("dated_record","local_tab") for s in plan):
        from tools.native_dated_record_proof import verify as dated_verify
        if tuple(s.get("op") for s in plan) not in (("dated_record",),("local_tab","dated_record")):
            return None,0
        needed=plan[-1]
        facts=[r.get("datedReceipt") for r in (negative,one,two)]
        key=needed["row"].get("datedFormKey")
        if not all(isinstance(x,dict) and x.get("sameDocument") is True and
                   x.get("key")==key and x.get("control") is (i==0)
                   for i,x in enumerate(facts)):
            return None,0
        ref=facts[0]
        keys=("fields","intent","historyKey")
        if any(x.get(k)!=ref.get(k) for x in facts[1:] for k in keys) or not ref.get("historyKey"):
            return None,0
        form_bounds=list(ref["fields"].values())
        action=dict(needed,row=dict(needed["row"],datedRecordKey=ref["historyKey"]),
                    datedIntent=ref["intent"],datedFieldBoxes=form_bounds)
        shifts=[]
        for r in facts:
            shift=r.get("datedViewportShift")
            if not isinstance(shift,list) or len(shift)!=2:return None,0
            if shift not in shifts:shifts.append(shift)
        for shift in shifts:
            result,count=dated_verify(negative,one,two,[dict(action,datedViewportShift=shift)])
            if not result:return None,count
        result["surface"]["datedFormKey"]=key
        result["surface"]["syntheticInputs"]=True
        return result,count
    if any(s.get("op")=="numeric_panel" for s in plan):
        from tools.native_numeric_result import verify as numeric_verify
        if len(plan)!=1:return None,0
        facts=[r.get("numericReceipt") for r in (negative,one,two)]
        key=plan[0]["row"].get("numericPanelKey")
        probe=plan[0]["value"]
        if not all(isinstance(x,dict) and x.get("sameDocument") is True and
                   x.get("key")==key and x.get("probe")==probe and x.get("control") is (i==0)
                   for i,x in enumerate(facts)):
            return None,0
        ref=facts[0]
        if any(x.get("inputs")!=ref.get("inputs") or x.get("fieldBoxes")!=ref.get("fieldBoxes") for x in facts[1:]):
            return None,0
        # The action owner and the passive result are intentionally different
        # components. Never turn the button's identity into evidence identity.
        panels=[]
        for sample in (negative,one,two):
            for items in sample.get("surfaces",[]):
                found=[x for x in items if x.get("kind")=="native-numeric-panel"]
                if len(found)!=1:return None,0
                panels.append(found[0])
        if len(panels)!=9:return None,0
        anchor=panels[0]
        if not isinstance(anchor.get("key"),str) or any(x.get("key")!=anchor["key"] for x in panels):
            return None,0
        for slot in range(min(len(anchor.get("rows",[])),8)):
            target=dict(plan[0]["row"],numericPanelKey=anchor["key"],numericSlot=slot)
            checked,pixels=numeric_verify(negative,one,two,[dict(
                plan[0],row=target,numericInputs=ref["inputs"],numericFieldBoxes=ref["fieldBoxes"])])
            if checked:
                checked["surface"]["calculatorKey"]=key
                checked["surface"]["syntheticInputs"]=True
                return checked,pixels
        return None,0
    if any(s.get("op")=="calendar_step" for s in plan):
        from tools.native_calendar_proof import verify as calendar_verify
        return calendar_verify(negative,one,two,plan,prior=calendar_prior)
    if any(s.get("op")=="quiz_step" for s in plan):
        from tools.native_quiz_proof import verify as quiz_verify
        return quiz_verify(negative,one,two,plan,prior=quiz_prior)
    if any(s.get("op")=="raster_scene" for s in plan):
        from tools.raster_scene_proof import verify as raster_verify
        return raster_verify(negative,one,two,plan,prior=raster_prior)
    if any(s.get("op")=="timer_transport" for s in plan):
        from tools.native_timer_proof import verify as timer_verify
        return timer_verify(negative,one,two,plan)
    if inventory_actions(plan):
        from tools.inventory_native_proof import verify as prove_inventory
        intent=inventory_intent(plan)
        if not intent:return None,0
        source=[*plan[:-1],dict(plan[-1],inventory=intent)]
        def add(run):
            result=[inventory_snapshot(x) for x in run.get("surfaces",[])]
            return dict(run,inventory=result)
        return prove_inventory(add(negative),add(one),add(two),source)
    if any(s.get("op")=="board_play" for s in plan):
        from tools.native_board_proof import verify as board_verify
        return board_verify(negative,one,two,plan)
    if any(s.get("op") in ("fill_markup","drop_markup","fill_native_markup","workspace_markup") for s in plan):
        from tools.markup_proof import verify as markup_verify
        return markup_verify(negative,one,two,plan)
    if any(s.get("op")=="ink" for s in plan):
        from tools.ink_surface import verify as verify_ink
        return verify_ink(negative,one,two,plan,prior=ink_prior)
    if any(s.get("op")=="data_reduction" or s.get("value")=="sample:csv-dedup" for s in plan):
        from tools.data_reduction_action import expected
        from tools.data_reduction_proof import verify as dedup,verify_import
        if len(plan)!=1:return None,0
        op=plan[0].get("op")
        if op=="data_reduction":return dedup(negative,one,two,plan,expected())
        if op=="choose_sample":return verify_import(negative,one,two,plan,expected())
        return None,0
    observed_import=[run.get("rebuiltCsvImport") for run in (negative,one,two)]
    if any(x is not None for x in observed_import):
        from tools import replaced_csv_grid_probe as Rebuilt
        if len(plan)!=1 or plan[0].get("op")!="choose_sample" or plan[0].get("value")!=Rebuilt.KEY:
            return None,0
        checked=Rebuilt.verify_import(*observed_import)
        if not checked:return None,0
        # This identity is derived from the independently observed original
        # start and the actual complete imported grid, not from a project name.
        scope=checked["surface"]
        key="native-csv-editor:"+hashlib.sha256((scope["beforeSig"]+scope["afterSig"]).encode("ascii")).hexdigest()[:24]
        scope["key"]=key
        return checked,checked["pixels"]
    if any(s.get("op") in SAMPLE_OPS for s in plan):
        from dataset_proof import verify as verify_dataset
        return verify_dataset(negative,one,two,plan)
    from dataset_proof import verify_filter
    filtered,fc=verify_filter(negative,one,two,plan)
    if filtered:return filtered,int(fc)
    # Prefer a causal native geometry/list change to an incidental text notification.
    from backend.cinema.surface_proof import verify_surface
    declared=[dict(s,op={'adjust':'press','seedfile':'choose'}[s['op']]) if s.get('op') in ('adjust','seedfile') else s for s in plan]
    check,n=verify_surface(negative,one,two,declared)
    if check:return check,int(n)
    from backend.cinema.native_value_proof import verify_fields
    native,fn=verify_fields(negative,one,two,plan)
    if native:return native,int(fn)
    # Novel text and repeated pixel motion remain useful diagnostics, not
    # evidence of a business outcome. This includes date-axis ticks, labels,
    # title echoes, toasts and zoom. A structured verifier must bind the
    # actual result before the normal capture path can promote a candidate.
    _,pixels=verify_text(negative,one,two,plan)
    return None,max(pixels,int(n),int(fn))
def rejection_after_replay(negative,first,replay):
    """Distinguish reproducible app errors from merely unverified effects."""
    def page_errors(sample):
        facts=sample.get("errors",{}) if isinstance(sample,dict) else {}
        n=facts.get("page_error",0) if isinstance(facts,dict) else 0
        return n if type(n) is int and 0<=n<=10000 else 0
    if min(page_errors(first),page_errors(replay))>page_errors(negative):
        return "action_raised_repeatable_preview_error"
    return None

def may_need_reopen(states,plan):
    if not states or not plan:return False
    lab=plan[-1].get('row',{}).get('label','')
    if not re.search(r'\b(add|save|insert|create|append)\b|新增|添加|保存|插入',lab,re.I):return False
    old={s.get('id'):len(s.get('rows',[])) for s in states[0] if s.get('kind')=='list'}
    return any(s.get('kind')=='list' and s.get('id') in old and len(s.get('rows',[]))>old[s.get('id')] for s in states[-1])


def install_reopen(page,base_url,arm):
    # This is a Python-side capability, never exposed to the page. Allow only
    # one explicit re-open of the same frozen static entry and keep routing/CSP.
    used=False
    def perform():
        nonlocal used
        if used or page.url!=base_url:return []
        used=True;arm()
        try:
            page.reload(timeout=4500,wait_until='domcontentloaded')
            page.wait_for_timeout(350)
            if page.url!=base_url:return []
            observed(page)
            return surface_samples(page)
        except Exception:return []
    page._studio_check_retained_state=perform

def retention_if_needed(page,states,plan):
    if any(s.get("op") in (saved_document.OP,note_collection.OP,note_sidebar.OP,body_note.OP,"document_title_preview","rich_heading_preview","svg_series") for s in plan):
        return []  # A read-only viewer state is not a saved document.
    return page._studio_check_retained_state() if may_need_reopen(states,plan) else []

def state_for(records,proof):
    if (proof or {}).get('kind')=='native-local-keypad':
        from tools.native_keypad import state_at
    elif (proof or {}).get('kind')=='native-table-import':
        from tools.committed_sort_import_proof import state_at
    elif (proof or {}).get('kind')=='native-rich-heading-preview':
        from tools.native_rich_heading_proof import state_at
    elif (proof or {}).get('kind')=='native-document-title-preview':
        from tools.native_document_title_proof import state_at
    elif (proof or {}).get('kind')=='native-typing-completion':
        from tools.native_typing_completion import state_at
    elif (proof or {}).get('kind')=='native-table-sort':
        from tools.native_table_sort_proof import state_at
    elif (proof or {}).get('kind')=='native-merge-grid':
        from tools.native_merge_grid_proof import state_at
    elif (proof or {}).get('kind')=='native-collection-filter':
        from tools.native_collection_filter_proof import state_at
    elif (proof or {}).get('kind')=='native-box-shadow':
        from tools.native_shadow_proof import state_at
    elif (proof or {}).get('kind')=='native-data-reduction':
        from tools.data_reduction_proof import state_at
    elif (proof or {}).get('kind')=='native-text-metrics':
        from tools.text_metrics_proof import state_at
    elif (proof or {}).get('kind')=='native-live-text':
        from tools.live_text_proof import state_at
    elif (proof or {}).get('kind')=='native-live-numeric':
        from tools.live_numeric_proof import state_at
    elif (proof or {}).get('kind')=='native-palette':
        from tools.native_palette_proof import state_at
    elif (proof or {}).get('kind')=='native-interval-chart':
        from tools.native_interval_result import state_at
    elif (proof or {}).get('kind')=='native-pixel-grid':
        from tools.native_pixel_grid_proof import state_at
    elif (proof or {}).get('kind')=='native-dated-record':
        from tools.native_dated_record_proof import state_at
    elif (proof or {}).get('kind')=='native-numeric-panel':
        from tools.native_numeric_result import state_at
    elif (proof or {}).get('kind')=='native-calendar':
        from tools.native_calendar_proof import state_at
    elif (proof or {}).get('kind')=='native-quiz':
        from tools.native_quiz_proof import state_at
    elif (proof or {}).get('kind')=='ink-canvas':
        from tools.ink_surface import state_at
    elif (proof or {}).get("kind")=="native-board":
        from tools.native_board_proof import state_at
    elif (proof or {}).get("kind")=="markup-preview":
        from tools.markup_proof import state_at
    elif (proof or {}).get("kind")=="inventory":
        from tools.inventory_native_proof import state_at
        return state_at(inventory_snapshot(records),proof)
    elif (proof or {}).get('kind')=='native-field':
        from backend.cinema.native_value_proof import state_at
    else:
        from backend.cinema.surface_proof import state_at
    return state_at(records,proof)


def alternate_fields(page,plan):
    # Counterfactual witness only, after capture. Never put subsequent probe/replay frames in film.
    if not plan or plan[-1]['op']!='fill' or any(s.get('op') not in ('choose','select') for s in plan[:-1]):return None
    src=plan[-1];base=src['value']
    if not re.fullmatch(r'-?\d{1,7}(?:\.\d{1,4})?',base):return None
    row=src['row'];candidate=page.locator(SELECT).nth(row['i'])
    rows={r['i']:r for r in page.locator(SELECT).evaluate_all(CONTROLS_JS)}
    live=rows.get(row['i']) or {}
    if any(live.get(k)!=row.get(k) for k in ('tag','type','label','id')) or DENY.search(live.get('label','')+' '+live.get('hint','')) or SECRET.search(live.get('label','')+' '+live.get('hint','')):return None
    choices=demo_inputs.numeric_choices(live)
    try:baseline=float(row.get('value',''))
    except (TypeError,ValueError):baseline=None
    # A second milestone cannot use a counterfactual which just restores its first input/state.
    alt=next((v for v in choices if v!=base and float(v)!=baseline),None)
    if not alt:return None
    try:
        apply_checked(candidate,'fill',alt);page.wait_for_timeout(365);observed(page);early=surface_samples(page)
        page.wait_for_timeout(290);observed(page);late=surface_samples(page)
        return {'probe':alt,'surfaces':[early,late],'valueEntered':candidate.input_value(timeout=900),'recordedIntoRawTake':False}
    except Exception:return None


def apply_checked(el,op,probe):
    if op=='seedfile':
        native=el.evaluate("(e)=>({tag:e.tagName.toLowerCase(),type:e.type,form:!!e.form,accept:e.accept||'',label:(e.labels?.[0]?.innerText||e.getAttribute('aria-label')||e.getAttribute('title')||''),hint:[e.name,e.id].join(' ')})")
        if probe not in demo_inputs.files_for(native):raise Rejection('action','local_builtin_sample_not_compatible')
        return el.set_input_files(demo_inputs.media(probe),timeout=1800)
    if op=='choose':
        native=el.evaluate("e=>({ok:!!e.parentElement?.matches('[role=listbox],[role=radiogroup]')&&!e.closest('form,a[href],[aria-disabled=true],[inert]')&&!e.querySelector('input,button,select,textarea,a[href],iframe'),label:(e.innerText||'').trim()})")
        if not native.get('ok') or native.get('label')!=probe or DENY.search(probe) or SECRET.search(probe):raise Rejection('action','unapproved_local_choice')
        return el.click(timeout=1800)
    if op=='click':return el.click(timeout=1800)
    if op=='fill':
        kind=el.evaluate("e=>({tag:e.tagName.toLowerCase(),type:(e.type||'').toLowerCase()})")
        # Give ordinary text/numeric edits native, visible keystroke frames. The
        # retained gate and the shot use this same operation, never fabricated text.
        if (kind.get('tag') in ('textarea','input') and kind.get('type') in ('text','search','number','textarea','')
                and isinstance(probe,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 .,-]{1,34}',probe)):
            el.fill('',timeout=1500);el.press_sequentially(probe,delay=46,timeout=3500)
            if el.input_value(timeout=700)!=probe:raise Rejection('action','native_typing_did_not_reproduce_requested_input')
            return None
        return el.fill(probe,timeout=1500)
    if op=='enter':
        if probe!='Enter' or el.evaluate("e=>e.tagName!=='INPUT'||!!e.form||e.closest('form')!==null||!['text','search'].includes(e.type)"):raise Rejection('action','enter_only_in_explicitly_local_text_control')
        return el.press('Enter',timeout=1650)
    if op=='select':return el.select_option(value=probe,timeout=1700)
    if op=='adjust':
        if el.get_attribute('type')!='range' or probe not in ('ArrowRight','ArrowLeft','Home','End'):raise Rejection('action','invalid_native_adjustment')
        return el.press(probe,timeout=1600)
    if op=='toggle':
        if el.get_attribute('type') not in ('checkbox','radio') or probe not in ('on','off'):raise Rejection('action','invalid_native_toggle')
        return el.set_checked(probe=='on',timeout=1700)
    raise Rejection('action','unrecognized_action')

def route_allowed(row,op,value):
    import scene_route
    label=row.get('label','');hint=row.get('hint','');typ=row.get('type','')
    if not label or DENY.search(label+' '+hint) or SECRET.search(label+' '+str(value)) or row.get('form'):return False
    if op=='click':return not value and scene_route.click_allowed(row)
    if op=='fill':return row.get('tag') in ('input','textarea') and typ in ('text','textarea','search','') and value in scene_route.SAFE_VALUES
    if op=='enter':return row.get('tag')=='input' and typ in ('text','search') and value=='Enter' and (bool(NATIVE_ENTER.search(label+' '+hint)) or scene_route.allow_enter(row))
    if op=='toggle':return row.get('tag')=='input' and typ=='checkbox' and value in ('on','off')
    return False

def route_step(page,row,op,value):
    actual=next((r for r in page.locator(SELECT).evaluate_all(CONTROLS_JS) if r['i']==row['i']),None)
    if not actual or any(actual.get(k)!=row.get(k) for k in ('tag','type','id','label')) or not route_allowed(actual,op,value):return False
    apply_checked(page.locator(SELECT).nth(actual['i']),op,value)
    return True

def observed(page):
    check_preview_location(page)
    if page.evaluate(AUTH_JS) or SECRET.search(page.evaluate(SECRET_JS) or ""):
        raise Rejection("action", "authentication_or_sensitive_surface")
    return page.evaluate(TEXT_JS)


def owned_worker_env(out):
    names=("TEMP","TMP","TMPDIR","USERPROFILE","LOCALAPPDATA","APPDATA")
    current=os.environ.get("TEMP")
    if not current or not all(os.environ.get(k)==current for k in names):
        return False
    temp=Path(current)
    proof=temp/".studio-profile-owned"
    try:
        return (temp.parent==out and re.fullmatch(r"capture-[a-z0-9_]+",temp.name) is not None
                and inside(proof,out) and job_storage.writable_media(proof) and proof.is_file()
                and proof.stat().st_size<=60 and proof.read_text("ascii")==out.name)
    except (OSError,ValueError):
        return False

def verify_document(page):
    from tools.entry_gate import verify_visible
    if not verify_visible(page):raise Rejection("startup","visible_unrendered_template_after_load")


def begin_preview(page, entry, navigation, served):
    """Bind the real document response and original browser document, not a page assertion."""
    from playwright.sync_api import Error
    from tools.preview_contract import health
    from tools.visible_workspace import wait
    if not wait(page):
        raise Rejection("startup", "no_visible_application_workspace")
    verify_document(page)
    stamp = secrets.token_hex(12)
    try:
        receipt = health(entry, response_url=navigation.url if navigation else None,
                         status=navigation.status if navigation else None, current_url=page.url,
                         served=served, viewport_ready=True, document_checked=True, document_stamp=stamp)
        original_document = page.evaluate_handle("document")
    except (ValueError, Error):
        raise Rejection("startup", "ready_preview_document_identity_mismatch") from None
    page._studio_bound_preview = (entry, navigation, served, stamp, original_document)
    return receipt


def check_preview_location(page, stage="action"):
    from tools.preview_contract import same_document
    state = getattr(page, "_studio_bound_preview", None)
    if state is not None and not same_document(state[0], page.url):
        raise Rejection(stage, "ready_preview_entry_changed")


def settled_preview(page):
    from playwright.sync_api import Error
    from tools.preview_contract import health
    from tools.visible_workspace import wait
    state = getattr(page, "_studio_bound_preview", None)
    if state is None:
        raise Rejection("startup", "ready_preview_document_identity_mismatch")
    entry, navigation, served, stamp, original_document = state
    check_preview_location(page)
    try:
        if original_document.evaluate("original => original === document") is not True:
            raise ValueError
        verify_document(page)
        if not wait(page,timeout_ms=450):
            raise Rejection("startup", "no_visible_application_workspace")
        # Re-check document identity after the wait as well, before any
        # optional controlled persistence/reload probe.
        if original_document.evaluate("original => original === document") is not True:
            raise ValueError
        return health(entry, response_url=navigation.url, status=navigation.status, current_url=page.url,
                      served=served, viewport_ready=True, document_checked=True, document_stamp=stamp)
    except (ValueError,Error):
        raise Rejection("action", "ready_preview_document_changed_before_result") from None


def observe(browser, snapshot, entry, plan, mode):
    from playwright.sync_api import Error
    from tools import replaced_csv_grid_probe as rebuilt_csv
    ctx = browser.new_context(viewport={"width": W, "height": H}, locale="en-US",
                              accept_downloads=False, permissions=[], service_workers="block",
                              device_scale_factor=1, ignore_https_errors=False)
    intercepted = Counter()
    errors = Counter()
    bytes_sent = 0
    doc_served = False
    from tools.archive_route import route_path
    subpath = entry
    initial=True
    omitted_stills=set()
    try:
        def serve(route):
            nonlocal bytes_sent, doc_served
            req = route.request
            try:
                u = urlsplit(req.url)
                rel = route_path(u.path)
                if (sum(intercepted.values())<160 and doc_served and
                    snapshot.missing_initial_still(req,u,rel,entry,page,initial,omitted_stills)):
                    omitted_stills.add(rel)
                    intercepted["omitted_initial_still"]+=1
                    return route.abort()
                if (u.scheme != "https" or u.netloc != "preview.invalid" or req.method != "GET"
                        or sum(intercepted.values()) >= 160 or bytes_sent >= 18_000_000
                        or (req.resource_type == "document" and (doc_served or rel != subpath))
                        or req.resource_type not in ("document", "script", "stylesheet", "image", "font", "other")
                        or not (p := snapshot.route_asset(entry, rel))):
                    intercepted["blocked_" + req.resource_type] += 1
                    return route.abort()
                if req.resource_type == "document":
                    doc_served = True
                b = snapshot.read(p,entry)
                if bytes_sent + len(b) > 18_000_000:
                    intercepted["byte_budget"] += 1
                    return route.abort()
                intercepted["served"] += 1
                bytes_sent += len(b)
                return route.fulfill(status=200, content_type=snapshot.content_type(p,entry),
                                     headers=HEADERS, body=b)
            except Exception:
                errors["asset_read"] += 1
                try:
                    route.abort()
                except Error:
                    pass

        if not hasattr(ctx, "route_web_socket"):
            raise Rejection("startup", "browser_websocket_guard_unavailable")
        ctx.route("**/*", serve)
        def deny_socket(ws):
            intercepted["blocked_websocket"] += 1
            ws.close()
        ctx.route_web_socket("**/*", deny_socket)
        page = ctx.new_page()
        from tools.offline_browser_capabilities import install_disabled_capabilities
        install_disabled_capabilities(page,HEADERS["content-security-policy"])
        def allow_same_document_once():
            nonlocal doc_served
            doc_served=False
        install_reopen(page,ORIGIN+"/"+quote(subpath),allow_same_document_once)
        def deny_popup(p):
            if p != page:
                intercepted["blocked_popup"] += 1
                p.close()
        def deny_dialog(d):
            intercepted["blocked_dialog"] += 1
            d.dismiss()
        ctx.on("page", deny_popup)
        page.on("dialog", deny_dialog)
        page.on("pageerror", lambda _: errors.update(["page_error"]))
        page.set_default_timeout(1800)
        try:
            navigation=page.goto(ORIGIN + "/" + quote(subpath), timeout=7000, wait_until="domcontentloaded")
            page.wait_for_timeout(360)
        except Error:
            raise Rejection("startup", "document_unavailable") from None
        finally:
            initial=False
        if snapshot.compact_scope and any(k.startswith("blocked_") for k in intercepted):
            raise Rejection("startup","compact_original_webpage_requires_unavailable_resource")
        details = {"entry": entry, "intercepted": dict(intercepted),
                   "previewHealth": begin_preview(page,subpath,navigation,doc_served)}
        baseline = observed(page)
        declared_text_sample=prepared_text_sample(page,snapshot.raw(entry),intercepted)
        if declared_text_sample:
            details["textPreparation"]=declared_text_sample
            baseline=observed(page)
        from tools.native_markdown_editor import bind_declared as declared_markdown_workspace
        declared_markdown_workspace(page,snapshot.raw(entry))
        from tools.native_merge_grid_proof import settle_initial as settle_merge_grid
        settle_merge_grid(page)
        from tools.committed_sort_sample import for_page as committed_sort_example
        from tools.committed_sort_import_proof import identity as sort_example_identity
        page._studio_committed_sort_example=committed_sort_example(page,snapshot)
        locator = page.locator(SELECT)
        available = available_controls(page)
        check_preview_location(page,"startup")
        if mode == "inspect":
            # Merely discover a unique native link between two archive
            # documents; the current preview never follows it or changes.
            if not (intercepted["blocked_document"] or intercepted["blocked_script"]):
                from tools.visible_product_link import candidate as visible_product_link
                try:
                    hinted=visible_product_link(page,snapshot,entry)
                except Error:
                    hinted=None
                if hinted:
                    settled_preview(page)
                    details["visibleProductLink"]=hinted
            if not available and not baseline:
                raise Rejection("startup", "no_visible_document")
            native_calendars=[r for r in available if r.get("calendarPhase")=="calendar:open"]
            if len(native_calendars)==1:
                # Exploration may open exactly one genuine local calendar form. No
                # typing/commit occurs on this scout page or without a clean replay.
                from tools import native_calendar_scene as calendar
                end_watch=monitor_form_requests(page,True)
                try:
                    cal_plans=calendar.discover(page)
                    observed(page)
                except (ValueError,RuntimeError):cal_plans=[]
                finally:remote_attempt=end_watch()
                if remote_attempt:raise Rejection("action","calendar_form_exploration_attempted_navigation")
                return {**details,"available":available,"discoveredRoutes":cal_plans,"errors":dict(errors),"visibleNodes":len(baseline)}
            from scene_route import discover,click_allowed
            # Alternate native tab exploration is inert setup on this disposable
            # page. No date/measurement is submitted until replay from a fresh page.
            from tools.dated_record_flow import enabled_scout
            groups=local_inventory_plans(page,available)
            root_forms=native_form_plans(page,available)
            tab_routes=[]
            if not groups and not root_forms and enabled_scout(available) and not any(
                    r.get("datedFormKey") for r in available):
                from tools.dated_record_flow import scout
                watch=monitor_form_requests(page,True)
                try:tab_routes=scout(page,available,observed)
                finally:remote_attempt=watch()
                if remote_attempt:raise Rejection("action","passive_tab_exploration_attempted_navigation")
                if tab_routes:
                    return {**details,"available":available,"discoveredRoutes":tab_routes,
                            "errors":dict(errors),"visibleNodes":len(baseline)}
                # A rejected scout may have switched panes. Never plan a new
                # direct root action from an unbound alternate workspace.
                return {**details,"available":available,"discoveredRoutes":[],
                        "errors":dict(errors),"visibleNodes":len(baseline)}
            from tools.modal_record_action import discover as discover_record
            modal_routes=discover_record(page,SELECT,available) if not groups and not root_forms else []
            lead=discover(page,lambda p:p.locator(SELECT).evaluate_all(CONTROLS_JS),route_step,route_allowed,observed,
                          forms=native_form_plans) if not groups and not root_forms and not modal_routes and any(click_allowed(r) and not r.get("form") for r in available) else []
            return {**details, "available": available, "discoveredRoutes":groups+root_forms+modal_routes+lead, "errors": dict(errors),
                    "visibleNodes": len(baseline)}
        controls = {c["i"]: c for c in available}
        for p in plan[:1]:
            # Later controls may not exist until a real creation sheet opens.
            c = p["row"]
            actual = controls.get(c["i"], {})
            if any(actual.get(k) != c[k] for k in ("tag", "type", "label", "id")):
                raise Rejection("action", "candidate_changed_after_clean_launch")
        workspace=None
        if any(p["op"]=="workspace_markup" for p in plan):
            if len(plan)!=1:
                raise Rejection("action","local_markup_workspace_requires_one_native_write")
            workspace=prepare_markup_workspace(page,controls[plan[0]["row"]["i"]])
            baseline=observed(page)
        target = plan[-1]["row"]["i"]
        frames = []
        stream = []
        cdp = None
        if mode == "action" and len(plan) > 0:
            def frame_event(e):
                if len(stream) < 25:
                    stream.append((time.monotonic(), base64.b64decode(e["data"])))
                try:
                    cdp.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})
                except Error:
                    pass
            try:
                cdp = ctx.new_cdp_session(page)
            except Error:
                pass
            if cdp is not None:
                cdp.on("Page.screencastFrame", frame_event)
        def snap():
            observed(page)  # Sensitive pages never have an artifact written.
            frames.append((time.monotonic(), page.screenshot(type="jpeg", quality=92, caret="hide", timeout=3000)))
        visible = [baseline]
        surface_states=[surface_samples(page)]
        snap()
        calendar_before=None
        if any(p["op"]=="calendar_step" and p["value"]=="calendar:commit" for p in plan):
            from tools.native_calendar_scene import observe as calendar_observe
            date=plan[-1]["row"].get("calendarDate")
            if not isinstance(date,str) or not re.fullmatch(r"20[0-9]{2}-[0-9]{2}-[0-9]{2}",date):
                raise Rejection("action","calendar_date_not_bound_before_open")
            cal=calendar_observe(page,date)
            if not isinstance(cal,dict) or cal.get("stage")!="grid":
                raise Rejection("action","native_calendar_before_state_missing")
            calendar_before={"record":cal,"image":frames[0][1]}
        if cdp is not None:
            try:
                cdp.send("Page.startScreencast", {
                    "format": "jpeg", "quality": 91, "maxWidth": W, "maxHeight": H, "everyNthFrame": 1
                })
            except Error:
                cdp = None
        native_drop=None;native_raster=None;calculation_history_receipt=None;numeric_receipt=None;dated=None;dated_anchor=None;pixel_start=None;interval_receipt=None;palette_receipt=None;empty_palette_receipt=None;fragment_palette_receipt=None;gradient_position_receipt=None;empty_markdown_receipt=None;task_lanes_receipt=None;fixed_task_receipt=None;categorized_note_receipt=None;live_numeric_receipt=None;live_text_receipt=None;data_reduction_receipt=None;shadow_receipt=None;filter_receipt=None;merge_grid_receipt=None;table_sort_receipt=None;table_import_receipt=None;typing_progress=None;document_title_receipt=None;rich_heading_receipt=None;keypad_receipt=None;keypad_precommit=None;raster_range_receipt=None
        record_execution=None;record_observations=[];paired_table_receipt=None;saved_document_receipt=None;note_collection_receipt=None;note_sidebar_receipt=None;body_note_receipt=None
        rebuilt_csv_import=None
        from tools import nested_article_action as A
        article=None;article_states=[]
        from tools.local_named_collection_flow import start as named_start,Unverified as NamedUnverified
        nested=named_start(plan)
        svg_series_mode=any(p["op"]=="svg_series" for p in plan)
        svg_series_states=[]
        if svg_series_mode:
            if len(plan)!=1:raise Rejection("action","native_svg_series_requires_one_control")
            from tools.native_svg_series import observe as observed_svg_series
            svg_series_states.append(observed_svg_series(page))
        end_form_watch=monitor_form_requests(page,svg_series_mode or nested is not None or any(p["op"] in (A.OP,paired_table.OP,saved_document.OP,note_collection.OP,note_sidebar.OP,body_note.OP,calculation_history.OP,empty_palette.OP,fragment_palette.OP,gradient_position.OP,empty_markdown.OP,task_lanes.OP,fixed_task.OP,categorized_note.OP) for p in plan) or inventory_actions(plan) or any(p["row"].get("formKey") or p["op"] in ("record_create","workspace_markup","drop_markup","board_play","timer_transport","raster_scene","quiz_step","calendar_step","fill_native_markup","numeric_panel","local_tab","dated_record","pixel_grid","interval_task","palette_step","live_numeric_step","live_text_step","text_metrics_step","merge_grid_step","table_sort_step","table_import_step","typing_complete","document_title_preview","rich_heading_preview","keypad_calculate") for p in plan))
        try:
            # Execute setup equally for controls and treatments, and then replace
            # the final real action with hover/focus in the negative control.
            for i, p in enumerate(plan):
                check_preview_location(page)
                c = p["row"]
                live = {r["i"]: r for r in available_controls(page)}.get(c["i"], {})
                if not all(live.get(k) == c[k] for k in ("tag", "type", "id", "label")):
                    raise Rejection("action", "candidate_changed_before_action")
                if p.get("workflowScope") is not None and (not workflow_scope(p["workflowScope"]) or live.get("scopeKey")!=p["workflowScope"]):
                    raise Rejection("action","native_workflow_scope_changed_before_action")
                if live.get("form") or c.get("formKey"):
                    if (not live.get("form") or any(not c.get(k) or c.get(k)!=live.get(k) for k in ("formKey","formDomain"))):
                        raise Rejection("action","local_form_ownership_changed")
                    authorize_form_step(page,live,p["op"],p["value"])
                if p["op"]=="text_metrics_step" and (len(plan)!=1 or not c.get("textMetricsKey") or any(
                        c.get(k)!=live.get(k) for k in ("textMetricsKey","textMetricsPhase"))):
                    raise Rejection("action","text_metrics_workspace_identity_changed")
                if p["op"]=="live_text_step" and (len(plan)!=1 or not c.get("liveTextKey") or any(
                        c.get(k)!=live.get(k) for k in ("liveTextKey","liveTextPhase"))):
                    raise Rejection("action","live_text_workspace_identity_changed")
                if p["op"]=="live_numeric_step" and (len(plan)!=1 or not c.get("liveNumericKey") or any(
                        c.get(k)!=live.get(k) for k in ("liveNumericKey","liveNumericPhase"))):
                    raise Rejection("action","live_numeric_workspace_identity_changed")
                if p["op"]=="palette_step" and (len(plan)!=1 or not c.get("paletteKey") or any(
                        c.get(k)!=live.get(k) for k in ("paletteKey","palettePhase"))):
                    raise Rejection("action","palette_native_workspace_identity_changed")
                if p["op"]=="interval_task" and (len(plan)!=1 or not c.get("intervalChartKey") or any(
                        c.get(k)!=live.get(k) for k in ("intervalChartKey","intervalKey","intervalPhase"))):
                    raise Rejection("action","interval_native_workspace_identity_changed")
                if p["op"]=="pixel_grid":
                    if len(plan)!=1 or not c.get("pixelGridKey") or any(
                            c.get(k)!=live.get(k) for k in ("pixelGridKey","pixelGridSize","pixelGridInputKey")):
                        raise Rejection("action","native_pixel_grid_identity_changed")
                    live=prepare_pixel(page,live,p['value'])
                    surface_states[0]=surface_samples(page)
                    snap()
                    pixel_start=frames[-1]
                if p["op"]=="local_tab" and any(c.get(k)!=live.get(k) for k in ("localTabKey","localTabSlot","localTabTarget")):
                    raise Rejection("action","bound_local_tab_identity_changed")
                if p["op"]=="dated_record" and (i!=len(plan)-1 or not c.get("datedFormKey") or c.get("datedFormKey")!=live.get("datedFormKey")):
                    raise Rejection("action","native_dated_form_identity_changed")
                if p["op"]=="numeric_panel" and (not c.get("numericPanelKey") or any(
                        c.get(k)!=live.get(k) for k in ("numericPanelKey","numericSlot"))):
                    raise Rejection("action","numeric_panel_identity_changed")
                if p["op"]=="workspace_markup" and (not c.get("workspaceKey") or c["workspaceKey"]!=live.get("workspaceKey")):
                    raise Rejection("action","local_markup_workspace_identity_changed")
                if p["op"]=="fill_native_markup" and (not c.get("markupKey") or any(
                        c.get(k)!=live.get(k) for k in ("markupKey","markupPreviewKey"))):
                    raise Rejection("action","native_markdown_editor_or_preview_identity_changed")
                if p["op"]=="fill_markup" and (not c.get("markupId") or any(
                        c.get(k)!=live.get(k) for k in ("markupId","markupBasis","markupPreviewId"))):
                    raise Rejection("action","markup_editor_identity_changed")
                if p["op"]=="raster_scene" and any(live.get(k)!=c.get(k) for k in ("rasterKey","rasterRole","rasterRangeKey","rasterRangeMode","pickerKey")):
                    raise Rejection("action","native_raster_surface_or_control_changed")
                if p["op"]=="calendar_step":
                    keys=("calendarKey","calendarSlot","calendarPhase") if p["value"]=="calendar:open" else ("calendarKey","calendarSlot","calendarPhase","calendarDate","calendarDefaultDate")
                    if any(live.get(k)!=c.get(k) for k in keys):
                        raise Rejection("action","native_calendar_identity_changed")
                    if p["value"]=="calendar:open" and c.get("calendarDate"):
                        live=dict(live,calendarDate=c["calendarDate"],calendarDefaultDate=c.get("calendarDefaultDate"))
                if p["op"]=="quiz_step" and any(live.get(k)!=c.get(k) for k in ("quizKey","quizSlot","quizPhase")):
                    raise Rejection("action","native_quiz_identity_changed")
                if p["op"]=="timer_transport" and any(live.get(k)!=c.get(k) for k in ("timerKey","timerSlot","timerPhase")):
                    raise Rejection("action","native_timer_identity_changed")
                if p["op"]=="board_play" and any(live.get(k)!=c.get(k) for k in ("boardKey","boardSlot","boardPhase")):
                    raise Rejection("action","native_board_identity_changed")
                if p["op"]=="drop_markup" and (not c.get("dropKey") or c["dropKey"]!=live.get("dropKey")):
                    raise Rejection("action","markdown_drop_region_changed")
                if c.get("collectionKey") or c.get("inventoryQuantity"):
                    live=authorize_inventory_step(page,live,p["op"],p["value"],c)
                el = actual_locator(page,live)
                if p["op"]=="svg_series" and not all(c.get(k) and c[k]==live.get(k) for k in ("svgKey","ownerKey","buttonKey")):
                    raise Rejection("action","native_svg_series_control_changed")
                if nested:
                    def native_before_commit():
                        snap()
                        return frames[-1]
                    if end_form_watch.pending():raise NamedUnverified("named_collection_attempted_service_or_navigation")
                    nested.step(page,i,live,native_before_commit)
                    if end_form_watch.pending():raise NamedUnverified("named_collection_attempted_service_or_navigation")
                if p["op"]=="calendar_step" and p["value"]=="calendar:commit":
                    surface_states[0]=surface_samples(page)
                if p["op"]=="dated_record":
                    def history_snap():
                        snap()
                        return frames[-1]
                    dated_anchor=prepare_dated_camera(page,history_snap)
                    surface_states[0]=dated_anchor["surface"]
                if p["op"]==A.OP:
                    if len(plan)!=1 or not A.allowed(live,p["value"],c):
                        raise Rejection("action","native_workspace_exact_identity_unverified")
                    def guard_article():
                        observed(page)
                        if end_form_watch.pending():raise A.Rejected("native_workspace_attempted_service_or_navigation")
                    def empty_photo():
                        snap()
                        return frames[-1]
                    article=A.perform(page,live,p["value"],negative=mode=="control",guard=guard_article,checkpoint=empty_photo)
                elif p["op"]=="record_create":
                    if len(plan)!=1:raise Rejection("action","local_record_requires_one_modal_workflow")
                    from tools import modal_record_action as M
                    try:
                        live,_=M.restore(page,SELECT,live,c)
                        record_execution=M.perform(page,SELECT,live,p["value"],negative=mode=="control",strict_observed=observed)
                    except M.Rejected as e:raise Rejection("action",str(e)) from None
                    record_observations=[record_execution["before"]]
                elif p["op"]==body_note.OP:
                    if len(plan)!=1 or any(c.get(k)!=live.get(k) for k in ("bodyNoteScope","bodyNoteOwner","bodyNoteButton","url")):
                        raise Rejection("action","body_note_candidate_identity_changed")
                    body_note_receipt=body_note_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==note_sidebar.OP:
                    if len(plan)!=1 or not c.get("noteSidebarKey") or c["noteSidebarKey"]!=live.get("noteSidebarKey"):
                        raise Rejection("action","note_sidebar_candidate_identity_changed")
                    note_sidebar_receipt=note_sidebar_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==note_collection.OP:
                    if len(plan)!=1 or not c.get("noteCollectionKey") or c["noteCollectionKey"]!=live.get("noteCollectionKey"):
                        raise Rejection("action","note_collection_candidate_identity_changed")
                    note_collection_receipt=add_note_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==saved_document.OP:
                    if len(plan)!=1 or not c.get("savedDocumentKey") or c["savedDocumentKey"]!=live.get("savedDocumentKey"):
                        raise Rejection("action","saved_document_candidate_identity_changed")
                    saved_document_receipt=save_document_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==paired_table.OP:
                    if len(plan)!=1 or not c.get("pairedTableKey") or c["pairedTableKey"]!=live.get("pairedTableKey"):
                        raise Rejection("action","paired_table_candidate_identity_changed")
                    paired_table_receipt=paired_table_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==categorized_note.OP:
                    if len(plan)!=1 or live.get("localRecordKey")!=c.get("localRecordKey"):
                        raise Rejection("action","categorized_note_candidate_changed")
                    try:categorized_note_receipt=categorized_note.perform(page,live,p["value"],control=mode=="control",checkpoint=snap,retain_result=False)
                    except categorized_note.Rejected as exc:raise Rejection("action",str(exc)) from None
                elif p["op"]==fixed_task.OP:
                    if len(plan)!=1 or live.get("fixedBoardKey")!=c.get("fixedBoardKey"):
                        raise Rejection("action","fixed_task_board_candidate_changed")
                    try:fixed_task_receipt=fixed_task.perform(page,live,control=mode=="control",checkpoint=snap,retain_result=False)
                    except fixed_task.Rejected as exc:raise Rejection("action",str(exc)) from None
                elif p["op"]==task_lanes.OP:
                    if len(plan)!=1 or live.get("taskLaneKey")!=c.get("taskLaneKey"):
                        raise Rejection("action","task_board_candidate_changed")
                    try:task_lanes_receipt=task_lanes.perform(page,live,p["value"],control=mode=="control",checkpoint=snap,retain_result=False)
                    except task_lanes.Rejected as exc:raise Rejection("action",str(exc)) from None
                elif p["op"]==empty_markdown.OP:
                    if len(plan)!=1 or live.get("markdownEditorId")!=c.get("markdownEditorId"):
                        raise Rejection("action","empty_markdown_candidate_changed")
                    empty_markdown_receipt=empty_markdown_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==gradient_position.OP:
                    gradient_position_receipt=gradient_position.run(page,live,p["value"],control=mode=="control",
                            snapshot=snapshot,entry=entry,checkpoint=snap)
                    if not gradient_position_receipt:raise Rejection("result","gradient_position_original_witness_unverified")
                elif p["op"]==fragment_palette.OP:
                    if len(plan)!=1 or not c.get("fragmentPaletteKey") or c["fragmentPaletteKey"]!=live.get("fragmentPaletteKey"):
                        raise Rejection("action","fragment_palette_candidate_changed")
                    fragment_palette_receipt=fragment_palette_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==empty_palette.OP:
                    if len(plan)!=1 or not c.get("emptyPaletteKey") or c["emptyPaletteKey"]!=live.get("emptyPaletteKey"):
                        raise Rejection("action","empty_palette_candidate_changed")
                    empty_palette_receipt=empty_palette_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                elif p["op"]==calculation_history.OP:
                    if len(plan)!=1 or not c.get("calculationHistoryKey") or c["calculationHistoryKey"]!=live.get("calculationHistoryKey"):
                        raise Rejection("action","calculation_history_candidate_changed")
                    calculation_history_receipt=calculation_history_action(page,live,p["value"],control=mode=="control",checkpoint=snap)
                    native=calculation_history_receipt
                elif p["op"]=="keypad_calculate":
                    if len(plan)!=1 or not c.get("keypadKey") or c["keypadKey"]!=live.get("keypadKey"):
                        raise Rejection("action","keypad_candidate_identity_changed")
                    def keypad_checkpoint():
                        nonlocal keypad_precommit
                        snap()
                        keypad_precommit=frames[-1]
                    keypad_receipt=keypad_action(page,live,p["value"],control=mode=="control",checkpoint=keypad_checkpoint)
                    native=keypad_receipt
                elif p["op"]=="rich_heading_preview":
                    if len(plan)!=1 or not c.get("richHeadingKey") or any(c.get(k)!=live.get(k) for k in ("richHeadingKey","richToggleKey")):
                        raise Rejection("action","native_rich_heading_identity_changed")
                    rich_heading_receipt=native_rich_heading_action(page,live,p["value"],control=mode=="control")
                elif p["op"]=="document_title_preview":
                    if len(plan)!=1 or not c.get("documentTitleKey") or any(c.get(k)!=live.get(k) for k in ("documentTitleKey","titleToggleKey")):
                        raise Rejection("action","native_document_title_identity_changed")
                    document_title_receipt=native_document_title_action(page,live,p["value"],control=mode=="control")
                elif p["op"]=="typing_complete":
                    if len(plan)!=1 or not c.get("typingKey") or any(c.get(k)!=live.get(k) for k in ("typingKey","typingProbe")):
                        raise Rejection("action","native_typing_workspace_identity_changed")
                    def typing_checkpoint():
                        nonlocal typing_progress
                        from tools.native_typing_completion import observe as observe_typing
                        fact=observe_typing(page)
                        observed(page)
                        picture=time.monotonic(),page.screenshot(type="jpeg",quality=92,caret="hide",timeout=3000)
                        typing_progress={"fact":fact,"frame":picture}
                    native=typing_completion_action(page,live,p["value"],control=mode=="control",checkpoint=typing_checkpoint)
                elif len(plan)==1 and p["op"]=="choose_sample" and p["value"]==rebuilt_csv.KEY and (
                       rebuilt_csv.can_bind_import(page,live)):
                    rebuilt_csv_import=rebuilt_csv.perform_import(page,live,control=mode=="control")
                    if not rebuilt_csv_import:
                        raise Rejection("result","original_csv_editor_transition_not_verified")
                    frames[:]=rebuilt_csv_import["frames"][:]
                    native=None
                elif i == len(plan) - 1 and mode == "control":
                    native=hover_action(page,live,el,p["op"],p["value"])
                    if p["op"]=="numeric_panel":numeric_receipt=native
                    if p["op"]=="interval_task":interval_receipt=native
                    if p["op"]=="palette_step":palette_receipt=native
                    if p["op"]=="live_numeric_step":live_numeric_receipt=native
                    if p["op"] in ("live_text_step","text_metrics_step"):live_text_receipt=native
                    if p["op"]=="dated_record":dated=dated_receipt(native,dated_anchor)
                else:
                    native=apply_action(page,live,el,p["op"],p["value"])
                    if p["op"]=="numeric_panel":numeric_receipt=native
                    if p["op"]=="interval_task":interval_receipt=native
                    if p["op"]=="palette_step":palette_receipt=native
                    if p["op"]=="live_numeric_step":live_numeric_receipt=native
                    if p["op"] in ("live_text_step","text_metrics_step"):live_text_receipt=native
                    if p["op"]=="dated_record":dated=dated_receipt(native,dated_anchor)
                    if p["op"]=="drop_markup":native_drop=native
                    if p["op"]=="raster_scene" and p["value"]=="raster:import":native_raster=native
                if p["op"]=="raster_scene" and live.get("rasterRangeKey"):raster_range_receipt=native
                if p["op"]=="table_import_step":table_import_receipt=native
                if p["op"]=="table_sort_step":table_sort_receipt=native
                if p["op"]=="merge_grid_step":merge_grid_receipt=native
                if p["op"]=="filter_step":filter_receipt=native
                if p["op"]=="shadow_step":shadow_receipt=native
                if p["op"]=="data_reduction" or (p["op"]=="choose_sample" and p["value"]=="sample:csv-dedup"):
                    if not isinstance(native,dict):raise Rejection("action","data_reduction_action_receipt_missing")
                    data_reduction_receipt=native.get("dataReductionReceipt",native)
                page.wait_for_timeout(110)
                observed(page)
            if dated:dated["datedViewportShift"]=position_dated_camera(page,dated_anchor)
            page.mouse.move(2, 2)
            # Give a documented board animation/move-settle window the same time
            # in both positive and negative sessions. No state is skipped.
            temporal=any(p["op"]=="timer_transport" for p in plan)
            # Observe the same late windows after positive click and matched hover.
            page.wait_for_timeout(1250 if numeric_receipt else 1150 if temporal else 980 if any(p["op"]=="board_play" and p["value"]=="board:turn" for p in plan) else 400)
            visible.append(observed(page))
            surface_states.append(surface_samples(page))
            if record_execution:record_observations.append(M.record_state(page,live,p["value"]))
            if article:article_states.append(A.state(page,live,article))
            if nested:nested.snapshot(page)
            if svg_series_mode:svg_series_states.append(observed_svg_series(page))
            snap()
            page.wait_for_timeout(1200 if temporal else 420)
            visible.append(observed(page))
            surface_states.append(surface_samples(page))
            if record_execution:record_observations.append(M.record_state(page,live,p["value"]))
            if article:article_states.append(A.state(page,live,article))
            if nested:nested.snapshot(page)
            if svg_series_mode:svg_series_states.append(observed_svg_series(page))
            snap()
        except (NamedUnverified,A.Rejected) as exc:
            raise Rejection("action",str(exc)) from None
        except Error:
            raise Rejection("action", "input_not_executed") from None
        finally:
            remote_form_attempt=end_form_watch()
            if cdp is not None:
                try:
                    cdp.send("Page.stopScreencast")
                except Error:
                    pass
        if remote_form_attempt:raise Rejection("action","local_form_attempted_service_or_navigation")
        final_health = settled_preview(page)
        if categorized_note_receipt:
            try:categorized_note_receipt=categorized_note.retain(page,categorized_note_receipt)
            except categorized_note.Rejected as exc:raise Rejection("result",str(exc)) from None
        if fixed_task_receipt:
            try:fixed_task_receipt=fixed_task.retain(page,fixed_task_receipt)
            except fixed_task.Rejected as exc:raise Rejection("result",str(exc)) from None
        if task_lanes_receipt:
            try:task_lanes_receipt=task_lanes.retain(page,task_lanes_receipt)
            except task_lanes.Rejected as exc:raise Rejection("result",str(exc)) from None
        restored_doc=None;restored_note=None;restored_sidebar=None;sidebar_frames=[];sidebar_save_frames=[]
        body_note_saved=[];body_note_reopened=[];restored_body_note=None
        if body_note_receipt:
            snap()
            body_note_saved=[frames[0],frames[-1]]
            restored_body_note=check_body_note(page,body_note_receipt)
            snap()
            page.wait_for_timeout(145)
            if not body_note.stable_after_reopen(page,restored_body_note):
                raise Rejection("result","body_note_changed_after_reopen")
            snap()
            body_note_reopened=[frames[0],frames[-1]]
        if note_sidebar_receipt:
            sidebar_save_frames=list(frames)
            def sidebar_checkpoint():
                snap()
                sidebar_frames.append(frames[-1])
            restored_sidebar=check_note_sidebar(page,note_sidebar_receipt,sidebar_checkpoint)
            if not sidebar_frames:sidebar_checkpoint()
            page.wait_for_timeout(120)
            if not note_sidebar.stable_after_readback(page,restored_sidebar):
                raise Rejection("result","note_sidebar_body_changed_after_readback")
            sidebar_checkpoint()
        if note_collection_receipt:
            restored_note=check_note_collection(page,note_collection_receipt)
            snap()
            page.wait_for_timeout(145)
            if not note_collection.stable_after_reopen(page,restored_note):
                raise Rejection("result","note_card_changed_after_reopen")
            snap()
        if saved_document_receipt:
            restored_doc=check_saved_document(page,saved_document_receipt)
            snap()
            page.wait_for_timeout(145)
            if not saved_document.stable_after_reopen(page,restored_doc):
                raise Rejection("result","saved_document_changed_after_reopen")
            snap()
        from tools.verified_seed_handoff import scout as scout_followup
        try:
            followup = None if saved_document_receipt or note_collection_receipt or note_sidebar_receipt or body_note_receipt else scout_followup(page,plan)
        except (Error,ValueError):
            followup = None  # Missing hints cannot reject a verified seed or widen the action plan.
        nested_proof={}
        try:
            if nested:
                nested_proof=nested.output(frames,mode=="control")
                nested_proof["recordRetained"]=nested.retained(page,monitor_form_requests,observed) if mode!="control" else None
        except NamedUnverified as exc:
            raise Rejection("action",str(exc)) from None
        article_proof={}
        if article:
            try:
                page._studio_check_retained_state()
                observed(page)
                article_proof=A.proof_output(article,*article_states,A.state(page,live,article,reopened=True),frames)
            except A.Rejected as exc:
                raise Rejection("result",str(exc)) from None
        record_retained=M.retained(page,live,record_execution) if record_execution and mode!="control" else None
        card_saved=inventory_retained(page,plan) if mode!="control" and inventory_actions(plan) else None
        retained=retention_if_needed(page,surface_states,plan) if mode!="control" and not inventory_actions(plan) and not record_execution and not nested and not article else []
        alt=alternate_fields(page,plan) if mode!="control" and not retained and not inventory_actions(plan) and not record_execution and not nested and not article and not saved_document_receipt and not note_collection_receipt and not note_sidebar_receipt and not body_note_receipt else None
        if snapshot.compact_scope and any(k.startswith("blocked_") for k in intercepted):
            raise Rejection("action","compact_native_action_requested_unavailable_resource")
        return {"previewHealth": details["previewHealth"], "previewSettled": final_health,"nativeFollowupHint":followup,
                "frames": frames, "stream": stream, "visible": visible, "surfaces":surface_states, "retained":retained, "alternate":alt,"inventoryRetained":card_saved, "intercepted": dict(intercepted),
                "errors": dict(errors), "target": target,
                **({"recordExecution":record_execution,"recordObservations":record_observations,
                    "recordRetained":record_retained,"surfaceFrames":[frames[0],frames[-2],frames[-1]]} if record_execution else {}),
                **nested_proof,**article_proof,**({"svgSeriesStates":svg_series_states} if svg_series_mode else {}),
                "calculationHistoryReceipt":calculation_history_receipt,"bodyNoteReceipt":body_note_receipt,"bodyNoteRetained":restored_body_note,"bodyNoteSaveFrames":body_note_saved,"bodyNoteRetainedFrames":body_note_reopened,"noteSidebarReceipt":note_sidebar_receipt,"noteSidebarRetained":restored_sidebar,"noteSidebarRetainedFrames":sidebar_frames,"noteSidebarSaveFrames":sidebar_save_frames,"noteCollectionReceipt":note_collection_receipt,"noteCollectionRetained":restored_note,"savedDocumentReceipt":saved_document_receipt,"savedDocumentRetained":restored_doc,"pairedTableReceipt":paired_table_receipt,"workspaceMarkup":workspace,"keypadReceipt":keypad_receipt,"keypadBeforeCommitFrame":keypad_precommit,"typingProgress":typing_progress,"documentTitleReceipt":document_title_receipt,"richHeadingReceipt":rich_heading_receipt,"nativeDrop":native_drop,"sceneReceipt":native_raster,"rasterRangeReceipt":raster_range_receipt,"numericReceipt":numeric_receipt,
                "calendarBefore":calendar_before,"datedReceipt":dated,"intervalReceipt":interval_receipt,"paletteReceipt":palette_receipt,"emptyPaletteReceipt":empty_palette_receipt,"fragmentPaletteReceipt":fragment_palette_receipt,"gradientPositionReceipt":gradient_position_receipt,"emptyMarkdownReceipt":empty_markdown_receipt,"taskLanesReceipt":task_lanes_receipt,"fixedTaskReceipt":fixed_task_receipt,"categorizedNoteReceipt":categorized_note_receipt,"liveNumericReceipt":live_numeric_receipt,"liveTextReceipt":live_text_receipt,"dataReductionReceipt":data_reduction_receipt,"shadowReceipt":shadow_receipt,"filterReceipt":filter_receipt,"mergeGridReceipt":merge_grid_receipt,"tableSortReceipt":table_sort_receipt,"tableImportReceipt":table_import_receipt,
                "committedSortSample":sort_example_identity(page._studio_committed_sort_example),
                "committedSortImport":getattr(page,"_studio_committed_sort_delivery",None),"textPreparation":declared_text_sample,
                "rebuiltCsvImport":rebuilt_csv_import,
                **({"surfaceFrames":[dated_anchor["frame"],frames[-2],frames[-1]]} if dated else
                   {"surfaceFrames":[pixel_start,frames[-2],frames[-1]]} if pixel_start else {})}
    finally:
        ctx.close()


def take_put(out, number, plan, negative, first, replay, check):
    from PIL import Image
    target = plan[-1]
    x, y, w, h = (first["nestedArticle"]["controlBoxes"][0] if target["op"]=="nested_article" else target["row"]["box"])
    ctl = [(x + w/2)/W, (y + h/2)/H, w/W, h/H]
    name = "take%02d" % number
    file = out / (name + ".clip")
    start, end = first["frames"][0][0], first["frames"][-1][0]
    # Keep real CDP frames only when we have a real sequence. If the page did not
    # paint between steps, say so explicitly; the fallback is sampled proof.
    stream = []
    prior = b""
    for t, img in first["stream"]:
        if img == prior or not start + .03 <= t <= end - .04:
            continue
        with Image.open(io.BytesIO(img)) as im:
            if im.size != (W, H):
                continue
        stream.append((t, img))
        prior = img
    frames = sorted(first["frames"] + stream, key=lambda pair: pair[0])
    times = [round((t - start) / max(end - start, 0.01), 5) for t, _ in frames]
    try:media_budget.enough_for(out,sum(len(b) for _,b in frames)+len(negative['frames'][-1][1])+len(replay['frames'][-1][1])+250000)
    except ValueError:raise Rejection('result','c_disk_reserved_evidence_retained_without_film') from None
    with zipfile.ZipFile(file, "x", compression=zipfile.ZIP_STORED) as z:
        for i, (_, image) in enumerate(frames):
            z.writestr(str(i) + ".jpg", image)
    artifacts = {}
    for tag, frame in (("control", negative["frames"][-1][1]), ("replay", replay["frames"][-1][1])):
        fname = name + "-" + tag + ".jpg"
        with (out / fname).open("xb") as f:
            f.write(frame)
        artifacts[tag] = {"file": fname, "sha256": hashlib.sha256(frame).hexdigest()}
    with file.open("rb") as f:
        sha = digest(f)
    evidence = {"capture": "screencast_and_samples" if len(stream) > 1 else "sampled_result",
                "intermediateFrames": len(stream), "file": file.name, "sha256": sha,
                "negativeAndReplay": artifacts,"demoInputs":[local_samples.dataset(s["value"])["identity"] for s in plan if s["op"] in SAMPLE_OPS],**check}
    row = {"id": number, "file": file.name, "times": times, "hash": sha, "effect": check["region"],
           "point": ctl[:2], "control": ctl, "op": target["op"], "kind": target["row"]["tag"],
           "label": target["row"]["label"], "value": target["value"], "pixels": check["pixels"],
           "purpose": "Verify visible response to " + target["row"]["label"],
           "proved": True, "after": " | ".join(check["matched"]), "change": " | ".join(check["matched"]),
           "before": "", "steps": label_rows(plan), "capture": evidence["capture"],
           "nativeSurface":check.get("surface"), "nativeTargetROI":check.get("targetROI") or check["region"]}
    return row, evidence


def reject_put(out, number, n, a, b):
    try:media_budget.enough_for(out,sum(len(arr['frames'][i][1]) for arr,i in ((a,0),(n,-1),(a,-1),(b,-1)))+20000)
    except ValueError:return {'status':'not_saved_disk_reserve'}
    samples = {}
    for tag, frame in (("before", a["frames"][0][1]), ("hover", n["frames"][-1][1]),
                       ("observed", a["frames"][-1][1]), ("replay", b["frames"][-1][1])):
        name = "reject-%02d-%s.jpg" % (number, tag)
        with (out / name).open("xb") as f:
            f.write(frame)
        samples[tag] = {"file": name, "sha256": hashlib.sha256(frame).hexdigest()}
    return samples


def timestamp():
    return datetime.now(timezone.utc).isoformat()


def base_report(args):
    with Path(__file__).open("rb") as source:
        identity = digest(source)
    return {"schema": SCHEMA, "repo": args.repo, "revision": args.revision, "runId": args.run_id,
            "selectedEntry":getattr(args,"entry",None) or None,"entrySelection":"operator-selected-entry" if getattr(args,"entry",None) else "automatic",
            "runnerSha256": identity, "archiveSha256": None, "startedAt": timestamp(),
            "status": "failed", "failureStage": "input", "reason": "not_started",
            "previewContract": "studio/ready-preview/v2",
            "evidence": [], "runs": [], "filmPass": False, "offline": True,
            "artifactScope": "visible static UI proof only; captured actions are independent clean sessions"}


def finish(report, stage, reason):
    report.update(status="verified" if stage is None else "failed", failureStage=stage, reason=reason)


def save_progress(out, report):
    tmp = out / "partial.tmp"
    with tmp.open("w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False)
    tmp.replace(out / "partial.json")


def handle_browser(args, out, snapshot, report):
    from tools.scene_intent import rank as rank_existing
    from tools.workflow_hints import scan as study_tests,matched_plan
    from tools.preview_contract import bind_replays
    from tools.verified_seed_handoff import handoff as seed_handoff
    from playwright.sync_api import sync_playwright, Error
    deadline = time.monotonic() + 75
    selected=getattr(args,"entry",None)
    triage=snapshot.entry_triage()
    report['entryTriage']={**triage,'rows':triage['rows'][:22]}
    study=study_tests(snapshot)
    report['operationStudy']=study['stats']
    if selected and (not path_ok(selected) or selected not in snapshot.entries(limit=8,manual=True)):raise Rejection("build","selected_entry_not_in_verified_archive_candidates")
    entries = [selected] if selected else snapshot.entries()
    if snapshot.compact_scope:
        if selected or "index.html" not in entries:
            raise Rejection("build","compact_original_root_webpage_not_available")
        entries=["index.html"]
    if not entries:
        for row in (r for r in triage["rows"] if r["allow"]!="automatic"):
            if len(report["runs"])>=6:break
            report["runs"].append({"entry":row["path"],"stage":"build","reason":row["reason"]})
        why="project_requires_declared_offline_build" if triage["requiresLockedBuild"] else "project_requires_isolated_service" if triage["declaresService"] else "only_reference_pages_not_product" if triage["rows"] else "no_offline_html_entry"
        raise Rejection("build",why)
    from tools.vue2_static_precompile import PENDING as VUE_PENDING
    candidates = []
    vue_pending=set()
    for entry in entries:
        issue = snapshot.references(entry)
        if snapshot.compact_scope and (issue==VUE_PENDING or snapshot.generated.get(entry) or snapshot.virtual.get(entry)):
            issue="compact_needs_original_committed_browser_files"
        if issue==VUE_PENDING:
            candidates.append(entry)
            vue_pending.add(entry)
        elif issue:
            report["runs"].append({"entry": entry, "stage": "build", "reason": issue, "moduleLocation":snapshot.build_failures.get(entry),
                                   "staticModulePreflight":snapshot.module_preflights.get(entry)})
        else:
            candidates.append(entry)
    if not candidates:
        reasons={r.get("reason") for r in report["runs"] if r.get("stage")=="build"}
        one=next(iter(reasons)) if len(reasons)==1 else None
        precise=isinstance(one,str) and (
            one in ("external_script_required","unbuilt_or_missing_script","unsupported_script_reference") or
            re.fullmatch(r"(?:tailwind|theme|class|offline_typescript|cdn|vue)_[a-zA-Z0-9 _-]{1,98}",one))
        if one and (precise or all(snapshot.module_preflights.get(e,{}).get("status")=="blocked" for e in entries)):
            why=one
        else:
            why="project_requires_declared_offline_build" if triage["requiresLockedBuild"] else "project_requires_isolated_service" if triage["declaresService"] else "no_entry_with_bundled_dependencies"
        raise Rejection("build",why)
    takes = []
    seen = set()
    pending = list(candidates)
    visited = set()
    author_handoff = None
    deepest, why = "startup", "no_eligible_entry_started"
    def update(stage, reason):
        nonlocal deepest, why
        order = ("startup", "action", "result")
        if order.index(stage) >= order.index(deepest):
            deepest, why = stage, reason
    with sync_playwright() as pw:
        try:
            browser = pw.chromium.launch(channel="msedge", headless=True, chromium_sandbox=True,
                timeout=14000, args=[
                    "--disable-background-networking", "--disable-sync", "--disable-extensions",
                    "--disable-component-update", "--disable-domain-reliability", "--dns-prefetch-disable",
                    "--no-first-run", "--host-resolver-rules=MAP * ~NOTFOUND",
                    "--proxy-server=http://preview-deny.invalid:9", "--proxy-bypass-list=<-loopback>",
                    "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
                ])
        except Error:
            raise Rejection("startup", "edge_sandbox_unavailable") from None
        try:
            report["browser"] = {"engine": "Edge Chromium", "version": browser.version,
                                 "sandboxRequested": True, "offlineRouting": True}
            while pending:
                if time.monotonic() > deadline:
                    break
                entry=pending.pop(0)
                if entry in visited:
                    continue
                visited.add(entry)
                if entry in vue_pending:
                    issue=snapshot.references(entry,browser=browser)
                    if issue:
                        report["runs"].append({"entry":entry,"stage":"build","reason":issue})
                        if deepest=="startup" and why=="no_eligible_entry_started":why=issue
                        continue
                group = {"entry": entry, "entrySource":snapshot.entry_record(entry)["kind"], "stage": "startup", "attempts": [], "staticBuild": snapshot.build_receipts.get(entry) or {"mode":"committed-static-assets","hostExecutedProjectCode":False}}
                group["staticModulePreflight"]=snapshot.module_preflights.get(entry)
                if author_handoff and author_handoff["to"]==entry:
                    group["entryHandoffFrom"]=author_handoff["from"]
                    author_handoff["status"]="trying_independently"
                report["runs"].append(group)
                save_progress(out, report)
                try:
                    found = observe(browser, snapshot, entry, [], "inspect")
                except Rejection as e:
                    group.update(stage=e.stage, reason=e.reason)
                    if author_handoff and author_handoff["to"]==entry:
                        author_handoff.update(status="attempt_refused",reason=e.reason)
                    update(e.stage, e.reason)
                    continue
                if author_handoff and author_handoff["to"]==entry:
                    author_handoff["status"]="opened_verified_document"
                discovered=found.pop('discoveredRoutes',[]); visible=found.pop('available'); schedule=discovered+plans(visible);group['guidedLocalRoutes']=len(discovered)
                # Pause is only a meaningful experiment after independently
                # establishing a running clock; never seed it from an idle page.
                schedule=[p for p in schedule if not any(s['op']=='timer_transport' and s['value']=='timer:pause' for s in p)]
                schedule=[p for p in schedule if not any(s["op"]=="raster_scene" and s["value"] in ("raster:grayscale","raster:brightness") or
                          s["op"]=="quiz_step" and s["value"]!="quiz:start" or
                          s["op"]=="calendar_step" and s["value"]=="calendar:day" or
                          s["op"]=="pixel_grid" and s["value"]!="grid:outline" or
                          s["op"]=="interval_task" and s["value"]!="interval:create" or
                          s["op"]=="palette_step" and s["value"]!="palette:generate" or
                          s["op"]=="live_numeric_step" and s["value"]!="live-numeric:first" or
                          s["op"]=="live_text_step" and s["value"]!="live-text:first" or
                          s["op"]=="text_metrics_step" and s["value"]!="text-metrics:first" for s in p)]
                group.update(found, stage="action", eligiblePlans=len(schedule))
                update("action", "no_supported_safe_native_action")
                priority=[]
                for plan,guidance in rank_existing(schedule,report.get("researchGuidance") or {}):
                    matched=matched_plan(plan,study,visible)
                    if matched:guidance['testHint']=matched
                    priority.append((plan,guidance))
                def typed_workflow(plan):
                    return bool(inventory_intent(plan) or any(s["row"].get("svgKey") or s["row"].get("formKey") or s["op"] in (saved_document.OP,note_collection.OP,note_sidebar.OP,body_note.OP,calculation_history.OP,empty_palette.OP,fragment_palette.OP,gradient_position.OP,empty_markdown.OP,task_lanes.OP,fixed_task.OP,categorized_note.OP,paired_table.OP,"nested_article","record_create","fill_markup","drop_markup","workspace_markup","board_play","timer_transport","raster_scene","quiz_step","calendar_step","fill_native_markup","numeric_panel","local_tab","dated_record","pixel_grid","interval_task","palette_step","live_numeric_step","live_text_step","text_metrics_step","merge_grid_step","table_sort_step","table_import_step","typing_complete","document_title_preview","rich_heading_preview","keypad_calculate") for s in plan))
                def priority_key(row):
                    plan,hint=row
                    return (-int(typed_workflow(plan)),-hint["score"],not bool(hint.get("testHint")))
                priority.sort(key=priority_key)
                for position,(plan,guidance) in enumerate(priority):
                    if time.monotonic() > deadline:
                        break
                    attempt = {"steps": label_rows(plan), "stage": "action","researchGuidance":guidance}
                    group["attempts"].append(attempt)
                    save_progress(out, report)
                    try:
                        n = observe(browser, snapshot, entry, plan, "control")
                        a = observe(browser, snapshot, entry, plan, "action")
                        attempt["stage"] = "result"
                        b = observe(browser, snapshot, entry, plan, "action")
                    except Rejection as e:
                        update(e.stage, e.reason)
                        attempt.update(stage=e.stage, reason=e.reason)
                        continue
                    except Error:
                        update("action", "browser_session_interrupted")
                        attempt.update(reason="browser_session_interrupted")
                        continue
                    from tools.local_named_collection_action import intent as known_named_intent
                    named_intent=known_named_intent(plan)
                    check, pixels = verify(n, a, b, plan)
                    attempt.update(pixels=pixels, intercepted=[r["intercepted"] for r in (n, a, b)],
                                   errors=[r["errors"] for r in (n, a, b)])
                    if not check:
                        attempt.update(reason=rejection_after_replay(n,a,b) or "no_repeatable_visible_business_result")
                        if named_intent:
                            attempt["namedCollectionWitnesses"]=[
                                dict(counts=[q.get("count") if isinstance(q,dict) else None for q in r.get("recordObservations",[])],
                                     reopened=bool(r.get("recordRetained"))) for r in (n,a,b)]
                        if inventory_actions(plan):
                            attempt["knownSampleResultObservations"]=[
                                [{"complete":q.get("complete") is True,"cards":len(q.get("cards",[]))}
                                 for q in (inventory_snapshot(snapshot) for snapshot in run.get("surfaces",[]))]
                                for run in (n,a,b)]
                        if not group.get("rejectedSamples"):
                            group["rejectedSamples"] = reject_put(out, len(report["runs"]), n, a, b)
                        update("result", attempt["reason"])
                        continue
                    binding = bind_replays(entry,n,a,b)
                    if not binding:
                        attempt.update(stage="startup",reason="ready_preview_replays_not_bound_to_entry")
                        update("startup",attempt["reason"])
                        continue
                    key = tuple(check["matched"])
                    if key in seen:
                        attempt.update(reason="duplicate_verified_result")
                        continue
                    seen.add(key)
                    row, proof = take_put(out, len(takes), plan, n, a, b, check)
                    takes.append(row)
                    report["evidence"].append(dict(proof,id=row["id"],entry=entry,previewReplay=binding))
                    attempt.update(stage="verified", reason="repeatable_visible_result", take=row["id"])
                    remaining=priority[position+1:]
                    if len(takes)==1 and remaining and plan[-1]["op"]!=calculation_history.OP:
                        transition=seed_handoff(plan,proof,(n,a,b),any(typed_workflow(other) for other,_ in remaining))
                        if transition:
                            group["verifiedSeedHandoff"]={**transition,"retainedTake":row["id"],"deferredCandidates":len(remaining)}
                            break
                    if len(takes) >= 2 or (check.get("surface") or {}).get("kind") in (saved_document.KIND,note_collection.KIND,note_sidebar.KIND,body_note.KIND,paired_table.KIND,empty_palette.KIND,fragment_palette.KIND,gradient_position.KIND,empty_markdown.KIND,task_lanes.KIND,fixed_task.KIND,categorized_note.KIND,"native-workspace-article","native-merge-grid","native-table-sort","native-table-import","native-rebuilt-table-import","native-typing-completion","native-document-title-preview","native-rich-heading-preview","native-svg-series"):
                        break
                if takes:
                    break
                # An inspection suggestion cannot become an action or proof.
                # Only after this entry gave no independently verified result,
                # try up to one distinct, canonical, automatic archive entry
                # in a fresh context under the same deadline and route rules.
                hint=group.get("visibleProductLink")
                dest=hint.get("entry") if isinstance(hint,dict) else None
                if (selected or author_handoff or not isinstance(dest,str) or dest in visited or not path_ok(dest)
                    or hint.get("intent") not in ("open-product","launch-product","start-product","try-product")
                    or not 4<=len(dest)<=180 or not dest.casefold().endswith(".html")):
                    continue
                rec=snapshot.entry_record(dest)
                if not rec or rec.get("allow")!="automatic":
                    continue
                author_handoff={"from":entry,"to":dest,"intent":hint["intent"],"status":"preflight"}
                report["entryHandoff"] = author_handoff
                previous_build=next((r for r in report["runs"] if r.get("entry")==dest and r.get("stage")=="build"),None)
                issue=previous_build["reason"] if previous_build else None if dest in pending else snapshot.references(dest,browser=browser)
                if issue:
                    author_handoff.update(status="blocked",reason=issue)
                    if not any(r.get("entry")==dest for r in report["runs"]):
                        report["runs"].append({"entry":dest,"stage":"build","reason":issue,
                            "entryHandoffFrom":entry,"staticModulePreflight":snapshot.module_preflights.get(dest)})
                    continue
                if dest in pending:
                    pending.remove(dest)
                pending.insert(0,dest)
                author_handoff["status"]="queued_independent_attempt"
        finally:
            browser.close()
    if not takes:
        raise Rejection(deepest, why)
    winner = report["evidence"][0]["entry"]
    assert all(p["entry"]==winner for p in report["evidence"])
    report["chosenEvidence"]={"entry":winner,"takeIds":[p["id"] for p in report["evidence"]]}
    json_put(out / "takes.json", takes)
    finish(report, None, "repeatable_visible_result")


def worker(args, out, archive):
    report = base_report(args)
    try:
        if archive.stat().st_size > 96_000_000:
            raise Rejection("input", "archive_byte_budget_exceeded")
        with archive.open("rb") as f:
            report["archiveSha256"] = digest(f)
            if args.archive_sha256 and report["archiveSha256"] != args.archive_sha256:
                raise Rejection("input", "archive_digest_mismatch")
            f.seek(0)
            snapshot = Snapshot(f, args.repo, args.revision)
            try:
                snapshot.bind_public_subset(archive,args.run_id,args.revision,report["archiveSha256"])
                if snapshot.compact_scope:report["browserSubset"]=snapshot.compact_scope
                from tools.source_preview_dependencies import dependency_root
                sys.path.insert(0, str(dependency_root(ROOT) / ".runtime"))
                from backend.product_brief import brief as read_brief
                from tools.scene_intent import from_document
                try:report["researchGuidance"]=from_document(read_brief(archive,args.repo,args.revision))
                except (ValueError,OSError,UnicodeError):report["researchGuidance"]=from_document({})
                handle_browser(args, out, snapshot, report)
            finally:
                snapshot.z.close()
    except Rejection as e:
        finish(report, e.stage, e.reason)
    except zipfile.BadZipFile:
        finish(report, "input", "invalid_zip")
    except ImportError:
        finish(report, "startup", "local_browser_runtime_dependencies_missing")
    except Exception as e:
        # Never write unrestricted exception text (browser errors can contain URLs/data).
        finish(report, "startup", "internal_" + type(e).__name__)
    report["finishedAt"] = timestamp()
    json_put(out / "trial.json", report)
    return int(report["status"] != "verified")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--archive", required=True)
    p.add_argument("--repo", required=True)
    p.add_argument("--revision", required=True)
    p.add_argument("--archive-sha256", default="")
    p.add_argument("--run-id", default="")
    p.add_argument("--entry",default="",help="Only an offline-validated HTML member of this pinned snapshot")
    p.add_argument("--worker", action="store_true", help=argparse.SUPPRESS)
    a = p.parse_args()
    a.revision, a.archive_sha256 = a.revision.lower(), a.archive_sha256.lower()
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,60}/[A-Za-z0-9_.-]{1,100}", a.repo) or ".." in a.repo:
        p.error("use an owner/repo identity")
    if not re.fullmatch(r"[0-9a-f]{40}", a.revision):
        p.error("revision must be a full 40-digit hexadecimal SHA")
    if a.archive_sha256 and not re.fullmatch(r"[0-9a-f]{64}", a.archive_sha256):
        p.error("archive SHA-256 must be 64 hexadecimal digits")
    if not re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,43}[a-z0-9])?", a.run_id or "auto"):
        p.error("run-id must be a simple lowercase identifier, up to 45 characters")
    if a.entry and (not path_ok(a.entry) or not a.entry.endswith(".html")):p.error("expected an offline HTML member, not a URL or disk path")
    a.run_id = a.run_id or "offline-" + secrets.token_hex(9)
    out = job_storage.job_dir(a.run_id,new=True)
    archive = Path(os.path.abspath(a.archive))
    if (not job_storage.allowed_job(out,a.run_id) or not job_storage.allowed_archive(archive)):
        p.error("use a non-linked .zip under workbench/holdouts/input; do not reuse the input directory as run-id")
    if os.name != "nt":
        p.error("this runner is qualified for Windows Edge only")
    if a.worker:
        if not out.is_dir() or (out / "trial.json").exists() or not owned_worker_env(out):
            p.error("worker requires an empty reserved run")
        return worker(a, out, archive)
    try:media_budget.enough_for(ROOT,media_budget.media_headroom())
    except (ValueError,OSError):p.error("preserving local system/rendering disk reserves")
    try:
        out.mkdir(parents=True, exist_ok=False)
    except FileExistsError:
        p.error("run-id already exists; receipts cannot be overwritten")
    scratch = media_budget.workspace(out)
    env_keys = {"SYSTEMROOT", "WINDIR", "PROGRAMFILES", "PROGRAMFILES(X86)", "PROGRAMW6432",
                "COMSPEC", "PATHEXT", "NUMBER_OF_PROCESSORS", "OS", "PROCESSOR_ARCHITECTURE"}
    env = {k: v for k, v in os.environ.items() if k.upper() in env_keys}
    for k in ("TEMP", "TMP", "TMPDIR", "USERPROFILE", "LOCALAPPDATA", "APPDATA"):
        env[k] = str(scratch)
    child = [
        sys.executable, "-ISB", str(Path(__file__).resolve()), "--worker", "--archive", str(archive),
        "--repo", a.repo, "--revision", a.revision, "--run-id", a.run_id,
    ]
    if a.entry:child.extend(["--entry",a.entry])
    if a.archive_sha256:
        child.extend(["--archive-sha256", a.archive_sha256])
    error = "trusted_worker_stopped"
    try:
        subprocess.run(child, cwd=ROOT, env=env, timeout=100, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       creationflags=subprocess.CREATE_NO_WINDOW, check=False)
    except subprocess.TimeoutExpired:
        error = "trusted_worker_deadline"
    result = out / "trial.json"
    if not result.is_file():
        partial = out / "partial.json"
        report = json.loads(partial.read_text("utf-8")) if partial.is_file() else base_report(a)
        past = report.get("runs", [])[-1:]
        stage = past[0].get("stage", "startup") if past else "startup"
        if past and past[0].get("attempts"):
            stage = past[0]["attempts"][-1].get("stage") or stage
        finish(report, "result" if stage == "verified" else stage, error)
        report.update(finishedAt=timestamp(), evidence=[])
        json_put(result, report)
    report = json.loads(result.read_text("utf-8"))
    print(json.dumps({k: report[k] for k in ("runId", "status", "failureStage", "reason", "filmPass")}))
    return int(report["status"] != "verified")


if __name__ == "__main__":
    raise SystemExit(main())
