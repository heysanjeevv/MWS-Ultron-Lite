"""ULTRON full-screen "stage": the whole screen becomes her command centre.

Centre: ULTRON herself, large, inside slowly turning HUD rings, with what she's doing underneath.
Left: the conversation (same items as the notch panel). Right: live market tiles and the latest data card.
Bottom: a type box (or just talk: live mode switches on when the stage opens). Esc or the ✕ closes it."""
from __future__ import annotations

import math
import os
import random
import time

import re

import objc
from AppKit import (NSApp, NSBackingStoreBuffered, NSBezierPath, NSColor, NSFocusRingTypeNone, NSGradient,
                    NSGraphicsContext, NSMakeRect, NSScreen, NSScrollView, NSTextField, NSView, NSWindow,
                    NSWindowStyleMaskBorderless)
from Quartz import CGContextRestoreGState, CGContextSaveGState, CGContextSetAlpha, CGContextTranslateCTM

from . import session
from . import lite as LT
from . import stage_themes as ST
from .lang import pct, px
from .ui import (ACCENT, BG, C, DIM, DOWN, FAINT, LEVEL, UP, VIOLET, WHITE, ContentView, attr, chg_col, draw_in, font,
                 level_map, pill, rrect, sparkline, th, tw)

def ease(p):
    if LT.LITE:
        return 1.0                                       # no reveal animations
    p = max(0.0, min(1.0, p))
    return 1 - (1 - p) ** 3


class fx:
    """with fx(alpha, dx, dy): everything drawn inside fades/slides together."""
    def __init__(self, alpha=1.0, dx=0.0, dy=0.0):
        self.a, self.dx, self.dy = alpha, dx, dy

    _stack = []

    def __enter__(self):
        self.ctx = NSGraphicsContext.currentContext().CGContext()
        CGContextSaveGState(self.ctx)
        a = (fx._stack[-1] if fx._stack else 1.0) * max(0.0, min(1.0, self.a))
        fx._stack.append(a)
        CGContextSetAlpha(self.ctx, a)
        if self.dx or self.dy:
            CGContextTranslateCTM(self.ctx, self.dx, self.dy)
        return self

    def __exit__(self, *a):
        fx._stack.pop()
        CGContextRestoreGState(self.ctx)


_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def roll(text, p):
    """Count every number in a label up from zero: '₹1,327.10' at p=0.5 -> '₹663.55'."""
    if p >= 1:
        return text

    def sub(m):
        t = m.group(0)
        v = float(t.replace(",", "")) * p
        dec = len(t.split(".")[1]) if "." in t else 0
        out = f"{v:,.{dec}f}" if "," in t else f"{v:.{dec}f}"
        return out
    return _NUM.sub(sub, text)


def _num(v):
    """'₹1,234.50' / '24,350.1' / '12.3%' -> float, else None."""
    if isinstance(v, (int, float)):
        return float(v)
    try:
        t = "".join(ch for ch in str(v) if ch.isdigit() or ch in ".-")
        return float(t) if t not in ("", "-", ".") else None
    except ValueError:
        return None


def plan_panels(reply):
    """Split one answer across the stage so no two areas repeat each other.
    Returns (centre, details): centre = (kind, card) for the big graphic; details = list of
    ('card', card) / ('stats', [(label, value, colour)]) / ('chips', [...]) for the right column."""
    if reply is None:
        return None, []
    cards = list(reply.cards or [])
    centre = None
    for c in cards:                                  # 0) a report can name its own centrepiece
        if c.get("hero"):
            centre = ({"facts": "facts", "table": "bars", "checks": "verdict"}.get(c.get("type"), "facts"), c)
            break
    for c in ([] if centre else cards):              # 1) a price chart beats everything
        if c.get("type") in ("quote", "analysis", "chart") and len(c.get("spark") or []) > 2:
            centre = ("chart", c); break
    if centre is None:
        for c in cards:                              # 2) a table of moves -> bar chart
            rows = c.get("rows") or []
            if c.get("type") == "table" and sum(1 for r in rows if len(r) > 2 and r[2] is not None) >= 2:
                centre = ("bars", c); break
    if centre is None:
        for c in cards:
            t = c.get("type")
            if t == "table" and sum(1 for r in c.get("rows") or [] if len(r) > 1 and _num(r[1]) is not None) >= 2:
                centre = ("vbars", c); break
            if t in ("quote", "analysis", "chart"):
                centre = ("levels", c); break
            if t == "facts":
                centre = ("facts", c); break
            if t == "checks":
                centre = ("verdict", c); break
            if t == "news" and c.get("items"):
                centre = ("headline", c); break
    details = []
    used = centre[1] if centre else None
    for c in cards:
        if c is not used:
            details.append(("card", c))
    if centre:
        k, c = centre
        if k == "bars":
            rows = [r for r in c["rows"] if len(r) > 2 and r[2] is not None]
            up = sum(1 for r in rows if r[2] > 0)
            dn = sum(1 for r in rows if r[2] < 0)
            best = max(rows, key=lambda r: r[2])
            worst = min(rows, key=lambda r: r[2])
            avg = sum(r[2] for r in rows) / len(rows)
            details.insert(0, ("breadth", (up, dn, len(rows) - up - dn)))
            details.insert(1, ("stats", [("Strongest", f"{best[0]}  {pct(best[2])}", chg_col(best[2])),
                                         ("Weakest", f"{worst[0]}  {pct(worst[2])}", chg_col(worst[2])),
                                         ("Average move", pct(avg), chg_col(avg)),
                                         ("Spread", f"{best[2] - worst[2]:.2f} pts", WHITE)]))
        elif k in ("chart", "levels") and not c.get("no_stats"):
            u = c.get("unit", "")
            st = []
            if c.get("price") is not None:
                st.append(("Price", px(c["price"], u), WHITE))
            if c.get("chg") is not None:
                st.append(("Change", pct(c["chg"]), chg_col(c["chg"])))
            if c.get("hi") is not None and c.get("lo") is not None:
                st.append(("Day range", f"{px(c['lo'], u)} – {px(c['hi'], u)}", WHITE))
            if c.get("trend"):
                st.append(("Trend", {"up": "Uptrend", "down": "Downtrend"}.get(c["trend"], "Range"),
                           UP if c["trend"] == "up" else DOWN if c["trend"] == "down" else DIM))
            if c.get("rsi") is not None:
                st.append(("RSI", f"{c['rsi']:.0f}", WHITE))
            if c.get("bias"):
                st.append(("Bias", f"{c['bias'].capitalize()} {c.get('conf') or ''}".strip(), WHITE))
            for lab, key, col in (("Supports", "support", UP), ("Resistances", "resistance", DOWN)):
                if c.get(key):
                    st.append((lab, "  ·  ".join(px(v, u) for v in c[key][:3]), col))
            if st:
                details.insert(0, ("stats", st))
        elif k == "headline":
            rest = dict(c, items=c["items"][1:6], title="More headlines")
            if rest["items"]:
                details.insert(0, ("card", rest))
    from .ui import news_lines
    nl = news_lines(reply.text or "")
    if nl:
        details.append(("headlines", nl[:5]))
    if reply.chips:
        details.append(("chips", list(reply.chips)[:4]))
    return centre, details

_rng = random.Random(3)
_DUST = [(_rng.random(), _rng.random(), _rng.random()) for _ in range(140)]


class StageWindow(NSWindow):
    def canBecomeKeyWindow(self):
        return True

    def canBecomeMainWindow(self):
        return True

    def cancelOperation_(self, s):          # Esc
        self.handle_esc()

    @objc.python_method
    def handle_esc(self):
        """Esc closes what is open on top (a chooser, the layout picker, the chat, edit mode, themes), else the
        full screen itself."""
        if not self.app:
            return
        v = self.contentView()
        if getattr(v, "edit_slot", None) is not None:
            v.edit_slot = None
        elif getattr(v, "layout_picker", False) or getattr(v, "chat_open", False):
            v.layout_picker = v.chat_open = False
        elif getattr(v, "edit_on", False):
            v.edit_on = False
        elif getattr(v, "picker", False):
            v.set_picker(False)
        else:
            self.app.exit_full()

    def keyDown_(self, e):
        if e.keyCode() == 53:
            self.handle_esc()
        else:
            objc.super(StageWindow, self).keyDown_(e)


