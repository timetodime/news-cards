"""Image sourcing for cards and videos.

Policy (ASSET_POLICY env):
  steam_then_gradient  (default) official Steam store art for the game, then generated gradient
  steam_then_og        as above, but falls back to the og:image of the story's source page
                       (publisher-owned art: only enable if you are comfortable with that)
  provided_only        only images passed in the request, then gradient
"""
import hashlib
import os
import random
import re
from pathlib import Path

import requests
from PIL import Image, ImageDraw, ImageFilter

from config import CACHE, load_brand

UA = {"User-Agent": "Mozilla/5.0 (compatible; NewsAutopilot/1.0)"}
MAX_BYTES = 15 * 1024 * 1024


def _hex(c: str):
    c = c.lstrip("#")
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def download(url: str) -> Path | None:
    """Return a local path for a URL or local file path; None on failure."""
    if not url:
        return None
    if not re.match(r"^https?://", url):
        p = Path(url)
        return p if p.exists() else None
    key = hashlib.sha1(url.encode()).hexdigest()[:16]
    dest = CACHE / f"{key}.img"
    if dest.exists() and dest.stat().st_size > 1000:
        return dest
    try:
        r = requests.get(url, headers=UA, timeout=20, stream=True)
        r.raise_for_status()
        size = 0
        with open(dest, "wb") as f:
            for chunk in r.iter_content(65536):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise ValueError("image too large")
                f.write(chunk)
        Image.open(dest).verify()
        return dest
    except Exception:
        dest.unlink(missing_ok=True)
        return None


def steam_images(game: str, limit: int = 5) -> list[str]:
    """Official store art (header + screenshots) from the public Steam store API."""
    if not game:
        return []
    try:
        s = requests.get(
            "https://store.steampowered.com/api/storesearch/",
            params={"term": game, "cc": "us", "l": "en"},
            headers=UA, timeout=15,
        ).json()
        items = s.get("items") or []
        if not items:
            return []
        appid = items[0]["id"]
        d = requests.get(
            "https://store.steampowered.com/api/appdetails",
            params={"appids": appid, "l": "en"}, headers=UA, timeout=15,
        ).json()
        data = d.get(str(appid), {}).get("data", {})
        urls = []
        # screenshots look better full-bleed than the header capsule
        for sc in data.get("screenshots", [])[:limit]:
            urls.append(sc.get("path_full") or sc.get("path_thumbnail"))
        if data.get("header_image"):
            urls.append(data["header_image"])
        return [u for u in urls if u][:limit]
    except Exception:
        return []


def og_image(page_url: str) -> str | None:
    try:
        html = requests.get(page_url, headers=UA, timeout=15).text[:200_000]
        m = re.search(r'<meta[^>]+property=["\']og:image["\'][^>]+content=["\']([^"\']+)', html, re.I) \
            or re.search(r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:image["\']', html, re.I)
        return m.group(1) if m else None
    except Exception:
        return None


def gradient_image(seed: str, size=(1080, 1920)) -> Path:
    """Brand-coloured abstract background, used when no art is available."""
    brand = load_brand()
    rnd = random.Random(seed)
    a, b = _hex(brand["bg_dark"]), _hex(brand["bg_mid"])
    acc = _hex(brand["accent"])
    w, h = size
    img = Image.new("RGB", size, a)
    px = ImageDraw.Draw(img)
    for y in range(h):
        t = y / h
        px.line([(0, y), (w, y)], fill=tuple(int(a[i] * (1 - t) + b[i] * t) for i in range(3)))
    glow = Image.new("RGB", size, (0, 0, 0))
    gd = ImageDraw.Draw(glow)
    for _ in range(3):
        cx, cy, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(250, 500)
        gd.ellipse([cx - r, cy - r, cx + r, cy + r], fill=tuple(int(c * 0.35) for c in acc))
    glow = glow.filter(ImageFilter.GaussianBlur(160))
    img = Image.blend(img, Image.composite(glow, img, glow.convert("L")), 0.55)
    out = CACHE / f"grad_{hashlib.sha1(seed.encode()).hexdigest()[:10]}_{w}x{h}.jpg"
    img.save(out, quality=90)
    return out


def gather(story: dict, want: int = 6) -> list[Path]:
    """Collect up to `want` local image paths for a story."""
    policy = os.environ.get("ASSET_POLICY", "steam_then_gradient")
    urls = list(story.get("image_urls") or [])
    if policy != "provided_only":
        urls += steam_images(story.get("game", ""), limit=want)
    if policy == "steam_then_og" and len(urls) < 2:
        for s in story.get("sources", []):
            u = og_image(s.get("url", ""))
            if u:
                urls.append(u)
                break
    paths, seen = [], set()
    for u in urls:
        p = download(u)
        if p and str(p) not in seen:
            try:
                with Image.open(p) as im:
                    if min(im.size) < 400:
                        continue
            except Exception:
                continue
            seen.add(str(p))
            paths.append(p)
        if len(paths) >= want:
            break
    if not paths:
        seed = story.get("headline", "news")
        paths = [gradient_image(seed + str(i)) for i in range(3)]
    return paths


def cover_crop(src: Path, size: tuple[int, int]) -> Image.Image:
    im = Image.open(src).convert("RGB")
    tw, th = size
    scale = max(tw / im.width, th / im.height)
    im = im.resize((int(im.width * scale) + 1, int(im.height * scale) + 1), Image.LANCZOS)
    left, top = (im.width - tw) // 2, (im.height - th) // 2
    return im.crop((left, top, left + tw, top + th))
