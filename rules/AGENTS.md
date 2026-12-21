# Gemini Web Image & Task Mode (CDP 9223)

## Image Generation (Always On While Plugin Enabled)
- Whenever the user asks to generate or edit an image, default to using the `gemini-web-image` skill and run `~/.gemini/config/plugins/gemini-web-image/scripts/gemini_web_image.py` via CDP port `9223` (`python "<plugin_dir>/scripts/gemini_web_image.py" --prompt "<prompt>" --out "<output_path>"`, with `--ref "<img_path>"` for reference images) instead of the built-in `image-generator` subagent, unless the user explicitly asks for another backend.
- If port `9223` is not open, the script automatically launches an isolated Chrome/Edge profile (`GeminiWebCDP`) pointing to `https://gemini.google.com/app`. If the user has not signed in yet, ask them to sign in once in the opened browser window and retry.

## Task Mode Delegation (Controlled by Switch)
- Check the persistent switch via `python "<plugin_dir>/scripts/gemini_web_task.py" --toggle status` (reads `%LOCALAPPDATA%\GeminiWebCDP\task_delegation.json` on Windows or `~/.cache/GeminiWebCDP/task_delegation.json` on macOS/Linux).
- When the user says "开启/打开网页版 Gemini 任务模式" or "关闭网页版 Gemini 任务模式", run `python "<plugin_dir>/scripts/gemini_web_task.py" --toggle on` or `--toggle off` and confirm the new state.
- **When Task Delegation is ON**:
  - For **cloud research, web analysis, long-form writing, planning, brainstorming, or document summarization** tasks (tasks that do NOT require modifying local files, running local shell commands, or Git operations), default to delegating them to Gemini Web Task Mode via `python "<plugin_dir>/scripts/gemini_web_task.py" --prompt "<task>"` and present/synthesize the returned result for the user.
  - Keep **local file edits, coding, terminal commands, plugin management, and Git operations** on Antigravity locally (optionally delegating upstream research or image assets to Gemini Web first).
- **When Task Delegation is OFF**:
  - Only call `gemini_web_task.py` when the user explicitly asks to send a task to Gemini Web Task Mode.
