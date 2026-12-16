"""Operator mode: Ultron works the Mac for you.

Level 1 (no AI, instant): "TradingView pe Reliance ka 15 minute chart kholo", "screener pe Tata Motors",
"chartink kholo", "YouTube kholo", "Notes app kholo" -> opens the page / app directly.

Level 2 (AI computer use): "TradingView pe RSI add karo", "screener pe ROE > 20 filter karo" ->
Claude (computer_toolset_20260801 on claude-opus-5-5) looks at screenshots and clicks / types step by step.
Needs ANTHROPIC_API_KEY in ~/Library/Application Support/Friday/.env, plus Screen Recording and Accessibility.

Safety, enforced here (not only asked of the model):
  - broker apps / sites (Kite, Angel, Groww, Upstox, Dhan, ...) are READ-ONLY: clicks, typing and keys are refused
  - Esc (held or tapped), "ruk jao" / "stop", or the stop button ends the run at the next step
  - at most MAX_TURNS model turns per task
and asked of the model: never type passwords / OTPs / card numbers, ask before send / submit / delete / pay.
"""
from __future__ import annotations

import base64
import json
import math
import re
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Callable, Optional

MODEL = "claude-opus-5-5"
MAX_TURNS = 40
BROKERS = ["kite", "zerodha", "angel one", "angelone", "angel broking", "groww", "upstox", "dhan", "5paisa",
           "fyers", "icicidirect", "icici direct", "hdfc securities", "kotak neo", "motilal", "sharekhan", "paytm money"]

SYSTEM = """You are Ultron's operator: you control the user's Mac (macOS) to finish the task he gave, then stop.
- This is macOS: keyboard shortcuts use cmd (key text like "cmd+l", "cmd+t", "cmd+space"), not ctrl.
- Prefer the open_url / open_app tools to reach a site or app; they are faster than clicking through menus.
- TradingView chart URLs: https://www.tradingview.com/chart/?symbol=NSE:RELIANCE&interval=15 (indices NSE:NIFTY,
  NSE:BANKNIFTY; gold OANDA:XAUUSD; interval minutes, or D / W).
- After each group of actions take a screenshot and check, in one short sentence, whether the step worked.
- Keep going until the task is done; do not ask the user anything you can work out from the screen.
- HARD RULES:
  * Never place, modify or cancel a trade or order, on any broker or app. Broker apps are read-only.
  * Never type passwords, OTPs, PINs, card or bank numbers. If a login is needed, stop and tell the user.
  * Before a final click that sends, submits, posts, publishes, deletes, pays or buys anything, STOP and reply with
    one line starting "CONFIRM:" that says exactly what you are about to do. Do nothing else in that turn.
- When done, reply with one or two short sentences (Hinglish if the task was in Hinglish, else English) saying what
  you did and what is on screen now. No markdown."""

TOOLS = [
    {"type": "computer_toolset_20260801", "configs": {"zoom": {"enabled": False}}},
    {"name": "open_url", "description": "Open a web page in the user's default browser.",
     "input_schema": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"],
                      "additionalProperties": False}},
    {"name": "open_app", "description": "Open (or bring to the front) a Mac app by its name, e.g. 'Safari', 'Notes'.",
     "input_schema": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"],
                      "additionalProperties": False}},
]


# ============================================================== Level 1: open things directly
SITES = {"youtube": "https://www.youtube.com", "gmail": "https://mail.google.com", "google": "https://www.google.com",
         "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai", "twitter": "https://x.com",
         "instagram": "https://www.instagram.com", "linkedin": "https://www.linkedin.com",
         "github": "https://github.com", "chartink": "https://chartink.com/screeners",
         "moneycontrol": "https://www.moneycontrol.com", "screener": "https://www.screener.in",
         "nse": "https://www.nseindia.com", "bse": "https://www.bseindia.com",
         "tradingview": "https://www.tradingview.com/chart/", "investing": "https://in.investing.com",
         "economic times": "https://economictimes.indiatimes.com/markets", "whatsapp": "https://web.whatsapp.com",
         "kite": "https://kite.zerodha.com", "groww": "https://groww.in", "angel one": "https://www.angelone.in"}
