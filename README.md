# Gemini Web Image & Task (CDP 9223) — Antigravity 插件

简体中文 | [English](README.en.md)

一个适用于 **Google Antigravity** 的插件：通过独立 Chrome / Edge 调试端口（CDP `9223`），直接调用你自己已登录的 **网页版 Gemini（`gemini.google.com`）** 账号——支持 **文生图 / 参考图改图**，并内置 **网页版「任务模式」委派开关**，可以把云端调研、写长文、方案策划等任务默认派给网页版 Gemini 干活，无需额外 API Key，也不影响你平时使用的浏览器。

## 核心特性

- **独立浏览器隔离**：使用单独的数据目录（`GeminiWebCDP`）启动 Chrome / Edge，与日常浏览器完全隔离，不抢焦点、不关日常窗口，且持久化保留 Google 登录态。
- **文生图 & 参考图改图**：支持纯文本提示词生图（`--prompt`）以及单张/多张参考图上传改图（`--ref`）；自动切回「对话」模式避免串模式。
- **无损原图提取**：自动提取生成的高清原图，并在 Gemini 网页版回收 `blob:` 地址时无缝切换 `<canvas>` 无损导出，稳定拿回完整图片。
- **网页版「任务模式」派活 + 持久化开关**：
  - 支持自动切换到网页版 Gemini 的 **`任务`** 模式（`描述任务`），下发调研/写作/策划/分析等云端长任务并自动抓回结果。
  - 提供独立开关（默认关闭，随时可开/关）：开启后，Antigravity 会按分工自动把**云端调研、写方案、总结整理**交给网页版 Gemini 任务模式去跑，同时保留**本地代码修改、文件操作、终端命令、Git 推送**在 Antigravity 本地执行。
- **自动拉起 & 代理友好**：若 `9223` 端口未启动，脚本会自动拉起专用浏览器窗口；自动检测本机 `127.0.0.1:7897` 代理（也可通过 `GEMINI_CDP_PROXY` 自定义），并自动绕过本地 `127.0.0.1;localhost`。
- **标准 Antigravity 插件**：内置 `plugin.json`、`skills/` 与 `rules/AGENTS.md`，装好后在 Antigravity 插件页即可一键启用或关闭。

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
   - **Windows**：双击运行 `scripts/launch-gemini-web-cdp.bat`，在弹出的独立 Chrome 窗口里登录你的 Google（Gemini）账号即可。
   - **macOS / Linux**：运行一次 `python scripts/gemini_web_image.py --prompt "test" --out test.png`，在自动打开的浏览器窗口中登录一次账号即可。

4. **开始使用**：
   - **生图 / 改图**：直接在 Antigravity 对话框里说「帮我画一张……」或附带参考图让它改图，默认自动走 `9223` 端口网页版 Gemini 出图。
   - **开启/关闭「任务模式」默认派活**：直接对 Antigravity 说「开启网页版 Gemini 任务模式」/「关闭网页版 Gemini 任务模式」，或双击 `scripts/toggle-task-delegation.bat`。

## 命令行直接调用

### 1. 生图 / 改图

```bash
# 文生图
python scripts/gemini_web_image.py --prompt "可爱的蓝紫色星光小猫贴纸，纯白背景" --out cat.png

# 带参考图改图（可传多个 --ref）
python scripts/gemini_web_image.py --prompt "改成吉卜力水彩插画风格" --ref ref.png --out edited.png

# 复用当前聊天窗口（不新建对话）
python scripts/gemini_web_image.py --prompt "把背景换成星空" --keep-chat --out edited2.png
```

### 2. 任务模式派活 & 开关控制

```bash
# 查看 / 开启 / 关闭 / 翻转「任务模式默认派活」开关
python scripts/gemini_web_task.py --toggle status
python scripts/gemini_web_task.py --toggle on
python scripts/gemini_web_task.py --toggle off
python scripts/gemini_web_task.py --toggle flip

# 直接派一个任务给网页版 Gemini 任务模式并保存结果
python scripts/gemini_web_task.py --prompt "调研并对比 2026 年主流轻量级 Python Web 框架，输出 Markdown 报告" --out report.md
```

## 常用环境变量（可选）

| 变量名 | 说明 | 默认值 |
| :--- | :--- | :--- |
| `GEMINI_CDP_PORT` | 自定义 CDP 调试端口 | `9223` |
| `GEMINI_CDP_BROWSER` | 指定 Chrome / Edge 可执行文件路径 | 自动探测 |
| `GEMINI_CDP_PROFILE` | 指定独立浏览器配置目录（同时存放开关状态） | Windows: `%LOCALAPPDATA%\GeminiWebCDP`<br>macOS/Linux: `~/.cache/GeminiWebCDP` |
| `GEMINI_CDP_PROXY` | 指定代理地址（如 `http://127.0.0.1:7890`） | 自动检测 `127.0.0.1:7897` |

## 常见问题

- **提示 `Gemini editor not found (possibly not logged in)`**：说明独立浏览器窗口里还没登录 Google 账号，打开该窗口登录一次后再重试即可。
- **需要同时用其他 CDP 工具（如豆包 9222）**：本插件默认占用 `9223`，与常见 `9222` 端口互不冲突。

## 开源协议

MIT
