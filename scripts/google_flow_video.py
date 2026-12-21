# -*- coding: utf-8 -*-
"""
Google Flow CDP Video Generator (Port 9223)
Automates https://flow.google.com/ through an isolated Chrome/Edge CDP instance
(reusing the GeminiWebCDP profile on port 9223).
Supports text-to-video, start/end frames-to-video, and ingredients-to-video,
then saves the generated MP4 video locally.
"""

import argparse
import asyncio
import base64
import json
import os
import pathlib
import platform
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request

try:
    import websockets
except ImportError:
    print(json.dumps({"ok": False, "error": "Missing 'websockets' package. Run: pip install websockets"}))
    sys.exit(1)

DEFAULT_PORT = int(os.environ.get("GEMINI_CDP_PORT", "9223"))
FLOW_HOME_URL = "https://flow.google.com/"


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


def http_get_json(url, timeout=4):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(url, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8", "replace"))


def is_port_open(host, port, timeout=1.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def detect_proxy():
    proxy = os.environ.get("GEMINI_CDP_PROXY")
    if not proxy and is_port_open("127.0.0.1", 7897, timeout=0.8):
        proxy = "http://127.0.0.1:7897"
    return proxy


def ensure_cdp_browser(port=DEFAULT_PORT):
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
    proxy = detect_proxy()
    if proxy:
        args += [
            f"--proxy-server={proxy}",
            "--proxy-bypass-list=127.0.0.1;localhost",
        ]
    args.append(FLOW_HOME_URL)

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

    async def wait_for_event(self, event_name, timeout=10.0):
        # Check already-buffered events first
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


async def get_or_create_flow_target(port, start_url=FLOW_HOME_URL):
    pages = ensure_cdp_browser(port)
    target = next(
        (p for p in pages if p.get("type") == "page" and "flow.google.com" in p.get("url", "")),
        None,
    )
    if target and target.get("webSocketDebuggerUrl"):
        return target

    ver = http_get_json(f"http://127.0.0.1:{port}/json/version", timeout=3)
    async with websockets.connect(ver["webSocketDebuggerUrl"]) as bws:
        bcdp = CdpClient(bws)
        res = await bcdp.send("Target.createTarget", {"url": start_url})
        tid = res["targetId"]

    for _ in range(15):
        await asyncio.sleep(0.5)
        pages = http_get_json(f"http://127.0.0.1:{port}/json/list", timeout=3)
        target = next((p for p in pages if p.get("id") == tid and p.get("webSocketDebuggerUrl")), None)
        if target:
            return target
    raise RuntimeError("Failed to open Google Flow tab via CDP.")


async def dismiss_cookie_banner(cdp):
    await cdp.eval_js("""(() => {
        const ok = [...document.querySelectorAll('button')].find(
            b => b.offsetParent !== null && (b.innerText || '').trim() === 'OK, got it'
        );
        if (ok) ok.click();
    })()""")


async def ensure_in_project(cdp, project_url=None, new_project=False):
    cur_url = await cdp.eval_js("location.href") or ""

    if project_url:
        if cur_url.split("?")[0] != project_url.split("?")[0]:
            await cdp.send("Page.navigate", {"url": project_url})
            await asyncio.sleep(3.5)
    elif new_project or "/project/" not in cur_url:
        if "flow.google.com" not in cur_url or "/project/" in cur_url:
            await cdp.send("Page.navigate", {"url": FLOW_HOME_URL})
            await asyncio.sleep(3.5)

        await dismiss_cookie_banner(cdp)

        # Wait for home page tabs to render
        for _ in range(25):
            ready = await cdp.eval_js("""(() => {
                return Boolean(
                    [...document.querySelectorAll('button, [role="tab"]')].find(el =>
                        el.offsetParent !== null &&
                        ((el.innerText || '').includes('项目') || (el.innerText || '').includes('Projects') ||
                         (el.innerText || '').includes('新建项目') || (el.innerText || '').includes('New project'))
                    )
                );
            })()""")
            if ready:
                break
            await asyncio.sleep(0.5)
        else:
            url_now = await cdp.eval_js("location.href")
            raise RuntimeError(f"Google Flow home page did not load (possibly not signed in). URL: {url_now}")

        # Click Projects tab if needed
        await cdp.eval_js("""(() => {
            const tab = [...document.querySelectorAll('button[role="tab"], button')].find(el =>
                el.offsetParent !== null &&
                ((el.innerText || '').includes('项目') || (el.innerText || '').includes('Projects')) &&
                !(el.innerText || '').includes('新建')
            );
            if (tab) tab.click();
        })()""")
        await asyncio.sleep(1.5)

        # Click New Project
        clicked = await cdp.eval_js("""(() => {
            const btn = [...document.querySelectorAll('button, a')].find(el =>
                el.offsetParent !== null &&
                ((el.innerText || '').includes('新建项目') || (el.innerText || '').includes('New project'))
            );
            if (btn) { btn.click(); return true; }
            return false;
        })()""")
        if not clicked:
            raise RuntimeError("Could not find '新建项目 / New project' button on Google Flow home page.")

        for _ in range(30):
            await asyncio.sleep(0.5)
            u = await cdp.eval_js("location.href") or ""
            if "/project/" in u:
                break
        await asyncio.sleep(2.5)

    await dismiss_cookie_banner(cdp)

    # Close right-hand agent panel if open so bottom direct composer is unobstructed
    await cdp.eval_js("""(() => {
        const rp = [...document.querySelectorAll('button')].find(
            b => b.offsetParent !== null && (b.innerText || '').includes('right_panel_close')
        );
        if (rp) rp.click();
    })()""")
    await asyncio.sleep(0.6)

    # Ensure Flow Agent toggle is OFF (direct generation mode)
    for _ in range(15):
        state = await cdp.eval_js("""(() => {
            const btn = document.querySelector('button[aria-label="Flow 智能体"], button[aria-label="Flow Agent"]');
            if (!btn) return 'missing';
            const pressed = btn.getAttribute('aria-pressed');
            const isOff = pressed === 'false' || (btn.innerText || '').includes('spark_off');
            if (!isOff) {
                btn.click();
                return 'toggled';
            }
            return 'off';
        })()""")
        if state == "off":
            break
        await asyncio.sleep(0.6)

    # Wait for direct prompt textbox
    for _ in range(20):
        ready = await cdp.eval_js("""(() => {
            const ed = [...document.querySelectorAll('[contenteditable="true"][role="textbox"]')].find(
                el => el.offsetParent !== null && el.getBoundingClientRect().y > 500
            );
            return Boolean(ed);
        })()""")
        if ready:
            return await cdp.eval_js("location.href")
        await asyncio.sleep(0.5)

    raise RuntimeError("Direct prompt textbox not found in Google Flow project workspace.")


async def configure_video_settings(cdp, mode="frames", aspect="16:9", model=None, res="720p", count=1):
    # Open settings popover
    opened = await cdp.eval_js("""(() => {
        const btn = document.querySelector('button[aria-label="设置触发器"], button[aria-label="Settings trigger"]');
        if (btn) { btn.click(); return true; }
        return false;
    })()""")
    if not opened:
        raise RuntimeError("Could not find settings trigger button in Flow workspace.")
    await asyncio.sleep(0.8)

    async def click_radio(match_list):
        js_matches = json.dumps(match_list, ensure_ascii=False)
        return await cdp.eval_js(f"""(() => {{
            const targets = {js_matches};
            const btns = [...document.querySelectorAll('button[role="radio"], button[role="tab"]')].filter(
                el => el.offsetParent !== null
            );
            for (const t of targets) {{
                const hit = btns.find(b => (b.innerText || '').trim().toLowerCase().includes(t.toLowerCase()));
                if (hit) {{
                    if (hit.getAttribute('aria-checked') !== 'true' && hit.getAttribute('data-state') !== 'on') {{
                        hit.click();
                    }}
                    return (hit.innerText || '').trim();
                }}
            }}
            return null;
        }})()""")

    # 1. Video type
    await click_radio(["视频", "Video"])
    await asyncio.sleep(0.4)

    # 2. Mode: frames vs ingredients
    if mode == "ingredients":
        await click_radio(["素材", "Ingredients"])
    else:
        await click_radio(["帧", "Frames"])
    await asyncio.sleep(0.4)

    # 3. Aspect ratio
    if aspect == "9:16":
        await click_radio(["9:16"])
    else:
        await click_radio(["16:9"])
    await asyncio.sleep(0.3)

    # 4. Model selection (optional)
    selected_model = None
    if model:
        dropdown_clicked = await cdp.eval_js("""(() => {
            const btn = document.querySelector('button[aria-label="选择模型系列"], button[aria-label*="model" i]');
            if (btn && btn.offsetParent !== null) { btn.click(); return true; }
            return false;
        })()""")
        if dropdown_clicked:
            await asyncio.sleep(0.6)
            m_json = json.dumps(model.lower())
            selected_model = await cdp.eval_js(f"""(() => {{
                const q = {m_json};
                const items = [...document.querySelectorAll('[role="menuitem"], [role="option"], [role="menuitemradio"]')]
                    .filter(el => el.offsetParent !== null);
                const hit = items.find(el => (el.innerText || '').toLowerCase().includes(q));
                if (hit) {{
                    hit.click();
                    return (hit.innerText || '').trim().replace(/\\s+/g, ' ');
                }}
                document.dispatchEvent(new KeyboardEvent('keydown', {{key: 'Escape', bubbles: true}}));
                return null;
            }})()""")
            await asyncio.sleep(0.4)

    # 5. Resolution
    if res:
        await click_radio([res])
        await asyncio.sleep(0.3)

    # 6. Output count (x1..x4)
    await click_radio([f"x{count}"])
    await asyncio.sleep(0.3)

    # Close settings popover
    await cdp.eval_js("""(() => {
        const btn = document.querySelector('button[aria-label="设置触发器"], button[aria-label="Settings trigger"]');
        if (btn) btn.click();
    })()""")
    await asyncio.sleep(0.5)
    return selected_model


async def upload_media_via_picker(cdp, trigger_js, file_path):
    abs_path = str(pathlib.Path(file_path).resolve())
    if not os.path.isfile(abs_path):
        raise FileNotFoundError(f"Image file not found: {abs_path}")

    cdp.events.clear()
    await cdp.send("Page.setInterceptFileChooserDialog", {"enabled": True})
    try:
        # Check if picker upload button is already open; otherwise click the slot button
        has_upload = await cdp.eval_js("""(() => {
            return Boolean([...document.querySelectorAll('button, [role="menuitem"], [role="button"]')].find(
                el => el.offsetParent !== null && (
                    (el.innerText || '').includes('上传媒体') ||
                    (el.innerText || '').includes('Upload media')
                )
            ));
        })()""")
        if not has_upload:
            clicked_slot = await cdp.eval_js(trigger_js)
            if not clicked_slot:
                raise RuntimeError("Could not click media/frame slot button.")
            await asyncio.sleep(0.8)

        # Click "上传媒体" / "Upload media" button in the picker
        clicked_upload = await cdp.eval_js("""(() => {
            const btn = [...document.querySelectorAll('button, [role="menuitem"], [role="button"]')].find(
                el => el.offsetParent !== null && (
                    (el.innerText || '').includes('上传媒体') ||
                    (el.innerText || '').includes('Upload media') ||
                    (el.innerText || '').includes('Upload')
                )
            );
            if (btn) { btn.click(); return true; }
            return false;
        })()""")
        if not clicked_upload:
            raise RuntimeError("Could not find '上传媒体 / Upload media' button in picker.")

        ev = await cdp.wait_for_event("Page.fileChooserOpened", timeout=10.0)
        backend_node_id = ev.get("backendNodeId")
        if not backend_node_id:
            raise RuntimeError(f"fileChooserOpened missing backendNodeId: {ev}")

        await cdp.send("DOM.setFileInputFiles", {"backendNodeId": backend_node_id, "files": [abs_path]})
        await asyncio.sleep(4.5)
    finally:
        await cdp.send("Page.setInterceptFileChooserDialog", {"enabled": False})


async def set_prompt_text(cdp, prompt):
    p_json = json.dumps(prompt, ensure_ascii=False)
    ok = await cdp.eval_js(f"""(() => {{
        const ed = [...document.querySelectorAll('[contenteditable="true"][role="textbox"]')].find(
            el => el.offsetParent !== null && el.getBoundingClientRect().y > 500
        );
        if (!ed) return false;
        ed.focus();
        document.execCommand('selectAll', false, null);
        document.execCommand('delete', false, null);
        const inserted = document.execCommand('insertText', false, {p_json});
        if (!inserted || !(ed.innerText || '').trim()) {{
            ed.textContent = {p_json};
            ed.dispatchEvent(new InputEvent('input', {{ bubbles: true, data: {p_json}, inputType: 'insertText' }}));
        }}
        return true;
    }})()""")
    if not ok:
        raise RuntimeError("Failed to focus or type into Flow prompt textbox.")
    await asyncio.sleep(0.6)


async def snapshot_generated_cards(cdp):
    items = await cdp.eval_js("""(() => {
        const thumbs = [...document.querySelectorAll('img[alt="生成的视频缩略图"], img[alt*="video thumbnail" i]')]
            .map(i => i.src)
            .filter(Boolean);
        return thumbs;
    })()""")
    return set(items or [])


async def download_card_via_cdp(port, cdp, thumb_src, out_path, timeout=90):
    ver = http_get_json(f"http://127.0.0.1:{port}/json/version", timeout=3)
    tmp_dir = tempfile.mkdtemp(prefix="flow_dl_")
    try:
        async with websockets.connect(ver["webSocketDebuggerUrl"], max_size=20 * 1024 * 1024) as bws:
            bcdp = CdpClient(bws)
            await bcdp.send(
                "Browser.setDownloadBehavior",
                {
                    "behavior": "allowAndName",
                    "downloadPath": tmp_dir,
                    "eventsEnabled": True,
                },
            )

            await asyncio.sleep(2.5)
            src_json = json.dumps(thumb_src)
            click_js = f"""(() => {{
                const targetSrc = {src_json};
                const img = [...document.querySelectorAll('img[alt="生成的视频缩略图"], img[alt*="video thumbnail" i]')]
                    .find(i => i.src === targetSrc) || document.querySelector('img[alt="生成的视频缩略图"], img[alt*="video thumbnail" i]');
                let dlBtn = null;
                if (img) {{
                    img.scrollIntoView({{block: 'center'}});
                    let cur = img.parentElement;
                    for (let depth = 0; cur && depth < 8; depth++, cur = cur.parentElement) {{
                        const b = cur.querySelector('button[aria-label="下载"], button[aria-label="Download"]');
                        if (b) {{ dlBtn = b; break; }}
                    }}
                }}
                if (!dlBtn) {{
                    dlBtn = document.querySelector('button[aria-label="下载"], button[aria-label="Download"]');
                }}
                if (dlBtn) {{
                    dlBtn.dispatchEvent(new MouseEvent('mouseover', {{bubbles: true}}));
                    dlBtn.click();
                    return true;
                }}
                return false;
            }})()"""
            clicked = await cdp.eval_js(click_js)
            if not clicked:
                raise RuntimeError("Could not find download button ('下载' / 'Download') for generated video card.")

            # Wait for Browser.downloadProgress state=completed or non-crdownload file in tmp_dir
            start_wait = time.time()
            retried_click = False
            deadline = start_wait + timeout
            downloaded_file = None
            while time.time() < deadline:
                # Retry click once after 12s if no file or .crdownload has appeared yet
                if not retried_click and (time.time() - start_wait) > 12 and not list(pathlib.Path(tmp_dir).glob("*")):
                    retried_click = True
                    await cdp.eval_js(click_js)
                # Drain any pending CDP download events non-blockingly
                try:
                    raw = await asyncio.wait_for(bws.recv(), timeout=0.5)
                    msg = json.loads(raw)
                    if msg.get("method") == "Browser.downloadProgress":
                        params = msg.get("params", {})
                        if params.get("state") == "completed":
                            guid = params.get("guid")
                            cand = pathlib.Path(tmp_dir) / guid if guid else None
                            if cand and cand.is_file() and cand.stat().st_size > 0:
                                downloaded_file = cand
                                break
                        elif params.get("state") == "canceled":
                            raise RuntimeError("Browser download was canceled.")
                except asyncio.TimeoutError:
                    pass

                # Also check directory directly in case event arrived earlier or without guid match
                files = [
                    f
                    for f in pathlib.Path(tmp_dir).glob("*")
                    if f.is_file() and not f.name.endswith(".crdownload") and f.stat().st_size > 0
                ]
                if files:
                    # Wait briefly to make sure write has flushed
                    await asyncio.sleep(0.5)
                    downloaded_file = max(files, key=lambda p: p.stat().st_mtime)
                    break

            if not downloaded_file:
                raise TimeoutError(f"Timed out after {timeout}s waiting for Flow MP4 download to complete.")

            out_p = pathlib.Path(out_path).resolve()
            out_p.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(downloaded_file), str(out_p))
            return out_p.stat().st_size, "video/mp4"
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)


