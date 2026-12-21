# -*- coding: utf-8 -*-
"""
Gemini Web CDP Image Generator (Port 9223)
Talks to an isolated Chrome/Edge instance running https://gemini.google.com/app on CDP port 9223.
Supports text-to-image and reference-image editing, and saves the generated image locally
(with automatic canvas fallback when Gemini revokes blob: URLs).
"""

import argparse
import asyncio
import base64
import json
import os
import pathlib
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.request

try:
    import websockets
except ImportError:
    print(json.dumps({"ok": False, "error": "Missing 'websockets' package. Run: pip install websockets"}))
    sys.exit(1)

DEFAULT_PORT = int(os.environ.get("GEMINI_CDP_PORT", "9223"))


def find_browser():
    env_bin = os.environ.get("GEMINI_CDP_BROWSER")
    if env_bin and os.path.isfile(env_bin):
        return env_bin

    system = platform.system()
    if system == "Windows":
        cands = [
            r"C:\Program Files\Google\Chrome\Application\chrome.exe",
            os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
            r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
            r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
            r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        ]
        for c in cands:
            if os.path.isfile(c):
                return c
    elif system == "Darwin":
        cands = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
        for c in cands:
            if os.path.isfile(c):
                return c
    else:
        for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge"):
            found = shutil.which(name)
            if found:
                return found
    return None


def default_profile_dir():
    env_dir = os.environ.get("GEMINI_CDP_PROFILE")
    if env_dir:
        return os.path.expanduser(env_dir)
    if platform.system() == "Windows":
        return os.path.expandvars(r"%LOCALAPPDATA%\GeminiWebCDP")
    return os.path.expanduser("~/.cache/GeminiWebCDP")


