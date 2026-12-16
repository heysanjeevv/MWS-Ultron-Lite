"""Market data for Ultron: free, delayed quotes and candles from Yahoo Finance's public chart endpoint.

Nothing about the user is sent: only the instrument symbol, with a generic User-Agent. Every number Ultron says
comes from here (or from the on-screen chart reader); none is made up. Results are cached for a short while so a
burst of questions does not hammer the endpoint.
"""
from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from typing import Optional

UA = "Mozilla/5.0 (Ultron personal market assistant)"
CHART = "https://query1.finance.yahoo.com/v8/finance/chart/{sym}?interval={iv}&range={rg}&includePrePost=false"
SPARK = "https://query1.finance.yahoo.com/v7/finance/spark?symbols={syms}&range=1d&interval=1d"
QUOTE_TTL = 20          # seconds
HIST_TTL = 300

_cache: dict = {}
_lock = threading.Lock()


_backoff_until = 0.0


def http_json(url: str, timeout: float = 8) -> Optional[dict]:
    """GET JSON. When the server says "too many requests" (429), Ultron backs off for a minute: no retries."""
    global _backoff_until
    if time.time() < _backoff_until:
        return None
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        if e.code == 429:
            _backoff_until = time.time() + 60
        return None
    except Exception:
        return None


def rate_limited() -> bool:
    return time.time() < _backoff_until


def _cached(key, ttl, fn):
    now = time.time()
    with _lock:
        hit = _cache.get(key)
        if hit and now - hit[0] < ttl:
            return hit[1]
    val = fn()
    if val is not None:
        with _lock:
            _cache[key] = (now, val)
    return val


@dataclass
class Quote:
    symbol: str                 # Yahoo symbol
    name: str
    price: float
    prev_close: Optional[float]
    change: Optional[float]
    change_pct: Optional[float]
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    high52: Optional[float] = None
    low52: Optional[float] = None
    currency: str = "INR"
    time: int = 0               # unix seconds of the last trade
    exchange: str = ""
    kind: str = ""              # EQUITY, INDEX, FUTURE, CURRENCY, CRYPTOCURRENCY ...

    @property
    def up(self) -> bool:
        return (self.change_pct or 0) >= 0


@dataclass
class Bars:
    symbol: str
    t: list = field(default_factory=list)
    o: list = field(default_factory=list)
    h: list = field(default_factory=list)
    l: list = field(default_factory=list)
    c: list = field(default_factory=list)
    v: list = field(default_factory=list)

    def __len__(self):
        return len(self.c)


def _chart(sym: str, iv: str, rg: str) -> Optional[dict]:
    url = CHART.format(sym=urllib.parse.quote(sym, safe=""), iv=iv, rg=rg)
    j = http_json(url)
    try:
        return j["chart"]["result"][0]
    except (TypeError, KeyError, IndexError):
        return None


def _quote_from_meta(m: dict, name: str = "") -> Optional[Quote]:
    p = m.get("regularMarketPrice")
    if p is None:
        return None
    prev = m.get("chartPreviousClose") if m.get("previousClose") is None else m.get("previousClose")
    ch = m.get("fulldayChange")
    chp = m.get("regularMarketChangePercent", m.get("fulldayChangePercent"))
    if prev and (ch is None or chp is None):
        ch = p - prev
        chp = ch / prev * 100
    if ch is None and chp is not None:
        ch = p - p / (1 + chp / 100)
    return Quote(symbol=m.get("symbol", ""), name=name or m.get("shortName") or m.get("longName") or m.get("symbol", ""),
                 price=float(p), prev_close=prev, change=ch, change_pct=chp,
                 day_high=m.get("regularMarketDayHigh"), day_low=m.get("regularMarketDayLow"),
                 high52=m.get("fiftyTwoWeekHigh"), low52=m.get("fiftyTwoWeekLow"),
                 currency=m.get("currency") or "", time=int(m.get("regularMarketTime") or 0),
                 exchange=m.get("fullExchangeName") or m.get("exchangeName") or "",
                 kind=m.get("instrumentType") or "")


LIVE_MANY = None   # same, many symbols in one request: [yahoo] -> {yahoo: row}
LIVE = None        # set by the app when your Angel One account is connected: yahoo symbol -> Angel quote row