W_OPEN = r"\b(kholo|khol do|kholiye|khol|open|chalu karo|chalu kar|launch|dikhao|dikha do|le chalo|par jao|pe jao)\b"
W_ACT = r"\b(click|type|likh|fill|filter|add|laga|lagao|select|scroll|search|download|save|indicator|draw|set|" \
        r"change|badlo|badal|timeframe|copy|paste|bhejo|send|delete|hatao|zoom)\b"
W_EXPLICIT = r"\b(operator|operate|khud kar|mere liye kar|screen pe kar|computer pe kar|mac pe kar)\b"


def _interval(t: str) -> Optional[str]:
    m = re.search(r"(\d+)\s*(min|minute|minut|m\b|मिनट)", t)
    if m:
        return m.group(1)
    m = re.search(r"(\d+)\s*(hour|hr|ghanta|ghante|h\b|घंटे)", t)
    if m:
        return str(int(m.group(1)) * 60)
    if re.search(r"\b(daily|day|din|1d)\b", t):
        return "D"
    if re.search(r"\b(weekly|week|hafta)\b", t):
        return "W"
    return None


def _tv_symbol(inst) -> str:
    y = getattr(inst, "yahoo", "") or ""
    special = {"^NSEI": "NSE:NIFTY", "^NSEBANK": "NSE:BANKNIFTY", "^BSESN": "BSE:SENSEX", "^INDIAVIX": "NSE:INDIAVIX",
               "GC=F": "OANDA:XAUUSD", "SI=F": "OANDA:XAGUSD", "CL=F": "TVC:USOIL", "BTC-USD": "BITSTAMP:BTCUSD",
               "USDINR=X": "FX_IDC:USDINR", "^GSPC": "SP:SPX", "^IXIC": "NASDAQ:IXIC"}
    if y in special:
        return special[y]
    if y.endswith(".NS"):
        return "NSE:" + y[:-3]
    if y.endswith(".BO"):
        return "BSE:" + y[:-3]
    return y


def _apps() -> dict:
    out = {}
    for d in ("/Applications", "/System/Applications", "/System/Applications/Utilities", str(Path.home() / "Applications")):
        try:
            for p in Path(d).iterdir():
                if p.suffix == ".app":
                    out[p.stem.lower()] = p.stem
        except OSError:
            pass
    return out


def quick(text: str, found: list) -> Optional[dict]:
    """A plain 'open X' request -> {"url"| "app", "label", "sym"}; None when it needs more than opening."""
    t = " " + text.lower() + " "
    if not re.search(W_OPEN, t) or re.search(W_ACT, t):
        return None
    stock = found[0] if found else None
    if re.search(r"trading\s*view|tradingview|ट्रेडिंग\s*व्यू", t):
        url = "https://www.tradingview.com/chart/"
        q = {}
        if stock:
            q["symbol"] = _tv_symbol(stock)
        iv = _interval(t)
        if iv:
            q["interval"] = iv
        if q:
            url += "?" + urllib.parse.urlencode(q)
        return {"url": url, "label": "TradingView" + (f" · {stock.name}" if stock else "")}
    if "screener" in t:
        if stock and getattr(stock, "kind", "") == "stock":
            sym = stock.yahoo.split(".")[0]
            return {"url": f"https://www.screener.in/company/{urllib.parse.quote(sym)}/consolidated/",
                    "label": f"Screener · {stock.name}", "sym": stock}
        return {"url": SITES["screener"], "label": "Screener"}
    if re.search(r"\bnse\b", t) and stock and getattr(stock, "kind", "") == "stock":
        return {"url": "https://www.nseindia.com/get-quotes/equity?symbol=" + urllib.parse.quote(stock.yahoo.split(".")[0]),
                "label": f"NSE · {stock.name}"}
    for k in sorted(SITES, key=len, reverse=True):
        if re.search(r"\b" + re.escape(k) + r"\b", t):
            return {"url": SITES[k], "label": k.title()}
    apps = _apps()
    words = re.sub(W_OPEN, " ", t)
    words = re.sub(r"\b(app|application|ko|ka|ki|zara|please|plz|friday|ultron|altron|mera|meri|wala|wali)\b", " ", words).split()
    for n in range(min(3, len(words)), 0, -1):                 # longest app name first ("visual studio code")
        for i in range(len(words) - n + 1):
            k = " ".join(words[i:i + n])
            if k in apps and len(k) > 2:
                return {"app": apps[k], "label": apps[k]}
    return None


