"""Technical read of any instrument from its own candles (daily + intraday). Rule-based, explainable, short.

Every number is computed from Yahoo candles in Python. The verdict is a description of what the chart shows
(trend, momentum, where price sits between support and resistance), never a buy/sell instruction.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from . import data


def ema(xs: list[float], n: int) -> list[float]:
    if not xs:
        return []
    k = 2 / (n + 1)
    out = [xs[0]]
    for x in xs[1:]:
        out.append(x * k + out[-1] * (1 - k))
    return out


def rsi(xs: list[float], n: int = 14) -> Optional[float]:
    if len(xs) <= n:
        return None
    gains = losses = 0.0
    for i in range(1, n + 1):
        d = xs[i] - xs[i - 1]
        gains += max(d, 0); losses += max(-d, 0)
    ag, al = gains / n, losses / n
    for i in range(n + 1, len(xs)):
        d = xs[i] - xs[i - 1]
        ag = (ag * (n - 1) + max(d, 0)) / n
        al = (al * (n - 1) + max(-d, 0)) / n
    if al == 0:
        return 100.0
    return 100 - 100 / (1 + ag / al)


def atr(b: data.Bars, n: int = 14) -> Optional[float]:
    if len(b) <= n:
        return None
    trs = [max(b.h[i] - b.l[i], abs(b.h[i] - b.c[i - 1]), abs(b.l[i] - b.c[i - 1])) for i in range(1, len(b))]
    return sum(trs[-n:]) / n


def swings(b: data.Bars, look: int = 120, k: int = 3) -> tuple[list[float], list[float]]:
    """Swing highs / lows (fractals with k bars each side) over the last `look` bars."""
    s = max(0, len(b) - look)
    hi, lo = [], []
    for i in range(s + k, len(b) - k):
        if b.h[i] == max(b.h[i - k:i + k + 1]):
            hi.append(b.h[i])
        if b.l[i] == min(b.l[i - k:i + k + 1]):
            lo.append(b.l[i])
    return hi, lo


def cluster(levels: list[float], tol: float) -> list[tuple[float, int]]:
    """Merge nearby levels; returns (level, touches) strongest first."""
    out: list[list[float]] = []
    for x in sorted(levels):
        if out and abs(x - out[-1][-1]) <= tol:
            out[-1].append(x)
        else:
            out.append([x])
    return sorted(((sum(g) / len(g), len(g)) for g in out), key=lambda t: -t[1])


@dataclass
class Read:
    inst_name: str
    price: float
    change_pct: Optional[float]
    trend: str = "sideways"            # up | down | sideways
    score: int = 0                     # -5..+5
    rsi: Optional[float] = None
    ema20: Optional[float] = None
    ema50: Optional[float] = None
    ema200: Optional[float] = None
    support: list = field(default_factory=list)
    resistance: list = field(default_factory=list)
    pivot: Optional[dict] = None
    atr: Optional[float] = None
    ret_1w: Optional[float] = None
    ret_1m: Optional[float] = None
    ret_3m: Optional[float] = None
    ret_1y: Optional[float] = None
    high52: Optional[float] = None
    low52: Optional[float] = None
    day_high: Optional[float] = None
    day_low: Optional[float] = None
    vwap: Optional[float] = None
    intraday: str = ""                 # above_vwap | below_vwap
    vol_ratio: Optional[float] = None  # today's volume / 20-day average
    notes: list = field(default_factory=list)
    spark: list = field(default_factory=list)   # last ~60 closes for the mini chart
    ohlc: list = field(default_factory=list)    # last 60 daily (o, h, l, c) for candles on the big screen
    tlab: list = field(default_factory=list)    # 3 date labels for that candle axis


def _ret(c, n):
    return (c[-1] / c[-1 - n] - 1) * 100 if len(c) > n and c[-1 - n] else None


def analyse(yahoo: str, name: str = "") -> Optional[Read]:
    d = data.bars(yahoo, "1d", "2y")
    if not d or len(d) < 30:
        return None
    q = data.quote(yahoo, name)
    c = list(d.c)
    price = q.price if q else c[-1]
    if q and abs(price - c[-1]) / c[-1] < 0.25:
        c[-1] = price
    r = Read(name or yahoo, price, q.change_pct if q else _ret(c, 1))
    e20, e50 = ema(c, 20), ema(c, 50)
    r.ema20, r.ema50 = e20[-1], e50[-1]
    if len(c) >= 200:
        r.ema200 = ema(c, 200)[-1]
    r.rsi = rsi(c[-200:])
    r.atr = atr(d)
    r.ret_1w, r.ret_1m, r.ret_3m, r.ret_1y = _ret(c, 5), _ret(c, 21), _ret(c, 63), _ret(c, 250)
    last250 = slice(max(0, len(c) - 250), len(c))
    r.high52 = max(d.h[last250] + [price]); r.low52 = min(d.l[last250] + [price])
    r.day_high = q.day_high if q and q.day_high else d.h[-1]
    r.day_low = q.day_low if q and q.day_low else d.l[-1]
    r.spark = c[-90:]
    try:
        n = min(60, len(c))
        r.ohlc = [(d.o[i], d.h[i], d.l[i], c[i]) for i in range(len(c) - n, len(c))]
        import datetime as _dt
        ts = d.t[-n:]
        r.tlab = [_dt.datetime.fromtimestamp(ts[k]).strftime("%d %b") for k in (0, n // 2, n - 1)]
    except Exception:  # noqa: BLE001
        r.ohlc, r.tlab = [], []
    # classic pivots from the previous completed session
    ph, pl, pc = d.h[-2], d.l[-2], d.c[-2]
    p = (ph + pl + pc) / 3
    r.pivot = {"P": p, "R1": 2 * p - pl, "S1": 2 * p - ph, "R2": p + (ph - pl), "S2": p - (ph - pl)}
    # support / resistance from swing points, merged
    hi, lo = swings(d, 160, 3)
    tol = (r.atr or price * 0.01) * 0.6
    levels = cluster(hi + lo, tol)
    r.resistance = sorted([lv for lv, n in levels if lv > price * 1.002])[:2]
    r.support = sorted([lv for lv, n in levels if lv < price * 0.998], reverse=True)[:2]
    if not r.resistance:
        r.resistance = [r.high52] if r.high52 > price else [r.pivot["R1"]]
    if not r.support:
        r.support = [r.pivot["S1"]]
    # volume
    if any(d.v[-21:]):
        avg = sum(d.v[-21:-1]) / 20 if len(d.v) > 21 else 0
        if avg > 0 and d.v[-1]:
            r.vol_ratio = d.v[-1] / avg
    # intraday VWAP (5-minute bars) for stocks and indices with volume
    m = data.bars(yahoo, "5m", "1d")
    if m and len(m) >= 3:
        pv = sum(((m.h[i] + m.l[i] + m.c[i]) / 3) * (m.v[i] or 0) for i in range(len(m)))
        vv = sum(m.v[i] or 0 for i in range(len(m)))
        if vv > 0:
            r.vwap = pv / vv
            r.intraday = "above_vwap" if price >= r.vwap else "below_vwap"
    # score
    s = 0
    s += 1 if price > r.ema20 else -1
    s += 1 if price > r.ema50 else -1
    s += 1 if r.ema20 > r.ema50 else -1
    if r.ema200:
        s += 1 if price > r.ema200 else -1
    slope = (e20[-1] - e20[-6]) / e20[-6] * 100 if len(e20) > 6 else 0
    s += 1 if slope > 0.3 else -1 if slope < -0.3 else 0
    r.score = max(-5, min(5, s))
    r.trend = "up" if r.score >= 3 else "down" if r.score <= -3 else "sideways"
    if r.rsi is not None:
        if r.rsi >= 70:
            r.notes.append("rsi_hot")
        elif r.rsi <= 30:
            r.notes.append("rsi_cold")
    if r.high52 and price >= r.high52 * 0.98:
        r.notes.append("near_52w_high")
    if r.low52 and price <= r.low52 * 1.02:
        r.notes.append("near_52w_low")
    if r.vol_ratio and r.vol_ratio >= 1.8:
        r.notes.append("high_volume")
    return r
