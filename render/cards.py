"""4:5 (1080x1350) news cards / carousels, rendered from an HTML template with headless Chromium."""
import base64
import io
import os
import threading
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from playwright.sync_api import sync_playwright

from assets import cover_crop
from config import BASE, load_brand

_env = Environment(loader=FileSystemLoader(str(BASE / "templates")),
                   autoescape=select_autoescape(["html"]))
_lock = threading.Lock()
SIZE = (1080, 1350)


def _data_uri(path: Path) -> str:
    im = cover_crop(path, SIZE)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode()


def _h1_size(text: str) -> int:
    n = len(text)
    return 104 if n < 40 else 90 if n < 70 else 76 if n < 100 else 64


def _h2_size(text: str) -> int:
    n = len(text)
    return 80 if n < 30 else 68 if n < 55 else 58


def render_carousel(script: dict, story: dict, images: list[Path], out_dir: Path, stem: str) -> list[Path]:
    """Cover + content slides + sources slide. Returns PNG paths."""
    b = load_brand()
    kicker = script.get("kicker") or b["kicker_default"]
    slides = script.get("slides") or []
    total = len(slides) + 2  # cover + slides + sources
    pages = []

    cover_bg = _data_uri(images[0])
    pages.append(("cover", dict(
        kind="cover", b=b, kicker=kicker, headline=script["headline"],
        body=script.get("cover_subtext", ""), bg=cover_bg, hsize=_h1_size(script["headline"]),
        h2size=72, idx=0, total=total)))
    for i, s in enumerate(slides, start=1):
        bg = _data_uri(images[i % len(images)])
        pages.append((f"s{i}", dict(
            kind="body", b=b, kicker=kicker, headline=s["headline"], body=s.get("body", ""),
            bg=bg, h2size=_h2_size(s["headline"]), hsize=90, idx=i, total=total)))
    pages.append(("src", dict(
        kind="sources", b=b, bg=cover_bg, sources=story.get("sources", [])[:4],
        h2size=72, hsize=90, idx=total - 1, total=total)))

    tpl = _env.get_template("card.html")
    paths = []
    with _lock, sync_playwright() as p:
        exe = os.environ.get("CHROME_PATH") or None
        browser = p.chromium.launch(executable_path=exe, args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": SIZE[0], "height": SIZE[1]})
        for n, (name, ctx) in enumerate(pages):
            page.set_content(tpl.render(**ctx), wait_until="load")
            page.evaluate("document.fonts.ready")
            out = out_dir / f"{stem}_card{n + 1}.png"
            page.screenshot(path=str(out), clip={"x": 0, "y": 0, "width": SIZE[0], "height": SIZE[1]})
            paths.append(out)
        browser.close()
    return paths
