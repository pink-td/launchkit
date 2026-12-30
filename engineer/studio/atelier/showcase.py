"""Launch repository examples in the existing guest. Only asset wiring may change."""
import capture_scope
from html.parser import HTMLParser
from pathlib import PurePosixPath
from urllib.parse import urlsplit, quote, unquote
from posixpath import normpath, dirname, join
import json, re, shlex, asyncio
from team import J


class Dependencies(HTMLParser):
    def __init__(self):
        super().__init__()
        self.scripts=[]
        self.controls=0
        self.module=False

    def handle_starttag(self,tag,attrs):
        data=dict(attrs)
        if tag=="script":
            if data.get("type")=="module":self.module=True
            if data.get("src"):self.scripts.append(data["src"])
        if ("disabled" in data or "hidden" in data or (data.get("type") or "").lower()=="hidden"):
            return
        if (tag in ("button","input","select","canvas","textarea")
                or ("contenteditable" in data and data["contenteditable"]!="false")
                or any(k in data for k in ("onclick","oninput","ondrop","onchange"))):
            self.controls+=1


def candidates(team):
    pages=[]
    bundles=[]
    for name,entry in team.files.items():
        if not name or name.startswith("/") or ".." in PurePosixPath(name).parts or "\\" in name:
            continue
        if name.endswith(".js") and re.search(r"(?:^|/)(?:dist|build|umd)/|[.](?:min|bundle|umd)[.]js$",name,re.I):
            bundles.append(name)
    size=0
    for path in sorted(team.files,key=lambda x:(x.count("/"),len(x),x)):
        obj=team.files[path]
        if not path.lower().endswith((".htm",".html")) or obj.file_size>550000:
            continue
        if path.startswith("/") or ".." in PurePosixPath(path).parts or "\\" in path:
            continue
        if size+obj.file_size>4200000 or len(pages)>=80:break
        size+=obj.file_size
        doc=Dependencies()
        try:doc.feed(team.z.read(obj).decode("utf8","replace"))
        except (ValueError,AssertionError):continue
        if not doc.controls and not doc.scripts and not doc.module:continue
        missing=[]
        for src in doc.scripts:
            try:u=urlsplit(src)
            except ValueError:missing.append(src);continue
            resolved=normpath(join(dirname(path),unquote(u.path))).lstrip("/")
            if u.scheme or u.netloc or resolved not in team.files:missing.append(src)
        pages.append((path,doc.controls,len(missing),len(doc.scripts),doc.module))
    pages.sort(key=lambda r:(not r[1],r[2]>0,-r[1],len(r[0]),r[0]))
    return pages[:35],sorted(bundles,key=lambda name:(len(name),name))[:29]


def launch(page,bundle=None):
    if not bundle:
        return "cd /work && python3 -m http.server 8076 --bind 127.0.0.1","http://127.0.0.1:8076/"+quote(page)
    # Generate a sibling file in the ephemeral guest; retain relative CSS, DOM & inline initialisers.
    # The branch is opt-in only for broken classic script chains with a repository-shipped browser bundle.
    code=r"""
from pathlib import Path
import re,sys,html
p=Path(sys.argv[1])
text=p.read_text(encoding='utf8')
tags=list(re.finditer(r'<script\b[^>]*\bsrc\s*=\s*["\x27][^"\x27]+["\x27][^>]*>\s*</script\s*>',text,re.I))
if not tags:raise ValueError('cannot bind asset')
for i,match in reversed(list(enumerate(tags))):
    tag='' if i else '<script src="/'+html.escape(sys.argv[2],quote=True)+'"></script>'
    text=text[:match.start()]+tag+text[match.end():]
with p.with_name('.lk_mounted.html').open('x',encoding='utf8') as f:f.write(text)
"""
    command="cd /work && python3 -c "+shlex.quote(code)+" "+shlex.quote(page)+" "+shlex.quote(quote(bundle))
    return command+" && python3 -m http.server 8076 --bind 127.0.0.1","http://127.0.0.1:8076/"+quote(join(dirname(page),".lk_mounted.html"))


