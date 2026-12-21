---
name: gemini-web-image
description: Generate or edit images through your logged-in Gemini Web (gemini.google.com) session using an isolated Chrome/Edge CDP instance on port 9223. Supports text-to-image, reference-image editing, automatic browser launch, and lossless canvas extraction.
---

# Gemini Web Image (CDP 9223)

Use this skill whenever the user wants to generate or edit an image via their own logged-in Gemini Web account (`https://gemini.google.com/app`).

## Requirements

- Python 3.9+ with `websockets` (`pip install websockets`)
- Chrome or Edge installed locally
- One-time Google sign-in inside the isolated `GeminiWebCDP` browser window

## Usage

Run the bundled script (replace `<plugin_dir>` with `~/.gemini/config/plugins/gemini-web-image`, i.e. `%USERPROFILE%\.gemini\config\plugins\gemini-web-image` on Windows):

### Text-to-image

```bash
python "<plugin_dir>/scripts/gemini_web_image.py" \
  --prompt "A cute starry purple cat sticker on a clean white background" \
  --out "/path/to/output.png"
```

### Reference-image editing / img2img

Pass `--ref` one or more times:

```bash
python "<plugin_dir>/scripts/gemini_web_image.py" \
  --prompt "Turn this character into a watercolor illustration" \
  --ref "/path/to/reference.png" \
  --out "/path/to/output.png"
```

### Optional flags

- `--port 9223` — CDP port (default `9223`)
- `--keep-chat` — stay in the current Gemini Web conversation instead of navigating to a fresh `/app` chat
- `--timeout 180` — max seconds to wait for image generation (default `180`)

## Output

Prints a single JSON object to stdout:

```json
{
  "ok": true,
  "path": "C:\\path\\to\\output.png",
  "bytes": 312071,
  "mime": "image/png",
  "naturalWidth": 1024,
  "naturalHeight": 1024
}
```

## Troubleshooting

- **Not logged in**: If the script reports `Gemini editor not found (possibly not logged in)`, launch `<plugin_dir>/scripts/launch-gemini-web-cdp.bat` (Windows) or let the script open the isolated browser, sign in to Google once, and re-run.
- **Proxy**: On Windows/macOS/Linux, if a local proxy is listening on `127.0.0.1:7897` (or `GEMINI_CDP_PROXY` env var is set), the script automatically configures `--proxy-server` while bypassing `127.0.0.1;localhost`.
