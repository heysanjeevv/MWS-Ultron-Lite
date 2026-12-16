"""Draws the full-screen market board (data from board.py) inside the stage view."""
from __future__ import annotations

import math
import time

from AppKit import NSBezierPath, NSGradient, NSMakeRect

from . import board as BD
from . import desk_layouts as LAY
from . import fullscreen as FS
from . import lite as LT
from .ui import ACCENT as C_ACC, C, DIM, DOWN, FAINT, UP, WHITE, attr, draw_in, rrect, th, tw

def _col(p):
    return UP if (p or 0) > 0 else DOWN if (p or 0) < 0 else DIM


def _pct(p):
    return "—" if p is None else f"{p:+.2f}%"


def _val(v):
    if v is None:
        return "—"
    return f"{v:,.0f}" if v >= 1000 else f"{v:,.2f}"


def _card(x, y, w, h, r=12):
    if LT.LITE:
        return                                           # ULTRON Lite has no boxes (owner): space separates the panels
    C(WHITE, 0.04).set()
    rrect(x, y, w, h, r).fill()
    C(WHITE, 0.06).set()
    b = rrect(x + 0.5, y + 0.5, w - 1, h - 1, r)
    b.setLineWidth_(1)
    b.stroke()


def _head(text, x, y, right=None, w=0):
    attr(text, 9, DIM, 1.0, 0.6, kern=1.8).drawAtPoint_((x, y))
    if right:
        ra = attr(right, 9, FAINT, 1.0, 0.3)
        ra.drawAtPoint_((x + w - tw(ra), y))


def _split_bar(x, y, w, h, a, d, p=1.0):
    tot = max(1, a + d)
    wa = w * a / tot * p
    C(WHITE, 0.06).set()
    rrect(x, y, w, h, h / 2).fill()
    C(DOWN, 0.85).set()
    rrect(x + w - w * d / tot * p, y, w * d / tot * p, h, h / 2).fill()
    C(UP, 0.9).set()
    rrect(x, y, max(h, wa), h, h / 2).fill()


_AMBER = (1.0, 0.75, 0.25)


def _days_to(ds):
    from datetime import datetime
    from . import session
    try:
        return (datetime.strptime(ds, "%d-%b-%Y").date() - session.now().date()).days
    except (TypeError, ValueError):
        return None


def _tiles(d, x):
    """(label, value, sub-line, sub colour, side-bar colour) for the top strip."""
    from . import session
    out = []
    idx = {n: (pv, pc) for n, pv, pc in d.get("indices", [])}
    if "INDIA VIX" in idx:
        v_, pc = idx["INDIA VIX"]
        out.append(("INDIA VIX", _val(v_), _pct(pc), _col(-(pc or 0)), _col(-(pc or 0))))
    if d.get("gift"):
        v_, pc = d["gift"]
        out.append(("GIFT NIFTY", _val(v_), _pct(pc), _col(pc), _col(pc)))
    for sym, lab in (("NIFTY", "NF"), ("BANKNIFTY", "BNF")):
        c = (x or {}).get(sym)
        if not c:
            continue
        pcr = c.get("pcr")
        if pcr is not None:
            tone = UP if pcr >= 1.2 else DOWN if pcr < 0.8 else _AMBER
            word = "put support" if pcr >= 1.2 else "call heavy" if pcr < 0.8 else "balanced"
            out.append((f"{lab} PCR", f"{pcr:.2f}", word, tone, tone))
        if c.get("maxpain"):
            dlt = c["maxpain"] - c["spot"]
            out.append((f"{lab} MAX PAIN", f"{c['maxpain']:,.0f}", f"{dlt:+,.0f} vs spot", DIM, C_ACC))
        if c.get("res"):
            out.append((f"{lab} OI WALLS", f"R {c['res']:,.0f}", f"S {c['sup']:,.0f}", UP, DOWN))
        if sym == "NIFTY" and c.get("iv"):
            out.append(("NF ATM IV", f"{c['iv']:.1f}%", f"exp {c['expiry'][:6]}", DIM, C_ACC))
    pv = (x or {}).get("pivot")
    if pv:
        last = idx.get("NIFTY 50", (None,))[0]
        out.append(("NF PIVOT", f"{pv['p']:,.0f}", f"R1 {pv['r1']:.0f}·S1 {pv['s1']:.0f}", DIM,
                    _col((last or pv["p"]) - pv["p"])))
        out.append(("NF PREV H / L", f"{pv['pdh']:,.0f}", f"L {pv['pdl']:,.0f}", DIM, C_ACC))
    nc, bc = (x or {}).get("NIFTY"), (x or {}).get("BANKNIFTY")
    if nc:
        dd = _days_to(nc["expiry"])
        sub = f"BN {bc['expiry'][:6]}" if bc else ""
        out.append(("NF EXPIRY", "TODAY" if dd == 0 else f"{nc['expiry'][:6]}",
                    (f"in {dd}d  " if dd else "") + sub, _AMBER if dd in (0, 1) else DIM, _AMBER))
    st = session.state()
    nowd = session.now().date().isoformat()
    hol = next(((k, v_) for k, v_ in sorted(session.HOLIDAYS.items()) if k > nowd), None)
    hs = f"holiday {int(hol[0][8:])} {['', 'Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][int(hol[0][5:7])]}" if hol else ""
    if st == "open":
        mn = session.mins_to_close()
        out.append(("CLOSES IN", f"{mn // 60}h {mn % 60:02d}m", hs, DIM, UP))
    else:
        no = session.next_open()
        out.append(("NEXT OPEN", no.strftime("%a %H:%M"), hs, DIM, DOWN))
    ev = (x or {}).get("events") or []
    if ev:
        sym, ds, _ = ev[0]
        dd = _days_to(ds)
        when = "today" if dd == 0 else "tomorrow" if dd == 1 else (ds or "")[:6]
        more = len([e for e in ev if e[1] == ds]) - 1
        out.append(("RESULTS NEXT" if (x or {}).get("events_results") else "BOARD MEETS", sym or "",
                    f"{when}" + (f"  +{more}" if more > 0 else ""), DIM, C_ACC))
    return out


def _market_items(d, m, x):
    """Ticker segments: indices, option-chain levels, then every Nifty 50 stock. [(text, colour, mono, size)]"""
    out = []
    if not d:
        return out
    idx = {n: (pv, pc) for n, pv, pc in d.get("indices", [])}
    glob = {n: (pv, pc) for n, pv, pc in d.get("global", [])}
    have = dict(idx)
    have.update({k: glob[k] for k in ("SENSEX",) if k in glob})
    if d.get("gift"):
        have["GIFT NIFTY"] = d["gift"]
    for n in ("NIFTY 50", "BANK NIFTY", "SENSEX", "FIN NIFTY", "MIDCAP 100", "INDIA VIX", "GIFT NIFTY"):
        if n in have:
            v_, pc = have[n]
            col = _col(-(pc or 0)) if n == "INDIA VIX" else _col(pc)
            out.append([(n, WHITE, False, 10.5), (f" {_val(v_)} ", DIM, True, 10.5),
                        (("▲" if (pc or 0) >= 0 else "▼") + f" {abs(pc or 0):.2f}%", col, True, 10.5)])
    for t in _tiles(d, x):
        if t[0] in ("INDIA VIX", "GIFT NIFTY"):
            continue
        out.append([(t[0], _AMBER, False, 10), (f" {t[1]}", WHITE, True, 10.5),
                    (f"  {t[2]}" if t[2] else "", t[3] if t[3] != DIM else FAINT, True, 9.5)])
    for sym, price, pc in (m or {}).get("tape") or []:
        out.append([(sym, WHITE, False, 10.5), (f" {price:,.2f} ", DIM, True, 10.5),
                    (("▲" if pc >= 0 else "▼") + f" {abs(pc):.2f}%", _col(pc), True, 10.5)])
    return out


def _news_items(d):
    return [[(title, WHITE, False, 10.5), (f"   {src} · {ag}", FAINT, False, 9.5)] for title, src, ag in (d.get("news") or [])]


def _tape(v, key, label, items, x, y, w, h, speed):
    """A continuously scrolling ticker row (right to left); hovering the mouse over it pauses it."""
    _card(x, y, w, h, h / 2)
    la = attr(label, 8.5, C_ACC, 1.0, 0.7, kern=1.6)
    lw = tw(la) + 26
    C(C_ACC, 0.12).set()
    rrect(x + 3, y + 3, lw - 6, h - 6, (h - 6) / 2).fill()
    la.drawAtPoint_((x + 13, y + (h - 11) / 2))
    if not items:
        return
    # build (and cache) the attributed strings + widths; rebuilt only when the text changes
    sig = repr(items)
    cache = getattr(v, "_tape_cache", None)
    if cache is None:
        cache = v._tape_cache = {}
    ent = cache.get(key)
    if not ent or ent[0] != sig:
        segs = []
        for it in items:
            parts = [(attr(tx, sz, col, 1.0, 0.45 if not mono else 0.4, mono=mono), ) for tx, col, mono, sz in it if tx]
            ww = sum(tw(pa[0]) for pa in parts)
            segs.append((parts, ww))
        total = sum(sw for _, sw in segs) + 34 * len(segs)
        ent = (sig, segs, total)
        cache[key] = ent
    _, segs, total = ent
    # scroll offset, paused while the mouse is over this row
    now = time.time()
    st = getattr(v, "_tape_state", None)
    if st is None:
        st = v._tape_state = {}
    off, last = st.get(key, (0.0, now))
    dt = min(0.2, now - last)
    hover = False
    try:
        wp = v.window().mouseLocationOutsideOfEventStream()
        mp = v.convertPoint_fromView_(wp, None)
        hover = x <= mp.x <= x + w and y <= mp.y <= y + h
    except Exception:  # noqa: BLE001
        pass
    if LT.LITE:                                      # turn a page every few seconds instead of scrolling
        off = LT.page_offset([sw for _, sw in segs], 34, w - lw - 40)
    elif not hover:
        off = (off + speed * dt) % max(1.0, total)
    st[key] = (off, now)
    from AppKit import NSGraphicsContext
    NSGraphicsContext.saveGraphicsState()
    NSBezierPath.clipRect_(NSMakeRect(x + lw, y, w - lw - 10, h))
    cx_ = x + lw + 6 - off
    ty = y + (h - 14) / 2
    while cx_ < x + w:                               # draw the loop twice over so it wraps seamlessly
        for parts, ww in segs:
            if cx_ + ww > x + lw and cx_ < x + w:
                px = cx_
                for (pa,) in parts:
                    pa.drawAtPoint_((px, ty + 0.5))
                    px += tw(pa)
            cx_ += ww + 17
            if cx_ < x + w and cx_ > x + lw - 10:
                C(WHITE, 0.18).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx_ - 1.5, y + h / 2 - 1.5, 3, 3)).fill()
            cx_ += 17
            if cx_ >= x + w:
                break
    NSGraphicsContext.restoreGraphicsState()


