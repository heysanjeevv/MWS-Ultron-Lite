"""Chart walkthrough: ULTRON reads the chart on screen and draws on it one idea at a time, like an analyst sketching
on your chart while explaining: market structure, institutional zones, order blocks, fair value gaps, liquidity,
premium / discount, patterns, then the levels that matter. Each step is traced in (lines grow, boxes are outlined
then filled, labels pop in) while she says what it means, and an explanation card on the chart types it out.

The drawing window sits exactly over the chart window, ignores the mouse (clicks go to your chart) and follows the
window if you move it. Shapes come from Market Notch's `draw.shapes`, one layer group per step.
"""
from __future__ import annotations

import math
import time
from typing import Optional

import objc
from AppKit import (NSBackingStoreBuffered, NSBezierPath, NSColor, NSFont, NSFontAttributeName,
                    NSForegroundColorAttributeName, NSGraphicsContext, NSMakeRect, NSParagraphStyleAttributeName,
                    NSMutableParagraphStyle, NSStringDrawingUsesLineFragmentOrigin, NSView, NSWindow,
                    NSWindowCollectionBehaviorCanJoinAllSpaces, NSWindowCollectionBehaviorFullScreenAuxiliary,
                    NSWindowCollectionBehaviorIgnoresCycle, NSWindowCollectionBehaviorStationary,
                    NSWindowStyleMaskBorderless, NSKernAttributeName, NSLineBreakByWordWrapping)
from Foundation import NSAttributedString

from .lang import lvl

L = lambda hi, en, hn: hn if hi else en  # noqa: E731


# ====================================================================== steps
def _near(zs, last, side, k=1, statuses=("fresh", "partial", "retested")):
    """Nearest zones below (side='below') or above price."""
    zs = [z for z in zs if z.get("status") in statuses]
    if side == "below":
        zs = sorted((z for z in zs if z["top"] <= last * 1.002), key=lambda z: last - z["top"])
    else:
        zs = sorted((z for z in zs if z["bottom"] >= last * 0.998), key=lambda z: z["bottom"] - last)
    return zs[:k]


def _rng(z, u):
    return f"{lvl(z['bottom'], u)}–{lvl(z['top'], u)}"


def _say_rng(z, u, hi):
    a, b = lvl(z["bottom"], u), lvl(z["top"], u)
    return f"{a} se {b}" if hi else f"{a} to {b}"


# what the question asks for -> step keys
ASK = [
    ("structure", ["market structure", "structure", "bos", "choch", "break of structure", "change of character",
                   "higher high", "lower low", "swing"]),
    ("inst", ["institutional", "inst zone", "inst. zone", "msw", "big player", "bade player", "supply demand",
              "supply and demand", "demand zone", "supply zone", "zones", "zone"]),
    ("ob", ["order block", "order blocks", "orderblock", "ob", "obs", "breaker", "breakers"]),
    ("fvg", ["fvg", "fvgs", "fair value", "imbalance", "gap", "gaps"]),
    ("liq", ["liquidity", "equal high", "equal low", "equal highs", "equal lows", "stop hunt", "sweep", "eqh", "eql"]),
    ("pd", ["premium", "discount", "equilibrium"]),
    ("pat", ["chart pattern", "chart patterns", "pattern", "patterns"]),
    ("candles", ["candlestick", "candlesticks", "candle pattern", "candle patterns", "candlestick pattern",
                 "candlestick patterns", "engulfing", "hammer", "doji", "shooting star", "pin bar"]),
    ("fib", ["fibonacci", "fibo", "fib", "retracement", "golden zone", "golden ratio"]),
    ("cone", ["likely range", "range kitna", "kitna move", "expected move"]),
    ("levels", ["support", "resistance", "levels", "level", "sr", "s/r", "key levels"]),
    ("htf", ["multi timeframe", "multi-timeframe", "multi time frame", "mtf", "higher timeframe", "higher time frame",
             "dono timeframe", "dono time frame", "bada timeframe", "bade timeframe", "htf", "daily trend", "weekly level"]),
    ("plan", ["trade plan", "trade setup", "plan banao", "entry", "stop loss", "stoploss", "target", "risk reward",
              "risk-reward", "rr"]),
]
FULL_WORDS = ["poora", "pura", "poori", "puri", "full", "complete", "sab kuch", "sabkuch", "everything", "detail",
              "technical analysis", "ta karo", "analysis karo", "analyse karo", "analyze karo", "har cheez", "all"]


