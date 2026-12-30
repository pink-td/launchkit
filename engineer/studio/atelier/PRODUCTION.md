# LaunchKit · 多场景本地制作

在主工作树打开 `engineer/studio/atelier/Trial.cmd`。管理界面绑定 127.0.0.1:8791，网页和命令行均进入 production.py。运行依赖沿用工作区根目录的 .runtime、.env、node_modules 和本机隔离工作镜像。旧版 workflow.py、finish.py、revision.py 保留作历史回归，不再是生产入口。

~~~powershell
.\Trial.cmd
.\Trial.cmd run https://github.com/owner/project
.\Trial.cmd list
.\Trial.cmd status PROJECT_ID
.\Trial.cmd inspect PROJECT_ID
.\Trial.cmd cancel PROJECT_ID
.\Trial.cmd resume PROJECT_ID
~~~

## 从干净会话核对交付

在 Windows PowerShell 中从仓库根目录运行以下命令，替换网页显示的任务 ID。inspect 仅读取本机登记的交付，不启动模型或工作进程。

~~~powershell
$id = '网页上的任务ID'
$job = .\engineer\studio\atelier\Trial.cmd inspect $id | ConvertFrom-Json
if ($LASTEXITCODE -ne 0 -or $job.id -ne $id) { throw '任务不匹配' }
$job | Select-Object id, repo, version, state, legacy, folder, missing
@($job.media) + @($job.evidence) | ForEach-Object {
    if ((Get-FileHash -LiteralPath $_.path -Algorithm SHA256).Hash -ne $_.sha256) { throw $_.path }
    $_.path
}
~~~

- Git 保存启动脚本、服务、制作程序和本说明。工作区上级的 Python、Node、.runtime、node_modules、隔离工作镜像与 .env 需单独准备。模型配置使用 DEPLOY_API_KEY、DEPLOY_MODEL、DEPLOY_BASE_URL，或对应 PRODUCT_ 前缀的三项。Trial.cmd 指定 LK_CONFIG、LK_DATA、LK_FILMS。不要把密钥、账本、原片或本地路径清单提交到 Git。
- 仅本机存在的 registry.db 按任务 ID 定位项目。media 列出可访问影片、operation.mp4 原片和可用混音。evidence 列出对应审片记录与录屏证据。workerReceipt 是新进程写入的入口回执，旧版可能为空。entry 列出当前入口文件，与历史生成时的代码版本可能不同。
- legacy 为真表示旧目录。state 为 review 表示内部审片。逐条检查 disclosure 和 missing，缺项不能用同仓旧片补齐。清单哈希用于确认本次读取的文件内容，不能替代人工审片或证明历史文件最初来源。

## 自主导演与回退

新任务默认使用 director。若需旧创意策略，在启动 Trial.cmd 前设置 PowerShell 环境变量 `$env:LK_DIRECTION="legacy"`，新建任务。恢复既有任务仍读取创建时的策略。两种策略共享底层引擎，禁止借切换策略覆盖旧项目。正式任务首先检查本机工作镜像。没有旧版清单或引擎已变化时，使用当时的提交及输入副本恢复，另开修订使用新引擎。原 33/77 回退点为 launchkit-33-of-77（a26de9d）。不要对历史付费任务直接重跑。

## 制作过程

- writers.py 以持久化任务、产物摘要和输入版本驱动调度。七个角色共用配置的 DeepSeek。研究和可运行性勘察可并行，导演选定故事后，动效提出镜头需要，声音准备方向。需要具体建议时可直接委派异步子任务。任务依赖及专业决策仍有边界，不能把建议当成实拍。
- explorer.py 负责在隔离环境中运行仓库应用、示例或原始组件。location_unit.py 尝试真实前端搭配模拟状态服务。失败后可以输出明确标注的概念示意。浏览器操作以 CDP 时间戳和事件保存。30 fps 是输出时基，不能推断原始采集每秒产生了 30 张独立画面。
- sequence.py 只允许可用事件进入剪辑。剔除跳转、等待、重载，检测同手势与相同前后画面的重复。导演安排场景和时间，剪辑器检查总长 15–120 秒，单次动作不允许反复使用，缺少内容会退回。复杂产品不保证自动获得足够素材。
- choreography.py 和 motionkit.js 使用独立 JavaScript 场景程序、动态焦点、摄像机、图层和统一坐标。typeset.js 在实拍段保留文字安全区域，图形段独立绘制。composition.py 检测不相邻的输入和结果变化区域。渲染只在隔离工作环境运行。
- score.py 按场景编配两版音乐和独立拟音，依据事件和分段信号选择。可以将有明确授权的本地 WAV 与同名 JSON 放在 engineer/runs/atelier/music，或设置 LK_MUSIC。JSON 含 source、license、commercial=true、sha256、scope="commercial-video-sync"、confirmed=true、evidence（同目录非空授权文件名，支持 PDF/TXT/MD）、evidenceHash（授权文件 SHA-256），可选 bpm。请在权利人或素材负责人确认商用视频同步范围后填写，缺依据时曲库跳过该条。只在本地保留授权文件。需由素材提供者核对授权范围，程序只能检查声明与摘要。未提供外部曲库时使用本地采样与合成，不提取参考片音乐。选择时使用音频信号特征，不能代替听感验收。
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

## 本地验证与费用控制

新建任务时可设置环境变量 LK_CALL_LIMIT（默认 160）与 LK_TOKEN_LIMIT（默认 0，即不另设 Token 限额）。首次创建时写入项目 ledger.db 的 cost_policy，重启不能重置。已用加在途预留达到限制时暂停下一次请求。HTTP 402 需用户恢复。计费结果未知时不自动重发相同请求。费用表不存请求正文，但上下文片段、实拍和其他运行数据可能包含敏感资料，只应留在本机。

使用与 Trial.cmd 相同的 Python 路径，从本目录运行以下离线检查。PROJECT 是带 ledger.db 的实际仓库运行目录。ARCHIVE 指包含历史拍摄单的目录。NEW 必须为独立空输出位置，不能用历史目录。回放需要本机隔离环境。

~~~powershell
$env:LK_OFFLINE="1"
python -S -m unittest test_atelier test_production test_revision
python -S offline_checks.py measure PROJECT
python -S offline_checks.py baseline ARCHIVE
python -S offline_checks.py replay ARCHIVE --out NEW
~~~

diagnostic.py owner/repo 只在已保留分镜、实拍、对象、各场程序和混音的隔离运行目录中执行。将 LK_FILMS 指向该副本的父目录，保持 LK_OFFLINE=1。它重新写入副本的合成版本与诊断清单，可能使旧审片记录失效，禁止指向正在制作或已签收的原件。它不写 spot.mp4 或发布批准。关闭该 PowerShell 窗口后再从正常入口运行正式任务。

## 本地等响盲听

在制作运行环境中执行 `python -S listening_review.py 新目录 对照目录1 对照目录2`。每个输入目录需有 listen.json 和两份已授权的本地 listen.mp4，子目录名与清单键名一致。工具复核文件摘要、同画面视频流、响度与峰值。供审阅者使用的文件仅在新目录内，映射表在该目录外，勿一并交给听评者。用本地浏览器打开 index.html，分别记录独听和合看反馈。刷新前先下载匿名记录，刷新会重新随机排序。反馈不会自动上传或签收。