def open_target(q: dict) -> bool:
    try:
        if q.get("url"):
            subprocess.Popen(["open", q["url"]])
        else:
            subprocess.Popen(["open", "-a", q["app"]])
        return True
    except Exception as e:  # noqa: BLE001
        print("operator open:", repr(e), flush=True)
        return False


def wants_operator(text: str) -> bool:
    t = " " + text.lower() + " "
    if re.search(W_EXPLICIT, t):
        return True
    site = re.search(r"trading\s*view|tradingview|screener|chartink|youtube|chrome|safari|browser|excel|sheet|notes|"
                     r"website|page|tab|window|finder|folder|file", t)
    return bool(site and re.search(W_ACT, t))


# ============================================================== Level 2: the computer-use loop
def _key() -> Optional[str]:
    import os
    from .llm import _env
    return {**_env(), **os.environ}.get("ANTHROPIC_API_KEY")


def permissions() -> dict:
    out = {"screen": False, "ax": False}
    try:
        import Quartz
        out["screen"] = bool(Quartz.CGPreflightScreenCaptureAccess())
    except Exception:  # noqa: BLE001
        pass
    try:
        from . import modtap
        out["ax"] = bool(modtap.trusted(False))
    except Exception:  # noqa: BLE001
        pass
    return out


def _fit(w: float, h: float, max_edge=2576, max_tokens=4784):
    """Largest aspect-preserving size the model takes without resizing (from the vision-coordinates guide)."""
    def fits(a, b):
        return (math.ceil(a / 28) * 28 <= max_edge and math.ceil(b / 28) * 28 <= max_edge
                and math.ceil(a / 28) * math.ceil(b / 28) <= max_tokens)
    w, h = int(w), int(h)
    if fits(w, h):
        return w, h
    aspect = w / h
    lo, hi = 1, w
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


class Screen:
    """Screenshots of the main display at a model-friendly size, and coordinate mapping back to screen points."""
    def __init__(self):
        from AppKit import NSScreen
        f = NSScreen.screens()[0].frame()
        self.pw, self.ph = f.size.width, f.size.height          # points (what CGEvent uses)
        self.w, self.h = _fit(min(self.pw, 1456), min(self.ph, 1456 * self.ph / self.pw))
        self.sx, self.sy = self.pw / self.w, self.ph / self.h

    def to_screen(self, x, y):
        x = max(0, min(self.w - 1, float(x)))
        y = max(0, min(self.h - 1, float(y)))
        return x * self.sx, y * self.sy

    def to_model(self, x, y):
        return round(x / self.sx), round(y / self.sy)

    def shot(self) -> str:
        import Quartz
        from AppKit import NSBitmapImageRep
        img = Quartz.CGWindowListCreateImage(Quartz.CGRectInfinite, Quartz.kCGWindowListOptionOnScreenOnly,
                                             Quartz.kCGNullWindowID, Quartz.kCGWindowImageDefault)
        if img is None:
            raise RuntimeError("screen capture failed (Screen Recording permission?)")
        cs = Quartz.CGColorSpaceCreateDeviceRGB()
        ctx = Quartz.CGBitmapContextCreate(None, self.w, self.h, 8, 0, cs, Quartz.kCGImageAlphaPremultipliedLast)
        Quartz.CGContextSetInterpolationQuality(ctx, Quartz.kCGInterpolationHigh)
        Quartz.CGContextDrawImage(ctx, Quartz.CGRectMake(0, 0, self.w, self.h), img)
        small = Quartz.CGBitmapContextCreateImage(ctx)
        rep = NSBitmapImageRep.alloc().initWithCGImage_(small)
        data = rep.representationUsingType_properties_(3, {"NSImageCompressionFactor": 0.72})   # 3 = JPEG
        return base64.b64encode(bytes(data)).decode()