def wanted(text: str) -> Optional[set]:
    """The steps the question asks for, or None for the full walkthrough (also when it asks for a full analysis)."""
    import re
    t = (text or "").lower()
    if any(re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", t) for w in FULL_WORDS):
        return None
    got = set()
    for key, words in ASK:
        if any(re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", t) for w in words):
            got.add(key)
    if "pat" in got and "candles" in got and not re.search(r"chart pattern", t):
        got.discard("pat")           # "candlestick patterns" means candles
    return got or None


def _fib_shapes(r, call, scale):
    """Fibonacci retracement of the current swing (dealing range): lines, a golden-zone band, labels with prices."""
    from marketnotch.chart.draw import price_y
    from marketnotch.chart.bias import rs
    dr = r.get("dealing_range")
    if not dr:
        return [], None
    hi_, lo_ = dr["high"], dr["low"]
    up = call != "bearish"
    x0, x1 = dr["x"], r["plot"][2]
    out = []
    levels = [0.0, 0.236, 0.382, 0.5, 0.618, 0.786, 1.0]
    col = (255, 196, 64)
    ys = {}
    for f in levels:
        p = hi_ - f * (hi_ - lo_) if up else lo_ + f * (hi_ - lo_)
        y = price_y(r, p)
        if y is None:
            continue
        ys[f] = (y, p)
    if 0.5 in ys and 0.618 in ys:
        ya, yb = sorted((ys[0.5][0], ys[0.618][0]))
        out.append({"kind": "rect", "x0": x0, "y0": ya, "x1": x1, "y1": yb, "color": col, "alpha": 0.10, "border": 0.0})
    for f, (y, p) in ys.items():
        gold = f in (0.5, 0.618)
        out.append({"kind": "line", "x0": x0, "y0": y, "x1": x1, "y1": y, "color": col, "alpha": 0.95 if gold else 0.6,
                    "width": 1.4 if gold else 1.0, "dashed": f not in (0.0, 1.0)})
    for f, (y, p) in ys.items():
        txt = f"{f:g}  {rs(p)}" + ("  golden" if f == 0.618 else "")
        w = (len(txt) * 6.2 + 10) * scale
        out.append({"kind": "text", "x": x1 - w + 4 * scale, "y": y - 15 * scale, "text": txt, "color": col, "alpha": 0.95,
                    "size": 10, "bg": (x1 - w, y - 16 * scale, x1, y - 1 * scale)})
    last = r.get("last_close") or 0
    near = min(ys.items(), key=lambda kv: abs(kv[1][1] - last))[0] if ys else None
    return out, near


def _candle_shapes(r, scale):
    """Candlestick patterns where they matter: at the chart's swing highs and lows (and the last candle)."""
    from marketnotch.chart.draw import price_y
    bars = r.get("bars") or []
    if len(bars) < 3:
        return [], []
    sw = {}
    for s_ in r.get("swings") or []:
        sw[s_["index"]] = s_["kind"]
    found = []
    for i in range(1, len(bars)):
        b, p = bars[i], bars[i - 1]
        o, h, l, c = b["open"], b["high"], b["low"], b["close"]
        rng = max(h - l, 1e-9)
        body = abs(c - o)
        up_w, lo_w = h - max(o, c), min(o, c) - l
        near_low = any(sw.get(j) == "low" for j in (i - 1, i, i + 1)) or i == len(bars) - 1
        near_high = any(sw.get(j) == "high" for j in (i - 1, i, i + 1)) or i == len(bars) - 1
        name = None
        if near_low and p["close"] < p["open"] and c > o and c >= p["open"] and o <= p["close"] and body > abs(p["close"] - p["open"]):
            name, d = "Bullish engulfing", "bull"
        elif near_high and p["close"] > p["open"] and c < o and o >= p["close"] and c <= p["open"] and body > abs(p["close"] - p["open"]):
            name, d = "Bearish engulfing", "bear"
        elif near_low and lo_w >= 2 * body and up_w <= max(body, 0.15 * rng) and body / rng < 0.4:
            name, d = "Hammer", "bull"
        elif near_high and up_w >= 2 * body and lo_w <= max(body, 0.15 * rng) and body / rng < 0.4:
            name, d = "Shooting star", "bear"
        elif (near_low or near_high) and body / rng <= 0.08:
            name, d = "Doji", "neutral"
        if name:
            found.append((i, name, d))
    # one pattern per turning point: the strongest (engulfing > hammer / star > doji), no labels on top of each other
    rank = {"Bullish engulfing": 3, "Bearish engulfing": 3, "Hammer": 2, "Shooting star": 2, "Doji": 1}
    best: list = []
    for f in found:
        if best and f[0] - best[-1][0] <= 2:
            if rank[f[1]] > rank[best[-1][1]]:
                best[-1] = f
        else:
            best.append(f)
    found = best[-12:]
    out = []
    boxes = []
    cols = {"bull": (0, 200, 150), "bear": (255, 99, 132), "neutral": (179, 136, 255)}
    for i, name, d in found:
        b = bars[i]
        col = cols[d]
        below = d == "bull" or (d == "neutral" and sw.get(i) == "low")
        yy = price_y(r, b["low"] if below else b["high"])
        if yy is None:
            continue
        tip = yy + 4 * scale if below else yy - 4 * scale
        # a small arrow under / over the candle
        out.append({"kind": "poly", "points": [(b["x"], tip), (b["x"] - 4 * scale, tip + (7 if below else -7) * scale),
                                               (b["x"] + 4 * scale, tip + (7 if below else -7) * scale)], "color": col, "alpha": 0.95})
        short = {"Bullish engulfing": "Bull engulf", "Bearish engulfing": "Bear engulf"}.get(name, name)
        w = (len(short) * 5.6 + 10) * scale
        ty = tip + 9 * scale if below else tip - 23 * scale
        box = (b["x"] - w / 2, ty - 1 * scale, b["x"] + w / 2, ty + 14 * scale)
        if any(not (box[2] < q[0] or box[0] > q[2] or box[3] < q[1] or box[1] > q[3]) for q in boxes):
            continue
        boxes.append(box)
        out.append({"kind": "text", "x": b["x"] - w / 2 + 4 * scale, "y": ty, "text": short, "color": col, "alpha": 0.95,
                    "size": 9, "bg": box})
    return out, found


def htf_context(r: dict) -> Optional[dict]:
    """Higher timeframe for the chart on screen: daily trend (20/50 EMA) + previous day / week high-low. Network: call
    from a worker thread (brain.read_chart does), never from the drawing code."""
    from . import data, symbols
    m = r.get("meta") or {}
    found = symbols.find(str(m.get("symbol") or ""))
    if not found:
        return None
    y = found[0].yahoo
    b = data.bars(y, "1d", "1y")
    if not b or len(b) < 55:
        return None
    c = list(b.c)

    def ema(n):
        k, e = 2 / (n + 1), c[0]
        for v in c[1:]:
            e = v * k + e * (1 - k)
        return e
    e20, e50, last = ema(20), ema(50), c[-1]
    trend = "bullish" if last > e20 > e50 else "bearish" if last < e20 < e50 else "neutral"
    wk = list(zip(b.h[-6:-1], b.l[-6:-1]))
    return {"symbol": found[0].name, "trend": trend, "e20": e20, "e50": e50,
            "pdh": b.h[-2], "pdl": b.l[-2], "pwh": max(h for h, _ in wk), "pwl": min(l for _, l in wk)}


def _in_plot(r, y):
    pl = r.get("plot") or [0, 0, 0, 1e9]
    return y is not None and min(pl[1], pl[3]) <= y <= max(pl[1], pl[3])


def _hline(r, price, col, text, scale, x0=None, dashed=True, alpha=0.9):
    from marketnotch.chart.draw import price_y
    y = price_y(r, price)
    if not _in_plot(r, y):
        return []
    pl = r["plot"]
    x0 = pl[0] if x0 is None else x0
    w = (len(text) * 6.2 + 10) * scale
    return [{"kind": "line", "x0": x0, "y0": y, "x1": pl[2], "y1": y, "color": col, "alpha": alpha, "width": 1.3,
             "dashed": dashed},
            {"kind": "text", "x": pl[2] - w + 4 * scale, "y": y - 15 * scale, "text": text, "color": col, "alpha": 0.95,
             "size": 10, "bg": (pl[2] - w, y - 16 * scale, pl[2], y - 1 * scale)}]


def trade_plan(r: dict, call: str, sup, res, inv) -> Optional[dict]:
    """Entry at the last close, stop beyond the invalidation / nearest zone, target at the next zone (at least 2R)."""
    last = r.get("last_close") or 0
    if not last or call not in ("bullish", "bearish"):
        return None
    up = call == "bullish"
    cand = [x for x in ((inv or {}).get("price"), (sup or {}).get("bottom") if up else (res or {}).get("top"))
            if x and ((x < last) if up else (x > last))]
    stop = (max(cand) if up else min(cand)) if cand else last * (0.985 if up else 1.015)
    risk = abs(last - stop)
    if risk < last * 0.0015:                          # too tight to survive noise: widen to 0.15%
        risk = last * 0.0015
        stop = last - risk if up else last + risk
    zone = (res or {}).get("bottom") if up else (sup or {}).get("top")
    tgt = zone if zone and ((zone > last) if up else (zone < last)) and abs(zone - last) >= 2 * risk else \
        (last + 2 * risk if up else last - 2 * risk)
    return {"side": "long" if up else "short", "entry": last, "stop": stop, "target": tgt,
            "rr": abs(tgt - last) / risk}


def _plan_shapes(r, p, scale):
    from marketnotch.chart.draw import price_y
    from marketnotch.chart.bias import rs
    pl = r.get("plot")
    ye, ys, yt = (price_y(r, p[k]) for k in ("entry", "stop", "target"))
    if not pl or not all(_in_plot(r, y) for y in (ye, ys, yt)):
        return []
    x0 = pl[2] - (pl[2] - pl[0]) * 0.24
    G, R_, W_ = (52, 211, 153), (248, 113, 113), (226, 232, 240)
    out = [{"kind": "rect", "x0": x0, "y0": min(ye, yt), "x1": pl[2], "y1": max(ye, yt), "color": G, "alpha": 0.14,
            "border": 0.7},
           {"kind": "rect", "x0": x0, "y0": min(ye, ys), "x1": pl[2], "y1": max(ye, ys), "color": R_, "alpha": 0.14,
            "border": 0.7}]
    out += _hline(r, p["target"], G, f"TARGET {rs(p['target'])}  ·  1:{p['rr']:.1f}", scale, x0, dashed=False)
    out += _hline(r, p["entry"], W_, f"ENTRY {rs(p['entry'])}  ·  {p['side'].upper()}", scale, x0, dashed=False)
    out += _hline(r, p["stop"], R_, f"STOP {rs(p['stop'])}", scale, x0, dashed=False)
    return out


def _htf_shapes(r, h, scale):
    from marketnotch.chart.bias import rs
    out = []
    for k, lab, col in (("pwh", "Prev week high", (167, 139, 250)), ("pwl", "Prev week low", (167, 139, 250)),
                        ("pdh", "PDH", (96, 165, 250)), ("pdl", "PDL", (96, 165, 250))):
        out += _hline(r, h[k], col, f"{lab} {rs(h[k])}", scale)
    return out


def build_steps(r: dict, hi: bool, only: Optional[set] = None) -> list[dict]:
    """[{key, tag, title, note, say, layers}] — only the steps that have something on this chart."""
    from marketnotch.chart import draw
    u = r.get("unit") or "₹"
    last = r.get("last_close") or 0
    m = r.get("meta") or {}
    sym = m.get("symbol") or L(hi, "this chart", "ye chart")
    tf = m.get("timeframe") or ""
    st = r.get("structure") or {}
    call = st.get("call") or (r.get("bias") or {}).get("bias") or "neutral"
    b = r.get("bias") or {}
    steps: list[dict] = []

    def add(key, tag, title, note, say, layers):
        steps.append({"key": key, "tag": tag, "title": title, "note": note, "say": say, "layers": layers})

    # 0. what she is looking at
    trend_w = {"bullish": L(hi, "an uptrend", "uptrend"), "bearish": L(hi, "a downtrend", "downtrend")}.get(
        call, L(hi, "a sideways market", "sideways market"))
    add("intro", L(hi, "READING", "READING"), f"{sym} {tf}".strip(),
        L(hi, f"Last price {lvl(last, u)}. Structure says {call}. Let me walk you through it.",
          f"Last price {lvl(last, u)}. Structure {call} hai. Chaliye step by step dekhte hain."),
        L(hi, f"Okay, I can see {sym}{' on the ' + tf if tf else ''}. Overall it's {trend_w}. Let me draw it out for you, one thing at a time.",
          f"Theek hai, {sym}{' ' + tf if tf else ''} ka chart dikh raha hai. Overall {trend_w} hai. Main ek-ek cheez draw karke samjhata hoon."),
        [])

    # 1. market structure (BOS / CHoCH)
    evs = r.get("events") or []
    if evs:
        main = [e for e in evs if e.get("scope", "swing") == "swing"]
        e = (main or evs)[-1]
        kind = e["kind"]
        dir_up = e["direction"] == "bull"
        what = {"BOS": L(hi, "break of structure", "break of structure"),
                "CHoCH": L(hi, "change of character", "change of character")}.get(kind, kind)
        nb = sum(1 for x in main if x["kind"] == "BOS")
        nc = sum(1 for x in main if x["kind"] == "CHoCH")
        cnt = L(hi, f"{nb} BOS, {nc} CHoCH across the chart. ", f"Poore chart pe {nb} BOS, {nc} CHoCH. ")
        add("structure", L(hi, "SMART MONEY · STRUCTURE", "SMART MONEY · STRUCTURE"), L(hi, "Market structure", "Market structure"),
            cnt + L(hi, f"Last main break: {kind} {'up' if dir_up else 'down'} at {lvl(e['level'], u)}. "
                  f"Green = buyers broke a high, red = sellers broke a low.",
              f"Aakhri main break: {kind} {'upar' if dir_up else 'neeche'} {lvl(e['level'], u)} par. "
              f"Green = buyers ne high toda, red = sellers ne low toda."),
            L(hi, f"First, structure. I've marked every break across the chart: {nb} breaks of structure"
                  f"{f' and {nc} changes of character' if nc else ''}. The latest one is a {what} "
                  f"{'to the upside' if dir_up else 'to the downside'} around {lvl(e['level'], u)}, so "
                  f"{'buyers are in control' if dir_up else 'sellers have the upper hand'} for now.",
              f"Pehle structure dekhiye. Poore chart pe har break mark kiya hai: {nb} BOS"
              f"{f' aur {nc} CHoCH' if nc else ''}. Latest {what} "
              f"{'upar ki taraf' if dir_up else 'neeche ki taraf'} hua hai, {lvl(e['level'], u)} ke paas. Matlab abhi "
              f"{'buyers control mein hain' if dir_up else 'sellers haavi hain'}."),
            ["bos", "choch", "labels"])

    # 2. institutional zones
    iz = r.get("inst") or []
    if iz:
        bel = _near(iz, last, "below")
        abv = _near(iz, last, "above")
        parts_n, parts_s = [], []
        if bel:
            parts_n.append(L(hi, f"below {_rng(bel[0], u)}", f"neeche {_rng(bel[0], u)}"))
            parts_s.append(L(hi, f"one below at {_say_rng(bel[0], u, hi)}", f"ek neeche {_say_rng(bel[0], u, hi)}"))
        if abv:
            parts_n.append(L(hi, f"above {_rng(abv[0], u)}", f"upar {_rng(abv[0], u)}"))
            parts_s.append(L(hi, f"one above at {_say_rng(abv[0], u, hi)}", f"ek upar {_say_rng(abv[0], u, hi)}"))
        add("inst", L(hi, "INSTITUTIONAL ZONES", "INSTITUTIONAL ZONES"), L(hi, "Where big money acted", "Bade players ke zones"),
            L(hi, f"{len(iz)} blue bands across the chart: prices where the market turned hard before. Nearest: ",
              f"Poore chart pe {len(iz)} blue bands: jahan market pehle zor se palta tha. Sabse paas: ")
            + (" · ".join(parts_n) if parts_n else ""),
            L(hi, f"Now the institutional zones. I've drawn all {len(iz)} on the chart, these blue bands. These are prices where big players turned the market before, "
                  "so price often reacts there again. " + (" and ".join(parts_s) + "." if parts_s else ""),
              f"Ab institutional zones. Poore chart pe {len(iz)} zones bana diye hain, ye blue bands. Yahan pehle bade players ne market ko ghumaya tha, isliye price yahan "
              "dobara react karta hai. " + (", aur ".join(parts_s) + "." if parts_s else "")),
            ["inst", "labels"])

    # 3. order blocks + breakers
    obs = [z for z in (r.get("obs") or []) if z.get("status") == "fresh"]
    if obs or [z for z in (r.get("breakers") or []) if z.get("status") in ("fresh", "mitigated")]:
        bull = _near([z for z in obs if z["direction"] == "bull"], last, "below")
        bear = _near([z for z in obs if z["direction"] == "bear"], last, "above")
        n, s = [], []
        if bull:
            n.append(L(hi, f"Bull OB {_rng(bull[0], u)} (buy-side)", f"Bull OB {_rng(bull[0], u)} (buying)"))
            s.append(L(hi, f"a bullish order block at {_say_rng(bull[0], u, hi)} where buyers may step in",
                       f"neeche {_say_rng(bull[0], u, hi)} pe bullish order block hai, wahan buyers aa sakte hain"))
        if bear:
            n.append(L(hi, f"Bear OB {_rng(bear[0], u)} (sell-side)", f"Bear OB {_rng(bear[0], u)} (selling)"))
            s.append(L(hi, f"a bearish order block at {_say_rng(bear[0], u, hi)} where sellers may show up",
                       f"upar {_say_rng(bear[0], u, hi)} pe bearish order block, wahan selling aa sakti hai"))
        allob = r.get("obs") or []
        n_f = len(obs)
        n_m = sum(1 for z in allob if z.get("status") == "mitigated")
        add("ob", L(hi, "SMART MONEY · ORDER BLOCKS", "SMART MONEY · ORDER BLOCKS"), L(hi, "Order blocks", "Order blocks"),
            L(hi, f"{n_f} fresh (solid) and {n_m} already used (faded) across the chart. ",
              f"Poore chart pe {n_f} fresh (solid) aur {n_m} use ho chuke (faded). ") + (" · ".join(n)),
            L(hi, f"Next, order blocks, all of them across the chart. Solid boxes are still fresh, faded ones price has already come back to. "
                  "An order block is the last opposite candle before a strong move, where big orders were parked. "
                  + ("Here we have " + ", and ".join(s) + "." if s else ""),
              "Ab order blocks, poore chart pe jitne bhi hain. Solid box abhi fresh hain, faded wale pe price wapas aa chuka hai. "
              "Order block matlab strong move se pehle ki aakhri ulti candle, jahan bade orders pade the. "
              + (", aur ".join(s).capitalize() + "." if s else "")),
            ["ob", "breaker", "labels"])

    # 4. fair value gaps
    fv = [z for z in (r.get("fvgs") or []) if z.get("status") in ("fresh", "partial")]
    if fv:
        z = min(fv, key=lambda z: min(abs(z["top"] - last), abs(z["bottom"] - last)))
        side = "below" if z["top"] <= last else "above"
        add("fvg", L(hi, "SMART MONEY · FAIR VALUE GAPS", "SMART MONEY · FVG"), L(hi, "Fair value gaps", "Fair value gaps"),
            L(hi, f"{len(fv)} open gaps on the chart (faded = already filled). Nearest open one: {_rng(z, u)}.",
              f"Chart pe {len(fv)} khule gaps (faded = bhar chuke). Sabse paas khula gap: {_rng(z, u)}."),
            L(hi, f"These are fair value gaps, spots a fast move skipped. Price often comes back to fill them. "
                  f"The nearest one is {'below' if side == 'below' else 'above'} price, around {_say_rng(z, u, hi)}.",
              f"Ye fair value gaps hain, jahan tez move ne gap chhod diya. Price aksar inhe bharne wapas aata hai. "
              f"Sabse paas wala {'neeche' if side == 'below' else 'upar'} hai, {_say_rng(z, u, hi)} ke aas-paas."),
            ["fvg", "labels"])

    # 5. liquidity
    liq = r.get("liquidity") or []
    rest = [q for q in liq if q.get("status") == "resting"]
    swept = [q for q in liq if q.get("status") == "swept"]
    if rest or swept:
        q = swept[-1] if swept else min(rest, key=lambda q: abs(q["price"] - last))
        hi_side = q["kind"] == "EQH"
        if q["status"] == "swept":
            n = L(hi, f"{'Equal highs' if hi_side else 'Equal lows'} at {lvl(q['price'], u)} were swept: stops got taken.",
                  f"{lvl(q['price'], u)} pe {'equal highs' if hi_side else 'equal lows'} sweep ho gaye: stop losses hit hue.")
            s = L(hi, f"The yellow dashed line is liquidity. Stops sitting at {lvl(q['price'], u)} were just swept, "
                      f"which often comes before a move the other way.",
                  f"Ye yellow dashed line liquidity hai. {lvl(q['price'], u)} pe jo stop losses the, wo sweep ho chuke hain. "
                  f"Aksar iske baad ulti taraf move aata hai.")
        else:
            n = L(hi, f"Stops resting {'above equal highs' if hi_side else 'below equal lows'} at {lvl(q['price'], u)}: a magnet for price.",
                  f"{lvl(q['price'], u)} pe {'equal highs ke upar' if hi_side else 'equal lows ke neeche'} stops pade hain: price ke liye magnet.")
            s = L(hi, f"This yellow line is liquidity: lots of stop losses rest {'above' if hi_side else 'below'} {lvl(q['price'], u)}. "
                      f"Smart money often pushes price there to grab them.",
                  f"Ye yellow line liquidity hai. {lvl(q['price'], u)} ke {'upar' if hi_side else 'neeche'} bahut saare stop losses pade hain. "
                  f"Smart money aksar price ko wahan le jaati hai unhe uthane ke liye.")
        n_sw = sum(1 for q_ in liq if q_.get("status") in ("swept", "taken"))
        n = L(hi, f"{len(liq)} equal-high/low pools on the chart, {n_sw} already swept. ",
              f"Chart pe {len(liq)} equal high/low pools, {n_sw} sweep ho chuke. ") + n
        add("liq", L(hi, "SMART MONEY · LIQUIDITY", "SMART MONEY · LIQUIDITY"), L(hi, "Liquidity", "Liquidity"), n, s,
            ["liq", "labels"])

    # 6. premium / discount
    dr = r.get("dealing_range")
    if dr:
        zone = dr.get("zone")
        prem = zone == "premium"
        add("pd", L(hi, "SMART MONEY · PREMIUM / DISCOUNT", "SMART MONEY · PREMIUM / DISCOUNT"),
            L(hi, "Premium or discount?", "Premium ya discount?"),
            L(hi, f"Range {lvl(dr['low'], u)}–{lvl(dr['high'], u)}, middle {lvl(dr['eq'], u)}. Price is in {zone}.",
              f"Range {lvl(dr['low'], u)}–{lvl(dr['high'], u)}, beech {lvl(dr['eq'], u)}. Price abhi {zone} mein hai."),
            L(hi, f"Now split the swing in half. The middle is about {lvl(dr['eq'], u)}. Price is in the "
                  f"{'premium, the expensive upper half, not a great place to buy fresh' if prem else 'discount, the cheaper lower half, where smart money likes to buy'}.",
              f"Ab poore swing ko aadha karke dekhiye. Beech ka level {lvl(dr['eq'], u)} ke aas-paas hai. Price abhi "
              f"{'premium mein hai, yaani mehenga upar wala hissa, yahan fresh buying acchi nahi' if prem else 'discount mein hai, yaani sasta neeche wala hissa, jahan smart money buy karna pasand karti hai'}."),
            ["pd", "labels"])

    # 7. patterns
    pats = r.get("patterns") or []
    cp = r.get("candle_pattern")
    if pats or cp:
        n, s = [], []
        if pats:
            p = pats[0]
            n.append(f"{p['name']} · {p['status']}")
            s.append(L(hi, f"a {p['name']} pattern, {p['status']}", f"{p['name']} pattern ban raha hai, abhi {p['status']}"))
        if cp:
            n.append(L(hi, f"Last candle: {cp['name']}", f"Last candle: {cp['name']}"))
            s.append(L(hi, f"{'and ' if s else ''}the last candle is a {cp['name']}, a {'bullish' if cp['direction'] == 'bull' else 'bearish' if cp['direction'] == 'bear' else 'neutral'} sign",
                       f"{'aur ' if s else ''}last candle {cp['name']} hai, jo {'bullish' if cp['direction'] == 'bull' else 'bearish' if cp['direction'] == 'bear' else 'neutral'} signal hai"))
        add("pat", L(hi, "PATTERNS", "PATTERNS"), L(hi, "Patterns", "Patterns"), " · ".join(n),
            L(hi, "Patterns: I can see " + ", ".join(s) + ".", "Patterns mein: " + ", ".join(s) + "."),
            ["chart_pat", "candle_pat", "labels"])

    scale = float(r.get("scale", 2.0))
    # 7a. candlestick patterns across the chart (at swing highs / lows)
    csh, cfound = _candle_shapes(r, scale)
    if csh:
        nb = sum(1 for f in cfound if f[2] == "bull")
        nr = sum(1 for f in cfound if f[2] == "bear")
        lastp = cfound[-1][1]
        steps.append({"key": "candles", "tag": "CANDLESTICK PATTERNS", "title": L(hi, "Candles at the turning points", "Turning points pe candles"),
                      "note": L(hi, f"{len(cfound)} patterns at swing highs/lows: {nb} bullish, {nr} bearish. Latest: {lastp}.",
                                f"Swing highs/lows pe {len(cfound)} patterns: {nb} bullish, {nr} bearish. Latest: {lastp}."),
                      "say": L(hi, f"Now candlestick patterns, only where they matter, at the turning points. I found {nb} bullish and {nr} bearish signals. "
                                   f"The latest one is a {lastp}. Green arrows are bullish, red are bearish.",
                               f"Ab candlestick patterns, sirf wahan jahan matter karte hain, yaani turning points pe. {nb} bullish aur {nr} bearish signals mile. "
                               f"Latest {lastp} hai. Green arrow bullish, red arrow bearish."),
                      "layers": [], "custom": csh})
    # 7a2. Fibonacci on the current swing
    fsh, near = _fib_shapes(r, call, scale)
    if fsh:
        dr = r.get("dealing_range") or {}
        upw = call != "bearish"
        gold = near in (0.5, 0.618)
        steps.append({"key": "fib", "tag": "FIBONACCI", "title": L(hi, "Fibonacci retracement", "Fibonacci retracement"),
                      "note": L(hi, f"On the last swing {'up' if upw else 'down'} ({lvl(dr.get('low'), u)}–{lvl(dr.get('high'), u)}). "
                                    f"Golden zone 0.5–0.618 shaded. Price is nearest the {near:g} level.",
                                f"Last swing {'up' if upw else 'down'} pe ({lvl(dr.get('low'), u)}–{lvl(dr.get('high'), u)}). "
                                f"Golden zone 0.5–0.618 shaded hai. Price {near:g} level ke sabse paas hai."),
                      "say": L(hi, f"Next, Fibonacci on the last swing {'up' if upw else 'down'}. The shaded band is the golden zone, 50 to 61.8 percent, "
                                   f"where pullbacks often find {'buyers' if upw else 'sellers'}. "
                                   + ("Price is right in that zone now, so watch closely." if gold else f"Price is closest to the {near:g} level right now."),
                               f"Ab last swing pe Fibonacci. Ye shaded band golden zone hai, 50 se 61.8 percent, jahan pullback pe aksar "
                               f"{'buyers' if upw else 'sellers'} aate hain. "
                               + ("Price abhi isi zone mein hai, dhyaan se dekhiye." if gold else f"Price abhi {near:g} level ke sabse paas hai.")),
                      "layers": [], "custom": fsh})

    # 7b. likely range (Market Notch's cone: where the close usually is 1..10 candles later)
    cn = r.get("cone") or {}
    pts = cn.get("points") or []
    if pts and pts[-1].get("lo") and pts[-1].get("hi"):
        e = pts[-1]
        add("cone", L(hi, "LIKELY RANGE", "LIKELY RANGE"), L(hi, "Where price usually goes next", "Aage price kahan tak ja sakta hai"),
            L(hi, f"Next ~10 candles usually close inside {lvl(e['lo'], u)}–{lvl(e['hi'], u)} (72% of the time in tests). Size, not direction.",
              f"Agle ~10 candles aksar {lvl(e['lo'], u)}–{lvl(e['hi'], u)} ke andar close hote hain (test mein 72% baar). Ye size hai, direction nahi."),
            L(hi, f"This purple fan is the likely range. From this chart's own moves, the next ten candles usually close between "
                  f"{lvl(e['lo'], u)} and {lvl(e['hi'], u)}. It tells you how far, not which way.",
              f"Ye purple fan likely range hai. Is chart ke apne moves ke hisaab se agle das candles aksar {lvl(e['lo'], u)} se "
              f"{lvl(e['hi'], u)} ke beech close hote hain. Ye batata hai kitna move ho sakta hai, direction nahi."),
            ["cone", "labels"])

    # 8. levels that matter + verdict
    from marketnotch.chart.plain import levels_near
    try:
        _, sup, res = levels_near(r)
    except Exception:
        sup = res = None
    inv = r.get("invalidation") or {}

    # 7c. multi-timeframe: the daily trend and yesterday's / last week's range (fetched by brain.read_chart)
    h = r.get("htf")
    if h:
        agree = h["trend"] == call
        hs = _htf_shapes(r, h, scale)
        tw_ = {"bullish": L(hi, "up", "upar"), "bearish": L(hi, "down", "neeche")}.get(h["trend"], L(hi, "sideways", "sideways"))
        steps.append({"key": "htf", "tag": L(hi, "HIGHER TIMEFRAME", "BADA TIMEFRAME"),
                      "title": L(hi, f"Daily trend: {h['trend']}", f"Daily trend: {h['trend']}"),
                      "note": L(hi, f"Daily is {h['trend']} (price vs 20/50 EMA). PDH {lvl(h['pdh'], u)} · PDL {lvl(h['pdl'], u)} · "
                                    f"week {lvl(h['pwl'], u)}–{lvl(h['pwh'], u)}. " + ("Both timeframes agree." if agree else "Timeframes disagree: smaller size."),
                                f"Daily {h['trend']} hai (20/50 EMA). PDH {lvl(h['pdh'], u)} · PDL {lvl(h['pdl'], u)} · "
                                f"week {lvl(h['pwl'], u)}–{lvl(h['pwh'], u)}. " + ("Dono timeframe ek hi taraf." if agree else "Timeframe alag-alag: size chhota rakhiye.")),
                      "say": L(hi, f"Now the bigger picture. On the daily chart the trend is {tw_}. "
                                   + ("That agrees with this chart, so the move has the bigger trend behind it. " if agree else
                                      "That does not agree with this chart, so be careful and keep size small. ")
                                   + "The blue lines are yesterday's high and low, the purple ones last week's.",
                               f"Ab bada timeframe dekhte hain. Daily chart pe trend {tw_} hai. "
                               + ("Ye is chart ke saath match karta hai, yaani bade trend ka support hai. " if agree else
                                  "Ye is chart se match nahi karta, isliye dhyaan se, size chhota rakhiye. ")
                               + "Blue lines kal ka high aur low hain, purple wali pichhle hafte ki."),
                      "layers": [], "custom": hs or [{"kind": "text", "x": 0, "y": 0, "text": "", "color": (0, 0, 0), "alpha": 0}]})

    # 7d. trade plan: entry, stop, target with risk-reward
    tp = trade_plan(r, call, sup, res, inv)
    if tp:
        ps = _plan_shapes(r, tp, scale)
        if ps:
            lg = tp["side"] == "long"
            steps.append({"key": "plan", "tag": L(hi, "TRADE PLAN", "TRADE PLAN"),
                          "title": L(hi, f"{'Long' if lg else 'Short'} idea · 1:{tp['rr']:.1f}", f"{'Long' if lg else 'Short'} idea · 1:{tp['rr']:.1f}"),
                          "note": L(hi, f"Entry {lvl(tp['entry'], u)}, stop {lvl(tp['stop'], u)}, target {lvl(tp['target'], u)} "
                                        f"(reward {tp['rr']:.1f}x the risk). A plan from the chart, not advice.",
                                    f"Entry {lvl(tp['entry'], u)}, stop {lvl(tp['stop'], u)}, target {lvl(tp['target'], u)} "
                                    f"(risk ka {tp['rr']:.1f} guna reward). Chart se bana plan hai, advice nahi."),
                          "say": L(hi, f"Here is how a {'long' if lg else 'short'} plan would look. Green is the target zone, red is the risk. "
                                       f"The reward is about {tp['rr']:.1f} times the risk. The stop sits where this idea is proven wrong. "
                                       "This is a plan from the chart, not a recommendation.",
                                   f"Agar {'long' if lg else 'short'} plan banayein to aisa dikhega. Green target zone hai, red risk. "
                                   f"Reward risk ka lagbhag {tp['rr']:.1f} guna hai. Stop wahan hai jahan ye idea galat sabit hota hai. "
                                   "Ye chart se bana plan hai, recommendation nahi."),
                          "layers": [], "custom": ps})
    n_parts, s_parts = [], []
    if sup:
        n_parts.append(f"Support {lvl(sup['top'], u)}")
        s_parts.append(L(hi, f"support near {lvl(sup['top'], u)}", f"support {lvl(sup['top'], u)} ke paas"))
    if res:
        n_parts.append(f"Resistance {lvl(res['bottom'], u)}")
        s_parts.append(L(hi, f"resistance near {lvl(res['bottom'], u)}", f"resistance {lvl(res['bottom'], u)} ke paas"))
    flip = ""
    if inv.get("price"):
        up = call == "bullish"
        n_parts.append(L(hi, f"Trend ends on a close {'below' if up else 'above'} {lvl(inv['price'], u)}",
                         f"Trend tab badlega jab {lvl(inv['price'], u)} ke {'neeche' if up else 'upar'} close aaye"))
        flip = L(hi, f" The {'uptrend' if up else 'downtrend'} is only over on a close {'below' if up else 'above'} {lvl(inv['price'], u)}.",
                 f" {'Uptrend' if up else 'Downtrend'} tabhi khatam maaniye jab {lvl(inv['price'], u)} ke {'neeche' if up else 'upar'} close aaye.")
    smc = r.get("smc") or {}
    verdict = L(hi, f"Bias {b.get('bias', call)} ({b.get('confidence', '–')}%). {smc.get('text', '')}",
                f"Bias {b.get('bias', call)} ({b.get('confidence', '–')}%). {smc.get('text', '')}")
    add("levels", L(hi, "WHAT MATTERS NOW", "AB KYA DEKHNA HAI"), L(hi, "Levels to watch", "Dekhne wale levels"),
        " · ".join(n_parts) + ("\n" if n_parts else "") + verdict,
        L(hi, "So, to sum up: " + (" and ".join(s_parts) + "." if s_parts else "") + flip
              + " Watch how price behaves at these levels, not just the direction.",
          "Toh summary ye hai: " + (", aur ".join(s_parts) + "." if s_parts else "") + flip
          + " In levels pe price kaisa behave karta hai, wo dekhiye, sirf direction pe mat jaiye."),
        ["ladder", "inv", "labels"])

    # speech without prices: the prices are written on the chart's labels, she talks about what they mean
    for st_ in steps:
        alt = _say_plain(st_["key"], r, hi, call)
        if alt:
            st_["say"] = alt

    # shapes per step, with labels that would collide with an earlier step's labels dropped
    scale = float(r.get("scale", 2.0))
    placed: list[tuple] = []
    for s in steps:
        shp = s["custom"] if s.get("custom") else (
            draw.shapes(r, ppt=scale, layers=s["layers"], measure=_measure, full=True) if s["layers"] else [])
        keep = []
        for sh in shp:
            if False and sh["kind"] == "text" and sh.get("bg"):     # every zone keeps its price label (owner, 9 Dec)
                b0 = sh["bg"]
                if any(not (b0[2] < p[0] or b0[0] > p[2] or b0[3] < p[1] or b0[1] > p[3]) for p in placed):
                    continue
                placed.append(b0)
            keep.append(sh)
        s["shapes"] = keep
    # a step whose drawing came out empty (zones filtered as far / wrong side) keeps its words only if it is the intro
    # or the summary
    steps = [s for s in steps if s["shapes"] or s["key"] in ("intro", "levels")]
    if only:
        keep = [s for s in steps if s["key"] in only]
        names = {"structure": L(hi, "market structure", "market structure"), "inst": L(hi, "institutional zones", "institutional zones"),
                 "ob": L(hi, "order blocks", "order blocks"), "fvg": L(hi, "fair value gaps", "fair value gaps"),
                 "liq": L(hi, "liquidity", "liquidity"), "pd": L(hi, "premium and discount", "premium aur discount"),
                 "pat": L(hi, "chart patterns", "chart patterns"), "candles": L(hi, "candlestick patterns", "candlestick patterns"),
                 "fib": "Fibonacci", "cone": L(hi, "the likely range", "likely range"),
                 "htf": L(hi, "the higher timeframe", "bada timeframe"), "plan": L(hi, "the trade plan", "trade plan"), "levels": L(hi, "support and resistance", "support aur resistance")}
        asked = [names[k] for k, _ in ASK if k in only]
        missing = [names[k] for k, _ in ASK if k in only and k not in {s["key"] for s in keep}]
        what = (", ".join(asked[:-1]) + L(hi, " and ", " aur ") + asked[-1]) if len(asked) > 1 else asked[0]
        intro = dict(steps[0])
        intro["say"] = L(hi, f"Sure, just the {what} on this chart." + (f" I couldn't find {', '.join(missing)} here." if missing else ""),
                         f"Theek hai, is chart pe sirf {what} dikhata hoon." + (f" {', '.join(missing)} is chart pe nahi mile." if missing else ""))
        intro["note"] = L(hi, f"Showing only: {what}.", f"Sirf: {what}.")
        return [intro] + keep
    return steps


def _say_plain(key, r, hi, call):
    """Spoken line for a step with no numbers in it (the labels on the chart carry the prices)."""
    last = r.get("last_close") or 0
    up = call == "bullish"
    if key == "structure":
        evs = r.get("events") or []
        main = [e for e in evs if e.get("scope", "swing") == "swing"] or evs
        e = main[-1]
        d = e["direction"] == "bull"
        what = "change of character" if e["kind"] == "CHoCH" else "break of structure"
        return L(hi, f"First, structure. I've marked every break across the chart. The latest one is a {what} "
                     f"{'to the upside' if d else 'to the downside'}, so {'buyers are in control' if d else 'sellers have the upper hand'} for now. "
                     "The exact level is on the label.",
                 f"Pehle structure. Poore chart pe har break mark kar diya hai. Latest {what} "
                 f"{'upar ki taraf' if d else 'neeche ki taraf'} hua hai, matlab abhi {'buyers control mein hain' if d else 'sellers haavi hain'}. "
                 "Exact level label pe likha hai.")
    if key == "inst":
        iz = r.get("inst") or []
        inside = any(z["bottom"] <= last <= z["top"] for z in iz)
        return L(hi, f"Now the institutional zones, the blue bands, all {len(iz)} of them. These are prices where big players turned the market before, "
                     f"so price tends to react there again. {'Right now price is sitting inside one. ' if inside else ''}"
                     "Watch the ones just above and below the current price; their prices are on the labels.",
                 f"Ab institutional zones, ye blue bands, poore chart pe {len(iz)}. Yahan pehle bade players ne market ko ghumaya tha, "
                 f"isliye price yahan dobara react karta hai. {'Abhi price ek zone ke andar hi hai. ' if inside else ''}"
                 "Sabse zaroori wo hain jo current price ke theek upar aur neeche hain; unke price labels pe likhe hain.")
    if key == "ob":
        obs = [z for z in (r.get("obs") or []) if z.get("status") == "fresh"]
        bull_below = any(z["direction"] == "bull" and z["top"] <= last for z in obs)
        bear_above = any(z["direction"] == "bear" and z["bottom"] >= last for z in obs)
        en = "Next, order blocks across the chart. Solid boxes are still fresh, faded ones price has already come back to. "
        hn = "Ab order blocks, poore chart pe. Solid box abhi fresh hain, faded wale pe price wapas aa chuka hai. "
        if bull_below:
            en += "There's a fresh bullish block below price where buyers may step in. "
            hn += "Price ke neeche fresh bullish block hai, wahan buyers aa sakte hain. "
        if bear_above:
            en += "And a bearish one above where sellers may show up."
            hn += "Aur upar bearish block hai, wahan selling aa sakti hai."
        return L(hi, en, hn)
    if key == "fvg":
        fv = [z for z in (r.get("fvgs") or []) if z.get("status") in ("fresh", "partial")]
        if not fv:
            return ""
        z = min(fv, key=lambda z: min(abs(z["top"] - last), abs(z["bottom"] - last)))
        below = z["top"] <= last
        return L(hi, f"These are fair value gaps, spots a fast move skipped; price often comes back to fill them. "
                     f"Faded ones are already filled. The nearest open gap is just {'below' if below else 'above'} price.",
                 f"Ye fair value gaps hain, jahan tez move ne gap chhod diya; price aksar inhe bharne wapas aata hai. "
                 f"Faded wale bhar chuke hain. Sabse paas khula gap price ke {'neeche' if below else 'upar'} hai.")
    if key == "liq":
        liq = r.get("liquidity") or []
        rest = [q for q in liq if q.get("status") == "resting"]
        sw = [q for q in liq if q.get("status") in ("swept", "taken")]
        en = "The yellow dashed lines are liquidity: equal highs and lows where stop losses pile up. "
        hn = "Ye yellow dashed lines liquidity hain: equal highs aur lows, jahan stop losses jama hote hain. "
        if sw:
            en += f"{len(sw)} of these pools have already been swept. "
            hn += f"Inmein se {len(sw)} pools sweep ho chuke hain. "
        if rest:
            q = min(rest, key=lambda q: abs(q["price"] - last))
            a_ = q["price"] >= last
            en += f"The nearest untouched one is {'above' if a_ else 'below'} price, a magnet smart money often goes for."
            hn += f"Sabse paas wala abhi bhi {'upar' if a_ else 'neeche'} pada hai, smart money aksar wahan price le jaati hai."
        return L(hi, en, hn)
    if key == "pd":
        dr = r.get("dealing_range") or {}
        prem = dr.get("zone") == "premium"
        return L(hi, "Now split the last swing in half; the dashed line is the 50 percent mark. Price is in the "
                     + ("premium, the expensive upper half, not a great place to buy fresh." if prem else
                        "discount, the cheaper lower half, where smart money likes to buy."),
                 "Ab last swing ko aadha karke dekhiye; dashed line 50 percent hai. Price abhi "
                 + ("premium mein hai, yaani mehenga upar wala hissa, yahan fresh buying acchi nahi." if prem else
                    "discount mein hai, yaani sasta neeche wala hissa, jahan smart money buy karna pasand karti hai."))
    if key == "cone":
        return L(hi, "This purple fan is the likely range: from this chart's own moves, the next ten candles usually close inside it. "
                     "It tells you how far, not which way.",
                 "Ye purple fan likely range hai: is chart ke apne moves ke hisaab se agle das candles aksar iske andar close hote hain. "
                 "Ye batata hai kitna move ho sakta hai, direction nahi.")
    if key == "levels":
        return L(hi, f"So, to sum up: support is the green tag just below price and resistance the red tag above. "
                     f"The {'uptrend' if up else 'downtrend'} is only over on a close {'below' if up else 'above'} the grey dashed line. "
                     "Watch how price behaves at these levels, not just the direction.",
                 f"Toh summary: support price ke theek neeche green tag hai aur resistance upar red tag. "
                 f"{'Uptrend' if up else 'Downtrend'} tabhi khatam maaniye jab grey dashed line ke {'neeche' if up else 'upar'} close aaye. "
                 "In levels pe price kaisa behave karta hai, wo dekhiye, sirf direction pe mat jaiye.")
    return ""


def _measure(t, sz):
    return _font_attr(t, sz, (1, 1, 1), 1, 0.5).size().width


# ====================================================================== drawing helpers
def _font(sz, weight=0.0):
    try:
        return NSFont.systemFontOfSize_weight_(sz, weight)
    except Exception:
        return NSFont.systemFontOfSize_(sz)


def _font_attr(s, sz, col, a, weight=0.0, kern=0.0, wrap=False):
    from . import persona
    s = persona.identity(s)
    d = {NSFontAttributeName: _font(sz, weight),
         NSForegroundColorAttributeName: NSColor.colorWithSRGBRed_green_blue_alpha_(col[0], col[1], col[2], a)}
    if kern:
        d[NSKernAttributeName] = kern
    if wrap:
        ps = NSMutableParagraphStyle.alloc().init()
        ps.setLineBreakMode_(NSLineBreakByWordWrapping)
        ps.setLineSpacing_(2.0)
        d[NSParagraphStyleAttributeName] = ps
    return NSAttributedString.alloc().initWithString_attributes_(s, d)


def _rgb(c):
    """Shape colours are 0..255 tuples."""
    return (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0) if max(c) > 1 else tuple(c)


def _set(c, a, fill=False):
    r, g, b = _rgb(c)
    col = NSColor.colorWithSRGBRed_green_blue_alpha_(r, g, b, max(0.0, min(1.0, a)))
    (col.setFill if fill else col.setStroke)()


def _ease(t):
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


def _trace(pts, frac):
    """The first `frac` of a polyline (by length), and its end point."""
    if len(pts) < 2:
        return pts, pts[-1] if pts else (0, 0)
    seg = [math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)]
    total = sum(seg) or 1.0
    want = total * max(0.0, min(1.0, frac))
    out = [pts[0]]
    acc = 0.0
    for i, d in enumerate(seg):
        if acc + d >= want:
            u = (want - acc) / d if d else 0
            p = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * u, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * u)
            out.append(p)
            return out, p
        out.append(pts[i + 1])
        acc += d
    return out, pts[-1]


