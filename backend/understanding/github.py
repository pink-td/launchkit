"""Public GitHub snapshots, without a dependency on the REST quota."""
from __future__ import annotations
import json
import re
import time
import uuid
import threading
from contextlib import contextmanager
import zipfile
from datetime import datetime
from pathlib import Path
import httpx
from backend.core import CACHE, cached, owner

SHA = re.compile(r"[a-f0-9]{40}")
ARCHIVE_LIMIT = 96 * 1024**2
REST_RESET_KEY = "github:anonymous:reset"
NETWORK_ERRORS = (httpx.HTTPError, ValueError, zipfile.BadZipFile)

def public_get(url, limit, timeout=35, sink=None, check=None, progress=None):
    with httpx.stream("GET", url, headers={"User-Agent":"LaunchKit/local"}, timeout=timeout,
                      follow_redirects=False) as response:
        response.raise_for_status()
        size = 0
        buf = bytearray()
        total = response.headers.get("content-length","")
        total = int(total) if total.isdecimal() and not response.headers.get("content-encoding") else 0
        next_report = time.monotonic()+5
        for chunk in response.iter_bytes():
            if check:
                check()
            size += len(chunk)
            if size > limit:
                raise ValueError("文件超过读取上限")
            if sink:
                sink.write(chunk)
                if progress and time.monotonic() >= next_report:
                    progress(size, total)
                    next_report = time.monotonic()+8
            else:
                buf.extend(chunk)
        return bytes(buf)

def problem(exc):
    if isinstance(exc, httpx.HTTPStatusError):
        r = exc.response
        if r.status_code == 429 or (r.status_code == 403 and r.headers.get("x-ratelimit-remaining") == "0"):
            reset = r.headers.get("x-ratelimit-reset", "")
            if r.url.host == "api.github.com" and reset.isdigit() and time.time() < int(reset) <= time.time()+7200:
                cached(REST_RESET_KEY, int(reset))
                return "GitHub API 配额已用完（本机时间 "+datetime.fromtimestamp(int(reset)).strftime("%H:%M")+" 恢复）"
            return "GitHub 限流，HTTP "+str(r.status_code)
        return {404:"GitHub 返回 404，仓库不存在或未公开",409:"GitHub 返回 409，仓库可能没有提交",
                403:"GitHub 拒绝访问（403）",451:"GitHub 限制访问（451）"}.get(r.status_code, "HTTP "+str(r.status_code))
    if isinstance(exc, httpx.TimeoutException):
        return "连接或下载超时"
    if isinstance(exc, httpx.HTTPError):
        return "网络连接失败，请检查网络或代理"
    if isinstance(exc, zipfile.BadZipFile):
        return "下载的文件不是完整 ZIP"
    return str(exc)[:90]

def api_ref(repo):
    data=json.loads(public_get("https://api.github.com/repos/"+repo+"/commits/HEAD",3000000,12))
    ref=data.get("sha") if isinstance(data,dict) else None
    if not SHA.fullmatch(str(ref)):
        raise ValueError("GitHub 未返回提交编号")
    return ref

def web_ref(repo):
    page=public_get("https://github.com/"+repo,6000000,18)
    m=re.search(rb'"currentOid"\s*:\s*"([0-9a-f]{40})"',page)
    if not m:
        raise ValueError("页面没有公开的默认分支提交")
    return m[1].decode("ascii")

def inspect_zip(path, pinned=None):
    with zipfile.ZipFile(path) as source:
        if not source.filelist:
            raise ValueError("空源码包")
        # Git archive writes the exact commit into the ZIP comment, even for HEAD.
        ref=source.comment.decode('ascii','replace').strip()
        if not SHA.fullmatch(ref):
            if not pinned or ref:
                raise ValueError("无法核对 ZIP 提交编号")
            ref=pinned
        if pinned and pinned!=ref:
            raise ValueError("源码包与请求版本不一致")
        return ref

def snapshot(run, repo, pinned=None):
    root=CACHE/repo
    root.mkdir(parents=True,exist_ok=True)
    tmp=root/(uuid.uuid4().hex+'.partial')
    try:
        url='https://codeload.github.com/'+repo+'/zip/'+(pinned or 'HEAD')
        with tmp.open('xb') as out:
            def progress(size,total):
                known=f" / {total/1048576:.1f}" if total else ""
                run.log(f"下载 GitHub 源码包 · 已接收 {size/1048576:.1f}{known} MiB")
            public_get(url,ARCHIVE_LIMIT,90,sink=out,check=run.check,progress=progress)
        ref=inspect_zip(tmp,pinned)
        run.check()
        dest=root/ref/'repo.zip'
        dest.parent.mkdir(exist_ok=True)
        if not valid_cache(dest,ref):
            tmp.replace(dest)
        return ref,dest
    finally:
        tmp.unlink(missing_ok=True)

