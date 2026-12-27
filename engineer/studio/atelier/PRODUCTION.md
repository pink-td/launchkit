# LaunchKit · 多场景本地制作

在主工作树打开 `engineer/studio/atelier/Trial.cmd`。管理界面绑定 127.0.0.1:8791，网页和命令行均进入 production.py。运行依赖沿用工作区根目录的 .runtime、.env、node_modules 和本机隔离工作镜像。旧版 workflow.py、finish.py、revision.py 保留作历史回归，不再是生产入口。

~~~powershell
.\Trial.cmd
.\Trial.cmd run https://github.com/owner/project
.\Trial.cmd list
.\Trial.cmd status PROJECT_ID
.\Trial.cmd cancel PROJECT_ID
.\Trial.cmd resume PROJECT_ID
~~~

## 制作过程

- writers.py 以持久化任务、产物摘要和输入版本驱动调度。七个角色共用配置的 DeepSeek。研究和可运行性勘察可并行，导演选定故事后，动效提出镜头需要，声音准备方向。需要具体建议时可直接委派异步子任务。任务依赖及专业决策仍有边界，不能把建议当成实拍。
- explorer.py 负责在隔离环境中运行仓库应用、示例或原始组件。location_unit.py 尝试真实前端搭配模拟状态服务。失败后可以输出明确标注的概念示意。浏览器操作以 CDP 时间戳和事件保存。30 fps 是输出时基，不能推断原始采集每秒产生了 30 张独立画面。
- sequence.py 只允许可用事件进入剪辑。剔除跳转、等待、重载，检测同手势与相同前后画面的重复。导演安排场景和时间，剪辑器检查总长 15–120 秒，单次动作不允许反复使用，缺少内容会退回。复杂产品不保证自动获得足够素材。
- choreography.py 和 motionkit.js 使用独立 JavaScript 场景程序、动态焦点、摄像机、图层和统一坐标。typeset.js 在实拍段保留文字安全区域，图形段独立绘制。composition.py 检测不相邻的输入和结果变化区域。渲染只在隔离工作环境运行。
- score.py 按场景编配两版音乐和独立拟音，依据事件和分段信号选择。可以将有明确授权的本地 WAV 与同名 JSON 放在 engineer/runs/atelier/music，或设置 LK_MUSIC。JSON 包含 license、commercial、sha256，可选 bpm。需由素材提供者核对授权范围，程序只能检查声明与摘要。未提供外部曲库时使用本地采样与合成，不提取参考片音乐。选择时使用音频信号特征，不能代替听感验收。
- screening.py 仅将项目生成的抽样帧发送给配置的模型，客户私有项目不在本轮适用范围。先看未提供剧本的画面，再审查文案与动作。不能由抽帧推断帧间流畅度。premiere.py 依据审片意见退回相应任务，版本变化会使依赖失效。保留整片实拍、预演、候选、帧记录、音频和已知阻断项。
- 额度不足时暂停流程。进程退出后通过原项目恢复。完成镜头缓存保留，未成功提交的任务可能重新调用。已付费请求在写盘前异常中断时无法保证不重复计费。
- review_export.py 可只读提取最近完整的历史分镜、动作、声音、程序。缺少对应未压缩配乐时仅使用同一预演已保存的音轨。导出目录 review-print，与生产状态隔离。审片稿不更新候选或批准状态。不得视为补拍后新版。

## 验证和边界

~~~powershell
python -S test_atelier.py
python -S test_production.py
~~~

测试需要与 Trial.cmd 同样的 PYTHONPATH 和本地依赖。单元测试使用临时存储，不调用付费模型。生产任务会把公开仓库片段、必要的界面与合成画面发送给配置的模型。请勿提供私密凭据或客户生产数据。陌生仓库的运行、构建与媒体代码依赖 Docker 工作镜像和 KVM，不能自动降级为直接在宿主机执行。

审片状态只表示生成了候选。audit.json 的 verified 只覆盖技术核对，approval.decision.releaseBlockers、finalFrameRead 和人工验收必须分别检查。当前未实现独立人类评价或自动发布。示意素材、模拟服务、组件实例和原始应用的成功率应分别统计。
