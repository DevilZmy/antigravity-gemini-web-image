# Gemini Web Studio (Image · Video · Task · FastVideo) — Antigravity Plugin (CDP 9223)

[简体中文](README.md) | English

An all-in-one **Google Antigravity** plugin sharing a single isolated Chrome/Edge CDP instance on port `9223` and unified persistent switches:
1. **Gemini Web Image Generation & Editing** (`gemini.google.com`)
2. **Google Flow Video Generation** (`flow.google.com` — text-to-video, start/end frames, and multi-reference ingredients)
3. **Gemini Web Task Mode Delegation + Persistent Toggle** (delegate cloud research, writing, and planning tasks)
4. **Audio-First Fast Video Analysis (`fast_video_audio.py`) + Persistent Toggle** (extracts Bilibili/local M4A audio & metadata in seconds so Antigravity reads the full timestamped audio directly, plus on-demand single-keyframe extraction)

No extra API keys required, and completely isolated from your daily browser profile.

## Features

- **Single Isolated Profile (`GeminiWebCDP`)**: Sign in to Google once and drive Gemini Image, Gemini Task Mode, and Google Flow Video without touching your normal browser.
- **Image Generation & Editing (`gemini_web_image.py`)**: Text-to-image (`--prompt`) and multi-reference editing (`--ref`), automatic Chat mode selection, and lossless `<canvas>` fallback when Gemini revokes `blob:` URLs.
- **Google Flow Video (`google_flow_video.py`)**: Text-to-video, start/end frames (`--start-frame` / `--end-frame`), ingredients (`--mode ingredients --ref`), aspect ratio (`16:9|9:16`), resolution (`360p|720p`), model selector, `--count 1` default to conserve credits, and automatic MP4 download.
- **Task Mode Delegation (`gemini_web_task.py`)**: Switches to Task Mode (`任务`), runs cloud research/writing/planning tasks, and is governed by a persistent on/off switch (`task_delegation.json`).
- **Auto-Launch & Proxy Friendly**: Auto-launches Chrome/Edge on port `9223` and auto-detects `127.0.0.1:7897` (or `GEMINI_CDP_PROXY`).

## Installation

1. Clone into your Antigravity plugins directory:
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
3. Launch the isolated browser once (`scripts/launch-gemini-web-cdp.bat` or `scripts/launch-google-flow-cdp.bat` on Windows) and sign in to Google.

## CLI Usage

```bash
# Image generation / editing
python scripts/gemini_web_image.py --prompt "A starry purple cat sticker, white background" --out cat.png
python scripts/gemini_web_image.py --prompt "Watercolor anime style" --ref ref.png --out edited.png

# Google Flow video generation
python scripts/google_flow_video.py --prompt "Anime cat girl waving in a sunlit room" --out shot01.mp4
python scripts/google_flow_video.py --start-frame start.png --end-frame end.png --prompt "Gentle smile and blink" --out shot02.mp4
python scripts/google_flow_video.py --mode ingredients --ref char.png --ref bg.png --prompt "Sitting on sofa laughing" --count 1 --out shot03.mp4

# Task Mode toggle & delegation
python scripts/gemini_web_task.py --toggle status
python scripts/gemini_web_task.py --toggle on
python scripts/gemini_web_task.py --prompt "Compare the top 3 Python web frameworks in 2026" --out report.md

# Audio-first fast video toggle & extraction
python scripts/fast_video_audio.py --toggle status
python scripts/fast_video_audio.py --toggle on
python scripts/fast_video_audio.py --url "https://www.bilibili.com/video/BV1yVUpzkE58" --out-dir ./tmp
python scripts/fast_video_audio.py --file demo.mp4 --frame 03:45 --out frame_0345.jpg
```

## License

MIT
