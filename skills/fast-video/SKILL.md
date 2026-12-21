---
name: fast-video
description: Fast audio-first video analysis for Bilibili URLs and local video files, with a persistent on/off switch. Fetches video metadata and extracts lightweight M4A audio via ffmpeg (bypassing system proxy), then reads the audio directly with read_file in seconds—plus optional on-demand single-keyframe extraction for visual-only charts or tables.
---

# Fast Video Analyzer (Audio-First)

Part of `Gemini Web Studio` (`~/.gemini/config/plugins/gemini-web-image`).

## Persistent Toggle

Check or switch the audio-first video mode (`fast_video_audio.json` under `%LOCALAPPDATA%\GeminiWebCDP` on Windows or `~/.cache/GeminiWebCDP` on macOS/Linux):

```powershell
python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --toggle status
python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --toggle on
python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --toggle off
python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --toggle flip
```

## Workflow

1. **Extract metadata + M4A audio** (direct connection bypassing system proxy):
   ```powershell
   # Bilibili URL
   python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --url "https://www.bilibili.com/video/BV1yVUpzkE58" --out-dir "<Artifact Directory Path>\scratch"

   # Local video file
   python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --file "D:\videos\demo.mp4" --out-dir "<Artifact Directory Path>\scratch"
   ```
2. **Read the `.m4a` file directly** with `read_file` — returns the complete timestamped transcript in seconds with high accuracy on technical terms, numbers, and ending conclusions.
3. **On-demand keyframe extraction (optional)**: If the speaker points to an on-screen chart/table without reading the numbers aloud, extract only that specific frame:
   ```powershell
   python "$env:USERPROFILE\.gemini\config\plugins\gemini-web-image\scripts\fast_video_audio.py" --file "<video_path>" --frame "03:45" --out "<Artifact Directory Path>\scratch\frame_0345.jpg"
   ```
   Then inspect the single `.jpg` with `read_file`.
