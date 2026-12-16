"""ULTRON Lite's answer screen (owner, 16 Dec): while she answers, the board steps aside and the thing she is talking
about is drawn, as simple 2D motion graphics. "Nifty is down" brings Nifty's chart; "Sensex" brings Sensex's.

  start()   a new answer: its cards and every stock or index named in it become scenes
  follow()  called from the UI clock: which scene is due (by the word coming out of the speakers) and whether to redraw
  draw()    paints the scene; every part has its own delay, so the picture builds up and then stays still
The board comes back by itself a moment after she has finished, or at once with the "Market board" button."""
from __future__ import annotations

import re
import threading
import time

from . import lite as LT
from .lite_hud import AMBER, CYAN, GREEN, INK, LINE, MUTE, RED, SOFT, TEXT, T, bar, dot, num, pct, poly, ring, seg, tone

LINGER = 3.5                       # seconds the picture stays after the last word; then the board comes back by itself
PICKED = 15.0                      # … after you tapped a name to look at it again
BUILD = 2.6                        # seconds a scene takes to draw itself
SKIP = ("stop", "forget", "desk_open", "desk_close", "desk_layout", "desk_zoom", "desk_set", "desk_settings", "desk_tab",
        "desk_flash", "look_fav", "snapshot", "export", "tv_keys", "operate", "op_confirm", "chart_explain", "setname",
        "perm_screen", "perm_operator")


def ez(age, delay=0.0, dur=0.6):
    p = max(0.0, min(1.0, (age - delay) / dur))
    return 1 - (1 - p) ** 3


def bare(w):
    return re.sub(r"[^\w]+", "", w.lower())


class Show:
    def __init__(self, reply, hi):
        self.reply, self.hi = reply, hi
        self.scenes: list = []                       # {"k", "name", "at" (0..1 of the speech), ...}
        self.i, self.t0, self.born = 0, time.time(), time.time()
        self.last_voice = time.time()
        self.said, self._ws, self.word, self.word_t, self.prev = 0, None, "", 0.0, ""
        self.cues, self.todo, self.built = [], [], False   # (word number, scene) for the explanation that follows
        self.total = max(1, len((reply.speech or reply.text or "").split()))
        self.base = self.total                       # words of the first part: its scenes are placed within it
        self.alive = True

    def go(self, i):
        if i != self.i and 0 <= i < len(self.scenes):
            self.i, self.t0 = i, time.time()
            return True
        return False


# ------------------------------------------------------------------ what to show
def _cards(reply):
    """The answer's own cards as scenes, without the data that comes later."""
    out = []
    cards = list(reply.cards or [])
    for c in cards:
        k = c.get("type")
        if k in ("quote", "analysis", "chart") and c.get("price"):
            out.append({"k": "price", "name": str(c.get("name") or "").split(" · ")[0], "c": c})
        elif k == "facts" and c.get("tiles"):
            out.append({"k": "facts", "name": c.get("title") or "", "c": c})
        elif k == "table" and c.get("rows"):
            rows = c["rows"]
            if sum(1 for r in rows if len(r) > 2 and isinstance(r[2], (int, float))) >= 2:
                twin = all(" / " in str(r[1]) for r in rows) and "profit" in (c.get("title") or "").lower()
                out.append({"k": "quarters" if twin else "bars", "name": c.get("title") or "", "c": c})
            else:
                oi = all(re.search(r"CE .*PE ", str(r[1])) for r in rows if len(r) > 1)
                out.append({"k": "oi" if oi else "rows", "name": c.get("title") or "", "c": c})
        elif k == "checks" and c.get("rows"):
            out.append({"k": "checks", "name": c.get("title") or "", "c": c})
        elif k == "news" and c.get("items"):
            out.append({"k": "news", "name": c.get("title") or "", "c": c})
    # a company's facts and its quarters belong together
    f = next((s for s in out if s["k"] == "facts"), None)
    q = next((s for s in out if s["k"] == "quarters"), None)
    if f and q:
        f["q"] = q["c"]
        out.remove(q)
    return out


def mentions(speech, limit=6):
    """[(instrument, place in the speech 0..1)] for everything named in it, in order."""
    from . import symbols
    found = [i for i in symbols.find(speech, limit) if i.kind in ("index", "stock", "commodity", "fx", "crypto", "world")]
    if not re.search(r"dollar|usd|डॉलर", speech, re.I):
        found = [i for i in found if i.kind != "fx"]         # "368 rupees" is a price, not the currency
    ws, out, seen = speech.split(), [], {}

    def has(piece, y):
        if piece not in seen:
            seen[piece] = {x.yahoo for x in symbols.find(piece, 3)}
        return y in seen[piece]
    for inst in found:
        at = None
        for n in (2, 1, 3):                          # "Bank Nifty" before "Nifty"
            for k in range(len(ws) - n + 1):
                piece = " ".join(ws[k:k + n])
                if not (piece[:1].isupper() or re.match(r"[^\x00-\x7f]", piece)) or re.search(r"[.!?;]\s", piece):
                    continue
                if has(piece, inst.yahoo):
                    at = k
                    break
            if at is not None:
                break
        if at is not None:
            out.append((inst, at / max(1, len(ws))))
    return sorted(out, key=lambda q: q[1])


def _same(a, b):
    a, b = a.lower().replace(" 50", ""), b.lower().replace(" 50", "")
    return a == b or a.split()[:1] == b.split()[:1] and not (("bank" in a) ^ ("bank" in b))


