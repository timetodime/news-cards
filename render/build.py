"""Render a carousel from jobs/<slug>.json -> cards/<slug>/cardN.png
Job JSON: {"story": {...sources...}, "script": {...headline/slides...}, "images": ["https://..."]}"""
import json, os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
os.environ.setdefault("DATA_DIR", "/tmp/cardsdata")
import assets, cards

job_path = Path(sys.argv[1]); slug = job_path.stem
job = json.loads(job_path.read_text())
imgs = []
for u in job.get("images", []):
    p = assets.download(u)
    print("download", u[:90], "->", "OK" if p else "FAILED")
    if p: imgs.append(p)
if not imgs:
    # Never ship plain gradient cards: every card needs a real photo background.
    sys.exit(f"ERROR: no images downloaded for {slug}; add working official art URLs to job 'images'")
out = Path("cards") / slug; out.mkdir(parents=True, exist_ok=True)
paths = cards.render_carousel(job["script"], job["story"], imgs, out, "tmp")
for i, p in enumerate(paths, 1):
    p.rename(out / f"card{i}.png")
print("rendered", len(paths), "cards ->", out)
