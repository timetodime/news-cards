#!/usr/bin/env python3
"""Dime Shorts: pull a clip with yt-dlp, trim it, and render a 9:16 short-form MP4.

    python shorts/clips.py videos/<slug>.json [--out dist] [--manifest-dir clips] [--dry-run]

Job file (videos/<slug>.json):
    {
      "mode": "fit",                # optional default: "fit" (blurred backdrop) or "crop" (fill the frame)
      "max_seconds": 59,            # optional cap per clip (default 59, hard max 180)
      "clips": [
        {
          "url": "https://...",     # anything yt-dlp supports (YouTube, direct .mp4, ...)
          "start": "0:42",          # seconds, mm:ss or hh:mm:ss (default 0)
          "end": "0:58",            # OR "duration": 16   (default duration: 30s)
          "rights": "creative-commons",   # REQUIRED: own | licensed | press-kit | creative-commons | public-domain
          "credit": "optional text",      # optional override for the credit line
          "mode": "crop",           # optional per-clip override
          "focus": 0.5              # optional, crop mode only: 0 = left edge ... 1 = right edge
        }
      ]
    }

Outputs:
    <out>/<slug>/<slug>-clipN.mp4   1080x1920, 30 fps, H.264 + AAC (uploaded to the "clips" release by the workflow)
    <manifest-dir>/<slug>.json      status, public URL, credit, rights and warnings for every clip

Exit code is 0 when at least one clip rendered, 1 otherwise (the manifest is written either way).
"""
from __future__ import annotations

import argparse
import datetime as dt
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

W, H, FPS = 1080, 1920, 30
DEFAULT_DURATION = 30.0
DEFAULT_MAX_SECONDS = 59.0
HARD_MAX_SECONDS = 180.0
MIN_SECONDS = 3.0
ALLOWED_RIGHTS = {"own", "licensed", "press-kit", "creative-commons", "public-domain"}
DEFAULT_REPO = "timetodime/news-cards"
RELEASE_TAG = "clips"
FORMAT = "bv*[height<=1080]+ba/b[height<=1080]/bv*+ba/b"

# yt-dlp failures where a second attempt cannot help.
HARD_FAIL = (
    "not a bot", "sign in to confirm", "private video", "video unavailable", "http error 403",
    "http error 404", "unsupported url", "members-only", "this video is not available",
    "age-restricted", "copyright",
)


class ClipError(Exception):
    pass


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- parsing
def parse_time(value, field: str):
    """Seconds, 'ss', 'mm:ss' or 'hh:mm:ss' -> float seconds. None stays None."""
    if value is None:
        return None
    if isinstance(value, bool):
        raise ClipError(f"{field}: not a time")
    if isinstance(value, (int, float)):
        t = float(value)
    else:
        s = str(value).strip()
        parts = s.split(":")
        if not 1 <= len(parts) <= 3 or not all(re.fullmatch(r"\d+(\.\d+)?", p) for p in parts):
            raise ClipError(f"{field}: '{value}' is not a time (use seconds, mm:ss or hh:mm:ss)")
        t = 0.0
        for p in parts:
            t = t * 60 + float(p)
    if t < 0:
        raise ClipError(f"{field}: must not be negative")
    return t


def resolve_window(clip: dict, max_seconds: float):
    """Return (start, end, warnings)."""
    warnings: list[str] = []
    start = parse_time(clip.get("start"), "start") or 0.0
    end = parse_time(clip.get("end"), "end")
    dur = parse_time(clip.get("duration"), "duration")
    if end is not None and dur is not None:
        raise ClipError("give either 'end' or 'duration', not both")
    if end is None:
        end = start + (DEFAULT_DURATION if dur is None else dur)
    if end <= start:
        raise ClipError("end must be after start")
    if end - start < MIN_SECONDS:
        raise ClipError(f"clip is shorter than {MIN_SECONDS:.0f}s")
    if end - start > max_seconds:
        warnings.append(f"clamped to max_seconds={max_seconds:g}")
        end = start + max_seconds
    return start, end, warnings