def build(reply):
    """All scenes of an answer, ordered by when she gets to them."""
    sc = _cards(reply)
    named = mentions(reply.speech or reply.text or "")
    if reply.kind == "news" and sc:                  # names inside headlines are not the subject; the stock asked about is
        named = [(i, .55) for i, _ in named if i.name.lower() in sc[0]["name"].lower()][:1]
    for inst, at in named:
        have = next((s for s in sc if s["k"] == "price" and _same(s["name"], inst.name)), None)
        if have is not None:
            have.setdefault("inst", inst)
            have.setdefault("at", at)
            continue
        lead = next((s for s in sc if s["k"] != "price"), None)
        in_list = lead is not None and reply.kind not in ("update", "premarket", "postmarket", "quotes") and any(_same(str(r[0]), inst.name) for r in (lead["c"].get("rows") or []) if r)
        about = lead is not None and lead["k"] in ("facts", "checks", "rows", "oi") and (
            inst.name.split()[0].lower() in lead["name"].lower())
        if in_list or about or (reply.kind in ("fund", "research", "business", "results") and sc):
            continue                                 # already on screen: its row lights up instead
        if reply.kind in ("movers", "sectors", "compare", "returns", "options") and inst.kind == "index" and sc:
            continue                                 # "in the Nifty 50, the top gainer was…": the list is the subject
        sc.append({"k": "price", "name": inst.name, "c": {"unit": inst.unit}, "inst": inst, "at": at})
    rest = [s for s in sc if "at" not in s]
    for n, s in enumerate(rest):
        s["at"] = 0.0 if n == 0 and not any(q.get("at", 1) < 0.12 for q in sc if q is not s and "at" in q) else \
            (n + (0.0 if not any("at" in q for q in sc if q not in rest) else 0.6)) / (len(rest) + 0.6)
    sc.sort(key=lambda s: s["at"])
    if sc:
        sc[0]["at"] = 0.0
    return sc[:7]


def load(s):
    """The day's line, range and levels of one instrument (network, so off the main thread)."""
    from . import analysis, data, symbols
    inst = s.get("inst") or next(iter(symbols.find(s["name"], 1)), None)
    if inst is None:
        return
    s["inst"] = inst
    q = data.quote(inst.yahoo, inst.name)
    c = dict(s["c"], unit=inst.unit)
    if q:
        c.update(price=q.price, chg=q.change_pct, prev=q.prev_close, hi=q.day_high, lo=q.day_low, hi52=q.high52, lo52=q.low52)
    s["c"] = c
    b = data.bars(inst.yahoo, "5m", "1d")
    if b and len(b) > 5:
        pts = [(t, v) for t, v in zip(b.t, b.c) if v is not None]
        s["line"], s["ts"], s["day"] = [v for _, v in pts], [t for t, _ in pts], True
    elif len(c.get("spark") or []) > 2:
        s["line"], s["day"] = [v for v in c["spark"] if v is not None], False
    s["lt"] = time.time()
    if not c.get("support"):
        r = analysis.analyse(inst.yahoo, inst.name)
        if r:
            s["c"] = dict(s["c"], support=r.support, resistance=r.resistance, rsi=r.rsi, trend=r.trend)
            s["kt"] = time.time()


def start(app, reply):
    """A new answer arrived. Nothing to draw in it: the board (or the picture already there) stays."""
    sv = getattr(app, "stage_view", None)
    win = getattr(app, "stage_win", None)
    if sv is None or win is None or not win.isVisible() or reply.kind in SKIP or reply.extra.get("keep_board"):
        return
    show = Show(reply, reply.hindi)
    show.scenes = [s for s in _cards(reply)[:1]]      # at once, before the names in the speech are looked up
    if show.scenes:
        show.scenes[0]["at"] = 0.0
        sv.show = show
    elif getattr(sv, "show", None) is not None:
        sv.show.last_voice = time.time()

    def work():
        try:
            sc = build(reply)
            if not sc:
                show.built = True
                return
            if show.scenes and sc[0]["k"] == show.scenes[0]["k"] and sc[0]["name"] == show.scenes[0]["name"]:
                show.scenes[0].update(sc[0])
                sc[0] = show.scenes[0]
                show.scenes = sc
            else:
                show.scenes, show.t0 = sc, time.time()
            if show.alive:
                sv.show = show
            show.built = True
            for s in sc:
                if s["k"] == "price" and show.alive:
                    load(s)
        except Exception as e:  # noqa: BLE001           # a picture failing never takes the answer down with it
            print("answer screen:", repr(e), flush=True)
            show.built = True
    old = getattr(sv, "_show_made", None)
    if old is not None:
        old.alive = False
    sv._show_made = show
    threading.Thread(target=work, daemon=True).start()


WORLD = re.compile(r"s&p|nasdaq|dow\b|wall street|\bus\b|america|asia|nikkei|hang seng|crude|\boil\b|\bgold\b|dollar|rupee|global|world|duniya|videshi bazaar", re.I)
SECTOR = re.compile(r"sector|\bit stocks?\b|nifty it\b|psu bank|metal|pharma|auto\b|fmcg|realty|media", re.I)
REPORT = re.compile(r"report|filing|headline|khabar|\bnews\b|outlet|economic times|mint\b|ndtv|cnbc|businessline|business standard|reuters|moneycontrol", re.I)
OPTION = re.compile(r"\bpcr\b|option|max pain|call (writer|seller|side)|put (writer|seller|side)|open interest|\bput\b", re.I)
FLOW = re.compile(r"\bfiis?\b|\bdiis?\b|foreign (investor|fund)|domestic (investor|fund)", re.I)
LEVEL = re.compile(r"support|resistance|level|close (above|below|ke)|rsi|200.day|average|watch|nazar|trend", re.I)


def plan(reply, s):
    """The picture that belongs to one sentence of the explanation, from the same facts it was written from; None = keep."""
    try:
        return _plan(reply, s)
    except Exception as e:  # noqa: BLE001
        print("answer screen plan:", repr(e)[:160], flush=True)
        return None


