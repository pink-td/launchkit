"""Per-archive navigation hints. Names and lexical calls are not runtime evidence."""
import ast
import json
import posixpath
import re
import tomllib
from collections import defaultdict

MANIFESTS={"package.json","pyproject.toml","Cargo.toml","go.mod","pom.xml","build.gradle"}
ENTRY=re.compile(r"(?:^|/)(?:main|index|app|routes?|cli|__main__|lib)\.\w+$",re.I)
EXAMPLE=re.compile(r"(?:^|/)(?:examples?|demos?|samples?|playground)(?:[./_-]|$)",re.I)
TEST=re.compile(r"(?:^|/)(?:tests?|specs?|__tests__)(?:[./_-]|$)|[._](?:test|spec)\.",re.I)
DEFINITION=re.compile(r"^\s*(?:(?:export|default|public|static|async|pub|declare|abstract)\s+)*(?:function\*?|def|class|fn|func|interface|type|const|let|struct)\s+([A-Za-z_$]\w*)")
CALL=re.compile(r"(?<!\w)([A-Za-z_$]\w{0,95})\s*\(")
IGNORE={"if","for","while","switch","return","catch","function","with","match","require","import"}
MAX_FILE=1_000_000
MAX_BYTES=24_000_000


def manifest_targets(path,text):
    name=posixpath.basename(path)
    if name=="package.json":
        data=json.loads(text)
        if not isinstance(data,dict):
            raise ValueError("package must be an object")
        stack=[data.get(k) for k in ("exports","bin","main","module","browser","types","source")]
        while stack:
            v=stack.pop()
            if isinstance(v,str):
                yield v
            elif isinstance(v,dict):
                stack.extend(v.values())
            elif isinstance(v,list):
                stack.extend(v)
    elif name=="pyproject.toml":
        project=tomllib.loads(text).get("project",{})
        for entry in project.get("scripts",{}).values():
            stem=entry.partition(":")[0].replace(".","/")
            for prefix in ("","src/"):
                yield prefix+stem+".py"
                yield prefix+stem+"/__init__.py"
    elif name=="Cargo.toml":
        data=tomllib.loads(text)
        for item in [data.get("lib",{}),*data.get("bin",[])]:
            if item.get("path"):
                yield item["path"]


