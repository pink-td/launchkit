"""Local workspace, immutable evidence and provider configuration."""
from __future__ import annotations
from contextlib import closing
import os, json, hashlib, re, uuid, sqlite3
from pathlib import Path
from datetime import datetime, timezone
from dotenv import dotenv_values
from pydantic import BaseModel, Field, field_validator
from typing import Literal
ROOT=Path(__file__).resolve().parents[1]
DATA=(ROOT/"workbench").resolve()
if DATA != ROOT/"workbench" or (ROOT/"workbench").is_symlink():
    raise RuntimeError("Unsafe branch workspace")
for rel in ("library","workspace","workspace/v4","tmp"):
    if not (DATA/rel).resolve().is_relative_to(DATA):
        raise RuntimeError("Unsafe data directory")
BRANCH_ID=hashlib.sha256(("dot-studio-v1:"+str(ROOT)).encode()).hexdigest()[:24]
LIB=DATA/"library"
CACHE=DATA/"workspace"/"v4"
for d in [LIB,CACHE]: d.mkdir(exist_ok=True,parents=True)
def cfg():
    # This checkout is an offline review branch. Do not load the copied .env or
    # inherit model keys / arbitrary provider addresses from the parent process.
    allow=("FFMPEG","FFPROBE","LK_NODE_ROOT")
    return {**{k:os.environ[k] for k in allow if k in os.environ},"LK_AUTO_PULL":"0"}
def utc(): return datetime.now(timezone.utc).isoformat()
def digest(x): return hashlib.sha256(json.dumps(x,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def load(p): return json.loads(Path(p).read_text("utf-8-sig"))
def save(p,data):
    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)
    tmp=p.with_suffix("."+uuid.uuid4().hex+".tmp")
    tmp.write_text(json.dumps(data,ensure_ascii=False,indent=2),"utf-8")
    import time
    for k in range(8):
        try:
            tmp.replace(p)
            break
        except PermissionError:
            if k==7:raise
            time.sleep(.035*(k+1))
def db():
    con=sqlite3.connect(CACHE/"index.db",timeout=25)
    con.execute("CREATE TABLE IF NOT EXISTS memo (k text primary key, data text, updated text)")
    return con
def cached(k,data=None):
    with closing(db()) as con, con:
        if data is None:
            r=con.execute("SELECT data FROM memo WHERE k=?",(k,)).fetchone()
            return json.loads(r[0]) if r else None
        con.execute("INSERT OR REPLACE INTO memo VALUES(?,?,?)",(k,json.dumps(data,ensure_ascii=False),utc()))
def owner(s):
    s=re.sub(r"^(?:https?://)?github\.com/","",s.strip(),flags=re.I).rstrip("/").removesuffix(".git")
    if not re.fullmatch(r"[\w-]{1,60}/[\w.-]{1,120}",s,re.ASCII) or '..' in s or s.endswith('/.'):
        raise ValueError("请输入公开 GitHub 仓库首页或 owner/repo")
    return s
from backend.catalog import BPM
class Request(BaseModel):
    repo:str
    focus:str=Field("",max_length=500)
    audience:str=Field("自动识别" ,max_length=90)
    seconds:Literal[15,30,45,60]=30
    language:Literal["中文","English"]="中文"
    fps:Literal[30,60]=60
    breadth:Literal["auto","deep","wide"]="auto"
    track:str="auto"
    music:bool=True
    local:bool=False
    review:bool=False
    refresh:bool=False
    capture:bool=True
    builder:bool=True
    @field_validator('builder',mode='before')
    @classmethod
    def mandatory(cls,value):return True
    container:bool=True
    external:bool=False
    demoUrl:str=Field("",max_length=450)
    uploads:list[str]=Field(default_factory=list,max_length=5)
    vision:bool=False
    @field_validator("uploads")
    @classmethod
    def valid_upload(cls,v):
        if any(not re.fullmatch('[a-f0-9]{32}',s) for s in v):raise ValueError('invalid media id')
        return v
    @field_validator("repo")
    @classmethod
    def check_repo(cls,v):return owner(v)
    @field_validator("track")
    @classmethod
    def check_track(cls,v):
        if v not in (*BPM,"auto"):raise ValueError("未知配乐")
        return v
class Cancelled(Exception):pass
class Run:
    def __init__(self,job,store,stop):
        self.j=job;self.q=job["request"];self.config=cfg()
        self.path=LIB/job["id"];self.store=store;self.stop=stop
        self.path.mkdir(exist_ok=True)
    def check(self):
        if self.stop.is_set():raise Cancelled()
    def log(self,msg,state=None,percent=None):
        self.check()
        if state:self.j['state']=state
        if percent is not None:self.j['percent']=percent
        self.j.setdefault("log",[]).append({"at":utc(),"text":msg})
        self.store(self.j)

