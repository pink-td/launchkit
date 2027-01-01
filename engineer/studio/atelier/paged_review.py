"""Check recorded, assigned pagination trials; does not certify delivery visibility."""
from evidence_bundle import button,cells
from proof import successful,objects,same,unique_rows
from source import load,sha


def require(ok,message):
    if not ok:
        raise ValueError(message)


def trace(folder):
    evidence=load(folder/"evidence.json")
    timing=load(folder/"time.json")
    movie=folder/"operation.mp4"
    require(sha(movie)==load(folder/"measure.json")["digest"],"changed capture")
    return evidence,timing


def audit(evidence,timing,*,key,identity,control,field,listing,detail,write,
          page,search,rejected=False):
    """Endpoint and field bindings come from a test order, never application policy."""
    events=[r for r in timing["events"] if "input" in r]
    views=evidence["views"]
    require(len(views)==len(events)+1 and identity!=control,"unpaired actions")
    requests=evidence["requests"]
    require(all(a["ts"]<=b["ts"] for a,b in zip(requests,requests[1:])) and
            all(a["time"]<=b["time"] for a,b in zip(events,events[1:])),"unordered evidence")
    def action(r):
        return max((i for i,e in enumerate(events) if timing["start"]+e["time"]<=r["ts"]),default=-1)
    def entity(request,value):
        return unique_rows(request,key).get(value)
    def shown(index,value,label):
        require(index>=0,"read outside recording")
        _,row=cells(views[index+1],value)
        require(any(n[1]==str(label) for n in row),"entity not visible in row")
    writes=[r for r in requests if r["path"]==write and r["method"] in ("POST","PATCH","PUT")]
    require(len(writes)==1,"expected one write")
    sent=writes[0]
    require(timing["start"]<=sent["ts"]<timing["end"],"write outside recording")
    submit=action(sent)
    require(submit>=0 and successful(sent)!=rejected,"wrong write outcome")
    require(all(successful(r) for r in requests if r is not sent),"unrelated request failed")
    rows=[v for v in objects(sent["body"]) if same(v.get(key),identity) and field in v]
    require(len(rows)==1,"ambiguous submission")
    new=rows[0][field]
    reads=[r for r in requests if r["method"]=="GET" and r["path"]==listing]
    require(reads and all(page in r["query"] for r in reads),"missing pagination")
    pages=[r for r in reads if r["ts"]<sent["ts"] and not r["query"].get(search)]
    require(len(pages)>=2 and len({r["query"][page] for r in pages})>1,"page not changed")
    before=next((r for r in pages if entity(r,identity) and entity(r,control)),None)
    require(before and before["query"][page]!=pages[0]["query"][page] and not entity(pages[0],identity),"unproven second page")
    old=entity(before,identity)[field]
    other=entity(before,control)
    require(not same(old,new),"unchanged field")
    shown(action(before),identity,old)
    shown(action(before),control,other[field])
    filtered=[r for r in reads if r["query"].get(search) and r["ts"]<sent["ts"]]
    require(filtered and all(same((entity(r,identity) or {}).get(field),old) for r in filtered),
            "search lost identity")
    shown(action(filtered[-1]),identity,old)
    details=[r for r in requests if r["method"]=="GET" and r["path"]==detail]
    prior=[r for r in details if r["ts"]<sent["ts"]]
    final=[r for r in details if r["ts"]>sent["ts"]]
    require(prior and final and final[-1]["ts"]<=timing["end"] and all(entity(r,identity) for r in details),"missing detail identity")
    require(all(same(entity(r,identity)[field],old) for r in prior),"detail changed before save")
    require(all(same(entity(r,identity)[field],old if rejected else new) for r in final),
            "incorrect detail readback")
    filled=[i for i,e in enumerate(events[:submit]) if e["input"].get("op")=="fill"
            and e["input"].get("text")==str(new)]
    require(filled and action(prior[-1])<filled[-1],"no visible edit")
    require(button(views[submit],events[submit]["input"]),"unidentified submit")
    if rejected:
        view=views[submit+1]
        message=next((sent["result"].get(k) for k in ("errmsg","message","msg","error")
                      if isinstance(sent["result"].get(k),str) and sent["result"][k]),None)
        require(message and message in view["text"] and view["url"]==views[submit]["url"],
                "missing error or form dismissed")
        require(not any(x in view["text"].lower() for x in ("提交成功","更新成功","保存成功","successfully")),
                "false success")
        require(any(e["input"]["op"]=="reload" for e in events[submit+1:action(final[-1])+1]),
                "no independent reload after error")
        return dict(error=message,entity=identity,retained=old,submit=submit)
    require(len(prior)>=2 and len(filled)>=2,"missing cancelled attempt")
    cancels=[]
    for i in range(filled[-2]+1,action(prior[-1])):
        event=events[i]
        a=event["input"]
        label=button(views[i],a)
        # The recorder resolves button(text) and scrolls before saving the actual coordinates.
        if a["op"]=="button" and event.get("before") and a.get("x") is not None and a.get("y") is not None:
            label=a["text"].strip().lower()
        if label in ("取消","cancel","discard","放弃"):
            cancels.append(i)
    require(len(cancels)==1 and action(prior[-2])<filled[-2],"no cancellation")
    require(cancels[0]<action(filtered[-1])<action(prior[-1]),"no filtered read after cancellation")
    reloads=[i for i,e in enumerate(events) if e["input"]["op"]=="reload" and i>submit]
    require(reloads,"no reload")
    revisited=[r for r in reads if action(r)>reloads[0] and
               r["query"].get(page)==before["query"][page] and not r["query"].get(search)]
    require(revisited and entity(revisited[0],control)==other,"control changed or missing")
    require(same((entity(revisited[0],identity) or {}).get(field),new),"wrong page result")
    shown(action(revisited[0]),identity,new)
    shown(action(revisited[0]),control,other[field])
    matches=[r for r in reads if r["ts"]>revisited[0]["ts"] and r["query"].get(search)]
    require(matches and same((entity(matches[0],identity) or {}).get(field),new)
            and matches[0]["ts"]<final[-1]["ts"],"missing filtered detail readback")
    shown(action(matches[0]),identity,new)
    return dict(entity=identity,field=field,old=old,new=new,control=control,
                page=before["query"][page],cancel=cancels[0],submit=submit,readback=action(final[-1]))
