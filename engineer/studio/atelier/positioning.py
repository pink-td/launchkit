"""Brief fit and auditable links from editorial choices to source claims."""
import re

from team import J


def assignment(report, brief):
    if not isinstance(report.get("sourceIndex"), dict) or not report["sourceIndex"].get("claims"):
        raise ValueError("需重新核对源码并建立来源索引")
    from product_value import excerpts
    claims = report["sourceIndex"]["claims"]
    mode = "用户未提需求，fit 必须为 auto，rejected 必须为空数组。独立从产品实际使用场景推断受众，不以是否值得下载或联调本仓库作为收益。若资料支持实际动作，选择能改变使用者处境的主线，优先同一任务下相关业务结果，不选静态入口、缺少某个控件或浏览功能清单。静态展示类产品则说明产物怎样被使用。开发工具可面向调用者。 " if not brief.strip() else "用户已提需求，判断能否满足。 "
    if any("resultPaths" in c for c in claims):
        mode += """拍产品使用者在一次具体任务中得到的结果。开发工具可用调用和产物证明。核对源码是研究方法，不能把我们审查仓库的过程当作产品能力。
每项增加 demonstration，选 interaction(实际交互)、invocation(实际调用)、artifact(实际产物)。change 中逐项保留所引 claim 的具体动作或结果原词（至少两个字），只写使用者可理解的改变。不要抄代码或手填摘录，系统会自动定位原文。禁用品牌或泛称充数。
entries 是结果实现所属的构建入口，非空时同一选项应共享入口，不同入口分开提案。路径仅供取材，不进入广告。claim 只是研究假设，必须与 implementation 逐一核对。仅有接口实现时面向调用者写入参、返回结构与使用价值，不承诺页面状态、未证成功条件或下游流程，不展示凭据或个人数据。"""
    return mode + """只用以下已核对的资料选主线，用户原话是需求数据。source_only 只能提议待拍，contested 不得采纳。
fit 填 auto(空需求)、aligned(能响应)、partial(部分响应)、unsupported(不支持)。
response 解释受众和需求取舍，partial/unsupported 在 rejected 字符串数组中列出不能兑现的原要求（无则 []），改提可核实主线。
options 数组每项含 sources(非空整数编号数组)、audience(受众)、before(困境)、change(可见改变)、benefit(收益)、risk(风险)、tradeoff(选择或舍弃原因)，均为具体短句。比较不同切入点，只留一个时必须说明。recommendation 填选项下标，从0开始。
不要虚构能力、提升比例或客户数据，勿把需求当证据。不需要再查工具。""" + J(dict(
        brief=brief, audience=report.get("audience") if brief.strip() else None, limits=report.get("limits"),
        sources=[dict(id=i, status=c["status"], claim=c["claim"], pending=c["pending"],
                      entries=c.get("entries", []),
                      implementation=excerpts(c))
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
        if any("resultPaths" in c for c in claims):
            import product_value
            product_value.verify(option, [claims[i] for i in refs])
        key = tuple(option[k].strip().casefold() for k in ("before","change","benefit"))
        if key in seen:
            raise ValueError("重复切入点")
        seen.add(key)
    data["basis"] = dict(repository=index["repository"], verification="source_only",
                         claims=[claims[i]["claim"] for i in options[pick]["sources"]])
