"""ULTRON Lite's own Trade Room: open 2D screens with no boxes (owner, 16 Dec).

Rules of the design: nothing is framed, space does the separating; one sentence on top says what is happening; figures are
shown the normal way, as lines, lists and plain bars (owner, 16 Dec: no weather, thermometer, scales, lift or buildings).
Colour: white to read, grey to explain, green / red only for up / down, cyan only for ULTRON.
The only thing that moves is the ring around the orb (fullscreen.lite_orb).

  hud       Market Today    Nifty's day | ULTRON | mood, VIX, stocks up / down, price levels; sector bars
  hudopt    Options         where the big option sellers stand, NIFTY and BANK NIFTY; results coming up
  hudnews   News & Movers   headlines | ULTRON | who rose and fell most; sector bars
  hudworld  World & Money   FII / DII money | ULTRON | commodities; world map of markets
"""
from __future__ import annotations

import math

from AppKit import NSBezierPath, NSMakeRect

from .ui import C, attr, draw_in, tw

INK = (0.035, 0.043, 0.058)
TEXT = (0.95, 0.96, 0.97)
SOFT = (0.62, 0.66, 0.71)
MUTE = (0.43, 0.47, 0.52)
LINE = (0.17, 0.20, 0.24)
CYAN = (0.08, 0.90, 0.93)
AMBER = (1.0, 0.74, 0.30)
GREEN = (0.24, 0.82, 0.55)
RED = (1.0, 0.42, 0.38)
KINDS = ("hud", "hudopt", "hudnews", "hudworld")


# ------------------------------------------------------------------ drawing kit
def seg(pts, col, a=1.0, w=1.0, dash=None):
    p = NSBezierPath.bezierPath()
    for i, q in enumerate(pts):
        (p.lineToPoint_ if i else p.moveToPoint_)(q)
    p.setLineWidth_(w)
    p.setLineJoinStyle_(1)
    p.setLineCapStyle_(1 if not dash else 0)
    if dash:
        p.setLineDash_count_phase_(dash, len(dash), 0)
    C(col, a).set()
    p.stroke()


def ring(cx, cy, r, col, a=1.0, w=1.0, a0=None, a1=None, dash=None):
    p = NSBezierPath.bezierPath()
    if a0 is None:
        p.appendBezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
    else:
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), r, a0, a1)
    p.setLineWidth_(w)
    p.setLineCapStyle_(0 if dash else 1)
    if dash:
        p.setLineDash_count_phase_(dash, len(dash), 0)
    C(col, a).set()
    p.stroke()


def dot(x, y, r, col, a=1.0):
    C(col, a).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x - r, y - r, 2 * r, 2 * r)).fill()


def bar(x, y, w, h, col, a=1.0, r=0.0):
    C(col, a).set()
    NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, w, h), r, r).fill()


def poly(pts, col, a=1.0):
    p = NSBezierPath.bezierPath()
    for i, q in enumerate(pts):
        (p.lineToPoint_ if i else p.moveToPoint_)(q)
    p.closePath()
    C(col, a).set()
    p.fill()


def T(s, x, y, size=12, col=TEXT, wt=0.0, at="l", a=1.0, mono=False):
    """Text at (x, y): at = l / r / c. Returns its width."""
    t = attr(s, size, col, a, wt, mono=mono)
    w = tw(t)
    t.drawAtPoint_((x - (w if at == "r" else w / 2 if at == "c" else 0), y))
    return w


def title(s, x, y, at="l"):
    T(s, x, y, 12, SOFT, 0.25, at)


def num(v):
    return "—" if v is None else f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}"


def pct(v):
    return "—" if v is None else f"{v:+.2f}%"


def tone(v):
    return GREEN if (v or 0) > 0 else RED if (v or 0) < 0 else SOFT


def hindi(c):
    return c.a.settings.get("lang") == "hi"


def S(c, en, hi):
    return hi if hindi(c) else en


def idx(c, name):
    for r in c.d.get("indices") or []:
        if r[0] == name:
            return r[1], r[2]
    return None, None


# ------------------------------------------------------------------ plain words
def breadth(c):
    b = c.d.get("breadth500")
    return (b[0], b[1]) if b and b[0] + b[1] else None


def sectors(c):
    return sorted([r for r in c.d.get("sectors") or [] if r[1] is not None], key=lambda r: -r[1])


def groups(c, near=0.0009):
    """Nifty's price levels low to high, the ones almost touching joined: [(price, text, kind)]; kind -1 below spot, 1 above."""
    pv = c.x.get("pivot") or {}
    raw = sorted((pv[k], nm) for k, nm in (("pdl", S(c, "Yesterday's low", "Kal ka low")), ("pdh", S(c, "Yesterday's high", "Kal ka high")),
                                           ("s1", S(c, "Support", "Support")), ("r1", S(c, "Resistance", "Resistance")),
                                           ("p", S(c, "Middle", "Beech ka level"))) if pv.get(k))
    out = []
    for v, nm in raw:
        if out and v - out[-1][0] <= v * near:
            out[-1] = ((out[-1][0] + v) / 2, out[-1][1] + " + " + nm.lower())
        else:
            out.append((v, nm))
    return out


