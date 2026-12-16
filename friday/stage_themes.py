"""Full-screen look: a calm animated background + the ring around the orb + one accent colour.

No preset "themes" (owner disliked them): pick any of ~77 animated backgrounds and ~50 ring styles (no arc
reactor) independently. Settings: stage_bg, stage_hud, stage_accent."""
from __future__ import annotations

import math
import random

from AppKit import NSBezierPath, NSColor, NSGradient, NSMakeRect

BG = (0.035, 0.04, 0.055)


def C(rgb, a=1.0):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(rgb[0], rgb[1], rgb[2], a)


def mix(a, b, k):
    return tuple(a[i] * (1 - k) + b[i] * k for i in range(3))


COLORS = [("Cyan", (0.39, 0.82, 1.0)), ("Blue", (0.32, 0.55, 1.0)), ("Violet", (0.64, 0.47, 1.0)),
          ("Magenta", (1.0, 0.36, 0.76)), ("Red", (1.0, 0.33, 0.30)), ("Orange", (1.0, 0.56, 0.22)),
          ("Amber", (1.0, 0.74, 0.26)), ("Gold", (0.98, 0.84, 0.45)), ("Green", (0.30, 0.95, 0.55)),
          ("Teal", (0.22, 0.90, 0.80)), ("Ice", (0.72, 0.90, 1.0)), ("White", (0.92, 0.93, 0.96))]
CMAP = dict(COLORS)
PAIR = {"Cyan": "Violet", "Blue": "Violet", "Violet": "Magenta", "Magenta": "Violet", "Red": "Orange",
        "Orange": "Amber", "Amber": "Orange", "Gold": "Amber", "Green": "Teal", "Teal": "Cyan", "Ice": "Blue",
        "White": "Ice"}



def resolve(settings):
    """-> (bg key, theme dict). Unknown / old values fall back to the defaults."""
    from .lite import LITE
    bg = settings.get("stage_bg") if settings.get("stage_bg") in BGNAMES else "space"
    if LITE:                                             # ULTRON Lite keeps its own choice; plain unless you pick one
        bg = settings.get("lite_bg") if settings.get("lite_bg") in BGNAMES else "hud"
    hk, ck = ("lite_ring", "lite_accent") if LITE else ("stage_hud", "stage_accent")
    hud = settings.get(hk) if settings.get(hk) in HUD_DRAW else "reactor" if LITE else "rings"
    acc = settings.get(ck) if settings.get(ck) in CMAP else COLORS[0][0]
    return bg, {"accent": CMAP[acc], "accent2": CMAP[PAIR[acc]], "accent_name": acc, "bg": bg, "hud": hud,
                "particles": 1.0, "motion": 1.0}


# ------------------------------------------------------------------ backgrounds
_r = random.Random(11)
_S = [(_r.random(), _r.random(), _r.random(), _r.random()) for _ in range(420)]


def _base(x, y, w, h, T, cy=0.45, k=0.10):
    a = T["accent"]
    g = NSGradient.alloc().initWithColors_([C(mix(BG, a, k), 1), C(BG, 1), C((0.008, 0.008, 0.014), 1)])
    g.drawFromCenter_radius_toCenter_radius_options_((x + w / 2, y + h * cy), 0, (x + w / 2, y + h * cy), max(w, h) * 0.75, 0)


def _stars(x, y, w, h, t, T, n, drift=4.0, sl=0):
    col = mix((1, 1, 1), T["accent"], 0.25)
    for u, v, z, ph in _S[sl:sl + n]:
        sx = x + ((u * w + t * drift * (0.3 + z)) % w)
        sy = y + v * h
        al = 0.10 + 0.35 * z * (0.5 + 0.5 * math.sin(t * (0.6 + z) + ph * 9))
        s = 0.8 + 1.4 * z * (w / 1400 + 0.3)
        C(col, al).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx, sy, s, s)).fill()


def _glow(cx, cy, R, col, al):
    g = NSGradient.alloc().initWithColors_([C(col, al), C(col, al * 0.35), C(col, 0.0)])
    g.drawFromCenter_radius_toCenter_radius_options_((cx, cy), 0, (cx, cy), R, 0)


def bg_space(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    _stars(x, y, w, h, t, T, int(150 * d))


def bg_deep(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _glow(x + w * (0.5 + 0.08 * math.sin(t * 0.03)), y + h * 0.45, max(w, h) * 0.45, T["accent2"], 0.05)
    _stars(x, y, w, h, t * 0.4, T, int(70 * d), 1.0)


def bg_stardust(x, y, w, h, t, T, d, sc):
    """Three layers of stars drifting at different speeds (parallax)."""
    _base(x, y, w, h, T)
    col = mix((1, 1, 1), T["accent"], 0.3)
    for layer, (n, sp, size, al) in enumerate(((int(140 * d), 3, 0.7, 0.25), (int(70 * d), 9, 1.3, 0.4),
                                               (int(25 * d), 22, 2.0, 0.55))):
        for u, v, z, ph in _S[layer * 140:layer * 140 + n]:
            sx = x + ((u * w + t * sp) % w)
            sy = y + v * h
            s = size * (w / 1400 + 0.3)
            C(col, al * (0.6 + 0.4 * math.sin(t * 0.8 + ph * 7))).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx, sy, s, s)).fill()


def bg_galaxy(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    cx, cy = x + w / 2, y + h * 0.43
    M = max(w, h) * 0.55
    rot = t * 0.03
    for i, (u, v, z, ph) in enumerate(_S[:int(360 * max(d, 0.3))]):
        arm = i % 3
        r = (u ** 0.7) * M
        a = rot + arm * math.tau / 3 + r / M * 4.2 + (v - 0.5) * 0.5
        sx, sy = cx + math.cos(a) * r, cy + math.sin(a) * r * 0.55
        col = mix(T["accent"], T["accent2"], z)
        s = (0.8 + 1.6 * z) * (w / 1400 + 0.3)
        C(col, 0.15 + 0.35 * (1 - u)).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx, sy, s, s)).fill()


def bg_milky(x, y, w, h, t, T, d, sc):
    """A soft diagonal band of dense faint stars."""
    _base(x, y, w, h, T, k=0.06)
    ang = math.radians(-24)
    ca, sa = math.cos(ang), math.sin(ang)
    cx, cy = x + w / 2, y + h * 0.5
    L = math.hypot(w, h)
    for k in range(5):
        f = (k + 0.5) / 5 - 0.5
        _glow(cx + ca * f * L * 0.8, cy + sa * f * L * 0.8, max(w, h) * 0.22, mix(T["accent"], T["accent2"], k / 4), 0.06)
    col = mix((1, 1, 1), T["accent"], 0.25)
    for u, v, z, ph in _S[:int(380 * max(d, 0.3))]:
        along = ((u + t * 0.004) % 1.0 - 0.5) * L
        off = ((v - 0.5) ** 3) * 4 * h * 0.35
        sx, sy = cx + ca * along - sa * off, cy + sa * along + ca * off
        s = (0.6 + 1.2 * z) * (w / 1400 + 0.3)
        C(col, (0.08 + 0.3 * z) * (0.6 + 0.4 * math.sin(t * (0.5 + z) + ph * 9))).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx, sy, s, s)).fill()


def bg_mist(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.06)
    a, b = T["accent"], T["accent2"]
    for i, (col, px_, py_, r) in enumerate(((a, 0.22, 0.3, 0.45), (b, 0.78, 0.38, 0.4), (mix(a, b, 0.5), 0.5, 0.8, 0.5))):
        _glow(x + w * (px_ + 0.05 * math.sin(t * 0.05 + i)), y + h * (py_ + 0.04 * math.cos(t * 0.04 + i * 2)),
              max(w, h) * r, col, 0.08)
    _stars(x, y, w, h, t, T, int(110 * d), 1.5)


_CON = None


def bg_constellation(x, y, w, h, t, T, d, sc):
    """Still stars; a few faint lines join near neighbours and slowly fade in and out."""
    global _CON
    _base(x, y, w, h, T)
    pts = _S[:46]
    if _CON is None:
        _CON = []
        for i, a in enumerate(pts):
            near = sorted(range(len(pts)), key=lambda j: (pts[j][0] - a[0]) ** 2 + ((pts[j][1] - a[1]) * 0.62) ** 2)
            for j in near[1:3]:
                if (pts[j][0] - a[0]) ** 2 + (pts[j][1] - a[1]) ** 2 < 0.03 and (j, i) not in _CON:
                    _CON.append((i, j))
    col = mix((1, 1, 1), T["accent"], 0.4)
    for n, (i, j) in enumerate(_CON):
        al = 0.10 * max(0.0, math.sin(t * 0.15 + n * 0.9))
        if al < 0.01:
            continue
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((x + pts[i][0] * w, y + pts[i][1] * h))
        p.lineToPoint_((x + pts[j][0] * w, y + pts[j][1] * h))
        p.setLineWidth_(0.6)
        C(col, al).set()
        p.stroke()
    for u, v, z, ph in pts:
        s = (1.2 + 1.6 * z) * (w / 1400 + 0.3)
        C(col, 0.25 + 0.4 * z * (0.5 + 0.5 * math.sin(t * 0.7 + ph * 9))).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x + u * w - s / 2, y + v * h - s / 2, s, s)).fill()
    _stars(x, y, w, h, t * 0.3, T, int(60 * d), 0.5, sl=100)


def bg_meteor(x, y, w, h, t, T, d, sc):
    bg_space(x, y, w, h, t, T, d * 0.8, sc)
    col = mix((1, 1, 1), T["accent"], 0.3)
    for lane in range(2):
        per = 5.0 + lane * 2.3
        k = int((t + lane * 1.7) / per)
        f = ((t + lane * 1.7) % per) / 1.1
        if f > 1:
            continue
        rr = random.Random(k * 7 + lane)
        sx, sy = x + w * (0.15 + 0.7 * rr.random()), y + h * (0.05 + 0.35 * rr.random())
        L = w * 0.25
        hx, hy = sx + L * f, sy + L * 0.45 * f
        al = math.sin(f * math.pi)
        for s in range(8):
            q = s / 8
            p = NSBezierPath.bezierPath()
            p.moveToPoint_((hx - L * 0.25 * q, hy - L * 0.45 * 0.25 * q))
            p.lineToPoint_((hx - L * 0.25 * (q + 0.125), hy - L * 0.45 * 0.25 * (q + 0.125)))
            p.setLineWidth_(1.6 * (1 - q) * (sc + 0.4))
            C(col, 0.7 * al * (1 - q)).set()
            p.stroke()


def bg_bokeh(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    for i, (u, v, z, ph) in enumerate(_S[:int(20 * max(d, 0.3))]):
        col = T["accent"] if i % 2 else T["accent2"]
        R = (30 + 90 * z) * (w / 1400 + 0.25)
        cx = x + ((u * w + math.sin(t * 0.1 + ph * 6) * 30 * sc) % w)
        cy = y + ((v - t * 0.01 * (0.3 + z)) % 1.0) * h
        _glow(cx, cy, R, col, 0.10 + 0.05 * z)


def bg_fireflies(x, y, w, h, t, T, d, sc):
    """Small warm lights rising and swaying, each blinking softly."""
    _base(x, y, w, h, T, k=0.07)
    for i, (u, v, z, ph) in enumerate(_S[200:200 + int(36 * max(d, 0.3))]):
        col = T["accent"] if i % 3 else T["accent2"]
        cx = x + ((u + 0.03 * math.sin(t * 0.4 * (0.5 + z) + ph * 6)) % 1.0) * w
        cy = y + ((v - t * 0.012 * (0.4 + z)) % 1.0) * h
        bl = 0.5 + 0.5 * math.sin(t * (0.8 + z) + ph * 11)
        R = (8 + 14 * z) * (w / 1400 + 0.3)
        _glow(cx, cy, R, col, 0.18 * bl)
        s = (1.4 + 1.2 * z) * (w / 1400 + 0.3)
        C(mix(col, (1, 1, 1), 0.5), 0.3 + 0.5 * bl).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - s / 2, cy - s / 2, s, s)).fill()


