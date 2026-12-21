# Gemini Web Studio (Image · Video · Task · FastVideo) — Antigravity 全能插件（CDP 9223）

简体中文 | [English](README.en.md)

一个适用于 **Google Antigravity** 的四合一插件：复用同一个独立 Chrome / Edge 调试端口（CDP `9223`）与统一持久化开关目录，完成：
1. **网页版 Gemini 文生图 / 参考图改图**（`gemini.google.com`）
2. **Google Flow 视频生成**（`flow.google.com`，支持文生视频、首尾帧生视频、多图 Ingredients 参考）
3. **网页版 Gemini「任务模式」委派 + 持久化开关**（将云端调研、写长文、方案策划等任务默认派给网页版 Gemini 干活）
4. **音频优先极速看视频（Fast Video）+ 持久化开关**（直连提取 B 站/本地视频 `.m4a` 音频与元数据，几秒读完完整带时间戳逐字稿，并支持按需抽单帧图表）

无需额外 API Key，也不影响你平时使用的浏览器。

## 核心特性

- **独立浏览器隔离（三合一共享登录态）**：使用单独的数据目录（`GeminiWebCDP`）启动 Chrome / Edge，一次登录 Google 账号即可同时驱动 **Gemini 生图 / 任务模式** 与 **Google Flow 视频生成**，不干扰日常浏览器。
- **Gemini 网页版文生图 & 参考图改图**：支持纯文本提示词（`--prompt`）与多参考图上传（`--ref`）；自动切回「对话」模式避免串模式，并内置 `<canvas>` 无损提图回退（解决 Gemini 回收 `blob:` 地址问题）。
- **Google Flow 视频生成**：支持文生视频、首尾帧（`--start-frame` / `--end-frame`）、多图参考（`--mode ingredients --ref`）、横竖屏（`--aspect 16:9|9:16`）、分辨率（`--res 360p|720p`）、模型选择（`--model`），默认 `--count 1` 帮你省点数，并自动下载 MP4。
- **网页版「任务模式」派活 + 持久化开关**：
  - 自动切换到网页版 Gemini 的 **`任务`** 模式（`描述任务`），下发调研/写作/策划/分析等云端长任务并抓回结果。
  - 提供独立开关（随时可开/关）：开启后，Antigravity 会自动把**云端调研、写方案、总结整理**派给网页版 Gemini 任务模式，同时保留**本地代码修改、文件操作、终端命令、Git 推送**在本地执行。
- **自动拉起 & 代理友好**：若 `9223` 端口未启动自动拉起专用浏览器；自动检测本机 `127.0.0.1:7897` 代理（或 `GEMINI_CDP_PROXY`），自动绕过本地 `127.0.0.1;localhost`。

## 安装步骤

1. **克隆插件到 Antigravity 插件目录**：
   - **Windows (PowerShell)**：
     ```powershell
     git clone https://github.com/DevilZmy/antigravity-gemini-web-image.git "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image"
     ```
   - **macOS / Linux**：
     ```bash
     git clone https://github.com/DevilZmy/antigravity-gemini-web-image.git ~/.gemini/config/plugins/gemini-web-image
     ```

2. **安装 Python 依赖**（需要 Python 3.9+）：
   ```bash
   pip install websockets
   ```

3. **首次启动并登录一次 Google 账号**：
   - **Windows**：双击 `scripts/launch-gemini-web-cdp.bat`（或 `scripts/launch-google-flow-cdp.bat`），在弹出的独立 Chrome 窗口里登录一次 Google 账号即可。
   - **macOS / Linux**：运行一次任意脚本，在自动打开的浏览器窗口中登录一次账号即可。

4. **开始使用**：
   - **生图 / 改图**：直接在 Antigravity 对话框说「帮我画一张……」或附带参考图让它改图。
   - **生成视频**：直接说「用 Google Flow 把这张图做成视频……」或提供文生视频 / 首尾帧需求。
   - **开启/关闭「任务模式」默认派活**：直接说「开启网页版 Gemini 任务模式」/「关闭网页版 Gemini 任务模式」，或双击 `scripts/toggle-task-delegation.bat`。

## 命令行直接调用

### 1. Gemini 网页版生图 / 改图

```bash
# 文生图
python scripts/gemini_web_image.py --prompt "可爱的蓝紫色星光小猫贴纸，纯白背景" --out cat.png

# 带参考图改图（可传多个 --ref）
python scripts/gemini_web_image.py --prompt "改成吉卜力水彩插画风格" --ref ref.png --out edited.png
```

### 2. Google Flow 视频生成

```bash
# 文生视频
python scripts/google_flow_video.py --prompt "2D 日系动漫风，紫发猫娘在阳光客厅挥手微笑，镜头缓慢推进，无字幕" --out shot01.mp4

# 首尾帧生视频（--end-frame 可选）
python scripts/google_flow_video.py --start-frame start.png --end-frame end.png --prompt "角色自然眨眼并轻轻转头微笑" --out shot02.mp4

# 多图参考（Ingredients）
python scripts/google_flow_video.py --mode ingredients --ref char.png --ref room.png --prompt "角色坐在客厅沙发上大笑，温暖午后阳光" --aspect 16:9 --res 720p --count 1 --out shot03.mp4
```

### 3. Gemini 任务模式派活 & 开关控制

```bash
# 查看 / 开启 / 关闭 / 翻转「任务模式默认派活」开关
python scripts/gemini_web_task.py --toggle status
python scripts/gemini_web_task.py --toggle on
python scripts/gemini_web_task.py --toggle off
python scripts/gemini_web_task.py --toggle flip

# 直接派一个任务给网页版 Gemini 任务模式并保存结果
python scripts/gemini_web_task.py --prompt "调研并对比 2026 年主流轻量级 Python Web 框架，输出 Markdown 报告" --out report.md
```

### 4. 音频优先极速看视频（Fast Video）& 开关控制

```bash
# 查看 / 开启 / 关闭 / 翻转「快速听片」开关
python scripts/fast_video_audio.py --toggle status
python scripts/fast_video_audio.py --toggle on
python scripts/fast_video_audio.py --toggle off

# 直连提取 B 站视频元数据 + 轻量 M4A 音频（自动绕开系统代理）
python scripts/fast_video_audio.py --url "https://www.bilibili.com/video/BV1yVUpzkE58" --out-dir ./tmp

# 本地视频 0.1 秒无损抽 M4A 音频，或按需抽单帧图表
python scripts/fast_video_audio.py --file demo.mp4 --out-dir ./tmp
python scripts/fast_video_audio.py --file demo.mp4 --frame 03:45 --out frame_0345.jpg
```

## 常用环境变量（可选）

| 变量名 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `GEMINI_CDP_PORT` | 自定义 CDP 调试端口 | `9223` |
| `GEMINI_CDP_BROWSER` | 指定 Chrome / Edge 可执行文件路径 | 自动探测 |
| `GEMINI_CDP_PROFILE` | 指定独立浏览器配置目录（同时存放开关状态） | Windows: `%LOCALAPPDATA%\GeminiWebCDP`<br>macOS/Linux: `~/.cache/GeminiWebCDP` |
| `GEMINI_CDP_PROXY` | 指定代理地址（如 `http://127.0.0.1:7890`） | 自动检测 `127.0.0.1:7897` |

## 开源协议

MIT