def _plan(reply, s):
    from . import symbols
    g, hi, low = reply.extra.get("evid") or {}, reply.hindi, s.lower()
    m, a = g.get("market") or {}, g.get("asked") or {}
    mv = g.get("movers") or []
    short = lambda n: n.lower().split()[0] if n.split()[0].lower() not in ("state", "tata", "bajaj", "hdfc", "icici", "axis") else " ".join(n.lower().split()[:2])
    hit = sum(1 for n, _, _ in mv[:14] if short(n) in low)
    if mv and (hit >= 2 or (hit and re.search(r"\bpoints?\b", low))):
        rows = sorted([x for x in mv if x[1] < 0][:5] + [x for x in mv if x[1] > 0][:4], key=lambda x: -x[1])
        ix = "Bank Nifty" if a.get("name") == "Bank Nifty" else "Nifty"
        return {"k": "bars", "key": "points", "name": f"{ix} ko kisne hilaya, points mein" if hi else f"Who moved {ix}, in points",
                "c": {"rows": [(n, f"{c:+.1f}%" if c is not None else "", p) for n, p, c in rows], "fmt": "pts", "src": "NSE"}}
    if REPORT.search(s) and g.get("news"):
        return _news_scene(g["news"], hi)
    if FLOW.search(s) and g.get("fii_dii"):
        d = g["fii_dii"]
        return {"k": "bars", "key": "flow", "name": f"FII / DII, {d.get('date')}", "c": {"rows": [
            ("Foreign (FII)" if not hi else "Videshi (FII)", "", d.get("fii") or 0.0), ("Domestic (DII)" if not hi else "Desi (DII)", "", d.get("dii") or 0.0)], "fmt": "cr", "src": "NSE"}}
    if OPTION.search(s) and g.get("nifty_options"):
        o = g["nifty_options"]
        return {"k": "facts", "key": "opt", "name": f"Nifty options, expiry {o['expiry']}", "c": {"tiles": [
            ("Puts / calls (PCR)", f"{o['pcr']:.2f}"), ("Max pain", f"{o['max_pain']:,.0f}"), ("", ""),
            ("Most calls sold at" if not hi else "Sabse zyada call", f"{o['most_calls_sold_at']:,.0f}"),
            ("Most puts sold at" if not hi else "Sabse zyada put", f"{o['most_puts_sold_at']:,.0f}")], "src": "NSE"}}
    if WORLD.search(s) and g.get("world"):
        rows = sorted([(k.replace(" (last US session)", "").replace(" $", "").replace(" now", ""), num(v["last"]), v["chg_pct"]) for k, v in g["world"].items()
                       if v.get("chg_pct") is not None], key=lambda r: -r[2])
        return {"k": "bars", "key": "world", "name": "Duniya ke bazaar" if hi else "World markets", "c": {"rows": rows, "src": "Yahoo"}}
    if SECTOR.search(s) and m.get("sectors_best"):
        rows = [(n.title().replace("Nifty It", "Nifty IT").replace("Psu", "PSU").replace("Fmcg", "FMCG"), "", c) for n, c in m["sectors_best"] + m["sectors_worst"][::-1]]
        return {"k": "bars", "key": "sector", "name": "Sabse aage aur sabse peeche sectors" if hi else "Strongest and weakest sectors", "c": {"rows": rows, "src": "NSE"}}
    found = symbols.find(s, 1)
    inst = found[0] if found and found[0].kind != "fx" else None
    if inst is not None:                                  # "That's a minor…" is not S.A.L. Steel: the name itself must be there
        heads = {bare(w) for w in s.split() if w[:1].isupper()}
        if not ({bare(inst.name.split()[0]), bare(inst.nse or "-")} & heads or re.search(r"\bvix\b|crude|gold|silver", low)):
            inst = None
    if inst is None and LEVEL.search(s):
        inst = next(iter(symbols.find(a.get("name") or "nifty", 1)), None)
    if inst is None:
        return None
    sc = {"k": "price", "key": inst.yahoo, "name": inst.name, "c": {"unit": inst.unit}, "inst": inst}
    load(sc)
    return sc if sc["c"].get("price") else None


def _news_scene(stories, hi):
    return {"k": "news", "key": "news", "name": "Khabar, aur kitni pakki hai" if hi else "The reports, and how well supported",
            "c": {"items": [(q.age, q.source, q.title, q.link, q.badge(hi), q.text) for q in stories[:5]]}}


def extend(app, reply, speech, pic):
    """One more sentence is coming: its picture is due when its first words are heard."""
    sv = getattr(app, "stage_view", None)
    sh = getattr(sv, "_show_made", None) if sv is not None else None
    if sh is None or sh.reply is not reply or not sh.alive:
        return
    at = sh.total + sum(n for n, _ in sh.todo)
    sh.todo.append((len(speech.split()), pic))
    sh.last_voice = time.time()
    if sv.show is None and pic is not None:
        sv.show = sh
    return at


def _take_todo(sh):
    for n, pic in sh.todo:
        if pic is not None:
            k = next((i for i, s in enumerate(sh.scenes) if s.get("key") == pic["key"] or (s["k"] == pic["k"] == "price" and _same(s["name"], pic["name"]))
                      or (s["k"] == pic["k"] == "news")), None)
            if k is None:
                sh.scenes.append(dict(pic, at=9e9))
                k = len(sh.scenes) - 1
            sh.cues.append((sh.total, k))
        sh.total += n
    sh.todo.clear()


def stop(sv):
    if getattr(sv, "show", None) is not None:
        sv.show.alive = False
        sv.show = None
        sv._bsig = None


