"""Settings file and small macOS helpers."""
from __future__ import annotations

import json
import os
import re
import subprocess
from pathlib import Path

DATA_DIR = Path(os.getenv("FRIDAY_DATA", str(Path.home() / "Library/Application Support/Friday")))
PATH = DATA_DIR / "settings.json"
DEFAULTS = {"lang": None, "muted": False, "rate": 225, "voice_speed": 20, "auto_close_s": 25, "ai_provider": None, "ai_model": None,
            "look": "atom", "hover_open": True, "tap_key": "left_option", "neural_voice": True,
            "ai_engine": "off", "cc_model": "sonnet", "start_at_login": False, "live_redraw": True}


def load() -> dict:
    try:
        return {**DEFAULTS, **json.loads(PATH.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(DEFAULTS)


def save(s: dict) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PATH.write_text(json.dumps(s, indent=1))


def notify(title: str, body: str) -> None:
    clean = lambda x, n: re.sub(r"[^\w\s₹$.,:;%+\-–()/·×|]", "", str(x))[:n]
    try:
        subprocess.Popen(["osascript", "-e", "on run argv", "-e",
                          "display notification (item 2 of argv) with title (item 1 of argv)", "-e", "end run",
                          clean(title, 60), clean(body, 180)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass
