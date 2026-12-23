"""Fail-closed proof for a native SVG, canvas with a visible witness, or list.

Pure analysis of three synchronized observations from each isolated browser run.
No browser control, snapshots, disk writes, network access, or repository logic.
The claim describes only the observed scope (session vs. independently retained).
"""
from __future__ import annotations

import hashlib
import io
import json
import math
import re
import unicodedata

W, H = 1600, 1000
RESAMPLE = (136, 92)
SECRET = re.compile(
    r"(?:[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:sk-|ghp_|github_pat_|xox[baprs]-)[\w-]{9,}|"
    r"bearer\s+[\w.=-]{7,}|(?:api.?key|password|secret|access.?token)\s*[:=]\s*\S{5,})", re.I)
DECORATIVE = re.compile(
    r"theme|(?:dark|light) mode|font size|full.?screen|zoom|contrast|"
    r"highlight|focus|cursor|typing|caret|motion|animations?|rotate view|scroll|"
    r"主题|字体|深色|暗色|夜间|全屏|放大|缩小|对比度|高亮|聚焦|光标|动画|滚动", re.I)
LOADING = re.compile(
    r"^(?:success|done|loading|working|ready|result|output|preview|saved|updated|"
    r"error|failed|invalid|empty|no results?|完成|成功|正在加载|结果|预览|失败|错误|无结果)[\s.!…]*$", re.I)
BAD_WITNESS = re.compile(
    r"\b(error|failed|invalid|required|unavailable|unauthorized|incorrect|loading|failed|pending)\b|"
    r"错误|失败|无结果|未授权|加载中|请输入|必填", re.I)
FILTER = re.compile(r"\b(filter|search|find|query)\b|筛选|搜索|查找", re.I)
SORT = re.compile(r"\b(sort|order|rank)\b|排序", re.I)
ADD = re.compile(r"\b(add|save|insert|create|append)\b|添加|新增|保存|插入", re.I)
DRAW = re.compile(r"\b(draw|add|insert|create|generate|plot)\b|新增|绘制|添加|生成", re.I)
KNOWN_OPS = {"click","fill","select","key","drag","press","choose","toggle","slide","enter"}
STATUS_WORDS={
    "status:open":("open","to do","todo","待办","未开始"),
    "status:active":("in progress","进行中"),
    "status:done":("done","complete","completed","已完成","完成"),
    "status:enabled":("enabled","启用","已启用"),
    "status:disabled":("disabled","停用","已停用"),
}
STATUS_TOKEN={word:state for state,words in STATUS_WORDS.items() for word in words}
STATUS_SUFFIX=re.compile(r"^(.+)(?:\s*[/|·—–]\s*|\s*:\s*)([^/|·—–]+)$")
SHAPES = {"rect","circle","ellipse","line","polyline","polygon","path"}
ALLOWED_ATTR = {
    "rect": {"x","y","width","height","rx","ry","transform"},
    "circle": {"cx","cy","r","transform"},
    "ellipse": {"cx","cy","rx","ry","transform"},
    "line": {"x1","x2","y1","y2","transform"},
    "polyline": {"points","transform"}, "polygon": {"points","transform"},
    "path": {"d","transform"},
}

