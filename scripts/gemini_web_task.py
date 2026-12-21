# -*- coding: utf-8 -*-
"""
Gemini Web CDP Task Mode Runner & Delegation Toggle (Port 9223)
Delegates cloud research, writing, planning, and analysis tasks to the logged-in
Gemini Web (https://gemini.google.com/app) Task Mode via CDP port 9223.
Also manages a persistent on/off toggle for default task delegation.
"""

import argparse
import asyncio
import json
import os
import pathlib
import platform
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


def default_profile_dir():
    env_dir = os.environ.get("GEMINI_CDP_PROFILE")
    if env_dir:
        return os.path.expanduser(env_dir)
    if platform.system() == "Windows":
        return os.path.expandvars(r"%LOCALAPPDATA%\GeminiWebCDP")
    return os.path.expanduser("~/.cache/GeminiWebCDP")


def toggle_state_path():
    return pathlib.Path(default_profile_dir()) / "task_delegation.json"


def read_toggle_state():
    p = toggle_state_path()
    if not p.is_file():
        return {"enabled": False, "path": str(p)}
    try:
        data = json.loads(p.read_text("utf-8"))
        return {"enabled": bool(data.get("enabled", False)), "path": str(p)}
    except Exception:
        return {"enabled": False, "path": str(p)}


def write_toggle_state(enabled):
    p = toggle_state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {"enabled": bool(enabled), "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S")}
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "enabled": bool(enabled), "path": str(p)}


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
        popen_kwargs["creationflags"] = 0x00000008 | 0x00000200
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

    async def eval_js(self, expr, await_promise=False):
        res = await self.send(
            "Runtime.evaluate",
            {
                "expression": expr,
                "returnByValue": True,
                "awaitPromise": await_promise,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")


async def run_task(prompt, files=None, out_path=None, port=DEFAULT_PORT, new_chat=True, timeout=300):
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

        # Wait briefly for segmented mode toggle to mount, then switch to Task Mode
        mode_info = {"found": False}
        for _ in range(8):
            mode_info = await cdp.eval_js("""(() => {
              const btns = [...document.querySelectorAll('button.gem-segmented-button-action')]
                .filter(b => b.offsetParent !== null);
              const taskBtn = btns.find(b => /^(任务|Tasks?|Agent)$/i.test((b.innerText || '').trim()));
              if (!taskBtn) return { found: false };
              const wasPressed = taskBtn.getAttribute('aria-pressed') === 'true';
              if (!wasPressed) taskBtn.click();
              return { found: true, wasPressed, label: (taskBtn.innerText || '').trim() };
            })()""") or {"found": False}
            if mode_info.get("found"):
                break
            await asyncio.sleep(0.5)
        if mode_info.get("found") and not mode_info.get("wasPressed"):
            await asyncio.sleep(0.8)

        # Snapshot response count before sending
        before_count = await cdp.eval_js("""(() => {
          return document.querySelectorAll('model-response, .response-container, message-content').length;
        })()""") or 0

        if files:
            abs_files = [str(pathlib.Path(f).resolve()) for f in files]
            for f in abs_files:
                if not os.path.isfile(f):
                    raise FileNotFoundError(f"Attachment not found: {f}")
            doc = await cdp.send("DOM.getDocument", {"depth": -1})
            root_id = doc["result"]["root"]["nodeId"] if "result" in doc else doc["root"]["nodeId"]
            q = await cdp.send("DOM.querySelectorAll", {"nodeId": root_id, "selector": 'input[type="file"]'})
            node_ids = q.get("nodeIds", [])
            if not node_ids:
                raise RuntimeError("No file input found on Gemini page.")
            await cdp.send("DOM.setFileInputFiles", {"nodeId": node_ids[0], "files": abs_files})
            await asyncio.sleep(2.5)

        focused = await cdp.eval_js("""(() => {
          const el = document.querySelector('.ql-editor[role="textbox"], rich-textarea [contenteditable="true"]');
          if (!el) return false;
          el.focus();
          return true;
        })()""")
        if not focused:
            raise RuntimeError("Failed to focus Gemini task editor.")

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

        # Poll until Gemini finishes the task and text stabilizes
        deadline = time.time() + timeout
        last_text = ""
        stable_hits = 0
        saw_activity = False

        while time.time() < deadline:
            await asyncio.sleep(2.5)
            state = await cdp.eval_js(f"""(() => {{
              const stopBtn = document.querySelector('button[aria-label*="停止"], button[aria-label*="Stop"]');
              const generating = Boolean(stopBtn && stopBtn.offsetParent !== null);
              const responses = [...document.querySelectorAll('model-response, message-content')];
              let text = '';
              if (responses.length > 0) {{
                const last = responses[responses.length - 1];
                text = (last.innerText || '').trim();
              }}
              const mainArea = document.querySelector('chat-window, infinite-scroller, main');
              const fallbackText = !text && mainArea ? (mainArea.innerText || '').trim() : '';
              return {{
                url: location.href,
                generating,
                count: responses.length,
                text: text || fallbackText
              }};
            }})()""")

            generating = bool((state or {}).get("generating"))
            cur_text = (state or {}).get("text") or ""
            cur_count = (state or {}).get("count") or 0

            if generating or cur_count > before_count or (len(cur_text) > 10 and cur_text != last_text):
                saw_activity = True

            if saw_activity and not generating and len(cur_text) > 0:
                if cur_text == last_text:
                    stable_hits += 1
                else:
                    last_text = cur_text
                    stable_hits = 0
                if stable_hits >= 2:
                    break
            else:
                last_text = cur_text
                stable_hits = 0

        if not last_text:
            raise RuntimeError(f"Timed out after {timeout}s waiting for Gemini Task Mode response.")

        final_url = await cdp.eval_js("location.href")
        if out_path:
            out = pathlib.Path(out_path).resolve()
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_text(last_text + "\n", encoding="utf-8")

        return {
            "ok": True,
            "mode": "task",
            "taskModeButton": mode_info,
            "url": final_url,
            "out": str(pathlib.Path(out_path).resolve()) if out_path else None,
            "chars": len(last_text),
            "text": last_text,
        }


def main():
    ap = argparse.ArgumentParser(description="Delegate tasks to Gemini Web Task Mode via CDP (port 9223)")
    ap.add_argument("--toggle", choices=["on", "off", "flip", "status"], help="Manage default task delegation toggle")
    ap.add_argument("--prompt", help="Task prompt to send to Gemini Web Task Mode")
    ap.add_argument("--file", "--ref", dest="files", action="append", default=[], help="Optional attachment file path")
    ap.add_argument("--out", help="Optional path to save the task result text/markdown")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT, help="CDP port (default 9223)")
    ap.add_argument("--keep-chat", action="store_true", help="Reuse current chat/task session instead of starting a new one")
    ap.add_argument("--timeout", type=int, default=300, help="Timeout in seconds (default 300)")
    args = ap.parse_args()

    if args.toggle:
        if args.toggle == "status":
            print(json.dumps({"ok": True, **read_toggle_state()}, ensure_ascii=False))
            return
        if args.toggle == "flip":
            cur = read_toggle_state()["enabled"]
            print(json.dumps(write_toggle_state(not cur), ensure_ascii=False))
            return
        print(json.dumps(write_toggle_state(args.toggle == "on"), ensure_ascii=False))
        return

    if not args.prompt:
        print(json.dumps({"ok": False, "error": "Provide --prompt or --toggle (on|off|flip|status)."}, ensure_ascii=False))
        sys.exit(1)

    try:
        res = asyncio.run(
            run_task(
                prompt=args.prompt,
                files=args.files,
                out_path=args.out,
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
