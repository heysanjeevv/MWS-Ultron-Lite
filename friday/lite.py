"""ULTRON Lite (owner, 16 Dec): the same assistant drawn flat in 2D, for a lighter laptop load.

On when ULTRON_LITE=1 (ultron_lite_app.py sets it). Brain, voices, Trade Room, data and settings are shared with the
full app; only the drawing changes:
  orb         a flat disc with five voice bars (12 flat looks) instead of shaded 3D bodies
  background  drawn once into an image, then just copied: nothing moves
  panels      appear at once, no reveal animations; ticker rows turn a page instead of scrolling
  redraws     only when something changed: closed = none, waiting = one a second, talking = 15 a second (orb only)
Looks and background have their own settings (lite_look, lite_bg), so the full app's choices stay untouched."""
from __future__ import annotations

import math
import os
import time

LITE = os.getenv("ULTRON_LITE") == "1"
NAME = "ULTRON Lite"
ACTIVE_FPS = 15
CAP = 0.02                         # side margin of the spoken word in the orb layer
PAGE_S = 6.0                       # seconds a ticker page stays

FLAT_BGS = ["hud", "minimal", "jarvis", "blueprint", "dotgrid", "hex", "honeycomb", "circuit", "topo", "radar", "waves",
            "dotwave", "chart", "candles", "equalizer", "ecg", "lowpoly", "diamonds", "squares", "plexus", "constellation",
            "city", "mountains", "bits", "rain", "scanlines", "ripples", "raindrops", "bubbles", "moire", "flow", "snow",
            "gradient"]          # everything that is a flat drawing; space, planets, glass and light effects stay out

LOOKS = [("core", "Core"), ("flat", "Bars"), ("ring", "Ring"), ("line", "Outline"), ("dots", "Dots"), ("split", "Two tone"),
         ("target", "Target"), ("square", "Tile"), ("hex", "Hexagon"), ("wave", "Wave"), ("dial", "Dial"),
         ("candle", "Candles"), ("solid", "Solid")]
NAMES = dict(LOOKS)
GROUPS = [("Flat 2D", [k for k, _ in LOOKS])]


def look(settings) -> str:
    k = settings.get("lite_look")
    return k if k in NAMES else "core"


# ------------------------------------------------------------------ the orb
def _bars(cx, cy, R, lv, state, t, n=5):
    """Heights of the voice bars: real loudness while talking or listening, a slow run while thinking."""
    out = []
    for i in range(n):
        mid = 1 - abs(i - (n - 1) / 2) / n
        if state == "thinking":
            h = 0.16 + 0.22 * (0.5 + 0.5 * math.sin(t * 5 - i * 0.9))
        elif state in ("speaking", "listening"):
            h = 0.14 + 0.75 * lv * mid * (0.65 + 0.35 * math.sin(t * 11 + i * 1.9))
        else:
            h = 0.14 + 0.16 * mid
        out.append(max(0.10, min(0.9, h)) * R)
    return out


