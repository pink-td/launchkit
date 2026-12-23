# LaunchKit Studio

LaunchKit Studio 把公开 GitHub 上的浏览器项目做成展示产品功能的短片。它从固定提交开始，启动实际应用，录下关键操作和结果，再将原生画面剪成可回看的 MP4。

## 功能

- **项目分析**：解析公开 GitHub 链接、固定源码提交，并结合项目文档识别可执行的浏览器入口。
- **操作录制**：在隔离的本机 Edge 中运行可支持的页面，通过对照和独立重放确认操作确实得到了页面结果。
- **影片生成**：根据验证过的录制素材剪辑、配乐和编码，并抽查最终影片是否保留了可见结果。输出为 H.264/AAC MP4。
- **任务诊断**：未通过时，标明停在依赖、启动、操作还是结果阶段，并保留已验证的证据。

## 快速开始

### 准备环境

已验证环境：Windows、Python 3.14.2、Node.js 24.20.0、Microsoft Edge。开始前请准备：

1. 本地 Python 依赖，版本见 `requirements-local.txt`。可用同版本 Python 执行 `python -m pip install --target .runtime -r requirements-local.txt`，将依赖装到项目的 `.runtime/` 目录。
2. 本机可信 Node 工具和对应的固定依赖、FFmpeg、ffprobe 与 Edge。启动脚本使用 `.runtime/imageio_ffmpeg/binaries/` 的 FFmpeg 和 `node_modules/@remotion/compositor-win32-x64-msvc/ffprobe.exe`。
3. 完整影片流程所需的本地媒体资源、固定编译工具和生成的前端产物。请另外准备这些组件，再运行下面的启动命令。

### 检查本机环境

获取源码后，可以先运行以下命令。它只检查本地文件、固定 Edge 安装位置和磁盘空间，不启动工作台，也不读取配置内容。

```powershell
.\Motion.cmd --doctor
# 需要机器可读结果时：
.\Motion.cmd --doctor --json
```

预检会区分已找到的依赖、需要补齐的资源和没有实启验证的项目。按报告补齐本地运行资源后，再进入下一步。

离线依赖分析可选用副本内的 `.runtime/studio-tools/node.exe`。使用已核准且与项目固定 SHA256 一致的二进制；运行时会验证其位置和哈希。源码不包含这个可执行文件，预检也不会安装它。

### 启动工作台

在已经准备好环境的项目根目录执行：

```powershell
.\Motion.cmd --paths
.\Motion.cmd --server
```

打开 [http://127.0.0.1:44328](http://127.0.0.1:44328)。要在另一个 PowerShell 检查服务：

```powershell
Invoke-RestMethod http://127.0.0.1:44328/api/status |
  Select-Object version
```

停止服务用 `.\Motion.cmd --stop`。如有任务进行，先在工作台处理当前任务。

## 使用流程

1. 粘贴公开 GitHub 仓库链接，也可以用指向完整提交 SHA 的链接锁定版本。
2. 提交后查看依赖、启动、操作和结果状态。通过取证的任务进入影片生成。
3. 在工作台播放候选片，对照原生操作检查结果和镜头。未生成影片时，查看任务列出的具体阻塞。

## 本地配置与数据

这条本机流程不需要模型 API Key。若保留 `dot-review.env`，可以只写注释，不填写密钥：

```dotenv
# Local setup. No model API key is required.
```

`.env`、`dot-review.env`、运行缓存、诊断、录制和影片应留在本机。工作台数据写入 `workbench/`；这些内容已列入 Git 忽略规则。工作台只绑定回环地址，不应作为公网服务开放。

## 支持范围

目前处理公开、可隔离运行的静态网页和一部分可受控转译的前端项目。主流程可获取固定的公开依赖，但不会在主机执行陌生仓库的安装脚本、构建脚本或服务。私有项目、必须登录的功能、依赖完整后端的业务，以及部分复杂前端仍不支持。

工作台可以验证网页里的真实输入和结果，例如同一原生 CSV 表格去重、配色生成，以及独立显示的词数和字符数。单次操作产生完整结果时，也可以据此剪辑。成片会逐区核对编码后的画面，保留原应用的读数、标签和色值。

Yarn Classic 项目仅支持官方完整性摘要匹配的固定 React 与 ReactDOM 18.3.1、Scheduler 0.23.2 组合。应用使用已准备的本地运行时，不调用 Yarn 下载依赖。

影片的配乐和动作音效由工作台制作；当前只录制网页画面，网页原声不进入影片。

工作台将已验证的操作、原生结果和候选影片集中在同一任务中，便于逐项回看和审片。发布影片前，可在此核对用到的素材和授权。
