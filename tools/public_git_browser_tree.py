"""Read one public Git commit's directory objects, never request file bodies."""
from hashlib import sha1
import re
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.request import Request
import zlib

TRANSPORT="github-anonymous-git-shallow-tree"
HEADER=b"# service=git-upload-pack\n"
ADVERTISEMENT="application/x-git-upload-pack-advertisement"
REQUEST="application/x-git-upload-pack-request"
RESULT="application/x-git-upload-pack-result"
HEX=re.compile(r"[0-9a-f]{40}")
COUNT=580
PACK_BYTES=512*1024


class Unavailable(ValueError):
    pass


def need(ok,code="compact_git_tree_response_rejected"):
    if not ok:raise Unavailable(code)


def packets(body,limit=256):
    need(isinstance(body,bytes) and 4<=len(body)<=PACK_BYTES)
    pos=0;frames=0
    while pos<len(body):
        frames+=1
        token=body[pos:pos+4]
        need(frames<=limit and re.fullmatch(rb"[0-9a-f]{4}",token))
        n=int(token,16)
        pos+=4
        if n in (0,1,2):
            yield n
            continue
        need(5<=n<=65520 and pos+n-4<=len(body))
        yield body[pos:pos+n-4]
        pos+=n-4


def check_capabilities(body):
    parts=list(packets(body,limit=65))
    if parts[:2]==[HEADER,0]:parts=parts[2:]
    need(parts and parts[0]==b"version 2\n" and parts[-1]==0,"compact_git_filter_unavailable")
    facts={}
    for line in parts[1:-1]:
        need(isinstance(line,bytes) and
             re.fullmatch(rb"[a-zA-Z0-9_-]{1,50}(?:=[ -~]{0,512})?\n",line))
        name,_,v=line[:-1].partition(b"=")
        need(name not in facts)
        facts[name]=v
    need(facts.get(b"object-format",b"sha1")==b"sha1","compact_git_filter_unavailable")
    choices=set(facts.get(b"fetch",b"").split())
    need({b"shallow",b"filter"}<=choices,"compact_git_filter_unavailable")


def fetch_body(revision):
    need(isinstance(revision,str) and HEX.fullmatch(revision),"compact_invalid_public_repository")
    def frame(data):
        return f"{4+len(data):04x}".encode("ascii")+data
    settings=(b"want "+revision.encode("ascii")+b"\n",b"deepen 1\n",b"filter blob:none\n",b"no-progress\n",b"done\n")
    return frame(b"command=fetch\n")+b"0001"+b"".join(frame(x) for x in settings)+b"0000"


def unpack_response(body,revision):
    stream=iter(packets(body))
    head=next(stream,None)
    if head==b"shallow-info\n":
        need(next(stream,None) in (b"shallow "+revision.encode("ascii"),b"shallow "+revision.encode("ascii")+b"\n"))
        need(next(stream,None)==1)
        head=next(stream,None)
    need(head==b"packfile\n")
    data=[]
    for packet in stream:
        if packet==0:
            need(list(stream) in ([],[2]))
            return b"".join(data)
        need(isinstance(packet,bytes) and packet[:1] in (b"\1",b"\2"))
        # No other channel is metadata. Only an empty keepalive is accepted.
        if packet[:1]==b"\2":
            need(len(packet)==1)
        else:
            need(len(packet)>1)
            data.append(packet[1:])
    raise Unavailable("compact_git_tree_response_rejected")


