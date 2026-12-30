"""Source-backed research handoff. Static observations never certify a capture."""
import json
import re

import evidence_notes as notes
from working_set import implementation
from source_map import TEST

PROMPT = """先按受众问题形成候选判断，核对 README、输入、处理、输出及边界。冲突时扩查测试或另一实现，可按包分批追踪。
journeys 每项含非空字符串 question,claim,example,pending(待实测),comparison(文档与实现是否一致及理由)，布尔值 conflict，以及 evidence 数组。
每条证据为 [用途,原文ref,原文连续短引文]。用途 input/process/result 必须各有实现依据，可共用片段。另可用 doc(说明),limit(限制),against(反证),check(扩查)。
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
        self.docs=sorted((p for p in ws.t.files if re.search(r"(?:^|/)readme(?:\.[\w-]+)*\.(?:md|txt)$",p,re.I)
                          and 0<ws.t.files[p].file_size<=12_000_000),key=lambda p:(p.count("/"),len(p),p))
        if self.docs:
            name=self.docs[0]
            notes.exchange(ws,"read",dict(name=name,start=0),ws.read(name))

    def __call__(self,data):
        ws=self.ws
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
        for item in journeys:
            for key in ("question","claim","example","pending","comparison"):
                if not isinstance(item.get(key),str) or not item[key].strip():
                    raise ValueError("journeys 缺少 "+key)
            steps=set()
            against=[]
            checks=set()
            paths=set()
            evidence=[]
            for kind,ref,quote in item["evidence"]:
                row=locate(ws,ref,quote,cache)
                path=row["path"]
                code=implementation(path)
                if kind in ("input","process","result"):
                    if not code or TEST.search(path):
                        raise ValueError("输入、处理、输出须引用实现")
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