def valid_cache(path,ref):
    if not path.is_file():
        return False
    try:
        return inspect_zip(path,ref)==ref
    except (OSError,ValueError,zipfile.BadZipFile):
        return False

class _Download:
    def __init__(self):
        self.lock=threading.Lock()
        self.result=None
        self.users=0

_downloads={}
_monitor=threading.Lock()

@contextmanager
def _join(run,key):
    with _monitor:
        flight=_downloads.setdefault(key,_Download())
        flight.users+=1
    try:
        if not flight.lock.acquire(blocking=False):
            run.log("同一仓库正在导入 · 等待共享源码包")
            while not flight.lock.acquire(timeout=0.3):
                run.check()
        try:
            yield flight
        finally:
            flight.lock.release()
    finally:
        with _monitor:
            flight.users-=1
            if not flight.users:
                del _downloads[key]

def acquire(run):
    from backend.understanding.repository import Index
    repo=owner(run.q['repo'])
    with _join(run,repo.casefold()) as flight:
        run.check()
        if flight.result:
            ref,path=flight.result
            if valid_cache(path,ref):
                run.log("复用本次下载的源码包 · "+ref[:12])
                return Index(repo,ref,path)
        return _acquire(run,repo,flight)

def _acquire(run,repo,flight):
    from backend.understanding.repository import Index,Sparse
    prev=cached('latest:'+repo)
    if not SHA.fullmatch(str(prev)):
        prev=None
    errors=[]
    def fail(stage,exc):
        message=stage+" · "+problem(exc)
        errors.append(message)
        run.log(message)
    def done(ref,path):
        idx=Index(repo,ref,path)
        cached('latest:'+repo,ref)
        flight.result=(ref,path)
        run.log('已核对 GitHub 源码包 · '+ref[:12])
        return idx
    # For new projects the archive gives both source and identity in one request.
    # Returning projects ask for the small commit metadata first to reuse their ZIP.
    if not prev:
        run.log("首次导入 · 读取公开源码包和提交编号")
        try:
            pair=snapshot(run,repo)
        except NETWORK_ERRORS as exc:
            fail("默认分支源码包",exc)
        else:
            return done(*pair)
    ref=None
    for resolver in (api_ref,web_ref):
        run.check()
        if resolver is api_ref and (cached(REST_RESET_KEY) or 0)>time.time():
            run.log("GitHub API 配额恢复前从公开页面核对版本")
            continue
        try:
            ref=resolver(repo)
            break
        except NETWORK_ERRORS as exc:
            fail("版本接口" if resolver is api_ref else "仓库页面",exc)
    if ref:
        path=CACHE/repo/ref/'repo.zip'
        if valid_cache(path,ref):
            return done(ref,path)
        run.log("下载已定位的提交 · "+ref[:12])
        try:
            pair=snapshot(run,repo,ref)
        except NETWORK_ERRORS as exc:
            fail("指定版本源码包",exc)
            try:
                if (cached(REST_RESET_KEY) or 0)>time.time():
                    raise ValueError('文件树 API 暂受限')
                path.parent.mkdir(parents=True,exist_ok=True)
                idx=Sparse(repo,ref,path.parent)
                if not idx.lines(idx.readme):
                    raise ValueError('未能读取主要文档或源文件')
                return idx
            except NETWORK_ERRORS as sparse_exc:
                fail("按需读取",sparse_exc)
        else:
            return done(*pair)
    elif prev:
        try:
            pair=snapshot(run,repo)
        except NETWORK_ERRORS as exc:
            fail("默认分支源码包",exc)
        else:
            return done(*pair)
    if prev and not run.q.get("refresh") and valid_cache(CACHE/repo/prev/'repo.zip',prev):
        run.log("无法确认最新版本，明确使用上次成功的本地快照 "+prev[:12])
        return Index(repo,prev,CACHE/repo/prev/'repo.zip')
    raise ValueError('未能导入 '+repo+'。'+'；'.join(errors))

