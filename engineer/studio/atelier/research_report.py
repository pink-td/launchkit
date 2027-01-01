"""Source-backed research handoff. Static observations never certify a capture."""
import json
import re

import evidence_notes as notes
from working_set import implementation
from source_map import TEST, EXAMPLE, module_map

PROMPT = """从产品使用者的目标出发，优先追踪同一可运行入口下的具体输入、动作和结果。审查本仓库是研究手段，注释、未实现项和资料差异归入限制，不做主卖点。先按受众问题形成候选判断，核对 README、输入、处理、输出及边界。冲突时扩查测试或另一实现，可按包分批追踪。
每条 journey 只说明一条因果链。input 引用具体触发点，process 追踪同一处理函数或状态，result 引用该状态对应的输出。不同按钮、弹层、条件分支的结果不能拼接，静态文案不能证明点击结果。无法闭环时只写可证的局部动作，余下列入 pending，example 同样遵守。
journeys 每项含非空字符串 question,claim,example,pending(待实测),comparison(文档与实现是否一致及理由)，布尔值 conflict，以及 evidence 数组。
证据优先用两元素数组 [用途,摘录编号]，编号用摘录表首列整数。若摘录不足可用 [用途,文件路径,原文连续短引文]，引文逐字复制，在已读片段中唯一。用途 input/process/result 必须各有实现依据，可共用片段。另可用 doc(说明),limit(限制),against(反证),check(扩查)。
有 README 时引用其相关内容或范围，出现冲突必须附 against 和独立文件 check。不能漏掉 cite 中的反证。
输出 coverage(已查和未查),stopReason(继续阅读是否改变定位及原因),limits(含未知)。只交源码假设，不能声称已运行。"""


def locate(ws, ref, quote, cache):
    if not isinstance(ref,str) or not isinstance(quote,str) or not quote.strip() or len(quote)>240:
        raise ValueError("需要原始 ref 及 1–240 字引文")
    header,body=notes.split(ws.fetch(ref))
    if not header or header["tool"] not in ("read","read_lines") or not notes.current(ws,header):
        raise ValueError("仅可用当前版 read/read_lines，需重读")
    file=json.loads(body)
    path=header["request"]["name"]
    if path!=file["path"] or quote not in file["text"]:
        raise ValueError("引文不在对应原文 "+ref)
    if path not in cache:
        # Only keep one decoded file, including for long sequences of related citations.
        cache.clear()
        cache[path]=ws.t.z.read(ws.t.files[path]).decode("utf8","replace")
    raw=cache[path]
    start=file["start"]
    pos=raw.find(quote,start,start+len(file["text"]))
    if pos<0:
        raise ValueError("引文无法回查，请换未遮盖片段")
    return dict(path=path,line=sum(1 for _ in re.finditer(r"\r\n?|\n",raw[:pos]))+1,
                offset=pos,version=header["version"]["file"][1:],ref=ref,quote=quote)