def _boot(W, H, age):
    """Opening sweep: a scan line runs down the screen and 'TRADE ROOM' flashes in, then everything settles."""
    if age < 0 or age > 2.4 or LT.LITE:
        return
    k = FS.ease(age / 1.1)
    y = 90 + (H - 90) * k
    if age < 1.25:
        g = NSGradient.alloc().initWithStartingColor_endingColor_(C(C_ACC, 0.0), C(C_ACC, 0.10 * (1 - k)))
        g.drawInRect_angle_(NSMakeRect(0, y - 120, W, 120), 90)
        C(C_ACC, 0.75 * (1 - k * 0.6)).set()
        rrect(0, y - 1, W, 1.6, 0).fill()
    al = max(0.0, min(1.0, (age - 0.15) / 0.3)) * max(0.0, min(1.0, (2.4 - age) / 0.6))
    if al > 0:
        ta = attr("T R A D E   R O O M", 13, C_ACC, al, 0.7, kern=3)
        sh = attr("LIVE MARKET BOARD", 9, DIM, al * 0.8, 0.5, kern=2.4)
        ta.drawAtPoint_((W / 2 - tw(ta) / 2, 166 + (1 - al) * 6))
        sh.drawAtPoint_((W / 2 - tw(sh) / 2, 186 + (1 - al) * 6))


class _Ctx:
    """Everything a panel needs: the view, the app, the board's three data slots, timing."""
    def __init__(self, v, W, H, t, age):
        self.v, self.a = v, v.app
        self.B = self.a.board
        self.d, self.m, self.x = self.B.d or {}, self.B.m or {}, self.B.x or {}
        self.W, self.H, self.t, self.age = W, H, t, age

    def P(self, delay, dur=0.5):
        return FS.ease((self.age - delay * 1.4) / (dur * 1.3))


def draw(v, W, H, t):
    a = v.app
    B = a.board
    B.refresh()
    d = B.d
    t0 = getattr(v, "board_t0", 0)
    if d and getattr(v, "_board_data_for", None) != t0:  # data arrived after the board opened: start the show now
        v._board_data_for, v._board_data_t = t0, max(t0, time.time() if time.time() - t0 > 0.15 else t0)
    if not d:
        v._board_data_for = None
    age = time.time() - (getattr(v, "_board_data_t", t0) if d else t0)
    c = _Ctx(v, W, H, t, age)
    lay = LAY.current(a.settings)
    if not d:
        draw_in(attr("Loading the market board…", 13, DIM, 0.6 + 0.4 * math.sin(time.time() * 3), 0.4, align=1), 0, H - 190, W, 20)
    if d and B.stale:
        draw_in(attr("cached data  ·  updating…", 9.5, FAINT, 0.5 + 0.3 * math.sin(time.time() * 3), 0.4, align=1), 0, H - 104, W, 14)
    _boot(W, H, age if d else -1)
    _layout_chip(c, lay)
    # ------------------------------------------------------------ top: the layout's ticker tapes
    M = 40
    tapes = LAY.tapes_of(lay)
    y = 100
    p = c.P(0.0, 0.5)
    with FS.fx(p, 0, (1 - p) * -8):
        if "mk" in tapes:
            _tape(v, "mk", "MARKETS", _market_items(d, B.m, B.x), M, y, W - 2 * M, 25, 70)
            y += 30
        if "nw" in tapes:
            _tape(v, "nw", "NEWS", _news_items(d), M, y, W - 2 * M, 22, 55)
            y += 30
    y1, yb = y + 2 - (12 if lay[0] in LAY.HUDS else 0), H - 108
    # ------------------------------------------------------------ the panels, column by column
    boxes = LAY.rects(lay, M, y1, W - 2 * M, yb - y1)
    for i, (name, arg, x, yy, w, h) in enumerate(boxes):
        fn = PANELS.get(name)
        if fn is None or h < 24 or w < 40:
            continue
        try:
            fn(c, x, yy, w, h, 0.12 + 0.07 * i, arg)
        except Exception as e:  # noqa: BLE001  one bad panel must not blank the desk
            if getattr(v, "_panel_err", "") != name + repr(e):
                v._panel_err = name + repr(e)
                import traceback
                print("desk panel", name, traceback.format_exc(limit=3), flush=True)
    editing = getattr(v, "edit_on", False) and LAY.is_custom(lay[0])
    if editing:
        _edit_overlay(c, lay, boxes, y1)
    _chat(c)
    _flash_banner(v, B, W * 0.3, W * 0.4, y1)
    if getattr(v, "zoom", None):
        _zoom(v, W * 0.27, y1, W * 0.46, yb - y1)
    if getattr(v, "chat_open", False):
        _chat_full(c)
    if getattr(v, "desk_settings", False):
        _settings(v, a, W, H)
    if getattr(v, "layout_picker", False):
        _layout_picker(c)


# ================================================================ panels
def _clip(x, y, w, h):
    from AppKit import NSGraphicsContext
    NSGraphicsContext.saveGraphicsState()
    NSBezierPath.clipRect_(NSMakeRect(x - 1, y - 1, w + 2, h + 2))


def _unclip():
    from AppKit import NSGraphicsContext
    NSGraphicsContext.restoreGraphicsState()


def _empty(x, y, w, h, title, msg):
    _card(x, y, w, h)
    _head(title, x + 14, y + 10)
    draw_in(attr(msg, 9.5, FAINT, 0.6 + 0.3 * math.sin(time.time() * 3), 0.3, wrap=True), x + 14, y + 30, w - 28, 30)


def _pn_gap(c, x, y, w, h, dl, arg):
    return


def _pn_mood(c, x, y, w, h, dl, arg):
    if not c.d:
        return
    word, why, sgn = BD.mood(c.d)
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _card(x, y, w, h)
        _head("MARKET MOOD", x + 14, y + 10)
        col = UP if sgn > 0 else DOWN if sgn < 0 else _AMBER
        nch = max(0, int(len(word) * c.P(dl + 0.1, 0.6)))
        attr(word[:nch] + ("▍" if 0 < nch < len(word) else ""), 19 if h >= 60 else 15, col, 1.0, 0.6
             ).drawAtPoint_((x + 14, y + 23))
        if h >= 62:
            draw_in(attr(why, 9.5, DIM, 1.0, 0.3, trunc=True), x + 14, y + 49, w - 28, 13)


def _pn_breadth(c, x, y, w, h, dl, arg):
    b5, b50 = c.d.get("breadth500"), c.d.get("breadth50")
    if not (b5 or b50):
        return _empty(x, y, w, h, "ADVANCES / DECLINES", "Waiting for NSE…")
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _card(x, y, w, h)
        _head("ADVANCES / DECLINES", x + 14, y + 10)
        yy = y + 27
        for lab, bb in (("Nifty 500", b5), ("Nifty 50", b50)):
            if not bb or yy + 20 > y + h:
                continue
            attr(lab, 9.5, WHITE, 0.9, 0.4).drawAtPoint_((x + 14, yy))
            ra = attr(FS.roll(f"{bb[0]} ▲   {bb[1]} ▼", c.P(dl + 0.1, 0.8)), 9.5, DIM, 1.0, 0.4, mono=True)
            ra.drawAtPoint_((x + w - 14 - tw(ra), yy))
            _split_bar(x + 14, yy + 15, w - 28, 5, bb[0], bb[1], c.P(dl + 0.1, 0.8))
            yy += 27
        if c.m and yy + 12 < y + h:
            attr(f"52-week highs {c.m.get('hi52', 0)}  ·  lows {c.m.get('lo52', 0)}  (Nifty 500)", 9, DIM, 1.0, 0.3
                 ).drawAtPoint_((x + 14, yy + 1))


def _pn_fii(c, x, y, w, h, dl, arg):
    f = c.d.get("fii")
    if not f:
        return _empty(x, y, w, h, "FII / DII  ·  CASH", "Waiting for NSE…")
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _card(x, y, w, h)
        _head("FII / DII  ·  CASH", x + 14, y + 10, f.get("date", ""), w - 28)
        mx = max(abs(f.get("fii") or 0), abs(f.get("dii") or 0), 1)
        yy = y + 28
        half = (w - 28 - 36 - 86) / 2
        mid = x + 14 + 36 + half
        for lab, k in (("FII", "fii"), ("DII", "dii")):
            val = f.get(k)
            if val is None:
                continue
            attr(lab, 10, WHITE, 0.9, 0.5).drawAtPoint_((x + 14, yy))
            C(WHITE, 0.08).set()
            rrect(mid - 0.5, yy - 2, 1, 17, 0).fill()
            bw = abs(val) / mx * half * c.P(dl + 0.1, 0.8)
            C(_col(val), 0.85).set()
            rrect(mid if val >= 0 else mid - bw, yy + 3, max(2, bw), 8, 4).fill()
            ta = attr(FS.roll(f"{'+' if val >= 0 else '−'}₹{abs(val):,.0f} cr", c.P(dl + 0.1, 0.8)), 10, _col(val), 1.0, 0.55, mono=True)
            ta.drawAtPoint_((x + w - 14 - tw(ta), yy))
            yy += 22
        if yy + 12 < y + h:
            net = (f.get("fii") or 0) + (f.get("dii") or 0)
            attr(f"Net institutional {'buying' if net >= 0 else 'selling'}  ₹{abs(net):,.0f} cr", 9, DIM, 1.0, 0.3
                 ).drawAtPoint_((x + 14, yy + 1))


def _pn_tabs(c, x, y, w, h, dl, arg):
    if not c.d:
        return
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _left_tabs(c.v, c.a, c.d, x, y, w, h, c.P)


def _pn_orb(c, x, y, w, h, dl, arg):
    v, a = c.v, c.a
    cap = 56 if h > 220 else 40
    R = max(24, min(w * 0.2, (h - cap) * 0.33))
    cx, cy = x + w / 2, y + (h - cap) / 2
    R *= 0.55 + 0.45 * FS.ease(c.age / 1.2)
    v.btns.append(((cx - R, cy - R, 2 * R, 2 * R), "orb"))
    if LT.LITE and hasattr(v, "addSubview_"):
        v._orb_seen = True
        FS.lite_orb(v, x, y, w, h, cx, cy, R, min(cy + R * 1.9, y + h - cap + 6))
        return
    v._hud(cx, cy, R, c.t)
    a.orb.draw(cx, cy, R, 1.0)
    with FS.fx(1.0, cx - c.W / 2, 0):
        v._caption(c.W, min(cy + R * 1.5, y + h - cap + 6))


def _pn_charts(c, x, y, w, h, dl, arg):
    charts = c.d.get("charts") or []
    if not charts:
        return _empty(x, y, w, h, "CHARTS", "Loading today's charts…")
    ys_ = [cc[0] for cc in (c.B.charts or BD.CHARTS)]
    n, gap = len(charts), 8
    vert = h > w * 0.9
    for k, (lab, cl, prev, pc) in enumerate(charts):
        if vert:
            pw, ph = w, (h - gap * (n - 1)) / n
            px_, py_ = x, y + k * (ph + gap)
        else:
            pw, ph = (w - gap * (n - 1)) / n, h
            px_, py_ = x + k * (pw + gap), y
        p = c.P(dl + 0.08 * k)
        c.v.btns.append(((px_, py_, pw, ph), f"zoom:{ys_[k] if k < len(ys_) else ''}|{lab}"))
        with FS.fx(p, 0, (1 - p) * 10):
            _mini(c.B, lab, cl, prev, pc, px_, py_, pw, ph, p)