async def generate_video(
    prompt,
    out_path,
    mode=None,
    start_frame=None,
    end_frame=None,
    refs=None,
    aspect="16:9",
    model=None,
    res="720p",
    count=1,
    project_url=None,
    new_project=False,
    port=DEFAULT_PORT,
    timeout=300,
):
    if mode is None:
        mode = "ingredients" if refs else "frames"

    target = await get_or_create_flow_target(port, project_url or FLOW_HOME_URL)

    async with websockets.connect(target["webSocketDebuggerUrl"], max_size=120 * 1024 * 1024) as ws:
        cdp = CdpClient(ws)
        await cdp.send("Page.enable")
        await cdp.send("DOM.enable")
        await cdp.send("Runtime.enable")
        await cdp.send("Network.enable")
        await cdp.send("Page.bringToFront")

        active_project_url = await ensure_in_project(cdp, project_url=project_url, new_project=new_project)
        selected_model = await configure_video_settings(
            cdp, mode=mode, aspect=aspect, model=model, res=res, count=count
        )

        # Upload frames or reference ingredients if provided
        if mode == "frames":
            if start_frame:
                await upload_media_via_picker(
                    cdp,
                    """(() => {
                        const btn = [...document.querySelectorAll('button, [role="button"]')].find(
                            e => e.offsetParent !== null && ((e.innerText || '').trim() === '开始' || (e.innerText || '').trim() === 'Start')
                        );
                        if (btn) { btn.click(); return true; }
                        return false;
                    })()""",
                    start_frame,
                )
            if end_frame:
                await upload_media_via_picker(
                    cdp,
                    """(() => {
                        const btn = [...document.querySelectorAll('button, [role="button"]')].find(
                            e => e.offsetParent !== null && ((e.innerText || '').trim() === '结束' || (e.innerText || '').trim() === 'End')
                        );
                        if (btn) { btn.click(); return true; }
                        return false;
                    })()""",
                    end_frame,
                )
        elif mode == "ingredients" and refs:
            for ref_img in refs:
                await upload_media_via_picker(
                    cdp,
                    """(() => {
                        const btn = document.querySelector('button[aria-label="在提示框中添加素材"], button[aria-label*="Add" i]');
                        if (btn && btn.offsetParent !== null) { btn.click(); return true; }
                        return false;
                    })()""",
                    ref_img,
                )

        before_thumbs = await snapshot_generated_cards(cdp)

        await set_prompt_text(cdp, prompt)

        # Click Generate button
        clicked_gen = await cdp.eval_js("""(() => {
            const btns = [...document.querySelectorAll('button[aria-label="开始生成"], button[aria-label="Generate"], button[aria-label="Create"]')]
                .filter(b => b.offsetParent !== null && !b.disabled && b.getAttribute('aria-disabled') !== 'true');
            const btn = btns.sort((a, b) => b.getBoundingClientRect().y - a.getBoundingClientRect().y)[0];
            if (btn) { btn.click(); return true; }
            return false;
        })()""")
        if not clicked_gen:
            raise RuntimeError("Generate button ('开始生成') not found or still disabled.")

        # Poll for newly rendered video thumbnail card + download button
        deadline = time.time() + timeout
        found_card = None
        while time.time() < deadline:
            await asyncio.sleep(2.0)
            candidates = await cdp.eval_js("""(() => {
                const out = [];
                for (const img of document.querySelectorAll('img[alt="生成的视频缩略图"], img[alt*="video thumbnail" i]')) {
                    if (!img.src) continue;
                    let hasDownload = false;
                    let cur = img.parentElement;
                    for (let depth = 0; cur && depth < 8; depth++, cur = cur.parentElement) {
                        if (cur.querySelector('button[aria-label="下载"], button[aria-label="Download"]')) {
                            hasDownload = true;
                            break;
                        }
                    }
                    out.push({
                        src: img.src,
                        w: img.naturalWidth || 0,
                        h: img.naturalHeight || 0,
                        hasDownload
                    });
                }
                return out;
            })()""") or []

            for c in candidates:
                if c["src"] not in before_thumbs and c["w"] > 0 and c["hasDownload"]:
                    found_card = c
                    break
            if found_card:
                break

        if not found_card:
            raise TimeoutError(f"Timed out after {timeout}s waiting for Google Flow video generation.")

        size_bytes, mime = await download_card_via_cdp(port, cdp, found_card["src"], out_path)

        return {
            "ok": True,
            "path": str(pathlib.Path(out_path).resolve()),
            "bytes": size_bytes,
            "mime": mime,
            "thumbWidth": found_card["w"],
            "thumbHeight": found_card["h"],
            "mode": mode,
            "aspect": aspect,
            "res": res,
            "model": selected_model or model or "default",
            "projectUrl": active_project_url,
        }


