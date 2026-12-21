# Gemini Web Image & Task (CDP 9223) — Antigravity Plugin

[简体中文](README.md) | English

An Antigravity plugin that lets your agent generate/edit images and optionally delegate cloud research, writing, and planning tasks to your own logged-in **Gemini Web (`gemini.google.com`)** session via an isolated Chrome/Edge CDP instance on port `9223` — without interfering with your daily browser profile.

## Features

- **Isolated Browser Profile**: Runs Chrome/Edge with its own `--user-data-dir` (`GeminiWebCDP`), keeping your normal browser completely untouched while persisting your Google login session.
- **Text-to-Image & Reference-Image Editing**: Supports both pure text prompts (`--prompt`) and multi-reference image uploads (`--ref`), automatically ensuring Chat mode before sending.
- **Lossless Extraction**: Automatically extracts full-resolution generated images, including seamless `<canvas>` fallback when Gemini Web revokes `blob:` URLs after rendering.
- **Task Mode Delegation + Persistent Toggle**:
  - Automatically switches Gemini Web to **Task Mode (`任务`)**, submits cloud research/writing/planning tasks, waits for completion, and returns the result.
  - Controlled by a persistent on/off switch: when enabled, Antigravity delegates cloud research/writing/analysis to Gemini Web while keeping local code, file, shell, and Git tasks on your machine.
- **Auto-Launch & Proxy Friendly**: Automatically launches the isolated browser if port `9223` is not listening, and detects local proxy `127.0.0.1:7897` (or `GEMINI_CDP_PROXY`).
- **Standard Antigravity Plugin**: Bundled with `plugin.json`, `skills/`, and `rules/AGENTS.md` for one-click enable/disable.

## Installation

1. Clone this repository into your Antigravity plugins directory:
   - **Windows (PowerShell)**:
     ```powershell
     git clone https://github.com/DevilZmy/antigravity-gemini-web-image.git "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image"
     ```
   - **macOS / Linux**:
     ```bash
     git clone https://github.com/DevilZmy/antigravity-gemini-web-image.git ~/.gemini/config/plugins/gemini-web-image
     ```
2. Install Python dependency:
   ```bash
   pip install websockets
   ```
3. Launch the isolated Gemini Web window once and sign in to your Google account:
   - **Windows**: Double-click `scripts/launch-gemini-web-cdp.bat`
   - **macOS / Linux**: Run `python scripts/gemini_web_image.py --prompt "test" --out test.png` (it will open the browser window for you to sign in).

## CLI Usage

```bash
# Text-to-image
python scripts/gemini_web_image.py --prompt "A starry purple cat sticker, white background" --out cat.png

# Reference-image editing
python scripts/gemini_web_image.py --prompt "Watercolor anime style" --ref ref.png --out edited.png

# Manage Task Mode delegation toggle
python scripts/gemini_web_task.py --toggle status
python scripts/gemini_web_task.py --toggle on
python scripts/gemini_web_task.py --toggle off

# Delegate a task directly to Gemini Web Task Mode
python scripts/gemini_web_task.py --prompt "Summarize the top 3 Python web frameworks in 2026" --out report.md
```

### Environment Variables

- `GEMINI_CDP_PORT`: Override CDP port (default `9223`)
- `GEMINI_CDP_BROWSER`: Custom Chrome/Edge executable path
- `GEMINI_CDP_PROFILE`: Custom isolated profile directory (also stores `task_delegation.json`)
- `GEMINI_CDP_PROXY`: Custom proxy URL (auto-detects `http://127.0.0.1:7897` if open)

## License

MIT