def num(t: float) -> str:
    return str(int(t)) if float(t).is_integer() else f"{t:.3f}".rstrip("0").rstrip(".")


# ---------------------------------------------------------------- yt-dlp
_help_cache: str | None = None


def ytdlp_supports(flag: str) -> bool:
    global _help_cache
    if _help_cache is None:
        p = subprocess.run([sys.executable, "-m", "yt_dlp", "--help"], capture_output=True, text=True)
        _help_cache = p.stdout or ""
    return flag in _help_cache


def ytdlp_base(tmp: Path, cookies: str | None) -> list[str]:
    cmd = [
        sys.executable, "-m", "yt_dlp",
        "--ignore-config", "--no-playlist", "--no-warnings", "--no-progress", "--restrict-filenames",
        "--retries", "3", "--socket-timeout", "30", "--max-filesize", "800M",
        "-f", FORMAT, "--merge-output-format", "mkv", "--write-info-json",
        "-o", str(tmp / "src.%(ext)s"),
    ]
    # YouTube needs a JavaScript runtime for its player challenges; the Actions runner ships Node.
    if ytdlp_supports("--js-runtimes") and shutil.which("node"):
        cmd += ["--js-runtimes", "node"]
    if cookies and Path(cookies).is_file():
        cmd += ["--cookies", cookies]
    return cmd


def find_media(tmp: Path) -> Path | None:
    files = [Path(p) for p in glob.glob(str(tmp / "src.*"))
             if not p.endswith((".info.json", ".part", ".ytdl", ".temp"))]
    files = [p for p in files if p.is_file() and p.stat().st_size > 1000]
    return max(files, key=lambda p: p.stat().st_size) if files else None


def clean_src(tmp: Path) -> None:
    for p in glob.glob(str(tmp / "src.*")):
        try:
            os.remove(p)
        except OSError:
            pass


def tail(text: str, n: int = 6, limit: int = 700) -> str:
    lines = [ln for ln in (text or "").strip().splitlines() if ln.strip()]
    return " | ".join(lines[-n:])[-limit:]


def download(url: str, tmp: Path, start: float, end: float, cookies: str | None):
    """Download just the wanted window; fall back to the full video if sectioned download fails.
    Returns (path, trim) where trim is None (already cut) or (start, length) for ffmpeg to cut."""
    base = ytdlp_base(tmp, cookies)
    attempts = [
        ("section", base + ["--download-sections", f"*{num(start)}-{num(end)}", "--force-keyframes-at-cuts", url], None),
        ("full", base + [url], (start, end - start)),
    ]
    last = ""
    for name, cmd, trim in attempts:
        clean_src(tmp)
        log(f"    yt-dlp ({name} download)")
        p = subprocess.run(cmd, capture_output=True, text=True)
        media = find_media(tmp)
        if p.returncode == 0 and media:
            return media, trim
        last = tail(p.stderr or p.stdout)
        if any(k in last.lower() for k in HARD_FAIL):
            break
    hint = ""
    low = last.lower()
    if "not a bot" in low or "sign in to confirm" in low:
        hint = " (YouTube blocked this machine; add a YT_COOKIES secret or use a source that is not blocked)"
    raise ClipError(f"download failed: {last}{hint}")


# ---------------------------------------------------------------- ffmpeg
def probe(path: Path) -> dict:
    p = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,width,height:format=duration", "-of", "json", str(path)],
        capture_output=True, text=True)
    if p.returncode != 0:
        raise ClipError(f"ffprobe failed: {tail(p.stderr)}")
    data = json.loads(p.stdout or "{}")
    video = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    if not video:
        raise ClipError("source has no video stream")
    return {
        "width": int(video.get("width") or 0),
        "height": int(video.get("height") or 0),
        "duration": float(data.get("format", {}).get("duration") or 0),
        "has_audio": any(s.get("codec_type") == "audio" for s in data.get("streams", [])),
    }