def _live_quote(sym: str, name: str = "", row=None) -> Optional[Quote]:
    d = row
    if d is None:
        if LIVE is None:
            return None
        try:
            d = LIVE(sym)
        except Exception:
            return None
    if not d or not d.get("ltp"):
        return None
    f = lambda k: (float(d[k]) if d.get(k) not in (None, "") else None)  # noqa: E731
    price, prev = f("ltp"), f("close")
    chg = f("netChange") if f("netChange") is not None else ((price - prev) if prev else None)
    pc = f("percentChange") if f("percentChange") is not None else ((chg / prev * 100) if prev and chg is not None else None)
    q = Quote(sym, name or str(d.get("tradingSymbol") or sym), price, prev, chg, pc, f("high"), f("low"),
              f("52WeekHigh"), f("52WeekLow"), "INR", int(time.time()))
    q.source = "angel"
    return q


def quote(sym: str, name: str = "") -> Optional[Quote]:
    lq = _live_quote(sym, name)
    if lq is not None:
        return lq

    def go():
        res = _chart(sym, "1d", "5d")
        if not res:
            return None
        m = res.get("meta", {})
        q = _quote_from_meta(m, name)
        if q is None:
            return None
        # previous close: the last completed daily close before today's, when the meta field is missing/odd
        try:
            raw = res["indicators"]["quote"][0]["close"]
            closes = [x for x in raw if x is not None]
            if len(raw) >= 2 and raw[-2] is None and m.get("previousClose") is None:
                # Yahoo sometimes has no daily bar for yesterday (indices, 15 Dec 2026): the close before it is two days old
                pc = (((_chart(sym, "5m", "1d") or {}).get("meta")) or {}).get("previousClose")
                if pc:
                    q.prev_close, q.change, q.change_pct = pc, q.price - pc, (q.price - pc) / pc * 100
                    return q
            if len(closes) >= 2 and (q.prev_close is None or m.get("previousClose") is None):
                q.prev_close = closes[-2]
                q.change = q.price - q.prev_close
                q.change_pct = q.change / q.prev_close * 100
        except (KeyError, IndexError, TypeError):
            pass
        return q
    return _cached(("q", sym), QUOTE_TTL, go)


def quotes(syms: list[str]) -> dict[str, Quote]:
    """Many quotes in one request (spark); falls back to one-by-one for anything missing."""
    out: dict[str, Quote] = {}
    todo = []
    now = time.time()
    if LIVE_MANY is not None:
        try:
            rows = LIVE_MANY(syms) or {}
        except Exception:
            rows = {}
        for s_, d in rows.items():
            lq = _live_quote(s_, row=d)
            if lq is not None:
                out[s_] = lq
        syms = [s_ for s_ in syms if s_ not in out]
    with _lock:
        for s in syms:
            hit = _cache.get(("q", s))
            if hit and now - hit[0] < QUOTE_TTL:
                out[s] = hit[1]
            else:
                todo.append(s)
    for i in range(0, len(todo), 20):
        chunk = todo[i:i + 20]
        j = http_json(SPARK.format(syms=",".join(urllib.parse.quote(s, safe="") for s in chunk)))
        try:
            for item in j["spark"]["result"]:
                m = item["response"][0]["meta"]
                q = _quote_from_meta(m)
                if q:
                    out[item["symbol"]] = q
                    with _lock:
                        _cache[("q", item["symbol"])] = (now, q)
        except (TypeError, KeyError, IndexError):
            pass
    for s in syms:
        if s not in out:
            q = quote(s)
            if q:
                out[s] = q
    return out


def bars(sym: str, iv: str = "1d", rg: str = "1y") -> Optional[Bars]:
    def go():
        res = _chart(sym, iv, rg)
        if not res:
            return None
        try:
            q = res["indicators"]["quote"][0]
            ts = res.get("timestamp") or []
        except (KeyError, IndexError):
            return None
        b = Bars(sym)
        for i, t in enumerate(ts):
            o, h, l, c = q["open"][i], q["high"][i], q["low"][i], q["close"][i]
            if None in (o, h, l, c):
                continue
            b.t.append(t); b.o.append(o); b.h.append(h); b.l.append(l); b.c.append(c)
            b.v.append((q.get("volume") or [0] * len(ts))[i] or 0)
        return b if len(b) else None
    return _cached(("b", sym, iv, rg), HIST_TTL if iv in ("1d", "1wk", "1mo") else 60, go)