# ------------------------------------------------------------------ when to show it
def follow(app, sv):
    """True = redraw now. Moves to the scene she is speaking about."""
    sh = getattr(sv, "show", None)
    if sh is None:
        return False
    now, sp = time.time(), app.speaker
    if sh.built and sh.todo:
        _take_todo(sh)
    if not sh.scenes:
        return False
    changed = False
    ws = getattr(sp, "cur_words", None)
    if ws and ws is not sh._ws and not getattr(sp, "_ack_on", False):
        sh.said += len(sh._ws or [])
        sh._ws = ws
    cw = sp.current_word() if not getattr(sp, "_ack_on", False) else None
    if cw:
        sh.last_voice = now
        if cw[3] != sh.word:
            sh.prev, sh.word, sh.word_t, changed = sh.word, cw[3], now, True
        f = sh.said + cw[0] + 2           # two words early: the picture is there when the name is heard
    elif sp.muted:
        f = (now - sh.born) * 2.6           # nothing is heard: reading pace
        if f < sh.total:
            sh.last_voice = now
    else:
        f = None
        # in Live mode the microphone is always "listening": that alone must not keep the picture up
        if sp.speaking() or sp.pending or app.orb.state == "thinking":
            sh.last_voice = now
    if f is not None and not getattr(sh, "picked", False):
        due = max((k for k, s in enumerate(sh.scenes) if s["at"] * sh.base <= f), default=0)
        due = next((k for w, k in reversed(sh.cues) if w <= f), due)
        if due != sh.i and (now - sh.t0 > 1.6 or due > sh.i + 1 or sh.cues):
            changed |= sh.go(due)
    if now - sh.last_voice > (PICKED if getattr(sh, "picked", False) else LINGER):
        stop(sv)
        return True
    s = sh.scenes[min(sh.i, len(sh.scenes) - 1)]
    fresh = min(now - sh.t0, now - s.get("lt", 0), now - s.get("kt", 0))
    if fresh < BUILD:
        if now - getattr(sv, "_show_at", 0) >= 1 / 30 - 0.004:
            changed = True
    if changed:
        sv._show_at = now
    return changed


# ------------------------------------------------------------------ the pictures
class P:
    """One drawing pass: ages of the scene and of its late data, and the word being spoken."""
    def __init__(self, sh, s):
        now = time.time()
        self.hi, self.s, self.c = sh.hi, s, s["c"]
        self.age = now - sh.t0
        self.line = min(self.age, now - s["lt"]) if "lt" in s else -1.0
        self.keys = min(self.age, now - s["kt"]) if "kt" in s else self.line
        self.word, self.prev = bare(sh.word) if now - sh.word_t < 1.6 else "", bare(sh.prev)

    def L(self, en, hi):
        return hi if self.hi else en

    def hot(self, *ws):
        return bool(self.word) and any(self.word.startswith(w) for w in ws)

    def named(self, name):
        w, parts = self.word, [bare(x) for x in str(name).split()]
        if w == "nifty" and len(parts) > 1:           # "Nifty" is not Bank Nifty, and "Bank Nifty" is not Nifty
            return (self.prev == "bank") == (parts[0] == "bank") and parts[0] in ("nifty", "bank") and parts[-1] in ("nifty", "50")
        return len(w) > 2 and w in parts


def _unit(c, v):
    u = c.get("unit") or ""
    return u + num(v)


def mood_of(name, v):
    """Green / red for a move; fear rising (India VIX) is not good news."""
    return tone(-(v or 0)) if "vix" in str(name).lower() else tone(v)


def price(p, x, y, w, h):
    s, c, a = p.s, p.c, p.age
    v, chg = c.get("price"), c.get("chg")
    col = mood_of(s["name"], chg)
    e = ez(a, 0, .45)
    T(s["name"], x - 14 * (1 - e), y, 24, TEXT, .35, a=e)
    if v is None:
        T(p.L("Getting the price…", "Price aa raha hai…"), x, y + 40, 15, MUTE)
        return
    prev = c.get("prev") or (v / (1 + chg / 100) if chg is not None and chg > -100 else v)
    shown = prev + (v - prev) * ez(a, .1, .9)                         # counts from yesterday's close to now
    pw = T(_unit(c, shown), x, y + 32, 58, TEXT, .4)
    if chg is not None:
        k = ez(a, .35, .5)
        up = chg >= 0
        ax, ay = x + pw + 30, y + 76 + (14 if up else -14) * (1 - k)   # the arrow arrives in the direction of the move
        poly([(ax - 10, ay + (7 if up else -7)), (ax + 10, ay + (7 if up else -7)), (ax, ay + (-9 if up else 9))], col, k)
        T(f"{abs(chg):.2f}%", ax + 20, y + 58, 26, col, .45, a=k)
        T(p.L(f"{v - prev:+,.2f} since yesterday's close", f"kal ke close se {v - prev:+,.2f}"), ax + 20, y + 88, 12, SOFT, .1, a=k)
    _chart(p, x, y + 136, w, h - 136 - 120)
    _strip(p, x, y + h - 88, w)