def _mini(B, lab, cl, prev, pc, x, yc, pw, bh, p):
    _card(x, yc, pw, bh)
    _flash_ring(B, lab, x, yc, pw, bh)
    last = cl[-1]
    col = _col(pc if pc is not None else (last - (prev or last)))
    attr(lab, 9, DIM, 1.0, 0.6, kern=1.4).drawAtPoint_((x + 12, yc + 9))
    pa = attr(_pct(pc), 9.5, col, 1.0, 0.6, mono=True)
    pa.drawAtPoint_((x + pw - 12 - tw(pa), yc + 8))
    attr(FS.roll(_val(last), p), 13, WHITE, 0.95, 0.45, mono=True).drawAtPoint_((x + 12, yc + 22))
    hi_, lo = max(cl), min(cl)
    ref = [prev] if prev else []
    top_, bot_ = max([hi_] + ref), min([lo] + ref)
    span = max(1e-9, top_ - bot_)
    gx, gy, gw, gh = x + 12, yc + 44, pw - 24, bh - 56
    if gh < 12:
        return
    X = lambda i: gx + gw * i / max(1, len(cl) - 1)
    Y = lambda v_: gy + gh - (v_ - bot_) / span * gh
    if prev:
        C(WHITE, 0.25).set()
        dl = NSBezierPath.bezierPath()
        dl.moveToPoint_((gx, Y(prev)))
        dl.lineToPoint_((gx + gw, Y(prev)))
        dl.setLineWidth_(0.8)
        dl.setLineDash_count_phase_([3, 3], 2, 0)
        dl.stroke()
    n_ = max(2, int(len(cl) * p))
    ln = NSBezierPath.bezierPath()
    for i in range(n_):
        pt = (X(i), Y(cl[i]))
        ln.moveToPoint_(pt) if i == 0 else ln.lineToPoint_(pt)
    ar = ln.copy()
    ar.lineToPoint_((X(n_ - 1), gy + gh))
    ar.lineToPoint_((gx, gy + gh))
    ar.closePath()
    C(col, 0.12).set()
    ar.fill()
    C(col, 0.95).set()
    ln.setLineWidth_(1.4)
    ln.setLineJoinStyle_(1)
    ln.stroke()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(X(n_ - 1) - 2.5, Y(cl[n_ - 1]) - 2.5, 5, 5)).fill()
    ha = attr(f"H {_val(hi_)}", 8, FAINT, 1.0, 0.3, mono=True)
    ha.drawAtPoint_((x + pw - 12 - tw(ha), yc + 26))
    la = attr(f"L {_val(lo)}", 8, FAINT, 1.0, 0.3, mono=True)
    la.drawAtPoint_((x + pw - 12 - tw(la), yc + bh - 13))


def _pn_bigchart(c, x, y, w, h, dl, arg):
    charts = c.d.get("charts") or []
    if not charts:
        return _empty(x, y, w, h, "CHART", "Loading today's chart…")
    k = int(arg) if (arg or "").isdigit() else 0
    k = k if k < len(charts) else 0
    lab, cl, prev, pc = charts[k]
    ys_ = [cc[0] for cc in (c.B.charts or BD.CHARTS)]
    c.v.btns.append(((x, y, w, h), f"zoom:{ys_[k] if k < len(ys_) else ''}|{lab}"))
    p = c.P(dl)
    with FS.fx(p, 0, (1 - p) * 12):
        _card(x, y, w, h, 14)
        _flash_ring(c.B, lab, x, y, w, h)
        attr(lab.upper(), 11, WHITE, 1.0, 0.6, kern=2).drawAtPoint_((x + 18, y + 14))
        attr("today · 5 min · click to zoom", 8.5, FAINT, 1.0, 0.3).drawAtPoint_((x + 18, y + 32))
        _line_big(x, y, w, h, cl, prev, pc, c.P(dl, 1.2))


def _line_big(x, y, w, h, cl, prev, pc, p):
    """A large line chart (price top right, grid + price axis, previous close, H/L marks) inside the box."""
    last = cl[-1]
    col = _col(pc if pc is not None else last - (prev or last))
    pa = attr(FS.roll(_val(last), p), 20, WHITE, 1.0, 0.4, mono=True)
    pa.drawAtPoint_((x + w - 18 - tw(pa), y + 10))
    ca = attr(_pct(pc), 10.5, col, 1.0, 0.6, mono=True)
    ca.drawAtPoint_((x + w - 18 - tw(ca), y + 37))
    hi_, lo = max(cl), min(cl)
    top_, bot_ = max([hi_] + ([prev] if prev else [])), min([lo] + ([prev] if prev else []))
    pad = (top_ - bot_) * 0.06 or 1
    top_, bot_ = top_ + pad, bot_ - pad
    gx, gy, gw, gh = x + 18, y + 62, w - 84, h - 84
    if gh < 20:
        return
    X = lambda i: gx + gw * i / max(1, len(cl) - 1)
    Y = lambda v_: gy + gh - (v_ - bot_) / (top_ - bot_) * gh
    for k in range(5):                               # grid + price axis
        pv = bot_ + (top_ - bot_) * k / 4
        C(WHITE, 0.05).set()
        rrect(gx, Y(pv), gw, 0.6, 0).fill()
        attr(_val(pv), 8.5, FAINT, 1.0, 0.3, mono=True).drawAtPoint_((gx + gw + 8, Y(pv) - 6))
    if prev:
        C(WHITE, 0.3).set()
        dl = NSBezierPath.bezierPath()
        dl.moveToPoint_((gx, Y(prev)))
        dl.lineToPoint_((gx + gw, Y(prev)))
        dl.setLineWidth_(0.8)
        dl.setLineDash_count_phase_([4, 4], 2, 0)
        dl.stroke()
        attr(f"prev close {_val(prev)}", 8.5, FAINT, 1.0, 0.3).drawAtPoint_((gx + 4, Y(prev) - 13))
    n_ = max(2, int(len(cl) * p))
    ln = NSBezierPath.bezierPath()
    for i in range(n_):
        pt = (X(i), Y(cl[i]))
        ln.moveToPoint_(pt) if i == 0 else ln.lineToPoint_(pt)
    ar = ln.copy()
    ar.lineToPoint_((X(n_ - 1), gy + gh))
    ar.lineToPoint_((gx, gy + gh))
    ar.closePath()
    g = NSGradient.alloc().initWithColors_([C(col, 0.0), C(col, 0.22)])
    g.drawInBezierPath_angle_(ar, -90)
    C(col, 1.0).set()
    ln.setLineWidth_(2.0)
    ln.setLineJoinStyle_(1)
    ln.stroke()
    ex, ey = X(n_ - 1), Y(cl[n_ - 1])
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ex - 3.5, ey - 3.5, 7, 7)).fill()
    ih, il = cl.index(hi_), cl.index(lo)
    for i_, v_, lab in ((ih, hi_, "H"), (il, lo, "L")):
        la = attr(f"{lab} {_val(v_)}", 9, WHITE, 0.8, 0.4, mono=True)
        la.drawAtPoint_((min(X(i_), gx + gw - tw(la)), Y(v_) + (-16 if lab == "H" else 4)))