def spot(c):
    return idx(c, "NIFTY 50")[0] or (c.x.get("NIFTY") or {}).get("spot")


def headline(c):
    """(big sentence, smaller sentence) made only from the numbers on the board."""
    from . import board as BD
    word, _, sgn = BD.mood(c.d)
    big = {"Bullish": S(c, "The market is strong today", "Market aaj mazboot hai"),
           "Mildly positive": S(c, "The market is slightly up today", "Market aaj thoda upar hai"),
           "Sideways": S(c, "The market is moving sideways", "Market aaj ek hi range mein hai"),
           "Mildly negative": S(c, "The market is slightly weak today", "Market aaj thoda kamzor hai"),
           "Bearish": S(c, "The market is weak today", "Market aaj kamzor hai")}[word]
    s = sectors(c)
    if len(s) > 1:
        big += S(c, f". {s[0][0]} leads, {s[-1][0]} is the weakest.", f". {s[0][0]} sabse aage, {s[-1][0]} sabse peeche.")
    sp, pc = spot(c), idx(c, "NIFTY 50")[1]
    small = f"Nifty {num(sp)}  {pct(pc)}" if sp else ""
    if sp:
        below = [g for g in groups(c) if g[0] < sp]
        above = [g for g in groups(c) if g[0] > sp]
        if below:
            small += S(c, f"   ·   next level below {num(below[-1][0])}, {sp - below[-1][0]:,.0f} points away",
                       f"   ·   neeche agla level {num(below[-1][0])}, {sp - below[-1][0]:,.0f} points door")
        if above:
            small += S(c, f"   ·   next level above {num(above[0][0])}, {above[0][0] - sp:,.0f} points away",
                       f"   ·   upar agla level {num(above[0][0])}, {above[0][0] - sp:,.0f} points door")
    return big, small


# ------------------------------------------------------------------ the pieces
def nifty_day(c, x, y, w, h):
    """Nifty's price and its day as one line; the time axis is the whole session, so the empty part is time still to come."""
    ch = next((q for q in c.d.get("charts") or [] if q[0] == "NIFTY 50" and q[1]), None)
    v, pc = idx(c, "NIFTY 50")
    if v is None and not ch:
        return
    title("Nifty 50", x, y)
    nw = T(num(v if v is not None else ch[1][-1]), x, y + 15, 44, TEXT, 0.35)
    T(("▲ " if (pc or 0) >= 0 else "▼ ") + f"{abs(pc or 0):.2f}%", x + nw + 14, y + 37, 16, tone(pc), 0.35)
    if not ch:
        return
    _, cl, prev, _ = ch
    _zoomable(c, "NIFTY 50", x, y, w, h)
    gx, gy, gw, gh = x, y + 86, w, h - 108
    hi, lo = max(cl + [prev or cl[0]]), min(cl + [prev or cl[0]])
    pad = max((hi - lo) * 0.08, hi * 0.0002)
    hi, lo = hi + pad, lo - pad
    Y = lambda q: gy + gh - (q - lo) / (hi - lo) * gh
    n = max(75, len(cl)) - 1
    pts = [(gx + gw * i / n, Y(q)) for i, q in enumerate(cl)]
    col = tone((cl[-1] - prev) if prev else pc)
    if prev:
        seg([(gx, Y(prev)), (gx + gw, Y(prev))], MUTE, 0.8, 1, (3, 4))
        up = Y(prev) > gy + 18
        T(S(c, f"Yesterday's close {num(prev)}", f"Kal ka close {num(prev)}"), gx + gw, Y(prev) + (-16 if up else 4), 11, MUTE, 0.1, "r")
        poly([(pts[0][0], Y(prev))] + pts + [(pts[-1][0], Y(prev))], col, 0.12)
    seg(pts, col, 1.0, 2.2)
    dot(*pts[-1], 4, col)
    dot(*pts[-1], 1.8, INK)
    T("9:15", gx, gy + gh + 6, 11, MUTE)
    T("12:20", gx + gw / 2, gy + gh + 6, 11, MUTE, at="c")
    T("3:30", gx + gw, gy + gh + 6, 11, MUTE, at="r")


def _zoomable(c, lab, x, y, w, h):
    from . import board as BD
    for q in (c.B.charts or BD.CHARTS):
        if q[1] == lab:
            c.v.btns.append(((x, y, w, h), f"zoom:{q[0]}|{lab}"))


