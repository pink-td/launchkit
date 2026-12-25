"""Opt-in preparation of a tiny, exact public browser tree after full ZIP refusal."""
from hashlib import sha1, sha256
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import re
from time import monotonic
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

API="https://api.github.com/repos/"
RAW="https://raw.githubusercontent.com/"
SCHEMA="launchkit/compact-public-browser-tree/v1"
REST_TRANSPORT="github-rest-exact-tree"
COVERAGE="exact-public-browser-subset"
FILM_PROVENANCE="native-github-verified-browser-subset"
HEX=re.compile(r"[0-9a-f]{64}")
REF=re.compile(r"[0-9a-f]{40}")
REPO=re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,40}/[A-Za-z0-9_.-]{1,100}")
SEG=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,79}")
DEVICE=re.compile(r"(?:con|prn|aux|nul|com[0-9]|lpt[0-9])(?:[.].*)?",re.I)
OMIT={"test","tests","spec","bench","benchmarks","vendor","vendors","node_modules","screenshots",
      "fixtures","examples","secrets","credentials","samples","sample","sessions"}
NEVER={"agents.md","auth.json","id_rsa","id_ed25519","config.json"}
CODE={".html",".js",".mjs",".ts",".tsx",".jsx",".css",".json"}
IMAGES={".svg",".png",".gif",".ico",".jpg",".jpeg",".webp",".woff",".woff2"}
STILL={".png",".ico",".jpg",".jpeg",".webp"}
MAX_TREE=512*1024
MAX_BYTES=2*1024**2
MAX_CODE=320*1024
MAX_IMAGE=180*1024
MAX_SECONDS=56


class Refused(ValueError):
    pass


