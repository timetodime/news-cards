#!/usr/bin/env python3
"""Reel: one 9:16 short-form video per story (news AND history / fun fact runs).
Photo on top with a big headline and a game tag, a rounded info card on the seam, trailer footage underneath.

    python shorts/reel.py reels/<slug>.json [--out dist] [--manifest-dir reels-out] [--local-images DIR]

Job file (reels/<slug>.json):
    {
      "story":  {"sources": [{"name": "Outlet", "url": "short text"}]},
      "script": {"headline": "570,000 players",        # big text on the photo, 2-4 words, shown in caps
                 "tag": "Path of Exile 2",             # yellow box under the headline (usually the game)
                 "body": "Path of Exile 2 went free to play yesterday, and *570,000* people ..."},  # the card
      "photo":  "https://... official key art / screenshot for the top",
      "images": ["https://... official screenshots"],         # fallback for the bottom video
      "video":  {"steam_appid": 2694490,                      # official Steam store trailer (preferred), or
                 "url": "https://www.youtube.com/watch?v=...", # an official trailer link (publisher/platform channel)
                 "trailer": 0,                                # Steam: index or part of the trailer's name
                 "start": "0:42", "duration": 15,             # optional; without start a lively stretch is picked
                 "rights": "official-trailer",                # default for steam_appid
                 "credit": "Footage: Grinding Gear Games"},   # optional; Steam fills in the publisher
      "music": "hype",          # background music vibe: hype | epic | chill | dark | retro | fun (or a track id, or "none")
      "footage_volume": 0.15,   # optional: trailer sound level under the music (0 = mute, 1 = full when music is "none")
      "seconds": 15
    }

If the footage cannot be found or downloaded, the bottom becomes a slow pan/zoom over `images` and the reel still renders.

Outputs: <out>/<slug>/<slug>.mp4 (1080x1920 H.264+AAC, uploaded to the "reels" release by the workflow),
         <manifest-dir>/<slug>.json (manifest) and <manifest-dir>/<slug>.jpg (540x960 preview frame).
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

import clips  # noqa: E402  (yt-dlp download, ffprobe helpers, time parsing)

W, H, FPS = 1080, 1920, 30
# photo 0..820 (headline + tag on it), video 820..1920, card centred on the seam (max 640 tall)
L = {"photo_h": 820, "head_y": 232, "card_w": 820, "card_max_h": 640}
SLOT_Y = L["photo_h"]
SLOT = (W, H - SLOT_Y)
# every reel is at least 62 s (owner's monetization rule); Facebook reels max out at 90 s
DEFAULT_SECONDS, MIN_SECONDS, MAX_SECONDS = 62.0, 62.0, 90.0
# own / licensed / press-kit / creative-commons / public-domain (clips.py) + the publisher's official trailer
RIGHTS = set(clips.ALLOWED_RIGHTS) | {"official-trailer"}
RELEASE_TAG = "reels"
DEFAULT_REPO = "timetodime/news-cards"
UA = {"User-Agent": "Mozilla/5.0 (compatible; DimeReels/1.0)"}


def log(msg: str) -> None:
    print(msg, flush=True)


# ------------------------------------------------------------------ images
def fetch_images(urls: list[str], local_dir: Path | None) -> list[Path]:
    out = []
    for u in urls:
        if local_dir and not re.match(r"^https?://", u):
            p = local_dir / u if (local_dir / u).exists() else None
        else:
            import assets  # render/assets.py
            p = assets.download(u)
        log(f"  image {u[:90]} -> {'OK' if p else 'FAILED'}")
        if not p:
            continue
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


# ------------------------------------------------------------------ overlay (photo, headline, tag, card)
def mark(text: str) -> str:
    """HTML-escape, then *word* -> <em>word</em> (yellow marker)."""
    from markupsafe import escape
    return re.sub(r"\*([^*]+)\*", r"<em>\1</em>", str(escape(text or "")))


def render_overlay(job: dict, photo: Path, dst: Path) -> dict:
    from jinja2 import Environment, FileSystemLoader
    from markupsafe import Markup
    from playwright.sync_api import sync_playwright
    from config import load_brand

    b = load_brand()
    sc = job.get("script") or {}
    headline = re.sub(r"\*", "", sc.get("headline") or "")
    tag = sc.get("tag") or sc.get("kicker") or ""
    body = sc.get("body") or sc.get("cover_subtext") or ""
    n = len(headline)
    hsize = 150 if n <= 12 else 132 if n <= 18 else 116 if n <= 26 else 100
    font = lambda f: "data:font/ttf;base64," + base64.b64encode((HERE / "fonts" / f).read_bytes()).decode()
    env = Environment(loader=FileSystemLoader(str(HERE / "templates")), autoescape=True)
    html = env.get_template("reel.html").render(
        b=b, L=L, anton=font("Anton-Regular.ttf"), orbitron=font("Orbitron.ttf"), photo=data_uri(photo, (W, L["photo_h"])), headline=headline, tag=tag,
        body=Markup(mark(body)), credit=(job.get("_credit") or "").strip(), hsize=hsize, tsize=60, bsize=44)
    with sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH") or None
        browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": W, "height": H})
        page.set_content(html, wait_until="load")
        page.evaluate("document.fonts.ready")
        page.wait_for_timeout(200)
        overflow = page.evaluate("document.body.dataset.overflow") == "1"
        page.screenshot(path=str(dst), clip={"x": 0, "y": 0, "width": W, "height": H}, omit_background=True)
        browser.close()
    return {"overflow": overflow}


# ------------------------------------------------------------------ official footage
def steam_trailer(appid, pick=None) -> tuple[str, str, str]:
    """(url, trailer name, publisher) of an official trailer from the Steam store API."""
    import requests
    r = requests.get("https://store.steampowered.com/api/appdetails",
                     params={"appids": str(appid), "l": "en", "cc": "us"}, headers=UA, timeout=20)
    data = (r.json().get(str(appid)) or {}).get("data") or {}
    movies = data.get("movies") or []
    if not movies:
        raise clips.ClipError(f"Steam app {appid} has no trailers")
    m = None
    if isinstance(pick, int) and 0 <= pick < len(movies):
        m = movies[pick]
    elif isinstance(pick, str) and pick.strip():
        m = next((x for x in movies if pick.lower() in (x.get("name") or "").lower()), None)
    if m is None:
        m = next((x for x in movies if x.get("highlight")), movies[0])
    url = ((m.get("mp4") or {}).get("max") or (m.get("mp4") or {}).get("480") or m.get("hls_h264")
           or m.get("dash_h264") or (m.get("webm") or {}).get("max") or m.get("dash_av1"))
    if not url:
        raise clips.ClipError(f"Steam trailer '{m.get('name')}' has no downloadable stream")
    pub = ", ".join((data.get("publishers") or data.get("developers") or [])[:1]) or data.get("name") or "publisher"
    return url.replace("http://", "https://"), m.get("name") or "trailer", pub


def download_full(url: str, tmp: Path, cookies: str | None) -> Path:
    clips.clean_src(tmp)
    p = subprocess.run(clips.ytdlp_base(tmp, cookies) + [url], capture_output=True, text=True)
    media = clips.find_media(tmp)
    if p.returncode != 0 or not media:
        last = clips.tail(p.stderr or p.stdout)
        hint = " (YouTube blocked GitHub's server: add a YT_COOKIES secret or use steam_appid)" \
            if ("not a bot" in last.lower() or "sign in" in last.lower()) else ""
        raise clips.ClipError(f"download failed: {last}{hint}")
    return media


def pick_window(media: Path, duration: float, seconds: float) -> float:
    """Start time of the liveliest bright stretch, skipping logos at the start and end cards at the end."""
    if duration and duration <= seconds + 4:
        return 0.0  # whole trailer (looped) is needed anyway
    sw, sh, rate = 64, 36, 2
    p = subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-i", str(media), "-an",
                        "-vf", f"fps={rate},scale={sw}:{sh},format=gray", "-f", "rawvideo", "-"],
                       capture_output=True)
    fr = np.frombuffer(p.stdout, np.uint8)
    n = fr.size // (sw * sh)
    lo, hi = max(4.0, duration * 0.12), duration * 0.88 - seconds
    if n < 4 or hi <= lo:
        return max(0.0, min(duration * 0.25, duration - seconds))
    fr = fr[: n * sw * sh].reshape(n, sh, sw).astype(np.float32)
    bright = fr.mean(axis=(1, 2))
    motion = np.r_[0, np.abs(np.diff(fr, axis=0)).mean(axis=(1, 2))]
    motion = np.minimum(motion, np.percentile(motion, 90))  # hard cuts do not count as action
    score = motion * (bright > 28)
    win = int(seconds * rate)
    best, best_t = -1.0, lo
    for i in range(int(lo * rate), int(hi * rate) + 1):
        s = score[i:i + win]
        if len(s) < win:
            break
        v = float(s.mean()) - 2.0 * float((bright[i:i + win] < 20).mean())
        if v > best:
            best, best_t = v, i / rate
    return round(best_t, 2)


def get_footage(v: dict, tmp: Path, want: float, res: dict):
    """Returns (media, trim_start, seconds, has_audio, credit)."""
    rights = v.get("rights") or ("official-trailer" if v.get("steam_appid") else None)
    if rights not in RIGHTS:
        raise clips.ClipError(f"'rights' must be one of {sorted(RIGHTS)}")
    cookies = os.environ.get("YTDLP_COOKIES")
    url, credit = v.get("url"), v.get("credit")
    if v.get("steam_appid") and not url:
        url, name, pub = steam_trailer(v["steam_appid"], v.get("trailer"))
        credit = credit or f"Footage: {pub}"
        res["trailer_name"] = name
    if not url or not re.match(r"^https?://", str(url)):
        raise clips.ClipError("video needs steam_appid or an http(s) url")
    res.update(clip_url=url, rights=rights)
    dur = clips.parse_time(v.get("duration"), "duration") or want
    dur = max(MIN_SECONDS, min(MAX_SECONDS, dur))
    start = clips.parse_time(v.get("start"), "start")
    log(f"  footage {url[:100]}")
    media = download_full(url, tmp, cookies)
    meta = clips.probe(media)
    total = meta["duration"] or 0
    if total and total < 6:
        raise clips.ClipError(f"footage is only {total:.1f}s long")
    if start is None:
        start = pick_window(media, total, dur)
        res["picked_start"] = start
    if total:
        start = min(start, max(0.0, total - dur))
        if total - start < dur:  # trailer shorter than the reel: loop it
            res["footage_looped"] = True
    info = {}
    ip = tmp / "src.info.json"
    if ip.is_file():
        info = json.loads(ip.read_text() or "{}")
    if not credit:
        credit = clips.credit_line({**v, "rights": rights}, info)
    if meta["height"] and meta["height"] < 720:
        res["warnings"].append(f"low-resolution footage ({meta['width']}x{meta['height']})")
    log(f"  footage ok: {total:.0f}s long, using {start:g}-{start + dur:g}s")
    return media, start, dur, meta["has_audio"], credit


# ------------------------------------------------------------------ background music
MUSIC_DIR = HERE / "music"
MUSIC_VOLUME_FOOTAGE = 0.15   # trailer sound under the music (sound effects texture, no clashing score)


def pick_music(choice, slug: str, res: dict):
    """choice: a vibe ("hype"), a track id ("hype-2"), "none", or empty (-> hype). Returns (path, start) or None."""
    if str(choice or "").lower() in ("none", "off", "false"):
        return None
    try:
        lib = json.loads((MUSIC_DIR / "library.json").read_text())["tracks"]
    except Exception as e:
        res["warnings"].append(f"music library missing: {e}")
        return None
    want = str(choice or "hype").lower().strip()
    exact = [t for t in lib if t["id"] == want]
    pool = exact or [t for t in lib if t["vibe"] == want]
    if not pool:
        res["warnings"].append(f"unknown music '{want}', used hype")
        pool = [t for t in lib if t["vibe"] == "hype"] or lib
    import hashlib
    first = int(hashlib.sha1(slug.encode()).hexdigest(), 16) % len(pool)
    order = pool[first:] + pool[:first]
    order = [t for t in order if (MUSIC_DIR / t["file"]).is_file()]
    if not order:
        res["warnings"].append("music files missing")
        return None
    res.update(music=order[0]["id"], music_vibe=order[0]["vibe"])
    # (path, start, end, id): end trims the track's fade-out tail so crossfades never dip
    return [(MUSIC_DIR / t["file"], float(t.get("start", 0)), float(t.get("end", t.get("duration", 40))), t["id"])
            for t in order]


def music_chain(tracks, seconds: float, xfade: float = 1.5):
    """Repeat the vibe's tracks (crossfaded) until the chain covers the reel."""
    chain, total = [], 0.0
    i = 0
    while total < seconds + 1.0 and i < 12:
        t = tracks[i % len(tracks)]
        chain.append(t)
        total += max(4.0, t[2] - t[1]) - (xfade if len(chain) > 1 else 0)
        i += 1
    return chain