def _wobble(pts, seed, amp=0.9):
    """Hand-drawn feel: a second pass of the pen, slightly off the first."""
    out = []
    for i, (x, y) in enumerate(pts):
        a = math.sin(seed * 12.9898 + i * 78.233) * 43758.5453
        b = math.sin(seed * 39.3468 + i * 11.135) * 24634.6345
        out.append((x + (a - math.floor(a) - 0.5) * 2 * amp, y + (b - math.floor(b) - 0.5) * 2 * amp))
    return out


def _path(pts, close=False):
    p = NSBezierPath.bezierPath()
    if not pts:
        return p
    p.moveToPoint_(pts[0])
    for q in pts[1:]:
        p.lineToPoint_(q)
    if close:
        p.closePath()
    return p


# ====================================================================== view
SHAPE_GAP = 0.32      # s between shapes in a step
SHAPE_DUR = 0.75      # s to draw one line / box
TYPE_CPS = 55         # characters per second in the card


class DoodleView(NSView):
    def initWithFrame_(self, frame):
        self = objc.super(DoodleView, self).initWithFrame_(frame)
        if self is None:
            return None
        self.reading = None
        self.steps = []
        self.step = -1
        self.step_t = 0.0
        self.fade = 1.0
        self.now = None          # fixed clock for offline renders
        self.silent = False      # draw-only pass: titles, no notes / voice
        self.ask = False         # drawing finished: "explain kar doon?" card
        return self

    def isFlipped(self):
        return True

    @objc.python_method
    def t(self):
        return self.now if self.now is not None else time.time()

    @objc.python_method
    def step_done(self) -> bool:
        if self.step < 0 or self.step >= len(self.steps):
            return True
        s = self.steps[self.step]
        n = len(s["shapes"])
        draw_end = 0.3 + max(0, n - 1) * SHAPE_GAP + SHAPE_DUR if n else 0
        type_end = 0.35 + (0 if self.silent else len(s["note"]) / TYPE_CPS)
        return self.t() - self.step_t >= max(draw_end, type_end)

    def drawRect_(self, rect):
        try:
            self._draw()
        except Exception as e:  # noqa: BLE001
            print("doodle draw error:", repr(e), flush=True)

    @objc.python_method
    def _draw(self):
        r = self.reading
        if not r or self.step < 0 or self.fade <= 0:
            return
        k = 1.0 / float(r.get("scale", 2.0))
        now = self.t()
        for i in range(min(self.step + 1, len(self.steps))):
            s = self.steps[i]
            current = i == self.step
            # earlier steps step back so the one being explained stands out; the summary shows everything evenly
            last = self.step == len(self.steps) - 1
            dim = 1.0 if current else (0.7 if last else 0.38)
            el = now - self.step_t if current else 99.0
            for j, sh in enumerate(s["shapes"]):
                frac = (el - 0.3 - j * SHAPE_GAP) / (SHAPE_DUR if sh["kind"] != "text" else 0.35)
                if frac <= 0:
                    continue
                self._shape(sh, k, min(1.0, frac), dim * self.fade, seed=i * 31 + j, pen=current and frac < 1)
        self._card(r, k, now)

    @objc.python_method
    def _shape(self, s, k, frac, a0, seed, pen):
        col = s["color"]
        a = s.get("alpha", 1.0)
        e = _ease(frac)
        head = None
        if s["kind"] == "rect":
            x0, y0, x1, y1 = s["x0"] * k, s["y0"] * k, s["x1"] * k, s["y1"] * k
            box = [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]
            # outline traced first (first 70%), then the fill floods in
            tr = min(1.0, frac / 0.7)
            pts, head = _trace(box, _ease(tr))
            fill = max(0.0, (frac - 0.45) / 0.55)
            if fill > 0:
                _set(col, max(a, 0.14) * _ease(fill) * a0, fill=True)
                NSBezierPath.bezierPathWithRect_(NSMakeRect(x0, y0, x1 - x0, y1 - y0)).fill()
            ba = max(s.get("border", 0.6), 0.55) * a0
            for w, aa, wob in ((1.6, ba, 0.0), (0.8, ba * 0.45, 0.9)):
                p = _path(_wobble(pts, seed, wob) if wob else pts)
                p.setLineWidth_(w)
                p.setLineCapStyle_(1)
                p.setLineJoinStyle_(1)
                if s.get("dashed"):
                    p.setLineDash_count_phase_([5.0, 4.0], 2, 0)
                _set(col, aa)
                p.stroke()
            if tr >= 1:
                head = None
        elif s["kind"] in ("line", "polyline", "poly"):
            if s["kind"] == "line":
                full = [(s["x0"] * k, s["y0"] * k), (s["x1"] * k, s["y1"] * k)]
            else:
                full = [(x * k, y * k) for x, y in s["points"]]
            if s["kind"] == "poly":
                _set(col, a * e * a0, fill=True)
                _path(full, close=True).fill()
                head = None
            else:
                pts, head = _trace(full, e)
                for w, aa, wob in ((max(1.4, s.get("width", 1.2) * 1.3), max(a, 0.7) * a0, 0.0),
                                   (0.8, 0.4 * a0, 0.8)):
                    p = _path(_wobble(pts, seed, wob) if wob else pts)
                    p.setLineWidth_(w)
                    p.setLineCapStyle_(1)
                    p.setLineJoinStyle_(1)
                    if s.get("dashed"):
                        p.setLineDash_count_phase_([6.0, 4.0], 2, 0)
                    _set(col, aa)
                    p.stroke()
        elif s["kind"] == "text":
            b = s.get("bg")
            pop = 0.86 + 0.14 * _ease(frac)
            al = _ease(frac) * a0
            if b:
                cx, cy = (b[0] + b[2]) / 2 * k, (b[1] + b[3]) / 2 * k
                w, h = (b[2] - b[0]) * k * pop, (b[3] - b[1]) * k * pop
                bg = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(cx - w / 2, cy - h / 2, w, h), 4, 4)
                _set(col, 0.9 * al, fill=True)
                bg.fill()
            _font_attr(s["text"], s.get("size", 10.5) * pop, (1, 1, 1), al, 0.5).drawAtPoint_((s["x"] * k, s["y"] * k))
        if pen and head is not None:
            # the pen tip: a soft glow where the line is being drawn
            hx, hy = head
            for rad, aa in ((9, 0.10), (5, 0.22), (2.2, 0.95)):
                _set(col if rad > 3 else (255, 255, 255), aa * a0, fill=True)
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(hx - rad, hy - rad, 2 * rad, 2 * rad)).fill()

    @objc.python_method
    def _card_y(self, r, k, W):
        if getattr(self, "_cy", None) is None or self._cy_for is not r:
            self._cy, self._cy_for = _card_y_for(r, k, W), r
        return self._cy

    @objc.python_method
    def _fund_card(self, f, x, y, W, a):
        """Fundamental scorecard: overall score, valuation call, a bar per area, key ratios."""
        if a <= 0:
            return
        H = _fund_height(f)
        card = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, W, H), 14, 14)
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.035, 0.04, 0.06, 0.88 * a).setFill()
        card.fill()
        NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, 0.10 * a).setStroke()
        card.setLineWidth_(1.0)
        card.stroke()
        GOOD, OK, WEAK = (0.30, 0.85, 0.55), (1.0, 0.75, 0.25), (0.96, 0.36, 0.38)
        colf = lambda sc: GOOD if sc >= 7.5 else OK if sc >= 5 else WEAK  # noqa: E731
        tx = x + 18
        yy = y + 14
        _font_attr(f"FUNDAMENTALS  ·  {f['name'][:28].upper()}", 9.5, (0.6, 0.62, 0.68), a, 0.6, kern=1.2).drawAtPoint_((tx, yy))
        yy += 20
        ov = f.get("overall")
        if ov is not None:
            big = _font_attr(f"{ov:.1f}", 24, colf(ov), a, 0.5)
            big.drawAtPoint_((tx, yy - 4))
            _font_attr("/10", 12, (0.6, 0.62, 0.68), a, 0.3).drawAtPoint_((tx + big.size().width + 2, yy + 8))
        vname, vv = f["valuation"]
        vcol = {"good": GOOD, "ok": OK, "weak": WEAK}[vv]
        lab = _font_attr(vname, 11.5, vcol, a, 0.6)
        lw = lab.size().width + 22
        pill = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x + W - 18 - lw, yy, lw, 24), 12, 12)
        r_, g_, b_ = vcol
        NSColor.colorWithSRGBRed_green_blue_alpha_(r_, g_, b_, 0.16 * a).setFill()
        pill.fill()
        lab.drawAtPoint_((x + W - 18 - lw + 11, yy + 4.5))
        yy += 40
        bw = W - 18 - 110 - 40
        for name, sc, _ in f["areas"]:
            _font_attr(name, 11.5, (0.82, 0.84, 0.88), a, 0.3).drawAtPoint_((tx, yy))
            bx = tx + 84
            NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, 0.08 * a).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(bx, yy + 5, bw, 6), 3, 3).fill()
            c = colf(sc)
            NSColor.colorWithSRGBRed_green_blue_alpha_(c[0], c[1], c[2], 0.95 * a).setFill()
            NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(bx, yy + 5, bw * sc / 10 * min(1.0, a * 1.2), 6), 3, 3).fill()
            _font_attr(f"{sc:.0f}", 11.5, c, a, 0.6).drawAtPoint_((bx + bw + 10, yy))
            yy += 18
        yy += 10
        NSColor.colorWithSRGBRed_green_blue_alpha_(1, 1, 1, 0.07 * a).setFill()
        NSBezierPath.bezierPathWithRect_(NSMakeRect(tx, yy - 5, W - 36, 1)).fill()
        colw = (W - 36) / 2
        for i, (k_, v_) in enumerate(f["ratios"]):
            cx = tx + (i % 2) * colw
            cy = yy + (i // 2) * 18
            _font_attr(k_, 11, (0.58, 0.6, 0.66), a, 0.2).drawAtPoint_((cx, cy))
            vv_ = _font_attr(v_, 11.5, (1, 1, 1), a, 0.5)
            vv_.drawAtPoint_((cx + colw - 12 - vv_.size().width, cy))

    @objc.python_method
    def _card(self, r, k, now):
        """Explanation card in the top-left of the chart: step tag, title, typed-out note, progress dots."""
        s = self.steps[self.step]
        el = now - self.step_t
        plot = r["plot"]
        W = min(360.0, (plot[2] - plot[0]) * k * 0.42)
        x = plot[0] * k + 14
        y = self._card_y(r, k, W)
        appear = _ease(el / 0.35)
        a = self.fade * appear
        note = s["note"]
        shown = note[:max(0, int((el - 0.3) * TYPE_CPS))]
        tag_txt, title_txt = s["tag"], s["title"]
        if self.silent:                                   # draw-only pass: no explanation text
            shown = ""
        if self.ask:                                      # all drawn: offer to explain
            tag_txt, title_txt = "DONE", ("Explain kar doon?" if getattr(self, "hi", True) else "Shall I explain it?")
            shown = ("Analysis draw ho gaya. 'Haan' boliye to har step samjhaata hoon." if getattr(self, "hi", True)
                     else "The analysis is drawn. Say 'yes' and I'll walk you through each step.")
            appear, a = 1.0, self.fade
        tag = _font_attr(f"ULTRON  ·  {tag_txt}", 9.5, (0.45, 0.85, 1.0), a, 0.6, kern=1.4)
        title = _font_attr(title_txt, 15, (1, 1, 1), a, 0.55)
        body_full = _font_attr(note, 12, (0.86, 0.88, 0.92), a, 0.0, wrap=True)
        if getattr(self, "_bh_for", None) is not self.steps:
            self._bh_for = self.steps
            self._bh = max(_font_attr(st["note"], 12, (1, 1, 1), 1, 0.0, wrap=True).boundingRectWithSize_options_(
                (W - 32, 4000), NSStringDrawingUsesLineFragmentOrigin).size.height for st in self.steps)
        bh = self._bh if not (self.silent and not self.ask) else 0
        H = 16 + 14 + 6 + 20 + 6 + bh + 22 + 10
        yy = y + (1 - appear) * -8
        fund = getattr(self, "fund", None)
        if fund:
            fh = _fund_height(fund)
            top_side = y < (plot[1] + plot[3]) / 2 * k
            fy = (y + H + 10) if top_side else (y - fh - 10)
            if not top_side:
                pass
            self._fund_card(fund, x, fy, W, self.fade * _ease((now - getattr(self, "fund_t", now)) / 0.5))
        card = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, yy, W, H), 14, 14)
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.035, 0.04, 0.06, 0.88 * a).setFill()
        card.fill()
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.45, 0.85, 1.0, 0.28 * a).setStroke()
        card.setLineWidth_(1.0)
        card.stroke()
        # accent bar
        bar = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x + 12, yy + 16, 3, H - 32), 1.5, 1.5)
        NSColor.colorWithSRGBRed_green_blue_alpha_(0.45, 0.85, 1.0, 0.9 * a).setFill()
        bar.fill()
        tx = x + 24
        tag.drawAtPoint_((tx, yy + 14))
        title.drawAtPoint_((tx, yy + 32))
        body = _font_attr(shown, 12, (0.86, 0.88, 0.92), a, 0.0, wrap=True)
        body.drawWithRect_options_(NSMakeRect(tx, yy + 58, W - 36, bh + 4), NSStringDrawingUsesLineFragmentOrigin)
        # progress: one dot per step
        n = len(self.steps)
        dx = tx
        dy = yy + H - 16
        for i in range(n):
            on = i <= self.step
            w = 14 if i == self.step else 5
            p = NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(dx, dy, w, 5), 2.5, 2.5)
            NSColor.colorWithSRGBRed_green_blue_alpha_(0.45, 0.85, 1.0, (0.95 if on else 0.22) * a).setFill()
            p.fill()
            dx += w + 5