# Fixed read-only browser code. Values read from untrusted HTML are data only,
# never selectors to run, story instructions, code, or host commands.
OBSERVE_JS = r"""
() => {
  const seen = new WeakMap(), serial={svg:0,canvas:0,list:0};
  const bs = e => {const r=e.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(x=>Math.round(x*10)/10);};
  const human = text => {
    const t=String(text || '').replace(/\s+/g,' ').trim().slice(0,108);
    return /@|(?:sk-|ghp_|github_pat_)[A-Za-z0-9_-]{9,}|bearer\s+\w+|(?:password|credential|secret)\s*[:=]/i.test(t)?'':t;
  };
  const safeid = value => /^[a-z0-9_.:-]{1,56}$/i.test(value || '') ? String(value) : '';
  const clears = (e,hit=true) => {
    if(!e?.isConnected||e.closest('[hidden],[inert],[aria-hidden=true],[contenteditable=true]')) return false;
    const [x,y,w,h]=bs(e), style=getComputedStyle(e);
    if(w<2||h<2||x<0||y<0||x+w>innerWidth+.2||y+h>innerHeight+.2||
        style.display==='none'||style.visibility!=='visible'||Number(style.opacity)<.3) return false;
    if(!hit)return true;
    return [.25,.5,.75].some(n=>e.contains(document.elementFromPoint(x+w*n,y+h/2)));
  };
  const junk = e => !!e.closest('nav,[role=navigation],header,footer,[role=menu],a[href],button,[role=button]');
  const akey = (e,i) => safeid(e.getAttribute('data-key')||e.getAttribute('data-id')||e.id)||'';
  const attrNames = {
    rect:['x','y','width','height','rx','ry','transform'],
    circle:['cx','cy','r','transform'],ellipse:['cx','cy','rx','ry','transform'],
    line:['x1','x2','y1','y2','transform'],polyline:['points','transform'],polygon:['points','transform'],
    path:['d','transform']
  };
  const maybePart = e => {
    const p=e.closest('[class],[id]');
    return /caret|cursor|selection.box|focus.ring|pointer|handle|hover|decoration/i.test(
      [e.id,e.getAttribute('class'),p?.getAttribute('class'),p?.id].join(' '));
  };
  const nodes=document.querySelectorAll('svg,canvas,ul,ol,table,[role=list],[role=grid],[role=treegrid]');
  const result=[];
  for (const e of Array.from(nodes).slice(0,180)) {
    const name=e.localName;
    const kind=name==='svg'?'svg':name==='canvas'?'canvas':'list';
    const index=serial[kind]++;
    const parent=e.parentElement?.closest('svg,canvas,ul,ol,table,[role=list],[role=grid],[role=treegrid]');
    if(parent&&seen.has(parent)||junk(e)||!clears(e))continue;
    const box=bs(e);
    if(box[2]<(kind==='list'?84:52)||box[3]<30)continue;
    const id=kind+':'+(akey(e,index)||index);
    const common={kind,id,box,label:human(e.getAttribute('aria-label')||e.getAttribute('title'))};
    if(kind==='svg') {
      const all=e.querySelectorAll('rect,circle,ellipse,line,polyline,polygon,path');
      const geometry=[];
      for(const [n,part] of Array.from(all).slice(0,80).entries()){
        if(part.closest('defs,symbol,mask,pattern,clipPath,marker,foreignObject')||!clears(part,false)||maybePart(part))continue;
        const tag=part.localName;
        const attrs={};
        for(const attr of attrNames[tag]||[]){
          const raw=part.getAttribute(attr);
          if(raw&&raw.length<360&&/^[a-z0-9.,+\- ()%]+$/i.test(raw)) attrs[attr]=raw;
        }
        if(Object.keys(attrs).length){
          const rect=bs(part);
          if(rect[0]>=box[0]-2&&rect[1]>=box[1]-2&&rect[0]+rect[2]<=box[0]+box[2]+2&&rect[1]+rect[3]<=box[1]+box[3]+2)
            geometry.push({id:akey(part,n)||tag+':'+n,tag,attrs,box:rect});
        }
      }
      if(geometry.length) result.push({...common,geometry,truncated:all.length>80});
    } else if(kind==='canvas') {
      const candidates=new Map();
      for(const key of (e.getAttribute('aria-describedby')||'').split(/\s+/)){
        if(key){const desc=document.getElementById(key); if(desc)candidates.set(desc,'aria-describedby');}
      }
      const context=e.closest('figure') || (e.parentElement?.querySelectorAll('canvas').length===1 ? e.parentElement:null);
      if(context)for(const x of Array.from(context.querySelectorAll('output,[role=status],[role=meter],figcaption')).slice(0,9))
        candidates.set(x,'adjacent-structured');
      const witness=[];
      for(const [x,source] of candidates){
        if(witness.length>=6)break;
        if(!clears(x)||junk(x)||x.querySelector('input,textarea,select,button,canvas'))continue;
        const v=human(x.innerText || x.textContent);
        if(v)witness.push({id:akey(x,witness.length)||source+':'+witness.length,source,text:v,box:bs(x)});
      }
      if(witness.length)result.push({...common,witness});
    } else {
      let all=e.matches('ul,ol,[role=list]')?
         e.querySelectorAll(':scope > li,:scope > [role=listitem]'):
         e.querySelectorAll('tbody > tr,[role=row],:scope > tr');
      const rows=[];
      for(const [i,row] of Array.from(all).slice(0,45).entries()){
        if(row.closest('thead')||!clears(row)||row.closest('nav,[role=menu]')||
            row.matches('[role=row]')&&row.querySelector('[role=columnheader]')) continue;
        const t=human(row.innerText);
        if(!t || row.querySelector('input:not([type=checkbox]),textarea,[contenteditable]'))continue;
        const checks=Array.from(row.querySelectorAll('input[type=checkbox]')).filter(x=>clears(x));
        let checkbox=null;
        let state='';
        if(checks.length===1){
          const el=checks[0];
          checkbox={id:akey(el,0)||'native-checkbox:0',box:bs(el)};
          state=el.checked?'checked':'unchecked';
        }
        const states=[
          [/^(?:open|to do|todo|待办|未开始)$/,'status:open'],
          [/^(?:in progress|进行中)$/,'status:active'],
          [/^(?:done|complete|completed|已完成|完成)$/,'status:done'],
          [/^(?:enabled|启用|已启用)$/,'status:enabled'],
          [/^(?:disabled|停用|已停用)$/,'status:disabled'],
        ];
        const statusElements=Array.from(row.querySelectorAll('output,[role=status]')).filter(x=>clears(x));
        const status=statusElements.find(x=>states.some(([re])=>re.test(human(x.innerText||x.textContent).toLowerCase())));
        const split=t.split(/\s*[\/|·—–]\s*|\s*:\s*/);
        const suffix=split.length>=2?split.at(-1):'';
        const word=human(status?.innerText||status?.textContent||suffix).toLowerCase();
        const statusState=states.find(([re])=>re.test(word))?.[1]||'';
        let statusBox=null;
        if(statusState){
          const walker=document.createTreeWalker(status||row,NodeFilter.SHOW_TEXT);
          for(let node,n=0;n<85&&(node=walker.nextNode());n++){
            if(!clears(node.parentElement,false))continue;
            const original=node.textContent;
            const at=original.toLowerCase().lastIndexOf(word);
            if(at<0||/\S/.test(original.slice(at+word.length)))continue;
            const range=document.createRange();
            range.setStart(node,at);range.setEnd(node,at+word.length);
            const rect=range.getBoundingClientRect();
            if(rect.width<5||rect.height<5)continue;
            const hit=document.elementFromPoint(rect.x+rect.width/2,rect.y+rect.height/2);
            if(!node.parentElement.contains(hit))continue;
            statusBox=[rect.x,rect.y,rect.width,rect.height].map(x=>Math.round(x*10)/10);
            break;
          }
        }
        if(!state&&statusState&&statusBox)state=statusState;
        rows.push({id:akey(row,i),text:t,state,box:bs(row),checkbox,statusBox,statusState});
      }
      if(rows.length)result.push({...common,rows,truncated:all.length>45});
    }
    if(result.length>=16)break;
    seen.set(e,true);
  }
  return result;
}
"""


