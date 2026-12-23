# LaunchKit Studio · 源码审阅版

这是 LaunchKit Studio 的本机审阅分支。它尝试把一个可复现的公开 GitHub 快照变成有原生操作证据的产品影片，**不是可直接部署的商业发行包**。

## 当前能做什么

- 在工作台输入公开 GitHub 链接。系统固定提交并收集项目资料，对可支持的浏览器入口做隔离预览。
- 在本机 Edge 中记录实际界面动作，通过对照和重放核对原生页面结果；不能证明结果时保留失败原因，不用截图动画代替产品功能。
- 对通过取证的素材进行本机剪辑和编码，再抽查最终 H.264/AAC 片段里的原生画面。技术通过只产生候选片，不代表视觉、商业使用或素材授权通过。

## 启动前提

实际验证环境是 Windows，Python 3.14.2、Node.js 24.20.0、Microsoft Edge。请在工作副本内使用已核验的本机运行环境：

- Python 依赖放在根目录的 `.runtime/`。版本记录见 `requirements-local.txt`；可用同版本 Python 通过 `python -m pip install --target .runtime -r requirements-local.txt` 准备该目录。
- 需要受信的本机 Node 工具与依赖、FFmpeg/ffprobe 和 Edge。启动脚本会使用 `.runtime/imageio_ffmpeg/binaries/` 的 FFmpeg、`node_modules/@remotion/compositor-win32-x64-msvc/ffprobe.exe`，不能用来历不明的替代文件。
- 根路径 `/` 的审阅页使用提交里的 `frontend/review.html` 和 `frontend/reel-ui.js`。完整工作台另需已经准备的前端产物、审核过的本地媒体资源和相应的固定运行时；适用时需要本机指定版本的工具才能稳定复现。公开仓库不随附这些依赖、媒体素材或缓存，也不是全新克隆后一条命令就能生成影片的安装包。
- 保存空间必须满足脚本的本机保护线。录制、诊断、成片和临时数据都在副本中的 `workbench/`，不纳入版本控制。

## 在已准备好的本机副本启动

在副本根目录的 PowerShell 执行：

```powershell
.\Motion.cmd --paths
.\Motion.cmd --server
```

打开 [本机审阅页](http://127.0.0.1:44328/)。可另开一个 PowerShell，用下列命令确认：

```powershell
Invoke-RestMethod http://127.0.0.1:44328/api/status |
  Select-Object version, offlineReview
```

停机：`.\Motion.cmd --stop`。如有任务正在执行，正常停机入口会先拒绝，不要强杀别的进程。

### 配置示例

本分支的审阅模式不需要模型 API Key，也不会读取已有的模型 Key。不要从正式环境复制密钥。若在本机保留 `dot-review.env`，安全的示例可以只有注释，不含任何值：

```dotenv
# Local review only. No model API key is required.
```

`.env`、`dot-review.env`、运行缓存、诊断和媒体输出均应留在本机，已列入忽略规则。

## 支持边界和验证口径

- 支持有限的静态或可受控转译的浏览器项目。会获取必要的公开、固定依赖，预览阶段不直接连公网，也不在主机执行陌生项目的安装、构建脚本或服务。
- 尚不能普遍处理任意应用、私有服务、授权流程或完整后端仓库。页面正常打开，也不等于核心操作已被证明。
- 已见仓的复跑和同素材复剪是回归结果；独立首次输入是另一类。两者都不等同于用户验收或样片相似度达标。
