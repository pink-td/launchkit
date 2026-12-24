# LaunchKit Studio

LaunchKit Studio 把公开 GitHub 上的浏览器项目做成展示产品功能的短片。它从固定提交开始，启动实际应用，录下关键操作和结果，再将原生画面剪成可回看的 MP4。

## 功能

- **项目分析**：解析公开 GitHub 链接、固定源码提交，并结合项目文档识别可执行的浏览器入口。
- **操作录制**：在隔离的本机 Edge 中运行可支持的页面，通过对照和独立重放确认操作确实得到了页面结果。
- **影片生成**：把验证过的原生录制剪成 H.264 MP4，再抽查编码后的影片是否保留了可见结果。新影片默认只输出视频轨。
- **任务诊断**：未通过时，标明停在依赖、启动、操作还是结果阶段，并保留已验证的证据。

## 快速开始

### 准备环境

这个仓库提供源码。能直接运行的 Windows 目录还需要本地依赖、前端编译产物和固定渲染资源。把这些放在同一项目副本内，不要覆盖另一套正在运行的安装。

已实测：Windows x64、Python 3.14.2、Microsoft Edge。前端曾用 Node.js 24.22.1 和下列确切依赖，从同一提交重新生成两份一致的产物：

```powershell
npm install --no-save --ignore-scripts --no-audit --no-fund esbuild@0.28.1 react@19.2.4 react-dom@19.2.4 scheduler@0.27.0 lucide-react@0.577.0 @remotion/compositor-win32-x64-msvc@4.0.550
node .\frontend\build.cjs
```

在项目根目录只为 **LaunchKit Studio 本身** 执行以上命令，不在用户提交的 GitHub 仓库里运行。 如果已设置 LK_NODE_ROOT，请确认它指向正在构建的副本，不要指向另一套安装。构建会写入 `frontend/dist/app.js` 和 `frontend/dist/app.css`。安装命令列出与已实测环境对应的版本；全新机器的联网安装还需要本机网络和组件许可。

Python 依赖的确切版本见 `requirements-local.txt`。可使用准备好的权限合规本地 wheel 包，或从可信包源恢复到 `.runtime/`：

```powershell
python -m pip install --only-binary=:all: --target .runtime -r requirements-local.txt
```

### 还原固定本地资源

- **FFmpeg**：`.runtime/` 下 `imageio_ffmpeg/binaries/` 内需有且只有一个已批准的 Windows FFmpeg 可执行文件。
- **FFprobe**：使用与依赖版本相符的 Remotion Windows x64 compositor 软件包。保留软件包所需的相邻文件；入口是 `node_modules/@remotion/compositor-win32-x64-msvc/ffprobe.exe`。
- **影片渲染包**：需要同版本获许可的本地固定资源。两套 React 浏览器资源位于 `tools/vendor_local_react/` 和 `tools/vendor_local_react18/`；影片配方校验会检查它们的来源收据，以及 React 18 的两个固定浏览器文件。此包及本机媒体素材不随 Git 仓库分发。拿不到匹配包时，先补资源，不要找不明文件替代。
- **离线前端分析**：部分仓库需要副本中的受信 Node 工具 `.runtime/studio-tools/node.exe`；运行器会核对精确二进制摘要。这与编译本项目界面的 Node 不同，不必为了编译界面复制系统目录。

### 先做只读预检

```powershell
.\Motion.cmd --doctor
.\Motion.cmd --doctor --json
```

看 `film-recipe-locked-assets` 是否还缺固定资源，另核对 Python、前端、编解码器、Edge 和磁盘空间。预检不安装、不访问网络、不启动工作台，也不读取配置内容。`ready-static` 表示静态资源检查通过，实际出片还取决于目标仓库和可用磁盘。

### 启动工作台

在预检通过且默认端口空闲时：

```powershell
.\Motion.cmd --paths
.\Motion.cmd --server
```

工作台默认只在 [127.0.0.1:44328](http://127.0.0.1:44328) 可访问。同一台电脑已有工作台在运行时，直接打开该地址，不在另一副本重复启动。

```powershell
Invoke-RestMethod http://127.0.0.1:44328/api/status |
  Select-Object version
```

如需停止当前副本运行的服务，先在工作台处理当前任务，再运行 `.\Motion.cmd --stop`。

## 使用流程

1. 粘贴公开 GitHub 仓库链接，也可以用指向完整提交 SHA 的链接锁定版本。
2. 提交后查看依赖、启动、操作和结果状态。通过取证的任务进入影片生成。
3. 在工作台播放候选片，对照原生操作检查结果和镜头。没有影片时，先查看任务列出的失败阶段和首条原因。诊断会保留固定提交和当前证据，方便定位依赖、启动、动作或结果问题。
4. 本地任务摘要位于 `workbench/diagnoses/`，固定任务的取证在 `workbench/holdouts/`，可播放的已归档影片和审片记录在 `workbench/reels/`。不要把这些目录当作交付源码上传。

## 本地配置与数据

这条本机流程不需要模型 API Key。若保留 `dot-review.env`，可以只写注释，不填写密钥：

```dotenv
# Local setup. No model API key is required.
```

`.env`、`dot-review.env`、运行缓存、诊断、录制和影片应留在本机。工作台数据写入 `workbench/`；这些内容已列入 Git 忽略规则。工作台只绑定回环地址，不应作为公网服务开放。

## 支持范围

目前处理公开、可隔离运行的静态网页和一部分可受控转译的前端项目。主流程可获取固定的公开依赖，但不会在主机执行陌生仓库的安装脚本、构建脚本或服务。私有项目、必须登录的功能、依赖完整后端的业务，以及部分复杂前端仍不支持。

工作台可以验证网页里的真实输入和结果，例如同一原生 CSV 表格去重、配色生成，独立显示的词数和字符数，以及部分数字滑块棋盘的一次原生方向键移动。棋盘验证同时检查合法棋格变化、独立重放与可见数字；只聚焦或悬停不记为移动。带明确原生排序按钮的匿名数字示例表格，也可验证整组原始行按列重排：原值不变，次序正确，悬停不生效，两次独立重放得到同一排序。单次操作产生完整结果时，也可以据此剪辑。棋盘和表格会在操作镜头保留完整工作区，并在空间足够时对照同次录制的操作前与操作后画面。成片会逐区核对编码后的原生读数、标签和色值。

对有明确本机 CSV 文件入口的浏览器工具，工作台可先导入匿名示例，再验证同一表格的原行排序。它优先使用仓库文档明确标注且符合匿名规则的公开示例；不符合时，仅在明确的本机 CSV 工作区改用内置匿名样本，并在任务中标注来源。工作台不会使用作者含个人字段的样例，也不会编辑原生表格单元格。

离线打字练习支持简短可见的英文题面。工作台在隔离浏览器中用原生按键完成例题，独立重放时核对实际字形和题面，再用只聚焦不输入的会话作对照。候选片保留应用自己的完成标题、准确率和错误数，并明确标注为自动练习。

Yarn Classic 项目仅支持官方完整性摘要匹配的固定 React 与 ReactDOM 18.3.1、Scheduler 0.23.2 组合。应用使用已准备的本地运行时，不调用 Yarn 下载依赖。

自动录制采集的是应用画面，不采集网页原声。已有候选片保留其归档时的音轨。

工作台将已验证的操作、原生结果和候选影片集中在同一任务中，便于逐项回看和审片。发布影片前，可在此核对用到的素材和授权。