def _text(value, limit=108):
    if not isinstance(value, str) or len(value) > limit * 3:
        return ""
    t = " ".join(unicodedata.normalize("NFKC", value).split())
    return t[:limit] if t and not SECRET.search(t) else ""


def _ident(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,80}", value) else ""


def _box(value):
    if not isinstance(value, (list, tuple)) or len(value) != 4:
        return None
    if not all(type(n) in (int,float) and math.isfinite(n) for n in value):
        return None
    x,y,w,h = value
    if x<0 or y<0 or w<1 or h<1 or x+w>W+.2 or y+h>H+.2:
        return None
    return x,y,w,h


def _norm(box):
    x,y,w,h=box
    return [round(v,6) for v in ((x+w/2)/W,(y+h/2)/H,w/W,h/H)]


def _union(boxes, pad=0):
    b = [v for v in boxes if v]
    if not b:
        return None
    x=max(0,min(t[0] for t in b)-pad);y=max(0,min(t[1] for t in b)-pad)
    r=min(W,max(t[0]+t[2] for t in b)+pad);d=min(H,max(t[1]+t[3] for t in b)+pad)
    return x,y,r-x,d-y


def _contains(a,b,pad=2.0):
    return a[0]-pad <= b[0] and a[1]-pad <= b[1] and a[0]+a[2]+pad >= b[0]+b[2] and a[1]+a[3]+pad >= b[1]+b[3]


def _near(a,b,margin=7.0):
    return all(abs(u-v)<=margin for u,v in zip(a,b))


def _svg(record):
    result={}
    for m in record.get("geometry",[])[:80]:
        key, tag, rect = _ident(m.get("id")),m.get("tag"),_box(m.get("box"))
        attrs=m.get("attrs")
        if not key or key in result or tag not in SHAPES or not rect or not isinstance(attrs,dict):
            return None
        if not _contains(record["box"],rect):
            return None
        keep=[]
        for k,v in attrs.items():
            if k not in ALLOWED_ATTR[tag]:
                continue   # No paint, class, focus flags, theme, or user-provided metadata.
            if not isinstance(v,str) or not 0<len(v)<360 or not re.fullmatch(r"[A-Za-z0-9.,+\- ()%]+",v):
                return None
            tokens=re.findall(r"[-+]?(?:[0-9]*[.])?[0-9]+(?:[eE][-+]?[0-9]+)?|[A-Za-z%]",v)
            if not tokens or len(tokens)>200:
                return None
            doc=tuple(round(float(t),3) if t[0] in "-+0123456789." else t for t in tokens)
            if any(isinstance(t,float) and (not math.isfinite(t) or abs(t)>1e7) for t in doc):
                return None
            keep.append((k,doc))
        if not keep:
            return None
        result[key]=(tag,tuple(sorted(keep)),rect)
    return result or None


def _list(record):
    result={}
    for i,m in enumerate(record.get("rows",[])[:45]):
        content,rect=_text(m.get("text")),_box(m.get("box"))
        if not content or not rect or not _contains(record["box"],rect):
            return None
        key=_ident(m.get("id")) or "text:"+content.casefold()
        if key in result:
            return None
        state=m.get("state")
        if state not in ("", "checked", "unchecked", "status:open", "status:active", "status:done", "status:enabled", "status:disabled"):
            return None
        c=m.get("checkbox")
        checkbox=None
        if isinstance(c,dict):
            q=_box(c.get("box"))
            tag=_ident(c.get("id"))
            if q and tag and _contains(rect,q) and 7<=min(q[2:])<=max(q[2:])<=55:
                checkbox=(tag,q)
        status_box=_box(m.get("statusBox"))
        if status_box and (not _contains(rect,status_box) or min(status_box[2:])<5):
            status_box=None
        status=m.get("statusState")
        if status not in STATUS_WORDS:
            status=None
        result[key]=(content,state,rect,checkbox,status_box,status)
    return result or None


def _canvas(record):
    result={}
    for v in record.get("witness",[])[:6]:
        key=_ident(v.get("id"));t=_text(v.get("text"));rect=_box(v.get("box"))
        source=v.get("source")
        if not key or key in result or not t or not rect or source not in ("aria-describedby","adjacent-structured"):
            continue
        a=record["box"]
        if (abs((a[0]+a[2]/2)-(rect[0]+rect[2]/2))>max(350,a[2]/2+130) or
                abs((a[1]+a[3]/2)-(rect[1]+rect[3]/2))>max(255,a[3]/2+120)):
            continue
        result[key]=(t,source,rect)
    return result or None