def _fund_height(f):
    return 16 + 14 + 8 + 30 + 10 + 18 * len(f["areas"]) + 10 + 18 * ((len(f["ratios"]) + 1) // 2) + 14


def _card_y_for(r, k, W, H=150):
    """Top-left (below the chart's symbol header) unless the candles there would be hidden: then bottom-left."""
    plot = r["plot"]
    top = plot[1] * k + 40
    bot = plot[3] * k - H - 14
    x1 = plot[0] * k + 14 + W
    from marketnotch.chart.draw import price_y
    bars = [b for b in (r.get("bars") or []) if "x" in b and b["x"] * k < x1]
    hit_top = hit_bot = 0
    for b in bars:
        yh, yl = price_y(r, b["high"]), price_y(r, b["low"])
        hit_top += yh is not None and yh * k < top + H
        hit_bot += yl is not None and yl * k > bot

    return top if hit_top <= hit_bot else bot


def make_window():
    w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(NSMakeRect(0, 0, 100, 100),
                                                                     NSWindowStyleMaskBorderless,
                                                                     NSBackingStoreBuffered, False)
    w.setOpaque_(False)
    w.setBackgroundColor_(NSColor.clearColor())
    w.setIgnoresMouseEvents_(True)
    w.setHasShadow_(False)
    w.setLevel_(3)        # floating, under ULTRON's notch
    w.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary
                             | NSWindowCollectionBehaviorIgnoresCycle | NSWindowCollectionBehaviorFullScreenAuxiliary)
    v = DoodleView.alloc().initWithFrame_(NSMakeRect(0, 0, 100, 100))
    w.setContentView_(v)
    return w, v