def main():
    parser = argparse.ArgumentParser(description="Generate videos via Google Flow CDP (Port 9223)")
    parser.add_argument("--prompt", required=True, help="Video generation prompt")
    parser.add_argument("--out", required=True, help="Output MP4 file path")
    parser.add_argument("--mode", choices=["frames", "ingredients"], default=None, help="Generation mode")
    parser.add_argument("--start-frame", default=None, help="Start frame image path (frames mode)")
    parser.add_argument("--end-frame", default=None, help="End frame image path (frames mode)")
    parser.add_argument("--ref", action="append", default=[], help="Reference image path (ingredients mode, repeatable)")
    parser.add_argument("--aspect", choices=["16:9", "9:16"], default="16:9", help="Aspect ratio")
    parser.add_argument("--model", default=None, help="Model name or substring (e.g. 'Omni 1.2 Flash', 'Veo 3.1 - Lite')")
    parser.add_argument("--res", choices=["360p", "720p"], default="720p", help="Video resolution")
    parser.add_argument("--count", type=int, choices=[1, 2, 3, 4], default=1, help="Number of outputs (default 1)")
    parser.add_argument("--project-url", default=None, help="Existing Flow project URL to reuse")
    parser.add_argument("--new-project", action="store_true", help="Create a new Flow project")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="CDP port (default 9223)")
    parser.add_argument("--timeout", type=int, default=300, help="Max seconds to wait (default 300)")
    args = parser.parse_args()

    try:
        result = asyncio.run(
            generate_video(
                prompt=args.prompt,
                out_path=args.out,
                mode=args.mode,
                start_frame=args.start_frame,
                end_frame=args.end_frame,
                refs=args.ref,
                aspect=args.aspect,
                model=args.model,
                res=args.res,
                count=args.count,
                project_url=args.project_url,
                new_project=args.new_project,
                port=args.port,
                timeout=args.timeout,
            )
        )
        print(json.dumps(result, ensure_ascii=False))
    except Exception as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False))
        sys.exit(1)


if __name__ == "__main__":
    main()
