"""One exploratory route in a disposable offline page; never outcome proof."""
from __future__ import annotations
import math
import re
import time
import unicodedata

DOMAINS=(
 ("task",r"\b(?:tasks?|checklists?|to[- ]?dos?)\b|任务|待办|清单","Draft launch checklist"),
 ("note",r"\b(?:notes?|memos?|documents?|drafts?|pages?)\b|笔记|备忘录|文稿|文档","Ideas for a rain garden"),
 ("project",r"\b(?:projects?|boards?)\b|项目|看板","Paper lantern planning"),
 ("food",r"\b(?:recipes?|meals?|groceries|shopping|foods?)\b|菜谱|菜单|食物|购物|食材","Roasted pumpkin"),
 ("item",r"\b(?:items?|lists?|collections?|entries|records?)\b|条目|列表|记录","Weekend sketchbook"),
)
DOMAINS=tuple((k,re.compile(p,re.I),v) for k,p,v in DOMAINS)
CHILD_VALUES={
    "task":"Pack color swatches",
    "note":"Sketch the cover layout",
    "food":"Roasted pepper wrap",
    "item":"Measure the display shelf",
}
SAFE_VALUES=frozenset([v for _,_,v in DOMAINS]+list(CHILD_VALUES.values()))
CONTAINER=re.compile(r"\b(?:lists?|projects?|boards?|collections?|folders?|notebooks?|checklists?)\b|清单|列表|项目|看板|分类|文件夹",re.I)
CHILD=re.compile(r"\b(?:tasks?|subtasks?|to[- ]?dos?|items?|entries|cards?|notes?|steps?|ingredients?)\b|子任务|任务|待办|条目|卡片|笔记|食材|步骤",re.I)
CHILD_SHORT=re.compile(r"\b(?:what needs to be done|what to do|type a task|write a note)\b|添加一项|新增一项|要做什么|输入待办",re.I)
BLOCK=re.compile(r"sign[\s-]?(?:in|up|out)|log[\s-]?(?:in|out)|password|passcode|credential|oauth|"
 r"\b(?:email|phone|account|register|profile|settings|admin|invite|message|send|share|"
 r"publish|upload|import|export|download|attach|delete|remove|archive|reset|clear|discard|"
 r"payment|pay|purchase|buy|checkout|billing|subscribe|upgrade|order|contact|support|"
 r"template|notification|terms|agree|consent|permission|privacy|web|online)\b|"
 r"https?://|[\w.+-]+@[\w.-]+\.[a-z]{2,}|(?:sk-|ghp_|github_pat_)[\w-]{9,}|"
 r"登录|注册|账号|账户|密码|凭据|邀请|发送|消息|分享|发布|上传|导入|导出|下载|附件|删除|移除|归档|重置|清空|"
 r"付款|购买|支付|结账|订阅|升级|订单|联系|客服|模板|通知|授权|同意|隐私|验证码|邮箱|手机号",re.I)
AUTH=re.compile(r"pass(?:word|code)|user.?name|e-?mail|login|one.?time|oauth|PIN.?code|密码|登录|用户名|邮箱|验证码",re.I)
START=re.compile(r"^(?:[+＋]\s*)?(?:new|create|add)(?:\s+(?:a|an))?(?:\s+.+)?$|"
                 r"^(?:[+＋]\s*)?(?:新建|创建|新增|添加)(?:\s*.+)?$",re.I)
GENERIC=re.compile(r"^(?:new|create|add|新建|创建|新增|添加)$",re.I)
COMMIT=re.compile(r"^(?:create|add|save|done|confirm|ok)(?:\s+(?:a|an))?(?:\s+.+)?$|"
                  r"^(?:创建|新增|添加|保存|完成|确认|确定)(?:\s*.+)?$",re.I)
PLAIN=re.compile(r"^(?:save|done|confirm|ok|保存|完成|确认|确定)$",re.I)
BLANK=re.compile(
    r"^[+＋◆○◇⊕➕✦•▶▪□\s]*(?:start\s+from\s+scratch\b|(?:start|create)\s+(?:with\s+)?(?:a\s+)?"
    r"blank\s+(?:project|list|board|notebook|collection)\b|(?:blank|empty)(?:\s+(?:project|list|board|notebook|collection))?\b|"
    r"从空白开始|从头创建|从头开始|(?:新建|创建)?空白(?:项目|列表|清单|看板|笔记本|集合))",re.I)
