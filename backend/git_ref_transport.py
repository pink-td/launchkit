"""Bounded anonymous GitHub Git-v0 ref lookup. No Git subprocess or checkout."""
from __future__ import annotations

import re
import time
from urllib import request
from backend import github_reference as refs

MAX_BYTES=1536*1024
MAX_REFS=16000
HEADER=b"# service=git-upload-pack\n"
TYPE="application/x-git-upload-pack-advertisement"
HEX4=re.compile(rb"[0-9a-f]{4}\Z")
REF=re.compile(rb"([0-9a-f]{40}) ([^ \x00-\x20\x7f]+)\Z")


class _NoRedirect(request.HTTPRedirectHandler):
    def redirect_request(self,*args):
        return None


def _selection(source):
    if (not isinstance(source,refs.Selection) or source.revision is not None or
            source.kind not in ("default","branch") or
            refs.parse(source.repo)!=refs.Selection(source.repo) or
            source.kind=="default" and source.branch is not None or
            source.kind=="branch" and not refs.valid_branch(source.branch)):
        raise refs.Refused("unsupported_anonymous_ref_probe")
    return source


def parse_advertisement(body,source):
    """Pin a canonical HEAD or explicitly named heads ref; never infer a tag."""
    source=_selection(source)
    if not isinstance(body,bytes) or not 12<=len(body)<=MAX_BYTES:
        raise refs.Refused("invalid_official_git_ref_advertisement")
    i=0
    def packet():
        nonlocal i
        size=body[i:i+4]
        if not HEX4.fullmatch(size):raise refs.Refused("invalid_official_git_ref_advertisement")
        i+=4
        n=int(size,16)
        if not n:return None
        if n<5 or n>65520 or n-4>len(body)-i:
            raise refs.Refused("invalid_official_git_ref_advertisement")
        out=body[i:i+n-4];i+=n-4
        return out
    if packet()!=HEADER or packet() is not None:
        raise refs.Refused("invalid_official_git_ref_advertisement")
    first=packet()
    if not first or first.count(b"\0")!=1:
        raise refs.Refused("invalid_official_git_ref_advertisement")
    left,caps=first.split(b"\0")
    head_line=REF.fullmatch(left)
    if not head_line or head_line[2]!=b"HEAD" or len(caps)>4096:
        raise refs.Refused("invalid_official_git_ref_advertisement")
    head=head_line[1]
    symbols=[s[len(b"symref=HEAD:refs/heads/"):] for s in caps.removesuffix(b"\n").split(b" ")
             if s.startswith(b"symref=HEAD:refs/heads/")]
    name=source.branch
    if source.kind=="default":
        if len(symbols)!=1:raise refs.Refused("official_git_default_branch_unresolved")
        try:name=symbols[0].decode("ascii")
        except UnicodeError:raise refs.Refused("official_git_default_branch_unresolved") from None
        if not refs.valid_branch(name):raise refs.Refused("github_default_branch_not_supported")
    target=("refs/heads/"+name).encode("ascii");found=None;num=0
    while (row:=packet()) is not None:
        num+=1
        if num>MAX_REFS or len(row)>4096:
            raise refs.Refused("official_git_ref_advertisement_over_budget")
        match=REF.fullmatch(row.removesuffix(b"\n"))
        if not match or match[2]==b"HEAD":
            raise refs.Refused("invalid_official_git_ref_advertisement")
        if match[2]==target:
            if found is not None or match[1]==b"0"*40:
                raise refs.Refused("invalid_official_git_ref_advertisement")
            found=match[1]
    if i!=len(body):raise refs.Refused("invalid_official_git_ref_advertisement")
    if found is None:
        if source.kind=="default":raise refs.Refused("official_git_default_branch_unresolved")
        raise refs.Refused("public_branch_not_found")
    if source.kind=="default" and found!=head:
        raise refs.Refused("official_git_default_branch_unresolved")
    return refs.Selection(source.repo,found.decode("ascii"),name,source.kind,"github-anonymous-git-ref")


def probe(selection,deadline,*,opener=None,now=time.monotonic):
    """Official endpoint, bounded complete advert, without proxies or creds."""
    source=_selection(selection)
    remain=deadline-now()
    if remain<=.05:raise TimeoutError("official_git_ref_advertisement_deadline")
    url="https://github.com/"+source.repo+".git/info/refs?service=git-upload-pack"
    open_url=opener or request.build_opener(request.ProxyHandler({}),_NoRedirect()).open
    req=request.Request(url,headers={"Accept":TYPE,"Accept-Encoding":"identity",
                                    "User-Agent":"LaunchKitPublicGitRef/1.0"})
    with open_url(req,timeout=min(6,remain)) as r:
        if (getattr(r,"status",200)!=200 or r.headers.get("Content-Type","").split(";",1)[0].strip().lower()!=TYPE or
                r.headers.get("Content-Encoding","identity").lower().strip() not in ("","identity")):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        length=r.headers.get("Content-Length")
        if length is not None and (not length.isascii() or not length.isdigit() or not 1<=int(length)<=MAX_BYTES):
            raise refs.Refused("official_git_ref_advertisement_over_budget")
        parts=[];size=0;read=getattr(r,"read1",r.read)
        while True:
            if now()>deadline:raise TimeoutError("official_git_ref_advertisement_deadline")
            b=read(min(32768,MAX_BYTES+1-size))
            if not b:break
            size+=len(b)
            if size>MAX_BYTES:raise refs.Refused("official_git_ref_advertisement_over_budget")
            parts.append(b)
        if length is not None and size!=int(length):
            raise refs.Refused("invalid_official_git_ref_advertisement")
    return parse_advertisement(b"".join(parts),source)
