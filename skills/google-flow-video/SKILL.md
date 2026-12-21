---
name: google-flow-video
description: Generate videos through your logged-in Google Flow (flow.google.com) session using the isolated Chrome/Edge CDP instance on port 9223. Supports text-to-video, start/end frames-to-video, and ingredients-to-video with automatic MP4 download.
---

# Google Flow Video (CDP 9223)

Use this skill whenever the user wants to generate or animate a video via their own logged-in Google Flow account (`https://flow.google.com/`), reusing the same `GeminiWebCDP` browser session on port `9223`.

## Requirements

- Python 3.9+ with `websockets` (`pip install websockets`)
- Chrome or Edge installed locally
- One-time Google sign-in inside the isolated `GeminiWebCDP` browser window (shared across Gemini Web Image, Task Mode, and Google Flow)

## Usage

Run the bundled script (replace `<plugin_dir>` with `%USERPROFILE%\.gemini\config\plugins\gemini-web-image` on Windows or `~/.gemini/config/plugins/gemini-web-image` on macOS/Linux):

### Text-to-video

```bash
python "<plugin_dir>/scripts/google_flow_video.py" \
  --prompt "2D Japanese anime style, clean line art, cel-shading. A purple-haired cat girl waves happily in a sunlit cozy apartment living room, gentle camera zoom in, no subtitles." \
  --out "/path/to/output.mp4"
```

### Start / End Frame to Video (`--mode frames`)

```bash
python "<plugin_dir>/scripts/google_flow_video.py" \
  --prompt "2D anime style, the character blinks and types hurriedly on her laptop with a panicked expression, subtle handheld camera shake, no subtitles." \
  --start-frame "/path/to/start.png" \
  --out "/path/to/shot01.mp4"
```

Optionally add `--end-frame "/path/to/end.png"` to lock both the first and last frames.

### Ingredients / Multi-reference Video (`--mode ingredients`)

Pass `--ref` one or more times:

```bash
python "<plugin_dir>/scripts/google_flow_video.py" \
  --mode ingredients \
  --ref "/path/to/character.png" \
  --ref "/path/to/room.png" \
  --prompt "2D anime style, the character sits on the living room sofa laughing, warm afternoon sunlight, no subtitles." \
  --out "/path/to/shot02.mp4"
```

### Optional flags

- `--aspect 16:9|9:16` — video aspect ratio (default `16:9`)
- `--model "Omni 1.2 Flash"|"Veo 3.1 - Lite"` — model name or substring (default: Flow's active model)
- `--res 360p|720p` — video resolution (default `720p`)
- `--count 1|2|3|4` — number of outputs per run (default `1` to conserve credits)
- `--project-url "https://flow.google.com/project/..."` — reuse a specific Flow project
- `--new-project` — create a brand new Flow project before generating
- `--port 9223` — CDP port (default `9223`)
- `--timeout 300` — max seconds to wait for video rendering (default `300`)

## Output

Prints a single JSON object to stdout:

```json
{
  "ok": true,
  "path": "C:\\path\\to\\output.mp4",
  "bytes": 4123456,
  "mime": "video/mp4",
  "videoWidth": 1280,
  "videoHeight": 720,
  "duration": 8.0,
  "mode": "frames",
  "aspect": "16:9",
  "model": "Omni 1.2 Flash",
  "projectUrl": "https://flow.google.com/project/..."
}
```

## Troubleshooting

- **Not logged in**: Launch `<plugin_dir>/scripts/launch-google-flow-cdp.bat` (Windows) or let the script open the isolated browser, sign in to Google once, and re-run.
- **Proxy**: Automatically detects `127.0.0.1:7897` (or `GEMINI_CDP_PROXY`) when launching Chrome/Edge and when downloading video URLs.