ENTER_MARK=re.compile(
    r"\b(?:press|hit|tap)\s+(?:the\s+)?enter(?:\s+key)?\b|"
    r"(?:按下?|敲|点击)\s*(?:回车|Enter)(?:键)?|回车(?:新增|添加|创建|确认|保存|完成)",re.I)
NAME=re.compile(r"\b(?:name|title|task|subtask|note|draft|project|item|list|entry|card|step|recipe|ingredient)\b|"
                r"标题|名称|任务|待办|笔记|文稿|项目|条目|卡片|步骤|清单|食材|菜谱",re.I)
SECONDARY=re.compile(r"description|comment|body|details|tags?|search|filter|find|描述|备注|正文|标签|搜索|筛选|查找",re.I)
SEARCH=re.compile(r"\b(?:search|find|filter)\s+(?:(?:in|my|your|all|the)\s+)*"
                  r"(?:tasks?|notes?|memos?|items?|projects?|records?|list|recipes?)\b|"
                  r"(?:搜索|查找|筛选)(?:我的|本地|全部)?(?:任务|待办|笔记|项目|条目|记录|清单|菜谱)",re.I)
DEFAULT=re.compile(r"^(?:untitled|new|my first|my new|default|未命名|新建|默认)"
                   r"(?:[\s -]*(?:task|note|memo|list|project|board|item|recipe|document|draft|任务|笔记|清单|项目|条目|文档))?"
                   r"(?:[\s -]+[0-9]{1,3})?$",re.I)

def _text(value,limit=100):
    return " ".join(unicodedata.normalize("NFKC",value).split())[:limit] if isinstance(value,str) else ""

def _label(r):
    return _text(r.get("label"))

def _safe(r):
    if not isinstance(r,dict) or not _label(r) or r.get("hidden") or r.get("visible") is False:
        return False
    b=r.get("box")
    if not isinstance(b,(list,tuple)) or len(b)!=4 or not all(type(v) in (int,float) and math.isfinite(v) for v in b):
        return False
    x,y,w,h=b
    return 0<=x and 0<=y and w>=10 and h>=10 and x+w<=1600.2 and y+h<=1000.2 and not BLOCK.search(
        " ".join(_text(r.get(k),140) for k in ("label","hint","placeholder","id")))

def _domain(s):
    return next((k for k,p,_ in DOMAINS if p.search(s)),None)

def _native_button(row):
    return _safe(row) and (row.get("tag")=="button" or row.get("role")=="button" or
                            row.get("tag")=="input" and row.get("type") in ("button","submit"))

def blank_allowed(row):
    # Leading icon glyphs are presentation, not operation semantics. Never discard words.
    s=_label(row);s=s.lstrip();p=0
    while p<len(s) and (unicodedata.category(s[p]) in ('So','Sk','Mn') or s[p].isspace()):p+=1
    return bool(_native_button(row) and (BLANK.match(s[p:]) or re.match(r'^start\s+blank(?:\s|$)',s[p:],re.I)))

def click_allowed(row):
    """Finite visible local start/confirm vocabulary; caller still applies policy."""
    if blank_allowed(row):
        return True
    if not _native_button(row):
        return False
    label=_label(row)
    if not (START.fullmatch(label) or COMMIT.fullmatch(label)):
        return False
    return bool(_domain(label) or CHILD.search(label) or GENERIC.fullmatch(label) or PLAIN.fullmatch(label))

def allow_enter(row):
    """Only a clearly marked non-form native text control."""
    if (not _safe(row) or row.get("tag")!="input" or row.get("type") not in ("text","")
            or row.get("form") or row.get("inputmode") in ("numeric","decimal","tel","email","url")):
        return False
    s=" ".join(_text(row.get(k),140) for k in ("label","placeholder","hint"))
    return bool(ENTER_MARK.search(s) and (CHILD.search(s) or CHILD_SHORT.search(s)) and not SECONDARY.search(s))

def _id(r):
    x,y,w,h=r["box"]
    return (r.get("tag"),r.get("type"),_text(r.get("id")),_label(r).casefold(),
            round(x/12),round(y/12),round(w/12),round(h/12))

def _visible(raw):
    if isinstance(raw,dict):
        raw=raw.get("visible",[])
    if not isinstance(raw,(list,tuple)):
        return []
    out=[]
    for v in raw[:250]:
        s=_text(v[0] if isinstance(v,(tuple,list)) and v else v.get("text") if isinstance(v,dict) else v,145)
        if s and not BLOCK.search(s):
            out.append(s)
    return out