# ====================================================================== controller
class Walkthrough:
    """Runs the steps: draws step i, speaks it, moves on when both the drawing and the voice are done."""
    HOLD_S = 150       # drawings stay this long after the last step, then fade

    def __init__(self, speaker):
        self.speaker = speaker
        self.win, self.view = make_window()
        self.active = False
        self.hi = False
        self.done_at = 0.0
        self.wid = None
        self._follow_t = 0.0

    def start(self, reading: dict, hi: bool, only: Optional[set] = None, silent: bool = True,
              on_drawn=None) -> bool:
        """silent=True: draw every step one by one without explaining, then ask "explain kar doon?" (on_drawn)."""
        self._last = (reading, hi, only)
        self.on_drawn = on_drawn
        win = reading.get("window") or {}
        if not win.get("wid"):
            return False
        steps = build_steps(reading, hi, only)
        if not steps:
            return False
        self.hi = hi
        self.wid = win["wid"]
        v = self.view
        v.reading, v.steps, v.step, v.fade = reading, steps, -1, 1.0
        v.silent, v.ask, v.hi = silent, False, hi
        self.active = True
        self.done_at = 0.0
        v.fund = None          # (fundamentals side card removed on the owner's request, 9 Dec)
        self._place(force=True)
        self.win.orderFrontRegardless()
        self._next()
        return True

    def _fetch_fund(self, reading):
        """Looks up the chart's symbol; for an NSE stock, loads the fundamental scorecard in the background."""
        import threading
        sym = ((reading.get("meta") or {}).get("symbol") or "").strip()
        if not sym:
            return
        gen = id(reading)
        self._fund_gen = gen

        def work():
            try:
                from . import symbols
                from .research import scorecard
                found = symbols.find(sym)
                if not found or found[0].kind != "stock":
                    return
                inst = found[0]
                sc = scorecard(inst.nse or inst.yahoo.replace(".NS", ""))
                if sc and self._fund_gen == gen:
                    self.view.fund = sc
                    self.view.fund_t = time.time()
                    print(f"chart: fundamentals card for {inst.name}", flush=True)
            except Exception as e:  # noqa: BLE001
                print("chart: fundamentals failed", e, flush=True)
        threading.Thread(target=work, daemon=True).start()

    def explain(self) -> bool:
        """Replay the same drawing step by step, this time explaining each step aloud."""
        last = getattr(self, "_last", None)
        if not last:
            return False
        reading, hi, only = last
        return self.start(reading, hi, only, silent=False)

    def stop(self):
        self.active = False
        self.done_at = 0.0
        self.view.reading = None
        self.view.step = -1
        self.win.orderOut_(None)

    def _next(self):
        v = self.view
        v.step += 1
        v.step_t = time.time()
        s = v.steps[v.step]
        if v.silent:
            return
        from .lang import for_speech
        self.speaker.say(for_speech(s["say"], self.hi), self.hi)

    def _place(self, force=False):
        from marketnotch.app import capture
        w = capture.window(self.wid)
        if w is None or not w.on_screen:
            return False
        H = capture.main_screen_height()
        fr = NSMakeRect(w.x, H - w.y - w.h, w.w, w.h)
        if force or self.win.frame() != fr:
            self.win.setFrame_display_(fr, False)
            self.view.setFrame_(NSMakeRect(0, 0, w.w, w.h))
        return True

    def tick(self):
        """Called by ULTRON's animation clock (40 Hz)."""
        if self.view.reading is None:
            return
        now = time.time()
        if now - self._follow_t > 0.25:
            self._follow_t = now
            if not self._place():
                self.stop()
                return
        v = self.view
        if self.active and v.step_done():
            waiting_voice = (not self.speaker.muted) and self.speaker.speaking()
            min_s = 2.2 if self.speaker.muted is False else 1.6 + len(v.steps[v.step]["note"]) / 18
            if v.silent:
                min_s, waiting_voice = 0.9, False
            if not waiting_voice and now - v.step_t > min_s:
                if v.step + 1 < len(v.steps):
                    self._next()
                else:
                    self.active = False
                    self.done_at = now
                    if v.silent:
                        v.ask = True
                        cb = getattr(self, "on_drawn", None)
                        if cb:
                            cb()
        if not self.active and self.done_at and now - self.done_at > self.HOLD_S:
            v.fade -= 0.03
            if v.fade <= 0:
                self.stop()
                return
        v.setNeedsDisplay_(True)