def module_map(team):
    cached=getattr(team,"_source_map",None)
    if cached is not None:
        return cached
    from working_set import implementation
    names=sorted(team.files)
    packages=[p for p in names if posixpath.basename(p) in MANIFESTS]
    entries,issues=[],[]
    unresolved=set()
    remaining=MAX_BYTES
    for path in packages:
        obj=team.files[path]
        if obj.file_size>min(remaining,MAX_FILE):
            issues.append(path)
            continue
        remaining-=obj.file_size
        try:
            text=team.z.read(obj).decode("utf-8-sig")
            for value in manifest_targets(path,text):
                if not value or value.startswith("/") or "\\" in value:
                    continue
                target=posixpath.normpath(posixpath.join(posixpath.dirname(path),value))
                if target.startswith("../"):
                    continue
                for ext in ("",".js",".ts","/index.js","/index.ts"):
                    file=target+ext
                    if file in team.files and implementation(file):
                        entries.append((path,file))
                        break
                else:
                    # Missing generated bundles suggest candidates, never resolved entries.
                    stem=re.sub(r"(?:\.(?:min|bundle|umd|esm|cjs|prod))*\.[cm]?[jt]sx?$","",posixpath.basename(target),flags=re.I)
                    if stem.casefold() not in ("main","index","app","lib",""):
                        unresolved.add(stem.casefold())
        except (ValueError,TypeError,AttributeError,RecursionError):
            issues.append(path)
    code=[p for p in names if implementation(p)]
    examples=[p for p in code if EXAMPLE.search(p)]
    tests=[p for p in code if TEST.search(p)]
    inferred=[p for p in code if posixpath.splitext(posixpath.basename(p))[0].casefold() in unresolved
              and not EXAMPLE.search(p) and not TEST.search(p)]
    candidates=list(dict.fromkeys(inferred+[p for p in code if ENTRY.search(p)]))
    primary=[p for p in candidates+code if not TEST.search(p) and not EXAMPLE.search(p)]
    # Interleave package roots so a single package's many exports cannot fill the menu.
    by_package=defaultdict(list)
    for path,target in entries:
        by_package[path].append(target)
    queue=list(by_package.values())
    ordered=[]
    while queue:
        ordered.extend(row.pop() for row in queue)
        queue=[row for row in queue if row]
    # Reserve space for executable examples and tests even in large workspaces.
    order=list(dict.fromkeys(ordered[:32]+primary[:16]+examples[:6]+tests[:6]+candidates[:4]+ordered+primary+examples+tests+code))
    interfaces=defaultdict(list)
    declarations,calls=defaultdict(list),defaultdict(list)
    omitted,large=[],[]
    indexed=0
    for path in order:
        obj=team.files[path]
        if obj.file_size>MAX_FILE:
            large.append(path)
            continue
        if obj.file_size>remaining or indexed>=60000:
            omitted.append(path)
            continue
        remaining-=obj.file_size
        text=team.z.read(obj).decode("utf8","replace")
        if path.endswith(".py") and len(text)<100_000:
            try:
                tree=ast.parse(text)
            except (SyntaxError,ValueError,RecursionError):
                issues.append(path)
            else:
                for node in ast.walk(tree):
                    if indexed>=60000:
                        omitted.append(path)
                        break
                    if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef,ast.ClassDef)):
                        declarations[node.name].append((path,node.lineno))
                        if node.col_offset==0 and not node.name.startswith("_"):
                            interfaces[node.name].append((path,node.lineno))
                        indexed+=1
                    elif isinstance(node,ast.Call) and isinstance(node.func,(ast.Name,ast.Attribute)):
                        name=node.func.id if isinstance(node.func,ast.Name) else node.func.attr
                        calls[name].append((path,node.lineno))
                        indexed+=1
                continue
        for number,line in enumerate(re.split(r"\r\n?|\n",text),1):
            if len(line)>8192 or indexed>=60000:
                omitted.append(path)
                break
            decl=DEFINITION.match(line)
            if decl:
                if re.match(r"^\s*(?:export|pub|public)\b",line):
                    interfaces[decl[1]].append((path,number))
                declarations[decl[1]].append((path,number))
                indexed+=1
            for match in CALL.finditer(line):
                if match[1] in IGNORE or (decl and decl.start(1)==match.start(1)):
                    continue
                calls[match[1]].append((path,number))
                indexed+=1
    addressable=[p for p in order if team.files[p].file_size<=6_000_000]
    result=dict(packages=packages,entries=list(dict.fromkeys(entries)),examples=examples,tests=tests,
                candidates=candidates,large=large,unparsed=issues,partial=omitted,
                interfaces=interfaces,definitions=declarations,calls=calls,menu=addressable)
    team._source_map=result
    return result


def browse(team,kind,q="",offset=0):
    m=module_map(team)
    if kind in ("interfaces","definitions","calls"):
        table=m[kind]
        rows=[(name,*hit) for name in ([q] if q else sorted(table)) for hit in table.get(name,[])]
    elif kind in ("packages","entries","examples","tests","candidates","large","unparsed","partial"):
        rows=[r for r in m[kind] if not q or q.casefold() in str(r).casefold()]
    else:
        raise ValueError("unknown source map section")
    start=max(0,int(offset))
    return dict(kind=kind,total=len(rows),rows=rows[start:start+16],
                next=start+16 if start+16<len(rows) else None,
                scope="静态候选，调用同名不等于绑定或执行。未解析或缺少符号请用 search_code 和 read 复核。")