# ---- keyboard / mouse through Quartz events
_KEYS = {"return": 36, "enter": 36, "tab": 48, "space": 49, "backspace": 51, "delete": 51, "escape": 53, "esc": 53,
         "left": 123, "right": 124, "down": 125, "up": 126, "home": 115, "end": 119, "pageup": 116, "page_up": 116,
         "pagedown": 121, "page_down": 121, "forwarddelete": 117, "f1": 122, "f2": 120, "f3": 99, "f4": 118,
         "f5": 96, "f6": 97, "f7": 98, "f8": 100, "f9": 101, "f10": 109, "f11": 103, "f12": 111,
         "a": 0, "s": 1, "d": 2, "f": 3, "h": 4, "g": 5, "z": 6, "x": 7, "c": 8, "v": 9, "b": 11, "q": 12, "w": 13,
         "e": 14, "r": 15, "y": 16, "t": 17, "1": 18, "2": 19, "3": 20, "4": 21, "6": 22, "5": 23, "=": 24, "9": 25,
         "7": 26, "-": 27, "8": 28, "0": 29, "]": 30, "o": 31, "u": 32, "[": 33, "i": 34, "p": 35, "l": 37, "j": 38,
         "'": 39, "k": 40, ";": 41, "\\": 42, ",": 43, "/": 44, "n": 45, "m": 46, ".": 47, "`": 50,
         "minus": 27, "equal": 24, "comma": 43, "period": 47, "slash": 44}


def _flags(mods: str) -> int:
    import Quartz
    f = 0
    for m in re.split(r"[+\s]+", (mods or "").lower()):
        if m in ("cmd", "command", "super", "meta", "win"):
            f |= Quartz.kCGEventFlagMaskCommand
        elif m in ("ctrl", "control"):
            f |= Quartz.kCGEventFlagMaskControl
        elif m in ("alt", "option", "opt"):
            f |= Quartz.kCGEventFlagMaskAlternate
        elif m == "shift":
            f |= Quartz.kCGEventFlagMaskShift
        elif m == "fn":
            f |= Quartz.kCGEventFlagMaskSecondaryFn
    return f


def _post(e):
    import Quartz
    Quartz.CGEventPost(Quartz.kCGHIDEventTap, e)


def _cursor():
    import Quartz
    p = Quartz.CGEventGetLocation(Quartz.CGEventCreate(None))
    return p.x, p.y


def _move(x, y):
    import Quartz
    _post(Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventMouseMoved, (x, y), 0))


def _click(x, y, button="left", n=1, mods=""):
    import Quartz
    kind = {"left": (Quartz.kCGEventLeftMouseDown, Quartz.kCGEventLeftMouseUp, Quartz.kCGMouseButtonLeft),
            "right": (Quartz.kCGEventRightMouseDown, Quartz.kCGEventRightMouseUp, Quartz.kCGMouseButtonRight),
            "middle": (Quartz.kCGEventOtherMouseDown, Quartz.kCGEventOtherMouseUp, Quartz.kCGMouseButtonCenter)}[button]
    fl = _flags(mods)
    _move(x, y)
    time.sleep(0.03)
    for i in range(1, n + 1):
        for typ in kind[:2]:
            e = Quartz.CGEventCreateMouseEvent(None, typ, (x, y), kind[2])
            Quartz.CGEventSetIntegerValueField(e, Quartz.kCGMouseEventClickState, i)
            if fl:
                Quartz.CGEventSetFlags(e, fl)
            _post(e)
            time.sleep(0.02)
        time.sleep(0.05)


