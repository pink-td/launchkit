"""Aggregate receipts without exporting any source, credentials or shell activity."""

from hub import *


def costs(p):
    db = sqlite3.connect((p / "events.db").as_uri() + "?mode=ro", uri=True)
    try:
        return db.execute(
            "select count(*),sum(json_extract(body,'$[1]')) from events where kind='usage'"
        ).fetchone()
    finally:
        db.close()


def report():
    q = ROOT / "review"
    text = [
        "# LaunchKit 试映记录",
        "",
        "两仓通过本地 B 路线的业务证据和文件检查。两片均待人工审片，暂不判商业达标。独立指定业务未作为无提示创作的输入。",
        "",
        "[打开本地试映室](index.html)",
        "",
        "## 作品与素材",
        "",
        "| 作品 | 剪辑长度 | 连续录像 | 独立测试 | 音响 | 模型回执 / 总 tokens |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for p in sorted(q.glob("*--*/*/report.json")):
        a = load(p)
        r = a["repo"]
        w = ROOT / p.parent.parent.name
        if load(w / "review-pointer.json")["hash"] != a["sha"]:
            continue
        m = a["media"]
        b = a.get("pickup", a["proof"][0])["info"]
        c = a.get("independent", [{}])[0].get("info", {})
        rel = p.parent.relative_to(q).as_posix()
        text.append(
            "| [%s](%s/spot.mp4) | %g 秒，%s 帧 | [%.2f 秒](%s/%s) | [%.2f 秒](%s/control-master.mp4) | %s LUFS，%s dBTP | %s / %s |"
            % (
                r,
                rel,
                m["frames"] / 30,
                m["frames"],
                b["seconds"],
                rel,
                a["mainCapture"],
                c.get("seconds", 0),
                rel,
                m["lufs"],
                m["truePeak"],
                *costs(w),
            )
        )
    text.extend(
        [
            "",
            "总 tokens 为本轮成功返回用量的累计，包含研究、失败重试、试剪和修订。它不等于单次成片成本，不含缺少回执的请求。独立业务验证、盲测及同素材实验单列在用量明细中。",
            "",
            "两仓均为未修改的原始前端，使用本地模拟服务和演示数据。每条业务主线均在两台临时虚拟机内独立执行，检查修改、取消、重新提交、刷新读回和未改记录。原片保留登录和等待。CDP 按画面变化提供帧，导出使用 30 fps 时间轴，不保证每秒 30 张独立画面。",
            "",
            "## P0–P7 验收",
            "",
            "| 阶段 | 实测 | 仍需处理 |",
            "| --- | --- | --- |",
            "| P0 | 归档五片、IOE 和模型信息。SortableJS 计划 52 秒，实际 23.73 秒。五片限流 69 条，按旧表排重且未找到同任务的组合 53 个 | 不把 53 个组合当作 53 项确定丢单 |",
            "| P1 | 七角色使用配置的 deepseek-flash。6 个本地测试涵盖版本冲突、租约、并行、持久消息、事务、预算边界和 API。对过期租约拒收 | 协作提案有推迟和拒绝。整个生产应用还没有在每一个崩溃点做故障注入 |",
            "| P2 | [拖动与回原位](../_drag/operation.mp4) 以及四项操作都有连续源。测试动作窗口内相邻原生样本最大间隔分别约 33、50 ms | 回原位是无变化对照。未证明所有环境的取消手势和独立时钟标定误差 |",
            "| P3 | 参数、关键词、用户、商品都通过两次核对。每项再注入 6 类错误，24 个负例全部被拦截 | 复用了已构建的前端包，不代表每次都从零安装依赖。模拟服务不能证明生产系统权限、排名或策略生效 |",
            "| P4 | [原版](../_baseline/reference.mp4) 和 [新引擎研究片](../_reference/study.mp4) 使用同一批原始截图及原声。两仓各有 A/B 试听 | 未做受众盲听与同源盲评。两仓都选了 A 曲，各自独立编写 |",
            "| P5 | Litemall 存在反馈前后停留和采样缺口，补拍后替换部分实拍时段。7.57 秒对照，12 个缓存区间中 8 个摘要未变 | 其余区间含内容相同但按新时间重新取样的情况。登录段还有一次静止间隔超过 100 ms，未用于发布片 |",
            "| P6 | 两个无用户提示项目均有 1080p 完整成片与音轨，解码帧数与锁定时长一致，没有全幅空帧。另附 2 条独立测试录像 | 研发中有人工看样、修改通用引擎、分阶段重跑。不能标为从空工作区单击首轮成功 |",
            "| P7 | React 和 CLI 共用本地服务。两仓成片、录像和四条试听均通过 HTTP 分段读取。下表为独立新仓观察 | 未经外部安全审查，只限本机。其他产品类型尚未打通可靠的自动成片 |",
            "",
            "## 参考片对照与审片意见",
            "",
            "IOE 在 0–2.71 秒建立商品主体，2.71–7.86 秒进入入库与数量输入，7.86–10.36 秒让包装阵列承接数量变化，10.36 秒后回到真实结果。新实验复现了商品数量向画面密度的转换。开头物体仍偏小，部分放大裁切影响输入辨识，原版的动势衔接更自然。该对照用原声固定节奏，不能用来证明自动谱曲达标。",
            "",
            "若依的操作从约 4 秒开始。开关与配置项的关系可读，但首次登录场景建立不够充分，收尾文案仍像操作结果。Litemall 约 6.2 秒才进入搜索关键词推荐设置。货架主体更贴合行业，前段可以更快进入问题。两条都使用了类似的文字放大、界面跟焦和标志收尾。听感上低频切分和过渡音仍显相近。技术指标通过无法消除这些差距。",
            "",
            "盲看复述、首次想划走的时间、声音 A/B 偏好与维护者发布意愿目前均无独立受试者数据。应按原计划每片至少 5 位目标受众，4/5 分辨用途与结果。无反馈不能算通过。",
            "",
            "## 预先固定的五个新仓",
            "",
            "以两种方式分别探索。表中的录像只说明采集器记录了交互，使用最小测试夹具的片段不能算原产品界面实拍。此轮只测构建与采集，不计入完整成片成功率。原应用探索 0/5 取得交互录像。最小组件退路 2/5 取得测试夹具录像，分别是主题应用和查询解析。其余三个在依赖、源码定位、组件运行阶段未能取得交互录像。未取得证据的模型自述没有计作成功。",
            "",
            "| 仓库和提交 | 原应用探索录像 | 最小组件探索录像 |",
            "| --- | --- | --- |",
        ]
    )
    for row in load(ROOT / "_blind/pins.json"):
        base = ROOT / "_blind" / row["repo"].replace("/", "--")

        def result(phase, name):
            a = load(base / (phase + ".json"))
            if not a:
                return "进行中"
            return (
                "[查看探索录像](../_blind/" + base.name + "/" + name + "/operation.mp4)"
                if a["recorded"]
                else "未取得"
            )

        text.append(
            "| %s @ %s | %s | %s |"
            % (
                row["repo"],
                row["sha"][:9],
                result("runtime", "exploration"),
                result("component", "component"),
            )
        )
    text.extend(
        [
            "",
            "## 用量回执",
            "",
            "| 目录 | 接口调用回执 | 总 tokens |",
            "| --- | --- | --- |",
        ]
    )
    for p in ROOT.rglob("events.db"):
        if "_jobs" in p.parts:
            continue
        text.append(
            "| %s | %d | %d |"
            % (p.parent.relative_to(ROOT).as_posix(), *costs(p.parent))
        )
    (q / "REPORT.md").write_text("\n".join(text) + "\n", "utf8")


if __name__ == "__main__":
    report()