def rows(c, items, x, y, w, rh=30):
    """Simple lines: name, value, change."""
    for i, (nm, v, pc, *act) in enumerate(items):
        yy = y + i * rh
        if i:
            bar(x, yy - 7, w, 1, LINE, 0.55)
        T(nm, x, yy, 13, SOFT, 0.1)
        T(num(v), x + w - 92, yy, 13, TEXT, 0.25, "r")
        T(pct(pc), x + w, yy, 13, tone(pc), 0.3, "r")
        if act:
            c.v.btns.append(((x, yy - 6, w, rh), "chip:" + act[0]))


def others(c):
    g = {r[0]: r for r in c.d.get("global") or []}
    out = [(nm, *idx(c, k), ask) for nm, k, ask in (("Bank Nifty", "BANK NIFTY", "Bank Nifty ka view"),) if idx(c, k)[0]]
    for k, nm, ask in (("SENSEX", "Sensex", "Sensex kaisa hai"), ("GOLD", S(c, "Gold", "Sona"), "Gold price"),
                       ("CRUDE", S(c, "Crude oil", "Kachcha tel"), "Crude oil price"), ("USD/INR", S(c, "Dollar in rupees", "Dollar (rupaye mein)"), "Dollar rate")):
        if k in g:
            out.append((nm, g[k][1], g[k][2], ask))
    return out


def spread(ys, gap, lo, hi):
    """Move label positions apart so none overlap, staying between lo and hi; order kept."""
    ys = list(ys)
    for i in range(1, len(ys)):
        ys[i] = max(ys[i], ys[i - 1] + gap)
    if ys and ys[-1] > hi:
        ys[-1] = hi
        for i in range(len(ys) - 2, -1, -1):
            ys[i] = min(ys[i], ys[i + 1] - gap)
    return [max(lo, q) for q in ys]


def snapshot(c, x, y, w):
    """Mood, fear and rising vs falling stocks as three plain lines: name, what it means, figure."""
    from . import board as BD
    word, _, sgn = BD.mood(c.d)
    title(S(c, "Market right now", "Market abhi"), x, y)
    yy = y + 30

    def line(nm, mean, col, val=""):
        T(nm, x, yy, 13, SOFT, 0.1)
        vw = T(val, x + w, yy, 13, TEXT, 0.25, "r") if val else 0
        T(mean, x + w - (vw + 14 if vw else 0), yy, 13, col, 0.35, "r")
    line(S(c, "Mood", "Mood"), {"Bullish": S(c, "Strong", "Mazboot"), "Mildly positive": S(c, "Slightly positive", "Thoda positive"),
                                "Sideways": S(c, "Sideways", "Sideways"), "Mildly negative": S(c, "Slightly weak", "Thoda kamzor"),
                                "Bearish": S(c, "Weak", "Kamzor")}[word], GREEN if sgn > 0 else RED if sgn < 0 else TEXT)
    v, pc = idx(c, "INDIA VIX")
    if v:
        yy += 34
        bar(x, yy - 9, w, 1, LINE, 0.55)
        nm, col = ((S(c, "Very calm", "Bilkul shaant"), GREEN) if v < 12 else (S(c, "Calm", "Shaant"), GREEN) if v < 16 else
                   (S(c, "Alert", "Satark"), AMBER) if v < 21 else (S(c, "High fear", "Zyada darr"), RED))
        line(S(c, "Fear (India VIX)", "Darr (India VIX)"), nm, col, f"{v:.1f}")
    b = breadth(c)
    if b:
        yy += 34
        bar(x, yy - 9, w, 1, LINE, 0.55)
        up, dn = b
        T(S(c, "Nifty 500 stocks", "Nifty 500 ke stocks"), x, yy, 13, SOFT, 0.1)
        dw = T(S(c, f"{dn} down", f"{dn} neeche"), x + w, yy, 13, RED, 0.35, "r")
        T(S(c, f"{up} up", f"{up} upar"), x + w - dw - 14, yy, 13, GREEN, 0.35, "r")
        f = up / (up + dn)
        bar(x, yy + 24, max(2, w * f - 1), 5, GREEN, 0.85, 2)
        bar(x + w * f + 1, yy + 24, max(2, w * (1 - f) - 1), 5, RED, 0.85, 2)


def levels(c, x, y, w):
    """Nifty's price levels as a simple list, highest first, with the price now in its place."""
    sp, g = spot(c), groups(c)
    title(S(c, "Nifty levels", "Nifty ke levels"), x, y)
    if not sp or len(g) < 2:
        return T(S(c, "Waiting for levels…", "Levels aa rahe hain…"), x, y + 28, 12, MUTE)
    T(S(c, "points from here", "yahan se points"), x + w, y, 11, MUTE, at="r")
    items = sorted([(v, nm, 0) for v, nm in g] + [(sp, S(c, "Nifty now", "Nifty abhi"), 1)], reverse=True)
    for i, (v, nm, me) in enumerate(items):
        yy = y + 30 + i * 32
        if me:
            bar(x - 10, yy - 7, w + 20, 30, LINE, 0.6, 6)
        elif i and not items[i - 1][2]:
            bar(x, yy - 8, w, 1, LINE, 0.55)
        T(nm, x, yy, 13, TEXT if me else SOFT, 0.35 if me else 0.1)
        T(num(v), x + w - 92, yy, 13, TEXT, 0.4 if me else 0.2, "r")
        if not me:
            T(f"{v - sp:+,.0f}", x + w, yy, 13, GREEN if v > sp else RED, 0.25, "r")


