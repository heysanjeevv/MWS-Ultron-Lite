"""Eyes: reads the chart on screen (Market Notch's rule-based reader) and the text of the front window (Apple
Vision OCR), on demand only, when you ask. Needs Screen Recording permission. Nothing is saved or sent anywhere."""
from __future__ import annotations

import os
import threading
from pathlib import Path
from typing import Optional


class ChartReader:
    def __init__(self, data_dir: Path):
        os.environ.setdefault("MARKETNOTCH_DATA", str(data_dir / "notch"))
        self.dir = data_dir
        self._engine = None
        self._lock = threading.Lock()

    def _eng(self):
        if self._engine is None:
            from marketnotch.app.engine import Engine
            (self.dir / "notch").mkdir(parents=True, exist_ok=True)
            self._engine = Engine(self.dir / "notch")
        return self._engine

    def permitted(self) -> bool:
        from marketnotch.app import capture
        return capture.has_permission()

    last_error = ""

    def read(self) -> Optional[dict]:
        from marketnotch.app import capture
        self.last_error = ""
        if not capture.has_permission():
            print("chart: Screen Recording permission missing", flush=True)
            self.last_error = "permission"
            capture.request_permission()
            return None
        with self._lock:
            e = self._eng()
            e.rejected = {}
            hit = e.scan()
        if not hit:
            self.last_error = "no_chart"
            print("chart: no chart found in the front windows", flush=True)
            return None
        w, r = hit
        print(f"chart: read {r.get('meta', {}).get('symbol')} in {w.owner}", flush=True)
        return r

    def screen_text(self) -> Optional[dict]:
        """OCR of the front-most normal window: {"app", "title", "text"}."""
        from marketnotch.app import capture, ocr
        if not capture.has_permission():
            capture.request_permission()
            return None
        wins = capture.list_windows()
        if not wins:
            return None
        w = wins[0]
        cg = capture.capture(w.wid)
        if cg is None:
            return None
        arr = capture.to_array(cg)
        items = ocr.recognize_array(arr, cg)
        items = sorted(items, key=lambda i: (i.get("y0", 0), i.get("x0", 0)))
        rows: list[list[dict]] = []
        for it in items:
            if rows and abs(rows[-1][0].get("y0", 0) - it.get("y0", 0)) < 10:
                rows[-1].append(it)
            else:
                rows.append([it])
        lines = [" ".join(i["text"] for i in sorted(r, key=lambda i: i.get("x0", 0))) for r in rows]
        return {"app": w.owner, "title": w.title, "text": "\n".join(lines)[:6000]}