def bg_twilight(x, y, w, h, t, T, d, sc):
    g = NSGradient.alloc().initWithColors_([C((0.008, 0.009, 0.016), 1), C(BG, 1), C(mix(BG, T["accent2"], 0.10), 1),
                                            C(mix(BG, T["accent"], 0.22), 1)])
    g.drawInRect_angle_(NSMakeRect(x, y, w, h), 90)
    _glow(x + w / 2, y + h * 1.05, w * 0.6 * (1 + 0.02 * math.sin(t * 0.3)), T["accent"], 0.12)
    _stars(x, y, w, h * 0.65, t, T, int(110 * d), 1.0)


def bg_eclipse(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.04)
    _stars(x, y, w, h, t, T, int(110 * d), 1.5)
    r = h * 0.9
    cx, cy = x + w / 2, y + h * 0.82 + r
    br = 0.8 + 0.2 * math.sin(t * 0.35)
    _glow(cx, cy - r, w * 0.35, T["accent"], 0.10 * br)
    for lw, al in ((26, 0.03), (12, 0.06), (5, 0.12), (1.6, 0.5)):
        p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
        p.setLineWidth_(lw * (sc + 0.3))
        C(mix(T["accent"], (1, 1, 1), 0.3 if lw < 2 else 0), al * br).set()
        p.stroke()
    C((0.006, 0.007, 0.012), 1).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r + 1, cy - r + 1, 2 * r - 2, 2 * r - 2)).fill()


def bg_minimal(x, y, w, h, t, T, d, sc):
    C((0.012, 0.013, 0.018), 1).set()
    NSBezierPath.fillRect_(NSMakeRect(x, y, w, h))
    _glow(x + w / 2, y + h * 0.45, max(w, h) * 0.5, mix(BG, T["accent"], 0.4), 0.12 * (0.85 + 0.15 * math.sin(t * 0.4)))


def draw_background(x, y, w, h, t, T, thumb=False):
    sc = w / 1440
    d = T.get("particles", 1.0) * (0.45 if thumb else 1.0)
    BG_DRAW.get(T.get("bg", "space"), bg_space)(x, y, w, h, t, T, d, max(sc, 0.12))


# ------------------------------------------------------------------ rings around the orb
def _arc(cx, cy, r, a0, a1, lw, col, al):
    p = NSBezierPath.bezierPath()
    p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx, cy), r, a0, a1, False)
    p.setLineWidth_(lw)
    C(col, al).set()
    p.stroke()


def _circle(cx, cy, r, lw, col, al, dash=None, phase=0.0):
    p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))
    p.setLineWidth_(lw)
    if dash:
        p.setLineDash_count_phase_(dash, len(dash), phase)
    C(col, al).set()
    p.stroke()


def _dot(cx, cy, s, col, al, glow=True):
    if glow:
        _glow(cx, cy, s * 4, col, al * 0.35)
    C(col, al).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - s, cy - s, 2 * s, 2 * s)).fill()


def _ticks(cx, cy, r1, r2, n, rot, lw, col, al, long_every=0, r3=None):
    p = NSBezierPath.bezierPath()
    for i in range(n):
        a = rot + i * math.tau / n
        e = r3 if (long_every and i % long_every == 0 and r3) else r2
        p.moveToPoint_((cx + math.cos(a) * r1, cy + math.sin(a) * r1))
        p.lineToPoint_((cx + math.cos(a) * e, cy + math.sin(a) * e))
    p.setLineWidth_(lw)
    C(col, al).set()
    p.stroke()


def hud_rings(cx, cy, R, t, T, act, lv):
    for k, (rr, sp, seg, al) in enumerate(((1.45, 0.10, 3, 0.20), (1.62, -0.06, 5, 0.12), (1.85, 0.035, 1, 0.08))):
        r = R * rr * (1 + 0.03 * lv)
        col = T["accent"] if k != 1 else T["accent2"]
        for i in range(seg):
            st = math.degrees(t * sp * (2.2 if act else 1.0)) + i * 360 / seg
            ln = (360 / seg) * (0.62 if seg > 1 else 0.86)
            _arc(cx, cy, r, st, st + ln, 1.2 if k == 0 else 0.8, col, al * (1.6 if act else 1.0))
    _ticks(cx, cy, R * 2.0, R * 2.06, 120, t * 0.02, 0.6, (1, 1, 1), 0.10, 10, R * 2.11)


def hud_thin(cx, cy, R, t, T, act, lv):
    """Three hairline circles, each with one small light orbiting it."""
    sp = 1.8 if act else 1.0
    for k, (rr, v, al) in enumerate(((1.42, 0.45, 0.16), (1.72, -0.28, 0.10), (2.02, 0.17, 0.07))):
        r = R * rr * (1 + 0.025 * lv)
        col = T["accent"] if k != 1 else T["accent2"]
        _circle(cx, cy, r, 0.7, col, al * (1.4 if act else 1.0))
        a = t * v * sp + k * 2.1
        _dot(cx + math.cos(a) * r, cy + math.sin(a) * r, R * 0.035, col, 0.85)


def hud_dash(cx, cy, R, t, T, act, lv):
    """Dashed rings turning against each other."""
    sp = 2.0 if act else 1.0
    g = 1 + 0.03 * lv
    _circle(cx, cy, R * 1.45 * g, 1.0, T["accent"], 0.30, [2, 5], t * 6 * sp)
    _circle(cx, cy, R * 1.68 * g, 1.6, T["accent2"], 0.20, [22, 12], -t * 10 * sp)
    _circle(cx, cy, R * 1.92 * g, 0.8, T["accent"], 0.16, [1, 4], t * 3 * sp)
    _circle(cx, cy, R * 2.08, 0.5, (1, 1, 1), 0.06)


def hud_bezel(cx, cy, R, t, T, act, lv):
    """Watch-bezel style: two tick dials turning opposite ways."""
    sp = 2.0 if act else 1.0
    _ticks(cx, cy, R * 1.45, R * 1.53, 90, t * 0.05 * sp, 0.7, T["accent"], 0.28, 15, R * 1.6)
    _ticks(cx, cy, R * 1.82, R * 1.87, 60, -t * 0.03 * sp, 0.9, T["accent2"], 0.20, 5, R * 1.93)
    _circle(cx, cy, R * 1.7, 0.5, T["accent"], 0.10 + 0.25 * lv)
    a = t * 0.05 * sp
    for k in range(4):
        aa = a + k * math.pi / 2
        _arc(cx, cy, R * 1.49, math.degrees(aa) - 3, math.degrees(aa) + 3, R * 0.10, T["accent"], 0.55)


def hud_ripple(cx, cy, R, t, T, act, lv):
    """Sonar: soft circles leaving the orb, faster while she talks."""
    _circle(cx, cy, R * 1.38, 1.0, T["accent"], 0.22 + 0.2 * lv)
    sp = 0.55 if act else 0.3
    for k in range(4):
        f = (t * sp + k / 4) % 1.0
        r = R * (1.38 + 0.95 * f)
        _circle(cx, cy, r, 1.2 * (1 - f) + 0.3, mix(T["accent"], T["accent2"], f), 0.28 * (1 - f) ** 1.5)


def hud_none(cx, cy, R, t, T, act, lv):
    return


# ================================================================== the first set (restored on request)
def _grid(x, y, w, h, t, T, step=64):
    C(mix((1, 1, 1), T["accent"], 0.4), 0.028).set()
    p = NSBezierPath.bezierPath()
    off = (t * 6) % step
    for gx in range(0, int(w) + step, step):
        p.moveToPoint_((x + gx - off, y)); p.lineToPoint_((x + gx - off, y + h))
    for gy in range(0, int(h) + step, step):
        p.moveToPoint_((x, y + gy)); p.lineToPoint_((x + w, y + gy))
    p.setLineWidth_(0.5)
    p.stroke()


def bg_jarvis(x, y, w, h, t, T, d, sc):
    bg_space(x, y, w, h, t, T, d, sc)
    _grid(x, y, w, h, t, T, int(64 * max(sc, 0.25)))