def _unique(rows,rate):
    scores=sorted(((rate(r),i,r) for i,r in enumerate(rows)),key=lambda v:-v[0])
    if not scores or scores[0][0]<=0 or len(scores)>1 and scores[0][0]==scores[1][0]:
        return None
    return scores[0][2]

def _opener(r,dom):
    if not click_allowed(r) or blank_allowed(r) or not START.fullmatch(_label(r)) or r.get("form"):
        return 0
    d=_domain(_label(r))
    return 4+(d==dom) if d else int(bool(dom and GENERIC.fullmatch(_label(r))))

def _field(r,dom):
    if r.get("tag") not in ("textarea","input") or r.get("type") not in ("textarea","text","") or (
            r.get("inputmode") in ("numeric","decimal","tel","email","url")):
        return 0
    s=_label(r)+" "+_text(r.get("placeholder"))
    if SECONDARY.search(s) or not NAME.search(s):
        return 0
    value=_text(r.get("value"),80)
    if value and not DEFAULT.fullmatch(value):
        return 0
    return 3 if re.search(r"\b(?:name|title)\b|名称|标题",s,re.I) else 2 if _domain(s)==dom else 1

def _commit(r,dom,new,screen):
    if not click_allowed(r) or blank_allowed(r) or not COMMIT.fullmatch(_label(r)):
        return 0
    d=_domain(_label(r))
    if d:
        return (4 if new else 3) if d==dom else 0
    return 2 if new or screen and PLAIN.fullmatch(_label(r)) else 0

def _shown(rows,text,name):
    t=name.casefold()
    return any(t==s.casefold() or len(t)>=8 and t in s.casefold() for s in text) or any(
        (r["tag"] not in ("input","textarea","select") or r.get("type")=="checkbox") and
        t in _label(r).casefold() for r in rows)

def _blank_title(row):
    label=_label(row)+" "+_text(row.get("placeholder"))
    raw=_text(row.get("value"),80)
    if (row.get("tag")!="input" or row.get("type") not in ("text","") or
            row.get("inputmode") in ("numeric","decimal","tel","email","url") or
            SECONDARY.search(label) or not NAME.search(label) or
            (CHILD.search(label) and not CONTAINER.search(label)) or
            (raw and (len(raw)>64 or BLOCK.search(raw) or AUTH.search(raw) or
                      re.search(r"\d{5,}|[A-Za-z0-9_-]{27,}|[<>@/\\]",raw)))):
        return 0
    return 3 if CONTAINER.search(label) else 1


def _child_button(row):
    s=_label(row)
    first=re.search(r"^(?:[+＋]\s*)?(?:new|create|add)(?:\s+(?:an?|another))?\s+"
                    r"(?:task|subtask|item|entry|card|note|step|ingredient)\b|"
                    r"^(?:新建|创建|新增|添加)(?:任务|子任务|条目|卡片|笔记|步骤|食材)",s,re.I)
    return bool(click_allowed(row) and not blank_allowed(row) and START.fullmatch(s) and
                (first or (CHILD.search(s) or CHILD_SHORT.search(s)) and not CONTAINER.search(s)))

def _child_field(row,modal=False):
    s=_label(row)+" "+_text(row.get("placeholder"))
    if CONTAINER.search(s) or row.get("tag") not in ("input","textarea"):
        return 0
    if CHILD_SHORT.search(s) and row.get("type") in ("text","textarea","") and not _text(row.get("value")):
        return 4
    return _field(row,_domain(s) or "item") if modal or CHILD.search(s) else 0

def _object_shown(rows,text,name):
    target=name.casefold()
    return any(target==s.casefold() for s in text) or any(
        (r.get("tag")=="input" and r.get("type")=="checkbox" and target in _label(r).casefold()) or
        (r.get("tag") not in ("input","textarea","select") and target==_label(r).casefold())
        for r in rows)