def http_get_json(url, timeout=3):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def is_port_open(host, port, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def ensure_gemini_browser(port=DEFAULT_PORT):
    try:
        pages = http_get_json(f"http://127.0.0.1:{port}/json/list", timeout=2)
        if isinstance(pages, list) and pages:
            return pages
    except Exception:
        pass

    browser = find_browser()
    if not browser:
        raise RuntimeError("Chrome or Edge executable not found. Set GEMINI_CDP_BROWSER to its path.")

    profile = default_profile_dir()
    os.makedirs(profile, exist_ok=True)
    args = [
        browser,
        f"--remote-debugging-port={port}",
        "--remote-allow-origins=*",
        f"--user-data-dir={profile}",
        "--no-first-run",
        "--no-default-browser-check",
    ]
    proxy = os.environ.get("GEMINI_CDP_PROXY")
    if not proxy and is_port_open("127.0.0.1", 7897, timeout=0.8):
        proxy = "http://127.0.0.1:7897"
    if proxy:
        args += [
            f"--proxy-server={proxy}",
            "--proxy-bypass-list=127.0.0.1;localhost",
        ]
    args.append("https://gemini.google.com/app")

    popen_kwargs = {"close_fds": True}
    if platform.system() == "Windows":
        popen_kwargs["creationflags"] = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    else:
        popen_kwargs["start_new_session"] = True
    subprocess.Popen(args, **popen_kwargs)

    for _ in range(25):
        time.sleep(1)
        try:
            pages = http_get_json(f"http://127.0.0.1:{port}/json/list", timeout=2)
            if isinstance(pages, list) and pages:
                return pages
        except Exception:
            pass
    raise RuntimeError(f"Timed out waiting for CDP port {port}.")


class CdpClient:
    def __init__(self, ws):
        self.ws = ws
        self.mid = 0
        self.events = []

    async def send(self, method, params=None):
        self.mid += 1
        req_id = self.mid
        await self.ws.send(json.dumps({"id": req_id, "method": method, "params": params or {}}))
        while True:
            raw = await self.ws.recv()
            msg = json.loads(raw)
            if msg.get("id") == req_id:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method} error: {msg['error']}")
                return msg.get("result", {})
            elif "method" in msg:
                self.events.append(msg)

    async def wait_for_event(self, event_name, timeout=8.0):
        for idx, ev in enumerate(self.events):
            if ev.get("method") == event_name:
                return self.events.pop(idx).get("params", {})
        deadline = time.time() + timeout
        while time.time() < deadline:
            rem = max(0.1, deadline - time.time())
            try:
                raw = await asyncio.wait_for(self.ws.recv(), timeout=rem)
            except asyncio.TimeoutError:
                break
            msg = json.loads(raw)
            if msg.get("method") == event_name:
                return msg.get("params", {})
            if "method" in msg:
                self.events.append(msg)
        raise TimeoutError(f"Timed out waiting for CDP event: {event_name}")

    async def eval_js(self, expr, await_promise=False, user_gesture=True):
        res = await self.send(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": await_promise,
                "userGesture": user_gesture,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")


async def generate_image(prompt, out_path, refs=None, port=DEFAULT_PORT, new_chat=True, timeout=180):
    pages = ensure_gemini_browser(port)
    target = next(
        (p for p in pages if p.get("type") == "page" and "gemini.google.com" in p.get("url", "")),
        None,
    )
    if not target:
        target = next((p for p in pages if p.get("type") == "page" and p.get("webSocketDebuggerUrl")), None)
    if not target or not target.get("webSocketDebuggerUrl"):
        raise RuntimeError("No debuggable page found on CDP port.")

    async with websockets.connect(target["webSocketDebuggerUrl"], max_size=80 * 1024 * 1024) as ws:
        cdp = CdpClient(ws)
        await cdp.send("Page.enable")
        await cdp.send("DOM.enable")
        await cdp.send("Runtime.enable")

        cur_url = await cdp.eval_js("location.href")
        if new_chat or "gemini.google.com" not in (cur_url or ""):
            await cdp.send("Page.navigate", {"url": "https://gemini.google.com/app"})
            await asyncio.sleep(2.5)

        editor_ready = False
        for _ in range(30):
            ready = await cdp.eval_js(
                "Boolean(document.querySelector('.ql-editor[role=\"textbox\"], rich-textarea [contenteditable=\"true\"]'))"
            )
            if ready:
                editor_ready = True
                break
            await asyncio.sleep(0.5)
        if not editor_ready:
            url_now = await cdp.eval_js("location.href")
            raise RuntimeError(f"Gemini editor not found (possibly not logged in). Current URL: {url_now}")

        # Ensure Chat mode is selected (not Task mode) before image generation
        switched_chat = await cdp.eval_js("""(() => {
          const btns = [...document.querySelectorAll('button.gem-segmented-button-action')]
            .filter(b => b.offsetParent !== null);
          const chatBtn = btns.find(b => /^(对话|Chat)$/i.test((b.innerText || '').trim()));
          if (chatBtn && chatBtn.getAttribute('aria-pressed') !== 'true') {
            chatBtn.click();
            return true;
          }
          return false;
        })()""")
        if switched_chat:
            await asyncio.sleep(0.6)

        before_imgs = await cdp.eval_js("""(() => {
          return [...document.querySelectorAll('img')]
            .filter(i => i.naturalWidth >= 200 && i.src)
            .map(i => i.src);
        })()""") or []
        before_set = set(before_imgs)

        if refs:
            abs_refs = [str(pathlib.Path(r).resolve()) for r in refs]
            for r in abs_refs:
                if not os.path.isfile(r):
                    raise FileNotFoundError(f"Reference image not found: {r}")

            async def find_file_input_node_id():
                doc = await cdp.send("DOM.getDocument", {"depth": -1})
                root_id = doc["result"]["root"]["nodeId"] if "result" in doc else doc["root"]["nodeId"]
                q = await cdp.send(
                    "DOM.querySelectorAll",
                    {"nodeId": root_id, "selector": 'input[type="file"][accept*="image"]'},
                )
                nids = q.get("nodeIds", [])
                if not nids:
                    q2 = await cdp.send("DOM.querySelectorAll", {"nodeId": root_id, "selector": 'input[type="file"]'})
                    nids = q2.get("nodeIds", [])
                return nids[0] if nids else None

            uploaded = False
            # Fast path: file input already mounted in DOM
            existing_nid = await find_file_input_node_id()
            if existing_nid:
                await cdp.send("DOM.setFileInputFiles", {"nodeId": existing_nid, "files": abs_refs})
                uploaded = True
            else:
                # Modern Gemini Web: intercept file chooser and trigger upload menu/button with userGesture
                cdp.events.clear()
                await cdp.send("Page.setInterceptFileChooserDialog", {"enabled": True})
                try:
                    # Try direct hidden image upload trigger first; otherwise open "+" upload menu -> click upload files
                    triggered = await cdp.eval_js("""(() => {
                        const hiddenImg = document.querySelector('[data-test-id="hidden-local-image-upload-button"]');
                        if (hiddenImg) { hiddenImg.click(); return 'hidden_img'; }
                        const directMenuBtn = document.querySelector('[data-test-id="local-images-files-uploader-button"]');
                        if (directMenuBtn && directMenuBtn.offsetParent !== null) { directMenuBtn.click(); return 'direct_menu'; }
                        const addBtn = [...document.querySelectorAll('button')].find(el => {
                            if (el.offsetParent === null) return false;
                            const a = (el.getAttribute('aria-label') || '') + ' ' + (el.getAttribute('mattooltip') || '');
                            return /上传和工具|打开上传文件菜单|上传文件|添加文件|upload|add files/i.test(a);
                        });
                        if (addBtn) { addBtn.click(); return 'opened_menu'; }
                        return null;
                    })()""")
                    if triggered == "opened_menu":
                        await asyncio.sleep(0.7)
                        await cdp.eval_js("""(() => {
                            const item = document.querySelector('[data-test-id="local-images-files-uploader-button"]') ||
                                [...document.querySelectorAll('[role="menuitem"], .mat-mdc-menu-item, button')].find(el =>
                                    el.offsetParent !== null &&
                                    /上传文件|上传图片|upload files|upload image|from computer/i.test(
                                        (el.innerText || '') + ' ' + (el.getAttribute('aria-label') || '')
                                    )
                                );
                            if (item) { item.click(); return true; }
                            return false;
                        })()""")

                    try:
                        ev = await cdp.wait_for_event("Page.fileChooserOpened", timeout=6.0)
                        backend_nid = ev.get("backendNodeId")
                        if backend_nid:
                            await cdp.send("DOM.setFileInputFiles", {"backendNodeId": backend_nid, "files": abs_refs})
                            uploaded = True
                    except TimeoutError:
                        # Clicking the menu may have mounted the <input type="file"> without opening chooser
                        mounted_nid = await find_file_input_node_id()
                        if mounted_nid:
                            await cdp.send("DOM.setFileInputFiles", {"nodeId": mounted_nid, "files": abs_refs})
                            uploaded = True
                finally:
                    await cdp.send("Page.setInterceptFileChooserDialog", {"enabled": False})

            if not uploaded:
                raise RuntimeError("No file input or file chooser found on Gemini page for reference upload.")
            await asyncio.sleep(min(8.0, 2.5 + 1.2 * len(abs_refs)))

        focused = await cdp.eval_js("""(() => {
          const el = document.querySelector('.ql-editor[role="textbox"], rich-textarea [contenteditable="true"]');
          if (!el) return false;
          el.focus();
          return true;
        })()""")
        if not focused:
            raise RuntimeError("Failed to focus Gemini prompt editor.")

        await cdp.send("Input.insertText", {"text": prompt})
        await asyncio.sleep(0.6)

        clicked = await cdp.eval_js("""(() => {
          const selectors = [
            'button.send-button',
            'button[aria-label*="发送"]',
            'button[aria-label*="Send"]',
            'button[mattooltip*="发送"]',
            'button[mattooltip*="Send"]'
          ];
          for (const sel of selectors) {
            const btn = document.querySelector(sel);
            if (btn && !btn.disabled && btn.offsetParent !== null) {
              btn.click();
              return sel;
            }
          }
          return null;
        })()""")

        if not clicked:
            await cdp.send("Input.dispatchKeyEvent", {"type": "keyDown", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})
            await cdp.send("Input.dispatchKeyEvent", {"type": "keyUp", "key": "Enter", "code": "Enter", "windowsVirtualKeyCode": 13})

        deadline = time.time() + timeout
        found_img = None
        stable_hits = 0
        last_src = None

        while time.time() < deadline:
            await asyncio.sleep(2.0)
            state = await cdp.eval_js("""(() => {
              const stopBtn = document.querySelector('button[aria-label*="停止"], button[aria-label*="Stop"]');
              const generating = Boolean(stopBtn && stopBtn.offsetParent !== null);
              const imgs = [...document.querySelectorAll('img')]
                .filter(i => i.complete && i.naturalWidth >= 256 && i.naturalHeight >= 256 && i.src)
                .filter(i => !i.closest('input-container, .input-area-container, [data-testid="uploaded-image"], bard-sidenav'))
                .map(i => ({
                  src: i.src,
                  w: i.naturalWidth,
                  h: i.naturalHeight,
                  inGen: Boolean(i.closest('generated-image, single-image, response-container, model-response, .response-container, message-content'))
                }));
              return { generating, imgs };
            })()""")

            imgs = (state or {}).get("imgs") or []
            generating = bool((state or {}).get("generating"))
            new_imgs = [im for im in imgs if im["src"] not in before_set and im.get("inGen")]
            if not new_imgs:
                new_imgs = [im for im in imgs if im["src"] not in before_set and "googleusercontent.com" in im["src"]]

            if new_imgs:
                cand = new_imgs[-1]
                if cand["src"] == last_src and not generating:
                    stable_hits += 1
                else:
                    last_src = cand["src"]
                    stable_hits = 0 if generating else 1
                if stable_hits >= 2:
                    found_img = cand
                    break

        if not found_img:
            raise RuntimeError(f"Timed out after {timeout}s waiting for Gemini to generate an image.")

        src_url = found_img["src"]
        full_url = re.sub(r"=w\d+-h\d+[^&?]*$|=s\d+[^&?]*$", "=s0", src_url) if "googleusercontent.com" in src_url else src_url

        fetched = await cdp.eval_js(
            f"""(async () => {{
              const srcUrl = {json.dumps(src_url)};
              const urls = {json.dumps([full_url, src_url])};
              for (const u of urls) {{
                try {{
                  const opts = u.startsWith('blob:') ? undefined : {{ credentials: 'include' }};
                  const resp = await fetch(u, opts);
                  if (!resp.ok) continue;
                  const blob = await resp.blob();
                  if (!blob || blob.size < 1024) continue;
                  const b64 = await new Promise((resolve, reject) => {{
                    const fr = new FileReader();
                    fr.onload = () => resolve(String(fr.result || '').split(',')[1] || '');
                    fr.onerror = reject;
                    fr.readAsDataURL(blob);
                  }});
                  if (b64) return {{ ok: true, method: 'fetch', b64, mime: blob.type || 'image/png', url: u, size: blob.size }};
                }} catch (e) {{}}
              }}
              try {{
                const imgs = [...document.querySelectorAll('img')]
                  .filter(i => i.complete && i.naturalWidth >= 256 && i.naturalHeight >= 256 && i.src);
                const targetImg = imgs.find(i => i.src === srcUrl) || imgs[imgs.length - 1];
                if (targetImg) {{
                  const c = document.createElement('canvas');
                  c.width = targetImg.naturalWidth;
                  c.height = targetImg.naturalHeight;
                  c.getContext('2d').drawImage(targetImg, 0, 0);
                  const dataUrl = c.toDataURL('image/png');
                  const b64 = dataUrl.split(',')[1] || '';
                  if (b64) return {{ ok: true, method: 'canvas', b64, mime: 'image/png', url: targetImg.src, size: Math.floor(b64.length * 0.75) }};
                }}
              }} catch (e) {{}}
              return {{ ok: false }};
            }})()""",
            await_promise=True,
        )

        if not fetched or not fetched.get("ok") or not fetched.get("b64"):
            raise RuntimeError(f"Generated image found ({src_url}) but failed to fetch image bytes.")

        raw_bytes = base64.b64decode(fetched["b64"])
        out = pathlib.Path(out_path).resolve()
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(raw_bytes)

        return {
            "ok": True,
            "path": str(out),
            "bytes": len(raw_bytes),
            "mime": fetched.get("mime"),
            "method": fetched.get("method"),
            "naturalWidth": found_img.get("w"),
            "naturalHeight": found_img.get("h"),
        }


def main():
    ap = argparse.ArgumentParser(description="Generate image via Gemini Web CDP (port 9223)")
    ap.add_argument("--prompt", required=True, help="Image generation prompt")
    ap.add_argument("--out", required=True, help="Output image file path")
    ap.add_argument("--ref", action="append", default=[], help="Optional reference image path (repeatable)")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="CDP port (default 9223)")
    ap.add_argument("--keep-chat", action="store_true", help="Reuse current chat instead of starting a new chat")
    ap.add_argument("--timeout", type=int, default=180, help="Timeout in seconds (default 180)")
    args = ap.parse_args()

    try:
        res = asyncio.run(
            generate_image(
                prompt=args.prompt,
                out_path=args.out,
                refs=args.ref,
                port=args.port,
                new_chat=not args.keep_chat,
                timeout=args.timeout,
            )
        )
        print(json.dumps(res, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
