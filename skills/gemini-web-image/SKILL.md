---
name: gemini-web-image
description: Generate or edit images and delegate cloud research/writing/planning tasks through your logged-in Gemini Web (gemini.google.com) session using an isolated Chrome/Edge CDP instance on port 9223. Includes a persistent on/off switch for default Task Mode delegation.
---

# Gemini Web Image & Task Mode (CDP 9223)

Use this skill to:
1. Generate or edit images through the user's logged-in Gemini Web (`https://gemini.google.com/app`) session.
2. Delegate cloud research, planning, writing, or analysis tasks to Gemini Web's **Task Mode (`任务`)**, controlled by a persistent on/off toggle.

## Requirements

- Python 3.9+ with `websockets` (`pip install websockets`)
- Chrome or Edge installed locally
- One-time Google sign-in inside the isolated `GeminiWebCDP` browser window

Let `<plugin_dir>` be `~/.gemini/config/plugins/gemini-web-image` (`%USERPROFILE%\.gemini\config\plugins\gemini-web-image` on Windows).

## 1. Image Generation (`gemini_web_image.py`)

Automatically ensures Chat mode (`对话`) is active, submits the prompt/reference images, waits for completion, and extracts the full-resolution image (with automatic `<canvas>` fallback when Gemini revokes `blob:` URLs).

```bash
# Text-to-image
python "<plugin_dir>/scripts/gemini_web_image.py" \
  --prompt "A cute starry purple cat sticker on a clean white background" \
  --out "/path/to/output.png"

# Reference-image editing (--ref can be repeated)
python "<plugin_dir>/scripts/gemini_web_image.py" \
  --prompt "Turn this character into a watercolor illustration" \
  --ref "/path/to/reference.png" \
  --out "/path/to/output.png"
```

## 2. Task Mode Delegation (`gemini_web_task.py`)

### Manage the persistent switch

```bash
# Check status
python "<plugin_dir>/scripts/gemini_web_task.py" --toggle status

# Turn default cloud-task delegation ON / OFF / flip
python "<plugin_dir>/scripts/gemini_web_task.py" --toggle on
python "<plugin_dir>/scripts/gemini_web_task.py" --toggle off
python "<plugin_dir>/scripts/gemini_web_task.py" --toggle flip
```

On Windows, users can also double-click `<plugin_dir>/scripts/toggle-task-delegation.bat`.

### Run a task in Gemini Web Task Mode

```bash
python "<plugin_dir>/scripts/gemini_web_task.py" \
  --prompt "Research and compare the top 3 lightweight Python web frameworks in 2026" \
  --out "/path/to/report.md" \
  --timeout 300
```

Optional flags:
- `--file <path>` (repeatable) — attach local files/images to the task
- `--keep-chat` — continue in the current Gemini Web task/chat instead of opening a fresh `/app` page
- `--port 9223` — custom CDP port
- `--timeout 300` — max seconds to wait for completion

## Troubleshooting

- **Not logged in**: If either script reports `Gemini editor not found (possibly not logged in)`, launch `<plugin_dir>/scripts/launch-gemini-web-cdp.bat` (Windows) or let the script open the isolated browser, sign in to Google once, and re-run.
- **Proxy**: Automatically detects `127.0.0.1:7897` (or set `GEMINI_CDP_PROXY`) while bypassing `127.0.0.1;localhost`.
