# LaunchKit 全片实验

本机安装位置为 LAUNCHKIT-Studio/main/engineer/studio，使用外层 .runtime、.env 和现有 Docker/KVM 运行器。需要 numpy、imageio-ffmpeg 和 engineer 的 Python 依赖。宿主运行调度与媒体编码，模型生成的产品代码仅交给独立无外网虚拟机渲染。不要直接打开模型生成的 HTML 文件。

在此目录的 PowerShell 运行 `.\Films.cmd https://github.com/owner/project --run experiment1`。每次新版本换一个批次名。使用已配置的 DeepSeek 产生费用，分析内容可能包括公开仓库片段。不支持私有项目。默认 HEAD 使用原始归档缓存，重测新提交前要留意 source.json 的哈希。

`.\Films.cmd batch` 处理 batch.txt 中的十个仓库，默认批次 release1。已有 master.json 就跳过。使用相同批次可复用上游产物，不要启动并发重复批次。用 `.\Films.cmd screen` 校验、生成试映页和连播文件。完整结果保存在 ../runs/films/release1/screening。

## 实验边界

每个项目的用户消息仅为仓库 URL。角色系统指令、风格约束及工具返回由程序提供。研究、营销、场景可行性与导演分镜在产品演示之前完成。场景用源码引导的 Canvas 动画和示例数据复现，不代表实机部署、真实执行时间或经验证的界面还原度。没有为任何目标项目内置镜头或适配代码。产品动作由模型生成，运动曲线、配色、音效点和文案由模型决定。通用合成器负责分段、插值、指针绘制、光效和片尾，程序化合成原创配乐。使用共同的镜头结构，风格多样性仍有限。

第一轮自由 JS 时间轴存在秒数和归一化进度混用。当前版本使用独立的剪辑曲线和产品进度，加入导演复查和文案检查。中间实验可能留下 edit.js、launch.mp4 等旧文件。只看 master.mp4 或 screening 目录。产品和导演阶段可复用缓存，第一批使用过分阶段生成和重试，不能将导出完成率当成一次成功率。

## 排查

events.db 保留角色请求、工具、模型调用和回复。facts.md、constraints.md、plan.json、product.js、cut.json、art.json、master.js、music.json 分别记录理解、构建约束、导演方案、演示、运镜、终审、合成与音频参数。独立验收读取资料、代码和统计指标，不具备直接观看成片的视觉能力。发布检查解码帧数、黑场、低运动时长、音轨与时长。这些指标无法证明内容真实、音画同步感或审美合格。
