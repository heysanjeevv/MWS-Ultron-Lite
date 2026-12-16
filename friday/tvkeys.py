"""TradingView by keyboard, no AI needed: when TradingView is the front window, short voice commands become its own
shortcuts (interval, symbol, indicator search, drawing tools, undo, reset). Read-only on brokers is untouched: this
only ever types into a window whose title says TradingView."""
from __future__ import annotations

import re
import time
from typing import Optional

from . import operate as OPR

INDICATORS = {"rsi": "Relative Strength Index", "macd": "MACD", "vwap": "VWAP", "supertrend": "Supertrend",
              "super trend": "Supertrend", "bollinger": "Bollinger Bands", "ema": "Moving Average Exponential",
              "sma": "Moving Average", "moving average": "Moving Average", "volume": "Volume", "atr": "Average True Range",
              "stochastic": "Stochastic", "adx": "Average Directional Index", "ichimoku": "Ichimoku Cloud",
              "pivot": "Pivot Points Standard", "volume profile": "Volume Profile Visible Range"}

TOOLS = [  # (words, TradingView's default shortcut on a Mac, label)
    (r"horizontal\s*line|h\s*line|level\s*line|seedhi\s*line", "alt+h", "horizontal line"),
    (r"trend\s*line|trendline", "alt+t", "trend line"),
    (r"fib|fibonacci", "alt+f", "Fibonacci"),
    (r"vertical\s*line", "alt+v", "vertical line"),
    (r"undo|wapas lo|galti", "cmd+z", "undo"),
    (r"reset\s*(chart|view)?|chart\s*reset", "alt+r", "reset view"),
    (r"log\s*scale", "alt+l", "log scale"),
    (r"auto\s*scale", "alt+a", "auto scale"),
    (r"full\s*screen|pura screen", "shift+f", "full screen"),
]


def tv_front() -> bool:
    return "tradingview" in OPR.front_title().lower()


def plan(text: str, found: list) -> Optional[dict]:
    """A TradingView command in the words -> {"keys": [...], "label": "..."}; None when it isn't one."""
    t = " " + text.lower() + " "
    if re.search(r"\b(kholo|khol|open)\b", t):          # 'TradingView kholo' stays the opener's job
        return None
    if re.search(r"desk|alert|watch\s*list|routine|excel|snapshot|explain|samjhao|analys", t):
        return None                                     # ULTRON's own features, not keystrokes
    from .chartdraw import wanted
    if wanted(t) and not re.search(r"\b(indicator|horizontal|trend\s*line|vertical)\b", t):
        return None                                     # 'order block dikhao' = her drawing, not TradingView's
    m = re.search(r"\b(indicator|lagao|add karo|add kar|laga do|daalo|daal do)\b", t)
    if m:
        for k in sorted(INDICATORS, key=len, reverse=True):
            if re.search(r"\b" + re.escape(k) + r"\b", t):
                return {"keys": [("key", "/"), ("wait", 0.7), ("type", INDICATORS[k]), ("wait", 1.3), ("key", "return"),
                                 ("wait", 0.5), ("key", "escape")], "label": INDICATORS[k]}
    for pat, combo, label in TOOLS:
        if re.search(pat, t):
            return {"keys": [("key", combo)], "label": label}
    iv = OPR._interval(t)
    if iv and re.search(r"(timeframe|time frame|karo|kar do|badlo|change|pe le|ka chart|interval)", t):
        txt = {"D": "1D", "W": "1W"}.get(iv, iv)
        return {"keys": [("type", txt), ("wait", 0.5), ("key", "return")], "label": f"{txt} interval"}
    if found and re.search(r"\b(symbol|badlo|change karo|pe jao|par jao|switch|chart lagao|chart dikhao|ka chart karo)\b", t):
        sym = OPR._tv_symbol(found[0])
        return {"keys": [("type", sym), ("wait", 1.2), ("key", "return")], "label": found[0].name}
    return None


def run(steps: list) -> bool:
    """Types the steps into the front window. Refuses anything but TradingView."""
    if not tv_front():
        return False
    time.sleep(0.25)
    for kind, v in steps:
        if kind == "wait":
            time.sleep(float(v))
        elif kind == "type":
            OPR._type(str(v))
        elif kind == "key":
            OPR._key_combo(str(v))
    return True