class NoHop(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        return None


def need(ok,code):
    if not ok:raise Refused(code)


def read(opener,url,max_bytes,accept,deadline):
    remaining=deadline-monotonic()
    need(remaining>.1,"compact_official_read_deadline")
    req=Request(url,method="GET",headers={"Accept":accept,"Accept-Encoding":"identity",
                "User-Agent":"LaunchKit immutable browser-source projection"})
    try:
        with opener(req,timeout=min(10,remaining)) as resp:
            need(resp.status==200 and resp.geturl()==url,"compact_official_origin_changed")
            need(resp.headers.get("Content-Encoding","identity")=="identity","compact_non_identity_encoding")
            size=resp.headers.get("Content-Length")
            need(size is None or size.isascii() and size.isdecimal() and len(size)<10 and
                  0<int(size)<=max_bytes,"compact_content_length_rejected")
            parts=[];n=0
            while True:
                need(monotonic()<deadline,"compact_official_read_deadline")
                part=resp.read(min(65536,max_bytes-n+1))
                if not part:break
                n+=len(part)
                need(n<=max_bytes,"compact_response_exceeds_limit")
                parts.append(part)
    except HTTPError as exc:
        raise Refused("compact_official_metadata_limit" if exc.code in (403,429)
                      else "compact_official_file_unavailable") from None
    except (URLError,OSError,TimeoutError):
        raise Refused("compact_official_connection_unavailable") from None
    return b"".join(parts)


def unique(items):
    result={}
    for k,v in items:
        need(k not in result,"compact_ambiguous_metadata")
        result[k]=v
    return result


def metadata(opener,url,cap,deadline):
    data=read(opener,url,cap,"application/vnd.github+json",deadline)
    try:
        doc=json.loads(data,object_pairs_hook=unique)
    except (UnicodeError,json.JSONDecodeError,RecursionError):
        raise Refused("compact_invalid_metadata") from None
    need(isinstance(doc,dict),"compact_invalid_metadata")
    return doc


def browser_path(p):
    if not isinstance(p,str) or not 0<len(p)<=190:return False
    parts=p.split("/")
    return len(parts)<=12 and all(SEG.fullmatch(s) and not s.endswith(".") and
                                  not DEVICE.fullmatch(s) and s.casefold() not in OMIT for s in parts)


def candidate_path(path):
    if not browser_path(path):return False
    leaf=path.rsplit("/",1)[-1].casefold()
    ext=PurePosixPath(leaf).suffix
    docs="/" not in path and (leaf.startswith(("readme.","license.","licence.")) or
                               leaf in ("readme","license","licence"))
    return (leaf not in NEVER and not re.search(r"(?:passw(?:or)?d|secret|credential|[.]env(?:[.]|$))",leaf)
            and (docs or ext in CODE|IMAGES))


def select_tree(entries):
    """Only bounded browser files. No audio, video, server scripts or executables."""
    need(isinstance(entries,list) and 1<=len(entries)<=580,"compact_tree_item_budget")
    selected=[]; seen=set()
    for item in entries:
        need(isinstance(item,dict),"compact_invalid_tree_member")
        if item.get("type")!="blob" or item.get("mode")!="100644":continue
        path=item.get("path")
        if not candidate_path(path):continue
        ext=PurePosixPath(path).suffix.casefold()
        n=item.get("size"); h=item.get("sha")
        need(type(n) is int and 0<=n and isinstance(h,str) and REF.fullmatch(h),"compact_invalid_tree_member")
        need(path.casefold() not in seen,"compact_ambiguous_member_case")
        seen.add(path.casefold())
        if n>MAX_CODE and ext not in IMAGES:
            raise Refused("compact_browser_source_exceeds_file_limit")
        if n and (ext not in IMAGES or n<=MAX_IMAGE):selected.append((path,n,h))
    need(any(p=="index.html" for p,_,_ in selected),"compact_no_root_browser_entry")
    need(1<=len(selected)<=40 and sum(n for _,n,_ in selected)<=MAX_BYTES,"compact_browser_source_budget")
    return sorted(selected),len(entries)-len(selected)

def omitted_stills(entries):
    found=[]
    for item in entries:
        if not isinstance(item,dict):continue
        p,n,h=item.get("path"),item.get("size"),item.get("sha")
        if (item.get("type")=="blob" and item.get("mode")=="100644" and browser_path(p) and
                PurePosixPath(p).suffix.casefold() in STILL and type(n) is int and
                MAX_IMAGE<n<=100*1024**2 and isinstance(h,str) and REF.fullmatch(h)):
            found.append(dict(path=p,bytes=n,gitBlob=h))
    # If the exact list cannot be carried, do not exempt any missing requests.
    return sorted(found,key=lambda row:row["path"]) if len(found)<=40 else []


def blob_id(data):
    return sha1(b"blob "+str(len(data)).encode("ascii")+b"\x00"+data).hexdigest()


def acquire(repo,revision,*,opener=None,seconds=MAX_SECONDS):
    need(isinstance(repo,str) and REPO.fullmatch(repo) and all(s not in (".","..") for s in repo.split("/")) and
         isinstance(revision,str) and REF.fullmatch(revision),"compact_invalid_public_repository")
    need(type(seconds) is int and 5<=seconds<=MAX_SECONDS,"compact_official_read_deadline")
    if opener is None:opener=build_opener(ProxyHandler({}),NoHop()).open
    end=monotonic()+seconds
    base=API+repo+"/git/"
    commit_url=base+"commits/"+revision
    commit=metadata(opener,commit_url,96*1024,end)
    tree=(commit.get("tree") or {}).get("sha") if isinstance(commit.get("tree"),dict) else None
    need(commit.get("sha")==revision and isinstance(tree,str) and REF.fullmatch(tree),"compact_commit_tree_mismatch")
    tree_url=base+"trees/"+tree+"?recursive=1"
    doc=metadata(opener,tree_url,MAX_TREE,end)
    need(doc.get("sha")==tree and doc.get("truncated") is False,"compact_commit_tree_mismatch")
    wanted,skipped=select_tree(doc.get("tree"))
    def members():
        for path,size,blob in wanted:
            url=RAW+repo+"/"+revision+"/"+quote(path,safe="/-_.~")
            yield path,read(opener,url,size,"application/octet-stream",end),blob,size
    return projection(repo,revision,tree,commit_url,tree_url,REST_TRANSPORT,None,skipped,
                      omitted_stills(doc["tree"]),members())


def projection(repo,revision,tree,commit_url,tree_url,transport,pack_digest,skipped,omissions,members):
    packed=BytesIO();checked=[];total=0
    folder=repo.split("/")[1]+"-"+revision
    with ZipFile(packed,"w",compression=ZIP_DEFLATED,compresslevel=5) as z:
        for path,data,blob,size in members:
            total+=size
            need(len(checked)<40 and total<=MAX_BYTES,"compact_browser_source_budget")
            need(len(data)==size and blob_id(data)==blob,"compact_original_member_digest_mismatch")
            ext=PurePosixPath(path).suffix.casefold()
            if ext in CODE|{".svg"}:
                try:text=data.decode("utf-8-sig")
                except UnicodeError:raise Refused("compact_invalid_browser_text_encoding") from None
                need(not re.search(r"(?i)data\s*:\s*(?:audio|video)/|\x00",text),"compact_embedded_media_not_admitted")
            info=ZipInfo(folder+"/"+path,date_time=(1980,1,1,0,0,0))
            info.create_system=3
            info.external_attr=0o100644<<16
            info.compress_type=ZIP_DEFLATED
            z.writestr(info,data)
            checked.append(dict(path=path,bytes=size,gitBlob=blob,sha256=sha256(data).hexdigest()))
    data=packed.getvalue()
    need(0<len(data)<=MAX_BYTES,"compact_browser_source_budget")
    record=dict(schema=SCHEMA,repo=repo,revision=revision,verifiedGitTree=tree,metadataTransport=transport,
      commitMetadata=commit_url,treeMetadata=tree_url,fullRepositoryArchive=False,skippedTreeEntries=skipped,
      selectedMembers=checked,omittedLargeStillImages=omissions,
      sourceArchiveSha256=sha256(data).hexdigest(),hostExecutedProjectCode=False)
    if pack_digest:record.update(commitTreeObjectsVerified=True,gitMetadataPackSha1=pack_digest)
    validate(record,repo,revision,record["sourceArchiveSha256"])
    return data,record


def raw_size(opener,url,deadline):
    end=deadline-monotonic()
    need(end>.1,"compact_official_read_deadline")
    req=Request(url,method="HEAD",headers={"Accept":"application/octet-stream","Accept-Encoding":"identity",
                "User-Agent":"LaunchKit immutable browser-source member size"})
    try:
        with opener(req,timeout=min(8,end)) as resp:
            need(resp.status==200 and resp.geturl()==url and resp.headers.get("Content-Encoding","identity")=="identity",
                 "compact_official_origin_changed")
            size=resp.headers.get("Content-Length")
            need(isinstance(size,str) and re.fullmatch(r"[0-9]{1,9}",size),"compact_original_member_size_unavailable")
            return int(size)
    except HTTPError as exc:
        code=exc.code;exc.close()
        raise Refused("compact_official_metadata_limit" if code in (403,429) else "compact_official_file_unavailable") from None
    except (URLError,OSError,TimeoutError):
        raise Refused("compact_official_connection_unavailable") from None


def acquire_git(repo,revision,*,opener=None,seconds=MAX_SECONDS):
    """Prefer anonymous Git for the directory; never pull the complete pack."""
    from tools import public_git_browser_tree as git
    need(type(seconds) is int and 5<=seconds<=MAX_SECONDS,"compact_official_read_deadline")
    if opener is None:opener=build_opener(ProxyHandler({}),NoHop()).open
    end=monotonic()+seconds
    try:
        tree,entries,endpoint,pack=git.read_tree(repo,revision,opener,end)
    except git.Unavailable as exc:
        raise Refused(str(exc)) from None
    possible=[r for r in entries if r["type"]=="blob" and r["mode"]=="100644" and candidate_path(r["path"])]
    need(1<=len(possible)<=80 and any(r["path"]=="index.html" for r in possible),"compact_browser_source_budget")
    root=RAW+repo+"/"+revision+"/"
    found=[];skipped=[];total=0;seen=set()
    for row in sorted(possible,key=lambda r:r["path"]):
        path=row["path"]; ext=PurePosixPath(path).suffix.casefold(); url=root+quote(path,safe="/-_.~")
        need(path.casefold() not in seen,"compact_ambiguous_member_case")
        seen.add(path.casefold())
        max_size=MAX_IMAGE if ext in IMAGES else MAX_CODE
        if ext in IMAGES:
            # Query size first: no GET for large images and no audio/video path
            # is ever a candidate. Only the exact image path can later be omitted.
            size=raw_size(opener,url,end)
            if size>max_size:
                skipped.append(dict(row,size=size))
                continue
            if size==0:continue
            data=read(opener,url,size,"application/octet-stream",end)
            need(len(data)==size,"compact_original_member_digest_mismatch")
        else:
            data=read(opener,url,max_size,"application/octet-stream",end)
            size=len(data)
            if not size:continue
        total+=size
        need(len(found)<40 and total<=MAX_BYTES,"compact_browser_source_budget")
        need(blob_id(data)==row["sha"],"compact_original_member_digest_mismatch")
        found.append((path,data,row["sha"],size))
    need(any(p=="index.html" for p,_,_,_ in found),"compact_no_root_browser_entry")
    return projection(repo,revision,tree,endpoint,endpoint,git.TRANSPORT,pack,len(entries)-len(found),
                      omitted_stills(skipped),found)



def validate(receipt,repo,revision,digest):
    """A bounded, same-commit local provenance receipt, not a complete repository."""
    need(isinstance(repo,str) and REPO.fullmatch(repo) and
         all(s not in (".","..") for s in repo.split("/")) and isinstance(revision,str) and
         REF.fullmatch(revision) and isinstance(digest,str) and HEX.fullmatch(digest),
         "compact_receipt_identity_mismatch")
    need(isinstance(receipt,dict) and receipt.get("schema")==SCHEMA and
         receipt.get("repo")==repo and receipt.get("revision")==revision and
         receipt.get("sourceArchiveSha256")==digest and receipt.get("fullRepositoryArchive") is False and
         receipt.get("hostExecutedProjectCode") is False,
         "compact_receipt_identity_mismatch")
    tree=receipt.get("verifiedGitTree")
    base=API+repo+"/git/"
    need(isinstance(tree,str) and REF.fullmatch(tree),"compact_receipt_not_bound_to_official_tree")
    mode=receipt.get("metadataTransport")
    if mode==REST_TRANSPORT:
        need(receipt.get("commitMetadata")==base+"commits/"+revision and
             receipt.get("treeMetadata")==base+"trees/"+tree+"?recursive=1" and
             receipt.get("commitTreeObjectsVerified") is None and receipt.get("gitMetadataPackSha1") is None,
             "compact_receipt_not_bound_to_official_tree")
    else:
        from tools.public_git_browser_tree import TRANSPORT
        endpoint="https://github.com/"+repo+".git/git-upload-pack"
        pack=receipt.get("gitMetadataPackSha1")
        need(mode==TRANSPORT and receipt.get("commitMetadata")==endpoint and receipt.get("treeMetadata")==endpoint and
             receipt.get("commitTreeObjectsVerified") is True and isinstance(pack,str) and REF.fullmatch(pack),
             "compact_receipt_not_bound_to_official_tree")
    members,images=receipt.get("selectedMembers"),receipt.get("omittedLargeStillImages")
    skipped=receipt.get("skippedTreeEntries")
    need(isinstance(members,list) and 1<=len(members)<=40 and isinstance(images,list) and len(images)<=40 and
         type(skipped) is int and len(images)<=skipped<=580-len(members),
         "compact_receipt_invalid_coverage")
    names=set()
    total=0
    for rows,omitted in ((members,False),(images,True)):
        ordered=[]
        for row in rows:
            need(isinstance(row,dict),"compact_receipt_invalid_member")
            path,n,h=row.get("path"),row.get("bytes"),row.get("gitBlob")
            need(browser_path(path) and path.casefold() not in names and type(n) is int and
                 isinstance(h,str) and REF.fullmatch(h),"compact_receipt_invalid_member")
            names.add(path.casefold())
            ordered.append(path)
            ext=PurePosixPath(path).suffix.casefold()
            if omitted:
                need(ext in STILL and MAX_IMAGE<n<=100*1024**2,"compact_receipt_invalid_omission")
            else:
                leaf=path.rsplit("/",1)[-1].casefold()
                docs="/" not in path and (leaf.startswith(("readme.","license.","licence.")) or
                                             leaf in ("readme","license","licence"))
                need((docs or ext in CODE|IMAGES) and leaf not in NEVER and
                     not re.search(r"(?:passw(?:or)?d|secret|credential|[.]env(?:[.]|$))",leaf) and
                     0<n<=(MAX_IMAGE if ext in IMAGES else MAX_CODE) and
                     isinstance(row.get("sha256"),str) and HEX.fullmatch(row["sha256"]),
                     "compact_receipt_invalid_member")
                total+=n
        need(ordered==sorted(ordered),"compact_receipt_ambiguous_order")
    need(total<=MAX_BYTES and any(row["path"]=="index.html" for row in members),
         "compact_receipt_invalid_coverage")
    return receipt


def verify_zip(path,receipt,repo,revision,digest):
    """Rehash all bytes and require exactly the advertised canonical members."""
    validate(receipt,repo,revision,digest)
    try:
        path=Path(path)
        need(path.is_file() and path.resolve()==path and not path.is_symlink() and
             0<path.stat().st_size<=MAX_BYTES,"compact_archive_invalid")
        with path.open("rb") as f:data=f.read(MAX_BYTES+1)
        need(len(data)<=MAX_BYTES and sha256(data).hexdigest()==digest,"compact_archive_digest_mismatch")
        prefix=repo.split("/")[1]+"-"+revision+"/"
        with ZipFile(BytesIO(data)) as z:
            rows=z.infolist()
            expected=receipt["selectedMembers"]
            need(len(rows)==len(expected),"compact_archive_unlisted_member")
            for item,row in zip(rows,expected):
                need(item.filename==prefix+row["path"] and item.file_size==row["bytes"] and
                     item.external_attr>>16==0o100644 and not item.is_dir() and not item.flag_bits&1,
                     "compact_archive_unlisted_member")
                raw=z.read(item)
                need(len(raw)==row["bytes"] and blob_id(raw)==row["gitBlob"] and
                     sha256(raw).hexdigest()==row["sha256"],"compact_archive_member_changed")
    except (BadZipFile,OSError,TypeError,RuntimeError,NotImplementedError):
        raise Refused("compact_archive_invalid") from None
    return receipt


def for_task(task,archive=None):
    """Do not let a partial source be confused with codeload or a local fixture."""
    need(isinstance(task,dict) and task.get("sourceClass")=="public-github" and
         task.get("sourceCoverage")==COVERAGE,"compact_task_not_bound")
    check=verify_zip if archive is not None else validate
    args=(task.get("compactTree"),task.get("repo"),task.get("revision"),task.get("archiveSha256"))
    receipt=check(archive,*args) if archive is not None else check(*args)
    need(task.get("officialSource")==receipt["commitMetadata"],"compact_task_official_origin_mismatch")
    return receipt


def scope_for_worker(root,did,archive,repo,revision,digest):
    """Read only the trusted job receipt, never the archive's own claims."""
    if not isinstance(did,str) or not re.fullmatch(r"diag-[a-f0-9]{18}",did):
        return None
    root=Path(root)
    f=root/"workbench"/"diagnoses"/(did+".json")
    try:
        if not f.exists():return None
        need(f.resolve()==f and not any(p.is_symlink() or getattr(p,"is_junction",lambda:False)()
                                    for p in (f,f.parent,f.parent.parent,root)),
             "compact_unsafe_local_diagnosis")
        with f.open("rb") as handle:raw=handle.read(300001)
        need(len(raw)<=300000,"compact_local_diagnosis_too_large")
        d=json.loads(raw)
    except (OSError,TypeError,UnicodeError,json.JSONDecodeError,RecursionError):
        raise Refused("compact_local_diagnosis_invalid") from None
    if not isinstance(d,dict) or d.get("sourceCoverage") is None:
        return None
    need(d.get("schema")=="studio/public-github-diagnosis/v1" and d.get("id")==did and
         d.get("repo")==repo and d.get("revision")==revision and d.get("archiveSha256")==digest and
         d.get("archiveName")==Path(archive).name and not d.get("selectedEntry") and not d.get("authorRelease"),
         "compact_worker_identity_mismatch")
    return for_task(d,archive)


def scope_summary(receipt):
    return dict(coverage=COVERAGE,fullRepositoryArchive=False,
                verifiedGitTree=receipt["verifiedGitTree"],selectedFiles=len(receipt["selectedMembers"]),
                listedLargeImageOmissions=len(receipt["omittedLargeStillImages"]))


def missing_initial_image(*,paths,entry,requested,method,resource,main_frame,initial,previous):
    """Classify a *denied* first-load image; never synthesize or return bytes."""
    if not initial or main_frame is not True or not paths or entry!="index.html" or method!="GET" or resource!="image":
        return False
    return (isinstance(requested,str) and requested in paths and requested not in previous and
            browser_path(requested) and PurePosixPath(requested).suffix.casefold() in STILL)


def main():
    # Only the trusted parent allocates this exact private .part; the worker
    # has no usable ambient proxy, credentials or user-supplied path.
    import argparse,sys
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
    from tools.job_storage import archive_path
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo",required=True)
    parser.add_argument("--revision",required=True)
    parser.add_argument("--part",required=True)
    a=parser.parse_args()
    try:
        need(re.fullmatch(r"incoming-[a-f0-9]{24}[.]part",a.part),"compact_invalid_private_part")
        path=archive_path(a.part,new=True)
        need(not path.exists(),"compact_invalid_private_part")
        data,record=acquire_git(a.repo,a.revision)
        validate(record,a.repo,a.revision,record["sourceArchiveSha256"])
        with path.open("xb") as f:f.write(data)
        print(json.dumps({"ok":True,"archiveBytes":len(data),"receipt":record},separators=(",",":")))
        return 0
    except (OSError,Refused,TypeError,ValueError) as exc:
        code=str(exc) if isinstance(exc,Refused) else "compact_working_file_unavailable"
        print(json.dumps({"ok":False,"reason":code},separators=(",",":")))
        return 2


if __name__=="__main__":
    raise SystemExit(main())