class StageView(NSView):
    def initWithFrame_(self, f):
        self = objc.super(StageView, self).initWithFrame_(f)
        if self is None:
            return None
        self.btns = []
        self.t0 = time.time()
        self.akey, self.at0, self.anim_age, self.dim = "-", 0.0, 9.0, 1.0
        # asked for on every draw: a missing name is slow to look up on an Objective-C object (see FridayApp.init)
        self.hot_until, self.orb_view, self.show = 0.0, None, None
        self.picker = self.layout_picker = self.desk_settings = self.edit_on = self.chat_open = False
        self.zoom = self.edit_slot = None
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, e):
        return True

    def mouseDown_(self, e):
        p = self.convertPoint_fromView_(e.locationInWindow(), None)
        self.hot_until = time.time() + 1.0
        for (x, y, w, h), act in reversed(self.btns):
            if x <= p.x <= x + w and y <= p.y <= y + h:
                a = self.app
                if act == "themes":
                    self.set_picker(not getattr(self, "picker", False))
                elif act == "board":
                    self.board = not getattr(self, "board", True)
                    if self.board:
                        self.board_t0 = time.time()
                        a.board.refresh(force=True)
                elif act == "ovl":
                    pass
                elif act == "unshow":
                    from . import lite_scene
                    lite_scene.stop(self)
                elif act.startswith("scene:") and self.show is not None:
                    self.show.picked = True
                    self.show.last_voice = time.time()
                    self.show.go(int(act[6:]))
                elif act in ("lpick", "lnext", "lprev", "chat", "ledit", "lnew", "edone", "ename") or \
                        act.split(":")[0] in ("lay", "lfav", "lptab", "ledit", "ldel", "slot", "put", "etape"):
                    from . import board_draw
                    board_draw.layout_action(self, act)
                elif act == "dset":
                    self.desk_settings = not getattr(self, "desk_settings", False)
                elif act.startswith("ds:"):
                    from . import board_draw
                    board_draw.settings_action(self, act[3:])
                elif act.startswith("ltab:"):
                    self.left_tab = act[5:]
                elif act.startswith("zoom:"):
                    a.desk_zoom(act[5:])
                elif act == "unzoom":
                    a.desk_zoom(None)
                elif act == "ovl_out":
                    self.set_picker(False)
                elif act.startswith("tab:"):
                    self.picker_tab = act[4:]
                elif act.startswith("otab:"):
                    self.orb_tab = act[5:]
                elif act.startswith("look:"):
                    a.set_look(act[5:])
                elif act.startswith("react:"):
                    from .ui import save_settings
                    a.orb.react = act[6:]
                    a.settings["react"] = act[6:]
                    save_settings(a.settings)
                elif act.split(":")[0] in ("bg", "hud", "col"):
                    self.theme_action(act)
                elif act == "exit":
                    a.exit_full()
                elif act == "live":
                    a.toggle_live()
                elif act == "orb":
                    if a.live_on():
                        a.speaker.stop()
                    else:
                        a.listen()
                elif act == "mute":
                    a.button("mute")
                elif act.startswith("chip:"):
                    a.submit(act[5:])
                return

    # ------------------------------------------------------------------ drawing
    def drawRect_(self, rect):
        try:
            if os.getenv("FRIDAY_PROF"):
                t0 = time.perf_counter()
                self._draw()
                self._prof = getattr(self, "_prof", []) + [time.perf_counter() - t0]
                if len(self._prof) >= 80:
                    print(f"stage draw avg {1000 * sum(self._prof) / len(self._prof):.1f} ms", flush=True)
                    self._prof = []
                return
            self._draw()
        except Exception as e:  # noqa: BLE001
            print("stage draw error:", repr(e), flush=True)

    @objc.python_method
    def _draw(self):
        a = self.app
        b = self.bounds().size
        W, H = b.width, b.height
        t = 0.0 if LT.LITE else time.time() - self.t0
        self._orb_seen = False
        self.btns = []
        # theme: animated background + accent colours (presets + the user's customisation)
        global ACCENT, VIOLET
        self.theme_key, self.T = ST.resolve(a.settings)
        ACCENT, VIOLET = self.T["accent"], self.T["accent2"]
        if LT.LITE:
            if self.show is not None:                        # an answer is on: its picture, not the board
                from . import lite_scene
                if any(getattr(self, k, None) for k in ("picker", "zoom", "chat_open", "desk_settings", "layout_picker", "edit_on", "edit_slot")):
                    lite_scene.stop(self)
                elif lite_scene.draw(self, W, H):
                    self.board = True
                    self._sync_views()
                    return
            if self._lite_board(W, H):
                return
            LT.background(ST, 0, 0, W, H, self.T)
        else:
            ST.draw_background(0, 0, W, H, t, self.T)

        self._top(W, t)
        last = next((it["reply"] for it in reversed(a.content.items) if it["role"] == "friday" and it.get("reply")),
                    None)
        centre, details = plan_panels(last)
        key = id(last) if last is not None else None
        if key != getattr(self, "akey", None):
            self._seen_first = True
            self.akey, self.at0 = key, time.time()
        self.anim_age = time.time() - self.at0
        self.board = True                            # full screen is always the Trade Room; answers go to the small chat card
        self._sync_views()
        if getattr(self, "board", True):
            from . import board_draw
            try:                                     # a bad data row must never take the desk (or the app) down
                board_draw.draw(self, W, H, t)
            except Exception as e:  # noqa: BLE001
                if getattr(self, "_draw_err", "") != repr(e):
                    self._draw_err = repr(e)
                    import traceback
                    print("board draw:", traceback.format_exc(limit=4), flush=True)
            self._bottom(W, H)
            if getattr(self, "picker", False):
                self._theme_picker(W, H, t)
            ov = getattr(self, "orb_view", None)
            if ov is not None:                           # the live orb sits above the board: step aside for open menus
                hide = not self._orb_seen or any(getattr(self, k, None) for k in (
                    "picker", "zoom", "chat_open", "desk_settings", "layout_picker", "edit_on", "edit_slot"))
                if bool(ov.isHidden()) != hide:
                    ov.setHidden_(hide)
            return
        thinking = a.orb.state == "thinking"
        self.dim = 0.3 if thinking else 1.0          # old answer steps back while she works on the next one
        vis = centre is not None
        # orb glides between "big" (no data) and "compact" (graphic below it)
        tgt = 1.0 if vis else 0.0
        self.vis_t = getattr(self, "vis_t", tgt)
        self.vis_t += (tgt - self.vis_t) * 0.12
        k = self.vis_t
        cx, cy = W / 2, H * (0.43 - 0.10 * k)
        R = min(W, H) * (0.15 - 0.045 * k)
        self._hud(cx, cy, R, t)
        self._sweep(cx, cy, R)
        a.orb.draw(cx, cy, R, 1.0)
        self.btns.append(((cx - R, cy - R, 2 * R, 2 * R), "orb"))
        self._caption(W, cy + R * 1.55)
        top_c = cy + R * 1.55 + 44
        if thinking:
            self._shimmer(W * 0.3, top_c, W * 0.4, t)
        with fx(self.dim):
            if vis:
                p = self.P(0.0, 0.35)
                with fx(p, 0, (1 - p) * 18):
                    self._centre(centre, W * 0.3, top_c, W * 0.4, H - 120 - top_c)
            else:
                self._now_saying(W, top_c, last)
        self._left(W, H)
        self._right(W, H, t, details)
        self._bottom(W, H)
        if getattr(self, "picker", False):
            self._theme_picker(W, H, t)
        sc = a.stage_content
        if sc is not None and getattr(sc, "revealing", False):
            sc.setNeedsDisplay_(True)

    # ---- ULTRON Lite: the board is painted into a picture and only repainted when something on it changed
    @objc.python_method
    def _lite_board(self, W, H) -> bool:
        a, B = self.app, self.app.board
        if any(getattr(self, k, None) for k in ("picker", "zoom", "chat_open", "desk_settings", "layout_picker", "edit_on", "edit_slot")):
            self._bsig = None
            return False
        from . import board_draw, desk_layouts as LAY
        B.refresh()
        self._sync_views()
        lay = LAY.current(a.settings)
        now = time.time()
        last = a.content.items[-1] if a.content.items else None
        flash = [f for f in B.flashes if now - f[0] < 12]
        sig = (W, H, id(B.d), id(B.m), id(B.x), (B.d or {}).get("t"), B.stale, repr(lay), self.theme_key, self.T["accent_name"],
               self.T["hud"], len(a.content.items), id(last), a.orb.state == "thinking", a.live_on(), a.speaker.muted,
               getattr(self, "left_tab", ""), session.state(), now // 1 if flash or not B.d else now // LT.PAGE_S if LAY.tapes_of(lay) else now // 30)
        if sig != getattr(self, "_bsig", None):
            def paint(w, h):
                LT.background(ST, 0, 0, w, h, self.T)
                board_draw.draw(self, w, h, 0.0)
                self._bottom(w, h)
            self.board = True
            self._bimg = LT.picture(W, H, paint)
            self._bsig, self._bbtns, self._bseen = sig, list(self.btns), self._orb_seen
        self.btns, self._orb_seen = list(self._bbtns), self._bseen
        LT.blit(self._bimg, 0, 0, W, H)
        self._top(W, 0.0)
        ov = self.orb_view
        if ov is not None and bool(ov.isHidden()) == bool(self._orb_seen):
            ov.setHidden_(not self._orb_seen)
        return True

    # ---------------------------------------------------------------- animation helpers
    @objc.python_method
    def P(self, delay, dur):
        """Eased 0..1 progress of an element that starts `delay` s after the answer arrived."""
        return ease((getattr(self, "anim_age", 9) - delay) / dur)

    @objc.python_method
    def _sweep(self, cx, cy, R):
        """A scan ring that rushes outward from her when a new answer lands."""
        age = getattr(self, "anim_age", 9)
        if age > 0.9 or self.akey is None:
            return
        q = age / 0.9
        r = R * (1.1 + 1.3 * ease(q))
        p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
        p.setLineWidth_(2.5 * (1 - q) + 0.5)
        C(ACCENT, 0.55 * (1 - q)).set()
        p.stroke()

    @objc.python_method
    def _shimmer(self, x, y, w, t):
        """While she thinks: a soft light bar sweeping across where the data will appear."""
        u = (t * 0.7) % 1.0
        for i in range(3):
            yy = y + 30 + i * 46
            C(WHITE, 0.035).set()
            rrect(x + i * 40, yy, w - i * 80, 26, 13).fill()
            g = NSGradient.alloc().initWithColors_([C(ACCENT, 0.0), C(ACCENT, 0.22), C(ACCENT, 0.0)])
            bw = w * 0.3
            bx = x - bw + (w + bw) * ((u + i * 0.15) % 1.0)
            NSGraphicsContext.saveGraphicsState()
            rrect(x + i * 40, yy, w - i * 80, 26, 13).addClip()
            g.drawInRect_angle_(NSMakeRect(bx, yy, bw, 26), 0)
            NSGraphicsContext.restoreGraphicsState()

    @objc.python_method
    def _caption(self, W, y, pad=None):
        """Under the orb: live subtitles of what she is saying, else her state."""
        a = self.app
        sp = a.speaker
        if a.orb.state == "speaking":
            # word-by-word: only the word she is saying right now, popping in as she says it
            cw = sp.current_word() if hasattr(sp, "current_word") else None
            if cw:                                       # only while that word is actually coming out of the speakers
                w, age = cw[3], cw[4]
                p = ease(age / 0.12)
                wa = attr(w, 34, WHITE, 0.55 + 0.45 * p, 0.45, align=1)
                pd = 0.2 if pad is None else pad
                draw_in(wa, W * pd, y - 10 + (1 - p) * 6, W * (1 - 2 * pd), 46)
                C(ACCENT, 0.5 * p).set()
                uw = min(W * 0.3, tw(attr(w, 34, WHITE, 1, 0.45)))
                rrect(W / 2 - uw / 2 * p, y + 40, uw * p, 2, 1).fill()
                return
            return                                       # speaking but no audio yet / a pause: show nothing
        cap = a.caption() or ""
        ca = attr(cap, 15 if LT.LITE else 17, ACCENT if a.orb.state != "idle" else DIM, 1.0, 0.35, align=1, trunc=True)
        pd = 0.3 if pad is None else pad
        draw_in(ca, W * pd, y, W * (1 - 2 * pd), 26)

    @objc.python_method
    def _top(self, W, t):
        a = self.app
        attr(" ".join(__import__("friday.persona", fromlist=["ai"]).ai()), 20, WHITE, 1.0, 0.7, kern=4).drawAtPoint_((44, 34))
        attr("LITE  ·  2D" if LT.LITE else "MARKET INTELLIGENCE", 10, DIM, 1.0, 0.5, kern=2.4).drawAtPoint_((46, 62))
        now = session.now()
        ck = attr(now.strftime("%H:%M" if LT.LITE else "%H:%M:%S"), 26, WHITE, 0.92, 0.25, mono=True)
        ck.drawAtPoint_((W / 2 - tw(ck) / 2, 28))
        dt = attr(now.strftime("%A, %d %B %Y").upper(), 10, DIM, 1.0, 0.45, kern=1.6)
        dt.drawAtPoint_((W / 2 - tw(dt) / 2, 64))
        # right: market status, live, mute, exit
        bx = W - 44
        r = (bx - 34, 30, 34, 34)
        self._btn(r, "exit")
        bx -= 46
        r = (bx - 34, 30, 34, 34)
        self._btn(r, "mute")
        bx -= 46
        r = (bx - 34, 30, 34, 34)
        self._btn(r, "themes")
        bx -= 46
        r = (bx - 34, 30, 34, 34)
        self._btn(r, "lpick")
        bx -= 46
        if getattr(self, "board", True):
            r = (bx - 34, 30, 34, 34)
            self._btn(r, "dset")
            bx -= 46
        live = a.live_on()
        la = attr("LIVE" if live else "GO LIVE", 11, UP if live else WHITE, 1.0, 0.6, kern=1.6)
        lw = tw(la) + 40
        lr = (bx - lw, 32, lw, 30)
        C(UP if live else WHITE, 0.16 if live else 0.07).set()
        rrect(*lr, 15).fill()
        pa = (0.55 + 0.45 * math.sin(t * 3.2)) if live else 0.5
        C(UP if live else DIM, pa).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(lr[0] + 14, lr[1] + 12, 7, 7)).fill()
        la.drawAtPoint_((lr[0] + 28, lr[1] + 7))
        self.btns.append((lr, "live"))
        bx -= lw + 18
        ms = session.state()
        lab = {"open": "NSE OPEN", "preopen": "PRE-OPEN"}.get(ms, "NSE CLOSED")
        dot = UP if ms == "open" else (1.0, 0.75, 0.2) if ms == "preopen" else FAINT
        ma = attr(lab, 11, DIM, 1.0, 0.55, kern=1.4)
        ma.drawAtPoint_((bx - tw(ma), 40))
        C(dot, 1.0).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(bx - tw(ma) - 13, 44, 7, 7)).fill()

    @objc.python_method
    def _btn(self, r, act):
        x, y, w, h = r
        cx, cy = x + w / 2, y + h / 2
        C(WHITE, 0.045 if LT.LITE else 0.07).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(*r)).fill()
        C(WHITE, 0.8).set()
        p = NSBezierPath.bezierPath()
        p.setLineWidth_(1.6)
        p.setLineCapStyle_(1)
        if act in ("exit", "exit_picker"):
            p.moveToPoint_((cx - 5, cy - 5)); p.lineToPoint_((cx + 5, cy + 5))
            p.moveToPoint_((cx + 5, cy - 5)); p.lineToPoint_((cx - 5, cy + 5))
        elif act in ("board", "lpick"):
            # desk layouts: a 2x2 grid (lit while the layout picker is open)
            on = getattr(self, "layout_picker", False)
            for k in range(4):
                gx, gy = cx - 7 + (k % 2) * 8, cy - 7 + (k // 2) * 8
                C(ACCENT if on else WHITE, 0.95 if on else 0.75).set()
                rrect(gx, gy, 6, 6, 1.5).fill()
            self.btns.append((r, act))
            return
        elif act == "dset":
            # desk settings: a gear
            on = getattr(self, "desk_settings", False)
            C(ACCENT if on else WHITE, 0.9).set()
            for k in range(8):
                ang = k * math.pi / 4
                p.moveToPoint_((cx + math.cos(ang) * 4.5, cy + math.sin(ang) * 4.5))
                p.lineToPoint_((cx + math.cos(ang) * 8, cy + math.sin(ang) * 8))
            p.appendBezierPathWithOvalInRect_(NSMakeRect(cx - 4.5, cy - 4.5, 9, 9))
            p.stroke()
            self.btns.append((r, act))
            return
        elif act == "themes":
            # a palette: four colour dots in a ring
            for k, col in enumerate((ACCENT, VIOLET, UP, (1.0, 0.75, 0.25))):
                ang = -math.pi / 2 + k * math.pi / 2
                C(col, 0.95).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx + math.cos(ang) * 5.5 - 2.6, cy + math.sin(ang) * 5.5 - 2.6, 5.2, 5.2)).fill()
            self.btns.append((r, act))
            return
        else:
            sp = NSBezierPath.bezierPath()
            sp.moveToPoint_((cx - 7, cy - 3)); sp.lineToPoint_((cx - 3.5, cy - 3)); sp.lineToPoint_((cx + 1, cy - 7))
            sp.lineToPoint_((cx + 1, cy + 7)); sp.lineToPoint_((cx - 3.5, cy + 3)); sp.lineToPoint_((cx - 7, cy + 3))
            sp.closePath()
            sp.fill()
            if self.app.speaker.muted:
                p.moveToPoint_((cx + 4, cy - 3.5)); p.lineToPoint_((cx + 9, cy + 3.5))
                p.moveToPoint_((cx + 9, cy - 3.5)); p.lineToPoint_((cx + 4, cy + 3.5))
            else:
                p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx + 1, cy), 5.5, -45, 45, False)
        p.stroke()
        self.btns.append((r, act))

    @objc.python_method
    def _hud(self, cx, cy, R, t):
        """The theme's HUD around her, plus a voice ring that swells with the sound."""
        a = self.app
        lv = a.orb.level
        act = a.orb.state != "idle"
        ke, kl = __import__("friday.react", fromlist=["keep"]).keep(a.orb.react)
        ST.draw_hud(cx, cy, R, t, self.T, act and ke > 0.5, lv * max(kl, 0.4))
        if lv > 0.02:
            p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * 1.3, cy - R * 1.3, R * 2.6, R * 2.6))
            p.setLineWidth_(1 + 3 * lv)
            C(ACCENT, 0.15 + 0.4 * lv).set()
            p.stroke()
        return
        for k, (rr, sp, seg, al) in enumerate(((1.45, 0.10, 3, 0.20), (1.62, -0.06, 5, 0.12), (1.85, 0.035, 1, 0.08))):
            r = R * rr * (1 + 0.03 * lv)
            col = ACCENT if k != 1 else VIOLET
            for i in range(seg):
                st = math.degrees(t * sp * (2.2 if act else 1.0)) + i * 360 / seg
                ln = (360 / seg) * (0.62 if seg > 1 else 0.86)
                p = NSBezierPath.bezierPath()
                p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx, cy), r, st, st + ln, False)
                p.setLineWidth_(1.2 if k == 0 else 0.8)
                C(col, al * (1.6 if act else 1.0)).set()
                p.stroke()
        # tick marks on the outer ring
        r1, r2 = R * 2.0, R * 2.06
        tk = NSBezierPath.bezierPath()
        rot = t * 0.02
        for i in range(120):
            ang = rot + i * math.pi / 60
            ln = r2 + (R * 0.05 if i % 10 == 0 else 0)
            tk.moveToPoint_((cx + math.cos(ang) * r1, cy + math.sin(ang) * r1))
            tk.lineToPoint_((cx + math.cos(ang) * ln, cy + math.sin(ang) * ln))
        tk.setLineWidth_(0.6)
        C(WHITE, 0.10).set()
        tk.stroke()
        # voice ring
        if lv > 0.02:
            p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * 1.3, cy - R * 1.3, R * 2.6, R * 2.6))
            p.setLineWidth_(1 + 3 * lv)
            C(ACCENT, 0.15 + 0.4 * lv).set()
            p.stroke()

    @objc.python_method
    def _now_saying(self, W, y, last):
        """No data in the answer: just the one-line takeaway (the full words are on the left)."""
        if not last:
            self._welcome(W, y)
            return
        first = last.text.split("\n")[0]
        if len(first) > 150:
            cut = first[:150].rsplit(" ", 1)[0]
            first = cut + "…"
        p = self.P(0.1, 0.6)
        with fx(p, 0, (1 - p) * 14):
            attr("KEY POINT", 10, ACCENT, 0.9, 0.6, kern=2.2).drawAtPoint_((W / 2 - 34, y))
            at = attr(first, 21, WHITE, 0.92, 0.2, align=1, wrap=True)
            draw_in(at, W * 0.3, y + 24, W * 0.4, min(th(at, W * 0.4), 140))

    @objc.python_method
    def _welcome(self, W, y):
        """Nothing asked yet: a warm hello, what she can do, and tappable starters."""
        a = self.app
        h = session.now().hour
        p = ease((time.time() - self.t0 - 0.3) / 0.8)
        with fx(p, 0, (1 - p) * 16):
            from . import persona
            g = persona.name_it("Good morning, boss" if h < 12 else "Good afternoon, boss" if h < 17 else "Good evening, boss")
            ga = attr(g, 30, WHITE, 0.95, 0.35, align=1)
            draw_in(ga, W * 0.25, y - 6, W * 0.5, 40)
            sub = persona.name_it(a.state_note) if a.state_note else None
            sub = sub or "Welcome back. Ask me anything: markets, a stock, your chart, or today's report."
            draw_in(attr(sub, 15, DIM, 0.95, 0.1, align=1, wrap=True), W * 0.27, y + 42, W * 0.46, 44)
        chips = list(a.chips or [])[:4]
        if not chips:
            return
        cas = [attr(c, 13, WHITE, 0.92, 0.25) for c in chips]
        ws = [tw(c) + 28 for c in cas]
        x = W / 2 - (sum(ws) + 10 * (len(ws) - 1)) / 2
        for i, (ca, w_) in enumerate(zip(cas, ws)):
            q = ease((time.time() - self.t0 - 0.7 - i * 0.12) / 0.5)
            with fx(q, 0, (1 - q) * 12):
                r_ = (x, y + 104, w_, 32)
                C(ACCENT, 0.13).set()
                rrect(*r_, 16).fill()
                C(ACCENT, 0.35).set()
                b_ = rrect(r_[0] + 0.5, r_[1] + 0.5, w_ - 1, 31, 15.5)
                b_.setLineWidth_(1)
                b_.stroke()
                ca.drawAtPoint_((x + 14, y + 111))
            self.btns.append((r_, "chip:" + chips[i]))
            x += w_ + 10

    # ---------------------------------------------------------------- centre graphics
    @objc.python_method
    def _centre(self, centre, x, y, w, h):
        kind, c = centre
        title = {"chart": c.get("name", ""), "levels": c.get("name", ""), "bars": c.get("title") or "Moves",
                 "vbars": c.get("title") or "", "facts": c.get("title") or "", "verdict": c.get("title") or "",
                 "headline": "Top story"}.get(kind, "")
        tag = {"chart": "PRICE ACTION", "levels": "KEY LEVELS", "bars": "% CHANGE", "vbars": "TREND",
               "facts": "AT A GLANCE", "verdict": "VERDICT", "headline": "HEADLINE"}[kind]
        attr(tag, 10, ACCENT, 0.9, 0.6, kern=2.2).drawAtPoint_((x, y))
        if title:
            ta = attr(title.upper(), 10, DIM, 1.0, 0.55, kern=1.4, trunc=True)
            draw_in(ta, x + w * 0.35, y, w * 0.65, 14, )
        y += 24
        h -= 24
        if h < 60:
            return
        getattr(self, "_c_" + kind)(c, x, y, w, h)

    @objc.python_method
    def _c_chart(self, c, x, y, w, h):
        sp = [v for v in c.get("spark") or [] if v is not None]
        ohlc = [b for b in (c.get("ohlc") or []) if b and all(v is not None for v in b)]
        chg = c.get("chg")
        col = chg_col(chg if chg is not None else sp[-1] - sp[0])
        has_map = bool(c.get("support") or c.get("resistance")) and c.get("price")
        ch = h - (70 if has_map else 26)
        C(WHITE, 0.035).set()
        rrect(x, y, w, ch, 16).fill()
        if ohlc:
            lo, hi = min(b[2] for b in ohlc), max(b[1] for b in ohlc)
        else:
            lo, hi = min(sp), max(sp)
        u = c.get("unit", "")
        gx, gw = x + 92, w - 106
        top, gh = y + 16, ch - 40
        lp = self.P(0.1, 0.4)
        with fx(lp):
            for f in (0.0, 0.5, 1.0):                # guide lines, price labels in the left margin
                gy = top + gh * f
                C(WHITE, 0.05).set()
                rrect(gx, gy, gw, 0.6, 0).fill()
                attr(px(hi - (hi - lo) * f, u), 9.5, FAINT, 1.0, 0.3, mono=True).drawAtPoint_((x + 14, gy - 7))
            tl = c.get("tlab") or []
            if ohlc and len(tl) == 3:                # date axis under the candles
                for k, lab in enumerate(tl):
                    la = attr(lab, 9.5, FAINT, 1.0, 0.3, mono=True)
                    lx = gx + gw * k / 2 - (0 if k == 0 else tw(la) if k == 2 else tw(la) / 2)
                    la.drawAtPoint_((lx, top + gh + 6))
        rv = self.P(0.15, 1.0)                       # the chart draws itself left -> right
        if ohlc:
            n = len(ohlc)
            step = gw / n
            bw = max(2.0, step * 0.62)
            shown = int(n * rv + 0.999)

            def Y(v):
                return top + (hi - v) / ((hi - lo) or 1) * gh
            for i, (o, hh, ll, cc) in enumerate(ohlc[:shown]):
                up = cc >= o
                cl = UP if up else DOWN
                xm = gx + step * (i + 0.5)
                C(cl, 0.85).set()
                rrect(xm - 0.6, Y(hh), 1.2, max(1, Y(ll) - Y(hh)), 0).fill()
                y1, y2 = Y(max(o, cc)), Y(min(o, cc))
                C(cl, 0.95 if not up else 0.85).set()
                rrect(xm - bw / 2, y1, bw, max(1.2, y2 - y1), 1).fill()
            if shown >= n:                           # pulse on the last close
                lx, ly = gx + step * (n - 0.5), Y(ohlc[-1][3])
                pr = 4 + 3 * (0.5 + 0.5 * math.sin(time.time() * 4))
                C(col, 0.25).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(lx - pr, ly - pr, 2 * pr, 2 * pr)).fill()
        else:
            NSGraphicsContext.saveGraphicsState()
            NSBezierPath.bezierPathWithRect_(NSMakeRect(gx - 8, y, (gw + 16) * rv, ch)).addClip()
            sparkline(sp, gx, top, gw, gh, col)
            NSGraphicsContext.restoreGraphicsState()
        with fx(self.P(0.9, 0.4)):
            attr(f"H {px(hi, u)}", 10, DIM, 1.0, 0.4, mono=True).drawAtPoint_((x + w - 110, y + 6))
            attr(f"L {px(lo, u)}", 10, DIM, 1.0, 0.4, mono=True).drawAtPoint_((x + w - 110, y + ch - 20))
        if has_map:
            mp = self.P(0.8, 0.6)                    # levels ruler opens from the price outwards
            NSGraphicsContext.saveGraphicsState()
            mx = x + w / 2
            NSBezierPath.bezierPathWithRect_(NSMakeRect(mx - w / 2 * mp - 4, y + ch, w * mp + 8, 70)).addClip()
            with fx(mp):
                level_map(x + 20, y + ch + 26, w - 40, c["price"], c.get("support") or [], c.get("resistance") or [], u)
            NSGraphicsContext.restoreGraphicsState()

    @objc.python_method
    def _c_levels(self, c, x, y, w, h):
        u = c.get("unit", "")
        p = c.get("price")
        pa = attr(roll(px(p, u), self.P(0, 0.7)) if p else "–", 44, WHITE, 0.95, 0.3, mono=True)
        pa.drawAtPoint_((x + w / 2 - tw(pa) / 2, y + 6))
        if c.get("chg") is not None:
            pl = attr(pct(c["chg"]), 15, chg_col(c["chg"]), 1.0, 0.5, mono=True)
            pl.drawAtPoint_((x + w / 2 - tw(pl) / 2, y + 64))
        if (c.get("support") or c.get("resistance")) and p and h > 130:
            with fx(self.P(0.5, 0.5)):
                level_map(x + 20, y + 110, w - 40, p, c.get("support") or [], c.get("resistance") or [], u)

    @objc.python_method
    def _c_bars(self, c, x, y, w, h):
        """Diverging bars: every row's % move, best on top, zero line in the middle."""
        rows = sorted([r for r in c["rows"] if len(r) > 2 and r[2] is not None], key=lambda r: -r[2])
        gap = 6 if len(rows) <= 10 else 4
        fit = max(1, int((h - 6) // (10 + gap)))
        if len(rows) > fit:                      # keep both ends (strongest AND weakest), never silently drop the worst
            rows = rows[:(fit + 1) // 2] + rows[-(fit // 2):]
        n = len(rows)
        bh = max(10, min(30, (h - 6) / max(1, n) - gap))
        mx = max(abs(r[2]) for r in rows) or 1
        lab_w = w * 0.26
        zx = x + lab_w + (w - lab_w) / 2
        half = (w - lab_w) / 2 - 56
        C(WHITE, 0.14).set()
        rrect(zx - 0.5, y, 1, len(rows) * (bh + gap), 0).fill()
        for i, r in enumerate(rows):
            name, val, ch = r[0], r[1], r[2]
            yy = y + i * (bh + gap)
            col = UP if ch > 0 else DOWN if ch < 0 else DIM
            pi = self.P(0.1 + i * 0.05, 0.55)
            if pi <= 0:
                continue
            bw = max(2, abs(ch) / mx * half * pi)
            bx = zx if ch >= 0 else zx - bw
            g = NSGradient.alloc().initWithColors_([C(col, 0.35 if ch >= 0 else 0.9), C(col, 0.9 if ch >= 0 else 0.35)])
            g.drawInBezierPath_angle_(rrect(bx, yy, bw, bh, min(6, bh / 2)), 0)
            draw_in(attr(name, 12, WHITE, 0.9 * pi, 0.2, trunc=True), x + (1 - pi) * -14, yy + bh / 2 - 8, lab_w - 10, 16)
            ca = attr(pct(ch * pi), 11.5, col, pi, 0.5, mono=True)
            if ch >= 0:
                ca.drawAtPoint_((bx + bw + 8, yy + bh / 2 - 7.5))
            else:
                ca.drawAtPoint_((bx - tw(ca) - 8, yy + bh / 2 - 7.5))

    @objc.python_method
    def _c_vbars(self, c, x, y, w, h):
        """Columns for a numbers table (e.g. quarterly sales): the shape of the trend at a glance."""
        rows = [r for r in c["rows"] if len(r) > 1 and _num(r[1]) is not None][:10]
        vals = [_num(r[1]) for r in rows]
        mx = max(abs(v) for v in vals) or 1
        n = len(rows)
        gap = 14
        cw = (w - gap * (n - 1)) / n
        base = y + h - 30
        for i, (r, v) in enumerate(zip(rows, vals)):
            pi = self.P(0.1 + i * 0.06, 0.6)
            bh = max(3, abs(v) / mx * (h - 70) * pi)
            bx = x + i * (cw + gap)
            col = UP if v >= 0 else DOWN
            g = NSGradient.alloc().initWithColors_([C(ACCENT, 0.9), C(col, 0.35)])
            g.drawInBezierPath_angle_(rrect(bx, base - bh, cw, bh, 6), 90)
            va = attr(roll(str(r[1]), pi), 10.5, WHITE, 0.9 * pi, 0.4, mono=True)
            draw_in(va, bx - 8, base - bh - 18, cw + 16, 14)
            la = attr(str(r[0]), 10.5, DIM, 1.0, 0.3, align=1, trunc=True)
            draw_in(la, bx - 6, base + 8, cw + 12, 14)

    @objc.python_method
    def _c_facts(self, c, x, y, w, h):
        tiles = c.get("tiles", [])[:9]
        cols = 3
        cw = (w - 2 * 12) / cols
        rh = min(78, (h - 12) / max(1, (len(tiles) + 2) // 3) - 12)
        for i, tile in enumerate(tiles):
            tx = x + (i % cols) * (cw + 12)
            ty = y + (i // cols) * (rh + 12)
            pi = self.P(0.08 + i * 0.06, 0.45)
            with fx(pi, 0, (1 - pi) * 16):
                C(WHITE, 0.045).set()
                rrect(tx, ty, cw, rh, 14).fill()
                col = tile[2] if len(tile) > 2 and tile[2] else WHITE
                attr(tile[0].upper(), 9.5, DIM, 1.0, 0.5, kern=1.0).drawAtPoint_((tx + 14, ty + 12))
                fs = 22 if len(str(tile[1])) <= 10 else 17 if len(str(tile[1])) <= 14 else 14
                draw_in(attr(roll(str(tile[1]), pi), fs, col, 0.95, 0.35, mono=True, trunc=True),
                        tx + 14, ty + rh - 36, cw - 24, 28)

    @objc.python_method
    def _c_verdict(self, c, x, y, w, h):
        rows = c.get("rows", [])
        cnt = {"good": 0, "ok": 0, "weak": 0}
        for _, v, _ in rows:
            cnt["good" if v == "good" else "weak" if v == "weak" else "ok"] += 1
        tot = max(1, len(rows))
        R = min(h, w) * 0.36
        cx, cy = x + w / 2, y + R + 10
        st = 90.0
        pr = self.P(0.1, 1.0)
        C(WHITE, 0.06).set()
        bg = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R, cy - R, 2 * R, 2 * R))
        bg.setLineWidth_(14)
        bg.stroke()
        for k, col in (("good", UP), ("ok", (1.0, 0.75, 0.25)), ("weak", DOWN)):
            sweep = 360.0 * cnt[k] / tot * pr
            if sweep <= 0:
                continue
            p = NSBezierPath.bezierPath()
            p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx, cy), R, st, st + sweep - 2, False)
            p.setLineWidth_(14)
            p.setLineCapStyle_(1)
            C(col, 0.9).set()
            p.stroke()
            st += sweep
        big = attr(f"{round(cnt['good'] * pr)}/{len(rows)}", 34, WHITE, 0.95, 0.35, mono=True)
        big.drawAtPoint_((cx - tw(big) / 2, cy - 26))
        sm = attr("checks passed", 11, DIM, 1.0, 0.4)
        sm.drawAtPoint_((cx - tw(sm) / 2, cy + 14))

    @objc.python_method
    def _c_headline(self, c, x, y, w, h):
        age, src, title, link = c["items"][0]
        meta = attr(f"{src}  ·  {age}", 12, ACCENT, 0.9, 0.5, align=1)
        draw_in(meta, x, y + 4, w, 18)
        full = attr(title, 26, WHITE, 0.95, 0.3, align=1, wrap=True)
        n = int(len(title) * self.P(0.2, 1.2))
        ta = attr(title[:n] + ("▍" if n < len(title) else ""), 26, WHITE, 0.95, 0.3, align=1, wrap=True)
        draw_in(ta, x, y + 30, w, min(th(full, w), h - 40))

    @objc.python_method
    def _left(self, W, H):
        x = 44
        attr("CONVERSATION", 10, DIM, 1.0, 0.6, kern=2.2).drawAtPoint_((x, 118))
        C(WHITE, 0.08).set()
        rrect(x, 136, W * 0.27 - 44, 1, 0.5).fill()

    @objc.python_method
    def _right(self, W, H, t, details=()):
        a = self.app
        x0 = W * 0.73
        w = W - 44 - x0
        attr("MARKETS", 10, DIM, 1.0, 0.6, kern=2.2).drawAtPoint_((x0, 118))
        C(WHITE, 0.08).set()
        rrect(x0, 136, w, 1, 0.5).fill()
        y = 150
        tiles = list(a.ticker or [])[:6]
        if not tiles:
            attr("Loading live prices…", 13, DIM).drawAtPoint_((x0, y))
            y += 30
        cols = 2
        tw_ = (w - 12) / cols
        for i, (n, v, chg) in enumerate(tiles):
            tx = x0 + (i % cols) * (tw_ + 12)
            ty = y + (i // cols) * 74
            C(WHITE, 0.045).set()
            rrect(tx, ty, tw_, 64, 12).fill()
            col = UP if (chg or 0) > 0 else DOWN if (chg or 0) < 0 else DIM
            C(col, 0.9).set()
            rrect(tx, ty + 14, 2.5, 36, 1.2).fill()
            attr(n, 10.5, DIM, 1.0, 0.6, kern=1.2).drawAtPoint_((tx + 14, ty + 10))
            attr(str(v), 17, WHITE, 0.95, 0.4, mono=True).drawAtPoint_((tx + 14, ty + 28))
            if chg is not None:
                ct = attr(f"{chg:+.2f}%", 11.5, col, 1.0, 0.5, mono=True)
                ct.drawAtPoint_((tx + tw_ - tw(ct) - 12, ty + 10))
        y += ((len(tiles) + cols - 1) // cols) * 74 + 18
        # details that complement the centre: never the same thing twice
        if not details:
            return
        attr("DETAILS", 10, DIM, 1.0, 0.6, kern=2.2).drawAtPoint_((x0, y))
        C(WHITE, 0.08).set()
        rrect(x0, y + 18, w, 1, 0.5).fill()
        y += 30
        with fx(self.dim):
            for idx, (kind, d) in enumerate(details):
                if y > H - 170:
                    break
                pi = self.P(0.3 + idx * 0.12, 0.5)          # each block slides in from the right, one after another
                with fx(pi, (1 - pi) * 40, 0):
                    y = self._detail(kind, d, x0, y, w, H, pi)

    @objc.python_method
    def _detail(self, kind, d, x0, y, w, H, pi):
        a = self.app
        if kind == "card":
            room = H - 110 - y
            sc = a.stage_content
            if sc._card(d, x0, y, w, False) - y > room:
                if d.get("type") in ("table", "checks"):   # trim rows to what fits instead of running off screen
                    rows = int((room - 14 - (22 if d.get("title") else 0) - 6) // 26)
                    if rows < 2:
                        return H
                    d = dict(d, rows=list(d.get("rows", []))[:rows])
                elif d.get("type") == "news":
                    while d.get("items") and sc._card(d, x0, y, w, False) - y > room:
                        d = dict(d, items=d["items"][:-1])
                    if not d.get("items"):
                        return H
                else:
                    return H
            return sc._card(d, x0, y, w, True) + 12
        if kind == "breadth":
            up, dn, fl = d
            tot = max(1, up + dn + fl)
            C(WHITE, 0.045).set()
            rrect(x0, y, w, 58, 12).fill()
            attr("BREADTH", 9.5, DIM, 1.0, 0.5, kern=1.0).drawAtPoint_((x0 + 14, y + 10))
            bx, bw = x0 + 14, w - 28
            C(DOWN, 0.85).set()
            rrect(bx, y + 32, bw * pi, 8, 4).fill()
            C(UP, 0.9).set()
            rrect(bx, y + 32, max(4, bw * up / tot * pi), 8, 4).fill()
            lab = attr(f"{round(up * pi)} up  ·  {round(dn * pi)} down", 11, WHITE, 0.85, 0.4, mono=True)
            lab.drawAtPoint_((x0 + w - 14 - tw(lab), y + 9))
            return y + 70
        if kind == "stats":
            for j, (lab, val, col) in enumerate(d):
                if y > H - 170:
                    break
                C(WHITE, 0.035).set()
                rrect(x0, y, w, 34, 10).fill()
                attr(lab, 11, DIM, 1.0, 0.35).drawAtPoint_((x0 + 14, y + 9))
                va = attr(roll(val, self.P(0.35 + j * 0.05, 0.7)), 12.5, col, 0.95, 0.45, mono=True, trunc=True)
                vw = min(tw(attr(val, 12.5, col, 0.95, 0.45, mono=True)), w * 0.62)
                draw_in(va, x0 + w - 14 - vw, y + 9, vw + 2, 16)
                y += 40
            return y + 6
        if kind == "headlines":
            hs = [attr(t, 12.5, WHITE, 0.9, 0.0, wrap=True) for t in d]
            hh = [min(th(h_, w - 28), 34) for h_ in hs]
            while hs and y + 34 + sum(x_ + 10 for x_ in hh) > H - 110:
                hs, hh = hs[:-1], hh[:-1]
            if not hs:
                return H
            box = 34 + sum(x_ + 10 for x_ in hh)
            C(WHITE, 0.045).set()
            rrect(x0, y, w, box, 12).fill()
            attr("HEADLINES", 9.5, DIM, 1.0, 0.5, kern=1.0).drawAtPoint_((x0 + 14, y + 11))
            yy = y + 32
            for h_, x_ in zip(hs, hh):
                if yy > H - 150:
                    break
                C(ACCENT, 0.8).set()
                rrect(x0 + 14, yy + 3, 2, x_ - 4, 1).fill()
                draw_in(h_, x0 + 24, yy, w - 38, x_)
                yy += x_ + 10
            return y + box + 12
        if kind == "chips":
            attr("ASK NEXT", 9.5, DIM, 1.0, 0.5, kern=1.4).drawAtPoint_((x0, y + 2))
            y += 22
            cx = x0
            for ch in d:
                ca = attr(ch, 12, WHITE, 0.9, 0.2)
                cw = tw(ca) + 22
                if cx + cw > x0 + w:
                    cx = x0
                    y += 34
                r_ = (cx, y, cw, 26)
                C(ACCENT, 0.12).set()
                rrect(*r_, 13).fill()
                ca.drawAtPoint_((cx + 11, y + 5))
                self.btns.append((r_, "chip:" + ch))
                cx += cw + 8
            return y + 36
        return y

    # ---------------------------------------------------------------- themes picker
    @objc.python_method
    def set_picker(self, on):
        self.picker = on
        self.picker_t0 = time.time()
        a = self.app
        self._sync_views()
        if not on and getattr(a, "stage_win", None) is not None and getattr(a, "stage_tf", None) is not None:
            a.stage_win.makeFirstResponder_(a.stage_tf)

    @objc.python_method
    def _sync_views(self):
        """Conversation text hides on the board and under the picker; the input box hides only under the picker."""
        a = self.app
        pk, bd = getattr(self, "picker", False), getattr(self, "board", True)
        want = (pk or bd, pk)
        if want == getattr(self, "_views_state", None):
            return
        self._views_state = want
        sc, tf = getattr(a, "stage_scroll", None), getattr(a, "stage_tf", None)
        if sc is not None:
            sc.setHidden_(want[0])
        if tf is not None:
            tf.setHidden_(want[1])

    @objc.python_method
    def theme_action(self, act):
        from .ui import save_settings
        st = self.app.settings
        kind, _, val = act.partition(":")
        st[{"bg": "lite_bg" if LT.LITE else "stage_bg", "hud": "lite_ring" if LT.LITE else "stage_hud", "col": "lite_accent" if LT.LITE else "stage_accent"}[kind]] = val
        for old in ("stage_theme", "stage_custom"):
            st.pop(old, None)
        save_settings(st)

    @objc.python_method
    def _thumb_draw(self, x, y, w, h, t, T, hud=False):
        ST.draw_background(x, y, w, h, t, T, thumb=True)
        if hud:
            ST.draw_hud(x + w / 2, y + h / 2, h * 0.19, t, T, False, 0)
        g = NSGradient.alloc().initWithColors_([C(WHITE, 0.95), C(T["accent"], 0.5), C(T["accent"], 0.0)])
        g.drawFromCenter_radius_toCenter_radius_options_((x + w / 2, y + h / 2), 0, (x + w / 2, y + h / 2),
                                                         h * (0.15 if hud else 0.12), 0)

    @objc.python_method
    def _thumb(self, key, w, h, T, hud=False):
        from AppKit import NSImage
        cache = getattr(self, "_thumbs", None)
        if cache is None or cache.get("_size") != (int(w), int(h)):
            cache = self._thumbs = {"_size": (int(w), int(h))}
        if key not in cache:
            if getattr(self, "_thumb_budget", 1) <= 0:
                return None
            self._thumb_budget = getattr(self, "_thumb_budget", 1) - 1
            img = NSImage.alloc().initWithSize_((w, h))
            img.lockFocusFlipped_(True)
            try:
                self._thumb_draw(0, 0, w, h, 6.0, T, hud)
            finally:
                img.unlockFocus()
            cache[key] = img
        return cache[key]

    @objc.python_method
    def _orb_card(self, tab, k, x, y, w, h, t, sel):
        """Card for an orb look or a reaction. The chosen one is live; the rest are cached stills."""
        from AppKit import NSImage
        a = self.app
        o = a.orb
        C((0.02, 0.022, 0.03), 1.0).set()
        NSBezierPath.fillRect_(NSMakeRect(x, y, w, h))

        def paint(px, py, tt_live):
            saved = (o.level, o.energy, o.state)
            if tab == "react":                       # show the reaction as if she were talking
                o.level = 0.55 + 0.35 * math.sin(tt_live * 3) if tt_live else 0.75
                o.energy, o.state = 0.8, "speaking"
            else:
                o.level, o.energy, o.state = 0.0, 0.0, "idle"
            try:
                o.draw(px + w / 2, py + h / 2, h * (0.26 if tab == "react" else 0.34), 1.0,
                       style=None if tab == "react" else k, react=k if tab == "react" else "calm")
            finally:
                o.level, o.energy, o.state = saved

        if sel:
            paint(x, y, t)
            return
        cache = getattr(self, "_thumbs", None)
        if cache is None or cache.get("_size") != (int(w), int(h)):
            cache = self._thumbs = {"_size": (int(w), int(h))}
        key = f"{tab}:{k}:{o.style if tab == 'react' else ''}"
        img = cache.get(key)
        if img is None and getattr(self, "_thumb_budget", 1) > 0:
            self._thumb_budget -= 1
            img = NSImage.alloc().initWithSize_((w, h))
            img.lockFocusFlipped_(True)
            try:
                C((0.02, 0.022, 0.03), 1.0).set()
                NSBezierPath.fillRect_(NSMakeRect(0, 0, w, h))
                paint(0, 0, 0)
            finally:
                img.unlockFocus()
            cache[key] = img
        if img is not None:
            img.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
                NSMakeRect(x, y, w, h), NSMakeRect(0, 0, 0, 0), 2, 1.0, True, None)

    @objc.python_method
    def _theme_picker(self, W, H, t):
        """Overlay with two tabs: Background (~77) and Rings (~50), plus the accent colour row."""
        p0 = ease((time.time() - getattr(self, "picker_t0", 0)) / 0.3)
        self._thumb_budget = 6                           # thumbnails are drawn a few per frame, then cached
        self.btns.append(((0, 0, W, H), "ovl_out"))
        C((0, 0, 0), 0.55 * p0).set()
        NSBezierPath.fillRect_(NSMakeRect(0, 0, W, H))
        from . import react as RX
        if LT.LITE:
            LK = LT
        else:
            from . import looks as LK
        a = self.app
        tab = getattr(self, "picker_tab", "bg")
        otab = getattr(self, "orb_tab", None)
        if otab not in dict(LK.GROUPS):
            otab = self.orb_tab = next((g for g, ks in LK.GROUPS if a.orb.style in ks), LK.GROUPS[0][0])
        names = dict(LK.LOOKS)
        items = {"bg": ST.BGS, "ring": ST.RINGS, "orb": [(k, names[k]) for k in dict(LK.GROUPS)[otab]],
                 "react": RX.REACTS}[tab]
        ox, ow = W * 0.08, W * 0.84
        cols, gap = 11, 10
        cw = (ow - 56 - gap * (cols - 1)) / cols
        chh = cw * 0.62
        rows = -(-len(ST.BGS) // cols)
        oh = min(H * 0.9, 150 + rows * (chh + 24))
        oy = (H - oh) / 2
        self.btns.append(((ox, oy, ow, oh), "ovl"))
        T = self.T
        acc = T["accent_name"]
        with fx(p0, 0, (1 - p0) * 24):
            C((0.05, 0.055, 0.075), 0.97).set()
            rrect(ox, oy, ow, oh, 22).fill()
            C(WHITE, 0.08).set()
            bp = rrect(ox + 0.5, oy + 0.5, ow - 1, oh - 1, 22)
            bp.setLineWidth_(1)
            bp.stroke()
            xx = ox + 28
            for key, label in (("bg", f"Background  {len(ST.BGS)}"), ("ring", f"Rings  {len(ST.RINGS) - 1}"),
                               ("orb", f"Orb  {len(LK.LOOKS)}"), ("react", f"While talking  {len(RX.REACTS)}")):
                if LT.LITE and key == "react":           # flat orbs have one calm reaction
                    continue
                on = key == tab
                ca = attr(label, 13, WHITE if on else DIM, 1.0, 0.5 if on else 0.35)
                r_ = (xx, oy + 18, tw(ca) + 28, 30)
                C(ACCENT if on else WHITE, 0.22 if on else 0.06).set()
                rrect(*r_, 15).fill()
                ca.drawAtPoint_((xx + 14, oy + 24))
                self.btns.append((r_, "tab:" + key))
                xx += r_[2] + 8
            attr("click to apply  ·  Esc to close", 11, DIM, 1.0, 0.3).drawAtPoint_((xx + 10, oy + 26))
            xr = (ox + ow - 50, oy + 16, 34, 34)
            self._btn(xr, "exit_picker")
            self.btns[-1] = (xr, "ovl_out")
            cur = {"bg": T["bg"], "ring": T["hud"], "orb": a.orb.style, "react": a.orb.react}[tab]
            y0 = oy + 66
            if tab == "orb":                             # the orb's own categories, 50 each
                gx = ox + 28
                for gname, ks in LK.GROUPS:
                    on = gname == otab
                    ga = attr(f"{gname} {len(ks)}", 11, WHITE if on else DIM, 1.0, 0.5 if on else 0.3)
                    r_ = (gx, y0 - 4, tw(ga) + 20, 24)
                    C(ACCENT if on else WHITE, 0.2 if on else 0.05).set()
                    rrect(*r_, 12).fill()
                    ga.drawAtPoint_((gx + 10, y0))
                    self.btns.append((r_, "otab:" + gname))
                    gx += r_[2] + 6
                y0 += 32
            elif tab == "react":
                attr("How she reacts while listening, thinking or speaking. Only \"Speed up\" makes the look spin "
                     "faster.", 11, DIM, 1.0, 0.3).drawAtPoint_((ox + 28, y0 - 2))
                y0 += 26
            pre = {"bg": "bg:", "ring": "hud:", "orb": "look:", "react": "react:"}[tab]
            for i, (k, name) in enumerate(items):
                cx_ = ox + 28 + (i % cols) * (cw + gap)
                cy_ = y0 + (i // cols) * (chh + 24)
                sel = k == cur
                Tc = dict(T, bg=k) if tab == "bg" else dict(T, bg="minimal", hud=k)
                hud = tab == "ring"
                NSGraphicsContext.saveGraphicsState()
                rrect(cx_, cy_, cw, chh, 8).addClip()
                if tab in ("orb", "react"):
                    self._orb_card(tab, k, cx_, cy_, cw, chh, t, sel)
                elif sel:                                # the chosen one stays alive; the rest are cached stills
                    self._thumb_draw(cx_, cy_, cw, chh, t, Tc, hud)
                else:
                    img = self._thumb(f"{tab}:{k}:{acc}", cw, chh, Tc, hud)
                    if img is None:
                        C(WHITE, 0.04).set()
                        NSBezierPath.fillRect_(NSMakeRect(cx_, cy_, cw, chh))
                    else:
                        img.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(
                            NSMakeRect(cx_, cy_, cw, chh), NSMakeRect(0, 0, 0, 0), 2, 1.0, True, None)
                NSGraphicsContext.restoreGraphicsState()
                b_ = rrect(cx_ + 0.5, cy_ + 0.5, cw - 1, chh - 1, 8)
                b_.setLineWidth_(2 if sel else 1)
                C(T["accent"] if sel else WHITE, 0.9 if sel else 0.08).set()
                b_.stroke()
                draw_in(attr(name, 10, WHITE if sel else DIM, 1.0, 0.45 if sel else 0.3, trunc=True),
                        cx_, cy_ + chh + 4, cw, 14)
                self.btns.append(((cx_, cy_, cw, chh + 18), pre + k))
            y = oy + oh - 46
            attr("COLOUR", 10, DIM, 1.0, 0.55, kern=2.0).drawAtPoint_((ox + 28, y + 6))
            xx = ox + 120
            for nm, col in ST.COLORS:
                on = nm == acc
                C(col, 1.0).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(xx, y + 1, 22, 22)).fill()
                if on:
                    rp = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(xx - 3, y - 2, 28, 28))
                    rp.setLineWidth_(1.6)
                    C(WHITE, 0.9).set()
                    rp.stroke()
                self.btns.append(((xx - 3, y - 2, 28, 28), "col:" + nm))
                xx += 36

    @objc.python_method
    def _bottom(self, W, H):
        a = self.app
        if LT.LITE:                                      # the one filled shape on the screen: the place to type
            C(WHITE, 0.06).set()
            rrect(W * 0.3, H - 96, W * 0.4, 42, 21).fill()
        else:
            C(WHITE, 0.07).set()
            rrect(W * 0.3, H - 96, W * 0.4, 42, 21).fill()
            C(WHITE, 0.08).set()
            bp = rrect(W * 0.3 + 0.5, H - 95.5, W * 0.4 - 1, 41, 20.5)
            bp.setLineWidth_(1)
            bp.stroke()
        hint = attr("Esc to exit   ·   just talk when LIVE is on   ·   tap the orb to interrupt", 11, FAINT, 1.0, 0.3,
                    align=1)
        draw_in(hint, 0, H - 40, W, 16)


class LiteOrbView(NSView):
    """ULTRON Lite: the orb and the spoken word in their own small layer, so talking never repaints the whole board."""
    def isFlipped(self):
        return True

    def hitTest_(self, p):
        return None                                      # clicks belong to the board underneath

    def drawRect_(self, r):
        try:
            cx, cy, R, cap_y = self.spot
            self.app.orb.draw(cx, cy, R, 1.0)
            self.stage._caption(self.bounds().size.width, cap_y, LT.CAP)
        except Exception as e:  # noqa: BLE001
            print("lite orb draw error:", repr(e), flush=True)


def lite_orb(v, x, y, w, h, cx, cy, R, cap_y):
    """Put the orb layer over the board's orb panel."""
    ov = getattr(v, "orb_view", None)
    if ov is None:
        ov = v.orb_view = LiteOrbView.alloc().initWithFrame_(NSMakeRect(x, y, w, h))
        ov.app, ov.stage = v.app, v
        ov.setWantsLayer_(True)
        v.addSubview_(ov)
    f = ov.frame()
    if (f.origin.x, f.origin.y, f.size.width, f.size.height) != (x, y, w, h):
        ov.setFrame_(NSMakeRect(x, y, w, h))
    spot = (cx - x, cy - y, R, cap_y - y)
    if spot != getattr(ov, "spot", None):
        ov.spot = spot
        ov.setNeedsDisplay_(True)
    _turning_ring(ov, v.T, cx - x, cy - y, R)


def _turning_ring(ov, T, cx, cy, R):
    """The chosen ring around the orb, turning very slowly. The window server moves it: the app draws it once and then
    does nothing, so it stays smooth and costs the app no time (the one animation the owner wants on this screen)."""
    key = (T["hud"], T["accent_name"], round(cx, 1), round(cy, 1), round(R, 1))
    if key == getattr(ov, "_ring_key", None):
        return
    ov._ring_key = key
    from Quartz import CABasicAnimation, CALayer, CAMediaTimingFunction, CATransaction
    old = getattr(ov, "_ring", None)
    if old is not None:
        old.removeFromSuperlayer()
        ov._ring = None
    if T["hud"] == "none":
        return
    s = R * 5.2
    im = LT.picture(s, s, lambda a, b: ST.draw_hud(a / 2, b / 2, R, 6.0, T, False, 0.0))
    CATransaction.begin()
    CATransaction.setDisableActions_(True)
    la = CALayer.layer()
    la.setBounds_(((0, 0), (s, s)))
    la.setPosition_((cx, cy))
    la.setContentsScale_(2.0)
    la.setContents_(im)
    ov.layer().addSublayer_(la)
    CATransaction.commit()
    turn = CABasicAnimation.animationWithKeyPath_("transform.rotation.z")
    turn.setFromValue_(0.0)
    turn.setToValue_(2 * math.pi)
    turn.setDuration_(60.0)
    breathe = CABasicAnimation.animationWithKeyPath_("opacity")
    breathe.setFromValue_(0.62)
    breathe.setToValue_(1.0)
    breathe.setDuration_(3.2)
    breathe.setAutoreverses_(True)
    breathe.setTimingFunction_(CAMediaTimingFunction.functionWithName_("easeInEaseOut"))
    for k, an in (("turn", turn), ("breathe", breathe)):
        an.setRepeatCount_(float("inf"))
        an.setRemovedOnCompletion_(False)
        if hasattr(an, "setPreferredFrameRateRange_"):
            try:
                an.setPreferredFrameRateRange_((15.0, 30.0, 24.0))
            except Exception:  # noqa: BLE001
                pass
        la.addAnimation_forKey_(an, k)
    ov._ring = la


def make_stage(app):
    scr = app._screen() if hasattr(app, "_screen") else (NSScreen.mainScreen() or NSScreen.screens()[0])
    f = scr.frame()
    w = StageWindow.alloc().initWithContentRect_styleMask_backing_defer_(f, NSWindowStyleMaskBorderless,
                                                                         NSBackingStoreBuffered, False)
    w.app = app
    w.setOpaque_(True)
    w.setBackgroundColor_(NSColor.blackColor())
    w.setLevel_(LEVEL + 2)
    w.setHasShadow_(False)
    w.setReleasedWhenClosed_(False)
    W, H = f.size.width, f.size.height
    v = StageView.alloc().initWithFrame_(NSMakeRect(0, 0, W, H))
    v.app = app
    w.setContentView_(v)
    # conversation column: a scrolling copy of the panel's conversation view
    sv = NSScrollView.alloc().initWithFrame_(NSMakeRect(44, 146 - 0, W * 0.27 - 44, H - 146 - 150))
    sv.setDrawsBackground_(False)
    sv.setHasVerticalScroller_(False)
    sv.setBorderType_(0)
    cv = ContentView.alloc().initWithFrame_(NSMakeRect(0, 0, W * 0.27 - 44, 400))
    cv.text_only = True          # the left column is the conversation in words; data goes centre/right
    sv.setDocumentView_(cv)
    # flipped document: AppKit places it from the top
    v.addSubview_(sv)
    # type box
    tf = NSTextField.alloc().initWithFrame_(NSMakeRect(W * 0.3 + 22, H - 96 + 10, W * 0.4 - 44, 22))
    tf.setBezeled_(False)
    tf.setDrawsBackground_(False)
    tf.setTextColor_(C(WHITE, 0.95))
    tf.setFont_(font(15))
    tf.setFocusRingType_(NSFocusRingTypeNone)
    tf.setPlaceholderAttributedString_(attr("Type here, or just talk…", 15, FAINT))
    tf.cell().setUsesSingleLineMode_(True)
    tf.setTarget_(app)
    tf.setAction_("stageEntered:")
    v.addSubview_(tf)
    return w, v, sv, cv, tf