def _key_combo(combo: str, repeat=1):
    import Quartz
    parts = [p for p in re.split(r"\+", combo.strip()) if p]
    if not parts:
        return
    key = parts[-1].strip()
    mods = "+".join(parts[:-1])
    code = _KEYS.get(key.lower())
    if code is None and len(key) == 1:
        _type(key)
        return
    if code is None:
        raise ValueError(f"unknown key {key!r}")
    fl = _flags(mods)
    for _ in range(max(1, min(100, int(repeat or 1)))):
        for down in (True, False):
            e = Quartz.CGEventCreateKeyboardEvent(None, code, down)
            Quartz.CGEventSetFlags(e, fl)
            _post(e)
            time.sleep(0.015)
        time.sleep(0.02)


def _type(text: str):
    import Quartz
    for i in range(0, len(text), 16):
        chunk = text[i:i + 16]
        for down in (True, False):
            e = Quartz.CGEventCreateKeyboardEvent(None, 0, down)
            Quartz.CGEventKeyboardSetUnicodeString(e, len(chunk), chunk)
            _post(e)
        time.sleep(0.02)


def _scroll(direction, amount, x=None, y=None, mods=""):
    import Quartz
    if x is not None:
        _move(x, y)
        time.sleep(0.03)
    n = max(1, min(30, int(amount or 3)))
    dy = {"up": 1, "down": -1}.get(direction, 0) * 3
    dx = {"left": 1, "right": -1}.get(direction, 0) * 3
    for _ in range(n):
        e = Quartz.CGEventCreateScrollWheelEvent(None, Quartz.kCGScrollEventUnitLine, 2, dy, dx)
        if mods:
            Quartz.CGEventSetFlags(e, _flags(mods))
        _post(e)
        time.sleep(0.02)


def _drag(x0, y0, x1, y1, mods=""):
    import Quartz
    fl = _flags(mods)
    _move(x0, y0)
    time.sleep(0.05)
    e = Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDown, (x0, y0), Quartz.kCGMouseButtonLeft)
    if fl:
        Quartz.CGEventSetFlags(e, fl)
    _post(e)
    for k in range(1, 13):
        xi, yi = x0 + (x1 - x0) * k / 12, y0 + (y1 - y0) * k / 12
        _post(Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseDragged, (xi, yi), Quartz.kCGMouseButtonLeft))
        time.sleep(0.015)
    _post(Quartz.CGEventCreateMouseEvent(None, Quartz.kCGEventLeftMouseUp, (x1, y1), Quartz.kCGMouseButtonLeft))


def _esc_down() -> bool:
    try:
        import Quartz
        return bool(Quartz.CGEventSourceKeyState(Quartz.kCGEventSourceStateCombinedSessionState, 53))
    except Exception:  # noqa: BLE001
        return False


def front_title() -> str:
    """Frontmost app name + its top window title (for the broker read-only guard)."""
    try:
        import Quartz
        from AppKit import NSWorkspace
        app = NSWorkspace.sharedWorkspace().frontmostApplication()
        name, pid = str(app.localizedName() or ""), app.processIdentifier()
        wins = Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly
                                                 | Quartz.kCGWindowListExcludeDesktopElements, Quartz.kCGNullWindowID)
        for w in wins or []:
            if w.get("kCGWindowOwnerPID") == pid and w.get("kCGWindowLayer", 1) == 0:
                return f"{name} — {w.get('kCGWindowName') or ''}"
        return name
    except Exception:  # noqa: BLE001
        return ""


def is_broker(title: str) -> bool:
    t = (title or "").lower()
    return any(b in t for b in BROKERS)


