"""Entry point for ULTRON Lite.app: the same ULTRON, drawn flat in 2D (friday/lite.py)."""
import os
import runpy
from pathlib import Path

os.environ["ULTRON_LITE"] = "1"
runpy.run_path(str(Path(__file__).resolve().parent / "friday_app.py"), run_name="__main__")