def draw_orb(o, cx, cy, R, alpha=1.0, style=None):
    from AppKit import NSBezierPath, NSMakeRect
    from .ui import BG, C, WHITE, mix, rrect
    k = style if style in NAMES else o.style if o.style in NAMES else "core"
    ca, cb, _ = o.palette()
    busy = o.state in ("listening", "thinking", "speaking")
    t = time.time() - o.t0 if busy else 0.0
    lv = o.level if busy else 0.0

    def disc(r, col, a, w=None):
        p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
        C(col, a * alpha).set()
        if w:
            p.setLineWidth_(w)
            p.stroke()
        else:
            p.fill()

    def poly(n, r, col, a, w=None, rot=0.0):
        p = NSBezierPath.bezierPath()
        for i in range(n):
            g = rot + 2 * math.pi * i / n
            (p.moveToPoint_ if i == 0 else p.lineToPoint_)((cx + math.cos(g) * r, cy + math.sin(g) * r))
        p.closePath()
        C(col, a * alpha).set()
        if w:
            p.setLineWidth_(w)
            p.stroke()
        else:
            p.fill()

    def bars(col, n=5, scale=0.62, a=1.0):
        bw = R * 0.13
        gap = R * 0.10
        x = cx - (n * bw + (n - 1) * gap) / 2
        C(col, a * alpha).set()
        for h in _bars(cx, cy, R, lv, o.state, t, n):
            h *= scale / 0.62
            rrect(x, cy - h / 2, bw, h, bw / 2).fill()
            x += bw + gap

    body = mix(BG, cb, 0.35)
    lw = max(1.2, R * 0.05)
    halo = R * (1.06 + 0.22 * lv)                     # the one thing that swells with the voice
    if busy:
        disc(halo, ca, 0.16)
    if k == "core":                                     # the eye of the HUD: thin orbits, a lens, a live centre
        disc(R, mix(BG, ca, 0.16), 1.0)
        disc(R, ca, 0.95, max(1.4, R * 0.035))
        disc(R * 0.70, ca, 0.45, 1)
        for f in (0.30, 0.62):
            e = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * 0.70 * f, cy - R * 0.70, R * 1.4 * f, R * 1.4))
            e.appendBezierPathWithOvalInRect_(NSMakeRect(cx - R * 0.70, cy - R * 0.70 * f, R * 1.4, R * 1.4 * f))
            e.setLineWidth_(1)
            C(ca, 0.38 * alpha).set()
            e.stroke()
        if o.state in ("speaking", "listening"):
            bars(WHITE, n=7, scale=0.7)
        else:
            disc(R * 0.17, ca, 0.35)
            disc(R * 0.085, WHITE, 1.0)
    elif k == "flat":
        disc(R, body, 1.0)
        disc(R, ca, 0.9, lw)
        bars(WHITE)
    elif k == "ring":
        disc(R * 0.92, ca, 0.95, R * 0.14)
        disc(R * (0.22 + 0.22 * lv), WHITE, 0.95)
    elif k == "line":
        disc(R, ca, 0.95, lw)
        bars(ca)
    elif k == "dots":
        for i in range(12):
            g = 2 * math.pi * i / 12
            r = R * (0.07 + 0.06 * lv * (i % 3))
            on = o.state == "thinking" and int(t * 8) % 12 == i
            C(WHITE if on else ca, 0.95 * alpha).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx + math.cos(g) * R * 0.86 - r,
                                                              cy + math.sin(g) * R * 0.86 - r, 2 * r, 2 * r)).fill()
        disc(R * (0.30 + 0.16 * lv), ca, 0.95)
    elif k == "split":
        disc(R, ca, 0.9)
        p = NSBezierPath.bezierPath()
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), R, -90, 90)
        p.closePath()
        C(cb, alpha).set()
        p.fill()
        bars(WHITE)
    elif k == "target":
        for f, a in ((1.0, 0.35), (0.68, 0.6), (0.36, 0.95)):
            disc(R * f * (1 + 0.08 * lv), ca, a, lw)
        disc(R * 0.12, WHITE, 1.0)
    elif k == "square":
        C(body, alpha).set()
        rrect(cx - R * 0.9, cy - R * 0.9, R * 1.8, R * 1.8, R * 0.42).fill()
        b = rrect(cx - R * 0.9, cy - R * 0.9, R * 1.8, R * 1.8, R * 0.42)
        b.setLineWidth_(lw)
        C(ca, 0.9 * alpha).set()
        b.stroke()
        bars(WHITE)
    elif k == "hex":
        poly(6, R, body, 1.0, rot=math.pi / 6)
        poly(6, R, ca, 0.95, lw, rot=math.pi / 6)
        bars(WHITE)
    elif k == "wave":
        disc(R, body, 1.0)
        p = NSBezierPath.bezierPath()
        amp = R * (0.10 + 0.40 * lv)
        for i in range(25):
            u = i / 24
            y = cy + math.sin(u * 4 * math.pi + t * 8) * amp * math.sin(u * math.pi)
            (p.moveToPoint_ if i == 0 else p.lineToPoint_)((cx - R * 0.72 + R * 1.44 * u, y))
        p.setLineWidth_(lw * 1.5)
        C(ca, alpha).set()
        p.stroke()
    elif k == "dial":
        disc(R * 0.92, WHITE, 0.14, R * 0.14)
        p = NSBezierPath.bezierPath()
        st = (t * 200) % 360 if o.state == "thinking" else 90
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), R * 0.92, st, st + 70 + 280 * lv)
        p.setLineWidth_(R * 0.14)
        C(ca, alpha).set()
        p.stroke()
        bars(WHITE, scale=0.45)
    elif k == "candle":
        disc(R, body, 1.0)
        for i, (h, col) in enumerate(zip(_bars(cx, cy, R, lv, o.state, t, 4), (ca, cb, ca, WHITE))):
            x = cx - R * 0.54 + i * R * 0.36
            C(col, alpha).set()
            rrect(x - 0.7, cy - h * 0.8, 1.4, h * 1.6, 0).fill()
            rrect(x - R * 0.09, cy - h * 0.45, R * 0.18, h * 0.9, 1.5).fill()
    else:                                              # solid
        disc(R * (0.92 + 0.08 * lv), ca, 0.95)
        bars(BG)
    if o.state == "thinking" and k not in ("dial", "dots"):
        p = NSBezierPath.bezierPath()
        a0 = (t * 220) % 360
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), R * 1.16, a0, a0 + 70)
        p.setLineWidth_(lw)
        C(ca, 0.95 * alpha).set()
        p.stroke()


