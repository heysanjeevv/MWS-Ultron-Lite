"""nseindia.com public JSON: GIFT Nifty (from /api/marketStatus) and FII / DII cash flows.

NSE refuses bare requests; one visit to the home page sets the cookies its /api/ endpoints want.
Read-only, cached, and polite: one handshake, a few minutes of cache, no retry after 403/429."""
from __future__ import annotations

import datetime as dt
import gzip
import http.cookiejar
import io
import json
import threading
import time
import urllib.request

BASE = "https://www.nseindia.com"
UA = ("Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36")

_lock = threading.Lock()
_opener = None
_ready_at = 0.0
_cache: dict = {}
_blocked_until = 0.0


def _prepare():
    global _opener, _ready_at
    jar = http.cookiejar.CookieJar()
    op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))
    op.addheaders = [("User-Agent", UA), ("Accept", "text/html,application/json,*/*;q=0.8"),
                     ("Accept-Language", "en-US,en;q=0.9"), ("Accept-Encoding", "gzip"), ("Referer", BASE + "/")]
    try:
        with op.open(BASE + "/", timeout=8) as r:
            r.read(1024)
    except Exception:  # noqa: BLE001
        pass
    _opener, _ready_at = op, time.time()


def _get(path: str, ttl: float):
    global _blocked_until
    now = time.time()
    hit = _cache.get(path)
    if hit and now - hit[0] < ttl:
        return hit[1]
    if now < _blocked_until:
        return hit[1] if hit else None
    with _lock:
        if _opener is None or now - _ready_at > 600:
            _prepare()
        req = urllib.request.Request(BASE + path, headers={"Accept": "application/json, text/plain, */*",
                                                           "X-Requested-With": "XMLHttpRequest"})
        try:
            with _opener.open(req, timeout=8) as r:
                raw = r.read()
                if raw[:2] == b"\x1f\x8b":
                    raw = gzip.GzipFile(fileobj=io.BytesIO(raw)).read()
                doc = json.loads(raw.decode("utf-8", "replace"))
        except urllib.error.HTTPError as e:
            if e.code in (401, 403, 429):
                _blocked_until = now + 600          # back off; never hammer
            return hit[1] if hit else None
        except Exception:  # noqa: BLE001
            return hit[1] if hit else None
    _cache[path] = (now, doc)
    return doc


def gift_nifty():
    """{'price', 'chg', 'pct', 'expiry': date, 'time': str} or None."""
    doc = _get("/api/marketStatus", 120)
    g = (doc or {}).get("giftnifty") if isinstance(doc, dict) else None
    if not g or not g.get("LASTPRICE"):
        return None
    try:
        exp = dt.datetime.strptime(g.get("EXPIRYDATE", ""), "%d-%b-%Y").date()
    except ValueError:
        exp = None
    return {"price": float(g["LASTPRICE"]), "chg": float(g.get("DAYCHANGE") or 0), "pct": float(g.get("PERCHANGE") or 0),
            "expiry": exp, "time": g.get("TIMESTMP", "")}


def _num(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def fii_dii():
    """{'date': '08-Dec-2026', 'fii': net ₹ cr, 'dii': net ₹ cr, 'fii_buy', 'fii_sell', 'dii_buy', 'dii_sell'} or None."""
    doc = _get("/api/fiidiiTradeReact", 900)
    rows = doc if isinstance(doc, list) else (doc or {}).get("data") if isinstance(doc, dict) else None
    if not rows:
        return None
    out = {}
    for r in rows:
        cat = (r.get("category") or "").upper()
        k = "fii" if cat.startswith("FII") or "FPI" in cat else "dii" if cat.startswith("DII") else None
        if not k:
            continue
        out[k] = _num(r.get("netValue"))
        out[k + "_buy"] = _num(r.get("buyValue"))
        out[k + "_sell"] = _num(r.get("sellValue"))
        out["date"] = r.get("date", "")
    return out if "fii" in out or "dii" in out else None
