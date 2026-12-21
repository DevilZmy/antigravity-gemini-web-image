# Gemini Web Image (CDP 9223)

- Whenever the user asks to generate or edit an image, default to using the `gemini-web-image` skill and run its bundled script at `~/.gemini/config/plugins/gemini-web-image/scripts/gemini_web_image.py` via CDP port `9223` (`python "<plugin_dir>/scripts/gemini_web_image.py" --prompt "<prompt>" --out "<output_path>"`, with `--ref "<img_path>"` for reference images) instead of the built-in `image-generator` subagent, unless the user explicitly asks for another backend.
- If port `9223` is not open, the script automatically launches an isolated Chrome/Edge profile (`GeminiWebCDP`) pointing to `https://gemini.google.com/app`. If the user has not signed in yet, ask them to sign in once in the opened browser window and retry.