class Operator:
    """One task at a time, run on a worker thread. Callbacks: status(str), done(text, ok)."""
    def __init__(self):
        self.running = False
        self.cancel = False
        self.pending: Optional[dict] = None          # a run paused on "CONFIRM:" waiting for the user's yes / no
        self.last_error = ""

    # ---- control
    def stop(self):
        self.cancel = True
        self.pending = None

    def start(self, task: str, status: Callable[[str], None], done: Callable[[str, bool], None], hindi=False):
        if self.running:
            done("Ek kaam already chal raha hai, boss. Pehle use rokiye ('ruk jao')." if hindi else
                 "I'm already working on a task. Say 'stop' first.", False)
            return
        msgs = [{"role": "user", "content": f"Task: {task}"}]
        self._spawn(msgs, status, done, hindi)

    def resume(self, yes: bool, status, done, hindi=False):
        p, self.pending = self.pending, None
        if not p:
            return False
        if not yes:
            done("Theek hai, maine woh step nahi kiya." if hindi else "Okay, I didn't do that step.", True)
            return True
        msgs = p["msgs"] + [{"role": "user", "content": "Yes, the user confirmed. Go ahead with that step, then finish."}]
        self._spawn(msgs, status, done, hindi)
        return True

    def _spawn(self, msgs, status, done, hindi):
        self.running, self.cancel = True, False
        threading.Thread(target=self._run, args=(msgs, status, done, hindi), daemon=True).start()

    # ---- API
    def _call(self, key: str, msgs: list) -> dict:
        body = {"model": MODEL, "max_tokens": 16000, "system": SYSTEM, "tools": TOOLS, "messages": msgs,
                "thinking": {"type": "adaptive"}, "output_config": {"effort": "medium"},
                "fallbacks": "default"}
        req = urllib.request.Request("https://api.anthropic.com/v1/messages", data=json.dumps(body).encode(),
                                     headers={"x-api-key": key, "anthropic-version": "2023-06-01",
                                              "anthropic-beta": "server-side-fallback-2026-07-01",
                                              "content-type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:400]
            raise RuntimeError(f"API {e.code}: {detail}") from None

    # ---- the loop
    def _run(self, msgs, status, done, hindi):
        key = _key()
        scr = Screen()
        try:
            for turn in range(MAX_TURNS):
                if self.cancel or _esc_down():
                    done("Ruk gayi, boss." if hindi else "Stopped.", True)
                    return
                status("Soch raha hoon…" if hindi else "Thinking…")
                j = self._call(key, msgs)
                content = j.get("content") or []
                msgs.append({"role": "assistant", "content": content})       # unchanged: thinking blocks included
                if j.get("stop_reason") == "refusal":
                    done("Yeh kaam main nahi kar sakta." if hindi else "I can't do that one.", False)
                    return
                calls = [b for b in content if b.get("type") == "tool_use"]
                text = " ".join(b.get("text", "") for b in content if b.get("type") == "text").strip()
                if text and calls:
                    status(text[:90])
                if not calls:
                    if text.upper().startswith("CONFIRM:"):
                        self.pending = {"msgs": msgs}
                        q = text[8:].strip()
                        done((f"Confirm kijiye, boss: {q} Haan bolun to karta hoon." if hindi else
                              f"Please confirm: {q} Say yes and I'll do it."), True)
                        return
                    done(text or ("Ho gaya, boss." if hindi else "Done."), True)
                    return
                results, failed = [], False
                for b in calls:
                    if failed or self.cancel or _esc_down():
                        results.append(self._res(b, "Not executed: an earlier action failed or the user stopped me.",
                                                 err=True))
                        failed = True
                        continue
                    try:
                        out = self._do(b, scr, status, hindi)
                        results.append(self._res(b, out))
                    except Exception as e:  # noqa: BLE001
                        results.append(self._res(b, f"Error: {e}", err=True))
                        failed = True
                msgs.append({"role": "user", "content": results})
                time.sleep(0.25)
            done("Bahut steps ho gaye, maine yahin rok diya." if hindi else "That took too many steps; I stopped.", False)
        except Exception as e:  # noqa: BLE001
            self.last_error = str(e)
            print("operator:", repr(e)[:300], flush=True)
            done(("Operator mode me dikkat aayi: " if hindi else "Operator mode hit a problem: ") + str(e)[:140], False)
        finally:
            self.running = False

    @staticmethod
    def _res(b, out, err=False):
        r = {"type": "tool_result", "tool_use_id": b["id"]}
        if b.get("toolset_name"):
            r["toolset_name"] = b["toolset_name"]
        if isinstance(out, dict) and out.get("image"):
            r["content"] = [{"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                         "data": out["image"]}}]
        else:
            r["content"] = [{"type": "text", "text": str(out)}]
        if err:
            r["is_error"] = True
        return r

    def _do(self, b, scr: Screen, status, hindi):
        name, inp = b.get("name"), b.get("input") or {}
        if not b.get("toolset_name"):                      # our own tools
            if name == "open_url":
                url = str(inp.get("url", ""))
                if not url.startswith(("http://", "https://")):
                    raise ValueError("only http(s) links")
                status(("Khol raha hoon: " if hindi else "Opening ") + url[:60])
                subprocess.Popen(["open", url])
                time.sleep(2.0)
                return "Opened."
            if name == "open_app":
                status(("App khol raha hoon: " if hindi else "Opening ") + str(inp.get("name", "")))
                subprocess.run(["open", "-a", str(inp.get("name", ""))], timeout=10, check=True)
                time.sleep(1.5)
                return "Opened."
            raise ValueError(f"unknown tool {name}")
        # broker apps / sites: look, never touch
        if name in ("left_click", "right_click", "middle_click", "double_click", "triple_click", "left_click_drag",
                    "left_mouse_down", "left_mouse_up", "type", "key", "hold_key") and is_broker(front_title()):
            raise PermissionError("Blocked: Ultron is read-only on broker apps and sites (no clicks or typing there).")
        c = inp.get("coordinate")
        if name == "screenshot":
            status("Screen dekh raha hoon…" if hindi else "Looking at the screen…")
            return {"image": scr.shot()}
        if name in ("left_click", "right_click", "middle_click", "double_click", "triple_click"):
            x, y = scr.to_screen(*c) if c else _cursor()
            status("Click…")
            btn = {"right_click": "right", "middle_click": "middle"}.get(name, "left")
            n = {"double_click": 2, "triple_click": 3}.get(name, 1)
            _click(x, y, btn, n, inp.get("text", ""))
            time.sleep(0.35)
            return "OK"
        if name == "left_click_drag":
            x0, y0 = scr.to_screen(*inp["start_coordinate"])
            x1, y1 = scr.to_screen(*c)
            _drag(x0, y0, x1, y1, inp.get("text", ""))
            return "OK"
        if name == "mouse_move":
            _move(*scr.to_screen(*c))
            return "OK"
        if name in ("left_mouse_down", "left_mouse_up"):
            import Quartz
            x, y = _cursor()
            typ = Quartz.kCGEventLeftMouseDown if name == "left_mouse_down" else Quartz.kCGEventLeftMouseUp
            _post(Quartz.CGEventCreateMouseEvent(None, typ, (x, y), Quartz.kCGMouseButtonLeft))
            return "OK"
        if name == "cursor_position":
            x, y = scr.to_model(*_cursor())
            return f"{x}, {y}"
        if name == "scroll":
            xy = scr.to_screen(*c) if c else (None, None)
            _scroll(inp.get("scroll_direction", "down"), inp.get("scroll_amount", 3), *xy, mods=inp.get("text", ""))
            time.sleep(0.3)
            return "OK"
        if name == "type":
            status("Type kar raha hoon…" if hindi else "Typing…")
            _type(str(inp.get("text", "")))
            time.sleep(0.2)
            return "OK"
        if name == "key":
            _key_combo(str(inp.get("text", "")), inp.get("repeat", 1))
            time.sleep(0.3)
            return "OK"
        if name == "hold_key":
            import Quartz
            combo = str(inp.get("text", ""))
            code = _KEYS.get(combo.split("+")[-1].lower())
            if code is None:
                raise ValueError(f"unknown key {combo!r}")
            fl = _flags("+".join(combo.split("+")[:-1]))
            e = Quartz.CGEventCreateKeyboardEvent(None, code, True)
            Quartz.CGEventSetFlags(e, fl)
            _post(e)
            time.sleep(min(5.0, float(inp.get("duration", 1))))
            e = Quartz.CGEventCreateKeyboardEvent(None, code, False)
            _post(e)
            return "OK"
        if name == "wait":
            time.sleep(min(10.0, float(inp.get("duration", 1))))
            return "OK"
        raise ValueError(f"unsupported action {name}")


OP = Operator()
