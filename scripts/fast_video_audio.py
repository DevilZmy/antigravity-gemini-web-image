#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Fast Audio-First Video Analyzer Helper & Persistent Toggle
- Bilibili URL: fetches metadata (title/owner/tags/desc) + lightweight M4A audio (direct, bypassing proxy).
- Local video/audio: returns audio path directly or extracts M4A via ffmpeg in <1s.
- Keyframe mode (--frame HH:MM:SS): extracts a single JPEG frame for visual-only chart inspection.
- Persistent toggle (--toggle status|on|off|flip): controls default audio-first routing via
  %LOCALAPPDATA%/GeminiWebCDP/fast_video_audio.json (Windows) or ~/.cache/GeminiWebCDP/fast_video_audio.json.
"""

import argparse
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

AUDIO_EXTS = {
    ".m4a", ".mp3", ".wav", ".wma", ".aac", ".ogg", ".amr", ".flac", ".aiff", ".ac3"
}

_DIRECT_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def default_profile_dir() -> str:
    env_dir = os.environ.get("GEMINI_CDP_PROFILE")
    if env_dir:
        return os.path.expanduser(env_dir)
    if platform.system() == "Windows":
        return os.path.expandvars(r"%LOCALAPPDATA%\GeminiWebCDP")
    return os.path.expanduser("~/.cache/GeminiWebCDP")


def toggle_state_path() -> pathlib.Path:
    return pathlib.Path(default_profile_dir()) / "fast_video_audio.json"


def read_toggle_state() -> dict:
    p = toggle_state_path()
    if not p.is_file():
        return {"enabled": False, "path": str(p)}
    try:
        data = json.loads(p.read_text("utf-8"))
        return {"enabled": bool(data.get("enabled", False)), "path": str(p)}
    except Exception:
        return {"enabled": False, "path": str(p)}


def write_toggle_state(enabled: bool) -> dict:
    p = toggle_state_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    payload = {"enabled": bool(enabled), "updatedAt": time.strftime("%Y-%m-%dT%H:%M:%S")}
    p.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"ok": True, "enabled": bool(enabled), "path": str(p)}


def find_ffmpeg() -> str:
    found = shutil.which("ffmpeg")
    if found:
        return found
    for c in (
        r"E:\AI\tools\ffmpeg-9.0.2-essentials_build\bin\ffmpeg.EXE",
        r"C:\ffmpeg\bin\ffmpeg.exe",
    ):
        if os.path.exists(c):
            return c
    raise FileNotFoundError("ffmpeg not found in PATH or default locations.")


def extract_bvid(url_or_bv: str) -> str:
    m = re.search(r"(BV[0-9A-Za-z]{10})", url_or_bv)
    if not m:
        raise ValueError(f"Could not extract Bilibili BV id from: {url_or_bv}")
    return m.group(1)


def fetch_bilibili(url_or_bv: str, out_dir: str, keep_video: bool = False) -> dict:
    bvid = extract_bvid(url_or_bv)
    os.makedirs(out_dir, exist_ok=True)
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36",
        "Referer": f"https://www.bilibili.com/video/{bvid}",
    }

    def get_json(url: str) -> dict:
        req = urllib.request.Request(url, headers=headers)
        with _DIRECT_OPENER.open(req, timeout=15) as r:
            return json.loads(r.read().decode("utf-8"))

    def download(url: str, dst: str) -> None:
        req = urllib.request.Request(url, headers=headers)
        with _DIRECT_OPENER.open(req, timeout=60) as r, open(dst, "wb") as f:
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)

    t0 = time.time()
    view = get_json(f"https://api.bilibili.com/x/web-interface/view?bvid={bvid}")["data"]
    cid = view["cid"]
    tags = []
    try:
        tag_data = get_json(f"https://api.bilibili.com/x/tag/archive/tags?bvid={bvid}").get("data") or []
        tags = [t["tag_name"] for t in tag_data if t.get("tag_name")]
    except Exception:
        pass

    meta = {
        "bvid": bvid,
        "title": view.get("title", ""),
        "owner": view.get("owner", {}).get("name", ""),
        "duration_sec": view.get("duration", 0),
        "stat": {k: view.get("stat", {}).get(k) for k in ("view", "like", "coin", "favorite", "reply", "share")},
        "tags": tags,
        "desc": (view.get("desc") or "").strip(),
    }

    meta_path = os.path.join(out_dir, f"{bvid}_meta.json")
    with open(meta_path, "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, indent=2)

    out_m4a = os.path.join(out_dir, f"{bvid}.m4a")
    video_path = None
    ffmpeg = find_ffmpeg()

    if not keep_video:
        try:
            pu = get_json(
                f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=32&fnval=16"
            )["data"]
            audios = pu.get("dash", {}).get("audio") or []
            if audios:
                audios_sorted = sorted(audios, key=lambda x: x.get("bandwidth", 0))
                raw_m4s = os.path.join(out_dir, f"{bvid}_raw.m4s")
                download(audios_sorted[0]["baseUrl"], raw_m4s)
                subprocess.run(
                    [ffmpeg, "-y", "-i", raw_m4s, "-vn", "-c:a", "copy", out_m4a],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                os.remove(raw_m4s)
                return {
                    "audio_path": os.path.abspath(out_m4a),
                    "audio_mb": round(os.path.getsize(out_m4a) / 1024 / 1024, 2),
                    "meta_path": os.path.abspath(meta_path),
                    "elapsed_sec": round(time.time() - t0, 1),
                    "meta": meta,
                }
        except Exception:
            pass

    pu = get_json(
        f"https://api.bilibili.com/x/player/playurl?bvid={bvid}&cid={cid}&qn=16&fnval=1&platform=html5"
    )["data"]
    tmp_mp4 = os.path.join(out_dir, f"{bvid}.mp4")
    download(pu["durl"][0]["url"], tmp_mp4)
    subprocess.run(
        [ffmpeg, "-y", "-i", tmp_mp4, "-vn", "-c:a", "copy", out_m4a],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    if keep_video:
        video_path = os.path.abspath(tmp_mp4)
    else:
        os.remove(tmp_mp4)

    res = {
        "audio_path": os.path.abspath(out_m4a),
        "audio_mb": round(os.path.getsize(out_m4a) / 1024 / 1024, 2),
        "meta_path": os.path.abspath(meta_path),
        "elapsed_sec": round(time.time() - t0, 1),
        "meta": meta,
    }
    if video_path:
        res["video_path"] = video_path
    return res


def extract_local_audio(file_path: str, out_dir: str) -> dict:
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")
    ext = os.path.splitext(file_path)[1].lower()
    if ext in AUDIO_EXTS:
        return {
            "audio_path": os.path.abspath(file_path),
            "audio_mb": round(os.path.getsize(file_path) / 1024 / 1024, 2),
            "elapsed_sec": 0.0,
        }

    t0 = time.time()
    os.makedirs(out_dir, exist_ok=True)
    ffmpeg = find_ffmpeg()
    base = os.path.splitext(os.path.basename(file_path))[0]
    out_m4a = os.path.join(out_dir, f"{base}.m4a")
    try:
        subprocess.run(
            [ffmpeg, "-y", "-i", file_path, "-vn", "-c:a", "copy", out_m4a],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except subprocess.CalledProcessError:
        subprocess.run(
            [ffmpeg, "-y", "-i", file_path, "-vn", "-c:a", "aac", "-b:a", "96k", out_m4a],
            check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    return {
        "audio_path": os.path.abspath(out_m4a),
        "audio_mb": round(os.path.getsize(out_m4a) / 1024 / 1024, 2),
        "elapsed_sec": round(time.time() - t0, 1),
    }


def extract_frame(video_path: str, timestamp: str, out_img: str) -> dict:
    if not os.path.exists(video_path):
        raise FileNotFoundError(f"Video not found: {video_path}")
    os.makedirs(os.path.dirname(os.path.abspath(out_img)), exist_ok=True)
    ffmpeg = find_ffmpeg()
    subprocess.run(
        [ffmpeg, "-y", "-ss", timestamp, "-i", video_path, "-vframes", "1", "-q:v", "2", out_img],
        check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    return {"frame_path": os.path.abspath(out_img), "timestamp": timestamp}


def main() -> None:
    parser = argparse.ArgumentParser(description="Audio-first video fetcher, keyframe extractor & persistent toggle")
    parser.add_argument("--toggle", choices=["status", "on", "off", "flip"], help="Inspect or switch audio-first video mode")
    parser.add_argument("--url", help="Bilibili video URL or BV id")
    parser.add_argument("--file", help="Local video or audio file path")
    parser.add_argument("--out-dir", default=tempfile.gettempdir(), help="Output directory for extracted M4A/meta")
    parser.add_argument("--keep-video", action="store_true", help="Also keep low-res MP4 (for optional keyframe extraction)")
    parser.add_argument("--frame", help="Extract a single keyframe at timestamp (e.g. 03:45 or 225) from --file")
    parser.add_argument("--out", help="Output image path when using --frame")
    args = parser.parse_args()

    if args.toggle:
        if args.toggle == "status":
            print(json.dumps(read_toggle_state(), ensure_ascii=False))
        elif args.toggle == "on":
            print(json.dumps(write_toggle_state(True), ensure_ascii=False))
        elif args.toggle == "off":
            print(json.dumps(write_toggle_state(False), ensure_ascii=False))
        elif args.toggle == "flip":
            cur = read_toggle_state()["enabled"]
            print(json.dumps(write_toggle_state(not cur), ensure_ascii=False))
        return

    if args.frame:
        if not args.file:
            parser.error("--frame requires --file <video_path>")
        out_img = args.out or os.path.join(args.out_dir, f"frame_{args.frame.replace(':', '_')}.jpg")
        result = extract_frame(args.file, args.frame, out_img)
    elif args.url:
        result = fetch_bilibili(args.url, args.out_dir, keep_video=args.keep_video)
    elif args.file:
        result = extract_local_audio(args.file, args.out_dir)
    else:
        parser.error("Provide --toggle, --url, or --file")

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