def browser_bundle(bundles):
    # An ambiguous build needs a decision. Minified and unminified forms of one bundle are equivalent candidates.
    names={}
    for path in bundles:
        key=re.sub(r"[.]min[.]js$",".js",path)
        names.setdefault(key,path)
    if len(names)==1:return next(iter(names.values()))


def await_sample(vm,mount):
    """Probe the generated loopback entry inside the guest before navigation."""
    if not mount:
        return
    _,url=launch(mount["page"],mount.get("bundle"))
    path=urlsplit(url).path
    code="""import http.client,time,sys
deadline=time.monotonic()+5
while True:
    conn=http.client.HTTPConnection('127.0.0.1',8076,timeout=.5)
    try:
        conn.request('HEAD',sys.argv[1])
        status=conn.getresponse().status
        print(status)
        sys.exit(0 if status==200 else 2)
    except (OSError,http.client.HTTPException):
        if time.monotonic()>=deadline:sys.exit(3)
        time.sleep(.1)
    finally:conn.close()
"""
    result=vm.shell("python3 -IS -c "+shlex.quote(code)+" "+shlex.quote(path),8)
    if result.get("status")==2:
        raise RuntimeError("sample entry not served: "+str(result.get("output",""))[:80])
    if result.get("status")!=0:
        raise TimeoutError("sample server not ready on guest loopback")


async def try_sample(cam,goal):
    t=cam.t
    pages,bundles=await asyncio.to_thread(candidates,t)
    if not pages:return None
    entry=await t.decide("builder",
        "拍摄目标 "+capture_scope.assignment(goal,1450)+
        " 从真实仓库选择能直接操作的示例。pages每项是路径、交互控件数、缺失外部脚本数、外部脚本数、是否module。"
        "返回page整数下标或-1。优先能完成目标且无缺失依赖。bundle一般为-1。"
        "仅当经典脚本缺失且仓库自带等价独立浏览器包能替代该页整组外链时填bundle整数下标，保留原页面与初始化逻辑。"
        "没有适用页面就返回-1。reason解释依据。"+J(dict(pages=list(enumerate(pages)),bundles=list(enumerate(bundles)))),
        "page bundle reason")
    idx,asset=entry["page"],entry["bundle"]
    if type(idx)!=int or not 0<=idx<len(pages):return None
    page,_,missing,_,module=pages[idx]
    bundle=None
    if missing:
        if module:return None
        bundle=bundles[asset] if type(asset)==int and 0<=asset<len(bundles) else browser_bundle(bundles)
        if not bundle:return None
    command,url=launch(page,bundle)
    cam.mount=dict(page=page,bundle=bundle,reason=str(entry["reason"])[:360])
    t.note("builder","director","sampleMount",cam.mount)
    status=await asyncio.to_thread(cam.execute,"shell",dict(command=command,seconds=3,background=True))
    if not isinstance(status,dict) or status.get("status")!="running":return None
    await asyncio.to_thread(await_sample,cam.v,cam.mount)
    state=await asyncio.to_thread(cam.execute,"browser",dict(steps=[dict(op="open",url=url)]))
    if "chrome-error://chromewebdata/" in state:
        raise RuntimeError("sample navigation failed after readiness check")
    if re.search(r"(Uncaught|ReferenceError|SyntaxError|TypeError|404 Not Found|Error response)",state[-420:]):
        t.note("builder","director","mountFailure",dict(error=state[-340:]))
        return None
    performed=0
    for attempt in range(4):
        d=await t.decide("builder",
            "已在隔离浏览器打开原仓库示例。只操作可见原生控件。当前拍摄工单："+capture_scope.assignment(goal,1400)+
            " 返回actions数组，一组最多8步，给出op=click或fill使用可见中心x,y；fill另加text，key加text，drag加x2,y2；scroll 的 y 是垂直滚动量。拖动前从可见同组元素核对两端位置，同组元素为空时只滚动，不点击目录，不猜坐标。"
            "只执行当前目标所需动作，不为展示其他功能继续操作。目标已满足或页面异常时返回空数组。"
            "note说明状态依据与局限，不能凭点击断言成功。只使用可见控件，界面变化后先检查再继续。已完成步骤"+J(cam.steps[-8:])[:740]+
            " 本次观察 "+state[:4200],"actions note")
        actions=d["actions"]
        if not isinstance(actions,list):
            raise ValueError("expected a list of browser actions")
        observed=getattr(cam,"last_state",None) or {}
        if (len(actions)==1 and isinstance(actions[0],dict) and actions[0].get("op")=="scroll"
                and observed.get("scrollY")==0 and type(actions[0].get("y")) in (int,float)
                and actions[0]["y"]<=0):
            actions=[]
        if not actions:
            # At most one observation below the fold, within the selected page.
            # A scroll is never a successful operation.
            dy=observed.get("nextViewport",0)
            if (attempt==0 and not observed.get("groups") and not observed.get("commands")
                    and not observed.get("inputs") and type(dy) in (float,int) and 0<dy<=864):
                await asyncio.to_thread(cam.execute,"browser",dict(steps=[dict(op="scroll",y=dy)]))
                state=await asyncio.to_thread(cam.execute,"browser",dict(steps=[]))
                continue
            note=str(d["note"])[:600]
            return note or "所选示例没有可验证操作"
        batch=[]
        for a in actions[:8]:
            if not isinstance(a,dict) or a.get("op") not in ("click","fill","drag","key","type","scroll","hover"):
                continue
            if a["op"] in ("click","fill","drag") and not all(type(a.get(k)) in (float,int) for k in ("x","y")):continue
            batch.append(a)
        if not batch:break
        await asyncio.to_thread(cam.execute,"browser",dict(steps=batch))
        performed+=len(batch)
        state=await asyncio.to_thread(cam.execute,"browser",dict(steps=[]))
        if "Uncaught" in state[-420:]:
            raise ValueError("example runtime error after interaction")
        if performed>=12:break
    return "仓库自带示例，按源帧复核操作结果。" if performed else None