class Research:
    def prepare(self,ws):
        self.ws=ws
        self.lines={}
        self.identities={}
        self.docs=sorted((p for p in ws.t.files if re.search(r"(?:^|/)readme(?:\.[\w-]+)*\.(?:md|txt|markdown|mdx|rst)$",p,re.I)
                          and 0<ws.t.files[p].file_size<=12_000_000),key=lambda p:(p.count("/"),len(p),p))
        if self.docs:
            name=self.docs[0]
            notes.exchange(ws,"read",dict(name=name,start=0),ws.read(name))

    def sources(self):
        for ref,body in self.ws.refs.items():
            header,raw=notes.split(body)
            if not header or header["tool"] not in ("read","read_lines") or not notes.current(self.ws,header):
                continue
            try:
                part=json.loads(raw)
            except ValueError:
                continue
            if isinstance(part,dict) and part.get("text"):
                yield ref,part

    def excerpts(self):
        # Numbers remain stable even as the visible window changes. Resolve through
        # the original exchange so stale revisions and invented ids still fail.
        groups={}
        for ref,part in self.sources():
            path=part["path"]
            text=part["text"]
            group=groups.setdefault(path,[])
            for match in re.finditer(r"[^\r\n]+",text):
                quote=match[0].strip()
                if (not 10<=len(quote)<=180 or text.count(quote)!=1
                        or re.match(r"""^(?:import\s|from\s|['"]use strict|\[!|[-*] \[|//|\*\s|#include)""",quote)
                        or "require(" in quote):
                    continue
                key=(path,part["start"]+match.start(),quote)
                if key not in self.identities:
                    number=len(self.lines)+1
                    self.identities[key]=number
                    self.lines[number]=(ref,quote)
                number=self.identities[key]
                if number not in group:
                    group.append(number)
        # Round-robin across files, leaving space for a README or a contrary test.
        for path,ids in groups.items():
            if not implementation(path):
                continue
            # Retain neighbouring statements around a change or return value.
            focus=[i for i,n in enumerate(ids) if re.search(
                r"\b(?:return|throw|yield|emit|dispatch|appendChild|setAttribute|addEventListener)\b|\.[\w$]+\s*=(?!=)",self.lines[n][1])]
            groups[path]=list(dict.fromkeys([ids[j] for i in focus for j in range(max(0,i-2),min(len(ids),i+2))]+ids))
        selected={}
        size=0
        for depth in range(12):
            for path,ids in groups.items():
                if len(ids)<=depth:
                    continue
                n=ids[depth]
                quote=self.lines[n][1]
                if size+len(quote)+10>2400:
                    continue
                selected.setdefault(path,[]).append([n,quote])
                size+=len(quote)+10
        return selected

    def guide(self,turn,turns):
        index={}
        core=False
        for ref,part in self.sources():
            core |= bool(implementation(part["path"]) and not TEST.search(part["path"]) and not EXAMPLE.search(part["path"]))
            key=(part["path"],part["start"])
            if key not in index or len(part["text"])>index[key][1]:
                index[key]=[part["path"],len(part["text"]),ref]
        hint='journeys 数组每项格式 {"question":"问题","claim":"具体行为","example":"使用例","pending":"尚需实测的动作和结果","comparison":"对照理由","conflict":false,"evidence":[["input",编号],["process",编号],["result",编号],["doc",编号]]}，编号用实际整数，不照抄占位。\n证据索引 [原路径(不要加行号或偏移),长度,expand用ref]，已读片段无需重复读取。'
        if not core:
            options=[p for p in module_map(self.ws.t)["menu"] if not EXAMPLE.search(p) and not TEST.search(p)]
            hint+="尚缺产品实现，请先用 read 读实现，候选 "+json.dumps(options[:8],ensure_ascii=False)
        elif turn>=turns-3 or (turn>=3 and len(index)>=4):
            hint+="已有资料请现在交付可查证的一条核心路径，明确其余未证部分，避免耗尽轮次。"
        return (hint+json.dumps(list(index.values())[:32],ensure_ascii=False)
                +"\n摘录表，按文件列出[编号,原文]，写证据时优先引用编号 "
                +json.dumps(self.excerpts(),ensure_ascii=False)+"\n")

    def resolve(self,locator,quote):
        if not isinstance(locator,str) or not isinstance(quote,str):
            raise ValueError("定位符和引文须为字符串")
        if locator in self.ws.refs:
            return locator
        matches={}
        if not quote.strip() or len(quote)>240:
            raise ValueError("引文应为 1–240 字")
        for ref,part in self.sources():
            text=part["text"]
            if locator==f"{part['path']}@{part['start']}" and quote in text:
                return ref
            if locator!=part["path"]:
                continue
            pos=text.find(quote)
            if pos<0:
                continue
            matches.setdefault(part["start"]+pos,ref)
            if text.find(quote,pos+1)>=0 or len(matches)>1:
                raise ValueError("引文重复，请延长到唯一 "+quote[:50])
        if matches:
            return next(iter(matches.values()))
        raise ValueError("无法定位，复制证据索引的定位符及对应原文短引文 "+locator[:100])

    def __call__(self,data):
        ws=self.ws
        for required in ("audience","promise","problems"):
            if required not in data:
                raise ValueError("missing "+required)
        journeys=data.get("journeys")
        if not isinstance(journeys,list) or not journeys:
            raise ValueError("需要基于源码的 journeys")
        if not isinstance(data.get("stopReason"),str) or not data["stopReason"].strip():
            raise ValueError("需要说明阅读停止依据")
        for key in ("coverage","limits"):
            if not data.get(key):
                raise ValueError("未交代 "+key)
        decisions=notes.decisions(ws)
        outstanding={(e["ref"],e["quote"]) for d in decisions.values()
                     for e in d["evidence"] if e["side"]=="against"}
        if any(d["outdated"] for d in decisions.values()):
            raise ValueError("已有证据过期，需重查")
        index=[]
        conflicts=[]
        cache={}
        has_doc=False
        for i, item in enumerate(journeys):
            for key in ("question","claim","example","pending","comparison"):
                if not isinstance(item.get(key),str) or not item[key].strip():
                    actual = type(item[key]).__name__ if key in item else "missing"
                    raise ValueError(f"journeys[{i}].{key} 必须是非空字符串，收到 {actual}。逐条检查，多个要点合写在一个字符串中，不用数组或对象。")
            steps=set()
            against=[]
            checks=set()
            paths=set()
            evidence=[]
            for entry in item["evidence"]:
                if len(entry)==2:
                    kind,number=entry
                    if type(number) is not int or number not in self.lines:
                        raise ValueError("摘录编号无效")
                    ref,quote=self.lines[number]
                else:
                    kind,ref,quote=entry
                    ref=self.resolve(ref,quote)
                row=locate(ws,ref,quote,cache)
                path=row["path"]
                code=implementation(path)
                if kind in ("input","process","result"):
                    if not code or TEST.search(path):
                        raise ValueError(kind+" 不可用 "+path+"，输入、处理、输出须引用实现")
                    steps.add(kind)
                    paths.add(path)
                elif kind=="against":
                    against.append(row)
                    outstanding.discard((ref,quote))
                elif kind=="check" and code:
                    checks.add(path)
                elif kind not in ("doc","limit"):
                    raise ValueError("扩查请引用另一实现或测试，未知用途 "+str(kind))
                has_doc |= path in self.docs and kind in ("doc","against")
                evidence.append(dict(kind=kind,**row))
            if len(steps)!=3:
                raise ValueError("实现缺少 "+str(sorted({"input","process","result"}-steps)))
            if not any(not EXAMPLE.search(p) for p in paths):
                raise ValueError("示例未证明核心处理，请追至产品实现")
            if item.get('conflict') is not bool(against):
                raise ValueError('conflict 必须与 against 对应')
            if against:
                if not checks-paths-{r["path"] for r in against}:
                    raise ValueError("冲突未解决，需扩查独立测试或其他实现并附 check")
                conflicts.append(dict(claim=item["claim"],against=against))
            item["status"]="contested" if against else "source_only"
            index.append(dict(claim=item["claim"],status=item["status"],example=item["example"],
                              pending=item["pending"],evidence=evidence))
        if outstanding or (self.docs and not has_doc):
            raise ValueError("漏交已登记反证或 README 对照，需补查")
        data.update(sourceIndex=dict(repository=ws.t.ledger.head("repository"),claims=index),
                    counterevidence=conflicts,verification="source_only")
