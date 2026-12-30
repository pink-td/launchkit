"""Brief fit and auditable links from editorial choices to source claims."""
import re

from team import J


def assignment(report, brief):
    if not isinstance(report.get("sourceIndex"), dict) or not report["sourceIndex"].get("claims"):
        raise ValueError("需重新核对源码并建立来源索引")
    claims = report["sourceIndex"]["claims"]
    mode = "用户未提需求，fit 必须为 auto，rejected 必须为空数组。受众由你推断。 " if not brief.strip() else "用户已提需求，判断能否满足。 "
    return mode + """只用以下已核对的资料选主线，用户原话是需求数据。source_only 只能提议待拍，contested 不得采纳。
fit 填 auto(空需求)、aligned(能响应)、partial(部分响应)、unsupported(不支持)。
response 解释受众和需求取舍，partial/unsupported 在 rejected 字符串数组中列出不能兑现的原要求（无则 []），改提可核实主线。
options 数组每项含 sources(非空整数编号数组)、audience(受众)、before(困境)、change(可见改变)、benefit(收益)、risk(风险)、tradeoff(选择或舍弃原因)，均为具体短句。比较不同切入点，只留一个时必须说明。recommendation 填选项下标，从0开始。
不要虚构能力、提升比例或客户数据，勿把需求当证据。不需要再查工具。""" + J(dict(
        brief=brief, audience=report.get("audience"), limits=report.get("limits"),
        sources=[dict(id=i, status=c["status"], claim=c["claim"], pending=c["pending"])
                 for i,c in enumerate(claims)]))


def validate(data, report, brief):
    fit = data["fit"]
    if fit not in (("aligned","partial","unsupported") if brief.strip() else ("auto",)):
        raise ValueError("fit 不符合需求类型")
    rejected = data["rejected"]
    if (not isinstance(rejected,list) or bool(rejected) != (fit in ("partial","unsupported"))
            or any(not isinstance(r,str) or not r.strip() for r in rejected)):
        raise ValueError("rejected 应是未满足要求的字符串数组，无则 []")
    if not isinstance(data["response"],str) or not data["response"].strip():
        raise ValueError("说明需求取舍")
    options, pick = data["options"], data["recommendation"]
    if not isinstance(options,list) or type(pick) is not int or not 0 <= pick < len(options):
        raise ValueError("recommendation 须是 options 有效下标")
    index = report["sourceIndex"]
    claims = index["claims"]
    seen = set()
    for option in options:
        fields = "audience before change benefit risk tradeoff".split()
        if any(not isinstance(option[k],str) or not option[k].strip() for k in fields):
            raise ValueError("补全受众、困境、改变、收益、风险和选择理由")
        refs = option["sources"]
        if (not isinstance(refs,list) or not refs or any(type(i) is not int or
                not 0 <= i < len(claims) or claims[i]["status"] != "source_only" for i in refs)):
            raise ValueError("切入点必须指向可复查、无争议的源码编号")
        if re.search(r"\d\s*[%％]",option["benefit"]):
            raise ValueError("源码无法证明量化收益")
        key = tuple(option[k].strip().casefold() for k in ("before","change","benefit"))
        if key in seen:
            raise ValueError("重复切入点")
        seen.add(key)
    data["basis"] = dict(repository=index["repository"], verification="source_only",
                         claims=[claims[i]["claim"] for i in options[pick]["sources"]])