def video_filter(mode: str, focus: float) -> str:
    if mode == "crop":
        return (f"[0:v]fps={FPS},scale={W}:{H}:force_original_aspect_ratio=increase:flags=lanczos,"
                f"crop={W}:{H}:(iw-{W})*{focus:.3f}:(ih-{H})*0.5,setsar=1,format=yuv420p[v]")
    # fit: whole frame centred over a darkened, blurred copy of itself
    return (f"[0:v]fps={FPS},split=2[a][b];"
            f"[a]scale=108:192:force_original_aspect_ratio=increase,crop=108:192,boxblur=3:2,"
            f"scale={W}:{H}:flags=bilinear,eq=brightness=-0.12:saturation=1.1[bg];"
            f"[b]scale={W}:{H}:force_original_aspect_ratio=decrease:flags=lanczos,setsar=1[fg];"
            f"[bg][fg]overlay=(W-w)/2:(H-h)/2:format=auto,format=yuv420p[v]")


def render_vertical(src: Path, dst: Path, mode: str, focus: float, trim):
    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    if trim:
        cmd += ["-ss", num(trim[0])]
    cmd += ["-i", str(src)]
    if trim:
        cmd += ["-t", num(trim[1])]
    cmd += [
        "-filter_complex", video_filter(mode, focus), "-map", "[v]", "-map", "0:a:0?",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", "21", "-maxrate", "8M", "-bufsize", "16M",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-movflags", "+faststart", str(dst),
    ]
    p = subprocess.run(cmd, capture_output=True, text=True)
    if p.returncode != 0 or not dst.is_file():
        raise ClipError(f"ffmpeg failed: {tail(p.stderr)}")


# ---------------------------------------------------------------- one clip
def public_url(fname: str) -> str:
    base = os.environ.get("CLIPS_BASE_URL")
    if not base:
        repo = os.environ.get("GITHUB_REPOSITORY") or DEFAULT_REPO
        base = f"https://github.com/{repo}/releases/download/{RELEASE_TAG}"
    return f"{base.rstrip('/')}/{fname}"


def credit_line(clip: dict, info: dict) -> str:
    if clip.get("credit"):
        return str(clip["credit"])
    who = info.get("uploader") or info.get("channel") or info.get("extractor_key") or "the original creator"
    title = info.get("title")
    if clip.get("rights") == "creative-commons":
        lic = info.get("license") or "CC"
        return f"{title} by {who} ({lic})" if title else f"Video by {who} ({lic})"
    return f"Video: {who}"


