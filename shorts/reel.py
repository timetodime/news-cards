#!/usr/bin/env python3
"""News reel: one 9:16 short-form video per story. Photo on top, one block of info, video at the bottom.

    python shorts/reel.py reels/<slug>.json [--out dist] [--manifest-dir reels-out] [--local-images DIR]

Job file (reels/<slug>.json):
    {
      "story":  {"sources": [{"name": "Outlet", "url": "short text"}]},
      "script": {"kicker": "PATCH NOTES",
                 "headline": "Silksong's free DLC pulled in *253,000* players",   # *word* = yellow
                 "body": "2-3 short sentences with the facts that matter (<= ~260 chars)."},
      "photo":  "https://... official key art for the top (optional, default images[0])",
      "images": ["https://... official screenshots", "..."],   # used for the bottom video when there is no clip
      "video":  {"url": "https://...", "start": "0:12", "duration": 14,       # optional real footage
                 "rights": "press-kit", "credit": "Footage: Team Cherry"},    # same rights gate as clips.py
      "seconds": 15                                                           # length when there is no clip
    }

Bottom video: the job's `video` clip when it passes the rights gate and downloads; otherwise a slow pan/zoom
over the official screenshots (never fails because of a clip). The info block auto-shrinks to fit.

Outputs:
    <out>/<slug>/<slug>.mp4           1080x1920, 30 fps, H.264 + AAC (uploaded to the "reels" release by the workflow)
    <manifest-dir>/<slug>.json        status, public URL, duration, which bottom video was used, warnings
    <manifest-dir>/<slug>.jpg         540x960 preview frame
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(ROOT / "render"))
os.environ.setdefault("DATA_DIR", "/tmp/cardsdata")

import clips  # noqa: E402  (rights gate, yt-dlp download, ffprobe helpers)

W, H, FPS = 1080, 1920, 30
# layout: photo 0..660, info block 660..1112, video 1112..1720 (16:9), footer 1720..1920
L = {"photo_h": 660, "info_h": 452, "video_y": 1112, "video_h": 608, "foot_y": 1720}
SLOT = (W, L["video_h"])
BAR_H = 8
DEFAULT_SECONDS, MIN_SECONDS, MAX_SECONDS = 15.0, 8.0, 30.0
RELEASE_TAG = "reels"
DEFAULT_REPO = "timetodime/news-cards"


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ images
def fetch_images(urls: list[str], local_dir: Path | None) -> list[Path]:
    import assets  # render/assets.py (needs network; not imported for local tests)
    out = []
    for u in urls:
        p = None
        if local_dir and not re.match(r"^https?://", u):
            p = local_dir / u if (local_dir / u).exists() else None
        else:
            p = assets.download(u)
        log(f"  image {u[:90]} -> {'OK' if p else 'FAILED'}")
        if p:
            try:
                with Image.open(p) as im:
                    if min(im.size) < 360:
                        log("    (skipped: too small)")
                        continue
            except Exception:
                continue
            out.append(p)
    return out


def cover(im: Image.Image, size: tuple[int, int], focus_y: float = 0.5) -> Image.Image:
    tw, th = size
    s = max(tw / im.width, th / im.height)
    im = im.resize((max(tw, round(im.width * s)), max(th, round(im.height * s))), Image.LANCZOS)
    left = (im.width - tw) // 2
    top = int((im.height - th) * focus_y)
    return im.crop((left, top, left + tw, top + th))


def data_uri(path: Path, size: tuple[int, int]) -> str:
    im = cover(Image.open(path).convert("RGB"), size, 0.4)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=90)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


# ------------------------------------------------------------------ overlay (photo + info + footer)
def mark(text: str) -> str:
    """HTML-escape, then *word* -> <em>word</em> (yellow)."""
    from markupsafe import escape
    s = str(escape(text or ""))
    return re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)


def render_overlay(job: dict, photo: Path, dst: Path) -> dict:
    from jinja2 import Environment, FileSystemLoader
    from markupsafe import Markup
    from playwright.sync_api import sync_playwright
    from config import load_brand

    b = load_brand()
    sc = job.get("script") or {}
    headline = sc.get("headline") or ""
    body = sc.get("body") or sc.get("cover_subtext") or ""
    srcs = [s.get("name") for s in (job.get("story") or {}).get("sources", []) if s.get("name")]
    footer = sc.get("footer") or ("Sources: " + ", ".join(srcs[:3]) if srcs else "")
    credit = (job.get("_credit") or "").strip()
    if credit:
        footer = f"{credit} · {footer}" if footer else credit
    n = len(re.sub(r"\*", "", headline))
    hsize = 74 if n < 45 else 66 if n < 70 else 58
    env = Environment(loader=FileSystemLoader(str(HERE / "templates")), autoescape=True)
    html = env.get_template("reel.html").render(
        b=b, L=L, photo=data_uri(photo, (W, L["photo_h"])), kicker=sc.get("kicker") or b["kicker_default"],
        headline=Markup(mark(headline)), body=Markup(mark(body)), footer=footer, hsize=hsize, bsize=38)
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH") or None
        browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": W, "height": H})
        page.set_content(html, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(150)
        overflow = page.evaluate("document.body.dataset.overflow") == "1"
        page.screenshot(path=str(dst), clip={"x": 0, "y": 0, "width": W, "height": H})
        browser.close()
    return {"overflow": overflow, "accent": b["accent"]}


# ------------------------------------------------------------------ bottom video: stills with motion
def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def stills_frames(paths: list[Path], seconds: float):
    """Yield BGR uint8 frames (SLOT size): slow push/pull/pan over each still, 0.5 s crossfades."""
    import cv2
    sw, sh = SLOT
    base_w, base_h = int(sw * 1.18), int(sh * 1.18)
    bases = []
    for p in paths:
        im = cover(Image.open(p).convert("RGB"), (base_w, base_h))
        bases.append(cv2.cvtColor(np.asarray(im), cv2.COLOR_RGB2BGR))
    total = int(round(seconds * FPS))
    k = len(bases)
    fade = int(0.5 * FPS)
    seg = (total + fade * (k - 1)) / k  # frames per still, overlapping by `fade`
    moves = [("in", 0, 0), ("pan", 1, 0), ("out", 0, 0), ("pan", -1, 0)]

    def frame(i: int, f: float):
        kind, dx, _ = moves[i % len(moves)]
        t = ease(min(max(f, 0.0), 1.0))
        if kind == "in":
            z = 1.0 + 0.10 * t; cx = cy = 0.5
        elif kind == "out":
            z = 1.10 - 0.10 * t; cx = cy = 0.5
        else:
            z = 1.06; cx = 0.5 + dx * (t - 0.5) * 0.5; cy = 0.5
        # output pixel (x,y) samples source at (x0 + x/s, y0 + y/s), s = scale from source to output
        s = z  # 1 source px = 1 output px at z=1 (the base is 18% larger than the slot)
        vis_w, vis_h = sw / s, sh / s
        x0 = (base_w - vis_w) * cx
        y0 = (base_h - vis_h) * cy
        M = np.float32([[s, 0, -x0 * s], [0, s, -y0 * s]])
        return cv2.warpAffine(bases[i], M, (sw, sh), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REFLECT)

    starts = [round(i * (seg - fade)) for i in range(k)]
    seg_len = int(round(seg))
    for n in range(total):
        active = [i for i in range(k) if starts[i] <= n < starts[i] + seg_len] or [k - 1]
        i = active[-1]
        cur = frame(i, (n - starts[i]) / max(seg_len - 1, 1))
        if len(active) > 1:
            j = active[0]
            prev = frame(j, (n - starts[j]) / max(seg_len - 1, 1))
            a = (n - starts[i]) / fade
            cur = cv2.addWeighted(cur, a, prev, 1 - a, 0)
        yield cur


# ------------------------------------------------------------------ compose
def compose(overlay: Path, dst: Path, seconds: float, accent: str, clip_path: Path | None,
            trim, has_audio: bool, stills: list[Path] | None):
    acc = "0x" + accent.lstrip("#")
    vy, vh, fy = L["video_y"], L["video_h"], L["foot_y"]
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
           "-loop", "1", "-framerate", str(FPS), "-i", str(overlay)]
    if clip_path:
        if trim:
            cmd += ["-ss", clips.num(trim[0])]
        cmd += ["-i", str(clip_path)]
    else:
        cmd += ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{SLOT[0]}x{SLOT[1]}", "-r", str(FPS), "-i", "-"]
    cmd += ["-f", "lavfi", "-i", f"color=c={acc}:s={W}x{BAR_H}:r={FPS}",
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    slot = (f"[1:v]fps={FPS},scale={SLOT[0]}:{SLOT[1]}:force_original_aspect_ratio=increase:flags=lanczos,"
            f"crop={SLOT[0]}:{SLOT[1]},setsar=1[slot]")
    fc = (f"{slot};[0:v][slot]overlay=0:{vy}:shortest=1[a];"
          f"[a][2:v]overlay=x='-W+W*t/{seconds:.3f}':y={fy - BAR_H}:shortest=1,format=yuv420p[v]")
    amap = "1:a:0" if (clip_path and has_audio) else "3:a"
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", amap, "-t", f"{seconds:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "8M", "-bufsize", "16M",
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", str(dst)]
    if clip_path:
        p = subprocess.run(cmd, capture_output=True, text=True)
        err = p.stderr
    else:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            for fr in stills_frames(stills, seconds):
                p.stdin.write(fr.tobytes())
        except BrokenPipeError:
            pass
        p.stdin.close()
        err = p.stderr.read().decode(errors="replace")
        p.wait()
    if p.returncode != 0 or not dst.is_file():
        raise RuntimeError(f"ffmpeg failed: {clips.tail(err)}")


def preview(mp4: Path, dst: Path, at: float):
    subprocess.run(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-ss", f"{at:.2f}", "-i", str(mp4),
                    "-frames:v", "1", "-vf", "scale=540:960", "-q:v", "4", str(dst)], check=False)


def public_url(fname: str) -> str:
    base = os.environ.get("REELS_BASE_URL")
    if not base:
        repo = os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO
        base = f"https://github.com/{repo}/releases/download/{RELEASE_TAG}"
    return f"{base.rstrip('/')}/{fname}"


# ------------------------------------------------------------------ main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job")
    ap.add_argument("--out", default="dist")
    ap.add_argument("--manifest-dir", default="reels-out")
    ap.add_argument("--local-images", help="test only: resolve non-URL image names in this folder")
    a = ap.parse_args()

    job_path = Path(a.job)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", job_path.stem).strip("-")
    job = json.loads(job_path.read_text())
    local = Path(a.local_images) if a.local_images else None
    outdir = Path(a.out) / slug
    outdir.mkdir(parents=True, exist_ok=True)
    mdir = Path(a.manifest_dir)
    mdir.mkdir(parents=True, exist_ok=True)
    res: dict = {"slug": slug, "job": str(job_path), "status": "failed",
                 "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                 "spec": {"width": W, "height": H, "fps": FPS, "codec": "h264+aac"}, "warnings": []}
    tmp = Path(tempfile.mkdtemp(prefix="reel-"))
    try:
        log(f"{slug}: images")
        urls = [u for u in ([job.get("photo")] + list(job.get("images") or [])) if u]
        seen, uniq = set(), []
        for u in urls:
            if u not in seen:
                seen.add(u); uniq.append(u)
        imgs = fetch_images(uniq, local)
        if not imgs:
            raise RuntimeError("no images downloaded; add working official art URLs to 'photo'/'images'")
        photo = imgs[0]
        stills = imgs[1:] or imgs[:1]
        stills = stills[:4]

        # optional real footage, through the same rights gate as shorts/clips.py
        clip_path, trim, has_audio, seconds = None, None, False, float(job.get("seconds") or DEFAULT_SECONDS)
        v = job.get("video")
        if v and v.get("url"):
            try:
                if v.get("rights") not in clips.ALLOWED_RIGHTS:
                    raise clips.ClipError(f"'rights' must be one of {sorted(clips.ALLOWED_RIGHTS)}")
                start, end, w = clips.resolve_window(v, MAX_SECONDS)
                res["warnings"] += w
                log(f"  clip {v['url'][:90]} {start:g}-{end:g}s")
                media, trim = clips.download(v["url"], tmp, start, end, os.environ.get("YTDLP_COOKIES"))
                meta = clips.probe(media)
                avail = (trim[1] if trim else meta["duration"]) or (end - start)
                seconds = max(MIN_SECONDS, min(MAX_SECONDS, end - start, avail if avail > 1 else end - start))
                clip_path, has_audio = media, meta["has_audio"]
                info = {}
                ip = tmp / "src.info.json"
                if ip.is_file():
                    info = json.loads(ip.read_text() or "{}")
                job["_credit"] = clips.credit_line(v, info)
                res.update(video_source="clip", clip_url=v["url"], rights=v["rights"], credit=job["_credit"])
                if meta["height"] and meta["height"] < 720:
                    res["warnings"].append(f"low-resolution clip ({meta['width']}x{meta['height']})")
            except Exception as e:  # never lose the post because of a clip: fall back to stills
                res["clip_error"] = str(e)
                res["warnings"].append("clip failed, used animated screenshots instead")
                log(f"  clip FAILED -> stills: {e}")
                clip_path, trim = None, None
                seconds = float(job.get("seconds") or DEFAULT_SECONDS)
        if not clip_path:
            res["video_source"] = "stills"
            if len(stills) < 2:
                res["warnings"].append(f"only {len(stills)} screenshot(s) for the bottom video; add 2-4 different ones")
        seconds = max(MIN_SECONDS, min(MAX_SECONDS, seconds))

        log("  overlay")
        overlay = tmp / "overlay.png"
        o = render_overlay(job, photo, overlay)
        if o["overflow"]:
            res["warnings"].append("info text still too long after shrinking: shorten 'body'")
        log(f"  compose {seconds:g}s ({res['video_source']})")
        fname = f"{slug}.mp4"
        dst = outdir / fname
        compose(overlay, dst, seconds, o["accent"], clip_path, trim, has_audio, stills)
        out = clips.probe(dst)
        preview(dst, mdir / f"{slug}.jpg", min(3.0, out["duration"] / 2))
        res.update(status="ok", file=fname, url=public_url(fname), duration=round(out["duration"], 2),
                   width=out["width"], height=out["height"], bytes=dst.stat().st_size,
                   has_audio=bool(clip_path and has_audio), preview=f"{mdir.name}/{slug}.jpg")
        log(f"  ok {out['duration']:.1f}s {dst.stat().st_size / 1e6:.1f} MB -> {dst}")
    except Exception as e:
        res["error"] = f"{type(e).__name__}: {e}"
        log(f"FAILED: {res['error']}")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    (mdir / f"{slug}.json").write_text(json.dumps(res, indent=2, ensure_ascii=False) + "\n")
    log(f"manifest -> {mdir / (slug + '.json')}")
    return 0 if res["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