def bg_nebula(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    a, b = T["accent"], T["accent2"]
    for i, (col, px_, py_, r) in enumerate(((a, 0.25, 0.3, 0.45), (b, 0.75, 0.35, 0.4), (mix(a, b, 0.5), 0.5, 0.75, 0.5),
                                            (b, 0.15, 0.8, 0.3), (a, 0.85, 0.8, 0.32))):
        cx = x + w * (px_ + 0.04 * math.sin(t * 0.07 + i))
        cy = y + h * (py_ + 0.04 * math.cos(t * 0.05 + i * 2))
        _glow(cx, cy, max(w, h) * r, col, 0.16)
    _stars(x, y, w, h, t, T, int(220 * d), 2.0)


def bg_warp(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    cx, cy = x + w / 2, y + h * 0.42
    M = math.hypot(w, h) * 0.6
    p = NSBezierPath.bezierPath()
    for u, v, z, ph in _S[:int(260 * max(d, 0.3))]:
        ang = u * math.tau
        k = (v + t * 0.18 * (0.4 + z)) % 1.0
        r1, r2 = (k ** 2) * M, (min(1, k + 0.05) ** 2) * M
        p.moveToPoint_((cx + math.cos(ang) * r1, cy + math.sin(ang) * r1))
        p.lineToPoint_((cx + math.cos(ang) * r2, cy + math.sin(ang) * r2))
    p.setLineWidth_(1.0 * sc + 0.3)
    C(mix((1, 1, 1), T["accent"], 0.4), 0.35).set()
    p.stroke()


def bg_aurora(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.6)
    for i, col in enumerate((T["accent"], T["accent2"], mix(T["accent"], T["accent2"], 0.5))):
        p = NSBezierPath.bezierPath()
        n = 40
        for k in range(n + 1):
            xx = x + w * k / n
            yy = y + h * (0.22 + 0.06 * i) + math.sin(k * 0.35 + t * 0.4 + i * 1.7) * h * 0.06 \
                + math.sin(k * 0.13 - t * 0.25 + i) * h * 0.04
            (p.moveToPoint_ if k == 0 else p.lineToPoint_)((xx, yy))
        for lw, al in ((60 * sc + 8, 0.035), (24 * sc + 4, 0.07), (4 * sc + 1, 0.22)):
            p.setLineWidth_(lw)
            C(col, al).set()
            p.stroke()
    _stars(x, y, w, h, t, T, int(120 * d), 1.0)


def bg_rain(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    col = T["accent"]
    for u, v, z, ph in _S[:int(90 * max(d, 0.3))]:
        cx = x + u * w
        L = h * (0.08 + 0.12 * z)
        head = y + ((v + t * (0.08 + 0.12 * z)) % 1.25) * h
        for s in range(4):
            a0 = head - L * s / 4
            C(col, (0.28 - s * 0.06) * (0.5 + z)).set()
            NSBezierPath.fillRect_(NSMakeRect(cx, a0 - L / 4, 1.2 * sc + 0.4, L / 4))
        C(mix(col, (1, 1, 1), 0.6), 0.6 * (0.4 + z)).set()
        NSBezierPath.fillRect_(NSMakeRect(cx - 0.4, head - 2, 2 * sc + 0.6, 3 * sc + 1))


def _hexpath(cx, cy, s):
    p = NSBezierPath.bezierPath()
    for k in range(6):
        a = math.pi / 6 + k * math.pi / 3
        (p.moveToPoint_ if k == 0 else p.lineToPoint_)((cx + math.cos(a) * s, cy + math.sin(a) * s))
    p.closePath()
    return p


def _hexcells(x, y, w, h, s):
    hw, hh = s * math.sqrt(3), s * 1.5
    cells, row, yy = [], 0, y
    while yy < y + h + s:
        xx = x + (hw / 2 if row % 2 else 0)
        while xx < x + w + hw:
            cells.append((xx, yy))
            xx += hw
        yy += hh
        row += 1
    return cells


def bg_hex(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    s = 34 * sc + 6
    cells = _hexcells(x, y, w, h, s)
    p = NSBezierPath.bezierPath()
    for cx, cy in cells:
        p.appendBezierPath_(_hexpath(cx, cy, s * 0.92))
    p.setLineWidth_(0.7)
    C(T["accent"], 0.06).set()
    p.stroke()
    rr = random.Random(int(t * 0.8))
    al = math.sin(((t * 0.8) % 1.0) * math.pi) * 0.16
    C(T["accent"], al).set()
    for _ in range(int(14 * max(d, 0.3))):
        cx, cy = cells[rr.randrange(len(cells))]
        _hexpath(cx, cy, s * 0.92).fill()


def bg_radar(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    cx, cy = x + w / 2, y + h * 0.43
    M = math.hypot(w, h) * 0.55
    for i in range(1, 9):
        _circle(cx, cy, M * i / 8, 0.6, T["accent"], 0.06)
    ang = (t * 0.6) % math.tau
    for k in range(18):
        a0 = ang - k * 0.03
        wedge = NSBezierPath.bezierPath()
        wedge.moveToPoint_((cx, cy))
        wedge.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_(
            (cx, cy), M, math.degrees(a0 - 0.03), math.degrees(a0), False)
        wedge.closePath()
        C(T["accent"], 0.045 * (1 - k / 18)).set()
        wedge.fill()
    for u, v, z, ph in _S[:int(14 * max(d, 0.3))]:
        ba = u * math.tau
        since = (ang - ba) % math.tau
        if since < 1.6:
            r = M * (0.15 + 0.8 * v)
            s = 4 * sc + 1.5
            C(T["accent"], 0.6 * (1 - since / 1.6)).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx + math.cos(ba) * r - s / 2, cy + math.sin(ba) * r - s / 2, s, s)).fill()


def bg_waves(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    for i in range(7):
        col = T["accent"] if i % 2 == 0 else T["accent2"]
        p = NSBezierPath.bezierPath()
        n = 80
        base = y + h * (0.62 + i * 0.05)
        amp = h * (0.02 + 0.012 * i)
        for k in range(n + 1):
            xx = x + w * k / n
            yy = base + math.sin(k * 0.16 + t * (0.6 + i * 0.12) + i) * amp * math.sin(k / n * math.pi)
            (p.moveToPoint_ if k == 0 else p.lineToPoint_)((xx, yy))
        p.setLineWidth_(1.0 * sc + 0.3)
        C(col, 0.10 + 0.03 * (7 - i)).set()
        p.stroke()
    _stars(x, y, w, h * 0.55, t, T, int(80 * d), 1.5)


def bg_plexus(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    pts = [(x + (w * (u + 0.03 * math.sin(t * 0.3 * (0.5 + z) + ph * 6))) % w,
            y + h * (v + 0.03 * math.cos(t * 0.25 * (0.5 + z) + ph * 5))) for u, v, z, ph in _S[:int(60 * max(d, 0.3))]]
    lim = max(w, h) * 0.14
    p = NSBezierPath.bezierPath()
    for i in range(len(pts)):
        for j in range(i + 1, len(pts)):
            dx, dy = pts[i][0] - pts[j][0], pts[i][1] - pts[j][1]
            if dx * dx + dy * dy < lim * lim:
                p.moveToPoint_(pts[i]); p.lineToPoint_(pts[j])
    p.setLineWidth_(0.6)
    C(T["accent"], 0.10).set()
    p.stroke()
    C(T["accent"], 0.55).set()
    s = 3 * sc + 1
    for px_, py_ in pts:
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(px_ - s / 2, py_ - s / 2, s, s)).fill()


def bg_circuit(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T)
    step = 80 * sc + 10
    _grid(x, y, w, h, 0, T, int(step))
    for u, v, z, ph in _S[:int(22 * max(d, 0.4))]:
        sp = 0.05 + 0.08 * ph
        if z > 0.5:
            yy = y + round(v * h / step) * step
            xx = x + ((u + t * sp) % 1.0) * w
            for k in range(6):
                C(T["accent"], 0.5 * (1 - k / 6)).set()
                NSBezierPath.fillRect_(NSMakeRect(xx - k * 7 * sc, yy - 1, 6 * sc, 2))
        else:
            xx = x + round(u * w / step) * step
            yy = y + ((v + t * sp) % 1.0) * h
            for k in range(6):
                C(T["accent2"], 0.5 * (1 - k / 6)).set()
                NSBezierPath.fillRect_(NSMakeRect(xx - 1, yy - k * 7 * sc, 2, 6 * sc))


def bg_synth(x, y, w, h, t, T, d, sc):
    g = NSGradient.alloc().initWithColors_([C((0.01, 0.01, 0.03), 1), C(mix(BG, T["accent2"], 0.18), 1),
                                            C(mix(BG, T["accent"], 0.10), 1)])
    g.drawInRect_angle_(NSMakeRect(x, y, w, h), 90)
    hz = y + h * 0.66
    C(T["accent"], 0.35).set()
    NSBezierPath.fillRect_(NSMakeRect(x, hz, w, 1.5))
    hg = NSGradient.alloc().initWithColors_([C(T["accent"], 0.0), C(T["accent"], 0.12)])
    hg.drawInRect_angle_(NSMakeRect(x, hz - h * 0.12, w, h * 0.12), 90)
    p = NSBezierPath.bezierPath()
    cx = x + w / 2
    for k in range(-14, 15):
        p.moveToPoint_((cx + k * w * 0.02, hz)); p.lineToPoint_((cx + k * w * 0.16, y + h))
    off = (t * 0.25) % 1.0
    for i in range(12):
        yy = hz + (y + h - hz) * ((i + off) / 12) ** 2
        p.moveToPoint_((x, yy)); p.lineToPoint_((x + w, yy))
    p.setLineWidth_(0.8)
    C(T["accent"], 0.22).set()
    p.stroke()
    _stars(x, y, w, h * 0.6, t, T, int(100 * d), 1.0)


# ================================================================== 50+ more backgrounds
def _pts_path(pts, close=False):
    p = NSBezierPath.bezierPath()
    for i, pt in enumerate(pts):
        (p.moveToPoint_ if i == 0 else p.lineToPoint_)(pt)
    if close:
        p.closePath()
    return p


def _stroke(p, lw, col, al):
    p.setLineWidth_(lw)
    C(col, al).set()
    p.stroke()


def _fill(p, col, al):
    C(col, al).set()
    p.fill()


def _oval(cx, cy, rx, ry=None):
    ry = rx if ry is None else ry
    return NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - rx, cy - ry, 2 * rx, 2 * ry))


def _ell(cx, cy, rx, ry, rot, n=72):
    cr, sr = math.cos(rot), math.sin(rot)
    pts = []
    for k in range(n + 1):
        a = k * math.tau / n
        ex, ey = math.cos(a) * rx, math.sin(a) * ry
        pts.append((cx + ex * cr - ey * sr, cy + ex * sr + ey * cr))
    return pts


def _sz(w, k=1.0):
    return k * (w / 1400 + 0.3)


def _ctr(x, y, w, h):
    return x + w / 2, y + h * 0.43


def _vgrad(x, y, w, h, cols):
    NSGradient.alloc().initWithColors_([C(c, a) for c, a in cols]).drawInRect_angle_(NSMakeRect(x, y, w, h), 90)


def bg_lava(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for i, (u, v, z, ph) in enumerate(_S[:8]):
        cx = x + w * (0.12 + 0.76 * u + 0.05 * math.sin(t * 0.08 + ph * 6))
        cy = y + h * (((v - t * 0.012 * (0.5 + z)) % 1.3) - 0.15)
        _glow(cx, cy, max(w, h) * (0.12 + 0.12 * z), T["accent"] if i % 2 else T["accent2"], 0.15)


def bg_silk(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for i in range(5):
        col = mix(T["accent"], T["accent2"], i / 4)
        top, bot = [], []
        for k in range(61):
            xx = x + w * k / 60
            c = y + h * (0.35 + 0.08 * i) + math.sin(k * 0.09 + t * 0.15 + i * 1.3) * h * 0.09
            th = h * (0.03 + 0.02 * math.sin(k * 0.05 - t * 0.1 + i))
            top.append((xx, c - th)); bot.append((xx, c + th))
        _fill(_pts_path(top + bot[::-1], True), col, 0.05)
        _stroke(_pts_path(top), 0.6, col, 0.12)


def bg_curtain(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.3, 0.05)
    n = 110
    for k in range(n):
        f = k / n
        xx = x + w * f + math.sin(t * 0.2 + f * 9) * w * 0.01
        top = y + h * (0.06 + 0.05 * math.sin(f * 7 + t * 0.15))
        L = h * (0.25 + 0.15 * math.sin(f * 13 - t * 0.3) ** 2)
        al = 0.03 + 0.06 * max(0, math.sin(f * 11 + t * 0.4)) ** 2
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((xx, top)); p.lineToPoint_((xx, top + L))
        _stroke(p, w / n * 0.9, mix(T["accent"], T["accent2"], 0.5 + 0.5 * math.sin(f * 4 + t * 0.1)), al)
    _stars(x, y + h * 0.4, w, h * 0.6, t, T, int(80 * d), 1.0)


def bg_ocean(x, y, w, h, t, T, d, sc):
    _vgrad(x, y, w, h, [(mix((0.005, 0.01, 0.02), T["accent"], 0.0), 1), (mix(BG, T["accent"], 0.06), 1),
                        (mix(BG, T["accent"], 0.18), 1)])
    for i in range(7):
        sx = x + w * (0.1 + 0.13 * i) + math.sin(t * 0.2 + i) * w * 0.03
        p = _pts_path([(sx - w * 0.02, y), (sx + w * 0.02, y), (sx + w * 0.09 + w * 0.05 * math.sin(i), y + h),
                       (sx - w * 0.05, y + h)], True)
        _fill(p, mix(T["accent"], (1, 1, 1), 0.4), 0.025 * (0.6 + 0.4 * math.sin(t * 0.5 + i * 2)))
    for u, v, z, ph in _S[:int(60 * d)]:
        cx = x + ((u + 0.01 * math.sin(t * 0.5 + ph * 7)) % 1) * w
        cy = y + ((v - t * 0.008 * (0.3 + z)) % 1) * h
        _fill(_oval(cx, cy, _sz(w, 0.6 + z)), mix(T["accent"], (1, 1, 1), 0.5), 0.15 + 0.2 * z)


def bg_godrays(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.1, 0.06)
    sx, sy = x + w / 2, y - h * 0.15
    for i in range(14):
        a = math.pi / 2 + (i - 6.5) * 0.11 + 0.05 * math.sin(t * 0.15 + i)
        wd = 0.025 + 0.015 * math.sin(i * 2.3)
        L = h * 1.5
        p = _pts_path([(sx, sy), (sx + math.cos(a - wd) * L, sy + math.sin(a - wd) * L),
                       (sx + math.cos(a + wd) * L, sy + math.sin(a + wd) * L)], True)
        _fill(p, mix(T["accent"], (1, 1, 1), 0.3), 0.03 * (0.5 + 0.5 * math.sin(t * 0.3 + i * 1.7)))
    _stars(x, y, w, h, t, T, int(60 * d), 1.0)


def bg_spotlight(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.5, 0.04)
    for k, (bx, col) in enumerate(((x + w * 0.15, T["accent"]), (x + w * 0.85, T["accent2"]))):
        a = -math.pi / 2 + (0.35 if k == 0 else -0.35) + 0.3 * math.sin(t * 0.25 + k * 2)
        for wd, al in ((0.12, 0.025), (0.06, 0.035), (0.025, 0.05)):
            L = h * 1.4
            p = _pts_path([(bx, y + h), (bx + math.cos(a - wd) * L, y + h + math.sin(a - wd) * L),
                           (bx + math.cos(a + wd) * L, y + h + math.sin(a + wd) * L)], True)
            _fill(p, col, al)


def bg_sunrise(x, y, w, h, t, T, d, sc):
    _vgrad(x, y, w, h, [((0.008, 0.009, 0.016), 1), (mix(BG, T["accent2"], 0.08), 1), (mix(BG, T["accent"], 0.25), 1)])
    cx, cy = x + w / 2, y + h * 0.98
    p = NSBezierPath.bezierPath()
    for i in range(24):
        a = math.pi + (i + 0.5) * math.pi / 24 + math.sin(t * 0.05) * 0.03
        p.moveToPoint_((cx, cy)); p.lineToPoint_((cx + math.cos(a) * w, cy + math.sin(a) * w))
    _stroke(p, 1.0, T["accent"], 0.05)
    _glow(cx, cy, w * 0.35 * (1 + 0.04 * math.sin(t * 0.4)), mix(T["accent"], (1, 1, 1), 0.3), 0.3)
    _stars(x, y, w, h * 0.5, t, T, int(60 * d), 1.0)


def bg_blackhole(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.03)
    _stars(x, y, w, h, t * 0.3, T, int(90 * d), 1.0, sl=200)
    cx, cy = _ctr(x, y, w, h)
    M = min(w, h) * 0.55
    for i, (u, v, z, ph) in enumerate(_S[:int(320 * max(d, 0.3))]):
        r = M * (0.28 + 0.72 * u ** 1.4)
        a = ph * math.tau + t * 0.6 * (0.3 / (r / M)) ** 1.5
        px_, py_ = cx + math.cos(a) * r, cy + math.sin(a) * r * 0.26
        col = mix(mix(T["accent"], (1, 1, 1), 0.6), T["accent2"], u)
        _fill(_oval(px_, py_, _sz(w, 0.5 + z)), col, 0.15 + 0.5 * (1 - u))
    for rr, al in ((0.30, 0.25), (0.33, 0.08)):
        _stroke(_oval(cx, cy, M * rr), 2 * sc + 0.6, mix(T["accent"], (1, 1, 1), 0.4), al)


def bg_saturn(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _stars(x, y, w, h, t, T, int(110 * d), 1.0)
    cx, cy = _ctr(x, y, w, h)
    rot = math.radians(-14)
    for k in range(9):
        rx = min(w, h) * (0.42 + 0.035 * k)
        _stroke(_pts_path(_ell(cx, cy, rx, rx * 0.22, rot)), (2.5 if k % 3 == 0 else 1.0) * (sc + 0.3),
                mix(T["accent"], T["accent2"], k / 8), 0.06 + 0.05 * (k % 3 == 0))
    for i, (u, v, z, ph) in enumerate(_S[:40]):
        rx = min(w, h) * (0.42 + 0.3 * u)
        a = ph * math.tau + t * 0.08 * (0.6 / (u + 0.4))
        ex, ey = math.cos(a) * rx, math.sin(a) * rx * 0.22
        _fill(_oval(cx + ex * math.cos(rot) - ey * math.sin(rot), cy + ex * math.sin(rot) + ey * math.cos(rot),
                    _sz(w, 0.8 + z)), T["accent"], 0.5)


def bg_solar(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _stars(x, y, w, h, t * 0.3, T, int(70 * d), 0.5)
    cx, cy = _ctr(x, y, w, h)
    M = math.hypot(w, h) * 0.5
    for k in range(7):
        f = 0.2 + 0.12 * k
        r = M * f
        _stroke(_oval(cx, cy, r), 0.6, T["accent"], 0.05)
        a = k * 1.9 + t * 0.25 / (f ** 1.5) * 0.3
        s = _sz(w, 2 + (k * 7 % 5))
        col = T["accent"] if k % 2 else T["accent2"]
        _glow(cx + math.cos(a) * r, cy + math.sin(a) * r, s * 4, col, 0.15)
        _fill(_oval(cx + math.cos(a) * r, cy + math.sin(a) * r, s), col, 0.8)


def bg_pulsar(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _stars(x, y, w, h, t, T, int(110 * d), 1.0)
    cx, cy = _ctr(x, y, w, h)
    L = math.hypot(w, h)
    for side in (0, math.pi):
        a = t * 0.35 + side
        for wd, al in ((0.10, 0.02), (0.05, 0.035), (0.018, 0.06)):
            _fill(_pts_path([(cx, cy), (cx + math.cos(a - wd) * L, cy + math.sin(a - wd) * L),
                             (cx + math.cos(a + wd) * L, cy + math.sin(a + wd) * L)], True), T["accent"], al)


def bg_tunnel(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.04)
    cx, cy = _ctr(x, y, w, h)
    M = math.hypot(w, h) * 0.6
    for k in range(16):
        f = ((k + t * 0.35) % 16) / 16
        _stroke(_oval(cx, cy, M * f * f), 0.5 + 2 * f * (sc + 0.3), mix(T["accent"], T["accent2"], f), 0.14 * f)


def bg_squares(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.04)
    cx, cy = _ctr(x, y, w, h)
    M = math.hypot(w, h) * 0.6
    for k in range(14):
        f = ((k + t * 0.3) % 14) / 14
        r = M * f * f
        rot = f * 1.4 + t * 0.05
        pts = [(cx + math.cos(rot + q * math.pi / 2) * r, cy + math.sin(rot + q * math.pi / 2) * r) for q in range(4)]
        _stroke(_pts_path(pts, True), 0.5 + 1.5 * f * (sc + 0.3), mix(T["accent"], T["accent2"], f), 0.13 * f)


def bg_vortex(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    cx, cy = _ctr(x, y, w, h)
    M = math.hypot(w, h) * 0.55
    for u, v, z, ph in _S[:int(300 * max(d, 0.3))]:
        f = 1 - ((v + t * 0.03 * (0.5 + z)) % 1.0)
        r = M * (0.06 + 0.94 * f)
        a = u * math.tau + t * 0.15 + 2.2 / (f + 0.15)
        _fill(_oval(cx + math.cos(a) * r, cy + math.sin(a) * r * 0.8, _sz(w, 0.5 + 1.2 * z)),
              mix(T["accent"], T["accent2"], f), 0.12 + 0.4 * (1 - f))


def _bucketed(paths_by_level, levels, col):
    for i, p in enumerate(paths_by_level):
        _fill(p, col, levels[i])


def bg_dotgrid(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    step = 26 * max(sc, 0.25) + 4
    cx, cy = _ctr(x, y, w, h)
    lv = [0.05, 0.12, 0.22, 0.4]
    ps = [NSBezierPath.bezierPath() for _ in lv]
    s = _sz(w, 0.9)
    yy = y + step / 2
    while yy < y + h:
        xx = x + step / 2
        while xx < x + w:
            q = 0.5 + 0.5 * math.sin(math.hypot(xx - cx, yy - cy) / (step * 3) - t * 1.4)
            ps[min(3, int(q ** 2 * 4))].appendBezierPathWithOvalInRect_(NSMakeRect(xx - s, yy - s, 2 * s, 2 * s))
            xx += step
        yy += step
    _bucketed(ps, lv, T["accent"])


def bg_dotwave(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    hz = y + h * 0.55
    lv = [0.06, 0.14, 0.26, 0.45]
    ps = [NSBezierPath.bezierPath() for _ in lv]
    rows, cols = 16, 56
    for r in range(rows):
        f = (r + 1) / rows
        yb = hz + (y + h - hz) * f ** 1.6
        for c in range(cols):
            u = c / (cols - 1) - 0.5
            xx = x + w / 2 + u * w * (0.6 + 1.2 * f)
            yy = yb - math.sin(c * 0.35 + t * 1.2 + r * 0.5) * h * 0.02 * f
            s = _sz(w, 0.5 + 1.4 * f)
            ps[min(3, int(f * 4))].appendBezierPathWithOvalInRect_(NSMakeRect(xx - s, yy - s, 2 * s, 2 * s))
    _bucketed(ps, lv, T["accent"])
    _stars(x, y, w, h * 0.5, t, T, int(70 * d), 1.0)


def bg_topo(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    cx, cy = x + w * 0.62, y + h * 0.55
    M = math.hypot(w, h) * 0.55
    for k in range(1, 16):
        b = M * k / 15
        pts = []
        for i in range(91):
            a = i * math.tau / 90
            r = b * (1 + 0.12 * math.sin(3 * a + t * 0.08 + k * 0.4) + 0.07 * math.sin(5 * a - t * 0.06 + k * 0.2))
            pts.append((cx + math.cos(a) * r, cy + math.sin(a) * r * 0.8))
        _stroke(_pts_path(pts, True), 0.7 if k % 5 else 1.3, T["accent"], 0.07 if k % 5 else 0.12)


def bg_terrain(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.3, 0.06)
    hz = y + h * 0.58
    for r in range(22, 0, -1):
        f = r / 22
        z = 1 / (f + 0.05)
        yb = hz + (y + h - hz) * (1 - f) ** 1.7
        pts = []
        for c in range(61):
            u = c / 60 - 0.5
            ht = (math.sin(u * 9 + r * 0.7 + t * 0.3) + 0.6 * math.sin(u * 17 - r * 0.4) + 0.4 * math.sin(u * 31 + t * 0.2)) * 0.5 + 0.5
            pts.append((x + w / 2 + u * w * (0.9 + 2.2 * (1 - f)), yb - ht * h * 0.07 * (1 - f * 0.6) * (1 + abs(u) * 2)))
        _stroke(_pts_path(pts), 0.8, mix(T["accent"], T["accent2"], f), 0.05 + 0.18 * (1 - f))
    _stars(x, y, w, h * 0.5, t, T, int(80 * d), 1.0)


def bg_equalizer(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    n = 72
    bw = w / n
    for i in range(n):
        q = abs(math.sin(i * 0.7 + t * 1.6) * math.sin(i * 0.23 - t * 0.9)) * 0.7 + 0.3 * abs(math.sin(i * 0.1 + t * 0.5))
        bh = h * 0.14 * q
        col = mix(T["accent"], T["accent2"], i / n)
        _fill(NSBezierPath.bezierPathWithRect_(NSMakeRect(x + i * bw + bw * 0.2, y + h - bh, bw * 0.6, bh)), col, 0.10)
        _fill(NSBezierPath.bezierPathWithRect_(NSMakeRect(x + i * bw + bw * 0.2, y + h - bh - 3 * sc - 1, bw * 0.6, 2 * sc + 1)), col, 0.35)
    _stars(x, y, w, h * 0.7, t, T, int(80 * d), 1.0)


def bg_ecg(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _grid(x, y, w, h, 0, T, int(48 * max(sc, 0.25)))
    base = y + h * 0.82
    per = w * 0.28
    head = (t * w * 0.12) % w
    pts = []
    for k in range(241):
        xx = w * k / 240
        ph = ((xx - t * w * 0.05) % per) / per
        v = 0
        if 0.40 < ph < 0.44:
            v = -(ph - 0.40) / 0.04
        elif 0.44 < ph < 0.48:
            v = -1 + (ph - 0.44) / 0.04 * 2.4
        elif 0.48 < ph < 0.52:
            v = 1.4 - (ph - 0.48) / 0.04 * 1.4
        elif 0.6 < ph < 0.7:
            v = -0.2 * math.sin((ph - 0.6) / 0.1 * math.pi)
        pts.append((x + xx, base + v * h * 0.06))
    p = _pts_path(pts)
    _stroke(p, 6 * sc + 2, T["accent"], 0.05)
    _stroke(p, 1.2 * sc + 0.5, T["accent"], 0.35)
    del head


def _walk(n, seed=5):
    rr = random.Random(seed)
    c, out = 100.0, []
    for _ in range(n):
        o = c
        c = o + rr.gauss(0.15, 1.6)
        hi, lo = max(o, c) + rr.random() * 1.2, min(o, c) - rr.random() * 1.2
        out.append((o, hi, lo, c))
    return out


_WALK = _walk(400)


def bg_chart(x, y, w, h, t, T, d, sc):
    """A faint candlestick chart drifting by behind everything."""
    _base(x, y, w, h, T, k=0.05)
    n = 70
    cw = w / n
    off = t * 0.6
    i0 = int(off) % (len(_WALK) - n - 1)
    seg = _WALK[i0:i0 + n + 1]
    lo = min(c[2] for c in seg)
    hi = max(c[1] for c in seg)
    sy = lambda v: y + h * 0.88 - (v - lo) / (hi - lo + 1e-9) * h * 0.55
    frac = off % 1.0
    ma = []
    for k, (o, hh, ll, c) in enumerate(seg):
        xx = x + (k - frac) * cw
        up = c >= o
        col = T["accent"] if up else T["accent2"]
        wick = NSBezierPath.bezierPath()
        wick.moveToPoint_((xx + cw / 2, sy(hh))); wick.lineToPoint_((xx + cw / 2, sy(ll)))
        _stroke(wick, 0.8, col, 0.14)
        top, bot = sy(max(o, c)), sy(min(o, c))
        _fill(NSBezierPath.bezierPathWithRect_(NSMakeRect(xx + cw * 0.2, top, cw * 0.6, max(1, bot - top))), col, 0.12)
        ma.append((xx + cw / 2, sy(sum(s[3] for s in seg[max(0, k - 8):k + 1]) / len(seg[max(0, k - 8):k + 1]))))
    _stroke(_pts_path(ma), 1.2 * sc + 0.4, mix(T["accent"], (1, 1, 1), 0.4), 0.18)


def bg_candles(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for i, (u, v, z, ph) in enumerate(_S[:int(36 * max(d, 0.3))]):
        cx = x + u * w
        cy = y + ((v - t * 0.01 * (0.4 + z)) % 1.1 - 0.05) * h
        s = _sz(w, 3 + 5 * z)
        up = i % 3 != 0
        col = T["accent"] if up else T["accent2"]
        al = 0.10 + 0.2 * z
        wick = NSBezierPath.bezierPath()
        wick.moveToPoint_((cx, cy - s * 2)); wick.lineToPoint_((cx, cy + s * 2))
        _stroke(wick, 0.8, col, al)
        _fill(NSBezierPath.bezierPathWithRect_(NSMakeRect(cx - s * 0.5, cy - s, s, s * 2 * (0.6 + 0.4 * ph))), col, al)


def bg_bits(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    step = 18 * max(sc, 0.25) + 3
    cols, rows = int(w / step), int(h / step)
    rr = random.Random(int(t * 2))
    p1, p2 = NSBezierPath.bezierPath(), NSBezierPath.bezierPath()
    s = step * 0.32
    for _ in range(int(260 * max(d, 0.3))):
        c, r = rr.randrange(cols), rr.randrange(rows)
        (p1 if rr.random() < 0.8 else p2).appendBezierPathWithRect_(NSMakeRect(x + c * step, y + r * step, s, s))
    _fill(p1, T["accent"], 0.10)
    _fill(p2, mix(T["accent"], (1, 1, 1), 0.5), 0.35)


def bg_snow(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.3, 0.06)
    col = mix((1, 1, 1), T["accent"], 0.2)
    for u, v, z, ph in _S[:int(170 * max(d, 0.3))]:
        cx = x + ((u + 0.02 * math.sin(t * 0.6 * (0.5 + z) + ph * 9)) % 1.0) * w
        cy = y + ((v + t * 0.02 * (0.3 + z)) % 1.0) * h
        _fill(_oval(cx, cy, _sz(w, 0.6 + 1.6 * z)), col, 0.2 + 0.5 * z)


def bg_glassrain(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    p = NSBezierPath.bezierPath()
    for u, v, z, ph in _S[:int(140 * max(d, 0.3))]:
        cx = x + u * w
        cy = y + ((v + t * (0.25 + 0.35 * z)) % 1.1 - 0.05) * h
        L = h * (0.02 + 0.04 * z)
        p.moveToPoint_((cx, cy)); p.lineToPoint_((cx - L * 0.12, cy - L))
    _stroke(p, 0.8 * sc + 0.4, mix(T["accent"], (1, 1, 1), 0.5), 0.18)
    for u, v, z, ph in _S[300:300 + int(40 * d)]:
        _fill(_oval(x + u * w, y + v * h, _sz(w, 1 + 2 * z)), mix(T["accent"], (1, 1, 1), 0.6), 0.10)


def bg_bubbles(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.7, 0.07)
    for u, v, z, ph in _S[:int(40 * max(d, 0.3))]:
        R = _sz(w, 3 + 12 * z)
        cx = x + ((u + 0.015 * math.sin(t * 0.8 + ph * 9)) % 1.0) * w
        cy = y + ((v - t * 0.03 * (0.3 + z)) % 1.1 - 0.05) * h
        _stroke(_oval(cx, cy, R), 0.8, mix(T["accent"], (1, 1, 1), 0.4), 0.18 + 0.15 * z)
        _fill(_oval(cx - R * 0.35, cy - R * 0.35, R * 0.18), (1, 1, 1), 0.35)


def bg_embers(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.95, 0.10)
    for i, (u, v, z, ph) in enumerate(_S[:int(70 * max(d, 0.3))]):
        cx = x + ((u + 0.03 * math.sin(t * 0.7 * (0.5 + z) + ph * 6)) % 1.0) * w
        cy = y + ((v - t * 0.04 * (0.4 + z)) % 1.0) * h
        fl = 0.5 + 0.5 * math.sin(t * 5 * (0.5 + z) + ph * 20)
        col = mix(T["accent2"], T["accent"], ph)
        _glow(cx, cy, _sz(w, 6 + 6 * z), col, 0.12 * fl)
        _fill(_oval(cx, cy, _sz(w, 0.6 + 0.8 * z)), mix(col, (1, 1, 1), 0.5), 0.3 + 0.5 * fl)


def bg_sparkle(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.06)
    _stars(x, y, w, h, t, T, int(60 * d), 1.0, sl=200)
    for u, v, z, ph in _S[:int(34 * max(d, 0.3))]:
        q = max(0.0, math.sin(t * (0.6 + z) + ph * 13)) ** 3
        if q < 0.02:
            continue
        cx, cy = x + u * w, y + v * h
        L = _sz(w, 4 + 10 * z) * q
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((cx - L, cy)); p.lineToPoint_((cx + L, cy))
        p.moveToPoint_((cx, cy - L)); p.lineToPoint_((cx, cy + L))
        _stroke(p, 0.9, mix(T["accent"], (1, 1, 1), 0.6), 0.6 * q)
        _glow(cx, cy, L * 1.2, T["accent"], 0.2 * q)


def bg_diamonds(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for i, (u, v, z, ph) in enumerate(_S[:int(26 * max(d, 0.3))]):
        cx = x + ((u + t * 0.004 * (z - 0.5)) % 1.0) * w
        cy = y + ((v - t * 0.006 * (0.3 + z)) % 1.1 - 0.05) * h
        r = _sz(w, 6 + 18 * z)
        rot = t * 0.2 * (z - 0.5) + ph * 6
        pts = [(cx + math.cos(rot + q * math.pi / 2) * r, cy + math.sin(rot + q * math.pi / 2) * r) for q in range(4)]
        _stroke(_pts_path(pts, True), 0.8, T["accent"] if i % 2 else T["accent2"], 0.12 + 0.15 * z)


_TRI = None


def bg_lowpoly(x, y, w, h, t, T, d, sc):
    global _TRI
    if _TRI is None:
        rr = random.Random(3)
        nx, ny = 13, 9
        P = [[(i / (nx - 1) + (rr.random() - 0.5) * 0.06 * (0 < i < nx - 1), j / (ny - 1) + (rr.random() - 0.5) * 0.08 * (0 < j < ny - 1))
              for i in range(nx)] for j in range(ny)]
        _TRI = []
        for j in range(ny - 1):
            for i in range(nx - 1):
                a, b, c, e = P[j][i], P[j][i + 1], P[j + 1][i], P[j + 1][i + 1]
                _TRI += [(a, b, c), (b, e, c)]
    _base(x, y, w, h, T, k=0.04)
    for n, tri in enumerate(_TRI):
        q = 0.5 + 0.5 * math.sin(t * 0.3 + n * 0.37)
        cy_ = sum(p[1] for p in tri) / 3
        p = _pts_path([(x + px_ * w, y + py_ * h) for px_, py_ in tri], True)
        _fill(p, mix(T["accent"], T["accent2"], cy_), 0.015 + 0.05 * q)
        _stroke(p, 0.5, T["accent"], 0.04)


def bg_honeycomb(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    s = 30 * max(sc, 0.2) + 4
    cx, cy = _ctr(x, y, w, h)
    lines = NSBezierPath.bezierPath()
    lv = [0.02, 0.06, 0.12]
    ps = [NSBezierPath.bezierPath() for _ in lv]
    for hx, hy in _hexcells(x, y, w, h, s):
        hp = _hexpath(hx, hy, s * 0.9)
        lines.appendBezierPath_(hp)
        q = 0.5 + 0.5 * math.sin(math.hypot(hx - cx, hy - cy) / (s * 3) - t * 1.2)
        if q > 0.55:
            ps[min(2, int((q - 0.55) / 0.45 * 3))].appendBezierPath_(hp)
    _stroke(lines, 0.6, T["accent"], 0.07)
    _bucketed(ps, lv, T["accent"])


def bg_ripples(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    cx, cy = _ctr(x, y, w, h)
    M = math.hypot(w, h) * 0.6
    for k in range(12):
        f = ((k + t * 0.25) % 12) / 12
        _stroke(_oval(cx, cy, M * f, M * f * 0.92), 1.2, mix(T["accent"], T["accent2"], f), 0.14 * (1 - f) ** 1.2)


def bg_raindrops(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for lane in range(int(12 * max(d, 0.4))):
        per = 3.0 + lane % 4
        k = int((t + lane * 0.77) / per)
        f = ((t + lane * 0.77) % per) / per
        rr = random.Random(lane * 131 + k)
        cx, cy = x + rr.random() * w, y + rr.random() * h
        R = _sz(w, 60) * f
        for q in (1.0, 0.65):
            _stroke(_oval(cx, cy, R * q, R * q * 0.45), 1.0, T["accent"], 0.25 * (1 - f) ** 1.5)


def bg_moire(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    M = math.hypot(w, h) * 0.6
    for k, col in enumerate((T["accent"], T["accent2"])):
        cx = x + w / 2 + math.cos(t * 0.1 + k * math.pi) * w * 0.08
        cy = y + h * 0.45 + math.sin(t * 0.13 + k * math.pi) * h * 0.08
        p = NSBezierPath.bezierPath()
        for i in range(1, 34):
            p.appendBezierPath_(_oval(cx, cy, M * i / 33))
        _stroke(p, 0.7, col, 0.06)


def bg_hypno(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    cx, cy = _ctr(x, y, w, h)
    M = math.hypot(w, h) * 0.6
    for arm in range(6):
        pts = []
        for k in range(120):
            f = k / 119
            a = arm * math.tau / 6 + f * 9 + t * 0.12
            pts.append((cx + math.cos(a) * M * f, cy + math.sin(a) * M * f))
        _stroke(_pts_path(pts), 1.0, mix(T["accent"], T["accent2"], arm / 5), 0.06)


def bg_flow(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    stepL = max(w, h) * 0.012
    for i, (u, v, z, ph) in enumerate(_S[:int(130 * max(d, 0.3))]):
        px_, py_ = x + u * w, y + v * h
        pts = [(px_, py_)]
        for _ in range(16):
            a = math.sin((px_ - x) / w * 5 + t * 0.12) * 2 + math.cos((py_ - y) / h * 4 - t * 0.09) * 2
            px_ += math.cos(a) * stepL
            py_ += math.sin(a) * stepL
            pts.append((px_, py_))
        _stroke(_pts_path(pts), 0.8, mix(T["accent"], T["accent2"], z), 0.09)


def bg_dna(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _stars(x, y, w, h * 0.7, t, T, int(80 * d), 1.0)
    base = y + h * 0.84
    A = h * 0.045
    n = 90
    s1, s2 = [], []
    rungs = NSBezierPath.bezierPath()
    for k in range(n + 1):
        xx = x + w * k / n
        ph = k * 0.28 - t * 0.8
        a1, a2 = base + math.sin(ph) * A, base - math.sin(ph) * A
        s1.append((xx, a1)); s2.append((xx, a2))
        if k % 2 == 0:
            rungs.moveToPoint_((xx, a1)); rungs.lineToPoint_((xx, a2))
    _stroke(rungs, 0.8, T["accent"], 0.10)
    _stroke(_pts_path(s1), 1.6 * sc + 0.5, T["accent"], 0.4)
    _stroke(_pts_path(s2), 1.6 * sc + 0.5, T["accent2"], 0.4)


def bg_globe(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _stars(x, y, w, h, t * 0.3, T, int(80 * d), 0.5)
    cx, cy = _ctr(x, y, w, h)
    R = h * 0.62
    p = NSBezierPath.bezierPath()
    for k in range(-5, 6):
        lat = k * math.pi / 12
        yy, rx = cy + math.sin(lat) * R, math.cos(lat) * R
        p.appendBezierPath_(_oval(cx, yy, rx, rx * 0.05 + 0.01))
    for k in range(12):
        lon = k * math.pi / 12 + t * 0.06
        rx = abs(math.cos(lon)) * R
        p.appendBezierPathWithOvalInRect_(NSMakeRect(cx - rx, cy - R, 2 * rx, 2 * R))
    _stroke(p, 0.6, T["accent"], 0.07)
    _stroke(_oval(cx, cy, R), 1.2, T["accent"], 0.12)


def bg_blueprint(x, y, w, h, t, T, d, sc):
    _vgrad(x, y, w, h, [(mix(BG, T["accent"], 0.10), 1), (mix(BG, T["accent"], 0.05), 1)])
    st = 20 * max(sc, 0.25) + 2
    minor, major = NSBezierPath.bezierPath(), NSBezierPath.bezierPath()
    k = 0
    gx = x
    while gx < x + w:
        (major if k % 5 == 0 else minor).moveToPoint_((gx, y)); (major if k % 5 == 0 else minor).lineToPoint_((gx, y + h))
        gx += st; k += 1
    k = 0
    gy = y
    while gy < y + h:
        (major if k % 5 == 0 else minor).moveToPoint_((x, gy)); (major if k % 5 == 0 else minor).lineToPoint_((x + w, gy))
        gy += st; k += 1
    _stroke(minor, 0.4, T["accent"], 0.04)
    _stroke(major, 0.7, T["accent"], 0.09)
    sy = y + ((t * 0.08) % 1.0) * h
    NSGradient.alloc().initWithColors_([C(T["accent"], 0.0), C(T["accent"], 0.08)]).drawInRect_angle_(
        NSMakeRect(x, sy - h * 0.08, w, h * 0.08), 90)


def bg_scanlines(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.07)
    p = NSBezierPath.bezierPath()
    st = max(2.0, 4 * max(sc, 0.5))
    yy = y
    while yy < y + h:
        p.moveToPoint_((x, yy)); p.lineToPoint_((x + w, yy))
        yy += st
    _stroke(p, 0.5, (0, 0, 0), 0.35)
    sy = y + ((t * 0.12) % 1.2 - 0.1) * h
    NSGradient.alloc().initWithColors_([C(T["accent"], 0.0), C(T["accent"], 0.07), C(T["accent"], 0.0)]).drawInRect_angle_(
        NSMakeRect(x, sy, w, h * 0.12), 90)


def bg_neonlines(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    ang = math.radians(-32)
    ca, sa = math.cos(ang), math.sin(ang)
    L = math.hypot(w, h)
    for i, (u, v, z, ph) in enumerate(_S[:int(16 * max(d, 0.4))]):
        f = (v + t * 0.06 * (0.4 + z)) % 1.6 - 0.3
        ox_, oy_ = x + u * w * 1.4 - w * 0.2, y + h * 1.1
        hx, hy = ox_ + ca * f * L, oy_ + sa * f * L
        seg = L * (0.08 + 0.12 * z)
        col = T["accent"] if i % 2 else T["accent2"]
        for s in range(6):
            q = s / 6
            p = NSBezierPath.bezierPath()
            p.moveToPoint_((hx - ca * seg * q, hy - sa * seg * q))
            p.lineToPoint_((hx - ca * seg * (q + 1 / 6), hy - sa * seg * (q + 1 / 6)))
            _stroke(p, (1.4 + 1.5 * z) * (sc + 0.3), col, 0.35 * (1 - q))


def bg_trails(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, 0.9, 0.08)
    _stars(x, y, w, h * 0.6, t, T, int(70 * d), 1.0)
    for i, (u, v, z, ph) in enumerate(_S[:int(24 * max(d, 0.4))]):
        dirn = 1 if i % 2 else -1
        yy = y + h * (0.74 + 0.22 * v)
        f = (u + t * 0.05 * (0.5 + z) * dirn) % 1.3 - 0.15
        hx = x + f * w
        L = w * (0.08 + 0.15 * z)
        col = T["accent"] if dirn > 0 else T["accent2"]
        for s in range(6):
            q = s / 6
            p = NSBezierPath.bezierPath()
            p.moveToPoint_((hx - dirn * L * q, yy)); p.lineToPoint_((hx - dirn * L * (q + 1 / 6), yy))
            _stroke(p, (1 + 1.5 * z) * (sc + 0.3), col, 0.4 * (1 - q))


_CITY = None


def bg_city(x, y, w, h, t, T, d, sc):
    global _CITY
    if _CITY is None:
        rr = random.Random(9)
        _CITY, u = [], 0.0
        while u < 1.0:
            bw = 0.02 + rr.random() * 0.045
            bh = 0.08 + rr.random() ** 2 * 0.24
            wins = [(rr.random(), rr.random(), rr.random()) for _ in range(int(bw * bh * 900))]
            _CITY.append((u, bw, bh, wins))
            u += bw + 0.002
    _vgrad(x, y, w, h, [((0.008, 0.009, 0.016), 1), (BG, 1), (mix(BG, T["accent"], 0.12), 1)])
    _stars(x, y, w, h * 0.6, t, T, int(90 * d), 0.8)
    _glow(x + w / 2, y + h, w * 0.5, T["accent"], 0.10)
    for u, bw, bh, wins in _CITY:
        bx, by, ww, hh = x + u * w, y + h * (1 - bh), bw * w, bh * h
        _fill(NSBezierPath.bezierPathWithRect_(NSMakeRect(bx, by, ww, hh)), (0.012, 0.014, 0.02), 1.0)
        _fill(NSBezierPath.bezierPathWithRect_(NSMakeRect(bx, by, ww, 1)), T["accent"], 0.18)
        on = NSBezierPath.bezierPath()
        s = _sz(w, 1.2)
        for wx, wy, ph in wins:
            if math.sin(t * 0.3 + ph * 40) > -0.2:
                on.appendBezierPathWithRect_(NSMakeRect(bx + 2 + wx * (ww - 4), by + 4 + wy * (hh - 6), s, s))
        _fill(on, mix(T["accent2"], (1, 0.9, 0.6), 0.5), 0.45)


def bg_mountains(x, y, w, h, t, T, d, sc):
    _vgrad(x, y, w, h, [((0.008, 0.009, 0.016), 1), (mix(BG, T["accent2"], 0.08), 1), (mix(BG, T["accent"], 0.14), 1)])
    _stars(x, y, w, h * 0.6, t, T, int(110 * d), 0.6)
    _glow(x + w * 0.74, y + h * 0.22, h * 0.25, mix(T["accent"], (1, 1, 1), 0.5), 0.12)
    _fill(_oval(x + w * 0.74, y + h * 0.22, h * 0.04), mix(T["accent"], (1, 1, 1), 0.7), 0.6)
    for layer in range(4):
        base = 0.62 + 0.09 * layer
        off = t * 2 * (layer + 1)
        pts = [(x, y + h)]
        for k in range(81):
            u = k / 80
            xx = u * w + off
            yy = base - (0.10 - layer * 0.015) * (0.5 + 0.5 * math.sin(xx / w * (5 + layer * 2) + layer * 1.7)) \
                 - 0.03 * math.sin(xx / w * (17 + layer * 3) + layer)
            pts.append((x + u * w, y + h * yy))
        pts.append((x + w, y + h))
        _fill(_pts_path(pts, True), mix((0.012, 0.014, 0.022), T["accent"], 0.10 - layer * 0.025), 1.0)


def bg_moon(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.04)
    _stars(x, y, w, h, t, T, int(130 * d), 1.0)
    mx, my, R = x + w * 0.78, y + h * 0.26, h * 0.13
    _glow(mx, my, R * 3.2 * (1 + 0.03 * math.sin(t * 0.5)), mix(T["accent"], (1, 1, 1), 0.5), 0.12)
    NSGradient.alloc().initWithColors_([C((0.92, 0.93, 0.95), 0.9), C(mix((0.6, 0.62, 0.66), T["accent"], 0.2), 0.9)]
                                       ).drawInBezierPath_angle_(_oval(mx, my, R), -50)
    for cx_, cy_, r_ in ((-0.3, -0.2, 0.18), (0.25, 0.1, 0.12), (-0.05, 0.4, 0.1), (0.4, -0.35, 0.08)):
        _fill(_oval(mx + cx_ * R, my + cy_ * R, r_ * R), (0.3, 0.32, 0.36), 0.25)


def bg_planet(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.04)
    _stars(x, y, w, h, t, T, int(120 * d), 1.0)
    px_, py_, R = x + w * 0.12, y + h * 0.98, h * 0.55
    _glow(px_, py_, R * 1.35, T["accent"], 0.14)
    NSGradient.alloc().initWithColors_([C(mix(BG, T["accent"], 0.45), 1), C((0.01, 0.012, 0.02), 1)]
                                       ).drawInBezierPath_angle_(_oval(px_, py_, R), -40)
    _stroke(_oval(px_, py_, R), 1.5 * sc + 0.5, mix(T["accent"], (1, 1, 1), 0.3), 0.35)
    a = t * 0.1
    _fill(_oval(px_ + math.cos(a) * R * 1.5, py_ + math.sin(a) * R * 0.6 - R * 0.4, R * 0.05), mix(T["accent2"], (1, 1, 1), 0.3), 0.7)


def bg_comet(x, y, w, h, t, T, d, sc):
    bg_space(x, y, w, h, t, T, d, sc)
    f = (t * 0.04) % 1.0
    hx, hy = x + w * (1.1 - 1.3 * f), y + h * (0.1 + 0.25 * f + 0.15 * math.sin(f * math.pi))
    _glow(hx, hy, _sz(w, 30), mix(T["accent"], (1, 1, 1), 0.5), 0.3)
    for s in range(14):
        q = s / 14
        g = f - q * 0.08
        tx, ty = x + w * (1.1 - 1.3 * g), y + h * (0.1 + 0.25 * g + 0.15 * math.sin(g * math.pi))
        _glow(tx, ty, _sz(w, 18 * (1 - q * 0.5)), T["accent"], 0.10 * (1 - q))


def bg_clouds(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    _stars(x, y, w, h, t, T, int(80 * d), 0.5)
    for i, (u, v, z, ph) in enumerate(_S[:14]):
        cx = x + ((u + t * 0.004 * (0.4 + z)) % 1.3 - 0.15) * w
        cy = y + h * (0.15 + 0.7 * v)
        for k in range(3):
            _glow(cx + (k - 1) * w * 0.05, cy + math.sin(k + ph) * h * 0.02, max(w, h) * (0.06 + 0.05 * z),
                  mix(T["accent"], (0.7, 0.72, 0.78), 0.6), 0.05)


def bg_fog(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for i in range(6):
        yy = y + h * (0.15 + 0.14 * i) + math.sin(t * 0.1 + i * 1.7) * h * 0.03
        bh = h * 0.12
        NSGradient.alloc().initWithColors_([C(mix(T["accent"], (0.7, 0.7, 0.8), 0.5), 0.0),
                                            C(mix(T["accent"], (0.7, 0.7, 0.8), 0.5), 0.05),
                                            C(mix(T["accent"], (0.7, 0.7, 0.8), 0.5), 0.0)]).drawInRect_angle_(
            NSMakeRect(x - w * 0.1 + math.sin(t * 0.05 + i) * w * 0.1, yy, w * 1.2, bh), 90)


def bg_gradient(x, y, w, h, t, T, d, sc):
    C((0.012, 0.013, 0.02), 1).set()
    NSBezierPath.fillRect_(NSMakeRect(x, y, w, h))
    for k, col in enumerate((T["accent"], T["accent2"], mix(T["accent"], T["accent2"], 0.5))):
        cx = x + w * (0.5 + 0.35 * math.sin(t * 0.05 * (k + 1) + k * 2))
        cy = y + h * (0.5 + 0.3 * math.cos(t * 0.04 * (k + 1.3) + k))
        _glow(cx, cy, max(w, h) * 0.55, col, 0.12)


def bg_prism(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.04)
    ang = math.radians(-28)
    ca, sa = math.cos(ang), math.sin(ang)
    L = math.hypot(w, h) * 1.2
    for i in range(7):
        f = (i / 7 + t * 0.01) % 1.0
        cx, cy = x + w * (f * 1.6 - 0.3), y + h / 2
        bw = w * 0.06
        pts = [(cx - sa * L - ca * bw, cy + ca * L - sa * bw), (cx - sa * L + ca * bw, cy + ca * L + sa * bw),
               (cx + sa * L + ca * bw, cy - ca * L + sa * bw), (cx + sa * L - ca * bw, cy - ca * L - sa * bw)]
        _fill(_pts_path(pts, True), mix(T["accent"], T["accent2"], i / 6), 0.04)


def bg_holofloor(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.06)
    _stars(x, y, w, h * 0.6, t, T, int(90 * d), 1.0)
    hz = y + h * 0.7
    p = NSBezierPath.bezierPath()
    cx = x + w / 2
    for k in range(-20, 21):
        p.moveToPoint_((cx + k * w * 0.015, hz)); p.lineToPoint_((cx + k * w * 0.12, y + h))
    off = (t * 0.2) % 1.0
    for i in range(10):
        yy = hz + (y + h - hz) * ((i + off) / 10) ** 2
        p.moveToPoint_((x, yy)); p.lineToPoint_((x + w, yy))
    _stroke(p, 0.7, T["accent"], 0.10)
    _glow(cx, hz + h * 0.05, w * 0.3, T["accent"], 0.08)


def bg_glassorbs(x, y, w, h, t, T, d, sc):
    _base(x, y, w, h, T, k=0.05)
    for i, (u, v, z, ph) in enumerate(_S[:int(14 * max(d, 0.4))]):
        R = _sz(w, 10 + 30 * z)
        cx = x + ((u + 0.02 * math.sin(t * 0.15 + ph * 6)) % 1.0) * w
        cy = y + ((v - t * 0.006 * (0.3 + z)) % 1.2 - 0.1) * h
        col = T["accent"] if i % 2 else T["accent2"]
        NSGradient.alloc().initWithColors_([C(mix(col, (1, 1, 1), 0.5), 0.18), C(col, 0.05), C(col, 0.02)]
                                           ).drawInBezierPath_relativeCenterPosition_(_oval(cx, cy, R), (-0.4, -0.4))
        _stroke(_oval(cx, cy, R), 0.7, col, 0.2)


# ================================================================== ring engine: a ring = a list of layers
def _col(T, k):
    return T["accent"] if k == 0 else T["accent2"] if k == 1 else mix(T["accent"], (1, 1, 1), 0.5)


def _layer(cx, cy, R, t, T, act, lv, L):
    kind = L[0]
    sp = 2.0 if act else 1.0
    g = 1 + 0.03 * lv
    if kind == "arcs":                      # r, n, frac, lw(R), speed, col, alpha
        _, r, n, frac, lw, v, c, al = L
        for i in range(n):
            st = math.degrees(t * v * sp) + i * 360 / n
            _arc(cx, cy, R * r * g, st, st + 360 / n * frac, max(0.6, R * lw), _col(T, c), al * (1.3 if act else 1))
    elif kind == "circle":                  # r, lw, col, alpha, dash, dash speed
        _, r, lw, c, al, dash, dv = L
        _circle(cx, cy, R * r * g, lw, _col(T, c), al, dash, t * dv * sp)
    elif kind == "ticks":                   # r1, r2, n, speed, col, alpha, long_every, r3
        _, r1, r2, n, v, c, al, le, r3 = L
        _ticks(cx, cy, R * r1, R * r2, n, t * v * sp, 0.8, _col(T, c), al, le, R * r3 if r3 else None)
    elif kind == "dots":                    # r, n, speed, size(R), col, alpha
        _, r, n, v, s, c, al = L
        for i in range(n):
            a = t * v * sp + i * math.tau / n
            _dot(cx + math.cos(a) * R * r * g, cy + math.sin(a) * R * r * g, R * s, _col(T, c), al, s > 0.03)
    elif kind == "ripple":                  # r0, r1, n, speed, col
        _, r0, r1, n, v, c = L
        for k in range(n):
            f = (t * v * (1.6 if act else 1) + k / n) % 1.0
            _circle(cx, cy, R * (r0 + (r1 - r0) * f), 1.2 * (1 - f) + 0.3, _col(T, c), 0.3 * (1 - f) ** 1.5)
    elif kind == "glow":                    # r, width(R), col, alpha
        _, r, wd, c, al = L
        for m, a2 in ((1.0, 0.35), (0.5, 0.6), (0.2, 1.0)):
            _circle(cx, cy, R * r * g, R * wd * m, _col(T, c), al * a2 * (1 + lv))
    elif kind == "wave":                    # r, lobes, amp, speed, col, alpha
        _, r, lobes, amp, v, c, al = L
        pts = []
        for i in range(121):
            a = i * math.tau / 120
            rr = R * r * (1 + (amp + 0.06 * lv) * math.sin(lobes * a + t * v * sp))
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        _stroke(_pts_path(pts, True), 1.0, _col(T, c), al)
    elif kind == "bars":                    # r, n, len(R), col, alpha
        _, r, n, ln, c, al = L
        p = NSBezierPath.bezierPath()
        for i in range(n):
            a = i * math.tau / n
            q = 0.25 + 0.75 * abs(math.sin(i * 1.7 + t * 2.2 * sp) * math.sin(i * 0.31 - t * 1.1))
            q = q * (0.6 + 0.8 * lv) if act else q * 0.6
            p.moveToPoint_((cx + math.cos(a) * R * r, cy + math.sin(a) * R * r))
            p.lineToPoint_((cx + math.cos(a) * R * (r + ln * q), cy + math.sin(a) * R * (r + ln * q)))
        _stroke(p, max(1.0, R * 0.035), _col(T, c), al)
    elif kind == "comet":                   # r, speed, length deg, lw(R), col
        _, r, v, ln, lw, c = L
        head = math.degrees(t * v * sp)
        for s in range(12):
            q = s / 12
            a1 = head - ln * q if v > 0 else head + ln * q
            a0 = head - ln * (q + 1 / 12) if v > 0 else head + ln * (q + 1 / 12)
            _arc(cx, cy, R * r * g, min(a0, a1), max(a0, a1), max(0.6, R * lw * (1 - q * 0.6)), _col(T, c), 0.7 * (1 - q))
    elif kind == "ellipse":                 # r, ratio, tilt deg, speed, col, alpha, dot
        _, r, ratio, tilt, v, c, al, dot = L
        rot = math.radians(tilt) + t * 0.03
        _stroke(_pts_path(_ell(cx, cy, R * r, R * r * ratio, rot)), 0.8, _col(T, c), al)
        if dot:
            a = t * v * sp
            ex, ey = math.cos(a) * R * r, math.sin(a) * R * r * ratio
            _dot(cx + ex * math.cos(rot) - ey * math.sin(rot), cy + ex * math.sin(rot) + ey * math.cos(rot), R * 0.06, _col(T, c), 0.9)
    elif kind == "poly":                    # r, sides, speed, col, alpha
        _, r, n, v, c, al = L
        rot = t * v * sp
        pts = [(cx + math.cos(rot + k * math.tau / n) * R * r * g, cy + math.sin(rot + k * math.tau / n) * R * r * g) for k in range(n)]
        _stroke(_pts_path(pts, True), 1.0, _col(T, c), al)
    elif kind == "pulse":                   # r, amp, speed, col, alpha  (heartbeat-ish radius)
        _, r, amp, v, c, al = L
        ph = (t * v * sp) % 1.0
        beat = math.exp(-((ph - 0.1) / 0.05) ** 2) + 0.6 * math.exp(-((ph - 0.3) / 0.05) ** 2)
        rr = R * r * (1 + amp * beat + 0.04 * lv)
        _circle(cx, cy, rr, 1.4, _col(T, c), al * (0.6 + 0.6 * beat))
        _circle(cx, cy, rr, R * 0.15, _col(T, c), 0.05 * (0.4 + beat))
    elif kind == "loader":                  # r, lw(R), col  (arc length breathes)
        _, r, lw, c = L
        f = 0.5 + 0.5 * math.sin(t * 1.4 * sp)
        st = math.degrees(t * 1.6 * sp)
        _arc(cx, cy, R * r * g, st, st + 30 + 250 * f, max(0.8, R * lw), _col(T, c), 0.6)
    elif kind == "sweep":                   # r1, r2, speed, col
        _, r1, r2, v, c = L
        ang = math.degrees(t * v * sp)
        for k in range(14):
            _arc(cx, cy, R * (r1 + r2) / 2, ang - (k + 1) * 4, ang - k * 4, R * (r2 - r1), _col(T, c), 0.06 * (1 - k / 14))
        ra = math.radians(ang)
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((cx + math.cos(ra) * R * r1, cy + math.sin(ra) * R * r1))
        p.lineToPoint_((cx + math.cos(ra) * R * r2, cy + math.sin(ra) * R * r2))
        _stroke(p, 1.4, _col(T, c), 0.6)
    elif kind == "cross":                   # r1, r2, col, alpha
        _, r1, r2, c, al = L
        p = NSBezierPath.bezierPath()
        for a in (0, math.pi / 2, math.pi, 3 * math.pi / 2):
            p.moveToPoint_((cx + math.cos(a) * R * r1, cy + math.sin(a) * R * r1))
            p.lineToPoint_((cx + math.cos(a) * R * r2, cy + math.sin(a) * R * r2))
        _stroke(p, 0.8, _col(T, c), al)
    elif kind == "chase":                   # r1, r2, n, speed, col
        _, r1, r2, n, v, c = L
        for i in range(n):
            a = i * math.tau / n
            lit = max(0.0, math.cos(t * v * sp - a)) ** 6
            p = NSBezierPath.bezierPath()
            p.moveToPoint_((cx + math.cos(a) * R * r1, cy + math.sin(a) * R * r1))
            p.lineToPoint_((cx + math.cos(a) * R * r2, cy + math.sin(a) * R * r2))
            _stroke(p, max(0.8, R * 0.03), _col(T, c), 0.10 + 0.7 * lit)
    elif kind == "band":                    # r, width(R), n, speed, col  (scattered dust band)
        _, r, wd, n, v, c = L
        for i, (u, vv, z, ph) in enumerate(_S[:n]):
            a = ph * math.tau + t * v * sp * (0.6 + 0.8 * z)
            rr = R * (r + (u - 0.5) * wd)
            _fill(_oval(cx + math.cos(a) * rr, cy + math.sin(a) * rr, max(0.5, R * 0.012 * (1 + z))), _col(T, c), 0.25 + 0.5 * z)


def _neon(r, c=0, al=0.5):
    return [("circle", r, 6, c, al * 0.08, None, 0), ("circle", r, 3, c, al * 0.18, None, 0), ("circle", r, 1.2, c, al, None, 0)]


RING_SPECS = [
    ("halo", "Halo glow", [("glow", 1.5, 0.35, 0, 0.12), ("circle", 1.5, 0.8, 2, 0.35, None, 0)]),
    ("twinarc", "Twin arcs", [("arcs", 1.5, 2, 0.35, 0.025, 0.35, 0, 0.45), ("circle", 1.5, 0.5, 0, 0.12, None, 0)]),
    ("triarc", "Triple arcs", [("arcs", 1.55, 3, 0.5, 0.02, -0.25, 0, 0.4), ("circle", 1.35, 0.8, 1, 0.25, [2, 4], 4)]),
    ("comet", "Comet", [("circle", 1.55, 0.5, 0, 0.12, None, 0), ("comet", 1.55, 0.9, 120, 0.04, 0)]),
    ("twincomet", "Twin comets", [("comet", 1.45, 0.8, 100, 0.035, 0), ("comet", 1.78, -0.6, 140, 0.03, 1),
                                  ("circle", 1.62, 0.4, 2, 0.08, None, 0)]),
    ("orbitdots", "Orbit dots", [("circle", 1.6, 0.6, 0, 0.18, None, 0), ("dots", 1.6, 6, 0.3, 0.035, 0, 0.85)]),
    ("pearls", "Pearl ring", [("dots", 1.55, 48, 0.02, 0.012, 2, 0.5), ("dots", 1.55, 1, 0.9, 0.05, 0, 1.0)]),
    ("equalizer", "Equaliser", [("bars", 1.42, 72, 0.5, 0, 0.55), ("circle", 1.38, 0.6, 0, 0.2, None, 0)]),
    ("wave", "Wave", [("wave", 1.55, 6, 0.04, 0.8, 0, 0.5), ("circle", 1.55, 0.4, 2, 0.08, None, 0)]),
    ("liquid", "Liquid", [("wave", 1.5, 3, 0.05, 0.6, 0, 0.45), ("wave", 1.62, 5, 0.035, -0.9, 1, 0.35)]),
    ("atom", "Atom", [("ellipse", 1.75, 0.32, 0, 0.6, 0, 0.25, True), ("ellipse", 1.85, 0.32, 60, -0.45, 1, 0.22, True),
                      ("ellipse", 1.95, 0.32, 120, 0.35, 0, 0.2, True)]),
    ("gyro", "Gyroscope", [("ellipse", 1.7, 0.95, 0, 0.0, 0, 0.0, False), ("ellipse", 1.7, 0.25, 30, 0.5, 0, 0.3, True),
                           ("ellipse", 1.7, 0.25, -30, -0.5, 1, 0.3, True), ("circle", 1.7, 0.8, 0, 0.2, None, 0)]),
    ("clock", "Clock", [("ticks", 1.7, 1.78, 60, 0.0, 2, 0.35, 5, 1.9), ("comet", 1.55, 0.25, 50, 0.03, 0)]),
    ("compass", "Compass", [("ticks", 1.6, 1.66, 72, 0.02, 0, 0.3, 18, 1.95), ("circle", 1.45, 0.7, 1, 0.25, None, 0),
                            ("cross", 1.98, 2.15, 0, 0.4)]),
    ("seg8", "Segments 8", [("arcs", 1.55, 8, 0.55, 0.07, 0.12, 0, 0.35)]),
    ("seg24", "Segments 24", [("arcs", 1.55, 24, 0.6, 0.03, -0.08, 0, 0.4), ("circle", 1.75, 0.5, 1, 0.15, None, 0)]),
    ("barcode", "Barcode", [("ticks", 1.5, 1.62, 140, 0.04, 0, 0.35, 3, 1.7)]),
    ("doubledash", "Double dash", [("circle", 1.5, 1.4, 0, 0.35, [8, 6], 8), ("circle", 1.72, 1.0, 1, 0.25, [3, 9], -6)]),
    ("sonar", "Sonar", [("ripple", 1.4, 2.3, 3, 0.25, 0), ("ticks", 1.4, 1.46, 90, 0.0, 0, 0.25, 0, None)]),
    ("pulse", "Pulse", [("pulse", 1.55, 0.06, 0.6, 0, 0.6)]),
    ("neon", "Neon", _neon(1.55)),
    ("neon2", "Neon double", _neon(1.45) + _neon(1.75, 1, 0.4)),
    ("spinner", "Spinner", [("arcs", 1.55, 1, 0.75, 0.025, 0.8, 0, 0.5), ("dots", 1.55, 1, -0.8, 0.04, 2, 0.9)]),
    ("loader", "Loader", [("loader", 1.55, 0.035, 0), ("circle", 1.55, 0.5, 0, 0.1, None, 0)]),
    ("dustband", "Dust band", [("band", 1.65, 0.35, 260, 0.15, 0)]),
    ("saturn", "Saturn", [("ellipse", 1.9, 0.22, -15, 0.3, 0, 0.35, False), ("ellipse", 2.05, 0.24, -15, 0, 1, 0.2, False),
                          ("ellipse", 1.75, 0.2, -15, 0.5, 2, 0.25, True)]),
    ("hexframe", "Hex frame", [("poly", 1.65, 6, 0.1, 0, 0.35), ("circle", 1.45, 0.7, 1, 0.2, None, 0)]),
    ("tri3", "Layered arcs", [("arcs", 1.42, 1, 0.3, 0.03, 0.5, 0, 0.5), ("arcs", 1.6, 1, 0.45, 0.02, -0.3, 1, 0.4),
                              ("arcs", 1.8, 1, 0.6, 0.015, 0.18, 0, 0.3)]),
    ("stepped", "Stepped", [("circle", 1.4 + 0.15 * k, 0.8, k % 2, 0.3 - 0.06 * k, None, 0) for k in range(5)]),
    ("dotted", "Dotted", [("circle", 1.5, 2.2, 0, 0.5, [0.1, 7], 5), ("circle", 1.75, 1.6, 1, 0.35, [0.1, 9], -4)]),
    ("morse", "Morse", [("circle", 1.6, 1.6, 0, 0.4, [14, 4, 3, 4], 6)]),
    ("ringbars", "Ring + bars", [("circle", 1.45, 0.8, 0, 0.3, None, 0), ("bars", 1.55, 48, 0.25, 1, 0.4)]),
    ("sunrays", "Sun rays", [("bars", 1.4, 36, 0.6, 2, 0.35), ("glow", 1.38, 0.15, 0, 0.1)]),
    ("crown", "Crown", [("ticks", 1.5, 1.58, 48, 0.03, 0, 0.4, 4, 1.75), ("glow", 1.5, 0.2, 0, 0.08)]),
    ("petals", "Petals", [("wave", 1.6, 8, 0.07, 0.3, 0, 0.35), ("wave", 1.6, 8, 0.07, -0.3, 1, 0.3)]),
    ("spiral", "Spiral arms", [("arcs", 1.4 + 0.12 * k, 1, 0.22, 0.025, 0.25, k % 2, 0.5 - 0.08 * k) for k in range(5)]),
    ("electrons", "Electrons", [("ellipse", 1.6, 0.45, 20, 1.2, 0, 0.2, True), ("ellipse", 1.6, 0.45, -40, -1.0, 1, 0.2, True)]),
    ("scanner", "Scanner", [("sweep", 1.3, 2.0, 0.8, 0), ("circle", 2.0, 0.5, 0, 0.15, None, 0)]),
    ("target", "Target", [("circle", 1.45, 0.8, 0, 0.3, None, 0), ("circle", 1.9, 0.6, 0, 0.18, None, 0),
                          ("cross", 1.3, 2.1, 2, 0.3)]),
    ("brackets", "Brackets", [("arcs", 1.72, 4, 0.18, 0.03, 0.08, 0, 0.55), ("circle", 1.45, 0.6, 1, 0.2, None, 0)]),
    ("rippleglow", "Ripple glow", [("ripple", 1.4, 2.1, 4, 0.35, 0), ("glow", 1.4, 0.2, 0, 0.1)]),
    ("heartbeat", "Heartbeat", [("pulse", 1.5, 0.1, 0.9, 1, 0.5), ("circle", 1.85, 0.5, 0, 0.12, None, 0)]),
    ("chase", "Chase", [("chase", 1.5, 1.65, 48, 2.0, 0)]),
    ("longtail", "Long tail", [("comet", 1.6, 0.5, 300, 0.03, 0)]),
    ("minimal", "Minimal", [("circle", 1.5, 1.0, 0, 0.25, None, 0)]),
]
RSPEC = {k: L for k, _, L in RING_SPECS}


def _spec_hud(key):
    def f(cx, cy, R, t, T, act, lv):
        for L in RSPEC[key]:
            _layer(cx, cy, R, t, T, act, lv, L)
    return f


# ================================================================== registry
BGS = [("jarvis", "Jarvis"), ("space", "Space"), ("nebula", "Nebula"), ("warp", "Warp"), ("aurora", "Aurora"),
       ("rain", "Code rain"), ("hex", "Hex grid"), ("radar", "Radar"), ("waves", "Waves"), ("plexus", "Plexus"),
       ("circuit", "Circuit"), ("synth", "Synthwave"), ("bokeh", "Bokeh"), ("galaxy", "Galaxy"),
       ("deep", "Deep space"), ("stardust", "Stardust"), ("milky", "Milky Way"), ("mist", "Nebula mist"),
       ("constellation", "Constellations"), ("meteor", "Shooting stars"), ("fireflies", "Fireflies"),
       ("twilight", "Twilight"), ("eclipse", "Eclipse"), ("minimal", "Minimal"),
       ("lava", "Lava lamp"), ("silk", "Silk"), ("curtain", "Light curtain"), ("ocean", "Ocean"), ("godrays", "God rays"),
       ("spotlight", "Spotlights"), ("sunrise", "Sunrise"), ("blackhole", "Black hole"), ("saturn", "Saturn"),
       ("solar", "Solar system"), ("pulsar", "Pulsar"), ("tunnel", "Tunnel"), ("squares", "Square tunnel"),
       ("vortex", "Vortex"), ("dotgrid", "Dot grid"), ("dotwave", "Dot wave"), ("topo", "Topography"),
       ("terrain", "Terrain"), ("equalizer", "Equaliser"), ("ecg", "Heartbeat"), ("chart", "Candle chart"),
       ("candles", "Floating candles"), ("bits", "Bits"), ("snow", "Snow"), ("glassrain", "Rain"),
       ("bubbles", "Bubbles"), ("embers", "Embers"), ("sparkle", "Sparkle"), ("diamonds", "Diamonds"),
       ("lowpoly", "Low poly"), ("honeycomb", "Honeycomb"), ("ripples", "Ripples"), ("raindrops", "Raindrops"),
       ("moire", "Moire"), ("hypno", "Hypnotic"), ("flow", "Flow field"), ("dna", "DNA"), ("globe", "Globe"),
       ("blueprint", "Blueprint"), ("scanlines", "Scanlines"), ("neonlines", "Neon streaks"), ("trails", "Light trails"),
       ("city", "City night"), ("mountains", "Mountains"), ("moon", "Moon"), ("planet", "Planet"), ("comet", "Comet"),
       ("clouds", "Clouds"), ("fog", "Fog"), ("gradient", "Gradient"), ("prism", "Prism"), ("holofloor", "Holo floor"),
       ("glassorbs", "Glass orbs")]
BGNAMES = dict(BGS)
BG_DRAW = {k: globals()["bg_" + k] for k, _ in BGS}

RINGS = [("rings", "Classic"), ("thin", "Thin orbit"), ("dash", "Dashed"), ("bezel", "Bezel"), ("ripple", "Ripple")] \
    + [(k, n) for k, n, _ in RING_SPECS] + [("none", "Off")]
REACTORS = []
HUDS = RINGS
HUD_DRAW = {k: (globals().get("hud_" + k) if k in ("rings", "thin", "dash", "bezel", "ripple", "none") else _spec_hud(k))
            for k, _ in RINGS}


def _lite_only():
    """ULTRON Lite: only the backgrounds that are flat drawings (lines, grids, shapes), plus its own HUD set."""
    from . import lite
    if not lite.LITE:
        return
    from . import lite_hud as LH
    names = dict(BGS, hud="Clean")
    BGS[:] = [(k, names[k]) for k in lite.FLAT_BGS]
    BGNAMES.clear()
    BGNAMES.update(BGS)
    BG_DRAW["hud"] = LH.bg_hud
    RINGS.insert(0, ("reactor", "Calm"))
    HUD_DRAW["reactor"] = LH.hud_reactor
    COLORS.insert(0, ("HUD", LH.CYAN))
    CMAP["HUD"], PAIR["HUD"] = LH.CYAN, "Amber"


_lite_only()


def draw_hud(cx, cy, R, t, T, act, lv):
    HUD_DRAW.get(T.get("hud", "rings"), hud_rings)(cx, cy, R, t, T, act, lv)
