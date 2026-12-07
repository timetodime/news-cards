"""Runtime config + persistent settings (voice choice lives here)."""
import json
import os
import threading
from pathlib import Path

BASE = Path(__file__).parent
DATA = Path(os.environ.get("DATA_DIR", BASE / "data"))
OUT = DATA / "out"
CACHE = DATA / "cache"
for _p in (DATA, OUT, CACHE):
    _p.mkdir(parents=True, exist_ok=True)

SETTINGS_FILE = DATA / "settings.json"
_lock = threading.Lock()

DEFAULT_SETTINGS = {
    "voice_id": os.environ.get("DEFAULT_VOICE_ID", ""),
    "voice_name": "",
    "model_id": os.environ.get("TTS_MODEL_ID", "eleven_multilingual_v2"),
    "stability": 0.45,
    "similarity_boost": 0.75,
    "style": 0.25,
    "speed": 1.05,
}


def load_brand() -> dict:
    with open(BASE / "brand.json", encoding="utf-8") as f:
        return json.load(f)


def get_settings() -> dict:
    with _lock:
        s = dict(DEFAULT_SETTINGS)
        if SETTINGS_FILE.exists():
            try:
                s.update(json.loads(SETTINGS_FILE.read_text()))
            except Exception:
                pass
        return s


def update_settings(**kwargs) -> dict:
    with _lock:
        s = dict(DEFAULT_SETTINGS)
        if SETTINGS_FILE.exists():
            try:
                s.update(json.loads(SETTINGS_FILE.read_text()))
            except Exception:
                pass
        s.update({k: v for k, v in kwargs.items() if v is not None})
        SETTINGS_FILE.write_text(json.dumps(s, indent=2))
        return s


def public_url(rel: str) -> str:
    base = os.environ.get("PUBLIC_BASE_URL", "http://localhost:8080").rstrip("/")
    return f"{base}/files/{rel}"
