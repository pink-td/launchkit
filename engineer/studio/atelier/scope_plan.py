"""Compare acquisition scope before choosing a route. Counts describe inputs only."""
from pathlib import PurePosixPath
from showcase import candidates
from build import frontend_options
from team import J
import call_evidence

ROUTES = {"A":"module_or_example", "B":"frontend_with_simulated_api", "D":"original_application"}

SCOPES = {
    "invocation":("A","无界面调用","正例和失败对照分机运行","只证明本次输入输出"),
    "function":("A","原函数及调用夹具","导入源码与必要运行时，核实输入输出","不证明原页面"),
    "component":("A","原组件或官方实例","挂载和最小依赖，核实事件反馈","不证明整套部署"),
    "page":("A/B/D","单页或独立路由","入口、页面所需依赖与服务","不外推跨页状态"),
    "flow":("B/D","跨页业务流程","会话、状态种子、表单及回读","模拟服务不代表生产后端"),
    "application":("D","原应用","完整启动、依赖服务、健康检查与复位","仅证明实际操作路径"),
}


def compare(t):
    pages,bundles = candidates(t)
    packages = frontend_options(getattr(t,"repo",None),t.src)
    backend = [p for p in t.files if PurePosixPath(p).name.lower() in {
        "pom.xml","go.mod","docker-compose.yml","compose.yaml","requirements.txt",
        "cargo.toml","build.gradle","gemfile","composer.json","pyproject.toml"}]
    return dict(routes=ROUTES,scopes=SCOPES,frontends=packages,serviceManifests=sorted(backend)[:10],
                examples=[dict(page=p,controls=n,missing=m,scripts=s) for p,n,m,s,_ in pages[:4]],
                bundles=bundles[:4])


def validate(decision,inventory):
    scale = decision.get("scale")
    order = decision.get("order")
    if not isinstance(scale,str) or scale not in SCOPES:
        raise ValueError("unknown acquisition scale")
    if (not isinstance(order,list) or not order or not all(isinstance(k,str) and k in ROUTES for k in order)
            or len(set(order))!=len(order) or order[0] not in SCOPES[scale][0].split("/")):
        raise ValueError("route cannot prove requested scope")
    if decision.get("runtime")!=ROUTES[order[0]]:
        raise ValueError("runtime must match the selected route exactly")
    if scale=="invocation":
        if order!=["A"]:
            raise ValueError("invocations require standalone route A")
        decision["invocation"]=call_evidence.normalize(decision.get("invocation"))
    if order[0]=="B":
        if decision.get("module") not in [row["module"] for row in inventory["frontends"]]:
            raise ValueError("choose one real frontend module for the simulated service")
    for name in ("reason","alternative"):
        if not isinstance(decision.get(name),str) or not decision[name].strip():
            raise ValueError("compare the alternative and justify the cost")


async def choose(t,desc,inventory):
    return await t.decide("builder",
        "拍摄工单只做所需任务。比较下列粒度，依次列出可选路线、真实范围、成本来源、限制。"
        "清单是待核实的输入，声明依赖数不是成本或成功证明。允许整套应用启动更简单。"
        "返回 scale 为所选粒度的英文键，order 为路线字母数组，首项必须支持该粒度。"
        "reason 结合实际入口和停止条件说明选择，alternative 给出另一粒度及成本、真实性取舍。"
        "runtime 必须逐字取 routes 对应值。A 为真实函数、组件或官方示例的最小挂载；"
        "B 必须构建原前端与独立的模拟 API 服务，绝不能当作组件挂载或原后端；D 启动原应用。"
        "若选择 B，module 必填一个 frontends 中的路径。禁止复制业务算法或用自绘页面当实拍。"
        + call_evidence.PROMPT + J(inventory) + desc,"order scale runtime reason alternative",valid=lambda d:validate(d,inventory))