# ------------------------------------------------------------------ bottom video from stills
def ease(t: float) -> float:
    return t * t * (3 - 2 * t)


def stills_frames(paths: list[Path], seconds: float):
    """Yield BGR uint8 frames (SLOT size): slow push/pull/pan over each still, 0.5 s crossfades."""
    import cv2
    sw, sh = SLOT
    base_w, base_h = int(sw * 1.18), int(sh * 1.18)
    bases = [cv2.cvtColor(np.asarray(cover(Image.open(p).convert("RGB"), (base_w, base_h))), cv2.COLOR_RGB2BGR)
             for p in paths]
    total = int(round(seconds * FPS))
    nseg = max(len(bases), int(round(seconds / 6.0)))  # about 6 s per shot, cycling the screenshots
    bases = [bases[i % len(bases)] for i in range(nseg)]
    k = len(bases)
    fade = int(0.5 * FPS)
    seg = (total + fade * (k - 1)) / k
    moves = [("in", 0), ("pan", 1), ("out", 0), ("pan", -1)]

    def frame(i: int, f: float):
        kind, dx = moves[i % len(moves)]
        t = ease(min(max(f, 0.0), 1.0))
        if kind == "in":
            z, cx = 1.0 + 0.10 * t, 0.5
        elif kind == "out":
            z, cx = 1.10 - 0.10 * t, 0.5
        else:
            z, cx = 1.06, 0.5 + dx * (t - 0.5) * 0.5
        vis_w, vis_h = sw / z, sh / z
        x0, y0 = (base_w - vis_w) * cx, (base_h - vis_h) * 0.5
        M = np.float32([[z, 0, -x0 * z], [0, z, -y0 * z]])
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
def compose(overlay: Path, dst: Path, seconds: float, media: Path | None, start: float,
            has_audio: bool, stills: list[Path] | None, music=None, footage_volume: float | None = None,
            loop_footage: bool = False):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if media:
        if loop_footage:
            cmd += ["-stream_loop", "-1"]
        cmd += ["-ss", clips.num(start), "-i", str(media)]
    else:
        cmd += ["-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{SLOT[0]}x{SLOT[1]}", "-r", str(FPS), "-i", "-"]
    cmd += ["-loop", "1", "-framerate", str(FPS), "-i", str(overlay),
            "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=44100"]
    chain = music_chain(music, seconds) if music else []
    for path, mstart, mend, _ in chain:
        cmd += ["-ss", clips.num(mstart), "-t", clips.num(max(4.0, mend - mstart)), "-i", str(path)]
    fc = (f"[0:v]fps={FPS},scale={SLOT[0]}:{SLOT[1]}:force_original_aspect_ratio=increase:flags=lanczos,"
          f"crop={SLOT[0]}:{SLOT[1]},setsar=1,pad={W}:{H}:0:{SLOT_Y}:black[bg];"
          f"[bg][1:v]overlay=0:0:shortest=1,format=yuv420p[v]")
    fo = max(0.0, seconds - 1.0)
    fades = f"afade=t=in:d=0.25,afade=t=out:st={fo:.2f}:d=1.0"
    vol = footage_volume if footage_volume is not None else (MUSIC_VOLUME_FOOTAGE if music else 1.0)
    use_footage = bool(media and has_audio and vol > 0)
    if chain:
        fmt = "aresample=44100,aformat=sample_fmts=fltp:channel_layouts=stereo"
        fc += "".join(f";[{3 + j}:a:0]{fmt}[mi{j}]" for j in range(len(chain)))
        prev = "mi0"
        for j in range(1, len(chain)):
            fc += f";[{prev}][mi{j}]acrossfade=d=1.5:c1=tri:c2=tri[mx{j}]"
            prev = f"mx{j}"
        fc += f";[{prev}]atrim=0:{seconds + 0.5:.2f},asetpts=N/SR/TB[mus]"
    if music and use_footage:
        fc += (f";[mus]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo[m];"
               f"[0:a:0]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo,volume={vol:.3f}[f];"
               f"[m][f]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.89,{fades}[a]")
        amap = "[a]"
    elif music:
        fc += f";[mus]loudnorm=I=-15:TP=-1.5:LRA=11,aresample=44100,aformat=channel_layouts=stereo,{fades}[a]"
        amap = "[a]"
    elif use_footage:
        fc += (f";[0:a:0]loudnorm=I=-14:TP=-1.5:LRA=11,aresample=44100,volume={min(vol, 1.0):.3f},{fades}[a]")
        amap = "[a]"
    else:
        amap = "2:a"
    cmd += ["-filter_complex", fc, "-map", "[v]", "-map", amap, "-t", f"{seconds:.3f}",
            "-c:v", "libx264", "-preset", "veryfast", "-crf", "20", "-maxrate", "6M", "-bufsize", "12M",
            "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "160k", "-ar", "44100", "-movflags", "+faststart", str(dst)]
    if media:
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
        urls, seen = [], set()
        for u in [job.get("photo")] + list(job.get("images") or []):
            if u and u not in seen:
                seen.add(u)
                urls.append(u)
        imgs = fetch_images(urls, local)
        if not imgs:
            raise RuntimeError("no images downloaded; add working official art URLs to 'photo'/'images'")
        photo, stills = imgs[0], (imgs[1:] or imgs[:1])[:4]

        want = max(MIN_SECONDS, min(MAX_SECONDS, float(job.get("seconds") or DEFAULT_SECONDS)))
        media, start, seconds, has_audio = None, 0.0, want, False
        v = job.get("video")
        if v and (v.get("url") or v.get("steam_appid")):
            try:
                media, start, seconds, has_audio, credit = get_footage(v, tmp, want, res)
                job["_credit"] = credit
                res.update(video_source="footage", credit=credit)
            except Exception as e:  # never lose the post because of footage: fall back to stills
                res["clip_error"] = str(e)
                res["warnings"].append("footage failed, used animated screenshots instead")
                log(f"  footage FAILED -> stills: {e}")
                media, start, seconds = None, 0.0, want
        if not media:
            res["video_source"] = "stills"
            if len(stills) < 2:
                res["warnings"].append(f"only {len(stills)} screenshot(s) for the bottom video; add 2-4 different ones")
        seconds = max(MIN_SECONDS, min(MAX_SECONDS, seconds))

        log("  overlay")
        overlay = tmp / "overlay.png"
        o = render_overlay(job, photo, overlay)
        if o["overflow"]:
            res["warnings"].append("text still too long after shrinking: shorten 'headline' or 'body'")
        music = pick_music(job.get("music"), slug, res)
        log(f"  compose {seconds:g}s ({res['video_source']}, music {res.get('music', 'none')})")
        fname = f"{slug}.mp4"
        dst = outdir / fname
        fv = job.get("footage_volume")
        compose(overlay, dst, seconds, media, start, has_audio, stills, music,
                float(fv) if fv is not None else None, bool(res.get("footage_looped")))
        out = clips.probe(dst)
        preview(dst, mdir / f"{slug}.jpg", min(3.0, out["duration"] / 2))
        res.update(status="ok", file=fname, url=public_url(fname), duration=round(out["duration"], 2),
                   width=out["width"], height=out["height"], bytes=dst.stat().st_size,
                   has_audio=bool(music or (media and has_audio)), preview=f"{mdir.name}/{slug}.jpg")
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
