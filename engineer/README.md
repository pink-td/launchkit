# LaunchKit 部署工程师

只给出公开 GitHub 项目地址，让 DeepSeek 在一次性 Linux 虚拟机里尝试部署、操作并提交可复核记录。这个目录可以独立使用，不启动制片流水线。每次新实验需要联网并产生模型费用，浏览记录和重演无需模型。

## 本机使用

在本目录打开 PowerShell。已有的 LaunchKit 桌面安装会从外层目录读取 .runtime 和 .env。第一次先启动 Docker Desktop 的 Linux 引擎，并确认 WSL2 可用 /dev/kvm。

```powershell
.\Engineer.cmd --doctor
.\Engineer.cmd
```

在浏览器打开 [部署实验室](http://127.0.0.1:4339/)。双击启动脚本同样可以启动服务。窗口应保持打开。关闭窗口前，先在页面关闭虚拟机。端口已占用时直接访问正在运行的服务。仅看记录可离线打开 runs/index.html。

选择项目，点击帧号查看原始画面。展开执行轨迹可看截断后的命令和返回值，完整的工具记录在 runs/tests 下。通过的普通任务可以进入真实环境。首次需要重新启动 VM，重新执行部署命令，可能需要几分钟。点“重演下一步”按当时的顺序执行实际浏览器动作。临时链接、随机 ID 或页面布局改变时，重演可能失效。也可直接点画面，通过下方输入框发送文字，使用回车、拖拽或滚动。每次操作后返回一帧，异步加载时可点“查看当前状态”。手动接管后结束重演。一小时无操作会回收 VM，期间的改动随 VM 丢弃。只输入测试数据。

另开终端，替换下面的组织和仓库名，即可做新测试。完成后刷新验收页的“我的测试”。单次运行上限为 36 轮和约 600 秒，在模型轮次间检查。下载源码、最后一轮工具、复核等时间另计。为避免同时写同一归档，请串行执行本机自测。

```powershell
.\Engineer.cmd https://github.com/owner/project
```

单次测试会解析默认分支最新提交。网络或 GitHub API 配额问题可在获取阶段中止。公开仓库的文档、代码片段、命令输出和虚拟机页面摘要可能发送到 DeepSeek。不要输入含凭据的链接，不要把本地日志、演示账号或第三方源码推送到仓库。

## 从空环境安装

运行环境为 Python 3.12 以上、Git、Linux x86_64 Docker 引擎、可用的 KVM 设备。Windows 上须支持嵌套虚拟化。此版本在 Windows + WSL2 上运行。重建镜像会联网获取 Debian 包及上游镜像，版本可能变化。已有本机镜像无需重建。

```powershell
python -m pip install -r requirements.txt
docker pull node:22-bookworm-slim
docker tag node:22-bookworm-slim lk-verified/library/node:22-bookworm-slim
docker build -t launchkit/worker:kvm1 vm
```

在本目录或父目录的 .env 中配置 DEPLOY_API_KEY、DEPLOY_MODEL、DEPLOY_BASE_URL。也可读取现有 PRODUCT_API_KEY、PRODUCT_MODEL、PRODUCT_BASE_URL。配置只接受 DeepSeek 官方 HTTPS 接口，当前使用 deepseek-flash。可用环境变量 LK_CONFIG 指定配置文件，LK_DATA 指定数据目录，默认是本目录的 runs。直接运行 trial.py 等底层脚本时请显式指定 LK_CONFIG。

## 组件及边界

- source.py 与 partial.py 固定提交、检查归档，完整归档失败时按对象大小过滤，并保留缺失清单。Git 获取仅使用裸库。解压与仓库脚本执行均在来宾中进行。
- machine.py 与 vm/ 使用无网络、只读文件系统、禁用额外能力的 Docker 包装 QEMU/KVM。每个任务独立启动，临时写层受限制。来宾 shell 权限很高，但不挂载宿主目录、密钥或 Docker socket。
- packages.py 代理受限 npm 和 PyPI 读取。artifacts.py 可补取指定源文件、项目 GitHub Release 和文档引用的公开 OCI 镜像。发行物可能与固定源码提交版本不同，OCI 入口与卷等由模型处理，解包不等于完成容器编排。网络代理、资源消耗和不可信数据解析仍存在风险。仅用于单机验证，不能直接作为多租户生产服务开放。
- brain.py 通过原生工具调用探索源码、修复、安装、启动并使用真实 Chromium。各仓库共享系统指令，工程师首次用户消息只有仓库链接，未提供卖点或操作脚本。验收使用单独上下文的同一模型，只能看到文本控件、命令和画面差异值，没有独立视觉识别。
- trial.py 保存操作轨迹、调用元数据、原始 JPEG 与哈希。只能打开页面、登录、填表、存在像素变化均不足以通过。要求可见页面、交互后有不同帧、工程师主动成功结束、复核同意。教程或内建示例另列。判断可能有误，需看原始画面核对。
- report.py、dashboard.html 和 live.py 提供本机报告和可操作的虚拟机。重演只在来宾内执行记录的命令。动态服务只监听 127.0.0.1，不应对外转发。报告含演示内容，不应部署到公共站点。

## 验证及复查

```powershell
python -m unittest discover -s tests -v
python tests/verify_campaign.py
.\Engineer.cmd --report
```

用桌面内置依赖时，先在当前终端设置 `$env:PYTHONPATH=(Resolve-Path ..\..\.runtime).Path`。verify_campaign.py 需要完整的本机实验数据，检查测试名单、运行器版本、空提示词、归档和逐帧差异。新版运行器的指纹可能与历史记录不同。哈希能够检查文件是否变化，不代表内容真实性得到第三方认证。

首轮来自 probe.tsv，首次冷启动失败的记录保留，first-cold 仅补跑受影响项。第二轮在首轮的两个已通过入口上注入五种故障，faults-2 是正式重试，不能算作五个新仓库。第三轮 cohort.tsv 沿用原 100 个地址，campaign.py 在启动时冻结代码和镜像标识，按归档大小调度，四路并发，每个仓库一次、16 轮、约 185 秒，轮次之间检查。未取得源码的项目也尝试获取发行版并保留在分母里。此时间预算短于个人测试。预跑、基础设施故障和后续自测不计入第三轮。不要用后续测试覆盖原记录。

## 断点续跑

仅在上次批次已停止、DeepSeek 账户可用、Docker 引擎运行时执行 ` .\Engineer.cmd --resume `。不得同时启动两个批次。此命令只处理无记录、未结束或 HTTP 402 中断的项目，会重新部署这些项目并重新计费。原始中断记录移入同一目录下的 runs/tests/interrupted/时间戳。已结束的部署失败、超时、验收未通过和运行器异常保留原结论。先用一个待测项目恢复，收到 HTTP 402 时立即停止派发新任务，其他活动任务在下一次请求前暂停，保留现场日志。名单展示全部 100 项，未启动和待续跑项不进入已结束分母。

若要全量重做，先指向全新的 LK_DATA 目录，依次执行 source.py、partial.py、campaign.py、report.py。全量实验会下载第三方源码、启动 100 台次虚拟机并产生大量模型费用。请按需运行。