def process_clip(i: int, clip: dict, job: dict, slug: str, outdir: Path, cookies: str | None, dry: bool) -> dict:
    res: dict = {"index": i, "status": "failed", "source_url": clip.get("url")}
    try:
        url = str(clip.get("url") or "").strip()
        if not re.match(r"^https?://", url):
            raise ClipError("url must start with http:// or https://")
        rights = clip.get("rights")
        if rights not in ALLOWED_RIGHTS:
            raise ClipError(
                f"'rights' is required and must be one of {sorted(ALLOWED_RIGHTS)} "
                "(only render footage you own or have permission to use)")
        max_seconds = min(float(job.get("max_seconds") or DEFAULT_MAX_SECONDS), HARD_MAX_SECONDS)
        start, end, warnings = resolve_window(clip, max_seconds)
        mode = clip.get("mode") or job.get("mode") or "fit"
        if mode not in ("fit", "crop"):
            raise ClipError("mode must be 'fit' or 'crop'")
        focus = min(max(float(clip.get("focus", 0.5)), 0.0), 1.0)
        res.update(rights=rights, start=start, end=end, mode=mode)

        fname = f"{slug}-clip{i}.mp4"
        if dry:
            log(f"  clip {i}: {url}  {num(start)}-{num(end)}s  mode={mode}  rights={rights}  -> {fname}")
            res["status"] = "dry-run"
            return res

        tmp = Path(tempfile.mkdtemp(prefix="clip-"))
        try:
            media, trim = download(url, tmp, start, end, cookies)
            info: dict = {}
            info_path = tmp / "src.info.json"
            if info_path.is_file():
                info = json.loads(info_path.read_text() or "{}")
            meta = probe(media)
            if meta["height"] and meta["height"] < 720:
                warnings.append(f"low-resolution source ({meta['width']}x{meta['height']}), will look soft at 1080x1920")
            if abs(meta["width"] / max(meta["height"], 1) - 9 / 16) < 0.02:
                mode = "crop"  # already portrait: no backdrop needed
            dst = outdir / fname
            try:
                render_vertical(media, dst, mode, focus, trim)
                try:
                    out = probe(dst)
                except ClipError:
                    out = {"duration": 0.0}
                if out["duration"] < MIN_SECONDS:
                    raise ClipError(
                        f"rendered clip is only {out['duration']:.1f}s (is 'start' past the end of the video?)")
            except Exception:
                dst.unlink(missing_ok=True)  # never leave a broken file for the release upload
                raise
            expected = end - start
            if out["duration"] < expected - 1.5:
                warnings.append(f"shorter than requested ({out['duration']:.1f}s of {expected:g}s): source ended early")
            if not meta["has_audio"]:
                warnings.append("source has no audio track")
            res.update(
                status="ok", file=fname, url=public_url(fname), mode=mode,
                title=info.get("title"), uploader=info.get("uploader") or info.get("channel"),
                source_page=info.get("webpage_url") or url, license=info.get("license"),
                credit=credit_line(clip, info), duration=round(out["duration"], 2),
                width=out["width"], height=out["height"], bytes=dst.stat().st_size,
                source_height=meta["height"], warnings=warnings,
            )
            log(f"  clip {i}: ok  {out['duration']:.1f}s  {dst.stat().st_size / 1e6:.1f} MB  {fname}")
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
    except ClipError as e:
        res["error"] = str(e)
        log(f"  clip {i}: FAILED  {e}")
    except Exception as e:  # never let one clip take down the manifest
        res["error"] = f"{type(e).__name__}: {e}"
        log(f"  clip {i}: FAILED  {res['error']}")
    return res


# ---------------------------------------------------------------- main
def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("job", help="videos/<slug>.json")
    ap.add_argument("--out", default="dist", help="where rendered MP4s go (default dist)")
    ap.add_argument("--manifest-dir", default="clips", help="where the manifest JSON goes (default clips)")
    ap.add_argument("--dry-run", action="store_true", help="validate the job and print the plan only")
    args = ap.parse_args()

    job_path = Path(args.job)
    slug = re.sub(r"[^A-Za-z0-9._-]+", "-", job_path.stem).strip("-")
    try:
        job = json.loads(job_path.read_text())
    except (OSError, json.JSONDecodeError) as e:
        log(f"ERROR: cannot read job {job_path}: {e}")
        return 2
    clips = job.get("clips")
    if not isinstance(clips, list) or not clips:
        log("ERROR: job needs a non-empty 'clips' list")
        return 2
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            log(f"ERROR: {tool} not found on PATH")
            return 2

    outdir = Path(args.out) / slug
    if not args.dry_run:
        outdir.mkdir(parents=True, exist_ok=True)
    cookies = os.environ.get("YTDLP_COOKIES")
    log(f"{slug}: {len(clips)} clip(s)")
    results = [process_clip(i, c, job, slug, outdir, cookies, args.dry_run) for i, c in enumerate(clips, 1)]

    ok = [r for r in results if r["status"] == "ok"]
    if args.dry_run:
        return 0 if all(r["status"] == "dry-run" for r in results) else 1
    manifest = {
        "slug": slug,
        "job": str(job_path),
        "generated_at": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "spec": {"width": W, "height": H, "fps": FPS, "codec": "h264+aac"},
        "ok": len(ok),
        "failed": len(results) - len(ok),
        "clips": results,
    }
    mdir = Path(args.manifest_dir)
    mdir.mkdir(parents=True, exist_ok=True)
    (mdir / f"{slug}.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n")
    log(f"manifest -> {mdir / (slug + '.json')}  ({len(ok)} ok, {len(results) - len(ok)} failed)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