def sector_bars(c, x, y, w, h):
    """The five strongest and five weakest sectors: two plain lists of bars, the longer the bar the bigger the move."""
    s = sectors(c)
    if not s:
        return
    up = sum(r[1] > 0 for r in s)
    n = min(5, len(s) // 2) or 1
    mx = max(max(abs(r[1]) for r in s), 0.5)
    gap = 80.0
    cw = (w - gap) / 2
    for k, (rs, nm) in enumerate(((s[:n], S(c, f"Strongest sectors   ·   {up} of {len(s)} are up", f"Sabse mazboot sectors   ·   {len(s)} mein se {up} upar")),
                                  (s[-n:][::-1] if len(s) > 1 else [], S(c, "Weakest sectors", "Sabse kamzor sectors")))):
        cx = x + k * (cw + gap)
        title(nm, cx, y)
        for i, r in enumerate(rs):
            ry = y + 28 + i * 28
            T(r[0], cx, ry, 13, TEXT, 0.15)
            T(pct(r[1]), cx + cw, ry, 13, tone(r[1]), 0.35, "r")
            bx, bw = cx + 190, cw - 190 - 78
            bar(bx, ry + 5, bw, 6, LINE, 0.6, 3)
            bar(bx, ry + 5, max(6, bw * abs(r[1]) / mx), 6, tone(r[1]), 0.9, 3)
            c.v.btns.append(((cx, ry - 5, cw, 28), f"chip:{r[0]} sector kaisa hai"))


def core(c, cx, cy, R):
    """ULTRON, with the trading day as the sun's path above her."""
    from . import fullscreen as FS, session
    v, st = c.v, session.state()
    A = R * 2.35
    now = session.now()
    f = (now.hour * 60 + now.minute - 555) / 375
    ring(cx, cy, A, LINE, 1.0, 2, 200, 340)
    if st == "open":
        f = max(0.0, min(1.0, f))
        g = 200 + 140 * f
        if f > 0.01:
            ring(cx, cy, A, AMBER, 0.85, 2, 200, g)
        sx, sy = cx + math.cos(math.radians(g)) * A, cy + math.sin(math.radians(g)) * A
        dot(sx, sy, 12, INK)
        dot(sx, sy, 7, AMBER)
        m = session.mins_to_close()
        line = S(c, f"Market open, {m // 60}h {m % 60:02d}m left", f"Market khula hai, {m // 60}h {m % 60:02d}m baaki")
    else:
        line = S(c, "Market opens at 9:15", "Market 9:15 par khulega") if st == "preopen" else \
            S(c, f"Market closed, opens {session.next_open():%a %H:%M}", f"Market band hai, {session.next_open():%a %H:%M} par khulega")
    ex, ey = math.cos(math.radians(20)) * A, math.sin(math.radians(20)) * A
    T("9:15", cx - ex, cy - ey + 9, 11, MUTE, at="c")
    T("3:30", cx + ex, cy - ey + 9, 11, MUTE, at="c")
    T(line, cx, cy - A - 30, 12, SOFT, 0.1, "c")
    v.btns.append(((cx - 1.3 * R, cy - 1.3 * R, 2.6 * R, 2.6 * R), "orb"))
    if hasattr(v, "addSubview_"):
        v._orb_seen = True
        bw, top = max(R * 4.5, 430.0), cy - R * 2.2
        FS.lite_orb(v, cx - bw / 2, top, bw, R * 2.2 + R * 2.25 + 52, cx, cy, R, cy + R * 2.25)


# ---- options
def walls(c, sym, nm, x, y, w):
    """Where option sellers stand, on a true price scale, and what it means."""
    q = c.x.get(sym)
    title(nm, x, y)
    if not q or not (q.get("sup") and q.get("res") and q.get("spot")):
        return T(S(c, "Waiting for the option chain…", "Option chain aa rahi hai…"), x, y + 26, 12, MUTE)
    sp, lo, hi, mp, pcr = idx(c, "NIFTY 50" if sym == "NIFTY" else "BANK NIFTY")[0] or q["spot"], q["sup"], q["res"], q.get("maxpain"), q.get("pcr")
    T(num(sp), x, y + 16, 34, TEXT, 0.35)
    dd = _days(q.get("expiry"))
    if dd is not None:
        T(S(c, "Expiry today" if dd == 0 else f"Expiry in {dd} day{'s' if dd != 1 else ''}", "Expiry aaj" if dd == 0 else f"Expiry {dd} din mein"), x + w, y + 36, 12, AMBER if dd <= 1 else SOFT, 0.1, "r")
    ly = y + 104
    a, b = min(lo, sp, mp or sp), max(hi, sp, mp or sp)
    X = lambda v: x + w * (v - a) / max(1e-9, b - a)
    bar(x, ly - 3, w, 6, LINE, 1.0, 3)
    bar(X(lo), ly - 3, max(2, X(sp) - X(lo)), 6, GREEN, 0.55, 3)
    bar(X(sp), ly - 3, max(2, X(hi) - X(sp)), 6, RED, 0.55, 3)
    dot(X(sp), ly, 8, TEXT)
    sx = max(x + 20, min(x + w - 20, X(sp)))
    T(S(c, "now", "abhi"), sx, ly - 28, 11, SOFT, 0.2, "c")
    T(num(lo), x, ly + 14, 17, GREEN, 0.35)
    T(S(c, "Floor: most puts sold", "Floor: yahan sabse zyada put"), x, ly + 36, 11, MUTE)
    T(num(hi), x + w, ly + 14, 17, RED, 0.35, "r")
    T(S(c, "Ceiling: most calls sold", "Ceiling: yahan sabse zyada call"), x + w, ly + 36, 11, MUTE, at="r")
    yy = ly + 74
    side = S(c, "balanced", "barabar") if pcr is None or 0.8 <= pcr <= 1.2 else S(c, "more puts (support)", "put zyada (support)") if pcr > 1.2 else S(c, "more calls (pressure)", "call zyada (dabaav)")
    facts = []
    if mp:
        facts.append((S(c, "Max pain", "Max pain"), f"{num(mp)}", S(c, f"{mp - sp:+,.0f} points from here", f"yahan se {mp - sp:+,.0f} points")))
    if pcr is not None:
        facts.append((S(c, "Puts vs calls (PCR)", "Put vs call (PCR)"), f"{pcr:.2f}", side))
    if q.get("iv"):
        mv = sp * q["iv"] / 100 / math.sqrt(252)
        facts.append((S(c, "Usual day's move", "Ek din ki aam chaal"), f"±{mv:,.0f}", S(c, f"points, from IV {q['iv']:.1f}%", f"points, IV {q['iv']:.1f}% se")))
    for i, (k, v, why) in enumerate(facts):
        ry = yy + i * 46
        bar(x, ry - 8, w, 1, LINE, 0.55)
        T(k, x, ry + 2, 13, SOFT, 0.1)
        T(v, x + w, ry, 15, TEXT, 0.35, "r")
        T(why, x + w, ry + 19, 11, MUTE, at="r")


def _days(ds):
    from .board_draw import _days_to
    return _days_to(ds)


def results(c, x, y, w, h):
    ev = [(s, d, _days(d)) for s, d, *_ in c.x.get("events") or []]
    ev = [e for e in ev if e[2] is not None and e[2] >= 0][:7]
    title(S(c, "Results coming up", "Aane wale results") if c.x.get("events_results") else S(c, "Board meetings coming up", "Aane wali board meetings"), x, y)
    if not ev:
        return T(S(c, "Nothing announced yet", "Abhi kuch announce nahi hua"), x, y + 30, 12, MUTE)
    ly = y + 62
    bar(x, ly, w, 2, LINE, 1.0, 1)
    bw = w / len(ev)
    for i, (sym, d, dd) in enumerate(ev):
        cx = x + bw * (i + 0.5)
        dot(cx, ly + 1, 5, AMBER if dd <= 2 else SOFT)
        T(S(c, "Today", "Aaj") if dd == 0 else S(c, "Tomorrow", "Kal") if dd == 1 else S(c, f"in {dd} days", f"{dd} din mein"), cx, ly - 24, 12, AMBER if dd <= 2 else SOFT, 0.2, "c")
        T(sym, cx, ly + 14, 14, TEXT, 0.3, "c")
        T(d[:6].replace("-", " "), cx, ly + 34, 11, MUTE, at="c")
        c.v.btns.append(((cx - bw / 2, ly - 30, bw, 84), f"chip:{sym} kaisa hai"))


# ---- news and movers
def headlines(c, x, y, w, h):
    title(S(c, "Latest news", "Taaza khabar"), x, y)
    yy = y + 28
    for i, (t, src, ag) in enumerate(c.d.get("news") or []):
        if yy + 60 > y + h:
            break
        if i:
            bar(x, yy - 9, w, 1, LINE, 0.55)
        draw_in(attr(t, 14 if i else 16, TEXT, 1.0 if not i else 0.9, 0.3 if not i else 0.15, wrap=True), x, yy, w, 40 if i else 44)
        T(f"{src}  ·  {ag}", x, yy + (38 if i else 44), 11, MUTE)
        yy += 68 if i else 76


def movers(c, x, y, w, h):
    """Who rose and fell most: the longer the bar, the bigger the move."""
    g, l = (c.m.get("gainers") or [])[:5], (c.m.get("losers") or [])[:5]
    mx = max([abs(r[2]) for r in g + l] + [1.0])
    half = h / 2
    for k, (rs, nm, col) in enumerate(((g, S(c, "Rose the most", "Sabse zyada chadhe"), GREEN), (l, S(c, "Fell the most", "Sabse zyada gire"), RED))):
        yy = y + k * half
        title(nm, x, yy)
        for i, r in enumerate(rs):
            ry = yy + 26 + i * 33
            if ry + 26 > yy + half:
                break
            T(r[0], x, ry, 13, TEXT, 0.2)
            T(f"₹{num(r[1])}", x + w - 78, ry, 12, MUTE, at="r")
            T(f"{r[2]:+.1f}%", x + w, ry, 14, col, 0.35, "r")
            bar(x, ry + 19, w, 3, LINE, 0.5, 1.5)
            bar(x, ry + 19, max(4, w * abs(r[2]) / mx), 3, col, 0.9, 1.5)
            c.v.btns.append(((x, ry - 4, w, 30), f"chip:{r[0]} kaisa hai"))


# ---- world and money
def flows(c, x, y, w, h):
    """FII and DII as two pipes: an arrow into the market for buying, out of it for selling; thickness = size."""
    f = c.d.get("fii")
    title(S(c, "Big money in the market", "Bada paisa"), x, y)
    if not f:
        return T(S(c, "Waiting for NSE…", "NSE se aa raha hai…"), x, y + 26, 12, MUTE)
    if f.get("date"):
        T(f["date"].replace("-", " "), x + w, y, 11, MUTE, at="r")
    mx = max(abs(f.get("fii") or 0), abs(f.get("dii") or 0), 1)
    for i, (k, nm) in enumerate((("fii", S(c, "Foreign funds (FII)", "Videshi fund (FII)")), ("dii", S(c, "Indian funds (DII)", "Indian fund (DII)")))):
        v = f.get(k)
        if v is None:
            continue
        yy, col = y + 34 + i * 92, tone(v)
        T(nm, x, yy, 13, SOFT, 0.1)
        T(f"₹{abs(v):,.0f} cr", x, yy + 18, 25, TEXT, 0.35)
        T(S(c, "bought" if v >= 0 else "sold", "kharida" if v >= 0 else "becha"), x, yy + 49, 12, col, 0.3)
        th_ = 6 + 16 * abs(v) / mx
        x0, x1, my = x + w * 0.50, x + w - 4, yy + 32
        if v < 0:
            x0, x1 = x1, x0
        s = 1 if x1 > x0 else -1
        bar(min(x0, x1 - s * 16), my - th_ / 2, abs(x1 - s * 16 - x0), th_, col, 0.45, 2)
        poly([(x1 - s * 18, my - th_ / 2 - 7), (x1, my), (x1 - s * 18, my + th_ / 2 + 7)], col, 0.95)
        T(S(c, "into the market" if v >= 0 else "out of the market", "market mein aaya" if v >= 0 else "market se gaya"), (x0 + x1) / 2, my + th_ / 2 + 10, 11, MUTE, at="c")


_LAND = [
    [(-168, 66), (-160, 71), (-130, 70), (-110, 73), (-85, 73), (-80, 68), (-78, 62), (-92, 58), (-82, 52), (-78, 58), (-65, 60), (-56, 52), (-66, 44), (-75, 38), (-81, 31), (-81, 25), (-84, 30), (-97, 27), (-97, 20), (-88, 21), (-83, 10), (-78, 8), (-85, 10), (-95, 15), (-106, 21), (-113, 30), (-118, 33), (-124, 42), (-125, 49), (-135, 58), (-150, 60), (-162, 56)],
    [(-55, 60), (-42, 60), (-22, 70), (-20, 80), (-40, 83), (-60, 80), (-68, 76), (-54, 70)],
    [(-78, 8), (-62, 11), (-50, 1), (-35, -6), (-39, -17), (-48, -27), (-58, -37), (-65, -45), (-69, -54), (-74, -50), (-71, -30), (-70, -18), (-80, -5)],
    [(-16, 15), (-17, 21), (-9, 31), (-5, 36), (10, 37), (20, 32), (32, 31), (37, 21), (43, 12), (51, 12), (40, -3), (40, -15), (35, -24), (30, -32), (19, -35), (12, -17), (9, 0), (5, 5), (-8, 5)],
    [(44, -16), (50, -15), (47, -25), (43, -24)],
    [(-9, 37), (-9, 43), (-1, 44), (-4, 48), (2, 51), (8, 54), (11, 57), (5, 59), (6, 62), (15, 69), (28, 71), (40, 67), (60, 69), (60, 50), (48, 45), (38, 47), (30, 45), (27, 40), (23, 37), (19, 41), (13, 45), (17, 39), (15, 38), (10, 44), (3, 42), (-1, 37)],
    [(-5, 50), (1, 51), (-2, 56), (-4, 59), (-7, 56), (-3, 54)],
    [(60, 69), (70, 73), (100, 78), (115, 74), (140, 73), (170, 70), (180, 68), (178, 63), (163, 60), (157, 51), (155, 60), (140, 58), (135, 54), (141, 50), (131, 43), (127, 38), (129, 35), (126, 35), (122, 40), (118, 38), (122, 31), (118, 24), (109, 21), (109, 12), (105, 9), (101, 13), (103, 2), (99, 8), (97, 17), (91, 22), (87, 21), (80, 15), (78, 8), (73, 17), (72, 21), (66, 25), (57, 26), (50, 30), (56, 25), (59, 22), (52, 16), (44, 13), (39, 21), (35, 28), (36, 36), (27, 37), (27, 41), (40, 42), (48, 45), (60, 50)],
    [(129, 31), (136, 33), (141, 35), (143, 43), (146, 44), (140, 42), (137, 37), (131, 35)],
    [(95, 6), (106, -6), (102, -5)], [(109, 1), (117, 7), (119, 1), (114, -4)], [(105, -6), (115, -7), (115, -9)], [(131, -1), (141, -2), (150, -10), (138, -8)], [(119, 18), (123, 17), (126, 7), (121, 12)],
    [(114, -22), (122, -17), (130, -12), (137, -12), (136, -16), (142, -11), (146, -19), (153, -26), (150, -37), (140, -38), (131, -32), (115, -34)],
    [(172, -34), (178, -38), (172, -45), (166, -46)]]
_dots: list = []


def _land():
    if not _dots:
        for a in range(-56, 79, 3):
            for o in range(-168, 181, 3):
                for p in _LAND:
                    ins, j = False, len(p) - 1
                    for i in range(len(p)):
                        (x1, y1), (x2, y2) = p[i], p[j]
                        if (y1 > a) != (y2 > a) and o < (x2 - x1) * (a - y1) / (y2 - y1) + x1:
                            ins = not ins
                        j = i
                    if ins:
                        _dots.append((o, a))
                        break
    return _dots


# city, longitude, latitude, time zone, opening hours there (minutes), the index shown (board.CUES label), where its text goes
CITIES = [("New York", -74, 41, "America/New_York", 570, 960, "Dow Jones", "l"), ("London", 0, 52, "Europe/London", 480, 990, "FTSE 100", "l"),
          ("Frankfurt", 9, 50, "Europe/Berlin", 540, 1050, "DAX", "r"), ("Mumbai", 73, 19, "Asia/Kolkata", 555, 930, "Sensex", "b"),
          ("Hong Kong", 114, 22, "Asia/Hong_Kong", 570, 960, "Hang Seng", "r"), ("Tokyo", 140, 36, "Asia/Tokyo", 540, 930, "Nikkei", "r")]


def is_open(tz, a, b):
    """Within that exchange's usual weekday hours (holidays abroad are not known here)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    n = datetime.now(ZoneInfo(tz))
    return n.weekday() < 5 and a <= n.hour * 60 + n.minute < b


def world(c, x, y, w, h):
    q = {r[0]: r for r in c.d.get("cues") or []}
    X, Y = (lambda o: x + (o + 170) / 352 * w), (lambda a: y + (79 - a) / 136 * h)
    p = NSBezierPath.bezierPath()
    for o, a in _land():
        if abs(X(o) - x - w / 2) < 175 and Y(a) < y + 44:            # room for ULTRON's words
            continue
        p.appendBezierPathWithOvalInRect_(NSMakeRect(X(o) - 1.7, Y(a) - 1.7, 3.4, 3.4))
    C((0.24, 0.28, 0.33), 1.0).set()
    p.fill()
    for nm, o, a, tz, t0, t1, lab, side in CITIES:
        r = q.get(lab)
        if not r:
            continue
        on, cx, cy = is_open(tz, t0, t1), X(o), Y(a)
        col = tone(r[3])
        dot(cx, cy, 13, col, 0.22 if on else 0.0)
        dot(cx, cy, 6, INK)
        dot(cx, cy, 5, col, 1.0 if on else 0.55)
        tx, ty, at = (cx - 16, cy - 16, "r") if side == "l" else (cx + 16, cy - 16, "l") if side == "r" else (cx, cy + 14, "c")
        W_ = max(tw(attr(f"{nm}  {r[3]:+.2f}%", 14, TEXT, 1, 0.35)), tw(attr(f"{lab} · closed", 11, TEXT, 1, 0)))
        bx = tx - (W_ if at == "r" else W_ / 2 if at == "c" else 0)
        bar(bx - 5, ty - 2, W_ + 10, 37, INK, 0.82, 6)                  # keeps the map's dots out of the words
        a1 = tw(attr(nm + "  ", 14, TEXT, 1, 0.25))
        T(nm, bx, ty, 14, TEXT, 0.25)
        T(f"{r[3]:+.2f}%", bx + a1, ty, 14, col, 0.35)
        T(f"{lab} · " + (S(c, "open", "khula") if on else S(c, "closed", "band")), bx, ty + 18, 11, SOFT if on else MUTE)


def goods(c):
    q = {r[0]: r for r in c.d.get("cues") or []}
    g = {r[0]: r for r in c.d.get("global") or []}
    out = [(S(c, "Gold", "Sona"), g["GOLD"][1], g["GOLD"][2], "Gold price")] if "GOLD" in g else []
    for k, nm, ask in (("Silver", S(c, "Silver", "Chaandi"), "Silver price"), ("Brent", S(c, "Crude oil (Brent)", "Kachcha tel (Brent)"), "Crude oil price"),
                       ("USD / INR", S(c, "Dollar in rupees", "Dollar (rupaye mein)"), "Dollar rate"), ("US 10Y %", "US 10-year bond %", "US bond yield"), ("Bitcoin", "Bitcoin", "Bitcoin price")):
        if k in q:
            out.append((nm, q[k][2], q[k][3], ask))
    return out


# ------------------------------------------------------------------ the screens
def draw(c, x, y, w, h, dl, kind):
    kind = kind if kind in KINDS else "hud"
    k = min(1.0, w / 1360, h / 702)                             # a smaller screen gets the same picture, smaller
    if k < 0.999:
        from AppKit import NSAffineTransform, NSGraphicsContext
        NSGraphicsContext.saveGraphicsState()
        t = NSAffineTransform.transform()
        t.translateXBy_yBy_(x, y)
        t.scaleBy_(k)
        t.translateXBy_yBy_(-x, -y)
        t.concat()
        n, seen, v = len(c.v.btns), hasattr(c.v, "addSubview_"), c.v
        try:
            _screen(c, x, y, w / k, h / k, kind)
        finally:
            NSGraphicsContext.restoreGraphicsState()
        v.btns[n:] = [((x + (r[0] - x) * k, y + (r[1] - y) * k, r[2] * k, r[3] * k), a) for r, a in v.btns[n:]]
        if seen and getattr(v, "orb_view", None) is not None:
            from . import fullscreen as FS
            o = next((r for r, a in v.btns[n:] if a == "orb"), None)
            if o:
                R = o[2] / 2.6
                cx, cy = o[0] + o[2] / 2, o[1] + o[3] / 2
                FS.lite_orb(v, cx - max(R * 2.25, 215 * k), cy - R * 2.2, max(R * 4.5, 430 * k), R * 4.45 + 52, cx, cy, R, cy + R * 2.25)
        return
    _screen(c, x, y, w, h, kind)


def _screen(c, x, y, w, h, kind):
    def run(fn, *a):
        try:
            fn(c, *a)
        except Exception as e:  # noqa: BLE001                  one bad piece must not blank the screen
            if getattr(c.v, "_panel_err", "") != fn.__name__ + repr(e):
                c.v._panel_err = fn.__name__ + repr(e)
                import traceback
                print("desk panel", fn.__name__, traceback.format_exc(limit=3), flush=True)
    mid = x + w / 2
    run(core, mid, y + (330 if kind != "hudworld" else 262), 62 if kind != "hudworld" else 46)
    if not c.d:
        return
    big, small = headline(c)
    T(big, x, y + 10, 25, TEXT, 0.35)
    T(small, x, y + 46, 13, SOFT, 0.05)
    top, side = y + 98, 410.0
    rx = x + w - side
    base = y + h - 176                                           # the bottom band
    if kind == "hud":
        run(nifty_day, x, top, side, 246)
        run(rows, others(c)[:4], x, top + 272, side, 32)
        run(snapshot, rx, top, side)
        run(levels, rx, top + 158, side)
        run(sector_bars, x, base, w, 176)
    elif kind == "hudopt":
        run(walls, "NIFTY", "Nifty", x, top, side)
        run(walls, "BANKNIFTY", "Bank Nifty", rx, top, side)
        run(results, x, base + 22, w, 150)
    elif kind == "hudnews":
        run(headlines, x, top, side, 420)
        run(movers, rx, top, side, 410)
        run(sector_bars, x, base, w, 176)
    else:
        run(world, x + 120, y + 352, w - 240, 356)
        run(flows, x, top, side - 40, 220)
        run(rows, goods(c), rx + 40, top, side - 40, 32)


# ------------------------------------------------------------------ background and the orb's ring
def bg_hud(x, y, w, h, t, T_, d, sc):
    bar(x, y, w, h, INK)


def hud_reactor(cx, cy, R, t, T_, act, lv):
    """The calm ring: three thin arcs and a dotted orbit."""
    col = T_["accent"]
    for a0, a1, al in ((-80, 20, 0.9), (50, 130, 0.45), (165, 250, 0.7)):
        ring(cx, cy, R * 1.5, col, al, 2, a0, a1)
    ring(cx, cy, R * 1.78, col, 0.35, 1.4, dash=(1.4, 7))