def object_id(kind,data):
    return sha1(kind+b" "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()


def object_pack(pack,revision):
    """Bound standard zlib objects, no blobs, no deltas or external bases."""
    need(isinstance(pack,bytes) and 32<len(pack)<=PACK_BYTES and pack[:4]==b"PACK" and
         int.from_bytes(pack[4:8],"big") in (2,3) and sha1(pack[:-20]).digest()==pack[-20:])
    count=int.from_bytes(pack[8:12],"big")
    need(2<=count<=COUNT+1)
    end=len(pack)-20;pos=12;uncompressed=0;commit=None;trees={}
    for _ in range(count):
        need(pos<end)
        first=pack[pos];pos+=1
        kind=(first>>4)&7
        # Request no offset deltas. The bounded subset parser accepts neither
        # any delta object nor anything other than ordinary commit/tree bytes.
        need(kind in (1,2),"compact_git_tree_requires_plain_metadata")
        size=first&15;shift=4
        while first&128:
            need(shift<=25 and pos<end)
            first=pack[pos];pos+=1
            size|=(first&127)<<shift
            shift+=7
        uncompressed+=size
        need(0<=size<=128*1024 and uncompressed<=1536*1024 and pos<end)
        try:
            dec=zlib.decompressobj()
            item=dec.decompress(memoryview(pack)[pos:end],size+1)
        except zlib.error:
            raise Unavailable("compact_git_tree_response_rejected") from None
        need(dec.eof and not dec.unconsumed_tail and len(item)==size)
        delta=end-pos-len(dec.unused_data)
        need(delta>0)
        pos+=delta
        if kind==1:
            need(commit is None and object_id(b"commit",item)==revision,"compact_git_commit_identity_mismatch")
            commit=item
        else:
            oid=object_id(b"tree",item)
            need(oid not in trees)
            trees[oid]=item
    need(pos==end and isinstance(commit,bytes))
    line=commit.partition(b"\n")[0]
    need(re.fullmatch(rb"tree [0-9a-f]{40}",line))
    root=line[5:].decode("ascii")
    need(root in trees)
    return root,trees


def linked_members(root,trees):
    """Project only reachable path names and their fixed object IDs."""
    rows=[];visited=set()
    def visit(digest,prefix,level):
        need(digest in trees and level<=14)
        visited.add(digest)
        payload=trees[digest]
        p=0;paths=set()
        while p<len(payload):
            stop=payload.find(b"\0",p)
            need(stop>p and stop-p<=768 and stop+21<=len(payload) and len(rows)<COUNT)
            kind,space,name=payload[p:stop].partition(b" ")
            need(space and kind in (b"40000",b"100644",b"100755",b"120000",b"160000") and
                 name and name not in (b".",b"..") and b"/" not in name and name not in paths)
            paths.add(name)
            try:key=prefix+name.decode("utf8","strict")
            except UnicodeError:raise Unavailable("compact_git_tree_path_encoding_unsupported") from None
            need(len(key)<=896)
            oid=payload[stop+1:stop+21].hex()
            need(oid!="0"*40)
            p=stop+21
            is_tree=kind==b"40000"
            mode="040000" if is_tree else kind.decode("ascii")
            rows.append(dict(path=key,mode=mode,type="tree" if is_tree else "commit" if kind==b"160000" else "blob",sha=oid))
            if is_tree:visit(oid,key+"/",level+1)
    visit(root,"",0)
    need(rows and visited==set(trees))
    return rows


def _http(opener,url,method,mime,cap,deadline,payload=None):
    headers={"Git-Protocol":"version=2","Accept":mime,"Accept-Encoding":"identity",
             "User-Agent":"LaunchKit bounded public Git tree"}
    if payload is not None:headers["Content-Type"]=REQUEST
    req=Request(url,data=payload,method=method,headers=headers)
    now=deadline-monotonic()
    need(now>.1,"compact_git_tree_deadline")
    try:
        with opener(req,timeout=min(now,8)) as response:
            need(response.status==200 and response.geturl()==url and response.headers.get("Content-Type","").split(";",1)[0].strip().lower()==mime and
                 response.headers.get("Content-Encoding","identity")=="identity")
            length=response.headers.get("Content-Length")
            need(length is None or re.fullmatch(r"[0-9]{1,9}",length) and 1<=int(length)<=cap)
            body=bytearray()
            read=getattr(response,"read1",response.read)
            while len(body)<=cap:
                need(monotonic()<deadline,"compact_git_tree_deadline")
                item=read(min(16_384,cap+1-len(body)))
                if not item:break
                body.extend(item)
            need(len(body)<=cap and (length is None or len(body)==int(length)))
            return bytes(body)
    except HTTPError as exc:
        code=exc.code
        exc.close()
        raise Unavailable("compact_git_public_repository_unavailable" if code in (401,403,404)
                          else "compact_git_public_transport_unavailable") from None
    except (URLError,OSError,TimeoutError):
        raise Unavailable("compact_git_public_transport_unavailable") from None


def read_tree(repo,revision,opener,deadline):
    need(isinstance(repo,str) and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,40}/[A-Za-z0-9_.-]{1,100}",repo) and
         all(x not in (".","..") for x in repo.split("/")),"compact_invalid_public_repository")
    body=fetch_body(revision)
    base="https://github.com/"+repo+".git"
    cap=_http(opener,base+"/info/refs?service=git-upload-pack","GET",ADVERTISEMENT,8192,deadline)
    check_capabilities(cap)
    endpoint=base+"/git-upload-pack"
    raw=_http(opener,endpoint,"POST",RESULT,PACK_BYTES,deadline,body)
    packed=unpack_response(raw,revision)
    root,trees=object_pack(packed,revision)
    return root,linked_members(root,trees),endpoint,sha1(packed[:-20]).hexdigest()
