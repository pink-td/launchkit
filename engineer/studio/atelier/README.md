# LaunchKit 本地试映分支

当前网页和命令行已切换到 [多场景制作引擎](PRODUCTION.md)。以下首版实验记录仅供回归对照。使用本地试映稿请打开 `engineer/runs/atelier/screening.html`。

入口为本目录的 `Trial.cmd`，保留旧入口以便比较。依赖沿用 LAUNCHKIT-Studio 下的 .runtime、node_modules、.env 和隔离工作镜像。不要在源仓目录内保存密钥。仅限本地开发机使用。

## 使用

在本目录打开 Windows PowerShell。启动后浏览器访问 http://127.0.0.1:8791/ ，可直接选择两个已登记的样片。网页与命令行共享项目注册表。独立试映页在 `engineer/runs/atelier/review/index.html`，无须服务。

~~~powershell
.\Trial.cmd
.\Trial.cmd list
.\Trial.cmd run https://github.com/owner/repo
.\Trial.cmd status PROJECT_ID
.\Trial.cmd cancel PROJECT_ID
.\Trial.cmd resume PROJECT_ID
~~~

取消会在当前任务结束后阻止新工作领取。强杀进程可能留下需要重新核验的中间文件。恢复从已接受版本继续，不能保证在模型响应和写入之间被强制中断时不重复计费。人工反馈先进入缺陷记录，不能视为自动审美验收。不要将本地 API 暴露给公网。

## 代码地图

- service.py、client.jsx、workflow.py 分别管理项目、交互和依赖满足后的并发调度。旧成片发布器不参与新路径。
- hub.py、collective.py 管理协商、意图、依赖、租约、返工、审核、预算和版本。模型调用复用上级 team.py 和 engineer/brain.py。七个角色均使用同一份 DeepSeek 配置。
- build.py、discover.py、server.py、remedy.py 负责固定源、跨仓前端、受限依赖代理和有状态模拟。生成的 service.py 仅送入临时虚拟机执行。核心验证优先真实管理端和本地状态服务。explorer.py 处理次级入口，证据不足时只交诊断。
- record.py、reel.py、proof.py、retake.py 负责浏览器动作、独立 CDP 录制、同一记录核对和重拍。first、repeat 为排练，master、safety 才是正式核验目录。先后两次排练已通过严格检查时复用它们，不再多算两个环境。核验读取 proof.json，排练时字符串检查仅是启发式提示。
- editfilm.py、finish.py、cut.py、revision.py 分别承载素材时间映射与自由试剪、导演定时与创意预演、文案和镜头核查、按实拍表头修订的发布候选。projector.py 在本地读取原始 JPEG 与时间戳，按需发给无外网隔离渲染器。stage.js、lens.js、optics.js、lettering.js 提供绘图、取景和可复用的排版。候选可以存在相似结构，尤其是目前以表格编辑为核心的镜头。
- audio_design.py 由模型编写乐句、配器和节拍，本地合成和混音。instruments.py 复用原 IOE 项目的乐器代码，samples/sources.json 登记 CC0 样本来源。A/B 试听为两种编曲，并未替观众作盲听决定。
- partial.py、audit.py、deliver.py 负责局部重剪、解码检查和本地归档。归档仅放演示数据，不分发仓库、凭据或录制控制脚本。
- freeze.py、drag_check.py、qualification.py、reference.py、blind.py、test_atelier.py 用于回归试验。独立指定任务、同素材实验与无提示成片分开。实验清单和脚本不会充当线上项目匹配规则。

## 验收边界

目前是有真机证据的本地研发版本。严格业务闭环重点支持有可识别原生表格与编辑操作的 Web 应用。原组件、完整原服务、无界面库的路线尚未获得同等发布验证。示意素材不得计入真实操作。未经独立观众盲看和真实维护者评价，禁止把媒体核验通过解释为达到商业成片标准。更改锁定片长、原始输入或剧本后请另建工程，不复用旧缓存冒充新结果。
