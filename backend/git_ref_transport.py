"""Bounded anonymous GitHub ref lookups. No Git subprocess or checkout."""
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


# Prefer a bounded exact-ref query to downloading every tag, branch and PR ref.
# It is the public read-only ls-refs Git operation; never request object packs.
SCOPED_MAX = 64 * 1024
CAPABILITIES_MAX = 8192
RESULT = "application/x-git-upload-pack-result"
REQUEST = "application/x-git-upload-pack-request"
OID = re.compile(rb"[0-9a-f]{40}\Z")
V2_REF = re.compile(rb"([0-9a-f]{40}) ([^ \x00-\x20\x7f]+)(?: ([!-~]+))?\n\Z")


class ScopedUnavailable(refs.Refused):
    """The Git service did not advertise this read-only request."""


class _Packets:
    def __init__(self, body):
        self.body = body
        self.pos = 0

    def get(self):
        size = self.body[self.pos:self.pos + 4]
        if not HEX4.fullmatch(size):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        self.pos += 4
        n = int(size, 16)
        if not n:
            return None
        n -= 4
        if not 1 <= n <= 4092 or self.pos + n > len(self.body):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        row = self.body[self.pos:self.pos + n]
        self.pos += n
        return row

    def complete(self):
        if self.pos != len(self.body):
            raise refs.Refused("invalid_official_git_ref_advertisement")


def _scoped_capabilities(body):
    """Accept the web Git service header or the bare v2 advertisement."""
    stream = _Packets(body)
    first = stream.get()
    prelude = first == HEADER
    if prelude:
        if stream.get() is not None:
            raise refs.Refused("invalid_official_git_ref_advertisement")
        first = stream.get()
    if first != b"version 2\n":
        if prelude and isinstance(first, bytes) and b" HEAD\0" in first:
            return False  # Existing parser will fully validate a plain Git-v0 response.
        raise refs.Refused("invalid_official_git_ref_advertisement")
    if len(body) > CAPABILITIES_MAX:
        raise refs.Refused("official_git_ref_advertisement_over_budget")
    available = {}
    while (line := stream.get()) is not None:
        if not re.fullmatch(rb"[a-zA-Z0-9_-]{1,50}(?:=[ -~]{0,512})?\n", line):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        key, _, value = line[:-1].partition(b"=")
        if key in available or len(available) >= 64:
            raise refs.Refused("invalid_official_git_ref_advertisement")
        available[key] = value
    stream.complete()
    if available.get(b"object-format", b"sha1") != b"sha1":
        raise refs.Refused("unsupported_official_git_object_format")
    if b"ls-refs" not in available:
        raise ScopedUnavailable("official_git_scoped_ref_unsupported")
    return True


def _scoped_request(wanted):
    def packet(value):
        return f"{len(value)+4:04x}".encode("ascii") + value
    # wanted is either HEAD or an already validated exact refs/heads/ name.
    return (packet(b"command=ls-refs\n") + b"0001" + packet(b"symrefs\n") +
            packet(b"ref-prefix " + wanted + b"\n") + b"0000")


def _scoped_result(body, wanted):
    stream = _Packets(body)
    found = None
    count = 0
    while (line := stream.get()) is not None:
        count += 1
        match = V2_REF.fullmatch(line)
        if count > 256 or not match or match[1] == b"0"*40:
            raise refs.Refused("invalid_official_git_ref_advertisement")
        revision, name, attr = match.groups()
        if name != wanted:
            continue  # Git prefixes are an optimization, not an exact filter.
        if found is not None or attr and not attr.startswith(b"symref-target:"):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        found = (revision, attr.removeprefix(b"symref-target:") if attr else None)
    stream.complete()
    return found


def _scoped_read(open_url, req, mime, limit, deadline, now):
    remaining = deadline - now()
    if remaining <= .05:
        raise TimeoutError("official_git_ref_advertisement_deadline")
    with open_url(req, timeout=min(6, remaining)) as reply:
        if (getattr(reply,"status",200)!=200 or
            reply.headers.get("Content-Type","").split(";",1)[0].strip().lower()!=mime or
            reply.headers.get("Content-Encoding","identity").strip().lower() not in ("","identity") or
            (callable(getattr(reply,"geturl",None)) and reply.geturl()!=req.full_url)):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        length = reply.headers.get("Content-Length")
        if length is not None and (not re.fullmatch(r"[0-9]{1,9}", length) or not 1 <= int(length) <= limit):
            raise refs.Refused("official_git_ref_advertisement_over_budget")
        out = bytearray()
        read = getattr(reply,"read1",reply.read)
        while len(out) <= limit:
            if now() > deadline:
                raise TimeoutError("official_git_ref_advertisement_deadline")
            piece = read(min(32768,limit+1-len(out)))
            if not piece:
                break
            out.extend(piece)
        if len(out) > limit:
            raise refs.Refused("official_git_ref_advertisement_over_budget")
        if length is not None and len(out) != int(length):
            raise refs.Refused("invalid_official_git_ref_advertisement")
        return bytes(out)


def probe_scoped(selection,deadline,*,opener=None,now=time.monotonic):
    """Query public Git directly; require the named default branch to agree with HEAD."""
    source = _selection(selection)
    base = "https://github.com/" + source.repo + ".git"
    open_url = opener or request.build_opener(request.ProxyHandler({}),_NoRedirect()).open
    header = {"Accept-Encoding":"identity","Git-Protocol":"version=2","User-Agent":"LaunchKitPublicGitRef/2.0"}
    info = request.Request(base+"/info/refs?service=git-upload-pack",headers={**header,"Accept":TYPE})
    body = _scoped_read(open_url,info,TYPE,MAX_BYTES,deadline,now)
    if not _scoped_capabilities(body):
        return parse_advertisement(body,source)

    def query(wanted):
        req = request.Request(base+"/git-upload-pack",data=_scoped_request(wanted),
                              headers={**header,"Content-Type":REQUEST,"Accept":RESULT})
        return _scoped_result(_scoped_read(open_url,req,RESULT,SCOPED_MAX,deadline,now),wanted)

    name = source.branch
    if source.kind == "default":
        head = query(b"HEAD")
        if not (head and head[1] and head[1].startswith(b"refs/heads/")):
            raise refs.Refused("official_git_default_branch_unresolved")
        try:
            name = head[1][len(b"refs/heads/"):].decode("ascii")
        except UnicodeError:
            raise refs.Refused("official_git_default_branch_unresolved") from None
        if not refs.valid_branch(name):
            raise refs.Refused("github_default_branch_not_supported")
    named = query(("refs/heads/"+name).encode("ascii"))
    if named is None or named[1] is not None or source.kind=="default" and named[0]!=head[0]:
        if source.kind=="default":
            raise refs.Refused("official_git_default_branch_unresolved")
        raise refs.Refused("public_branch_not_found")
    return refs.Selection(source.repo,named[0].decode("ascii"),name,source.kind,"github-anonymous-git-ref-v2")