def _adlist(c, title, rows, x, y, w, h, dl):
    if not rows:
        return _empty(x, y, w, h, title, "Waiting for NSE…")
    head_h = 30
    avail = h - head_h - 8
    rh = max(13.0, min(22.0, avail / len(rows)))
    shown = rows[:max(1, int(avail // rh))]
    fs = 10 if rh >= 17 else 9
    up_ = sum(1 for r in rows if r[1] > 0)
    p = c.P(dl)
    with FS.fx(p, (1 - p) * 14):
        _card(x, y, w, h)
        _head(title, x + 14, y + 10, f"{up_} up · {len(rows) - up_} down", w - 28)
        mx = max(abs(r[1]) for r in rows) or 1
        for i, (name, pc, ad, de) in enumerate(shown):
            yy = y + head_h + i * rh
            c.v.btns.append(((x, yy, w, rh), f"zoom:|{name}"))
            q = c.P(dl + 0.03 * i, 0.45)
            with FS.fx(q, (1 - q) * 22):
                C(_col(pc), (0.05 + 0.12 * min(1.0, abs(pc) / mx)) * q).set()
                rrect(x + 6 + (w - 12) * (1 - q) * 0.5, yy, (w - 12) * (0.5 + 0.5 * q), rh - 2, 5).fill()
                ty = yy + (rh - 2 - fs * 1.3) / 2
                draw_in(attr(name, fs, WHITE, 0.92 * q, 0.45, trunc=True), x + 14, ty, w * 0.34, fs + 4)
                ca = attr(FS.roll(_pct(pc), q), fs, _col(pc), q, 0.6, mono=True)
                ca.drawAtPoint_((x + w * 0.53 - tw(ca), ty))
                if ad + de:
                    _split_bar(x + w * 0.57, yy + rh / 2 - 3.5, w * 0.2, 4, ad, de, q)
                    aa = attr(FS.roll(f"{ad}▲ {de}▼", q), fs - 0.5, DIM, q, 0.4, mono=True)
                    aa.drawAtPoint_((x + w - 14 - tw(aa), ty))


def _pn_wide(c, x, y, w, h, dl, arg):
    _adlist(c, "BROAD MARKET  ·  ADV / DEC", c.d.get("wide") or [], x, y, w, h, dl)


def _pn_sectors(c, x, y, w, h, dl, arg):
    _adlist(c, "SECTORS  ·  ADV / DEC", c.d.get("sectors") or [], x, y, w, h, dl)


def _movlist(c, title, rows, x, y, w, h, dl):
    if not rows:
        return _empty(x, y, w, h, title, "Scanning the Nifty 500…")
    avail = h - 38
    rh = max(16.0, min(24.0, avail / len(rows)))
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _card(x, y, w, h)
        _head(title, x + 14, y + 10, "Nifty 500", w - 28)
        yy = y + 30
        for i, r in enumerate(rows):
            if yy + rh > y + h - 4:
                break
            s, price, pc = r[0], r[1], r[2]
            q = c.P(dl + 0.03 * i, 0.45)
            c.v.btns.append(((x, yy, w, rh), f"zoom:{s}.NS|{s}"))
            with FS.fx(q, (1 - q) * -18):
                _row(x, yy, w, rh, s, price, pc, q)
            yy += rh


def _pn_gainers(c, x, y, w, h, dl, arg):
    _movlist(c, "TOP GAINERS", c.m.get("gainers") or [], x, y, w, h, dl)


def _pn_losers(c, x, y, w, h, dl, arg):
    _movlist(c, "TOP LOSERS", c.m.get("losers") or [], x, y, w, h, dl)


def _pn_movers(c, x, y, w, h, dl, arg):
    if w / max(1, h) > 1.0:
        hw = (w - 8) / 2
        _pn_gainers(c, x, y, hw, h, dl, arg)
        _pn_losers(c, x + hw + 8, y, hw, h, dl + 0.05, arg)
    else:
        hh = (h - 8) / 2
        _pn_gainers(c, x, y, w, hh, dl, arg)
        _pn_losers(c, x, y + hh + 8, w, hh, dl + 0.05, arg)


def _tilemap(c, title, items, x, y, w, h, dl, zoom=None, right=None):
    """Heatmap: one tile per (name, % change), coloured by direction and strength (±2% = full colour)."""
    if not items:
        return _empty(x, y, w, h, title, "Loading…")
    p = c.P(dl)
    with FS.fx(p, 0, (1 - p) * 10):
        _card(x, y, w, h)
        up_ = sum(1 for _, pc in items if (pc or 0) > 0)
        _head(title, x + 14, y + 10, right or f"{up_} up · {len(items) - up_} down", w - 28)
        gx, gy, gw, gh = x + 8, y + 28, w - 16, h - 36
        n = len(items)
        cols = max(1, min(n, round(math.sqrt(n * gw / max(1.0, gh)))))
        rows = math.ceil(n / cols)
        tw_, th_ = gw / cols, gh / rows
        for i, (nm, pc) in enumerate(items):
            tx, ty = gx + (i % cols) * tw_, gy + (i // cols) * th_
            q = c.P(dl + 0.008 * i, 0.4)
            k = min(1.0, abs(pc or 0) / 2.0)
            C(_col(pc), (0.10 + 0.55 * k) * q).set()
            rrect(tx + 1.5, ty + 1.5, tw_ - 3, th_ - 3, 5).fill()
            if zoom:
                c.v.btns.append(((tx, ty, tw_, th_), zoom(nm)))
            fs = max(7.5, min(11.0, th_ * 0.26, tw_ / max(4, len(nm)) * 1.5))
            if th_ >= 30:
                draw_in(attr(nm, fs, WHITE, 0.95 * q, 0.55, trunc=True, align=1), tx + 3, ty + th_ / 2 - fs - 1, tw_ - 6, fs + 4)
                draw_in(attr(_pct(pc), fs - 0.5, WHITE, 0.8 * q, 0.4, mono=True, align=1), tx + 3, ty + th_ / 2 + 1, tw_ - 6, fs + 4)
            else:
                draw_in(attr(f"{nm} {_pct(pc)}", fs, WHITE, 0.9 * q, 0.5, trunc=True, align=1), tx + 3, ty + (th_ - fs * 1.3) / 2, tw_ - 6, fs + 4)


def _pn_heatmap(c, x, y, w, h, dl, arg):
    _tilemap(c, "SECTOR HEATMAP", [(s[0], s[1]) for s in c.d.get("sectors") or []], x, y, w, h, dl,
             zoom=lambda nm: f"zoom:|{nm}")


def _pn_n50map(c, x, y, w, h, dl, arg):
    tape = c.m.get("tape") or []
    _tilemap(c, "NIFTY 50 HEATMAP", [(s, pc) for s, _, pc in tape], x, y, w, h, dl,
             zoom=lambda nm: f"zoom:{nm}.NS|{nm}")


def _pn_news(c, x, y, w, h, dl, arg):
    items = c.d.get("news") or []
    if not items:
        return _empty(x, y, w, h, "HEADLINES", "Loading the news…")
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _card(x, y, w, h)
        _head("HEADLINES", x + 14, y + 10, f"{len(items)} latest", w - 28)
        yy = y + 30
        for i, (title, src, ag) in enumerate(items):
            a1 = attr(title, 10.5, WHITE, 0.9, 0.3, wrap=True)
            hh = min(th(a1, w - 38), 28)
            if yy + hh + 14 > y + h - 6:
                break
            q = c.P(dl + 0.04 * i, 0.45)
            with FS.fx(q, (1 - q) * -16):
                C(C_ACC, 0.8).set()
                rrect(x + 14, yy + 2, 2, hh + 10, 1).fill()
                draw_in(a1, x + 24, yy, w - 38, hh)
                attr(f"{src} · {ag}", 8.5, FAINT, 1.0, 0.3).drawAtPoint_((x + 24, yy + hh))
            yy += hh + 20


def _pn_options(c, x, y, w, h, dl, arg):
    blocks = [(lab, c.x.get(sym)) for sym, lab in (("NIFTY", "NIFTY"), ("BANKNIFTY", "BANK NIFTY")) if c.x.get(sym)]
    if not blocks:
        return _empty(x, y, w, h, "OPTION CHAIN", "Loading the option chain from NSE…")
    p = c.P(dl)
    with FS.fx(p, (1 - p) * -14):
        _card(x, y, w, h)
        _head("OPTION CHAIN  ·  NEAREST EXPIRY", x + 14, y + 10)
        bh = (h - 30) / len(blocks)
        for i, (lab, o) in enumerate(blocks):
            by = y + 30 + i * bh
            if i:
                C(WHITE, 0.06).set()
                rrect(x + 14, by - 4, w - 28, 1, 0).fill()
            attr(lab, 10, WHITE, 0.95, 0.6, kern=1.2).drawAtPoint_((x + 14, by))
            ea = attr(f"exp {o.get('expiry', '')}", 8.5, FAINT, 1.0, 0.3)
            ea.drawAtPoint_((x + w - 14 - tw(ea), by + 1))
            pcr = o.get("pcr")
            cells = [("SPOT", _val(o.get("spot")), WHITE),
                     ("PCR", f"{pcr:.2f}" if pcr else "—", UP if (pcr or 1) > 1.2 else DOWN if (pcr or 1) < 0.8 else WHITE),
                     ("MAX PAIN", _val(o.get("maxpain")), WHITE),
                     ("ATM IV", f"{o['iv']:.1f}%" if o.get("iv") else "—", WHITE),
                     ("CALL WALL", _val(o.get("res")), DOWN),
                     ("PUT WALL", _val(o.get("sup")), UP)]
            cw = (w - 28) / 2
            ch = max(24.0, min(32.0, (bh - 24 - 26) / 3))
            for j, (k_, val, col) in enumerate(cells):
                cx_, cy_ = x + 14 + (j % 2) * cw, by + 20 + (j // 2) * ch
                if cy_ + ch > by + bh:
                    break
                attr(k_, 7.5, FAINT, 1.0, 0.5, kern=1.2).drawAtPoint_((cx_, cy_))
                attr(FS.roll(val, c.P(dl + 0.1, 0.8)), 11, col, 0.95, 0.5, mono=True).drawAtPoint_((cx_, cy_ + 10))
            # where spot sits between the put wall and the call wall
            yb_ = by + 20 + 3 * ch + 6
            sup, res, spot = o.get("sup"), o.get("res"), o.get("spot")
            if sup and res and spot and res > sup and yb_ + 14 < by + bh:
                bx, bw = x + 14, w - 28
                C(WHITE, 0.08).set()
                rrect(bx, yb_, bw, 4, 2).fill()
                g = NSGradient.alloc().initWithColors_([C(UP, 0.7), C(DOWN, 0.7)])
                g.drawInBezierPath_angle_(rrect(bx, yb_, bw, 4, 2), 0)
                fr = max(0.0, min(1.0, (spot - sup) / (res - sup)))
                C(WHITE, 1.0).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(bx + bw * fr - 4, yb_ - 2, 8, 8)).fill()
                mp = o.get("maxpain")
                if mp and sup <= mp <= res:
                    C(_AMBER, 0.9).set()
                    rrect(bx + bw * (mp - sup) / (res - sup) - 1, yb_ - 3, 2, 10, 1).fill()


def _pn_levels(c, x, y, w, h, dl, arg):
    pv = c.x.get("pivot")
    if not pv:
        return _empty(x, y, w, h, "NIFTY LEVELS", "Working out today's levels…")
    idx = {n: v_ for n, v_, _ in c.d.get("indices") or []}
    spot = idx.get("NIFTY 50")
    rows = [("R1", pv["r1"], DOWN), ("CPR top", max(pv["tc"], pv["bc"]), DIM), ("Pivot", pv["p"], C_ACC),
            ("CPR bottom", min(pv["tc"], pv["bc"]), DIM),
            ("S1", pv["s1"], UP), ("Prev high", pv["pdh"], FAINT), ("Prev low", pv["pdl"], FAINT), ("Prev close", pv["pdc"], FAINT)]
    if spot:
        rows.append(("NIFTY now", spot, WHITE))
    rows.sort(key=lambda r: -r[1])
    nd = c.d.get("nifty_day")
    extra = 44 if nd and nd[1] and nd[2] else 0
    rh = max(13.0, min(22.0, (h - 34 - extra) / len(rows)))
    p = c.P(dl)
    with FS.fx(p, (1 - p) * 14):
        _card(x, y, w, h)
        _head("NIFTY LEVELS", x + 14, y + 10, "pivot · CPR · prev day", w - 28)
        yy = y + 30
        for i, (lab, val, col) in enumerate(rows):
            if yy + rh > y + h - extra - 2:
                break
            now = lab == "NIFTY now"
            if now:
                C(C_ACC, 0.16).set()
                rrect(x + 6, yy, w - 12, rh - 2, 5).fill()
            fs = 9.5 if rh >= 16 else 8.5
            ty = yy + (rh - 2 - fs * 1.3) / 2
            C(col, 0.9).set()
            rrect(x + 14, ty + 2, 3, fs, 1.5).fill()
            attr(lab, fs, WHITE if now else DIM, 1.0, 0.55 if now else 0.35).drawAtPoint_((x + 24, ty))
            if spot and not now:
                da = attr(f"{(val - spot) / spot * 100:+.2f}%", fs - 0.5, FAINT, 1.0, 0.3, mono=True)
                da.drawAtPoint_((x + w * 0.62 - tw(da), ty))
            va = attr(FS.roll(_val(val), c.P(dl + 0.05 * i, 0.6)), fs, WHITE, 0.95 if now else 0.8, 0.5, mono=True)
            va.drawAtPoint_((x + w - 14 - tw(va), ty))
            yy += rh
        if extra:
            o_, hi_, lo_, _pc = nd
            yr = y + h - extra + 6
            attr("DAY RANGE", 7.5, FAINT, 1.0, 0.5, kern=1.2).drawAtPoint_((x + 14, yr))
            ra = attr(f"{_val(lo_)} – {_val(hi_)}", 8.5, DIM, 1.0, 0.35, mono=True)
            ra.drawAtPoint_((x + w - 14 - tw(ra), yr - 1))
            bx, bw, by_ = x + 14, w - 28, yr + 18
            C(WHITE, 0.08).set()
            rrect(bx, by_, bw, 5, 2.5).fill()
            if hi_ > lo_:
                if o_:
                    C(DIM, 0.9).set()
                    rrect(bx + bw * (o_ - lo_) / (hi_ - lo_) - 1, by_ - 3, 2, 11, 1).fill()
                if spot:
                    fr = max(0.0, min(1.0, (spot - lo_) / (hi_ - lo_)))
                    C(_col((spot - (o_ or spot))), 0.85).set()
                    rrect(bx, by_, bw * fr * p, 5, 2.5).fill()
                    C(WHITE, 1.0).set()
                    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(bx + bw * fr * p - 4, by_ - 1.5, 8, 8)).fill()


def _pn_events(c, x, y, w, h, dl, arg):
    ev = c.x.get("events") or []
    title = "RESULTS CALENDAR" if c.x.get("events_results") else "CORPORATE EVENTS"
    rows = []
    for sym, ds, purpose in ev:
        dd = _days_to(ds)
        if dd is not None and dd >= 0:
            rows.append((dd, sym or "", ds or "", purpose or ""))
    rows.sort()
    if not rows:
        return _empty(x, y, w, h, title, "Nothing scheduled in NSE's calendar yet." if ev else "Loading NSE's event calendar…")
    p = c.P(dl)
    with FS.fx(p, (1 - p) * 14):
        _card(x, y, w, h)
        _head(title, x + 14, y + 10, f"{len(rows)} upcoming", w - 28)
        yy = y + 30
        rh = 30 if h > 160 else 20
        for i, (dd, sym, ds, purpose) in enumerate(rows):
            if yy + rh > y + h - 4:
                break
            when = "today" if dd == 0 else "tomorrow" if dd == 1 else f"in {dd} days"
            draw_in(attr(sym, 10, WHITE, 0.92, 0.5, trunc=True), x + 14, yy, w * 0.45, 14)
            wa = attr(when, 9, _AMBER if dd <= 1 else DIM, 1.0, 0.45)
            wa.drawAtPoint_((x + w - 14 - tw(wa), yy))
            if rh >= 30:
                draw_in(attr(f"{ds} · {purpose}", 8.5, FAINT, 1.0, 0.3, trunc=True), x + 14, yy + 14, w - 28, 12)
            yy += rh


def _pn_indices(c, x, y, w, h, dl, arg):
    items = [(lab, val, pc) for lab, val, pc in c.d.get("indices") or []]
    if c.d.get("gift"):
        items.insert(1, ("GIFT NIFTY", c.d["gift"][0], c.d["gift"][1]))
    seen = {i[0] for i in items}
    items += [(lab, val, pc) for lab, val, pc in c.d.get("global") or [] if lab not in seen]
    if not items:
        return _empty(x, y, w, h, "INDICES", "Waiting for prices…")
    p = c.P(dl)
    with FS.fx(p, 0, (1 - p) * 10):
        _card(x, y, w, h)
        _head("INDICES", x + 14, y + 10)
        cols = 3 if w > 460 else 2
        gx, gy, gw = x + 10, y + 28, w - 20
        tw_ = (gw - 6 * (cols - 1)) / cols
        th_ = 48.0
        rows_fit = max(1, int((h - 34) // (th_ + 6)))
        for i, (lab, val, pc) in enumerate(items[:rows_fit * cols]):
            tx, ty = gx + (i % cols) * (tw_ + 6), gy + (i // cols) * (th_ + 6)
            q = c.P(dl + 0.03 * i, 0.45)
            with FS.fx(q, 0, (1 - q) * 8):
                C(WHITE, 0.04).set()
                rrect(tx, ty, tw_, th_, 9).fill()
                C(_col(pc), 0.9).set()
                rrect(tx, ty + 10, 2.5, th_ - 20, 1.2).fill()
                draw_in(attr(lab, 8.5, DIM, 1.0, 0.6, kern=1.0, trunc=True), tx + 10, ty + 7, tw_ - 16, 12)
                attr(FS.roll(_val(val), q), 12, WHITE, 0.95, 0.45, mono=True).drawAtPoint_((tx + 10, ty + 23))
                ca = attr(_pct(pc), 9, _col(pc), 1.0, 0.55, mono=True)
                ca.drawAtPoint_((tx + tw_ - 8 - tw(ca), ty + 7))


def _pn_hud(c, x, y, w, h, dl, arg):
    from . import lite_hud as LH
    LH.draw(c, x, y, w, h, dl, arg)


PANELS = {"hud": _pn_hud, "gap": _pn_gap, "mood": _pn_mood, "breadth": _pn_breadth, "fii": _pn_fii, "tabs": _pn_tabs, "orb": _pn_orb,
          "charts": _pn_charts, "bigchart": _pn_bigchart, "wide": _pn_wide, "sectors": _pn_sectors,
          "gainers": _pn_gainers, "losers": _pn_losers, "movers": _pn_movers, "heatmap": _pn_heatmap,
          "n50map": _pn_n50map, "news": _pn_news, "options": _pn_options, "levels": _pn_levels, "events": _pn_events,
          "indices": _pn_indices}


# ================================================================ the conversation, small (bottom left)
def _clean(t):
    import re
    t = re.sub(r"[*#`_>]+", "", t or "")
    return re.sub(r"\s*\n+\s*", "  ·  ", t).strip(" ·")


def _last_exchange(a):
    q = r = None
    for it in reversed(a.content.items):
        if it["role"] == "friday" and r is None and q is None:
            r = _clean((it.get("reply").text if it.get("reply") else it.get("text")) or "")
        elif it["role"] == "user" and q is None:
            q = _clean(it.get("text", ""))
            break
    return q, r


def _chat(c):
    """A small, quiet card with the latest question and her answer; click it for the last few exchanges."""
    v, a, W, H = c.v, c.a, c.W, c.H
    x, y, w, h = 40, H - 100, W * 0.3 - 56, 62
    q, r = _last_exchange(a)
    thinking = a.orb.state == "thinking"
    if LT.LITE:                                          # two plain lines: what you asked, what ULTRON said
        last_q = ("You: " + q) if q else "Ask anything"
        draw_in(attr(last_q, 12, DIM, 1.0, 0.1, trunc=True), x, y + 4, w, 16)
        ans = "Thinking…" if thinking else r if q or r else "Type here, tap ⌥ Option, or tap the orb"
        draw_in(attr(ans or "", 12, C_ACC if thinking else WHITE, 0.9 if q or r else 0.45, 0.1, wrap=True), x, y + 23, w, 34)
        v.btns.append(((x, y, w, h), "chat"))
        return
    else:
        C(WHITE, 0.025).set()
        rrect(x, y, w, h, 12).fill()
        C(WHITE, 0.05).set()
        b = rrect(x + 0.5, y + 0.5, w - 1, h - 1, 12)
        b.setLineWidth_(1)
        b.stroke()
    attr("CHAT", 7.5, FAINT, 1.0, 0.6, kern=1.6).drawAtPoint_((x + 12, y + 8))
    n = sum(1 for it in a.content.items if it["role"] == "user")
    ha = attr(("history ▴" if n > 1 else "") if not getattr(v, "chat_open", False) else "close ▾", 7.5, FAINT, 1.0, 0.4)
    ha.drawAtPoint_((x + w - 12 - tw(ha), y + 8))
    if not q and not r:
        draw_in(attr("Ask anything: type below, tap the orb, or just talk when LIVE is on.", 9, FAINT, 1.0, 0.3, wrap=True),
                x + 12, y + 22, w - 24, 30)
    else:
        if q:
            draw_in(attr("You  ·  " + q, 9, DIM, 0.85, 0.35, trunc=True), x + 12, y + 21, w - 24, 13)
        if thinking:
            attr("ULTRON is thinking…", 9.5, C_ACC, 0.5 + 0.4 * math.sin(time.time() * 4), 0.4).drawAtPoint_((x + 12, y + 37))
        elif r:
            draw_in(attr(r, 9.5, WHITE, 0.7, 0.3, wrap=True), x + 12, y + 35, w - 24, 25)
    v.btns.append(((x, y, w, h), "chat"))


def _chat_full(c):
    v, a, W, H = c.v, c.a, c.W, c.H
    w = W * 0.3 - 56
    h = min(H * 0.55, 520)
    x, y = 40, H - 108 - h
    C((0.03, 0.035, 0.07), 0.96).set()
    rrect(x, y, w, h, 14).fill()
    _card(x, y, w, h, 14)
    v.btns.append(((x, y, w, h), "chat"))
    attr("CONVERSATION", 8.5, DIM, 1.0, 0.6, kern=1.8).drawAtPoint_((x + 14, y + 12))
    ca = attr("click to close", 8, FAINT, 1.0, 0.3)
    ca.drawAtPoint_((x + w - 14 - tw(ca), y + 13))
    blocks = []
    for it in a.content.items:
        if it["role"] == "user":
            blocks.append(attr("You  ·  " + _clean(it.get("text", "")), 9.5, C_ACC, 0.9, 0.45, wrap=True))
        else:
            t_ = _clean((it.get("reply").text if it.get("reply") else it.get("text")) or "")
            if t_:
                blocks.append(attr(t_, 10, WHITE, 0.82, 0.3, wrap=True))
    yy = y + h - 12                                   # newest at the bottom, older ones above until the card is full
    for b_ in reversed(blocks):
        bh = min(th(b_, w - 28), 96)
        if yy - bh < y + 32:
            break
        yy -= bh
        draw_in(b_, x + 14, yy, w - 28, bh)
        yy -= 10


# ================================================================ layouts: the chip in the top bar + the picker
def _layout_chip(c, lay):
    v, a = c.v, c.a
    if LT.LITE and not getattr(v, "edit_on", False):     # just the screen's name between two arrows
        x, y = 208, 32
        la = attr(lay[1], 14, WHITE, 0.95, 0.3)
        w_ = tw(la)
        for ch, bx, act in (("‹", x, "lprev"), ("›", x + w_ + 44, "lnext")):
            draw_in(attr(ch, 20, DIM, 1.0, 0.3, align=1), bx, y + 1, 24, 26)
            v.btns.append(((bx - 4, y - 4, 32, 38), act))
        la.drawAtPoint_((x + 34, y + 6))
        v.btns.append(((x + 32, y, w_ + 6, 32), "lpick"))
        if lay[0] not in LAY.HUDS:
            ea = attr("Customise", 12, DIM, 1.0, 0.1)
            ea.drawAtPoint_((x + w_ + 92, y + 8))
            v.btns.append(((x + w_ + 84, y, tw(ea) + 16, 32), "ledit"))
        return
    xt = 44 + max(tw(attr(" ".join(__import__("friday.persona", fromlist=["ai"]).ai()), 20, WHITE, 1.0, 0.7, kern=4)),
                  tw(attr("MARKET INTELLIGENCE", 10, DIM, 1.0, 0.5, kern=2.4))) + 34
    fav = lay[0] in LAY.favourites(a.settings)
    la = attr(f"{LAY.tag(lay[0])}   {lay[1].upper()}", 10, WHITE, 0.92, 0.6, kern=1.4)
    sub = attr("LAYOUT  ·  click to see all", 7.5, FAINT, 1.0, 0.5, kern=1.2)
    w_ = max(tw(la), tw(sub)) + 30 + 56 + (16 if fav else 0)
    x, y, h = xt, 32, 34
    C(WHITE, 0.05).set()
    rrect(x, y, w_, h, 17).fill()
    for k, (ch, act) in enumerate((("‹", "lprev"), ("›", "lnext"))):
        bx = x + 4 if k == 0 else x + w_ - 30
        C(WHITE, 0.06).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(bx, y + 4, 26, 26)).fill()
        draw_in(attr(ch, 15, WHITE, 0.85, 0.4, align=1), bx, y + 5, 26, 20)
        v.btns.append(((bx, y, 28, h), act))
    la.drawAtPoint_((x + 40, y + 5))
    sub.drawAtPoint_((x + 40, y + 19))
    if fav:
        attr("★", 10, _AMBER, 1.0, 0.5).drawAtPoint_((x + 40 + tw(la) + 6, y + 5))
    v.btns.append(((x + 32, y, w_ - 64, h), "lpick"))
    # customise: edit this layout (a built-in one is copied into "My layouts" first)
    on = getattr(v, "edit_on", False)
    ea = attr("DONE" if on else "✎  CUSTOMISE", 9, (0.02, 0.03, 0.06) if on else WHITE, 1.0, 0.6, kern=1.4)
    ew = tw(ea) + 28
    r_ = (x + w_ + 10, y + 4, ew, 26)
    C(C_ACC if on else WHITE, 0.9 if on else 0.06).set()
    rrect(*r_, 13).fill()
    ea.drawAtPoint_((r_[0] + 14, r_[1] + 7))
    v.btns.append((r_, "edone" if on else "ledit"))


def _wire(lay, x, y, w, h, sel):
    """A wireframe preview of a layout."""
    C((0.02, 0.025, 0.05), 1.0).set()
    rrect(x, y, w, h, 7).fill()
    tp = LAY.tapes_of(lay)
    yy = y + 6
    for _ in tp:
        C(C_ACC, 0.35).set()
        rrect(x + 6, yy, w - 12, 3, 1.5).fill()
        yy += 6
    for name, arg, rx, ry, rw, rh in LAY.rects(lay, x + 6, yy + 2, w - 12, y + h - 6 - yy - 2, 4, 3, fscale=h / 700):
        if name == "gap":
            continue
        if name == "orb":
            r = max(4, min(rw, rh) * 0.28)
            C(C_ACC, 0.25).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(rx + rw / 2 - r * 1.5, ry + rh / 2 - r * 1.5, r * 3, r * 3)).fill()
            C(C_ACC, 0.9).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(rx + rw / 2 - r, ry + rh / 2 - r, 2 * r, 2 * r)).fill()
            continue
        C(WHITE, 0.09 if not sel else 0.12).set()
        rrect(rx, ry, rw, rh, 3).fill()
        lab = LAY.LABELS.get(name, name)
        if lab and rh >= 10 and rw >= 22:
            draw_in(attr(lab, 6.5, WHITE, 0.55, 0.4, trunc=True, align=1), rx + 1, ry + rh / 2 - 4.5, rw - 2, 9)


def _layout_picker(c):
    v, a, W, H = c.v, c.a, c.W, c.H
    st = a.settings
    age = time.time() - getattr(v, "lp_t0", 0)
    p = FS.ease(age / 0.3)
    C((0.0, 0.0, 0.0), 0.6 * p).set()
    rrect(0, 0, W, H, 0).fill()
    v.btns.append(((0, 0, W, H), "lpick"))
    pw, ph = min(W - 120, 1240), min(H - 140, 760)
    x, y = (W - pw) / 2, (H - ph) / 2 + (1 - p) * 16
    with FS.fx(p):
        C((0.04, 0.045, 0.08), 0.98).set()
        rrect(x, y, pw, ph, 18).fill()
        _card(x, y, pw, ph, 18)
        v.btns.append(((x, y, pw, ph), "ovl"))
        attr("DESK LAYOUTS", 12, WHITE, 1.0, 0.6, kern=2.2).drawAtPoint_((x + 26, y + 20))
        attr("click one to use it  ·  ★ favourite  ·  ‹ › in the top bar walk your favourites  ·  ✎ Customise makes your own  ·  remembered every time",
             9, FAINT, 1.0, 0.3).drawAtPoint_((x + 26, y + 40))
        favs = LAY.favourites(st)
        mine = LAY.customs(st)
        tab = getattr(v, "lp_tab", "all")
        tx = x + pw - 26 - 34
        r_ = (tx, y + 18, 30, 30)
        C(WHITE, 0.07).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(*r_)).fill()
        draw_in(attr("✕", 12, WHITE, 0.8, 0.4, align=1), r_[0], r_[1] + 7, 30, 16)
        v.btns.append((r_, "lpick"))
        tx -= 12
        for key, lab in (("mine", f"MY LAYOUTS  {len(mine)}"), ("fav", f"FAVOURITES  {len(favs)}"),
                         ("all", f"READY-MADE  {len(LAY.LAYOUTS)}")):
            la = attr(lab, 9, WHITE if key == tab else DIM, 1.0, 0.6, kern=1.4)
            w_ = tw(la) + 22
            tx -= w_
            r_ = (tx, y + 22, w_, 22)
            C(C_ACC if key == tab else WHITE, 0.2 if key == tab else 0.05).set()
            rrect(*r_, 11).fill()
            la.drawAtPoint_((tx + 11, y + 27))
            v.btns.append((r_, "lptab:" + key))
            tx -= 8
        if tab == "mine":
            ids = [k for k in LAY.CUSTOM if k in mine] + (["+new"] if len(mine) < len(LAY.CUSTOM) else [])
        else:
            ids = favs if tab == "fav" else LAY.IDS
        if not ids:
            draw_in(attr("No favourites yet. Tap the ★ on any layout to add it here.", 12, DIM, 1.0, 0.3, align=1),
                    x, y + ph / 2 - 10, pw, 20)
            return
        cols = 5
        gx, gy = x + 26, y + 70
        cw = (pw - 52 - 14 * (cols - 1)) / cols
        chh = (ph - 70 - 22 - 14 * 3) / 4
        cur = LAY.current(st)[0]
        for i, lid in enumerate(ids):
            cx_, cy_ = gx + (i % cols) * (cw + 14), gy + (i // cols) * (chh + 14)
            q = FS.ease((age - 0.02 * i) / 0.35)
            with FS.fx(q, 0, (1 - q) * 10):
                if lid == "+new":
                    C(WHITE, 0.03).set()
                    rrect(cx_, cy_, cw, chh, 12).fill()
                    bb = rrect(cx_ + 0.75, cy_ + 0.75, cw - 1.5, chh - 1.5, 12)
                    bb.setLineDash_count_phase_([5, 4], 2, 0)
                    C(C_ACC, 0.6).set()
                    bb.stroke()
                    draw_in(attr("+", 30, C_ACC, 0.9, 0.3, align=1), cx_, cy_ + chh / 2 - 40, cw, 40)
                    draw_in(attr("New from the current layout", 10.5, WHITE, 0.9, 0.5, align=1), cx_, cy_ + chh / 2 + 4, cw, 16)
                    draw_in(attr("then click any box to change it", 8.5, FAINT, 1.0, 0.3, align=1), cx_, cy_ + chh / 2 + 22, cw, 14)
                    v.btns.append(((cx_, cy_, cw, chh), "lnew"))
                    continue
                lay = LAY.get(st, lid)
                sel = lid == cur
                C(C_ACC if sel else WHITE, 0.14 if sel else 0.035).set()
                rrect(cx_, cy_, cw, chh, 12).fill()
                if sel:
                    C(C_ACC, 0.9).set()
                    bb = rrect(cx_ + 0.75, cy_ + 0.75, cw - 1.5, chh - 1.5, 12)
                    bb.setLineWidth_(1.5)
                    bb.stroke()
                v.btns.append(((cx_, cy_, cw, chh), "lay:" + lid))
                prh = chh - 50
                _wire(lay, cx_ + 8, cy_ + 8, cw - 16, prh, sel)
                attr(LAY.tag(lid), 9, C_ACC, 1.0, 0.6, mono=True).drawAtPoint_((cx_ + 10, cy_ + prh + 14))
                draw_in(attr(lay[1], 10.5, WHITE, 0.95, 0.55, trunc=True), cx_ + 32, cy_ + prh + 13, cw - 64, 15)
                draw_in(attr(lay[2], 8, FAINT, 1.0, 0.3, trunc=True), cx_ + 10, cy_ + prh + 30, cw - 20, 12)
                isf = lid in favs
                r_ = (cx_ + cw - 30, cy_ + prh + 10, 22, 20)
                attr("★" if isf else "☆", 13, _AMBER if isf else DIM, 1.0, 0.4).drawAtPoint_((r_[0] + 4, r_[1] + 1))
                v.btns.append((r_, "lfav:" + lid))
                if LAY.is_custom(lid):                # your own: edit / delete
                    bx_ = cx_ + cw - 12
                    for lab, act in (("delete", "ldel:" + lid), ("✎ edit", "ledit:" + lid)):
                        la = attr(lab, 8.5, WHITE, 0.9, 0.5)
                        bw_ = tw(la) + 16
                        bx_ -= bw_
                        r2 = (bx_, cy_ + 12, bw_, 18)
                        bx_ -= 6
                        C((0.02, 0.03, 0.06), 0.85).set()
                        rrect(*r2, 9).fill()
                        la.drawAtPoint_((bx_ + 8, cy_ + 14))
                        v.btns.append((r2, act))


# ================================================================ customise: click a box, pick what it shows
def _edit_overlay(c, lay, boxes, y_tapes):
    v, a, W, H = c.v, c.a, c.W, c.H
    st = a.settings
    pulse = 0.55 + 0.35 * math.sin(time.time() * 3)
    for i, (name, arg, x, y, w, h) in enumerate(boxes):
        sel = getattr(v, "edit_slot", None) == i
        C((0.02, 0.03, 0.06), 0.35 if not sel else 0.15).set()
        rrect(x, y, w, max(h, 24), 10).fill()
        bb = rrect(x + 1, y + 1, w - 2, max(h, 24) - 2, 10)
        bb.setLineWidth_(2 if sel else 1.3)
        bb.setLineDash_count_phase_([6, 4], 2, (time.time() * 12) % 10)
        C(C_ACC, 1.0 if sel else pulse).set()
        bb.stroke()
        lab = LAY.CHOICE_LABEL.get(name + (":" + arg if arg else ""), LAY.CHOICE_LABEL.get(name, name))
        la = attr(f"{lab}   ▾", 9.5, (0.02, 0.03, 0.06), 1.0, 0.6)
        bw = tw(la) + 22
        r_ = (x + (w - bw) / 2, y + min(max(h, 24) / 2 - 12, 40), bw, 24)
        C(C_ACC, 0.95).set()
        rrect(*r_, 12).fill()
        la.drawAtPoint_((r_[0] + 11, r_[1] + 5))
        v.btns.append(((x, y, w, max(h, 24)), f"slot:{i}"))
    # banner: name, tapes on/off, done
    tp = LAY.tapes_of(lay)
    items = [(f"EDITING  ·  {lay[1].upper()}", None, True), ("click any box to change what it shows", None, False),
             (("✓ " if "mk" in tp else "○ ") + "Markets tape", "etape:mk", False),
             (("✓ " if "nw" in tp else "○ ") + "News tape", "etape:nw", False), ("Rename", "ename", False),
             ("Done", "edone", False)]
    atts = [attr(t, 9.5 if not bold else 10, WHITE if act else (C_ACC if bold else DIM), 1.0, 0.6 if bold or act else 0.35,
                 kern=1.2 if bold else 0) for t, act, bold in items]
    tot = sum(tw(a_) + (30 if items[k][1] else 18) for k, a_ in enumerate(atts)) + 20
    x = (W - tot) / 2
    y = 72
    C((0.03, 0.04, 0.08), 0.95).set()
    rrect(x, y, tot, 26, 13).fill()
    C(C_ACC, 0.5).set()
    bb = rrect(x + 0.5, y + 0.5, tot - 1, 25, 12.5)
    bb.stroke()
    xx = x + 14
    for (t, act, bold), a_ in zip(items, atts):
        if act:
            r_ = (xx - 4, y + 3, tw(a_) + 20, 20)
            C(C_ACC if act == "edone" else WHITE, 0.85 if act == "edone" else 0.08).set()
            rrect(*r_, 10).fill()
            if act == "edone":
                a_ = attr(t, 9.5, (0.02, 0.03, 0.06), 1.0, 0.6)
            a_.drawAtPoint_((xx + 6, y + 6))
            v.btns.append((r_, act))
            xx += tw(a_) + 30
        else:
            a_.drawAtPoint_((xx, y + 6))
            xx += tw(a_) + 18
    if getattr(v, "edit_slot", None) is not None:
        _chooser(c, boxes)


def _chooser(c, boxes):
    v, W, H = c.v, c.W, c.H
    i = v.edit_slot
    if i >= len(boxes):
        v.edit_slot = None
        return
    name, arg, bx, by, bw_, bh_ = boxes[i]
    curk = name + (":" + arg if arg else "")
    cols, cw, rh = 2, 190, 28
    rows = math.ceil(len(LAY.CHOICES) / cols)
    w, h = cols * cw + 28, rows * rh + 52
    x = min(max(20, bx + bw_ / 2 - w / 2), W - w - 20)
    y = min(max(110, by + 30), H - h - 20)
    C((0.04, 0.05, 0.09), 0.98).set()
    rrect(x, y, w, h, 14).fill()
    _card(x, y, w, h, 14)
    v.btns.append(((x, y, w, h), "ovl"))
    attr("SHOW IN THIS BOX", 9, DIM, 1.0, 0.6, kern=1.6).drawAtPoint_((x + 16, y + 14))
    for k, (key, lab) in enumerate(LAY.CHOICES):
        cx_, cy_ = x + 14 + (k // rows) * cw, y + 38 + (k % rows) * rh
        on = key == curk
        r_ = (cx_, cy_, cw - 8, rh - 4)
        C(C_ACC if on else WHITE, 0.25 if on else 0.04).set()
        rrect(*r_, 8).fill()
        attr(lab, 10, WHITE, 0.95 if on else 0.8, 0.5 if on else 0.35).drawAtPoint_((cx_ + 10, cy_ + 5))
        v.btns.append((r_, "put:" + key))


def apply_layout(v, lid):
    from .ui import save_settings
    a = v.app
    lay = LAY.get(a.settings, lid)
    if lay is None:
        return
    a.settings[LAY.KEY] = lid
    for _, stk in lay[4]:
        for s_, _w in stk:
            nm, _, arg = s_.partition(":")
            if nm == "tabs" and arg:
                v.left_tab = arg
    save_settings(a.settings)
    v.board_t0 = time.time()                         # replay the entrance in the new arrangement
    v.zoom = None
    if not LAY.is_custom(lid):
        v.edit_on, v.edit_slot = False, None


def _start_edit(v, lid=None):
    from .ui import save_settings
    st = v.app.settings
    cur = LAY.get(st, lid) if lid else LAY.current(st)
    if cur is None:
        return
    if not LAY.is_custom(cur[0]):                    # a ready-made layout: copy it into My layouts first
        new = LAY.make_custom(st, cur)
        if new is None:                              # all five used: show them so one can be edited or deleted
            v.layout_picker, v.lp_t0, v.lp_tab = True, time.time(), "mine"
            return
        save_settings(st)
        cur = LAY.get(st, new)
    apply_layout(v, cur[0])
    v.edit_on, v.edit_slot, v.layout_picker = True, None, False


def layout_action(v, act):
    """Picker, layout steps, favourites, chat, and customise (ledit, slot:i, put:panel, etape:mk|nw, ename, edone, ldel:id)."""
    from .ui import save_settings
    a = v.app
    st = a.settings
    if act == "lpick":
        v.layout_picker = not getattr(v, "layout_picker", False)
        v.lp_t0 = time.time()
    elif act in ("lnext", "lprev"):
        apply_layout(v, LAY.step(st, 1 if act == "lnext" else -1))
    elif act.startswith("lay:"):
        apply_layout(v, act[4:])
        v.layout_picker = False
    elif act.startswith("lfav:"):
        lid = act[5:]
        favs = LAY.favourites(st)
        st["desk_layout_favs"] = [f for f in favs if f != lid] if lid in favs else favs + [lid]
        save_settings(st)
    elif act.startswith("lptab:"):
        v.lp_tab = act[6:]
    elif act == "chat":
        v.chat_open = not getattr(v, "chat_open", False)
    elif act == "ledit" or act.startswith("ledit:"):
        _start_edit(v, act[6:] or None)
    elif act == "lnew":
        cur = LAY.current(st)
        new = LAY.make_custom(st, cur)
        if new:
            save_settings(st)
            apply_layout(v, new)
            v.edit_on, v.edit_slot, v.layout_picker = True, None, False
    elif act.startswith("ldel:"):
        lid = act[5:]
        (st.get("desk_custom") or {}).pop(lid, None)
        st["desk_layout_favs"] = [f for f in st.get("desk_layout_favs") or [] if f != lid]
        if st.get(LAY.KEY) == lid:
            st[LAY.KEY] = LAY.DEFAULT
            v.edit_on = False
        save_settings(st)
    elif act == "edone":
        v.edit_on, v.edit_slot = False, None
        v.board_t0 = time.time()
    elif act.startswith("slot:"):
        i = int(act[5:])
        v.edit_slot = None if getattr(v, "edit_slot", None) == i else i
    elif act.startswith("put:"):
        lid = st.get(LAY.KEY)
        cs = (st.get("desk_custom") or {}).get(lid)
        i = getattr(v, "edit_slot", None)
        if cs is not None and i is not None:
            sl = list(cs.get("slots") or LAY.slots_of(LAY.get(st, lid)))
            if i < len(sl):
                sl[i] = act[4:]
                cs["slots"] = sl
                save_settings(st)
        v.edit_slot = None
    elif act.startswith("etape:"):
        lid = st.get(LAY.KEY)
        cs = (st.get("desk_custom") or {}).get(lid)
        if cs is not None:
            tp = (cs.get("tapes") if cs.get("tapes") is not None else LAY.get(st, lid)[3]).split()
            k = act[6:]
            tp = [t for t in tp if t != k] if k in tp else [t for t in ("mk", "nw") if t in tp + [k]]
            cs["tapes"] = " ".join(tp)
            save_settings(st)
    elif act == "ename":
        lid = st.get(LAY.KEY)
        cs = (st.get("desk_custom") or {}).get(lid)
        if cs is not None:
            from AppKit import NSAlert, NSTextField
            al = NSAlert.alloc().init()
            al.setMessageText_("Name this layout")
            al.addButtonWithTitle_("Save")
            al.addButtonWithTitle_("Cancel")
            tf = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 240, 24))
            tf.setStringValue_(cs.get("name") or LAY.get(st, lid)[1])
            al.setAccessoryView_(tf)
            al.window().setLevel_(v.window().level() + 1)
            if al.runModal() == 1000 and tf.stringValue().strip():
                cs["name"] = tf.stringValue().strip()[:28]
                save_settings(st)


def voice_layout(v, op) -> str:
    """'layout 5' / 'agla layout' / 'pichla layout' / 'favourite layout' / 'layouts dikhao' / 'layout customise karo'."""
    st = v.app.settings
    if op == "pick":
        v.layout_picker, v.lp_t0 = True, time.time()
        return ""
    if op == "edit":
        _start_edit(v)
        return LAY.current(st)[1]
    if op == "fav":
        favs = LAY.favourites(st)
        if favs:
            cur = st.get(LAY.KEY)
            lid = favs[(favs.index(cur) + 1) % len(favs)] if cur in favs else favs[0]
        else:
            lid = LAY.step(st, 1)
    elif op == "save":
        lid = LAY.current(st)[0]
        favs = LAY.favourites(st)
        if lid not in favs:
            from .ui import save_settings
            st["desk_layout_favs"] = favs + [lid]
            save_settings(st)
        return LAY.current(st)[1]
    elif isinstance(op, int):
        lid = LAY.IDS[max(1, min(len(LAY.IDS), op)) - 1]
    else:
        lid = LAY.step(st, -1 if op == "prev" else 1)
    apply_layout(v, lid)
    return LAY.get(st, lid)[1]


# ================================================================ left card: global cues / watchlist / alerts
def _left_tabs(v, a, d, xl, y, wl, hh, P):
    tab = getattr(v, "left_tab", "cues")
    _card(xl, y, wl, hh)
    tx = xl + 10
    for key, lab in (("cues", "GLOBAL CUES"), ("watch", "WATCHLIST"), ("alerts", "ALERTS")):
        la = attr(lab, 8.5, WHITE if key == tab else DIM, 1.0, 0.6, kern=1.4)
        w_ = tw(la) + 14
        r_ = (tx, y + 7, w_, 18)
        C(C_ACC if key == tab else WHITE, 0.2 if key == tab else 0.04).set()
        rrect(*r_, 9).fill()
        la.drawAtPoint_((tx + 7, y + 10))
        v.btns.append((r_, "ltab:" + key))
        tx += w_ + 5
    yb = y + hh
    yy = y + 34
    if tab == "cues":
        cues = d.get("cues") or []
        groups = []
        for c in cues:
            if not groups or groups[-1][0] != c[1]:
                groups.append((c[1], []))
            groups[-1][1].append(c)
        v._cue_i = 0
        rh = max(15.0, min(24.0, (yb - y - 34 - len(groups) * 18 - 8) / max(1, len(cues))))
        for grp, rows in groups:
            if yy + 18 > yb - 6:
                break
            attr(grp, 8, FAINT, 1.0, 0.6, kern=1.6).drawAtPoint_((xl + 14, yy + 3))
            yy += 16
            for name, _, val, pc in rows:
                if yy + rh > yb - 4:
                    break
                ri = v._cue_i
                v._cue_i = ri + 1
                q = P(0.55 + 0.04 * ri, 0.45)
                with FS.fx(q, (1 - q) * -18):
                    _row(xl, yy, wl, rh, name, val, pc, q)
                yy += rh
            yy += 2
        return
    if tab == "watch":
        rows = d.get("watch") or []
        wl_ = a.brain.state.get("watchlist", [])
        if not wl_:
            draw_in(attr("Watchlist is empty. Say \"Reliance watchlist me daalo\".", 10, DIM, 1.0, 0.3, wrap=True), xl + 14, yy, wl - 28, 40)
            return
        if not rows:
            draw_in(attr("Loading prices…", 10, DIM, 1.0, 0.3), xl + 14, yy, wl - 28, 16)
            return
        rh = max(16.0, min(24.0, (yb - yy - 6) / max(1, len(rows))))
        for name, val, pc in rows:
            if yy + rh > yb - 4:
                break
            _row(xl, yy, wl, rh, name, val, pc, 1.0)
            yy += rh
        return
    # alerts: what is armed, then what fired
    al = a.brain.state.get("alerts", [])
    hist = list(reversed(a.brain.state.get("alert_history", [])))
    from . import extras as X
    from .lang import px
    attr(f"ACTIVE  {len(al)}", 8, FAINT, 1.0, 0.6, kern=1.6).drawAtPoint_((xl + 14, yy))
    yy += 16
    if not al:
        attr("None. Say \"Reliance 1400 ke upar alert\" or \"RSI 70\".", 9.5, DIM, 1.0, 0.3).drawAtPoint_((xl + 14, yy))
        yy += 18
    for al_ in al[:8]:
        if yy + 18 > yb - 60:
            break
        smart = bool(al_.get("type"))
        what = X.smart_label(al_) if smart else ("≥ " if al_["dir"] == "above" else "≤ ") + px(al_["lvl"], al_.get("u", ""))
        draw_in(attr(al_["n"], 10, WHITE, 0.92, 0.45, trunc=True), xl + 14, yy, wl * 0.5, 14)
        ta = attr(("◆ " if smart else "") + what, 9.5, C_ACC if smart else DIM, 1.0, 0.45, mono=True)
        ta.drawAtPoint_((xl + wl - 14 - tw(ta), yy))
        yy += 18
    yy += 8
    attr("HISTORY", 8, FAINT, 1.0, 0.6, kern=1.6).drawAtPoint_((xl + 14, yy))
    yy += 16
    if not hist:
        attr("No alert has fired yet.", 9.5, DIM, 1.0, 0.3).drawAtPoint_((xl + 14, yy))
    for h in hist:
        if yy + 28 > yb - 4:
            break
        draw_in(attr(h["n"], 10, WHITE, 0.9, 0.45, trunc=True), xl + 14, yy, wl * 0.55, 14)
        ta = attr(time.strftime("%d %b %H:%M", time.localtime(h["at"])), 8.5, FAINT, 1.0, 0.3, mono=True)
        ta.drawAtPoint_((xl + wl - 14 - tw(ta), yy + 1))
        draw_in(attr(h["msg"], 9, DIM, 1.0, 0.3, trunc=True), xl + 14, yy + 14, wl - 28, 13)
        yy += 30


def _row(xl, yy, wl, rh, name, val, pc, q):
    if LT.LITE:                                          # no tinted box: a hairline under the row
        C(WHITE, 0.06).set()
        NSBezierPath.fillRect_(NSMakeRect(xl + 14, yy + rh - 1.5, wl - 28, 1))
    else:
        C(_col(pc), (0.05 + 0.1 * min(1.0, abs(pc or 0) / 1.5)) * q).set()
        rrect(xl + 6, yy, (wl - 12) * (0.3 + 0.7 * q), rh - 2, 5).fill()
    ty = yy + (rh - 2 - 13) / 2
    draw_in(attr(name, 10, WHITE, 0.92, 0.45, trunc=True), xl + 14, ty, wl * 0.4, 15)
    va = attr(FS.roll(_val(val), q), 10, DIM, 1.0, 0.4, mono=True)
    va.drawAtPoint_((xl + wl * 0.66 - tw(va), ty))
    ca = attr(FS.roll(_pct(pc), q), 10, _col(pc), 1.0, 0.6, mono=True)
    ca.drawAtPoint_((xl + wl - 14 - tw(ca), ty))


# ================================================================ alert flashes
def _recent(B, secs=10):
    now = time.time()
    return [f for f in B.flashes if now - f[0] < secs]


def _flash_ring(B, lab, x, y, w, h):
    for t0, l, dlt, p in _recent(B):
        if l == lab:
            pa = 0.5 + 0.5 * math.sin((time.time() - t0) * 9)
            C(_col(dlt), 0.35 + 0.5 * pa).set()
            b = rrect(x - 1, y - 1, w + 2, h + 2, 13)
            b.setLineWidth_(2.2)
            b.stroke()


def _flash_banner(v, B, xc, wc, y1):
    fl = _recent(B, 8)
    if not fl:
        return
    t0, lab, dlt, p = fl[-1]
    age = time.time() - t0
    pa = 0.55 + 0.45 * math.sin(age * 8)
    txt = f"{lab}  {'▲' if dlt > 0 else '▼'} {abs(dlt):.2f}% in a minute  ·  {_pct(p)} today"
    la = attr(txt, 12, WHITE, 1.0, 0.6, kern=0.6)
    w_ = tw(la) + 36
    x = xc + (wc - w_) / 2
    C(_col(dlt), 0.22 + 0.2 * pa).set()
    rrect(x, y1 - 2, w_, 28, 14).fill()
    C(_col(dlt), 0.9).set()
    b = rrect(x + 0.5, y1 - 1.5, w_ - 1, 27, 14)
    b.setLineWidth_(1.2)
    b.stroke()
    la.drawAtPoint_((x + 18, y1 + 4))
    key = (t0, lab)
    if getattr(v, "_flash_said", None) != key:          # say it once
        v._flash_said = key
        a = v.app
        if B.flash_speak and not a.speaker.speaking():
            a.speaker.say(f"{lab} {'up' if dlt > 0 else 'down'} {abs(dlt):.1f} percent in a minute.", False)


# ================================================================ click to expand: one chart, big
def _zoom(v, x, y, w, h):
    z = v.zoom
    age = time.time() - z.get("t0", 0)
    p = FS.ease(age / 0.35)
    with FS.fx(p, 0, (1 - p) * 12):
        C((0.03, 0.035, 0.07), 1.0).set()
        rrect(x, y, w, h, 14).fill()
        _card(x, y, w, h, 14)
        v.btns.append(((x, y, w, h), "unzoom"))
        attr(z["n"].upper(), 12, WHITE, 1.0, 0.6, kern=2).drawAtPoint_((x + 20, y + 16))
        attr("click or say \"chhota karo\" to close", 9, FAINT, 1.0, 0.3).drawAtPoint_((x + 20, y + 36))
        ser = z.get("ser")
        if not ser:
            msg = "No intraday data for this one." if z.get("failed") else "Loading the chart…"
            draw_in(attr(msg, 12, DIM, 0.6 + 0.4 * math.sin(time.time() * 3), 0.4, align=1), x, y + h / 2 - 10, w, 20)
            return
        cl, prev, pc = ser
        _line_big(x, y, w, h, cl, prev, pc, FS.ease(age / 0.9))


# ================================================================ desk settings
PRESETS = [("^NSEI", "NIFTY 50"), ("^NSEBANK", "BANK NIFTY"), ("GC=F", "XAUUSD"), ("NIFTY_FIN_SERVICE.NS", "FIN NIFTY"),
           ("^BSESN", "SENSEX"), ("^INDIAVIX", "INDIA VIX"), ("SI=F", "SILVER"), ("CL=F", "CRUDE"),
           ("USDINR=X", "USD / INR"), ("BTC-USD", "BITCOIN"), ("^GSPC", "S&P 500"), ("^IXIC", "NASDAQ")]


def settings_action(v, act):
    a = v.app
    B = a.board
    st = a.settings
    if act == "close":
        v.desk_settings = False
        return
    if act.startswith("slot"):
        k = int(act[4:])
        cur = list(B.charts or BD.CHARTS)
        ys = [y for y, _ in PRESETS]
        i = ys.index(cur[k][0]) if cur[k][0] in ys else -1
        nxt = next(PRESETS[(i + j) % len(PRESETS)] for j in range(1, len(PRESETS) + 1)
                   if PRESETS[(i + j) % len(PRESETS)][0] not in [c[0] for c in cur])
        cur[k] = nxt
        a.set_desk_charts(cur)
    elif act == "flash":
        B.flash_on = not B.flash_on
        st["desk_flash"] = B.flash_on
    elif act == "speak":
        B.flash_speak = not B.flash_speak
        st["desk_flash_speak"] = B.flash_speak
    elif act == "pct":
        opts = [0.2, 0.3, 0.5, 1.0]
        B.flash_pct = opts[(opts.index(B.flash_pct) + 1) % len(opts)] if B.flash_pct in opts else 0.3
        st["desk_flash_pct"] = B.flash_pct
    elif act == "tab":
        tabs = ["cues", "watch", "alerts"]
        st["desk_left_tab"] = tabs[(tabs.index(st.get("desk_left_tab", "cues")) + 1) % 3]
        v.left_tab = st["desk_left_tab"]
    elif act == "reset":
        a.set_desk_charts(list(BD.CHARTS))
    from .ui import save_settings
    save_settings(st)


def _settings(v, a, W, H):
    B = a.board
    w, h = 460, 330
    x, y = (W - w) / 2, (H - h) / 2 - 20
    C((0.0, 0.0, 0.0), 0.55).set()
    rrect(0, 0, W, H, 0).fill()
    v.btns.append(((0, 0, W, H), "ds:close"))
    C((0.05, 0.06, 0.1), 0.98).set()
    rrect(x, y, w, h, 16).fill()
    _card(x, y, w, h, 16)
    v.btns.append(((x, y, w, h), "ovl"))
    attr("DESK SETTINGS", 11, WHITE, 1.0, 0.6, kern=2).drawAtPoint_((x + 22, y + 18))
    attr("saved on this Mac  ·  click a value to change it", 9, FAINT, 1.0, 0.3).drawAtPoint_((x + 22, y + 36))
    rows = []
    for k, (_, lab) in enumerate(B.charts or BD.CHARTS):
        rows.append((f"Chart {k + 1}", lab, f"slot{k}"))
    rows += [("Alert flashes", "On" if B.flash_on else "Off", "flash"),
             ("Flash when a move in 1 min ≥", f"{B.flash_pct:g}%", "pct"),
             ("Say flashes out loud", "On" if B.flash_speak else "Off", "speak"),
             ("Left card opens on", a.settings.get("desk_left_tab", "cues").title(), "tab")]
    yy = y + 62
    for lab, val, act in rows:
        attr(lab, 11, DIM, 1.0, 0.4).drawAtPoint_((x + 22, yy + 4))
        va = attr(val, 11, WHITE, 1.0, 0.55)
        bw = max(90, tw(va) + 26)
        r_ = (x + w - 22 - bw, yy, bw, 22)
        hov = False
        C(C_ACC, 0.16).set()
        rrect(*r_, 11).fill()
        draw_in(attr(val, 11, WHITE, 1.0, 0.55, align=1), r_[0], yy + 3, bw, 16)
        v.btns.append((r_, "ds:" + act))
        yy += 32
    r_ = (x + 22, y + h - 40, 120, 24)
    C(WHITE, 0.07).set()
    rrect(*r_, 12).fill()
    draw_in(attr("Reset charts", 10.5, DIM, 1.0, 0.5, align=1), r_[0], r_[1] + 5, r_[2], 16)
    v.btns.append((r_, "ds:reset"))
    r_ = (x + w - 22 - 90, y + h - 40, 90, 24)
    C(C_ACC, 0.8).set()
    rrect(*r_, 12).fill()
    draw_in(attr("Done", 11, (0.02, 0.03, 0.06), 1.0, 0.6, align=1), r_[0], r_[1] + 5, r_[2], 16)
    v.btns.append((r_, "ds:close"))