def _chart(p, x, y, w, h):
    s, c = p.s, p.c
    line = s.get("line")
    if not line or len(line) < 3:
        for i in range(4):                                            # waiting: the grid the chart will stand on
            bar(x, y + h * i / 3, w * ez(p.age, .1 * i, .6), 1, LINE, .8)
        return
    v, prev = c.get("price") or line[-1], c.get("prev") if s.get("day") else None
    levels = []
    lo, hi = min(line + ([prev] if prev else [])), max(line + ([prev] if prev else []))
    span = max(hi - lo, hi * .002)
    for key, nm, kc in (("support", "Support", GREEN), ("resistance", "Resistance", RED)):
        q = (c.get(key) or [None])[0]
        if q and lo - span * 1.1 <= q <= hi + span * 1.1:
            levels.append((q, nm, kc, key))
    lo, hi = min([lo] + [q[0] for q in levels]), max([hi] + [q[0] for q in levels])
    pad = (hi - lo) * .08 or 1
    lo, hi = lo - pad, hi + pad
    lw = 108
    gw = w - lw
    Y = lambda q: y + h - (q - lo) / (hi - lo) * h
    inst = s.get("inst")
    slots = max(75, len(line)) if s.get("day") and inst is not None and inst.kind in ("stock", "index") and inst.unit != "$" else len(line)
    X = lambda i: x + gw * i / max(1, slots - 1)
    r = ez(p.line, .1, 1.3)                                           # the day draws itself, left to right
    pos = r * (len(line) - 1)
    n = int(pos)
    pts = [(X(i), Y(line[i])) for i in range(n + 1)]
    if n + 1 < len(line):
        f = pos - n
        pts.append((X(pos), Y(line[n] + (line[n + 1] - line[n]) * f)))
    base = prev or line[0]
    col = mood_of(s["name"], line[-1] - base)
    used = []
    if prev:
        k = ez(p.line, 0, .5)
        seg([(x, Y(prev)), (x + gw * k, Y(prev))], MUTE, .8, 1, (3, 4))
        used.append(Y(prev))
        T(p.L("Yesterday's close", "Kal ka close"), x + gw + 12, Y(prev) - 15, 10.5, MUTE, .1, a=k)
        T(num(prev), x + gw + 12, Y(prev) - 1, 12, SOFT, .2, a=k)
    for j, (q, nm, kc, key) in enumerate(levels):
        k = ez(p.keys, .9 + .15 * j, .6)
        hot = p.hot(key[:7])
        bar(x + gw * (1 - k), Y(q) - (2 if hot else .75), gw * k, 4 if hot else 1.5, kc, 1.0 if hot else .5)
        if all(abs(Y(q) - u) > 30 for u in used):
            T(nm, x + gw + 12, Y(q) - 15, 10.5, TEXT if hot else MUTE, .3 if hot else .1, a=k)
            T(num(q), x + gw + 12, Y(q) - 1, 12, kc, .3, a=k)
            used.append(Y(q))
    if len(pts) > 1:
        floor = Y(base) if prev else y + h
        poly([(pts[0][0], floor)] + pts + [(pts[-1][0], floor)], col, .13)
        seg(pts, col, 1.0, 2.6)
    hx, hy = pts[-1]
    if r < 1:
        dot(hx, hy, 11, col, .22)
    elif all(abs(hy - u) > 22 for u in used) and slots - len(line) > 8:
        T(p.L("now", "abhi"), hx + 10, hy - 7, 11, SOFT, .2)
    dot(hx, hy, 5, col)
    dot(hx, hy, 2.2, INK)
    if s.get("ts"):
        from datetime import datetime, timedelta, timezone
        ist = timezone(timedelta(hours=5, minutes=30))
        tm = lambda q: datetime.fromtimestamp(q, ist).strftime("%-I:%M")
        T(tm(s["ts"][0]), x, y + h + 8, 11, MUTE)
        T("3:30" if slots > len(line) or len(line) == 75 else tm(s["ts"][-1]), x + gw, y + h + 8, 11, MUTE, at="r")
    elif not s.get("day"):
        T(p.L("Last 3 months", "Pichle 3 mahine"), x, y + h + 8, 11, MUTE)


def _strip(p, x, y, w):
    """Under the chart: today's range, the year's range, strength and trend, each as a small picture."""
    c = p.c
    v = c.get("price")
    items = []
    if c.get("lo") and c.get("hi") and c["hi"] > c["lo"]:
        items.append(("range", p.L("Today's range", "Aaj ki range"), c["lo"], c["hi"], p.hot("range", "low", "high")))
    if c.get("lo52") and c.get("hi52") and c["hi52"] > c["lo52"]:
        items.append(("range", p.L("Range of the last year", "Ek saal ki range"), c["lo52"], c["hi52"], p.hot("year", "52")))
    if c.get("rsi") is not None:
        items.append(("rsi", p.L("Momentum (RSI)", "Raftaar (RSI)"), c["rsi"], None, p.hot("rsi", "momentum")))
    if c.get("trend"):
        items.append(("trend", p.L("Trend of recent weeks", "Kuch hafton ka trend"), c["trend"], None, p.hot("trend", "sideways", "uptrend", "downtrend")))
    if not items:
        return
    iw = w / len(items)
    for i, (k, nm, q, q2, hot) in enumerate(items):
        e = ez(p.age if k == "range" else p.keys, .5 + .12 * i, .6)
        ix, gw = x + iw * i, iw - 44
        yy = y + 12 * (1 - e)
        T(nm, ix, yy, 12, TEXT if hot else SOFT, .3 if hot else .1, a=e)
        if k == "range":
            f = max(0, min(1, (v - q) / (q2 - q))) * e
            bar(ix, yy + 32, gw, 5, LINE, e, 2.5)
            bar(ix, yy + 32, gw * f, 5, CYAN, .55 * e, 2.5)
            dot(ix + gw * f, yy + 34.5, 8 if hot else 6, TEXT, e)
            T(num(q), ix, yy + 48, 12, MUTE, .1, a=e)
            T(num(q2), ix + gw, yy + 48, 12, MUTE, .1, "r", a=e)
        elif k == "rsi":
            cx, cy = ix + 30, yy + 58
            ring(cx, cy, 27, LINE, e, 6, 180, 360)
            rc = RED if q >= 70 else GREEN if q <= 30 else CYAN
            if e > .02:
                ring(cx, cy, 27, rc, e, 6, 180, 180 + 180 * max(.02, min(1, q / 100)) * e)
            T(f"{q * e:.0f}", ix + 72, yy + 24, 20, TEXT, .4, a=e)
            T(p.L("Overheated", "Garam") if q >= 70 else p.L("Oversold", "Bahut gira") if q <= 30 else
              p.L("Healthy", "Achhi") if q >= 55 else p.L("Weak", "Kamzor") if q <= 45 else p.L("Normal", "Normal"), ix + 72, yy + 50, 12, MUTE, a=e)
        else:
            d = {"up": -1, "down": 1}.get(q, 0)
            tc = GREEN if d < 0 else RED if d > 0 else AMBER
            my = yy + 46
            ex, ey = ix + 54 * e, my + d * 15 * e
            seg([(ix, my - d * 15), (ex, ey)], tc, e, 3)
            if e > .9:
                seg([(ex - 11, ey - 3 if d == 0 else ey - d * 1 - 7 * (d < 0) + 8 * (d < 0)), (ex, ey)], tc, e, 3)
                seg([(ex - 3 if d else ex - 11, ey - d * 11 if d else ey + 7), (ex, ey)], tc, e, 3)
                if not d:
                    seg([(ex - 11, ey - 7), (ex, ey)], tc, e, 3)
            T({"up": p.L("Rising", "Upar"), "down": p.L("Falling", "Neeche")}.get(q, "Sideways"), ix + 72, yy + 37, 17, TEXT, .35, a=e)


