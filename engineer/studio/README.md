# LaunchKit Studio 本地制作

从 main/engineer/studio 打开 PowerShell。使用外层 .runtime、.env 的 DeepSeek 配置、父目录的仓库缓存与 Docker/KVM。需要 Python、numpy、imageio-ffmpeg、Pillow、httpx。Node 可用于语法检查。只提交公开仓库，源码片段会发送至已配置的模型。模型及仓库脚本只应在虚拟机内运行，勿直接打开中间 HTML。

- 单条制作 `./Films.cmd https://github.com/owner/repo --run demo01`
- 默认生成初剪、独立局部返工批次及试映厅。仅初剪用 --draft。重新封装执行 ./Films.cmd screen demo01 demo01_retakes
- 局部返工 ./Films.cmd pickup demo01 extra01，原片和原始代码保留。
- 十条回归 `./Films.cmd batch` 后执行 `./Films.cmd screen batch`
- 五片协作复测 ./Films.cmd screen council retouched。初剪分别生成，局部返工独立运行。点击影片下方的制作记录可查看委派与回复统计、替换镜号和预检告警。
- 早期十片试映厅 `./Films.cmd screen finalcut pickup`。第二个批次仅在同一源码哈希下参与选择，优先无告警，其次有素材绘制记录。同等条件用后者。逐条选择见 audit.json。
- 旧版串行流程兼容入口，复用原始研究重新制作 `./Films.cmd revise --source demo01 --run demo02 owner/repo`。已有原始帧则复用，C 重新尝试采集。
- 离线自检 `./Films.cmd check`。模型生成收费，已完成任务按归档和成片摘要跳过。新任务使用新批次名，同一任务不要并发启动。

## 运行路径

board.py 是默认入口。研究、导演和 Builder 同时启动，角色可委派、提案和返工。每个角色有独立邮箱，同一角色串行处理，不同角色并行。work 表记录父工单、来源、接收人、状态与交付物，work.json 供复核。重启会重排未完成的任务，已完成但未送达的请求补发回复。虚拟机只在本次进程中保留，重启时保留截图与日志，需要重新启动服务。不要同时对同一批次同一仓库开多个进程。

探索、设计、预检阶段分别允许累计 16、24、30 条非回执工单，限制深度、重复请求、相同方向发单和模型调用，回执不占新任务额度。工单数上限只保护运行，不代表完成验收。工作台在导演锁定分镜前支持补拍，动效角色可在图层编写前向 Builder 派单。workshop.py 负责编译与渲染。pickup.py 允许导演依据审片建议指定某些镜头替换，生成独立 JS 函数，保留未选镜头。新版本重渲染全片，原始文件不覆盖。音乐使用初剪的同一时间轴。预检基于渲染统计，并非完整视觉理解。

team.py 提供模型会话。各自可读源码、发起咨询，遇到忙碌角色留下消息。SQLite events.db 保存调用、工具和通信。研究与策划提供使用情境，导演向 Builder 订购证据，build_scene.py 临时开放隔离执行工具。A 原组件或示例，B 前端配模拟接口，D 应用，C 源码示意，U 表示有可用截图但采集路径未分类。模型自述不计实拍。materials.json 记录采集，used.json 仅记录调用 drawImage 的次数，不保证素材未被其他图层遮挡。

导演确定叙事，验收员质疑，再按动作时长排入 timeline.json。动效、图层和配乐分工协商。stage.js 逐帧调度，export.py 在虚拟机里渲染。playback.py 用抽帧、文字坐标、代码和调用记录复核返工。render-trace.json 记录抽样时的绘制参数，不是图像识别。arranger.py 按动作和分镜写入 cue.json，指定各镜能量、十六分节奏、主奏音色、旋律音级和动作拟音。score.py 合成原创配乐及音效。验收仍有告警的片子保留供试映，详见 master.json。旧 campaign_film.py 的制作流程不再作为命令入口。

输出 ../runs/films/批次名/screening/index.html。包含 MP4、连播文件、校验报告与抽帧图。试映厅可离线打开。发布时在镜内裁掉过长的低变化停顿，最短保留 15 秒，按剪后时间重映射音效与编配。audit.json 中 removedRanges 为原始帧半开区间，parts 为分镜配器。30fps，1080p。此入口独立于旧 Web 服务。