# ------------------------------------------------------------------ still images (background, ring)
_img: dict = {}


def still(key, w, h, paint):
    """paint(w, h) once into an image; later calls return the same picture."""
    from AppKit import NSImage
    if key not in _img:
        if len(_img) > 6:
            _img.clear()
        im = NSImage.alloc().initWithSize_((w, h))
        im.lockFocusFlipped_(True)
        try:
            paint(w, h)
        finally:
            im.unlockFocus()
        _img[key] = im
    return _img[key]


def picture(w, h, paint):
    """paint(w, h) into a new image."""
    from AppKit import NSImage
    im = NSImage.alloc().initWithSize_((w, h))
    im.lockFocusFlipped_(True)
    try:
        paint(w, h)
    finally:
        im.unlockFocus()
    return im


def blit(im, x, y, w, h):
    from AppKit import NSMakeRect
    im.drawInRect_fromRect_operation_fraction_respectFlipped_hints_(NSMakeRect(x, y, w, h), NSMakeRect(0, 0, 0, 0), 2,
                                                                    1.0, True, None)


def background(ST, x, y, w, h, T):
    key = ("bg", T["bg"], T["accent_name"], int(w), int(h))
    blit(still(key, w, h, lambda a, b: ST.draw_background(0, 0, a, b, 6.0, T)), x, y, w, h)


def ring(ST, cx, cy, R, T):
    """The chosen ring style around the orb, as a still."""
    s = R * 5.2
    key = ("hud", T["hud"], T["accent_name"], int(s))
    blit(still(key, s, s, lambda a, b: ST.draw_hud(a / 2, b / 2, R, 6.0, T, False, 0.0)), cx - s / 2, cy - s / 2, s, s)


def page_offset(widths, gap, room, now=None):
    """Scroll offset of the ticker page to show now: pages hold whole items and turn every PAGE_S seconds."""
    starts, x, left = [0.0], 0.0, 0.0
    for w in widths:
        if x + w - left > room and x > left:
            left = x
            starts.append(x)
        x += w + gap
    return starts[int((now or time.time()) / PAGE_S) % len(starts)]
