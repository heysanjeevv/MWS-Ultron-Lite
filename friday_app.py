"""Entry point for ULTRON.app (py2app alias build): runs ULTRON from this folder."""
import os
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
os.chdir(HERE)
os.environ.setdefault("MARKETNOTCH_DATA", str(Path.home() / "Library/Application Support/Friday/notch"))
for k, v in (("HF_HUB_DISABLE_PROGRESS_BARS", "1"), ("TQDM_DISABLE", "1"), ("PYTHONIOENCODING", "utf-8")):
    os.environ.setdefault(k, v)
log = Path.home() / "Library/Application Support/Friday/app.log"
log.parent.mkdir(parents=True, exist_ok=True)
f = open(log, "a", buffering=1)
sys.stdout = sys.stderr = f
from friday.ui import run  # noqa: E402
run()