def discover(page, read_controls, apply_control, permitted, observe, *, forms=None):
    """Return up to three witnessed prefixes for independent cold replay."""
    deadline=time.monotonic()+14
    raw=[];candidates=[];count=0
    def view():
        text=_visible(observe(page))
        got=read_controls(page)
        if not isinstance(got,list):
            return [],text
        if any(isinstance(r,dict) and (r.get("type") in ("email","password","tel") or
               r.get("tag") in ("input","textarea") and AUTH.search(_label(r)+" "+_text(r.get("hint")))) for r in got):
            raise ValueError("credential surface")
        return [r for r in got if _safe(r)],text

    def step(row,op,value):
        nonlocal count
        if count>=6 or time.monotonic()>=deadline or not _safe(row) or not permitted(row,op,value):
            return None
        count+=1
        if apply_control(page,row,op,value) is False:
            return None
        raw.append({"row":dict(row),"op":op,"value":value})
        wait=getattr(page,"wait_for_timeout",None)
        if callable(wait):
            wait(160)
        return view()

    def offer():
        if raw and len(candidates)<3 and (not candidates or len(candidates[-1])!=len(raw)):
            candidates.append(list(raw))

    def offer_form():
        if forms is None or count>4 or time.monotonic()>=deadline:return False
        qualified=forms(page)
        allowed=[q for q in qualified[:2] if 1<=len(q)<=6-count]
        if allowed:
            candidates.extend([list(raw)+q for q in allowed][:3-len(candidates)])
        return bool(allowed)

    def child_flow(rows,words,home_ids,dom):
        """Never emit the container itself as a completed child action."""
        if count>4:
            return False
        new=[r for r in rows if _id(r) not in home_ids]
        field=_unique(new,lambda r:_child_field(r))
        opened=False
        if field is None:
            button=_unique(new,lambda r:3 if _child_button(r) else 0)
            if not button or count>3:
                return False
            before_open={_id(r) for r in rows}
            state=step(button,"click","")
            if not state:
                return False
            rows,words=state
            if offer_form():return True
            field=_unique([r for r in rows if _id(r) not in before_open],lambda r:_child_field(r,True))
            if not field:
                return False
            opened=True
        name=CHILD_VALUES.get(_domain(_label(field)) or ("task" if dom=="project" else dom),CHILD_VALUES["item"])
        if _object_shown(rows,words,name):
            return False
        old_ids={_id(r) for r in rows}
        result=step(field,"fill",name)
        if not result:
            return False
        rows,words=result
        typed_ids={_id(r) for r in rows}
        def local_add(r):
            if _id(r) in home_ids or not click_allowed(r):
                return 0
            if _child_button(r):
                return 4
            if opened and COMMIT.fullmatch(_label(r)) and (PLAIN.fullmatch(_label(r)) or GENERIC.fullmatch(_label(r))):
                return 2
            return 0
        button=_unique(rows,local_add)
        checkbox_after_fill=any(r.get("type")=="checkbox" and name.casefold() in _label(r).casefold()
                                and _id(r) not in old_ids for r in rows)
        if button:
            result=step(button,"click","")
            if not result:
                return False
            rows,words=result
        elif not checkbox_after_fill:
            live=[r for r in rows if _id(r)==_id(field) and _text(r.get("value"),80)==name and allow_enter(r)]
            if len(live)!=1:
                return False
            result=step(live[0],"enter","Enter")
            if not result:
                return False
            rows,words=result
        if not _object_shown(rows,words,name):
            return False
        offer()
        if count>=6:
            return True
        checks=[r for r in rows if r.get("tag")=="input" and r.get("type")=="checkbox" and
                not r.get("checked") and not r.get("form")]
        exact=[r for r in checks if name.casefold() in _label(r).casefold()]
        generic=[r for r in checks if _id(r) not in old_ids|typed_ids and
                 re.search(r"complete|finish|mark|done|check|完成|勾选",_label(r),re.I)]
        mark=exact[0] if len(exact)==1 else generic[0] if not exact and len(generic)==1 else None
        if mark:
            result=step(mark,"toggle","on")
            if result:
                rr,tt=result
                if _object_shown(rr,tt,name) and any(
                    r.get("type")=="checkbox" and r.get("checked") is True and
                    (r.get("id") and r.get("id")==mark.get("id") or _label(r)==_label(mark))
                    for r in rr
                ):
                    offer()
        return True

    try:
        home,headings=view()
        context=_domain(" ".join(headings))
        opener=_unique(home,lambda r:_opener(r,context))
        if not opener:
            return []
        domain=_domain(_label(opener)) or context
        if not domain:
            return []
        initial={_id(r) for r in home}
        state=step(opener,"click","")
        if not state:
            return []
        rows,words=state
        if offer_form():return candidates
        is_container=bool(CONTAINER.search(_label(opener)) or GENERIC.fullmatch(_label(opener)) and
                          (domain=="project" or CONTAINER.search(" ".join(headings))))
        fresh=[r for r in rows if _id(r) not in initial]
        blank=_unique(fresh,lambda r:4 if blank_allowed(r) else 0)
        if is_container and blank:
            title=_unique(fresh,_blank_title)
            if title is None:
                return candidates
            # A newly opened container wizard may supply a useful local name.
            # Respect it; only populate a genuinely empty title field.
            default=_text(title.get("value"),80)
            if not default:
                synthetic=next(v for k,_,v in DOMAINS if k==domain)
                named=step(title,"fill",synthetic)
                if not named:
                    return candidates
                rows,words=named
                blank=_unique([r for r in rows if _id(r) not in initial],
                              lambda r:4 if blank_allowed(r) else 0)
                if not blank:
                    return candidates
            opened=step(blank,"click","")
            if opened and not offer_form():
                child_flow(*opened,initial,domain)
            return candidates
        explicit_outer=any(CONTAINER.search(_label(r)) and _field(r,domain) for r in fresh)
        direct_child=any(_child_field(r) or _child_button(r) for r in fresh)
        if is_container and direct_child and not explicit_outer:
            child_flow(rows,words,initial,domain)
            return candidates
        field=_unique(fresh,lambda r:_field(r,domain) if not (is_container and explicit_outer
                        and not CONTAINER.search(_label(r))) else 0)
        if not field:
            if direct_child:
                child_flow(rows,words,initial,domain)
            return candidates
        default=_text(field.get("value"),80)
        name=default if DEFAULT.fullmatch(default) else next(v for k,_,v in DOMAINS if k==domain)
        if not default:
            state=step(field,"fill",name)
            if not state:
                return []
            rows,words=state
        visible_before_commit={_id(r) for r in rows}
        def appeared(rr,tt):
            return _shown(rr,tt,name) and not _shown(home,headings,name)
        editing=any(_domain(s)==domain and START.fullmatch(s) for s in words)
        save=_unique(rows,lambda r:_commit(r,domain,_id(r) not in initial,editing))
        # A live name preview is not a created item while the explicit
        # local commit is still present on the newly opened surface.
        if not appeared(rows,words) or (save and _id(save) not in initial):
            if not save:
                return []
            state=step(save,"click","")
            if not state:
                return []
            rows,words=state
            if is_container and any(_id(r) not in initial and (_child_button(r) or _child_field(r))
                                    for r in rows if _id(r)!=_id(field)):
                child_flow(rows,words,initial,domain)
                return candidates
            if not appeared(rows,words):
                confirm_session=any(_domain(s)==domain and START.fullmatch(s) for s in words)
                confirm=_unique([r for r in rows if _id(r) not in visible_before_commit],
                    lambda r:_commit(r,domain,True,True) if confirm_session else 0)
                if not confirm:
                    return []
                state=step(confirm,"click","")
                if not state:
                    return []
                rows,words=state
        children_here=any(_id(r) not in initial and (_child_button(r) or _child_field(r)) for r in rows
                          if _id(r)!=_id(field))
        if is_container or (children_here and GENERIC.fullmatch(_label(opener))):
            child_flow(rows,words,initial,domain)
            return candidates
        if not appeared(rows,words):
            return []
        offer()
        checks=[r for r in rows if r.get("tag")=="input" and r.get("type")=="checkbox"
                and not r.get("checked") and not r.get("form")]
        explicit=[r for r in checks if name.casefold() in _label(r).casefold()]
        new=[r for r in checks if _id(r) not in visible_before_commit and
             re.search(r"complete|finish|mark|done|check|完成|勾选",_label(r),re.I)]
        mark=explicit[0] if len(explicit)==1 else new[0] if not explicit and len(new)==1 else None
        if mark:
            state=step(mark,"toggle","on")
            if state:
                rr,tt=state
                if any(r.get("type")=="checkbox" and r.get("checked") is True and
                        (r.get("id") and r.get("id")==mark.get("id") or _label(r)==_label(mark)) for r in rr
                       ) and _shown(rr,tt,name):
                    offer()
            return candidates
        search=[r for r in rows if r.get("tag")=="input" and r.get("type") in ("search","text")
                and not r.get("form") and SEARCH.search(_label(r)) and not _text(r.get("value"))]
        if len(search)==1 and name in SAFE_VALUES:
            state=step(search[0],"fill",name)
            if state:
                rr,tt=state
                if _shown(rr,tt,name) and any(len(s)>=3 and name.casefold() not in s.casefold() and s not in tt for s in words):
                    offer()
        return candidates
    except Exception:
        # Stop this disposable route on observation, isolation or control
        # errors. The caller still must prove any previously reached prefix.
        return candidates