def executed_scripts(team,activity,bundle=None):
    """Match browser-observed functions to original source, not to a filename alone."""
    import hashlib
    matches=[]
    for row in activity.get("scripts",[]):
        path=row.get("path")
        if (not isinstance(path,str) or path not in team.files or path.startswith("/")
                or ".." in PurePosixPath(path).parts or "\\" in path
                or not path.endswith((".js",".cjs",".mjs")) or (bundle and path!=bundle)
                or team.files[path].file_size>16000000):
            continue
        if not all(type(row.get(k)) is int and row[k]>0 for k in ("calls","functions")):
            continue
        source=team.z.read(team.files[path]).removeprefix(b"\xef\xbb\xbf")
        if hashlib.sha256(source).hexdigest()==row.get("sha"):
            matches.append({k:row[k] for k in ("path","sha","calls","functions")})
    return matches


def action_sources(team,recipe,raw):
    """Evidence of runtime activity only. The reviewer checks business meaning."""
    trace=recipe.get("activity") or {}
    if not raw or trace.get("video")!=raw:
        return []
    bundle=(recipe.get("mount") or {}).get("bundle")
    idle={row["sha"] for row in executed_scripts(team,trace.get("idle",{}),bundle)}
    if "idle" not in trace:
        return []
    return [row for row in executed_scripts(team,trace.get("active",{}),bundle)
            if row["sha"] not in idle]


def original_sample(team,recipe,raw):
    # No model-authored shell or page is sufficient evidence of the original UI.
    from sequence import verified_mount
    from urllib.parse import urlsplit, unquote
    if not recipe.get("actions"):
        return []
    mount=recipe.get("mount")
    if not mount:
        url=recipe["actions"][0].get("url","")
        page=unquote(urlsplit(url).path).lstrip("/")
        if not page.lower().endswith((".html",".htm")):
            return []
        mount=dict(page=page,bundle=None)
        recipe=dict(recipe,mount=mount)
    if not verified_mount(team,dict(mount=mount),recipe):
        return []
    return action_sources(team,recipe,raw)