def head(p, x, y, name):
    name = name or p.L("Prices", "Bhaav")
    e = ez(p.age, 0, .45)
    T(name, x - 14 * (1 - e), y, 24, TEXT, .35, a=e)


def bars(p, x, y, w, h):
    """Who went up and who went down: bars grow out of a middle line, the one being named lights up."""
    head(p, x, y, p.s["name"])
    rows = [r for r in p.c["rows"] if len(r) > 2 and isinstance(r[2], (int, float))]
    top = y + 58
    n = min(len(rows), int((h - 64) // 34))
    if len(rows) > n:
        rows = rows[:n - n // 2] + rows[-(n // 2):] if n > 3 else rows[:n]
    rh = min(78.0, (h - 64) / max(1, len(rows)))
    mx = max(abs(r[2]) for r in rows) or 1
    neg, pos = any(r[2] < 0 for r in rows), any(r[2] > 0 for r in rows)
    nw, vw = 210, 130 if max(len(str(r[1])) for r in rows) < 14 else 230
    gx, gw = x + nw, w - nw - vw
    zero = gx + gw * (.5 if neg and pos else .94 if neg else .06)
    room = (gw * .5 if neg and pos else gw * .88) - 66
    for i, r in enumerate(rows):
        e = ez(p.age, .15 + .06 * i, .7)
        yy = top + i * rh
        hot = p.named(r[0])
        col = mood_of(r[0], r[2])
        T(str(r[0])[:26], x, yy + rh / 2 - 9, 16 if hot else 14, TEXT if hot else SOFT, .4 if hot else .15, a=e)
        bw = max(2.0, abs(r[2]) / mx * room * e)
        bh = min(30, rh * .5) + (5 if hot else 0)
        bar(zero - bw if r[2] < 0 else zero, yy + rh / 2 - bh / 2, bw, bh, col, 1.0 if hot else .72, 3)
        lx = zero - bw - 8 if r[2] < 0 else zero + bw + 8
        T({"pts": f"{r[2] * e:+.1f}", "cr": f"{r[2] * e:+,.0f} Cr"}.get(p.c.get("fmt"), f"{r[2] * e:+.2f}%"), lx, yy + rh / 2 - 9, 14, col, .4, "r" if r[2] < 0 else "l", a=e)
        if r[1] not in (None, "", "–"):
            T(str(r[1])[:32], x + w, yy + rh / 2 - 8, 13, TEXT if hot else MUTE, .2, "r", a=e)
    bar(zero - .5, top, 1, rh * len(rows) * ez(p.age, 0, .5), MUTE, .8)


def _n(t):
    m = re.search(r"-?\d[\d,]*\.?\d*", str(t).replace("−", "-"))
    return float(m.group(0).replace(",", "")) if m else None


def facts(p, x, y, w, h):
    """The figures, large, counting up; a percentage also gets its bar. A company's last quarters stand below."""
    head(p, x, y, p.s["name"])
    tiles = list(p.c["tiles"])[:9]
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    q = p.s.get("q")
    area = (h - 60) * (.46 if q else min(1, .34 * rows))
    rh, cw = min(118.0, area / max(1, rows)), w / cols
    for i, t in enumerate(tiles):
        nm, val = str(t[0]), str(t[1])
        e = ez(p.age, .12 + .07 * i, .6)
        tx, ty = x + cw * (i % cols), y + 56 + rh * (i // cols) + 14 * (1 - e)
        hot = p.named(nm) or p.hot(bare(nm)[:5])
        T(nm, tx, ty, 13, TEXT if hot else SOFT, .3 if hot else .1, a=e)
        v = _n(val)
        m = re.search(r"\d[\d,]*\.?\d*", val)
        txt = val
        if m and e < 1:
            dec = len(m.group(0).split(".")[1]) if "." in m.group(0) else 0
            txt = val[:m.start()] + f"{float(m.group(0).replace(',', '')) * e:,.{dec}f}" + val[m.end():]
        size = 28 if len(val) <= 11 else 20 if len(val) <= 20 else 15
        T(txt[:34], tx, ty + 20 + (28 - size) / 3, size, CYAN if hot else TEXT, .4, a=e)
        if v is not None and val.strip().endswith("%") and 0 <= v <= 100 and rh > 70:
            bar(tx, ty + 60, cw - 60, 4, LINE, e, 2)
            bar(tx, ty + 60, (cw - 60) * v / 100 * e, 4, CYAN, .8 * e, 2)
    if q:
        quarters(p, x, y + 56 + rh * rows + 26, w, h - 56 - rh * rows - 26, q)


def quarters(p, x, y, w, h, c=None):
    """Sales and profit of the last quarters as growing columns."""
    c = c or p.c
    rows = [(r[0], *[_n(v) for v in str(r[1]).split(" / ")][:2], r[2] if len(r) > 2 else None) for r in c["rows"] if " / " in str(r[1])]
    rows = [r for r in rows if len(r) == 4 and r[1]]
    if not rows or h < 120:
        return
    T(p.L("Last quarters, ₹ crore", "Pichle quarters, ₹ crore"), x, y, 13, SOFT, .15, a=ez(p.age, .4, .5))
    lx = x + w
    for nm, col in ((p.L("profit", "profit"), GREEN), (p.L("sales", "sales"), CYAN)):
        tw_ = T(nm, lx, y, 12, SOFT, .1, "r")
        dot(lx - tw_ - 10, y + 8, 4, col)
        lx -= tw_ + 34
    top, bot = y + 50, y + h - 26
    mx = max(r[1] for r in rows)
    cw = w / len(rows)
    bar(x, bot, w, 1, LINE, 1)
    for i, (nm, sv, pv, yoy) in enumerate(rows):
        e = ez(p.age, .5 + .12 * i, .8)
        cx = x + cw * (i + .5)
        bw = min(58, cw * .28)
        hs, hp = (bot - top) * sv / mx * e, (bot - top) * max(0, pv or 0) / mx * e
        bar(cx - bw - 3, bot - hs, bw, hs, CYAN, .75, 2)
        T(num(sv), cx - bw / 2 - 3, bot - hs - 18, 11.5, TEXT, .25, "c", a=e)
        if pv is not None:
            bar(cx + 3, bot - max(2, hp), bw, max(2, hp), GREEN if pv >= 0 else RED, .9, 2)
            T(num(pv), cx + 3 + bw / 2, bot - hp - 18, 11.5, GREEN if pv >= 0 else RED, .3, "c", a=e)
        T(str(nm), cx, bot + 8, 12, SOFT, .1, "c", a=e)


def rows_(p, x, y, w, h):
    head(p, x, y, p.s["name"])
    rows = list(p.c["rows"])[:max(1, int((h - 60) // 40))]
    for i, r in enumerate(rows):
        e = ez(p.age, .12 + .07 * i, .5)
        yy = y + 62 + i * 40
        hot = p.named(r[0])
        if i:
            bar(x, yy - 10, w * e, 1, LINE, .6)
        T(str(r[0])[:44], x + 18 * (1 - e), yy, 15, TEXT if hot else SOFT, .35 if hot else .12, a=e)
        if len(r) > 1:
            T(str(r[1])[:60], x + w, yy, 15, TEXT, .3, "r", a=e)


def checks(p, x, y, w, h):
    """A checklist being ticked off: tick, dash or cross draws itself for each line."""
    head(p, x, y, p.s["name"])
    rows = list(p.c["rows"])[:max(1, int((h - 60) // 46))]
    for i, r in enumerate(rows):
        a = p.age - .15 * i
        e, d = ez(a, .1, .45), ez(a, .3, .35)
        yy = y + 64 + i * 46
        st = r[1] if len(r) > 1 else "ok"
        col = {"good": GREEN, "weak": RED}.get(st, AMBER)
        dot(x + 13, yy + 9, 13, col, .16 * e)
        if d > 0:
            if st == "good":
                seg([(x + 7, yy + 9), (x + 11, yy + 14)] + ([(x + 11 + 9 * (d - .4) / .6, yy + 14 - 10 * (d - .4) / .6)] if d > .4 else []), col, 1, 2.4)
            elif st == "weak":
                seg([(x + 8, yy + 4), (x + 8 + 10 * d, yy + 4 + 10 * d)], col, 1, 2.4)
                seg([(x + 18, yy + 4), (x + 18 - 10 * d, yy + 4 + 10 * d)], col, 1, 2.4)
            else:
                seg([(x + 7, yy + 9), (x + 7 + 12 * d, yy + 9)], col, 1, 2.4)
        T(str(r[2] if len(r) > 2 else r[0])[:78], x + 42, yy, 15, TEXT, .2, a=e)


def news(p, x, y, w, h):
    from .ui import attr, draw_in
    head(p, x, y, p.s["name"])
    n = max(1, int((h - 60) // 76))
    for i, it in enumerate(list(p.c["items"])[:n]):
        e = ez(p.age, .15 + .13 * i, .6)
        yy = y + 62 + i * 76
        bar(x, yy, 3, 52 * e, CYAN, .8, 1.5)
        draw_in(attr(str(it[2]), 17, TEXT, e, .25, wrap=True), x + 18 + 22 * (1 - e), yy - 2, w - 30, 46)
        sure = it[4] if len(it) > 4 else ""
        w0 = T(f"{it[1]}  ·  {it[0]}", x + 18, yy + 44, 12, MUTE, a=e)
        if sure:                                          # green: filed with NSE or in several papers; amber: one report only
            solid = not re.search(r"single|ek hi", sure)
            dot(x + 18 + w0 + 18, yy + 52, 4, GREEN if solid else AMBER, e)
            T(sure, x + 18 + w0 + 28, yy + 44, 12, SOFT, .15, a=e)


def oi(p, x, y, w, h):
    """Open positions at each price: calls to the left (ceiling), puts to the right (floor). The longest bars are the walls."""
    head(p, x, y, p.L("Where option sellers stand", "Option sellers kahan khade hain"))
    rows = []
    for r in p.c["rows"]:
        m = re.search(r"CE ([\d,]+).*?PE ([\d,]+)", str(r[1]))
        if m:
            rows.append((str(r[0]), _n(m[1]), _n(m[2])))
    rows = rows[::-1]                                     # higher prices on top, like a chart
    if not rows:
        return
    mid, gap = x + w / 2, 62
    rh = min(40.0, (h - 96) / len(rows))
    mx = max(max(c, q) for _, c, q in rows) or 1
    room = w / 2 - gap - 84
    e0 = ez(p.age, 0, .5)
    T(p.L("Calls sold  (ceiling)", "Call bechi  (upar ki chhat)"), mid - gap, y + 46, 13, RED, .25, "r", a=e0)
    T(p.L("Puts sold  (floor)", "Put beche  (neeche ka farsh)"), mid + gap, y + 46, 13, GREEN, .25, a=e0)
    tc, tp = max(c for _, c, _ in rows), max(q for _, _, q in rows)
    for i, (k, ce, pe) in enumerate(rows):
        e = ez(p.age, .15 + .05 * i, .7)
        yy = y + 76 + i * rh
        now = "ATM" in k
        T(k.replace("ATM", "").strip(), mid, yy + rh / 2 - 8, 15 if now else 13, TEXT if now else SOFT, .45 if now else .15, "c", a=e)
        for v, top, col, sg in ((ce, tc, RED, -1), (pe, tp, GREEN, 1)):
            bw = max(2.0, room * v / mx * e)
            bar(mid + gap if sg > 0 else mid - gap - bw, yy + rh * .2, bw, rh * .6, col, 1.0 if v == top else .5, 3)
            T(f"{v:,.0f}", mid + sg * (gap + bw + 8), yy + rh / 2 - 8, 12, TEXT if v == top else MUTE, .3 if v == top else .1, "l" if sg > 0 else "r", a=e)
        if now:
            T(p.L("now", "abhi"), x + w, yy + rh / 2 - 7, 12, SOFT, .2, "r", a=e)


KINDS = {"oi": oi, "price": price, "bars": bars, "facts": facts, "quarters": quarters, "rows": rows_, "checks": checks, "news": news}


# ------------------------------------------------------------------ the whole screen
def draw(v, W, H):
    """True when the answer screen was painted (the board is not)."""
    from . import fullscreen as FS, session, stage_themes as ST
    sh = getattr(v, "show", None)
    if sh is None or not sh.scenes:
        return False
    a = v.app
    key = ("show", W, H, v.theme_key, v.T["accent_name"], session.now().strftime("%H:%M"), session.state(), a.live_on(), a.speaker.muted)
    if key != getattr(v, "_show_key", None):
        v.btns = []

        def still(w, h):
            LT.background(ST, 0, 0, w, h, v.T)
            v._top(w, 0.0)
            v._bottom(w, h)
        v._show_bg = LT.picture(W, H, still)
        v._show_key, v._show_btns = key, list(v.btns)
    v.btns = list(v._show_btns)
    LT.blit(v._show_bg, 0, 0, W, H)
    sh.i = min(sh.i, len(sh.scenes) - 1)
    s = sh.scenes[sh.i]
    p = P(sh, s)
    # ULTRON stands at the left and presents
    R = min(W * .062, H * .098)
    cx, cy = W * .155, H * .43
    v._orb_seen = True
    v.btns.append(((cx - 1.3 * R, cy - 1.3 * R, 2.6 * R, 2.6 * R), "orb"))
    if hasattr(v, "addSubview_"):
        bw, top = W * .27, cy - R * 2.6
        FS.lite_orb(v, cx - bw / 2, top, bw, R * 5.0 + 60, cx, cy, R, cy + R * 2.35)
        if v.orb_view is not None and v.orb_view.isHidden():
            v.orb_view.setHidden_(False)
    # what this answer covers; a name can be tapped
    prs = [(i, q["name"] or p.L("Prices", "Bhaav")) for i, q in enumerate(sh.scenes)]
    yy = cy + R * 2.35 + 74
    room = max(1, int((H - 112 - yy) // 28))
    if len(prs) > room:                              # a long explanation: the part around the one on screen
        a0 = max(0, min(sh.i - room // 2, len(prs) - room))
        prs = prs[a0:a0 + room]
    if len(sh.scenes) > 1:
        for i, nm in prs:
            on = i == sh.i
            nm = nm if len(nm) <= 26 else nm[:25] + "…"
            tw_ = T(nm, cx, yy, 13, TEXT if on else MUTE, .35 if on else .1, "c")
            if on:
                bar(cx - tw_ / 2, yy + 20, tw_ * ez(p.age, 0, .4), 2, CYAN, .9, 1)
            v.btns.append(((W * .03, yy - 4, W * .25, 26), f"scene:{i}"))
            yy += 28
    t_ = T(p.L("Market board", "Market board"), cx, H - 84, 13, SOFT, .2, "c")
    seg([(cx - t_ / 2 - 12, H - 81), (cx - t_ / 2 - 18, H - 75), (cx - t_ / 2 - 12, H - 69)], SOFT, 1, 1.8)
    v.btns.append(((cx - t_ / 2 - 28, H - 94, t_ + 44, 36), "unshow"))
    x, y, w, h = W * .33, 122.0, W * .62, H - 122 - 128
    ev = sh.reply.extra.get("evid") or {}
    chk = (ev.get("check") or ("", "", ""))[2] if s["k"] == "price" else ""
    src = s["c"].get("src") or (chk if s["k"] == "price" and (ev.get("asked") or {}).get("name") == s["name"] else "")
    if src:
        T(p.L("Source: ", "Source: ") + src, x + w, y + 7, 11, MUTE, at="r", a=ez(p.age, .8, .5))
    try:
        KINDS[s["k"]](p, x, y, w, h)
    except Exception as e:  # noqa: BLE001
        if getattr(v, "_show_err", "") != repr(e):
            v._show_err = repr(e)
            import traceback
            print("answer screen draw:", traceback.format_exc(limit=3), flush=True)
    return True