def _decode(records):
    result={}
    duplicate=set()
    if not isinstance(records,list):
        return result
    for record in records[:16]:
        if not isinstance(record,dict) or record.get("truncated"):
            continue
        kind,key,b=record.get("kind"),_ident(record.get("id")),_box(record.get("box"))
        if not key or b is None or kind not in TYPES:
            continue
        r=dict(record,box=b)
        try:
            structure=TYPES[kind](r)
        except (AttributeError,OverflowError,TypeError,ValueError):
            continue
        if structure is None:
            continue
        index=kind,key
        if index in result:
            duplicate.add(index)
        result[index]=(r,structure)
    for d in duplicate:
        result.pop(d,None)
    return result


TYPES={"svg":_svg,"list":_list,"canvas":_canvas}


def _signature(kind,s):
    pairs=[(k,v[0],v[1]) for k,v in s.items()]
    return tuple(pairs if kind=="list" else sorted(pairs))


def _fingerprint(kind, structure):
    data=json.dumps(_signature(kind,structure),ensure_ascii=False,separators=(",",":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def state_at(records, evidence):
    """Canonical native structure only; a lookup does not independently prove success."""
    try:
        trail=evidence.get("surface",evidence)
        kind,key=trail["kind"],trail["key"]
        r=_decode(records).get((kind,key))
        return _fingerprint(kind,r[1]) if r is not None else None
    except (AttributeError,KeyError,TypeError,ValueError):
        return None


def _echo(value,probes):
    s=value.casefold().strip()
    for probe in probes:
        p=probe.casefold().strip()
        if not p:
            continue
        if s==p or (len(p)>=3 and p in s and not p.isnumeric()):
            return True
        if p.isnumeric() and re.fullmatch(r"(?:entered|input|输入|内容)?[:：\s]*"+re.escape(p)+r"[\s.]*",s):
            return True
    return False


def _svg_claim(before, after, label):
    keys=before.keys() & after.keys()
    moved=[k for k in sorted(keys) if before[k][:2]!=after[k][:2]]
    added=set(after)-set(before)
    gone=set(before)-set(after)
    if not moved and not (added and not gone and DRAW.search(label)):
        return None
    if len(keys)>=2 and len(moved)==len(keys) and not (added or gone):
        # Only differences in component geometry, not shifting the entire SVG.
        drifts=[(after[k][2][0]-before[k][2][0],after[k][2][1]-before[k][2][1],
                 after[k][2][2]-before[k][2][2],after[k][2][3]-before[k][2][3]) for k in moved]
        if all(max(abs(a-b) for a,b in zip(t,drifts[0]))<1.8 for t in drifts) and (
                abs(drifts[0][0])+abs(drifts[0][1])>=1.8 and abs(drifts[0][2])+abs(drifts[0][3])<1.8):
            return None
    changed=sorted(set(moved)|added|gone)
    after_boxes=[after[k][2] for k in changed if k in after]
    old_boxes=[before[k][2] for k in changed if k in before]
    if not after_boxes:
        return None
    qualitative = "图形中有 %d 个 SVG 图元在操作后改变了几何状态" % len(changed)
    if not moved:
        qualitative = "图形中新增了 %d 个可见 SVG 图元" % len(added)
    return {"target":_union(after_boxes,4),"area":_union(old_boxes+after_boxes,7),
            "claim":qualitative,
            "before":{"marks":len(before)},"after":{"marks":len(after),"changedMarks":len(changed)},
            "details":"native_mark_geometry","scope":"in_session",
            "geometryMasks":[(before[k][2] if k in before else None,after[k][2] if k in after else None)
                              for k in changed]}


def _canvas_claim(before,after,label,probes,surface):
    del label
    choices=[]
    for k in before.keys() & after.keys():
        a, old_source, ar = before[k]
        b, new_source, br = after[k]
        if (old_source!=new_source or a==b or _echo(b,probes) or LOADING.fullmatch(b) or
                BAD_WITNESS.search(b) or not _near(ar[:2]+(0,0),br[:2]+(0,0),14.0)):
            continue
        # Pure timers/debug counters are not result witnesses for browser footage.
        if re.search(r"\bfps\b|\bframes?\s*(?:per|:)|elapsed|timer|counter|鼠标位置|调试|耗时|帧率",a+" "+b,re.I):
            continue
        choices.append((k,b,a,br))
    if not choices:
        return None
    _, latest, prior, witness_box=sorted(choices)[0]
    return {"target":surface,"area":surface,"claim":"画布画面发生变化，可见结果为："+latest,
            "before":{"witness":prior},"after":{"witness":latest},"witnessROI":_norm(witness_box),
            "details":"canvas_with_visible_result_witness","scope":"in_session"}


def _status_parts(text):
    m=STATUS_SUFFIX.fullmatch(text)
    if m:
        base=m[1].strip()
        label=STATUS_TOKEN.get(m[2].strip().casefold())
        if base and label:
            return base,label
    return None


def _inner_box(b, fraction=.17):
    x,y,w,h=b
    return x+w*fraction,y+h*fraction,w*(1-2*fraction),h*(1-2*fraction)


def _list_item_proof(key, old, new):
    a, before, br, acheck, astatus_box, astatus=old
    b, after, ar, bcheck, bstatus_box, bstatus=new
    if before==after or not _near(br,ar,3):
        return None
    if {before,after}=={"checked","unchecked"}:
        if (not acheck or not bcheck or acheck[0]!=bcheck[0] or
                not _near(acheck[1],bcheck[1],2.5)):
            return None
        control=_union([acheck[1],bcheck[1]])
        witness=[{"kind":"checkbox","box":_inner_box(control),"control":control}]
        info="native_checkbox_mark"
        if a!=b:
            if key.startswith("text:"):
                return None
            initial,final=_status_parts(a),_status_parts(b)
            if (not initial or not final or initial[0]!=final[0] or 
                    initial[1]!=astatus or final[1]!=bstatus or not astatus_box or not bstatus_box):
                return None
            desired=lambda mark,s: s=="status:done" if mark=="checked" else s in ("status:open","status:active")
            if not desired(before,astatus) or not desired(after,bstatus):
                return None
            if abs(astatus_box[0]-bstatus_box[0])>12 or abs(astatus_box[1]-bstatus_box[1])>7:
                return None
            witness.append({"kind":"status_text","box":_union([astatus_box,bstatus_box],1)})
            info="native_checkbox_and_visible_status"
        return info,witness
    # Explicit business status in a visible status region can change without a
    # checkbox. Bind to the same named object rather than a replacement row.
    if (not key.startswith("text:") and before in STATUS_WORDS and after in STATUS_WORDS and
            astatus==before and bstatus==after and astatus_box and bstatus_box):
        aa,bb=_status_parts(a),_status_parts(b)
        if a==b or (aa and bb and aa[0]==bb[0]):
            return "same_object_status_text", [{"kind":"status_text","box":_union([astatus_box,bstatus_box],1)}]
    return None


def _list_claim(before,after,label,keep_a,keep_b,surface):
    old_keys=list(before);new_keys=list(after)
    missing=[k for k in old_keys if k not in after]
    added=[k for k in new_keys if k not in before]
    common=set(before)&set(after)
    changes=[(k,r) for k in new_keys if k in common and (r:=_list_item_proof(k,before[k],after[k]))]
    if changes and len(changes)<=4:
        state=[k for k,_ in changes]
        target=_union([after[k][2] for k in state],5)
        direction={after[k][1] for k in state}
        words={"checked":"已勾选","unchecked":"未勾选","status:open":"待办","status:active":"进行中",
               "status:done":"完成","status:enabled":"启用","status:disabled":"停用"}
        result_word=words[next(iter(direction))] if len(direction)==1 else "不同业务状态"
        witness=[w for k,(_,pieces) in changes for w in pieces]
        return {"target":target,
                "area":_union([w["box"] for w in witness],5),
                "claim":"同一列表中有 %d 条原有条目变为%s" % (len(state),result_word),
                "before":{"itemCount":len(before)},
                "after":{"itemCount":len(after),"changedState":len(state),
                          "stateWitnesses":[name for _,(name,_) in changes]},
                "details":"same_item_state","scope":"in_session","edgeWitness":witness}
    # Addition is never inferred from raw echo. Both independent reopens must
    # still show the same rows in the same component.
    if added and not missing and ADD.search(label):
        sig=_signature("list",after)
        if keep_a and keep_b and _signature("list",keep_a)==sig==_signature("list",keep_b):
            target=_union([after[k][2] for k in added],5)
            return {"target":target,"area":target,
                    "claim":"列表新增 %d 条可见条目，两次重新打开后条目仍在" % len(added),
                    "before":{"itemCount":len(before)},"after":{"itemCount":len(after),"addedItems":len(added)},
                    "details":"list_addition_retained","scope":"verified_after_reopen"}
    unchanged=all(before[k][:2]==after[k][:2] for k in common)
    if missing and unchanged and not added and after and FILTER.search(label):
        return {"target":surface,"area":surface,
                "claim":"筛选操作后，当前可见列表由 %d 条缩为 %d 条" % (len(before),len(after)),
                "before":{"itemCount":len(before)},"after":{"itemCount":len(after)},
                "details":"list_filtered_subset","scope":"in_session"}
    if not missing and not added and unchanged and old_keys!=new_keys and SORT.search(label):
        return {"target":surface,"area":surface,"claim":"排序操作后，同一组列表条目的可见顺序改变",
                "before":{"itemCount":len(before)},"after":{"itemCount":len(after),"orderChanged":True},
                "details":"list_reordered","scope":"in_session"}
    return None


def _same_rows_layout(model, other):
    return tuple(model)==tuple(other) and all(_near(v[2],other[k][2],3.5) for k,v in model.items())


def _natural_append(before,after,old_box,new_box,retained_a,retained_b):
    previous=list(before); latest=list(after)
    if latest[:len(previous)]!=previous or len(latest)<=len(previous) or len(latest)-len(previous)>6:
        return False
    if not all(before[k][:2]==after[k][:2] and _near(before[k][2],after[k][2],3.5) for k in previous):
        return False
    if not all(r and _near(r[0]["box"],new_box,4) and _same_rows_layout(after,r[1])
               for r in (retained_a,retained_b)):
        return False
    # Old container padding, original row spacing, and height of actual added
    # rows explain the whole size change; unexplained region expansion fails.
    ys=[before[k][2] for k in previous]
    if any(q[1]<p[1]+p[3]-3 for p,q in zip(ys,ys[1:])):
        return False
    last=ys[-1]
    last_bottom=last[1]+last[3]
    heights=sorted(v[3] for v in ys)
    h=heights[len(heights)//2]
    old_gap=max([0]+[q[1]-p[1]-p[3] for p,q in zip(ys,ys[1:])])
    allowed_gap=min(35,max(6,old_gap+5,h*.65))
    tail=last_bottom
    for k in latest[len(previous):]:
        x,y,w,new_h=after[k][2]
        if (not -2.5<=y-tail<=allowed_gap or not 7<=new_h<=max(h*2.5,h+20) or
                abs(x-last[0])>12 or abs(w-last[2])>max(12,last[2]*.15)):
            return False
        tail=y+new_h
    extra=new_box[3]-old_box[3]
    return extra>0 and abs(extra-(tail-last_bottom))<=max(5,min(13,h*.24))

def _frames(run):
    # An optional explicit alignment makes multi-action setup frames harmless.
    f=run.get("surfaceFrames")
    if f is None:
        f=run.get("frames",[])
        if len(f)<3:return None
        f=[f[0],f[-2],f[-1]]
    if len(f)!=3 or not all(isinstance(t,(tuple,list)) and len(t)==2 for t in f):
        return None
    times=[t[0] for t in f]
    if not all(type(t) in (int,float) and math.isfinite(t) for t in times) or not (times[0]+.12<times[1] and times[1]+.18<times[2]):
        return None
    return [t[1] for t in f]


def _open_jpeg(data):
    from PIL import Image
    if not isinstance(data,bytes) or not 30<=len(data)<=5_000_000:
        raise ValueError("image missing or out of budget")
    with Image.open(io.BytesIO(data)) as image:
        if image.format not in {"JPEG","PNG"} or image.width*image.height>3_200_000 or image.width<160 or image.height<100:
            raise ValueError("unsupported image layout")
        if abs(image.width/image.height-W/H)>.025:
            raise ValueError("unexpected native viewport ratio")
        return image.convert("RGB")


def _crop(im,b):
    from PIL import Image
    x,y,w,h=b
    px=lambda n:round(n*im.width/W)
    py=lambda n:round(n*im.height/H)
    return im.crop((px(x),py(y),px(x+w),py(y+h))).resize(RESAMPLE,Image.Resampling.BOX)


def _diff(a,b,threshold=31):
    from PIL import ImageChops
    r,g,b=ImageChops.difference(a,b).split()
    return ImageChops.lighter(ImageChops.lighter(r,g),b).point(lambda n:255 if n>threshold else 0)


def _count(mask):
    return mask.histogram()[-1]


def _expected_mark_pixels(area, boxes):
    from PIL import Image,ImageChops
    from PIL.ImageDraw import Draw
    allowed=Image.new("L",RESAMPLE)
    ax,ay,aw,ah=area
    def stamp(b,inset=False):
        im=Image.new("L",RESAMPLE)
        if not b:
            return im
        x,y,w,h=b
        shrink=min(5,min(w,h)*.11) if inset else 0
        l=max(0,round((x+shrink-ax)/aw*RESAMPLE[0]))
        t=max(0,round((y+shrink-ay)/ah*RESAMPLE[1]))
        r=min(RESAMPLE[0]-1,round((x+w-shrink-ax)/aw*RESAMPLE[0]))
        d=min(RESAMPLE[1]-1,round((y+h-shrink-ay)/ah*RESAMPLE[1]))
        if r>=l and d>=t:
            Draw(im).rectangle((l,t,r,d),fill=255)
        return im
    for old,new in boxes:
        if old and new and not _near(old,new,3.0):
            # A geometric resize/move must paint the part that is entered or
            # vacated. A focus outline in the old common area is not evidence.
            mask=ImageChops.difference(stamp(old),stamp(new))
        else:
            mask=stamp(new or old,True)
        allowed=ImageChops.lighter(allowed,mask)
    return allowed


def _edge_patch(im, spec):
    from PIL import Image,ImageChops,ImageDraw,ImageFilter,ImageOps
    x,y,w,h=spec["box"]
    r=(round(x*im.width/W),round(y*im.height/H),round((x+w)*im.width/W),round((y+h)*im.height/H))
    size=(56,46) if spec["kind"]=="checkbox" else (122,38)
    im=im.convert("L").crop(r).resize(size,Image.Resampling.BICUBIC)
    dist=im.histogram()
    def percentile(level):
        target=size[0]*size[1]*level
        cumulative=0
        for i,count in enumerate(dist):
            cumulative+=count
            if cumulative>=target:
                return i
        return 255
    # Never stretch low-amplitude codec noise into a high-contrast witness.
    if percentile(.975)-percentile(.025)<34:
        return Image.new("L",size)
    norm=ImageOps.autocontrast(im,cutoff=2)
    if spec["kind"]=="status_text":
        # Compare the location of dark letter ink, not its hue/base brightness.
        mask=norm.point(lambda v:255 if v<126 else 0)
    else:
        raw=im.filter(ImageFilter.FIND_EDGES).point(lambda v:255 if v>44 else 0)
        edges=norm.filter(ImageFilter.FIND_EDGES).point(lambda v:255 if v>57 else 0)
        mask=ImageChops.darker(raw,edges)
    ImageDraw.Draw(mask).rectangle((0,0,size[0]-1,size[1]-1),outline=0,width=3)
    return mask


def _witness_pixels(images, specs):
    from PIL import ImageChops
    for spec in specs:
        neg,a,b=[[_edge_patch(im,spec) for im in row] for row in images]
        def changed(row):
            z,e,f=row
            return ImageChops.darker(ImageChops.difference(z,e),ImageChops.difference(z,f))
        still=ImageChops.darker(changed(a),changed(b))
        n=ImageChops.lighter(ImageChops.difference(neg[0],neg[1]),ImageChops.difference(neg[0],neg[2]))
        matched=ImageChops.subtract(still,n)
        required=14 if spec["kind"]=="checkbox" else max(32,int(max(_count(q) for q in a+b)*.12))
        if _count(matched)<required:
            return False
        if max(_count(ImageChops.difference(row[1],row[2])) for row in (a,b))>max(35,_count(matched)*.30):
            return False
    # A claim about a small checkbox / label is not a global theme repaint.
    viewport=(0,0,W,H)
    area=RESAMPLE[0]*RESAMPLE[1]
    if any(_count(_diff(_crop(row[0],viewport),_crop(row[-1],viewport)))>area*.24 for row in images[1:]):
        return False
    return True


def _mask_boxes(area, boxes):
    from PIL import Image,ImageDraw
    mask=Image.new("L",RESAMPLE)
    paint=ImageDraw.Draw(mask)
    x,y,w,h=area
    for u,v,q,r in boxes:
        l=max(0,round((u-x)/w*RESAMPLE[0]))
        t=max(0,round((v-y)/h*RESAMPLE[1]))
        u=min(RESAMPLE[0]-1,round((u+q-x)/w*RESAMPLE[0]))
        v=min(RESAMPLE[1]-1,round((v+r-y)/h*RESAMPLE[1]))
        if l<=u and t<=v:
            paint.rectangle((l,t,u,v),fill=255)
    return mask


def _visual(images, area, action_boxes, surface_kind, geometry=None, whole=None, witness=None):
    from PIL import ImageChops
    from PIL.ImageDraw import Draw
    n,a,b=[[ _crop(i,area) for i in sample] for sample in images]
    n0,n1,n2=n
    a0,a1,a2=a
    b0,b1,b2=b
    working=RESAMPLE[0]*RESAMPLE[1]
    illum=max(_count(_diff(n0,a0)),_count(_diff(a0,b0)))
    if illum>working*.085:
        return 0,None,"replay_baseline_not_aligned"
    masks=[_diff(x0,v) for x0,g1,g2 in (a,b) for v in (g1,g2)]
    joint=masks[0]
    for m in masks[1:]:
        joint=ImageChops.darker(joint,m)
    negative=ImageChops.lighter(_diff(n0,n1),_diff(n0,n2))
    joint=ImageChops.subtract(joint,negative)
    if witness:
        joint=ImageChops.darker(joint,_mask_boxes(area,[w["box"] for w in witness]))
        native=[w["control"] for w in witness if w.get("control")]
        # A native checkbox is itself a result witness only in its verified
        # interior and only after passing the independent edge/negative check.
        action_boxes=[u for u in action_boxes if not any(_near(u,v,3) for v in native)]
    if geometry:
        joint=ImageChops.darker(joint,_expected_mark_pixels(area,geometry))
    elif surface_kind=="canvas":
        # A canvas's own focus border alone cannot corroborate its result.
        trim=Draw(joint)
        trim.rectangle((0,0,RESAMPLE[0]-1,RESAMPLE[1]-1),outline=0,width=3)
    d=Draw(joint)
    x,y,w,h=area
    for u,v,q,r in action_boxes:
        if u>x+w or v>y+h or u+q<x or v+r<y:continue
        xp=lambda a:round((a-x)/w*RESAMPLE[0])
        yp=lambda b:round((b-y)/h*RESAMPLE[1])
        d.rectangle((max(0,xp(u)-2),max(0,yp(v)-2),min(RESAMPLE[0]-1,xp(u+q)+2),
                     min(RESAMPLE[1]-1,yp(v+r)+2)),fill=0)
    changed=_count(joint)
    if changed<26:
        return changed,None,"local_pixels_not_repeatably_changed"
    target=joint.getbbox()
    if not target:
        return changed,None,"local_pixels_not_repeatably_changed"
    if changed>working*.86:
        return changed,None,"mostly_global_repaint_not_local_result"
    if whole and not _near(area,whole,4):
        # Check temporally outside the tight result crop too: an animation can
        # overshoot the claimed ROI while the cropped interior looks identical.
        drift=max(_count(_diff(_crop(case[1],whole),_crop(case[2],whole))) for case in images[1:])
        if drift>max(35,min(85,changed*.16)):
            return changed,None,"native_surface_not_settled"
    if max(_count(_diff(a1,a2)),_count(_diff(b1,b2)),_count(_diff(a2,b2)))>max(24,changed*.19):
        return changed,None,"native_result_pixels_not_stable"
    x1,y1,x2,y2=target
    if max(x2-x1,y2-y1)<7 or min(x2-x1,y2-y1)<4:
        return changed,None,"too_narrow_for_readable_result"
    region=(x+x1/RESAMPLE[0]*w,y+y1/RESAMPLE[1]*h,(x2-x1)/RESAMPLE[0]*w,(y2-y1)/RESAMPLE[1]*h)
    return changed,_norm(region),"repeatable_local_native_pixels"


def verify_surface(negative, one, two, plan):
    """Return (proof or None, observed joint pixels). All three runs are required.

    Surface records use pixel boxes for the same 1600×1000 viewport. They must
    refer to the supplied frame before, early after, and settled after. Optional
    retained observations can certify persistence after a separately controlled
    reopen; they are never treated as part of the continuous media track.
    """
    try:
        if not isinstance(plan,list) or not 1<=len(plan)<=5:
            return None,0
        last=plan[-1]
        label=_text(last.get("row",{}).get("label") or last.get("row",{}).get("text") or last.get("label"))
        if not label or DECORATIVE.search(label) or last.get("op") not in KNOWN_OPS:
            return None,0
        probes=[_text(p.get("value") or p.get("probe"),72) for p in plan]
        action_boxes=[]
        for p in plan:
            row=p.get("row",{})
            if row.get("tag",row.get("kind")) in ("button","input","textarea","select"):
                if (b:=_box(row.get("box"))) is not None:
                    action_boxes.append(b)
        runs=(negative,one,two)
        structs=[r.get("surfaces") for r in runs]
        if any(not isinstance(s,list) or len(s)!=3 for s in structs):
            return None,0
        maps=[[_decode(z) for z in s] for s in structs]
        neg, a, b = maps
        common=set.intersection(*(set(m) for z in maps for m in z))
        ra,rb=[_decode(r.get("retained",[])) for r in (one,two)]
        sources=[_frames(r) for r in runs]
        if not all(sources):
            return None,0
        readings=None
        best=0
        for key in sorted(common, key=lambda k:({"svg":0,"canvas":1,"list":2}[k[0]],k[1])):
            kind, sid=key
            ref=a[0][key][0]["box"]
            views=[s[key][0]["box"] for z in maps for s in z]
            final_box=a[-1][key][0]["box"]
            variable=(kind=="list" and not _near(ref,final_box))
            if kind=="list":
                if any(any(abs(u-v)>3.5 for u,v in zip(ref[:3],box[:3])) for box in views):
                    continue
                early=[*neg,a[0],b[0]]
                late=[a[1],a[2],b[1],b[2]]
                if (not all(_near(ref,s[key][0]["box"],3.5) and
                            _same_rows_layout(a[0][key][1],s[key][1]) for s in early) or
                        not all(_near(final_box,s[key][0]["box"],3.5) and
                                _same_rows_layout(a[2][key][1],s[key][1]) for s in late)):
                    continue
            elif not all(_near(ref,v) for v in views):
                continue
            sig=lambda r:_signature(kind,r[key][1])
            baseline=sig(a[0]);new=sig(a[-1])
            if new==baseline or not all(sig(s)==baseline for s in [*neg,b[0]]) or not all(
                    sig(s)==new for s in [a[1],b[1],b[2]]):
                continue
            before=a[0][key][1]; after=a[-1][key][1]
            if kind=="svg":
                outcome=_svg_claim(before,after,label)
            elif kind=="canvas":
                outcome=_canvas_claim(before,after,label,probes,ref)
            else:
                outcome=_list_claim(before,after,label,
                                    ra.get(key,(None,None))[1],rb.get(key,(None,None))[1],ref)
            if not outcome:
                continue
            if variable and (outcome["details"]!="list_addition_retained" or not _natural_append(
                    before,after,ref,final_box,ra.get(key),rb.get(key))):
                continue
            if readings is None:
                readings=[[_open_jpeg(i) for i in data] for data in sources]
            witness=outcome.get("edgeWitness")
            if witness and not _witness_pixels(readings,witness):
                continue
            changed,roi,quality=_visual(readings,outcome["area"],action_boxes,kind,
                                        outcome.get("geometryMasks"),_union([ref,final_box]),witness)
            best=max(best,changed)
            if roi is None:
                continue
            target=_norm(outcome["target"])
            check=dict(ok=True,kind=kind,reason=quality,claim=outcome["claim"],matched=[outcome["claim"]],
                       pixels=changed,region=roi,effect=roi,targetROI=target,resultROI=target,
                       surface=dict(kind=kind,id=sid,key=sid,beforeSig=_fingerprint(kind,before),
                                    afterSig=_fingerprint(kind,after),before=outcome["before"],after=outcome["after"],
                                    evidence=outcome["details"],scope=outcome["scope"],
                                    naturalListGrowth=variable,
                                    localMarkEvidence=[v["kind"] for v in (witness or [])]),
                       negativeExcluded=True,independentReplays=2)
            if outcome.get("witnessROI"):
                check["surface"]["witnessROI"]=outcome["witnessROI"]
            return check,changed
        return None,best
    except (AttributeError,IndexError,TypeError,ValueError,OverflowError,OSError,KeyError):
        return None,0
