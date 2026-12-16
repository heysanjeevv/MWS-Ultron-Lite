"""ULTRON's ten looks. Each draws her body around (cx, cy), radius R, in a flipped NSView, from the orb's palette,
voice level (orb.level 0..1) and energy (orb.energy: 0 idle .. 1 thinking).

Design rules: one restrained palette, light is additive (plus-lighter) so overlaps glow instead of muddying,
thin lines, depth from size/opacity, motion that eases and never jitters."""
from __future__ import annotations

import math
import random
import time

from AppKit import (NSBezierPath, NSCompositingOperationPlusLighter, NSCompositingOperationSourceOver, NSGradient,
                    NSGraphicsContext, NSMakeRect)

LOOKS = [("atom", "Atom"), ("galaxy", "Galaxy"), ("nebula", "Nebula"), ("sphere", "Particle Sphere"),
         ("halo", "Halo"), ("aurora", "Aurora"), ("knot", "Ribbon"), ("wave", "Waveform"), ("metal", "Liquid Metal"),
         ("prism", "Prism"), ("stars", "Nebula Star"), ("cluster", "Star Cluster")]

_rng = random.Random(7)
_PARTICLES = [(_rng.random(), _rng.random(), _rng.random()) for _ in range(170)]
_srng = random.Random(11)


def _gauss2(r):
    """A point in a soft round cloud (more stars near the middle)."""
    ang = r.random() * 2 * math.pi
    d = min(1.0, abs(r.gauss(0, 0.42)))
    return math.cos(ang) * d, math.sin(ang) * d


# nebula stars: (x, y, size, twinkle freq, phase, colour pick)
_NSTARS = [(*_gauss2(_srng), _srng.random() ** 3, 0.6 + 2.4 * _srng.random(), _srng.random() * 6.28, _srng.random())
           for _ in range(150)]
# gas lobes: (offset x, offset y, radius, drift speed, phase, colour index)
_LOBES = [(_srng.uniform(-0.45, 0.45), _srng.uniform(-0.35, 0.35), _srng.uniform(0.35, 0.7), _srng.uniform(0.08, 0.25),
           _srng.random() * 6.28, k % 3) for k in range(9)]
# star cluster in 3D: (x, y, z, size, phase)
_CLUSTER = []
for _k in range(95):
    _u, _v = _srng.random() * 2 * math.pi, math.acos(2 * _srng.random() - 1)
    _d = min(1.0, abs(_srng.gauss(0, 0.45))) ** 0.8
    _CLUSTER.append((math.sin(_v) * math.cos(_u) * _d, math.cos(_v) * _d, math.sin(_v) * math.sin(_u) * _d,
                     _srng.random() ** 2.5, _srng.random() * 6.28))
_N_SPHERE = 260
_GOLD = math.pi * (3 - math.sqrt(5))
_SPHERE = []
for _i in range(_N_SPHERE):
    _y = 1 - 2 * (_i + 0.5) / _N_SPHERE
    _r = math.sqrt(1 - _y * _y)
    _SPHERE.append((math.cos(_GOLD * _i) * _r, _y, math.sin(_GOLD * _i) * _r))


def _C():
    from .ui import C, WHITE, BG, mix
    return C, WHITE, BG, mix


def _oval(cx, cy, r):
    return NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r, cy - r, 2 * r, 2 * r))


def _glow(cx, cy, r0, r1, col, a):
    C, *_ = _C()
    g = NSGradient.alloc().initWithColors_([C(col, a), C(col, a * 0.35), C(col, 0.0)])
    g.drawFromCenter_radius_toCenter_radius_options_((cx, cy), r0, (cx, cy), r1, 0)


class _Add:
    """with _Add(): draw additively (light adds up)."""
    def __enter__(self):
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.currentContext().setCompositingOperation_(NSCompositingOperationPlusLighter)

    def __exit__(self, *a):
        NSGraphicsContext.restoreGraphicsState()


def _ease(x):
    return 0.5 - 0.5 * math.cos(math.pi * max(0.0, min(1.0, x)))


# --------------------------------------------------------------------------- galaxy
def galaxy(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    spin = t * (0.22 + 0.8 * en + 0.6 * lv)
    with _Add():
        _glow(cx, cy, 0, R * (1.0 + 0.3 * lv), cc, alpha * 0.18)
        for i, (u, v, w) in enumerate(_PARTICLES):
            arm = i % 3
            d = 0.10 + 0.90 * u ** 0.7
            ang = arm * 2 * math.pi / 3 + d * 4.2 + spin * (1.4 - d * 0.8) + (v - 0.5) * 0.55
            rr = d * R * (0.95 + 0.10 * lv * math.sin(t * 8 + i))
            x, y = cx + math.cos(ang) * rr, cy + math.sin(ang) * rr * 0.72
            col = mix(ca, cc, d) if arm != 1 else mix(cb, WHITE, 0.2)
            sz = (0.8 + 2.0 * w) * (1.25 - d * 0.55) * R / 60
            C(col, alpha * (0.35 + 0.6 * (1 - d)) * (0.65 + 0.35 * math.sin(t * 2.4 + i))).set()
            _oval(x, y, sz).fill()
        _glow(cx, cy, 0, R * 0.55, ca, alpha * 0.45)
        _glow(cx, cy, 0, R * (0.22 + 0.2 * lv), WHITE, alpha * 0.9)


# --------------------------------------------------------------------------- nebula (soft volumetric core)
def nebula(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    r = R * (0.78 + 0.1 * lv)
    sphere = _oval(cx, cy, r)
    NSGraphicsContext.saveGraphicsState()
    sphere.addClip()
    g = NSGradient.alloc().initWithColors_([C(mix(cb, BG, 0.55), alpha), C(mix(BG, cb, 0.15), alpha)])
    g.drawFromCenter_radius_toCenter_radius_options_((cx, cy - r * 0.2), 0, (cx, cy), r, 0)
    sp = 0.35 + 1.2 * en + 0.8 * lv
    with _Add():
        for k, col in enumerate((ca, cb, cc, ca, cc)):
            ph = k * 1.257
            ox = math.cos(t * sp * (0.6 + 0.13 * k) + ph) * r * (0.35 + 0.1 * math.sin(t * 0.7 + k))
            oy = math.sin(t * sp * (0.5 + 0.11 * k) + ph * 1.7) * r * 0.32
            _glow(cx + ox, cy + oy, 0, r * (0.62 + 0.25 * lv + 0.06 * math.sin(t + k)), col, alpha * 0.55)
        _glow(cx, cy, 0, r * (0.25 + 0.35 * lv), WHITE, alpha * (0.35 + 0.45 * lv))
    # inner shadow for volume
    sh = NSGradient.alloc().initWithColors_([C(BG, 0.0), C(BG, 0.0), C(BG, alpha * 0.6)])
    sh.drawFromCenter_radius_toCenter_radius_options_((cx - r * 0.2, cy - r * 0.3), 0, (cx, cy), r * 1.02, 0)
    NSGraphicsContext.restoreGraphicsState()
    with _Add():
        _glow(cx, cy, r * 0.9, r * 1.45, ca, alpha * (0.12 + 0.2 * lv))
    rim = _oval(cx, cy, r - 0.5)
    rim.setLineWidth_(1.0)
    C(mix(ca, WHITE, 0.6), alpha * 0.35).set()
    rim.stroke()
    hl = _oval(cx - r * 0.38, cy - r * 0.52, r * 0.22)
    hg = NSGradient.alloc().initWithColors_([C(WHITE, alpha * 0.5), C(WHITE, 0.0)])
    hg.drawInBezierPath_relativeCenterPosition_(hl, (0, 0))


# --------------------------------------------------------------------------- particle sphere
def sphere(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    r = R * 0.80
    rot = t * (0.35 + 1.4 * en + 0.6 * lv)
    tilt = 0.4 + 0.08 * math.sin(t * 0.4)
    cr, sr, ct, st = math.cos(rot), math.sin(rot), math.cos(tilt), math.sin(tilt)
    pts = []
    for i, (x, y, z) in enumerate(_SPHERE):
        # voice ripples travel down the sphere
        disp = 1 + lv * 0.16 * math.sin(y * 9 - t * 9) + 0.025 * math.sin(i * 1.3 + t * 2)
        x2, z2 = x * cr + z * sr, -x * sr + z * cr
        y2, z3 = y * ct - z2 * st, y * st + z2 * ct
        pts.append((z3, cx + x2 * r * disp, cy + y2 * r * disp))
    pts.sort()
    with _Add():
        _glow(cx, cy, 0, r * 1.3, cb, alpha * (0.12 + 0.15 * lv))
        for z, x, y in pts:
            depth = (z + 1) / 2
            col = mix(cc, ca, depth)
            s = (0.5 + 1.3 * depth) * R / 70
            C(mix(col, WHITE, 0.25 * depth), alpha * (0.18 + 0.8 * depth)).set()
            _oval(x, y, s).fill()
        _glow(cx, cy, 0, r * (0.25 + 0.2 * lv), mix(ca, WHITE, 0.5), alpha * 0.55)


# --------------------------------------------------------------------------- halo (precision HUD)
def halo(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    rings = [(0.98, 0.6, [2, 6], 0.05, ca), (0.86, 1.4, [30, 8, 4, 8], -0.09, mix(ca, WHITE, 0.3)),
             (0.74, 0.8, [1.5, 3.5], 0.14, cb), (0.62, 2.2, [60, 20], -0.2, ca), (0.50, 0.7, [], 0.0, cc)]
    for i, (rf, lw, dash, sp, col) in enumerate(rings):
        rr = R * rf * (1 + 0.04 * lv * math.sin(t * 6 + i))
        p = _oval(cx, cy, rr)
        p.setLineWidth_(lw)
        if dash:
            p.setLineDash_count_phase_(dash, len(dash), (t * sp * (1 + 3 * en)) * 360 % 1000)
        C(col, alpha * (0.45 + 0.35 * (i == 1) + 0.2 * lv)).set()
        p.stroke()
    # sweeping bright arc
    a0 = (t * (40 + 160 * en)) % 360
    arc = NSBezierPath.bezierPath()
    arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), R * 0.92, a0, a0 + 50 + 40 * lv)
    arc.setLineWidth_(2.2)
    arc.setLineCapStyle_(1)
    with _Add():
        C(mix(ca, WHITE, 0.4), alpha * 0.9).set()
        arc.stroke()
        _glow(cx, cy, 0, R * (0.36 + 0.25 * lv), ca, alpha * 0.5)
        _glow(cx, cy, 0, R * (0.12 + 0.1 * lv), WHITE, alpha * 0.95)
    # four index marks
    for k in range(4):
        a = math.radians(k * 90 + t * 3)
        x1, y1 = cx + math.cos(a) * R * 1.04, cy + math.sin(a) * R * 1.04
        x2, y2 = cx + math.cos(a) * R * 1.12, cy + math.sin(a) * R * 1.12
        ln = NSBezierPath.bezierPath()
        ln.moveToPoint_((x1, y1))
        ln.lineToPoint_((x2, y2))
        ln.setLineWidth_(1.2)
        C(WHITE, alpha * 0.6).set()
        ln.stroke()


# --------------------------------------------------------------------------- aurora (light ribbons in a lens)
def aurora(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    r = R * 0.82
    lens = _oval(cx, cy, r)
    C(mix(BG, cb, 0.08), alpha).set()
    lens.fill()
    NSGraphicsContext.saveGraphicsState()
    lens.addClip()
    sp = 0.8 + 2 * en + 1.5 * lv
    with _Add():
        for k, col in enumerate((ca, cb, cc, ca)):
            for band in range(7):
                p = NSBezierPath.bezierPath()
                off = (band - 3) * r * 0.035
                for i in range(61):
                    x = cx - r + 2 * r * i / 60
                    u = i / 60
                    y = (cy + off + r * (0.28 + 0.18 * lv) * math.sin(u * math.pi * (1.4 + 0.3 * k) + t * sp * (0.5 + 0.2 * k) + k * 1.7)
                         * math.sin(u * math.pi))
                    (p.moveToPoint_ if i == 0 else p.lineToPoint_)((x, y + (k - 1.5) * r * 0.16))
                p.setLineWidth_(3.0)
                C(mix(col, WHITE, 0.15), alpha * 0.24 * (1 - abs(band - 3) / 4)).set()
                p.stroke()
        _glow(cx, cy, 0, r * 0.5, mix(ca, WHITE, 0.4), alpha * (0.15 + 0.3 * lv))
    NSGraphicsContext.restoreGraphicsState()
    rim = _oval(cx, cy, r)
    rim.setLineWidth_(1.0)
    C(mix(ca, WHITE, 0.5), alpha * 0.45).set()
    rim.stroke()
    with _Add():
        _glow(cx, cy, r * 0.95, r * 1.35, ca, alpha * (0.1 + 0.2 * lv))


# --------------------------------------------------------------------------- ribbon (3D torus knot)
def knot(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    rot = t * (0.3 + 1.2 * en + 0.6 * lv)
    n = 260
    pts = []
    for i in range(n + 1):
        s = 2 * math.pi * i / n
        k = (1 + 0.12 * lv * math.sin(t * 7 + s * 3)) / 3.1
        x, y, z = (math.sin(s) + 2 * math.sin(2 * s)) * k, (math.cos(s) - 2 * math.cos(2 * s)) * k, -math.sin(3 * s) * 0.45
        x2, z2 = x * math.cos(rot) + z * math.sin(rot), -x * math.sin(rot) + z * math.cos(rot)
        y2, z3 = y * math.cos(0.5) - z2 * math.sin(0.5), y * math.sin(0.5) + z2 * math.cos(0.5)
        pts.append((cx + x2 * R, cy + y2 * R, z3))
    segs = sorted(range(n), key=lambda i: pts[i][2])
    with _Add():
        _glow(cx, cy, 0, R * 0.9, cb, alpha * 0.15)
    for i in segs:
        (x1, y1, z1), (x2, y2, z2) = pts[i], pts[i + 1]
        depth = (z1 + 0.6) / 1.2
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((x1, y1))
        p.lineToPoint_((x2, y2))
        p.setLineWidth_(1.2 + 2.6 * depth)
        p.setLineCapStyle_(1)
        C(mix(mix(cc, ca, depth), WHITE, 0.3 * depth), alpha * (0.25 + 0.75 * depth)).set()
        p.stroke()
    with _Add():
        _glow(cx, cy, 0, R * (0.18 + 0.2 * lv), mix(ca, WHITE, 0.6), alpha * 0.6)


# --------------------------------------------------------------------------- waveform (thin luminous rings)
def wave(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    with _Add():
        _glow(cx, cy, R * 0.2, R * 1.1, cb, alpha * (0.10 + 0.2 * lv))
        for layer in range(9):
            f = layer / 8
            col = mix(ca, cc, f)
            p = NSBezierPath.bezierPath()
            n = 140
            amp = R * (0.015 + 0.04 * en + 0.20 * lv) * (1 - abs(f - 0.5))
            for i in range(n + 1):
                th = 2 * math.pi * i / n
                r = R * (0.70 + 0.012 * layer) + amp * (math.sin(5 * th + t * 2.6 + f * 2.2) * 0.6
                                                        + math.sin(9 * th - t * 3.8 + f * 4) * 0.4)
                q = (cx + math.cos(th) * r, cy + math.sin(th) * r)
                (p.moveToPoint_ if i == 0 else p.lineToPoint_)(q)
            p.closePath()
            p.setLineWidth_(1.0)
            C(col, alpha * 0.42).set()
            p.stroke()
        _glow(cx, cy, 0, R * (0.45 + 0.25 * lv), ca, alpha * 0.35)
        _glow(cx, cy, 0, R * (0.2 + 0.12 * lv), WHITE, alpha * 0.8)


# --------------------------------------------------------------------------- liquid metal
def metal(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    path = NSBezierPath.bezierPath()
    n = 90
    amp = R * (0.02 + 0.04 * en + 0.14 * lv)
    for i in range(n + 1):
        th = 2 * math.pi * i / n
        r = R * 0.76 + amp * (math.sin(4 * th + t * 2.2) * 0.6 + math.sin(7 * th - t * 3.1) * 0.4)
        (path.moveToPoint_ if i == 0 else path.lineToPoint_)((cx + math.cos(th) * r, cy + math.sin(th) * r))
    path.closePath()
    g = NSGradient.alloc().initWithColors_([C((0.92, 0.95, 1.0), alpha), C((0.45, 0.50, 0.60), alpha),
                                            C((0.10, 0.11, 0.14), alpha), C((0.55, 0.62, 0.75), alpha)])
    g.drawInBezierPath_angle_(path, 90 + 25 * math.sin(t * 0.6))
    NSGraphicsContext.saveGraphicsState()
    path.addClip()
    with _Add():
        for k, col in enumerate((ca, cc)):
            a = t * (0.5 + 0.3 * k) + k * 3
            _glow(cx + math.cos(a) * R * 0.45, cy + math.sin(a) * R * 0.35, 0, R * 0.6, col, alpha * (0.35 + 0.3 * lv))
    hl = _oval(cx - R * 0.32 + R * 0.08 * math.sin(t), cy - R * 0.45, R * 0.24)
    hg = NSGradient.alloc().initWithColors_([C(WHITE, alpha * 0.85), C(WHITE, 0.0)])
    hg.drawInBezierPath_relativeCenterPosition_(hl, (0, 0))
    NSGraphicsContext.restoreGraphicsState()
    rim = path.copy()
    rim.setLineWidth_(1.0)
    C(WHITE, alpha * 0.35).set()
    rim.stroke()
    with _Add():
        _glow(cx, cy, R * 0.7, R * 1.25, ca, alpha * (0.08 + 0.18 * lv))


# --------------------------------------------------------------------------- prism (rotating conic light)
def prism(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    r = R * (0.78 + 0.06 * lv)
    rot = t * (20 + 90 * en + 60 * lv)
    cols = [ca, cb, cc, mix(ca, WHITE, 0.4), cb, cc]
    n = 72
    disc = _oval(cx, cy, r)
    NSGraphicsContext.saveGraphicsState()
    disc.addClip()
    for i in range(n):
        a0 = rot + i * 360 / n
        f = (i / n) * len(cols)
        c = mix(cols[int(f) % len(cols)], cols[(int(f) + 1) % len(cols)], f - int(f))
        w = NSBezierPath.bezierPath()
        w.moveToPoint_((cx, cy))
        w.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), r, a0, a0 + 360 / n + 0.6)
        w.closePath()
        C(c, alpha * 0.85).set()
        w.fill()
    # frosted centre
    fg = NSGradient.alloc().initWithColors_([C(BG, alpha * 0.92), C(BG, alpha * 0.75), C(BG, 0.0)])
    fg.drawFromCenter_radius_toCenter_radius_options_((cx, cy), 0, (cx, cy), r * 0.93, 0)
    NSGraphicsContext.restoreGraphicsState()
    # triangle glass
    tri = NSBezierPath.bezierPath()
    for k in range(3):
        a = math.radians(-90 + k * 120 - rot * 0.3)
        (tri.moveToPoint_ if k == 0 else tri.lineToPoint_)((cx + math.cos(a) * r * 0.5, cy + math.sin(a) * r * 0.5))
    tri.closePath()
    tri.setLineWidth_(1.3)
    C(WHITE, alpha * 0.75).set()
    tri.stroke()
    with _Add():
        _glow(cx, cy, 0, r * (0.25 + 0.25 * lv), mix(ca, WHITE, 0.5), alpha * 0.7)
        _glow(cx, cy, r * 0.9, r * 1.3, ca, alpha * (0.1 + 0.2 * lv))
    ring = _oval(cx, cy, r)
    ring.setLineWidth_(1.0)
    C(WHITE, alpha * 0.3).set()
    ring.stroke()


# --------------------------------------------------------------------------- sparkle helpers
def _spark(x, y, L, col, a, lw=0.9):
    """A star twinkle: a bright core with four tapered light spikes (and two faint diagonals)."""
    C, WHITE, BG, mix = _C()
    if a <= 0.01 or L <= 0.5:
        return
    for k, (frac, al) in enumerate(((1.0, 0.25), (0.6, 0.5), (0.3, 0.9))):
        ln = L * frac
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((x - ln, y)); p.lineToPoint_((x + ln, y))
        p.moveToPoint_((x, y - ln)); p.lineToPoint_((x, y + ln))
        p.setLineWidth_(lw * (0.6 + 0.4 * k))
        C(mix(col, WHITE, 0.5 + 0.2 * k), a * al).set()
        p.stroke()
    d = L * 0.38
    q = NSBezierPath.bezierPath()
    q.moveToPoint_((x - d, y - d)); q.lineToPoint_((x + d, y + d))
    q.moveToPoint_((x - d, y + d)); q.lineToPoint_((x + d, y - d))
    q.setLineWidth_(lw * 0.6)
    C(WHITE, a * 0.25).set()
    q.stroke()
    _glow(x, y, 0, L * 0.45, mix(col, WHITE, 0.6), a * 0.9)
    C(WHITE, min(1.0, a)).set()
    _oval(x, y, max(0.7, L * 0.06)).fill()


def _twinkle(t, f, ph):
    return max(0.0, math.sin(t * f + ph)) ** 3


# --------------------------------------------------------------------------- nebula star (gas cloud full of twinkling stars)
def stars(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    pal = (ca, cb, cc)
    lv, en = o.level, o.energy
    sp = 1.0 + 2.5 * en + 2.0 * lv
    sc = R * (1.0 + 0.12 * lv)
    gas = (ca, mix(cc, (1.0, 0.42, 0.72), 0.45), mix(cb, (0.3, 0.9, 1.0), 0.3))
    with _Add():
        # glowing gas: slow drifting coloured lobes, a little warmer where they overlap
        for ox, oy, rr, dv, ph, ci in _LOBES:
            x = cx + (ox + 0.12 * math.sin(t * dv * sp + ph)) * sc
            y = cy + (oy + 0.10 * math.cos(t * dv * 0.8 * sp + ph * 1.3)) * sc * 0.85
            _glow(x, y, 0, rr * sc * (0.95 + 0.08 * math.sin(t * 0.6 + ph)), gas[ci], alpha * 0.24)
        _glow(cx, cy, 0, sc * 0.95, mix(cc, ca, 0.5), alpha * 0.10)
        # the star field inside the cloud
        for i, (x0, y0, sz, f, ph, cp) in enumerate(_NSTARS):
            drift = 0.015 * math.sin(t * 0.3 + i)
            x, y = cx + (x0 + drift) * sc, cy + (y0 - drift) * sc * 0.9
            tw = 0.35 + 0.65 * _twinkle(t, f * (0.7 + 0.5 * sp / 2), ph)
            col = WHITE if cp < 0.55 else mix(pal[int(cp * 7) % 3], WHITE, 0.55)
            r = (0.35 + 1.0 * sz) * R / 60
            C(col, alpha * tw * (0.45 + 0.55 * sz)).set()
            _oval(x, y, r).fill()
            if sz > 0.55 and tw > 0.75:               # the bigger ones flare with little spikes
                _spark(x, y, r * 6 * tw, col, alpha * (tw - 0.6) * 1.8, 0.7)
        # sparkles popping up at different places: each slot moves to a new star every cycle
        for k in range(7):
            per = 2.2 + 0.37 * k
            cyc = int((t + k * 0.9) / per)
            ph = ((t + k * 0.9) % per) / per
            star = _NSTARS[(cyc * 37 + k * 53) % len(_NSTARS)]
            a = math.sin(math.pi * ph) ** 2
            x, y = cx + star[0] * sc, cy + star[1] * sc * 0.9
            _spark(x, y, R * (0.16 + 0.10 * lv) * a, pal[k % 3], alpha * a, 0.9)
        # the heart: a bright young star that breathes with her voice
        core = 0.85 + 0.15 * math.sin(t * 1.7)
        _glow(cx, cy, 0, R * (0.30 + 0.25 * lv), mix(ca, WHITE, 0.4), alpha * 0.55 * core)
        _spark(cx, cy, R * (0.42 + 0.35 * lv + 0.08 * en) * core, ca, alpha * 0.95, 1.1)


# --------------------------------------------------------------------------- star cluster (a slowly turning ball of stars)
def cluster(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    pal = (ca, cb, cc)
    lv, en = o.level, o.energy
    rot = t * (0.18 + 0.7 * en + 0.5 * lv)
    tilt = 0.35 + 0.08 * math.sin(t * 0.25)
    sc = R * 0.86 * (1.0 + 0.15 * lv)
    pts = []
    for i, (x, y, z, sz, ph) in enumerate(_CLUSTER):
        xr = x * math.cos(rot) + z * math.sin(rot)
        zr = -x * math.sin(rot) + z * math.cos(rot)
        yr = y * math.cos(tilt) - zr * math.sin(tilt)
        zr2 = y * math.sin(tilt) + zr * math.cos(tilt)
        pts.append((zr2, cx + xr * sc, cy + yr * sc, sz, ph, i))
    pts.sort()
    with _Add():
        _glow(cx, cy, 0, sc * 1.25, cc, alpha * 0.12)
        _glow(cx, cy, 0, sc * 0.7, mix(ca, cb, 0.5), alpha * 0.22)
        for z, x, y, sz, ph, i in pts:
            depth = 0.55 + 0.45 * (z + 1) / 2
            tw = 0.45 + 0.55 * _twinkle(t, 1.0 + 2.2 * ((i * 7) % 10) / 10, ph)
            col = WHITE if i % 3 == 0 else mix(pal[i % 3], WHITE, 0.45)
            r = (0.45 + 1.4 * sz) * depth * R / 60
            C(col, alpha * depth * tw).set()
            _oval(x, y, r).fill()
            if sz > 0.45 and tw > 0.7:
                _spark(x, y, r * 5.5 * tw, col, alpha * depth * (tw - 0.55) * 1.6, 0.7)
        for k in range(5):                            # a few big flashes hopping between members
            per = 2.6 + 0.5 * k
            cyc = int((t + k * 1.3) / per)
            ph = ((t + k * 1.3) % per) / per
            z, x, y, *_ = pts[(cyc * 29 + k * 41) % len(pts)]
            a = math.sin(math.pi * ph) ** 2 * (0.6 + 0.4 * (z + 1) / 2)
            _spark(x, y, R * (0.18 + 0.1 * lv) * a, pal[k % 3], alpha * a, 0.9)
        _glow(cx, cy, 0, R * (0.18 + 0.2 * lv), WHITE, alpha * (0.5 + 0.3 * lv))


DRAW = {"stars": stars, "cluster": cluster, "galaxy": galaxy, "nebula": nebula, "sphere": sphere, "halo": halo, "aurora": aurora, "knot": knot,
        "wave": wave, "metal": metal, "prism": prism}


# =========================================================================== cosmic family (owner, 9 Dec)
_crng = random.Random(23)
_FIELD = [(_crng.random(), _crng.random(), _crng.random(), _crng.random() * 6.28) for _ in range(220)]


def _ctx(o):
    C, WHITE, BG, mix = _C()
    return C, WHITE, BG, mix, time.time() - o.t0, o.palette(), o.level, o.energy


def _line(x1, y1, x2, y2, col, a, w=0.8):
    C, *_ = _C()
    p = NSBezierPath.bezierPath()
    p.moveToPoint_((x1, y1)); p.lineToPoint_((x2, y2))
    p.setLineWidth_(w)
    C(col, a).set()
    p.stroke()


def _field(cx, cy, R, t, alpha, n=60, spread=1.1, col=(1, 1, 1)):
    """A few background stars that twinkle, shared by the cosmic looks."""
    C, *_ = _C()
    for i, (u, v, w, ph) in enumerate(_FIELD[:n]):
        x, y = cx + (u - 0.5) * 2 * R * spread, cy + (v - 0.5) * 2 * R * spread
        if (x - cx) ** 2 + (y - cy) ** 2 > (R * spread) ** 2:
            continue
        C(col, alpha * (0.15 + 0.6 * _twinkle(t, 0.8 + 2 * w, ph))).set()
        _oval(x, y, (0.4 + 0.9 * w) * R / 60).fill()


def supernova(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    with _Add():
        _field(cx, cy, R, t, alpha)
        per = 3.2 - 1.2 * en
        for k in range(3):
            ph = ((t + k * per / 3) % per) / per
            r = R * (0.25 + 0.95 * ph)
            ring = _oval(cx, cy, r)
            ring.setLineWidth_(1.0 + 2.5 * (1 - ph))
            C(mix(ca, cc, ph), alpha * (1 - ph) ** 1.5 * 0.8).set()
            ring.stroke()
            _glow(cx, cy, r * 0.85, r, mix(cc, WHITE, 0.2), alpha * (1 - ph) * 0.12)
        for i in range(24):                               # ejecta
            ang = i * math.tau / 24 + 0.3 * math.sin(i * 7.1)
            ph = ((t * 0.45 + i * 0.137) % 1.0)
            r = R * (0.3 + 0.75 * ph)
            C(mix(cb, WHITE, 0.4), alpha * (1 - ph) * 0.9).set()
            _oval(cx + math.cos(ang) * r, cy + math.sin(ang) * r, R / 60 * (1.6 - ph)).fill()
        _glow(cx, cy, 0, R * (0.45 + 0.3 * lv), mix(ca, WHITE, 0.5), alpha * 0.8)
        _spark(cx, cy, R * (0.55 + 0.4 * lv), ca, alpha, 1.2)


def pulsar(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    rot = t * (1.2 + 3 * en + 2 * lv)
    with _Add():
        _field(cx, cy, R, t, alpha)
        for side in (0, math.pi):
            ang = rot + side
            for k, (wd, al) in enumerate(((0.16, 0.10), (0.08, 0.22), (0.03, 0.55))):
                p = NSBezierPath.bezierPath()
                p.moveToPoint_((cx, cy))
                p.lineToPoint_((cx + math.cos(ang - wd) * R * 1.05, cy + math.sin(ang - wd) * R * 1.05))
                p.lineToPoint_((cx + math.cos(ang + wd) * R * 1.05, cy + math.sin(ang + wd) * R * 1.05))
                p.closePath()
                C(mix(ca, WHITE, 0.3 * k), alpha * al).set()
                p.fill()
        for k in range(3):                                # magnetic field loops
            e = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * (0.25 + 0.12 * k), cy - R * (0.55 + 0.15 * k),
                                                                   R * (0.5 + 0.24 * k), R * (1.1 + 0.3 * k)))
            e.setLineWidth_(0.7)
            C(cc, alpha * (0.25 - 0.06 * k)).set()
            e.stroke()
        _glow(cx, cy, 0, R * 0.42, cb, alpha * 0.5)
        _glow(cx, cy, 0, R * (0.16 + 0.15 * lv), WHITE, alpha)


def constellation(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    pts = []
    for i, (u, v, w, ph) in enumerate(_FIELD[:34]):
        ang = u * math.tau + t * 0.05 * (1 if i % 2 else -1) * (1 + 2 * en)
        d = (0.2 + 0.8 * v ** 0.8) * R * (1 + 0.08 * lv)
        pts.append((cx + math.cos(ang) * d, cy + math.sin(ang) * d * 0.85, w, ph))
    with _Add():
        _glow(cx, cy, 0, R, cc, alpha * 0.08)
        for i, (x, y, w, ph) in enumerate(pts):
            for j in range(i + 1, len(pts)):
                x2, y2 = pts[j][0], pts[j][1]
                dd = math.hypot(x - x2, y - y2)
                if dd < R * 0.42:
                    _line(x, y, x2, y2, ca, alpha * 0.35 * (1 - dd / (R * 0.42)), 0.7)
        for i, (x, y, w, ph) in enumerate(pts):
            tw = 0.4 + 0.6 * _twinkle(t, 1 + 2 * w, ph)
            C(WHITE, alpha * tw).set()
            _oval(x, y, (0.8 + 1.4 * w) * R / 60).fill()
            if w > 0.7 and tw > 0.7:
                _spark(x, y, R * 0.12 * tw, ca, alpha * (tw - 0.5) * 1.6, 0.7)
        _glow(cx, cy, 0, R * (0.15 + 0.2 * lv), WHITE, alpha * 0.6)


def spiral(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    spin = t * (0.12 + 0.5 * en + 0.4 * lv)
    pink = (1.0, 0.45, 0.7)
    with _Add():
        _glow(cx, cy, 0, R, cb, alpha * 0.12)
        for i, (u, v, w, ph) in enumerate(_FIELD):
            arm = i % 2
            d = 0.06 + 0.94 * u ** 0.6
            ang = arm * math.pi + d * 5.2 + spin * (1.3 - d * 0.7) + (v - 0.5) * 0.45
            x, y = cx + math.cos(ang) * d * R, cy + math.sin(ang) * d * R * 0.62
            col = pink if (i % 17 == 0) else mix(WHITE, ca, d)
            C(col, alpha * (0.3 + 0.6 * (1 - d)) * (0.6 + 0.4 * _twinkle(t, 1.5 + w, ph))).set()
            _oval(x, y, (0.5 + 1.3 * w) * (1.2 - d * 0.5) * R / 60).fill()
        _glow(cx, cy, 0, R * 0.42, mix(ca, (1.0, 0.85, 0.6), 0.5), alpha * 0.55)
        _glow(cx, cy, 0, R * (0.16 + 0.15 * lv), WHITE, alpha * 0.95)


def blackhole(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    warm = (1.0, 0.62, 0.3)
    spin = t * (0.6 + 2 * en + 1.5 * lv)
    with _Add():
        _field(cx, cy, R, t, alpha * 0.8)
        _glow(cx, cy, R * 0.3, R * 1.0, mix(warm, ca, 0.5), alpha * 0.18)
        for i, (u, v, w, ph) in enumerate(_FIELD[:160]):     # accretion disk
            d = 0.42 + 0.55 * u
            ang = v * math.tau + spin * (1.4 - d)
            x, y = cx + math.cos(ang) * d * R, cy + math.sin(ang) * d * R * 0.28
            front = math.sin(ang) > 0
            col = mix(warm, WHITE, 0.5 * (1 - u)) if i % 3 else mix(ca, WHITE, 0.3)
            C(col, alpha * (0.85 if front else 0.45) * (1.1 - u * 0.6)).set()
            _oval(x, y, (0.6 + 1.2 * w) * R / 60).fill()
        # lensed top arc of the disk
        p = NSBezierPath.bezierPath()
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx, cy), R * 0.36, 190, 350, False)
        p.setLineWidth_(R * 0.06)
        C(mix(warm, WHITE, 0.4), alpha * 0.55).set()
        p.stroke()
    C(BG, alpha).set()
    _oval(cx, cy, R * 0.27).fill()                       # event horizon
    with _Add():
        ring = _oval(cx, cy, R * 0.29)
        ring.setLineWidth_(1.2 + 2 * lv)
        C(mix(warm, WHITE, 0.6), alpha * (0.7 + 0.3 * lv)).set()
        ring.stroke()


def comet(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    with _Add():
        _field(cx, cy, R, t, alpha)
        sp = 0.5 + 1.5 * en + lv
        for k in range(4):
            col = (ca, cb, cc, WHITE)[k]
            rr = R * (0.45 + 0.15 * k)
            tilt = 0.5 + 0.25 * k
            base = t * sp * (0.9 - 0.12 * k) + k * 1.7
            for j in range(26):                             # tail = earlier positions
                ang = base - j * 0.045
                x, y = cx + math.cos(ang) * rr, cy + math.sin(ang) * rr * tilt
                C(col, alpha * (1 - j / 26) ** 2 * 0.8).set()
                _oval(x, y, R / 60 * (2.2 * (1 - j / 26) + 0.3)).fill()
            ang = base
            _glow(cx + math.cos(ang) * rr, cy + math.sin(ang) * rr * tilt, 0, R * 0.09, col, alpha * 0.9)
        _glow(cx, cy, 0, R * 0.4, ca, alpha * 0.35)
        _spark(cx, cy, R * (0.35 + 0.3 * lv), ca, alpha, 1.1)


def starburst(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    with _Add():
        _glow(cx, cy, 0, R, cc, alpha * 0.12)
        for i in range(48):
            ang = i * math.tau / 48 + 0.04 * math.sin(t + i)
            ln = R * (0.35 + 0.6 * (0.5 + 0.5 * math.sin(t * (1.1 + 2 * en) + i * 1.9)) * (0.6 + 0.4 * lv + 0.2))
            col = (ca, cb, cc)[i % 3]
            _line(cx + math.cos(ang) * R * 0.12, cy + math.sin(ang) * R * 0.12,
                  cx + math.cos(ang) * ln, cy + math.sin(ang) * ln, col, alpha * 0.45, 0.9)
            C(mix(col, WHITE, 0.5), alpha * 0.9).set()
            _oval(cx + math.cos(ang) * ln, cy + math.sin(ang) * ln, R / 60 * 1.3).fill()
        _glow(cx, cy, 0, R * (0.3 + 0.2 * lv), mix(ca, WHITE, 0.5), alpha * 0.8)
        _spark(cx, cy, R * 0.5, ca, alpha, 1.2)


def orion(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    pink, teal = (1.0, 0.4, 0.6), (0.3, 0.9, 0.85)
    with _Add():
        for k in range(7):
            ph = k * 0.9
            x = cx + math.cos(t * 0.12 * (1 + en) + ph) * R * 0.3
            y = cy + math.sin(t * 0.1 * (1 + en) + ph * 1.4) * R * 0.25
            _glow(x, y, 0, R * (0.45 + 0.1 * k % 3), (pink, teal, cb)[k % 3], alpha * 0.2)
        _field(cx, cy, R, t, alpha, n=90, spread=1.0)
        for k in range(3):                                   # the belt
            x, y = cx + (k - 1) * R * 0.32, cy + (k - 1) * R * 0.1
            tw = 0.75 + 0.25 * math.sin(t * 2 + k)
            _spark(x, y, R * (0.22 + 0.1 * lv) * tw, (cb, ca, cc)[k], alpha * tw, 1.0)


def quasar(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    with _Add():
        _field(cx, cy, R, t, alpha)
        for d in (-1, 1):                                    # relativistic jets
            for i in range(30):
                ph = ((t * (0.8 + 2 * en) + i / 30) % 1.0)
                y = cy + d * R * (0.15 + 0.9 * ph)
                x = cx + math.sin(ph * 9 + t) * R * 0.03 * ph
                C(mix(ca, WHITE, 0.4), alpha * (1 - ph) * 0.85).set()
                _oval(x, y, R / 60 * (2.4 - 1.6 * ph)).fill()
            _glow(cx, cy + d * R * 0.5, 0, R * 0.25, cb, alpha * 0.15)
        disk = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * 0.6, cy - R * 0.12, R * 1.2, R * 0.24))
        disk.setLineWidth_(2.0)
        C(cc, alpha * 0.6).set()
        disk.stroke()
        _glow(cx, cy, 0, R * (0.35 + 0.25 * lv), mix(ca, WHITE, 0.5), alpha * 0.9)
        _spark(cx, cy, R * 0.4, WHITE, alpha, 1.1)


def stardust(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    with _Add():
        _glow(cx, cy, 0, R * 0.9, cb, alpha * 0.1)
        for i, (u, v, w, ph) in enumerate(_FIELD):
            d = (u ** 0.5) * R * (1 + 0.1 * lv)
            sp = (0.25 + 1.2 * en + 0.8 * lv) * (1.6 - u)
            ang = v * math.tau + t * sp
            wob = 1 + 0.08 * math.sin(t * 2 + i)
            x, y = cx + math.cos(ang) * d * wob, cy + math.sin(ang) * d * wob
            col = (ca, cb, cc, WHITE)[i % 4]
            C(col, alpha * (0.25 + 0.6 * _twinkle(t, 2 + 3 * w, ph))).set()
            _oval(x, y, (0.35 + 0.8 * w) * R / 60).fill()
        _glow(cx, cy, 0, R * (0.2 + 0.2 * lv), WHITE, alpha * 0.7)


def binary(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    ang = t * (0.8 + 2 * en + lv)
    d = R * 0.32
    with _Add():
        _field(cx, cy, R, t, alpha)
        orbit = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - d, cy - d * 0.5, 2 * d, d))
        orbit.setLineWidth_(0.6)
        C(WHITE, alpha * 0.15).set()
        orbit.stroke()
        for k, col in ((0, ca), (1, (1.0, 0.65, 0.35))):
            a = ang + k * math.pi
            for j in range(18):
                aj = a - j * 0.06
                C(col, alpha * (1 - j / 18) * 0.35).set()
                _oval(cx + math.cos(aj) * d, cy + math.sin(aj) * d * 0.5, R / 60 * 2.5 * (1 - j / 18)).fill()
            x, y = cx + math.cos(a) * d, cy + math.sin(a) * d * 0.5
            _glow(x, y, 0, R * (0.3 + 0.1 * lv), col, alpha * 0.6)
            _spark(x, y, R * (0.28 + 0.15 * lv), col, alpha, 1.0)


def milkyway(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    tilt = -0.5
    ct, st = math.cos(tilt), math.sin(tilt)
    with _Add():
        for k in range(5):
            u = (k - 2) / 2.5
            _glow(cx + ct * u * R, cy + st * u * R, 0, R * 0.42, (cb, cc, ca)[k % 3], alpha * 0.13)
        for i, (u, v, w, ph) in enumerate(_FIELD):
            along = (u - 0.5) * 2.1 * R
            across = math.copysign(abs(v - 0.5) ** 1.6, v - 0.5) * R * 0.9
            drift = (t * 3 * (1 + en)) % (2.1 * R)
            along = (along + drift + 1.05 * R) % (2.1 * R) - 1.05 * R
            x, y = cx + ct * along - st * across, cy + st * along + ct * across
            if (x - cx) ** 2 + (y - cy) ** 2 > R * R:
                continue
            C(WHITE if i % 4 else mix(ca, WHITE, 0.4), alpha * (0.2 + 0.7 * _twinkle(t, 1 + 2 * w, ph))).set()
            _oval(x, y, (0.35 + 0.9 * w) * R / 60).fill()
        for k in range(3):
            i = int(t / 2.4 + k * 7) % len(_FIELD)
            u, v, w, ph = _FIELD[i]
            pp = ((t + k * 0.8) % 2.4) / 2.4
            x, y = cx + (u - 0.5) * R, cy + (v - 0.5) * R * 0.6
            _spark(x, y, R * 0.16 * math.sin(math.pi * pp), ca, alpha * math.sin(math.pi * pp), 0.9)
        _glow(cx, cy, 0, R * (0.15 + 0.2 * lv), WHITE, alpha * 0.5)


def planetary(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    teal, rose = (0.35, 0.95, 0.9), (1.0, 0.45, 0.55)
    with _Add():
        _field(cx, cy, R, t, alpha)
        for k in range(36):                                  # ring of glowing gas clumps
            ang = k * math.tau / 36 + t * 0.05 * (1 + en)
            rr = R * (0.55 + 0.05 * math.sin(k * 3.3 + t)) * (1 + 0.08 * lv)
            col = mix(teal, rose, (math.sin(ang * 2) + 1) / 2)
            _glow(cx + math.cos(ang) * rr, cy + math.sin(ang) * rr * 0.85, 0, R * 0.2, col, alpha * 0.16)
        _glow(cx, cy, 0, R * 0.45, teal, alpha * 0.12)
        _spark(cx, cy, R * (0.25 + 0.2 * lv), WHITE, alpha, 1.0)


def andromeda(o, cx, cy, R, alpha):
    C, WHITE, BG, mix, t, (ca, cb, cc), lv, en = _ctx(o)
    tilt = 0.6
    spin = t * (0.08 + 0.4 * en + 0.3 * lv)
    with _Add():
        for i, (u, v, w, ph) in enumerate(_FIELD):
            d = (0.05 + 0.95 * u ** 0.75) * R
            ang = v * math.tau + spin * (1.5 - u)
            x0, y0 = math.cos(ang) * d, math.sin(ang) * d * 0.33
            x = cx + x0 * math.cos(tilt) - y0 * math.sin(tilt)
            y = cy + x0 * math.sin(tilt) + y0 * math.cos(tilt)
            C(mix((1.0, 0.9, 0.75), ca, u), alpha * (0.3 + 0.6 * (1 - u)) * (0.6 + 0.4 * _twinkle(t, 1 + w, ph))).set()
            _oval(x, y, (0.4 + 1.0 * w) * R / 60).fill()
        _glow(cx, cy, 0, R * 0.5, mix(ca, (1.0, 0.85, 0.6), 0.6), alpha * 0.4)
        _glow(cx, cy, 0, R * (0.14 + 0.15 * lv), WHITE, alpha)
        for k in range(2):
            pp = ((t + k * 1.6) % 3.2) / 3.2
            u, v, w, ph = _FIELD[int(t / 3.2 + k * 11) % len(_FIELD)]
            _spark(cx + (u - 0.5) * R * 1.4, cy + (v - 0.5) * R * 1.2, R * 0.14 * math.sin(math.pi * pp), cb,
                   alpha * math.sin(math.pi * pp), 0.9)


COSMIC = [("supernova", "Supernova", supernova), ("pulsar", "Pulsar", pulsar),
          ("constellation", "Constellation", constellation), ("spiral", "Spiral Galaxy", spiral),
          ("blackhole", "Black Hole", blackhole), ("comet", "Comets", comet), ("starburst", "Starburst", starburst),
          ("orion", "Orion", orion), ("quasar", "Quasar", quasar), ("stardust", "Stardust", stardust),
          ("binary", "Binary Stars", binary), ("milkyway", "Milky Way", milkyway),
          ("planetary", "Ring Nebula", planetary), ("andromeda", "Andromeda", andromeda)]
LOOKS += [(k, n) for k, n, _ in COSMIC]
DRAW.update({k: f for k, _, f in COSMIC})


# =========================================================================== particle family (owner, 9 Dec): 20 looks
def _rot(x, y, z, ay, ax):
    """Rotate a point around Y then X."""
    cy_, sy_ = math.cos(ay), math.sin(ay)
    x, z = x * cy_ + z * sy_, -x * sy_ + z * cy_
    cx_, sx_ = math.cos(ax), math.sin(ax)
    y, z = y * cx_ - z * sx_, y * sx_ + z * cx_
    return x, y, z


def _dots(pts, cx, cy, R, alpha, size=1.6, persp=True):
    """Draw 3D points [(x, y, z, colour)] with depth: far = small and dim, near = big and bright."""
    C, *_ = _C()
    pts = sorted(pts, key=lambda p: p[2])
    with _Add():
        for x, y, z, col in pts:
            f = 1.0 / (1.6 - 0.45 * z) if persp else 1.0
            d = 0.35 + 0.65 * (z + 1) / 2
            C(col, alpha * d).set()
            _oval(cx + x * R * f, cy + y * R * f, max(0.5, size * d * R / 60)).fill()


def _pctx(o):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    return C, WHITE, mix, t, ca, cb, cc, o.level, o.energy


def dna(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    ay = t * (0.6 + 2 * en + lv)
    pts = []
    n = 34
    for i in range(n):
        yy = -1 + 2 * i / (n - 1)
        a = yy * 3.4 + ay
        for s, col in ((0, ca), (math.pi, cc)):
            x, z = math.cos(a + s) * 0.45, math.sin(a + s) * 0.45
            pts.append((x, yy * 0.95, z, col))
        if i % 3 == 0:                                       # base-pair rungs
            for k in range(1, 5):
                f = k / 5
                x = math.cos(a) * 0.45 * (1 - 2 * f)
                z = math.sin(a) * 0.45 * (1 - 2 * f)
                pts.append((x, yy * 0.95, z, mix(cb, WHITE, 0.3)))
    with _Add():
        _glow(cx, cy, 0, R * 0.9, cb, alpha * (0.08 + 0.15 * lv))
    _dots(pts, cx, cy, R, alpha, 1.5)


def torus(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    ay, ax = t * (0.4 + 1.5 * en + lv), 0.9 + 0.2 * math.sin(t * 0.3)
    pts = []
    for i in range(36):
        u = i * math.tau / 36
        for j in range(10):
            v = j * math.tau / 10 + t * 1.2
            r = 0.62 + 0.24 * math.cos(v) * (1 + 0.3 * lv)
            x, y, z = _rot(r * math.cos(u), 0.24 * math.sin(v), r * math.sin(u), ay, ax)
            pts.append((x, y, z, mix(ca, cc, (math.sin(u * 2 + t) + 1) / 2)))
    _dots(pts, cx, cy, R, alpha, 1.3)


def vortex(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    sp = 1.0 + 3 * en + 2 * lv
    pts = []
    for i, (u, v, w) in enumerate(_PARTICLES):
        h = ((v + t * 0.12 * sp) % 1.0)                      # rises up the funnel
        r = 0.08 + 0.7 * h ** 1.4
        a = u * math.tau + t * sp * (2.2 - h * 1.4)
        x, y, z = _rot(math.cos(a) * r, 0.95 - 1.9 * h, math.sin(a) * r, 0, 0.25)
        pts.append((x, y * 0.95, z, mix(cc, ca, h)))
    with _Add():
        _glow(cx, cy + R * 0.72, 0, R * 0.3, ca, alpha * 0.3)
    _dots(pts, cx, cy, R, alpha, 1.3)


def wavegrid(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    pts = []
    n = 17
    for i in range(n):
        for j in range(n):
            x, z = -1 + 2 * i / (n - 1), -1 + 2 * j / (n - 1)
            if x * x + z * z > 1.05:
                continue
            d = math.hypot(x, z)
            y = 0.18 * math.sin(d * 7 - t * (2 + 3 * en)) * (1 + 1.5 * lv) * (1 - d * 0.5)
            X, Y, Z = _rot(x * 0.95, y, z * 0.95, t * 0.15, 1.05)
            pts.append((X, Y, Z, mix(ca, cc, (y / 0.3 + 1) / 2)))
    _dots(pts, cx, cy, R, alpha, 1.2)


def pcube(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    ay, ax = t * (0.5 + 1.5 * en), 0.6 + 0.25 * math.sin(t * 0.4)
    s = 0.5 * (1 + 0.15 * lv)
    pts = []
    n = 7
    for i in range(n):
        for j in range(n):
            for k in range(n):
                edge = sum(1 for q in (i, j, k) if q in (0, n - 1))
                if edge < 2:
                    continue
                x, y, z = (-1 + 2 * i / (n - 1)) * s, (-1 + 2 * j / (n - 1)) * s, (-1 + 2 * k / (n - 1)) * s
                X, Y, Z = _rot(x, y, z, ay, ax)
                pts.append((X, Y, Z, ca if edge == 3 else mix(cb, cc, 0.5)))
    with _Add():
        _glow(cx, cy, 0, R * (0.25 + 0.2 * lv), WHITE, alpha * 0.5)
    _dots(pts, cx, cy, R, alpha, 1.6)


_ICO = None


def _ico():
    global _ICO
    if _ICO is None:
        p = (1 + 5 ** 0.5) / 2
        v = [(-1, p, 0), (1, p, 0), (-1, -p, 0), (1, -p, 0), (0, -1, p), (0, 1, p), (0, -1, -p), (0, 1, -p),
             (p, 0, -1), (p, 0, 1), (-p, 0, -1), (-p, 0, 1)]
        n = math.sqrt(1 + p * p)
        v = [(a / n, b / n, c / n) for a, b, c in v]
        e = [(i, j) for i in range(12) for j in range(i + 1, 12)
             if abs(math.dist(v[i], v[j]) - 2 / n) < 1e-6]
        _ICO = (v, e)
    return _ICO


def geodesic(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    v, e = _ico()
    ay, ax = t * (0.35 + 1.2 * en + lv), 0.4
    s = 0.8 * (1 + 0.1 * lv)
    P = [_rot(x * s, y * s, z * s, ay, ax) for x, y, z in v]
    with _Add():
        for i, j in e:
            a_, b_ = P[i], P[j]
            for k in range(1, 6):                              # edges made of particles
                f = k / 6
                x, y, z = (a_[0] + (b_[0] - a_[0]) * f, a_[1] + (b_[1] - a_[1]) * f, a_[2] + (b_[2] - a_[2]) * f)
                d = 0.3 + 0.7 * (z + 1) / 2
                C(cb, alpha * d * 0.8).set()
                _oval(cx + x * R, cy + y * R, R / 60 * 0.9 * d).fill()
        for x, y, z in P:
            d = 0.4 + 0.6 * (z + 1) / 2
            _glow(cx + x * R, cy + y * R, 0, R * 0.09, ca, alpha * d * 0.8)
        _glow(cx, cy, 0, R * (0.2 + 0.2 * lv), cc, alpha * 0.5)


def swarm(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    sp = 0.6 + 2 * en + 1.5 * lv
    with _Add():
        for i, (u, v, w) in enumerate(_PARTICLES):
            ph = u * math.tau
            a = t * sp * (0.5 + 0.5 * w) + ph
            r = 0.35 + 0.45 * math.sin(t * 0.7 * (0.5 + v) + ph * 2) ** 2
            x = math.cos(a) * r + 0.12 * math.sin(t * 1.7 + i)
            y = math.sin(a * 1.3) * r * 0.75 + 0.12 * math.cos(t * 1.3 + i * 0.7)
            col = (ca, cb, cc)[i % 3]
            C(col, alpha * (0.45 + 0.5 * w)).set()
            _oval(cx + x * R, cy + y * R, R / 60 * (0.8 + 1.2 * w)).fill()
        _glow(cx, cy, 0, R * (0.25 + 0.25 * lv), mix(ca, WHITE, 0.4), alpha * 0.45)


def fireflies(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    warm = (1.0, 0.82, 0.4)
    with _Add():
        _glow(cx, cy, 0, R, mix(warm, cb, 0.6), alpha * 0.06)
        for i, (u, v, w) in enumerate(_PARTICLES[:70]):
            ang = u * math.tau + t * 0.12 * (0.5 + w)
            rr = 0.85 * math.sqrt(v) * (0.8 + 0.2 * math.sin(t * 0.4 + u * 9))
            x, y = math.cos(ang) * rr, math.sin(ang) * rr * 0.85
            glow = _twinkle(t, 0.6 + 1.2 * w + 2 * lv, u * 30)
            col = mix(warm, (0.7, 1.0, 0.5), w)
            _glow(cx + x * R, cy + y * R, 0, R * (0.06 + 0.05 * glow), col, alpha * (0.15 + 0.85 * glow))
            C(WHITE, alpha * glow).set()
            _oval(cx + x * R, cy + y * R, R / 60 * 0.9).fill()


def orbitals(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    pts = []
    sp = 0.8 + 2.5 * en + 1.5 * lv
    for k, (tilt, col) in enumerate(((0.0, ca), (1.05, cb), (2.1, cc))):
        for i in range(40):
            a = i * math.tau / 40 + t * sp * (1 + 0.2 * k)
            x0, z = math.cos(a) * 0.85, math.sin(a) * 0.85
            x, y = x0 * math.cos(tilt), x0 * math.sin(tilt)      # tilt each orbit in its own plane
            x, y, z = _rot(x, y, z, t * 0.2, 1.15)
            bright = (i % 40) > 33
            pts.append((x, y, z, mix(col, WHITE, 0.6) if bright else col))
    with _Add():
        _glow(cx, cy, 0, R * (0.3 + 0.2 * lv), mix(ca, WHITE, 0.5), alpha * 0.8)
    _dots(pts, cx, cy, R, alpha, 1.4)


def lissajous(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    a_, b_ = 3, 2
    ph = t * (0.3 + en)
    with _Add():
        for i in range(220):
            s = i / 220 * math.tau
            x = math.sin(a_ * s + ph) * 0.85
            y = math.sin(b_ * s) * 0.75 * (1 + 0.2 * lv)
            head = ((t * 0.25) % 1.0) * 220
            dd = (i - head) % 220
            br = 1.0 if dd < 25 else 0.35
            C(mix(ca, cc, i / 220), alpha * br).set()
            _oval(cx + x * R, cy + y * R, R / 60 * (1.6 if dd < 25 else 0.9)).fill()
        _glow(cx, cy, 0, R * 0.3, cb, alpha * 0.25)


def rose(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    k = 5
    rot = t * (0.15 + 0.6 * en)
    with _Add():
        for i in range(260):
            s = i / 260 * math.tau
            r = math.cos(k * s) * 0.9 * (1 + 0.15 * lv * math.sin(t * 6 + i))
            x, y = math.cos(s + rot) * r, math.sin(s + rot) * r
            C(mix(ca, cc, abs(r)), alpha * (0.4 + 0.6 * abs(r))).set()
            _oval(cx + x * R, cy + y * R, R / 60 * (0.6 + 1.0 * abs(r))).fill()
        _glow(cx, cy, 0, R * (0.18 + 0.2 * lv), WHITE, alpha * 0.7)


def _shape_pt(shape, i, n):
    u = (i + 0.5) / n
    if shape == 0:                                         # sphere
        y = 1 - 2 * u
        r = math.sqrt(max(0, 1 - y * y))
        a = _GOLD * i
        return math.cos(a) * r * 0.75, y * 0.75, math.sin(a) * r * 0.75
    if shape == 1:                                         # cube surface
        f = i % 6
        a, b = (_PARTICLES[i % 170][0] * 2 - 1) * 0.55, (_PARTICLES[i % 170][1] * 2 - 1) * 0.55
        return [(0.55, a, b), (-0.55, a, b), (a, 0.55, b), (a, -0.55, b), (a, b, 0.55), (a, b, -0.55)][f]
    a, v = u * math.tau * 9, u * math.tau                  # torus
    r = 0.55 + 0.2 * math.cos(a)
    return r * math.cos(v), 0.2 * math.sin(a), r * math.sin(v)


def morph(o, cx, cy, R, alpha):
    """Particles flow between a sphere, a cube and a torus."""
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    per = 4.0
    k = int(t / per) % 3
    f = _ease(((t % per) / per - 0.6) / 0.4)
    ay, ax = t * (0.4 + 1.2 * en + lv), 0.5
    pts = []
    n = 220
    for i in range(n):
        a = _shape_pt(k, i, n)
        b = _shape_pt((k + 1) % 3, i, n)
        x, y, z = (a[0] + (b[0] - a[0]) * f, a[1] + (b[1] - a[1]) * f, a[2] + (b[2] - a[2]) * f)
        x, y, z = _rot(x * (1 + 0.1 * lv), y * (1 + 0.1 * lv), z, ay, ax)
        pts.append((x, y, z, mix(ca, cc, (y + 1) / 2)))
    _dots(pts, cx, cy, R, alpha, 1.3)


def rain(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    cols = 16
    with _Add():
        for c in range(cols):
            x = -0.9 + 1.8 * c / (cols - 1)
            sp = 0.35 + 0.5 * _PARTICLES[c][2] + 1.5 * en
            head = ((t * sp + _PARTICLES[c][0]) % 1.4) - 0.2
            for k in range(14):
                y = head - k * 0.07
                if x * x + (y * 2 - 1) ** 2 > 1:
                    continue
                f = 1 - k / 14
                C(mix(ca, WHITE, 0.7) if k == 0 else ca, alpha * f * (0.9 if k == 0 else 0.55)).set()
                _oval(cx + x * R, cy + (y * 2 - 1) * R, R / 60 * (1.5 if k == 0 else 1.0)).fill()
        _glow(cx, cy, 0, R * (0.2 + 0.3 * lv), cc, alpha * 0.25)


def radialeq(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    bars = 40
    with _Add():
        for i in range(bars):
            a = i * math.tau / bars - math.pi / 2
            h = 0.25 + 0.45 * (0.5 + 0.5 * math.sin(t * (3 + 2 * en) + i * 0.9) * math.sin(t * 1.3 + i * 0.37))
            h = h * (0.6 + 1.2 * lv) if lv > 0.02 else h * 0.55
            for k in range(int(h * 12)):
                r = 0.38 + k * 0.05
                C(mix(ca, cc, k / 12), alpha * (0.9 - k * 0.05)).set()
                _oval(cx + math.cos(a) * r * R, cy + math.sin(a) * r * R, R / 60 * 1.2).fill()
        _glow(cx, cy, 0, R * 0.32, cb, alpha * 0.35)


def magnet(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    with _Add():
        for li in range(10):
            L_ = 0.35 + 0.08 * li                            # dipole field lines r = L sin^2(theta)
            for side in (1, -1):
                for k in range(22):
                    th_ = 0.15 + (math.pi - 0.3) * ((k / 22 + t * (0.08 + 0.3 * en) * (1 if li % 2 else -1)) % 1.0)
                    r = L_ * math.sin(th_) ** 2 * 1.6 * (1 + 0.1 * lv)
                    x, y = side * r * math.sin(th_) * 0.62, r * math.cos(th_) * 0.62
                    C(mix(ca, cc, li / 10), alpha * 0.7).set()
                    _oval(cx + x * R, cy + y * R, R / 60 * 0.9).fill()
        _glow(cx, cy, 0, R * (0.18 + 0.2 * lv), WHITE, alpha * 0.8)


def fountain(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    with _Add():
        for i, (u, v, w) in enumerate(_PARTICLES):
            life = 1.6
            ph = ((t * (1 + en + lv) + u * life) % life) / life
            vx = (v - 0.5) * 1.6
            vy = 1.5 + 0.6 * w
            x = vx * ph * 1.2
            y = 0.8 - (vy * ph - 1.25 * ph * ph) * 1.25
            C(mix(cc, ca, ph), alpha * (1 - ph) ** 0.7).set()
            _oval(cx + x * R, cy + y * R, R / 60 * (1.5 - ph)).fill()
        _glow(cx, cy + R * 0.8, 0, R * 0.3, ca, alpha * 0.4)


def ripple(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    with _Add():
        for ring in range(1, 9):
            r0 = ring / 9
            n = 8 + ring * 6
            for i in range(n):
                a = i * math.tau / n + ring * 0.2
                h = math.sin(r0 * 9 - t * (2.5 + 3 * en)) * (0.05 + 0.08 * lv)
                r = (r0 + h) * 0.95
                C(mix(ca, cc, r0), alpha * (0.35 + 0.65 * (h + 0.13) / 0.26)).set()
                _oval(cx + math.cos(a) * r * R, cy + math.sin(a) * r * R * 0.9, R / 60 * 1.1).fill()
        _glow(cx, cy, 0, R * (0.12 + 0.2 * lv), WHITE, alpha * 0.8)


def mobius(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    ay, ax = t * (0.4 + 1.2 * en + lv), 1.0
    pts = []
    for i in range(70):
        u = i * math.tau / 70
        for j in range(5):
            v = -0.22 + 0.11 * j
            x = (0.65 + v * math.cos(u / 2)) * math.cos(u)
            y = (0.65 + v * math.cos(u / 2)) * math.sin(u)
            z = v * math.sin(u / 2)
            X, Y, Z = _rot(x, z, y, ay, ax)
            pts.append((X, Y, Z, mix(ca, cc, (math.cos(u / 2) + 1) / 2)))
    _dots(pts, cx, cy, R, alpha, 1.2)


def jellyfish(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    pulse = 0.5 + 0.5 * math.sin(t * (1.6 + 2 * en))
    bell_w = 0.62 + 0.1 * pulse + 0.1 * lv
    with _Add():
        for i in range(60):                                  # bell
            a = math.pi + i / 59 * math.pi
            for k in range(4):
                r = bell_w * (1 - k * 0.18)
                x, y = math.cos(a) * r, math.sin(a) * r * 0.75 - 0.15
                C(mix(ca, WHITE, 0.2 * k), alpha * (0.8 - 0.15 * k)).set()
                _oval(cx + x * R, cy + y * R, R / 60 * 1.1).fill()
        for k in range(9):                                   # tentacles
            x0 = (-1 + 2 * k / 8) * bell_w * 0.85
            for j in range(16):
                y = -0.1 + j * 0.055
                x = x0 + 0.06 * math.sin(t * 2.2 + j * 0.5 + k)
                C(mix(cb, cc, j / 16), alpha * (1 - j / 16) * 0.8).set()
                _oval(cx + x * R, cy + y * R, R / 60 * 0.9).fill()
        _glow(cx, cy - R * 0.3, 0, R * 0.45, ca, alpha * (0.15 + 0.2 * pulse))


def tesseract(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    a4 = t * (0.4 + 1.2 * en + lv)
    verts = []
    for i in range(16):
        p = [1 if i >> b & 1 else -1 for b in range(4)]
        x, y, z, w = p
        x, w = x * math.cos(a4) - w * math.sin(a4), x * math.sin(a4) + w * math.cos(a4)   # 4D spin
        f = 1 / (2.6 - w)
        X, Y, Z = _rot(x * f, y * f, z * f, t * 0.3, 0.5)
        verts.append((X * 0.88, Y * 0.88, Z))
    edges = [(i, j) for i in range(16) for j in range(i + 1, 16) if bin(i ^ j).count("1") == 1]
    with _Add():
        for i, j in edges:
            a_, b_ = verts[i], verts[j]
            for k in range(1, 7):
                f = k / 7
                x, y, z = a_[0] + (b_[0] - a_[0]) * f, a_[1] + (b_[1] - a_[1]) * f, a_[2] + (b_[2] - a_[2]) * f
                C(cb if (i ^ j) == 8 else ca, alpha * (0.35 + 0.5 * (z + 1) / 2)).set()
                _oval(cx + x * R, cy + y * R, R / 60 * 0.9).fill()
        for x, y, z in verts:
            _glow(cx + x * R, cy + y * R, 0, R * 0.06, mix(cc, WHITE, 0.4), alpha * 0.9)


PARTICLE = [("dna", "DNA Helix", dna), ("torus", "Torus", torus), ("vortex", "Vortex", vortex),
            ("wavegrid", "Wave Grid", wavegrid), ("pcube", "Particle Cube", pcube), ("geodesic", "Geodesic", geodesic),
            ("swarm", "Swarm", swarm), ("fireflies", "Fireflies", fireflies), ("orbitals", "Orbitals", orbitals),
            ("lissajous", "Lissajous", lissajous), ("rose", "Rose Curve", rose), ("morph", "Shape Morph", morph),
            ("rain", "Data Rain", rain), ("radialeq", "Radial EQ", radialeq), ("magnet", "Magnetic Field", magnet),
            ("fountain", "Fountain", fountain), ("ripple", "Ripple", ripple), ("mobius", "Möbius", mobius),
            ("jellyfish", "Jellyfish", jellyfish), ("tesseract", "Tesseract", tesseract)]
LOOKS += [(k, n) for k, n, _ in PARTICLE]
DRAW.update({k: f for k, _, f in PARTICLE})
# picker tabs
GROUPS = [("Classic", [k for k, _ in LOOKS[:12]]), ("Cosmic", [k for k, _, _ in COSMIC]),
          ("Particles", [k for k, _, _ in PARTICLE])]


# =========================================================================== halo family (owner, 9 Dec): all circular, HUD-style
def _ring(cx, cy, r, lw, col, a, dash=None, phase=0.0):
    C, *_ = _C()
    p = _oval(cx, cy, r)
    p.setLineWidth_(lw)
    if dash:
        p.setLineDash_count_phase_(dash, len(dash), phase)
    C(col, a).set()
    p.stroke()


def _arc(cx, cy, r, a0, a1, lw, col, a, cap=1):
    C, *_ = _C()
    p = NSBezierPath.bezierPath()
    p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), r, a0, a1)
    p.setLineWidth_(lw)
    p.setLineCapStyle_(cap)
    C(col, a).set()
    p.stroke()


def _ticks(cx, cy, r1, r2, n, col, a, rot=0.0, lw=0.8, major=0, r3=None):
    C, *_ = _C()
    p = NSBezierPath.bezierPath()
    for i in range(n):
        ang = rot + i * math.tau / n
        ro = (r3 if (major and i % major == 0 and r3) else r2)
        p.moveToPoint_((cx + math.cos(ang) * r1, cy + math.sin(ang) * r1))
        p.lineToPoint_((cx + math.cos(ang) * ro, cy + math.sin(ang) * ro))
    p.setLineWidth_(lw)
    C(col, a).set()
    p.stroke()


def _core(cx, cy, R, lv, ca, alpha, k=1.0):
    C, WHITE, BG, mix = _C()
    with _Add():
        _glow(cx, cy, 0, R * (0.34 + 0.25 * lv) * k, ca, alpha * 0.5)
        _glow(cx, cy, 0, R * (0.11 + 0.1 * lv) * k, WHITE, alpha * 0.95)


def reactor(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    n = 12
    rot = t * (8 + 40 * en)
    for i in range(n):                                    # glowing segments
        a0 = rot + i * 360 / n + 3
        on = 0.55 + 0.45 * math.sin(t * 3 + i * 0.8 + lv * 4)
        _arc(cx, cy, R * 0.72, a0, a0 + 360 / n - 6, R * 0.14, mix(ca, WHITE, 0.2), alpha * (0.25 + 0.5 * on), cap=0)
    _ring(cx, cy, R * 0.92, 1.0, ca, alpha * 0.5)
    _ring(cx, cy, R * 0.52, 1.2, mix(ca, WHITE, 0.4), alpha * 0.7)
    _ticks(cx, cy, R * 0.97, R * 1.04, 48, WHITE, alpha * 0.35, math.radians(-rot * 0.3))
    _core(cx, cy, R, lv, ca, alpha, 1.2)


def radar(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    sweep = (t * (70 + 200 * en)) % 360
    for k in range(1, 4):
        _ring(cx, cy, R * 0.3 * k, 0.8, ca, alpha * 0.3)
    _ring(cx, cy, R * 0.95, 1.4, ca, alpha * 0.6)
    _ticks(cx, cy, R * 0.95, R * 1.02, 72, WHITE, alpha * 0.25, 0, major=6, r3=R * 1.08)
    with _Add():
        for k in range(24):                               # fading sweep trail
            a = sweep - k * 2.2
            _arc(cx, cy, R * 0.47, a, a + 2.4, R * 0.94, ca, alpha * 0.22 * (1 - k / 24) ** 2, cap=0)
        _line(cx, cy, cx + math.cos(math.radians(sweep)) * R * 0.95,
              cy + math.sin(math.radians(sweep)) * R * 0.95, mix(ca, WHITE, 0.5), alpha * 0.9, 1.4)
        for i, (u, v, w) in enumerate(_PARTICLES[:9]):    # blips light up when the beam passes
            ang = u * 360
            age = ((sweep - ang) % 360) / 360
            r = R * (0.2 + 0.7 * v)
            x, y = cx + math.cos(math.radians(ang)) * r, cy + math.sin(math.radians(ang)) * r
            _glow(x, y, 0, R * 0.07, mix(ca, WHITE, 0.4), alpha * (1 - age) ** 3)
    _core(cx, cy, R, lv, ca, alpha, 0.6)


def chrono(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    _ticks(cx, cy, R * 0.86, R * 0.93, 60, WHITE, alpha * 0.4, -math.pi / 2, major=5, r3=R * 1.0, lw=1.0)
    _ring(cx, cy, R * 1.04, 0.8, ca, alpha * 0.35)
    s = (t * (1 + 4 * en)) % 60
    _arc(cx, cy, R * 0.78, -90, -90 + s * 6, 2.0, ca, alpha * 0.85)                      # seconds sweep
    _arc(cx, cy, R * 0.68, -90, -90 + (t * 0.5 % 360), 4.0, cb, alpha * 0.55)
    _arc(cx, cy, R * 0.58, -90, -90 + (t * 0.05 * 360 / 60 % 360) + 40, 6.0, cc, alpha * 0.45)
    a = math.radians(-90 + s * 6)
    with _Add():
        _glow(cx + math.cos(a) * R * 0.78, cy + math.sin(a) * R * 0.78, 0, R * 0.08, mix(ca, WHITE, 0.5), alpha)
    _core(cx, cy, R, lv, ca, alpha, 0.8)


def gyro(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    sp = 1 + 3 * en + 2 * lv
    for k, (rf, lw, gaps, speed, col) in enumerate(((0.98, 2.4, 3, 30, ca), (0.84, 1.6, 2, -45, cb), (0.70, 3.0, 4, 60, cc),
                                                     (0.56, 1.2, 1, -90, mix(ca, WHITE, 0.4)))):
        base = t * speed * sp
        span = 360 / gaps
        for g in range(gaps):
            a0 = base + g * span
            _arc(cx, cy, R * rf, a0, a0 + span * 0.72, lw, col, alpha * 0.75)
            with _Add():
                ang = math.radians(a0 + span * 0.72)
                _glow(cx + math.cos(ang) * R * rf, cy + math.sin(ang) * R * rf, 0, R * 0.05, col, alpha * 0.7)
    _core(cx, cy, R, lv, ca, alpha, 0.9)


def sonar(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    per = 2.4 - 1.2 * en
    for k in range(4):
        ph = ((t + k * per / 4) % per) / per
        _ring(cx, cy, R * (0.15 + 0.88 * ph), 1.0 + 2.5 * (1 - ph) * (1 + lv), mix(ca, cb, ph), alpha * (1 - ph) ** 1.3 * 0.9)
    _ring(cx, cy, R * 1.02, 0.8, WHITE, alpha * 0.18, [2, 5], t * 20)
    _core(cx, cy, R, lv, ca, alpha, 0.9)


def iris(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    open_ = 0.35 + 0.18 * math.sin(t * 0.8) + 0.25 * lv
    blades = 9
    rot = t * 0.15
    for i in range(blades):                                 # iris blades as offset arcs
        a = rot + i * math.tau / blades
        bx, by = cx + math.cos(a) * R * open_, cy + math.sin(a) * R * open_
        p = NSBezierPath.bezierPath()
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((bx, by), R * 0.62,
                                                                      math.degrees(a) + 95, math.degrees(a) + 175)
        p.setLineWidth_(1.3)
        C(mix(ca, cc, i / blades), alpha * 0.7).set()
        p.stroke()
    _ring(cx, cy, R * 0.98, 2.0, ca, alpha * 0.6)
    _ring(cx, cy, R * 0.9, 0.7, WHITE, alpha * 0.3, [3, 3], t * 10)
    _core(cx, cy, R, lv, ca, alpha, open_ * 2)


def eclipse(o, cx, cy, R, alpha):
    C, WHITE, BG, mix = _C()
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    lv, en = o.level, o.energy
    with _Add():
        _glow(cx, cy, R * 0.45, R * (1.0 + 0.15 * lv), ca, alpha * 0.45)
        for i in range(90):                                 # corona streamers
            ang = i * math.tau / 90
            ln = R * (0.55 + 0.25 * (0.5 + 0.5 * math.sin(t * (0.9 + 2 * en) + i * 2.3)) * (1 + 0.8 * lv))
            _line(cx + math.cos(ang) * R * 0.5, cy + math.sin(ang) * R * 0.5, cx + math.cos(ang) * ln,
                  cy + math.sin(ang) * ln, mix(ca, WHITE, 0.3), alpha * 0.18, 1.0)
    C(BG, alpha).set()
    _oval(cx, cy, R * 0.5).fill()
    with _Add():
        _ring(cx, cy, R * 0.505, 1.6, mix(ca, WHITE, 0.7), alpha * 0.95)
        a = math.radians((t * 25) % 360)                    # diamond-ring flash
        _spark(cx + math.cos(a) * R * 0.505, cy + math.sin(a) * R * 0.505, R * (0.18 + 0.15 * lv), ca, alpha * 0.9, 1.0)


def portal(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    sp = 0.8 + 2.5 * en + 1.5 * lv
    with _Add():
        for k in range(6):                                  # spiral arms swirling inward
            p = NSBezierPath.bezierPath()
            for j in range(40):
                f = j / 39
                ang = k * math.tau / 6 + f * 4.0 + t * sp
                r = R * 0.92 * (1 - f) ** 0.8
                (p.moveToPoint_ if j == 0 else p.lineToPoint_)((cx + math.cos(ang) * r, cy + math.sin(ang) * r))
            p.setLineWidth_(1.1)
            C((ca, cb, cc)[k % 3], alpha * 0.55).set()
            p.stroke()
    _ring(cx, cy, R * 0.95, 2.6, ca, alpha * 0.7)
    _ring(cx, cy, R * 1.03, 0.7, WHITE, alpha * 0.3, [6, 4], -t * 30)
    _core(cx, cy, R, lv, ca, alpha, 0.8)


def mandala(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    for layer, (n, rf, cr, sp, col) in enumerate(((12, 0.62, 0.36, 0.05, ca), (8, 0.42, 0.3, -0.08, cb),
                                                  (6, 0.22, 0.2, 0.12, cc))):
        rot = t * sp * (1 + 3 * en)
        for i in range(n):
            a = rot + i * math.tau / n
            _ring(cx + math.cos(a) * R * rf, cy + math.sin(a) * R * rf, R * cr * (1 + 0.08 * lv), 0.8, col,
                  alpha * (0.35 + 0.15 * layer))
    _ring(cx, cy, R * 0.99, 1.4, ca, alpha * 0.6)
    _core(cx, cy, R, lv, ca, alpha, 0.8)


def compass(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    rot = math.sin(t * 0.4) * 0.35 + t * 0.6 * en
    _ticks(cx, cy, R * 0.88, R * 0.94, 72, WHITE, alpha * 0.3, rot, major=9, r3=R * 1.0)
    _ring(cx, cy, R * 1.03, 1.2, ca, alpha * 0.55)
    _ring(cx, cy, R * 0.8, 0.7, cb, alpha * 0.4)
    for k in range(8):                                       # rose points
        a = rot + k * math.pi / 4
        ln = R * (0.72 if k % 2 == 0 else 0.45) * (1 + 0.1 * lv)
        w = 0.14 if k % 2 == 0 else 0.2
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((cx + math.cos(a) * ln, cy + math.sin(a) * ln))
        p.lineToPoint_((cx + math.cos(a + math.pi / 2) * R * w * 0.5, cy + math.sin(a + math.pi / 2) * R * w * 0.5))
        p.lineToPoint_((cx + math.cos(a - math.pi / 2) * R * w * 0.5, cy + math.sin(a - math.pi / 2) * R * w * 0.5))
        p.closePath()
        C(ca if k == 0 else mix(cb, WHITE, 0.3), alpha * (0.85 if k == 0 else 0.4)).set()
        p.fill()
    _core(cx, cy, R, lv, ca, alpha, 0.6)


def voicering(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    with _Add():
        for k, (rf, amp, f, col) in enumerate(((0.8, 0.08, 7, ca), (0.72, 0.06, 11, cb), (0.88, 0.05, 5, cc))):
            p = NSBezierPath.bezierPath()
            for i in range(121):
                a = i * math.tau / 120
                d = amp * (0.3 + 1.7 * lv) * math.sin(a * f + t * (2 + k + 3 * en)) * math.sin(a * 3 - t)
                r = R * (rf + d)
                (p.moveToPoint_ if i == 0 else p.lineToPoint_)((cx + math.cos(a) * r, cy + math.sin(a) * r))
            p.closePath()
            p.setLineWidth_(1.4)
            C(col, alpha * 0.75).set()
            p.stroke()
    _ring(cx, cy, R * 1.02, 0.7, WHITE, alpha * 0.2)
    _core(cx, cy, R, lv, ca, alpha, 0.9)


def hexshield(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    s = R * 0.13
    NSGraphicsContext.saveGraphicsState()
    _oval(cx, cy, R * 0.94).addClip()
    for q in range(-8, 9):
        for r_ in range(-8, 9):
            x = cx + s * 1.5 * q
            y = cy + s * math.sqrt(3) * (r_ + q / 2)
            d = math.hypot(x - cx, y - cy) / R
            if d > 1.0:
                continue
            wave = 0.5 + 0.5 * math.sin(d * 8 - t * (2 + 4 * en))
            hx = NSBezierPath.bezierPath()
            for k in range(6):
                a = k * math.pi / 3
                (hx.moveToPoint_ if k == 0 else hx.lineToPoint_)((x + math.cos(a) * s * 0.9, y + math.sin(a) * s * 0.9))
            hx.closePath()
            hx.setLineWidth_(0.7)
            C(mix(ca, cc, d), alpha * (0.12 + 0.5 * wave * (1 - d * 0.6) + 0.2 * lv)).set()
            hx.stroke()
    NSGraphicsContext.restoreGraphicsState()
    _ring(cx, cy, R * 0.96, 2.0, ca, alpha * 0.7)
    _core(cx, cy, R, lv, ca, alpha, 0.7)


def tracks(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    sp = 1 + 3 * en + 2 * lv
    for k in range(5):
        rf = 0.35 + 0.15 * k
        _ring(cx, cy, R * rf, 0.6, WHITE, alpha * 0.14)
        for j in range(1 + k % 3):
            a = t * sp * (0.9 - 0.13 * k) * (1 if k % 2 else -1) + j * math.tau / (1 + k % 3) + k
            col = (ca, cb, cc)[k % 3]
            x, y = cx + math.cos(a) * R * rf, cy + math.sin(a) * R * rf
            with _Add():
                _arc(cx, cy, R * rf, math.degrees(a) - (25 if k % 2 else -25), math.degrees(a), 2.0, col, alpha * 0.5)
                _glow(x, y, 0, R * 0.07, col, alpha * 0.9)
            C(WHITE, alpha).set()
            _oval(x, y, R / 60 * 1.6).fill()
    _core(cx, cy, R, lv, ca, alpha, 0.7)


def reticle(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    rot = t * (20 + 80 * en)
    for k in range(4):
        a0 = rot + k * 90 + 15
        _arc(cx, cy, R * 0.95, a0, a0 + 60, 2.0, ca, alpha * 0.8)
    for k in range(3):
        a0 = -rot * 1.5 + k * 120
        _arc(cx, cy, R * 0.78, a0, a0 + 80, 1.0, cb, alpha * 0.6)
    g = R * (0.22 + 0.08 * math.sin(t * 2) + 0.15 * lv)       # crosshair with breathing gap
    for a in (0, 90, 180, 270):
        ar = math.radians(a)
        _line(cx + math.cos(ar) * g, cy + math.sin(ar) * g, cx + math.cos(ar) * R * 0.62,
              cy + math.sin(ar) * R * 0.62, WHITE, alpha * 0.55, 1.0)
    _ticks(cx, cy, R * 1.02, R * 1.07, 36, WHITE, alpha * 0.3, math.radians(rot * 0.2))
    _core(cx, cy, R, lv, ca, alpha, 0.55)


def spectrum(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    n = 72
    rot = t * (15 + 60 * en)
    with _Add():
        for i in range(n):
            hue = (i / n + t * 0.05) % 1.0
            import colorsys
            col = colorsys.hsv_to_rgb(hue, 0.55, 1.0)
            a0 = rot + i * 360 / n
            h = 0.5 + 0.5 * math.sin(t * 3 + i * 0.5)
            _arc(cx, cy, R * (0.84 + 0.04 * h * (1 + 2 * lv)), a0, a0 + 360 / n - 1.2, R * 0.1, col, alpha * 0.55, cap=0)
    _ring(cx, cy, R * 0.68, 0.8, WHITE, alpha * 0.35)
    _ring(cx, cy, R * 1.0, 0.8, WHITE, alpha * 0.25, [2, 4], t * 15)
    _core(cx, cy, R, lv, ca, alpha, 0.85)


def neon(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    flick = 1.0 if (int(t * 7) % 23) else 0.55                 # rare neon flicker
    with _Add():
        for rf, col in ((0.9, ca), (0.7, cc)):
            r = R * rf * (1 + 0.04 * lv)
            _glow(cx, cy, r - R * 0.12, r + R * 0.12, col, alpha * 0.18 * flick)
            _ring(cx, cy, r, 6.0, col, alpha * 0.25 * flick)
            _ring(cx, cy, r, 2.0, mix(col, WHITE, 0.7), alpha * 0.95 * flick)
        a0 = (t * (60 + 200 * en)) % 360
        _arc(cx, cy, R * 0.8, a0, a0 + 40, 1.4, WHITE, alpha * 0.8)
    _core(cx, cy, R, lv, ca, alpha, 0.7)


def loader(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    for k, (rf, n, sp, col) in enumerate(((0.95, 12, 1.0, ca), (0.75, 8, -1.4, cb), (0.55, 6, 2.0, cc))):
        head = (t * sp * (1 + 2 * en + lv) * n / 2) % n
        for i in range(n):
            d = (head - i) % n
            a = math.tau * i / n - math.pi / 2
            x1, y1 = cx + math.cos(a) * R * rf * 0.8, cy + math.sin(a) * R * rf * 0.8
            x2, y2 = cx + math.cos(a) * R * rf, cy + math.sin(a) * R * rf
            _line(x1, y1, x2, y2, col, alpha * (0.15 + 0.8 * (1 - d / n) ** 2), 2.6 - 0.5 * k)
    _core(cx, cy, R, lv, ca, alpha, 0.5)


def plasma(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    rnd = random.Random(int(t * 14))                           # electric arcs re-strike ~14x a second
    with _Add():
        _glow(cx, cy, R * 0.6, R * 1.0, ca, alpha * 0.2)
        for k in range(3):
            p = NSBezierPath.bezierPath()
            for i in range(73):
                a = i * math.tau / 72
                r = R * (0.82 + rnd.uniform(-0.05, 0.05) * (1 + 2 * lv + en))
                (p.moveToPoint_ if i == 0 else p.lineToPoint_)((cx + math.cos(a) * r, cy + math.sin(a) * r))
            p.setLineWidth_(1.0 + 0.4 * k)
            C(mix(ca, WHITE, 0.3 * k), alpha * (0.35 + 0.2 * k)).set()
            p.stroke()
        for j in range(3 + int(4 * lv)):                        # bolts to the core
            a = rnd.uniform(0, math.tau)
            p = NSBezierPath.bezierPath()
            p.moveToPoint_((cx, cy))
            for s in range(1, 7):
                r = R * 0.82 * s / 6
                aa = a + rnd.uniform(-0.18, 0.18)
                p.lineToPoint_((cx + math.cos(aa) * r, cy + math.sin(aa) * r))
            p.setLineWidth_(0.8)
            C(mix(cb, WHITE, 0.5), alpha * 0.6).set()
            p.stroke()
    _core(cx, cy, R, lv, ca, alpha, 1.0)


def corona(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    warm = mix(ca, (1.0, 0.75, 0.35), 0.35)
    with _Add():
        for i in range(64):
            a = i * math.tau / 64 + t * 0.05
            ln = R * (0.62 + 0.3 * (0.5 + 0.5 * math.sin(t * 1.4 + i * 1.7)) * (0.7 + 0.6 * lv) + 0.05 * en)
            p = NSBezierPath.bezierPath()
            p.moveToPoint_((cx + math.cos(a - 0.03) * R * 0.45, cy + math.sin(a - 0.03) * R * 0.45))
            p.lineToPoint_((cx + math.cos(a) * ln, cy + math.sin(a) * ln))
            p.lineToPoint_((cx + math.cos(a + 0.03) * R * 0.45, cy + math.sin(a + 0.03) * R * 0.45))
            p.closePath()
            C(warm, alpha * 0.25).set()
            p.fill()
        _glow(cx, cy, 0, R * 0.55, warm, alpha * 0.7)
    _ring(cx, cy, R * 0.47, 1.2, mix(warm, WHITE, 0.6), alpha * 0.8)
    _ring(cx, cy, R * 1.02, 0.7, WHITE, alpha * 0.2, [1, 6], t * 8)
    _core(cx, cy, R, lv, warm, alpha, 0.9)


def vinyl(o, cx, cy, R, alpha):
    C, WHITE, mix, t, ca, cb, cc, lv, en = _pctx(o)
    rot = t * (40 + 150 * en + 100 * lv)
    for k in range(14):
        rf = 0.36 + 0.045 * k
        _ring(cx, cy, R * rf, 0.6, WHITE, alpha * (0.1 + 0.06 * (k % 3 == 0)))
    with _Add():
        for s in (0, 180):                                       # light reflection that turns with the record
            _arc(cx, cy, R * 0.6, rot + s, rot + s + 35, R * 0.48, ca, alpha * 0.08, cap=0)
    _ring(cx, cy, R * 0.98, 2.0, mix(ca, WHITE, 0.3), alpha * 0.65)
    _ring(cx, cy, R * 0.3, R * 0.06, cb, alpha * 0.6)
    _core(cx, cy, R, lv, ca, alpha, 0.55)


HALOS = [("reactor", "Reactor", reactor), ("radar", "Radar", radar), ("chrono", "Chrono", chrono), ("gyro", "Gyro", gyro),
         ("sonar", "Sonar", sonar), ("iris", "Iris", iris), ("eclipse", "Eclipse", eclipse), ("portal", "Portal", portal),
         ("mandala", "Mandala", mandala), ("compass", "Compass", compass), ("voicering", "Voice Ring", voicering),
         ("hexshield", "Hex Shield", hexshield), ("tracks", "Orbit Tracks", tracks), ("reticle", "Reticle", reticle),
         ("spectrum", "Spectrum", spectrum), ("neon", "Neon", neon), ("loader", "Loader", loader),
         ("plasma", "Plasma", plasma), ("corona", "Corona", corona), ("vinyl", "Vinyl", vinyl)]
DRAW.update({k: f for k, _, f in HALOS})
_NAMES = dict(LOOKS)
_NAMES.update({k: n for k, n, _ in HALOS})
# owner rule (9 Dec): only circular looks, Halo style first. Non-circular ones are no longer offered.
GROUPS = [("Halo", ["halo"] + [k for k, _, _ in HALOS]),
          ("Orbs", ["atom", "nebula", "sphere", "aurora", "wave", "metal", "prism", "cluster"]),
          ("Cosmic", ["supernova", "starburst", "stardust", "planetary", "orbitals", "rose", "radialeq", "ripple"])]
LOOKS = [(k, _NAMES[k]) for _, ks in GROUPS for k in ks]


# =========================================================================== studio: 50 more circular looks, built from layers
_THEMES = {
    "base": None,                                            # follows ULTRON's live palette (mood colours)
    "gold": ((1.0, 0.80, 0.35), (1.0, 0.58, 0.20), (1.0, 0.94, 0.78)),
    "emerald": ((0.25, 0.95, 0.65), (0.10, 0.70, 0.55), (0.70, 1.0, 0.85)),
    "crimson": ((1.0, 0.32, 0.38), (0.85, 0.15, 0.35), (1.0, 0.70, 0.65)),
    "ice": ((0.70, 0.92, 1.0), (0.45, 0.75, 1.0), (0.95, 0.98, 1.0)),
    "rose": ((1.0, 0.50, 0.78), (0.80, 0.40, 1.0), (1.0, 0.80, 0.92)),
    "sunset": ((1.0, 0.55, 0.30), (1.0, 0.35, 0.55), (0.65, 0.40, 1.0)),
    "aqua": ((0.20, 0.95, 0.95), (0.20, 0.60, 1.0), (0.75, 1.0, 0.95)),
    "violet": ((0.65, 0.50, 1.0), (0.45, 0.30, 0.95), (0.90, 0.80, 1.0)),
    "mono": ((0.92, 0.94, 1.0), (0.65, 0.68, 0.75), (1.0, 1.0, 1.0)),
    "lime": ((0.70, 1.0, 0.30), (0.30, 0.90, 0.50), (0.95, 1.0, 0.75)),
}


def _cols(o, theme):
    base = o.palette()
    th_ = _THEMES.get(theme)
    if not th_:
        return base
    C, WHITE, BG, mix = _C()
    return tuple(mix(c, b, 0.12) for c, b in zip(th_, base))


def _L_ring(c, rf=0.95, lw=1.2, dash=None, sp=0.0, ci=0, a=0.6):
    p = c["t"] * sp * 360 * (1 + 2 * c["en"])
    _ring(c["cx"], c["cy"], c["R"] * rf * (1 + 0.03 * c["lv"]), lw, c["col"][ci], c["al"] * a, dash, p % 1000)


def _L_arcs(c, rf=0.9, n=3, frac=0.6, lw=2.0, sp=0.1, ci=0, a=0.8, head=True):
    base = math.degrees(c["t"] * sp * math.tau * (1 + 2 * c["en"] + c["lv"]))
    span = 360 / n
    for i in range(n):
        a0 = base + i * span
        _arc(c["cx"], c["cy"], c["R"] * rf, a0, a0 + span * frac, lw, c["col"][ci], c["al"] * a)
        if head:
            ang = math.radians(a0 + span * frac)
            with _Add():
                _glow(c["cx"] + math.cos(ang) * c["R"] * rf, c["cy"] + math.sin(ang) * c["R"] * rf, 0, c["R"] * 0.05,
                      c["col"][ci], c["al"] * 0.8)


def _L_ticks(c, r1=0.9, r2=0.97, n=60, sp=0.0, ci=2, a=0.35, major=0, r3=1.03, lw=0.8):
    _ticks(c["cx"], c["cy"], c["R"] * r1, c["R"] * r2, n, c["col"][ci], c["al"] * a, c["t"] * sp, lw, major, c["R"] * r3)


def _L_dots(c, rf=0.8, n=36, sp=0.1, size=1.4, ci=0, a=0.8, tw=True):
    C, *_ = _C()
    with _Add():
        for i in range(n):
            ang = i * math.tau / n + c["t"] * sp * (1 + 2 * c["en"])
            k = (0.35 + 0.65 * _twinkle(c["t"], 1.5 + (i % 5) * 0.4, i)) if tw else 1.0
            C(c["col"][ci], c["al"] * a * k).set()
            _oval(c["cx"] + math.cos(ang) * c["R"] * rf, c["cy"] + math.sin(ang) * c["R"] * rf,
                  c["R"] / 60 * size * (1 + 0.4 * c["lv"])).fill()


def _L_wave(c, rf=0.8, amp=0.06, f=6, sp=1.0, ci=0, a=0.75, lw=1.3):
    C, *_ = _C()
    p = NSBezierPath.bezierPath()
    for i in range(145):
        ang = i * math.tau / 144
        d = amp * (0.5 + 1.5 * c["lv"]) * math.sin(ang * f + c["t"] * sp * (1 + 2 * c["en"]))
        r = c["R"] * (rf + d)
        (p.moveToPoint_ if i == 0 else p.lineToPoint_)((c["cx"] + math.cos(ang) * r, c["cy"] + math.sin(ang) * r))
    p.closePath()
    p.setLineWidth_(lw)
    with _Add():
        C(c["col"][ci], c["al"] * a).set()
        p.stroke()


def _L_poly(c, rf=0.8, sides=3, sp=0.05, ci=1, a=0.6, lw=1.2, star=0):
    C, *_ = _C()
    rot = c["t"] * sp * math.tau * (1 + 2 * c["en"])
    p = NSBezierPath.bezierPath()
    pts = sides * (2 if star else 1)
    for i in range(pts + 1):
        ang = rot + i * math.tau / pts - math.pi / 2
        r = c["R"] * rf * (star if (star and i % 2) else 1.0) * (1 + 0.05 * c["lv"])
        (p.moveToPoint_ if i == 0 else p.lineToPoint_)((c["cx"] + math.cos(ang) * r, c["cy"] + math.sin(ang) * r))
    p.setLineWidth_(lw)
    p.setLineJoinStyle_(1)
    with _Add():
        C(c["col"][ci], c["al"] * a).set()
        p.stroke()


def _L_spokes(c, r1=0.3, r2=0.85, n=24, sp=0.02, ci=1, a=0.4, pulse=True, lw=0.9):
    for i in range(n):
        ang = i * math.tau / n + c["t"] * sp * math.tau
        k = (0.5 + 0.5 * math.sin(c["t"] * 3 + i * 1.3)) if pulse else 1.0
        re = r1 + (r2 - r1) * (0.55 + 0.45 * k) * (1 + 0.3 * c["lv"])
        with _Add():
            _line(c["cx"] + math.cos(ang) * c["R"] * r1, c["cy"] + math.sin(ang) * c["R"] * r1,
                  c["cx"] + math.cos(ang) * c["R"] * re, c["cy"] + math.sin(ang) * c["R"] * re, c["col"][ci],
                  c["al"] * a, lw)


def _L_pulse(c, n=3, per=2.4, ci=0, a=0.8, r0=0.15, r1=1.0, lw=2.0):
    per = per / (1 + c["en"])
    for k in range(n):
        ph = ((c["t"] + k * per / n) % per) / per
        _ring(c["cx"], c["cy"], c["R"] * (r0 + (r1 - r0) * ph), lw * (1 - ph) + 0.5, c["col"][ci], c["al"] * a * (1 - ph) ** 1.4)


def _L_sweep(c, rf=0.95, width=40, sp=0.25, ci=0, a=0.25):
    base = math.degrees(c["t"] * sp * math.tau * (1 + 2 * c["en"]))
    with _Add():
        for k in range(12):
            a0 = base - k * width / 12
            _arc(c["cx"], c["cy"], c["R"] * rf / 2, a0, a0 + width / 12 + 0.5, c["R"] * rf, c["col"][ci],
                 c["al"] * a * (1 - k / 12) ** 2, cap=0)


def _L_petals(c, rf=0.5, n=8, pr=0.35, sp=0.03, ci=1, a=0.4, lw=0.8):
    rot = c["t"] * sp * math.tau * (1 + 2 * c["en"])
    for i in range(n):
        ang = rot + i * math.tau / n
        _ring(c["cx"] + math.cos(ang) * c["R"] * rf, c["cy"] + math.sin(ang) * c["R"] * rf,
              c["R"] * pr * (1 + 0.08 * c["lv"]), lw, c["col"][ci], c["al"] * a)


def _L_spiral(c, arms=4, turns=1.2, sp=0.15, ci=1, a=0.5, lw=1.0, rf=0.9):
    C, *_ = _C()
    for k in range(arms):
        p = NSBezierPath.bezierPath()
        for j in range(50):
            f = j / 49
            ang = k * math.tau / arms + f * turns * math.tau + c["t"] * sp * math.tau * (1 + 2 * c["en"] + c["lv"])
            r = c["R"] * rf * f
            (p.moveToPoint_ if j == 0 else p.lineToPoint_)((c["cx"] + math.cos(ang) * r, c["cy"] + math.sin(ang) * r))
        p.setLineWidth_(lw)
        with _Add():
            C(c["col"][(ci + k) % 3], c["al"] * a).set()
            p.stroke()


def _L_bars(c, rf=0.45, n=48, depth=0.4, ci=0, a=0.8, lw=2.0, sp=3.0):
    for i in range(n):
        ang = i * math.tau / n - math.pi / 2
        h = 0.5 + 0.5 * math.sin(c["t"] * sp + i * 0.7) * math.sin(c["t"] * 1.1 + i * 0.31)
        h = depth * h * (0.5 + 1.3 * c["lv"])
        with _Add():
            _line(c["cx"] + math.cos(ang) * c["R"] * rf, c["cy"] + math.sin(ang) * c["R"] * rf,
                  c["cx"] + math.cos(ang) * c["R"] * (rf + 0.04 + h), c["cy"] + math.sin(ang) * c["R"] * (rf + 0.04 + h),
                  c["col"][ci if i % 2 else (ci + 1) % 3], c["al"] * a, lw)


def _L_orbiters(c, rf=0.7, n=3, sp=0.3, ci=0, size=1.8, trail=30):
    C, *_ = _C()
    with _Add():
        for i in range(n):
            base = c["t"] * sp * math.tau * (1 + 2 * c["en"] + c["lv"]) + i * math.tau / n
            _arc(c["cx"], c["cy"], c["R"] * rf, math.degrees(base) - trail, math.degrees(base), size * 0.9,
                 c["col"][(ci + i) % 3], c["al"] * 0.5)
            x, y = c["cx"] + math.cos(base) * c["R"] * rf, c["cy"] + math.sin(base) * c["R"] * rf
            _glow(x, y, 0, c["R"] * 0.06 * size / 1.8, c["col"][(ci + i) % 3], c["al"])
            C((1, 1, 1), c["al"]).set()
            _oval(x, y, c["R"] / 60 * size * 0.7).fill()


def _L_polar(c, rings=5, rays=12, ci=2, a=0.12, rf=0.95):
    for k in range(1, rings + 1):
        _ring(c["cx"], c["cy"], c["R"] * rf * k / rings, 0.5, c["col"][ci], c["al"] * a)
    for i in range(rays):
        ang = i * math.tau / rays
        _line(c["cx"], c["cy"], c["cx"] + math.cos(ang) * c["R"] * rf, c["cy"] + math.sin(ang) * c["R"] * rf,
              c["col"][ci], c["al"] * a, 0.5)


def _L_disc(c, rf=0.9, ci=1, a=0.25):
    C, WHITE, BG, mix = _C()
    g = NSGradient.alloc().initWithColors_([C(c["col"][ci], c["al"] * a), C(c["col"][ci], c["al"] * a * 0.3),
                                            C(c["col"][ci], 0.0)])
    g.drawFromCenter_radius_toCenter_radius_options_((c["cx"], c["cy"]), 0, (c["cx"], c["cy"]), c["R"] * rf, 0)


def _L_core(c, kind="glow", ci=0, k=1.0):
    C, WHITE, BG, mix = _C()
    cx, cy, R, lv, al = c["cx"], c["cy"], c["R"], c["lv"], c["al"]
    col = c["col"][ci]
    if kind == "star":
        with _Add():
            _glow(cx, cy, 0, R * 0.3 * k, col, al * 0.5)
        _spark(cx, cy, R * (0.3 + 0.25 * lv) * k, col, al, 1.1)
    elif kind == "disc":
        C(BG, al).set()
        _oval(cx, cy, R * 0.22 * k).fill()
        _ring(cx, cy, R * 0.22 * k, 1.4, mix(col, WHITE, 0.5), al * (0.7 + 0.3 * lv))
    elif kind == "ring":
        _ring(cx, cy, R * (0.14 + 0.06 * lv) * k, 2.0, mix(col, WHITE, 0.5), al)
        with _Add():
            _glow(cx, cy, 0, R * 0.25 * k, col, al * 0.5)
    else:
        _core(cx, cy, R, lv, col, al, k)


_L = {"ring": _L_ring, "arcs": _L_arcs, "ticks": _L_ticks, "dots": _L_dots, "wave": _L_wave, "poly": _L_poly,
      "spokes": _L_spokes, "pulse": _L_pulse, "sweep": _L_sweep, "petals": _L_petals, "spiral": _L_spiral,
      "bars": _L_bars, "orbiters": _L_orbiters, "polar": _L_polar, "disc": _L_disc, "core": _L_core}


def _studio(theme, layers):
    def draw(o, cx, cy, R, alpha):
        c = {"cx": cx, "cy": cy, "R": R, "t": time.time() - o.t0, "lv": o.level, "en": o.energy, "al": alpha,
             "col": _cols(o, theme)}
        for name, kw in layers:
            _L[name](c, **kw)
    return draw


def _l(name, **kw):
    return (name, kw)


STUDIO_SPECS = [
    ("aurum", "Aurum", "gold", [_l("disc", a=0.18), _l("ring", rf=0.98, lw=2.2), _l("ticks", n=72, major=6, sp=0.05),
                                 _l("arcs", rf=0.8, n=2, frac=0.4, sp=0.12, ci=1), _l("core", kind="star")]),
    ("emerald_eye", "Emerald Eye", "emerald", [_l("ring", rf=0.95, lw=1.4), _l("petals", rf=0.38, n=12, pr=0.38, a=0.35),
                                               _l("ring", rf=0.3, lw=2.0, ci=2), _l("core")]),
    ("crimson_core", "Crimson Core", "crimson", [_l("pulse", n=3), _l("arcs", rf=0.9, n=4, frac=0.5, sp=-0.1),
                                                 _l("core", kind="ring")]),
    ("frost", "Frost", "ice", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("spokes", r1=0.2, r2=0.9, n=36, sp=0.01, a=0.5), _l("poly", rf=0.6, sides=6, sp=0.02),
                               _l("poly", rf=0.6, sides=6, sp=-0.02, ci=2, a=0.4), _l("core", kind="star", ci=2)]),
    ("lotus", "Lotus", "rose", [_l("petals", rf=0.45, n=8, pr=0.45, a=0.45), _l("petals", rf=0.25, n=8, pr=0.25, sp=-0.05, ci=2),
                                _l("ring", rf=0.97, lw=1.0), _l("core")]),
    ("dusk", "Dusk", "sunset", [_l("disc", a=0.2), _l("wave", rf=0.8, amp=0.05, f=5), _l("wave", rf=0.7, amp=0.04, f=8, sp=-1.4, ci=1),
                                _l("wave", rf=0.9, amp=0.03, f=3, sp=0.6, ci=2), _l("core")]),
    ("lagoon", "Lagoon", "aqua", [_l("pulse", n=4, per=3.0, lw=1.4), _l("dots", rf=0.92, n=48, sp=0.05), _l("core", kind="ring")]),
    ("amethyst", "Amethyst", "violet", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("poly", rf=0.9, sides=5, star=0.45, sp=0.03, a=0.7),
                                         _l("ring", rf=0.95, lw=1.0, dash=[3, 4], sp=0.05), _l("core", kind="star")]),
    ("silver_dial", "Silver Dial", "mono", [_l("ticks", r1=0.85, r2=0.92, n=120, major=10, r3=1.0, a=0.45),
                                            _l("arcs", rf=0.75, n=1, frac=0.25, sp=0.3, lw=2.6), _l("ring", rf=0.6, lw=0.8),
                                            _l("core", kind="disc")]),
    ("acid", "Acid", "lime", [_l("bars", rf=0.42, n=64, depth=0.5), _l("ring", rf=0.38, lw=1.4), _l("core")]),
    ("sentinel", "Sentinel", "base", [_l("polar", rings=4, rays=8), _l("sweep", width=50), _l("ring", rf=0.97, lw=1.6),
                                      _l("core", kind="ring")]),
    ("triad", "Triad", "base", [_l("poly", rf=0.85, sides=3, sp=0.04, ci=0, lw=1.6), _l("poly", rf=0.85, sides=3, sp=-0.04, ci=1, lw=1.6),
                                _l("ring", rf=0.85, lw=0.8, ci=2), _l("core")]),
    ("cog", "Cog", "gold", [_l("ticks", r1=0.78, r2=0.95, n=24, sp=0.15, ci=0, a=0.8, lw=5.0), _l("ring", rf=0.78, lw=2.0, ci=1),
                            _l("ticks", r1=0.38, r2=0.5, n=12, sp=-0.3, ci=2, a=0.7, lw=4.0), _l("core", kind="disc")]),
    ("stellar_wheel", "Stellar Wheel", "ice", [_l("spokes", r1=0.15, r2=0.95, n=12, sp=0.05, pulse=False, a=0.35),
                                               _l("dots", rf=0.95, n=12, sp=0.05, size=2.4, tw=False), _l("ring", rf=0.55, lw=1.0),
                                               _l("core", kind="star")]),
    ("whirl", "Whirl", "violet", [_l("spiral", arms=6, turns=0.8, sp=0.2), _l("ring", rf=0.92, lw=2.0), _l("core")]),
    ("bloom", "Bloom", "rose", [_l("petals", rf=0.55, n=6, pr=0.4, sp=0.02, a=0.5), _l("petals", rf=0.55, n=6, pr=0.4, sp=-0.02, ci=1, a=0.4),
                                _l("core", kind="star", ci=2)]),
    ("beacon", "Beacon", "crimson", [_l("sweep", width=30, sp=0.4, a=0.35), _l("ring", rf=0.95, lw=1.2), _l("ring", rf=0.5, lw=0.8),
                                     _l("pulse", n=2, per=1.8, r1=0.5), _l("core", kind="ring")]),
    ("atoll", "Atoll", "aqua", [_l("wave", rf=0.75, amp=0.08, f=12, sp=1.5, lw=1.0), _l("wave", rf=0.75, amp=0.08, f=12, sp=-1.5, ci=1, lw=1.0),
                                _l("ring", rf=0.95, lw=0.8, dash=[1, 3]), _l("core")]),
    ("zen", "Zen", "mono", [_l("ring", rf=0.85, lw=6.0, a=0.15), _l("arcs", rf=0.85, n=1, frac=0.85, sp=0.03, lw=3.0, a=0.7),
                            _l("core", k=0.7)]),
    ("hypno", "Hypno", "base", [_l("pulse", n=7, per=4.0, lw=1.2, a=0.6, r0=0.05), _l("spiral", arms=2, turns=2.0, sp=0.3, a=0.4)]),
    ("solstice", "Solstice", "sunset", [_l("spokes", r1=0.32, r2=0.95, n=48, a=0.45), _l("ring", rf=0.3, lw=2.2), _l("core", ci=0, k=1.3)]),
    ("ember", "Ember", "gold", [_l("disc", a=0.3, ci=1), _l("dots", rf=0.7, n=24, sp=-0.08, size=1.8), _l("dots", rf=0.5, n=16, sp=0.12, ci=1),
                                _l("core", ci=0)]),
    ("glacier", "Glacier", "ice", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("poly", rf=0.95, sides=6, sp=0.0, lw=1.0, a=0.5), _l("poly", rf=0.75, sides=6, sp=0.03, lw=1.0),
                                   _l("poly", rf=0.55, sides=6, sp=-0.03, ci=2), _l("core", kind="star", ci=2)]),
    ("matrix_ring", "Matrix Ring", "lime", [_l("dots", rf=0.95, n=60, sp=0.0), _l("dots", rf=0.8, n=48, sp=0.03),
                                            _l("dots", rf=0.65, n=36, sp=-0.05), _l("dots", rf=0.5, n=24, sp=0.08), _l("core")]),
    ("pulse_mono", "Heartbeat", "crimson", [_l("wave", rf=0.7, amp=0.035, f=14, sp=5.0, lw=2.0), _l("pulse", n=2, per=1.0, r0=0.2, r1=0.7, lw=2.5), _l("ring", rf=0.95, lw=0.8),
                                            _l("core", kind="ring")]),
    ("sapphire", "Sapphire", "base", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("poly", rf=0.88, sides=8, sp=0.02, lw=1.0, a=0.5), _l("poly", rf=0.88, sides=4, sp=-0.04, lw=1.4),
                                      _l("disc", a=0.25), _l("core", kind="star")]),
    ("vortex_ring", "Vortex Ring", "aqua", [_l("arcs", rf=0.95, n=8, frac=0.3, sp=0.3, lw=1.4), _l("arcs", rf=0.8, n=6, frac=0.3, sp=-0.4, ci=1),
                                            _l("arcs", rf=0.65, n=4, frac=0.3, sp=0.5, ci=2), _l("core")]),
    ("nova_ring", "Nova Ring", "violet", [_l("pulse", n=2, per=2.0, lw=3.0), _l("spokes", r1=0.5, r2=0.9, n=60, a=0.3),
                                          _l("core", kind="star")]),
    ("crown", "Crown", "gold", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("poly", rf=0.9, sides=12, star=0.75, sp=0.02, lw=1.4), _l("ring", rf=0.6, lw=1.0, dash=[2, 3], sp=-0.05),
                                _l("core", kind="star", ci=2)]),
    ("tide", "Tide", "ice", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("wave", rf=0.9, amp=0.03, f=4, sp=0.8), _l("wave", rf=0.75, amp=0.04, f=5, sp=-1.0, ci=1),
                             _l("wave", rf=0.6, amp=0.05, f=6, sp=1.2, ci=2), _l("wave", rf=0.45, amp=0.06, f=7, sp=-1.4), _l("core")]),
    ("signal", "Signal", "emerald", [_l("bars", rf=0.55, n=36, depth=0.35, lw=3.0), _l("ring", rf=0.5, lw=1.0), _l("pulse", n=2, r1=0.5),
                                     _l("core")]),
    ("orrery", "Orrery", "base", [_l("ring", rf=0.9, lw=0.6, a=0.3), _l("ring", rf=0.65, lw=0.6, a=0.3), _l("ring", rf=0.4, lw=0.6, a=0.3),
                                  _l("orbiters", rf=0.9, n=1, sp=0.08), _l("orbiters", rf=0.65, n=2, sp=-0.15, ci=1),
                                  _l("orbiters", rf=0.4, n=1, sp=0.3, ci=2), _l("core", kind="star")]),
    ("halo_gold", "Halo Gold", "gold", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                        _l("ring", rf=0.74, lw=0.8, dash=[1.5, 3.5], sp=0.14, ci=1), _l("arcs", rf=0.92, n=1, frac=0.15, sp=0.15),
                                        _l("core")]),
    ("halo_rose", "Halo Rose", "rose", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                        _l("ring", rf=0.62, lw=2.2, dash=[60, 20], sp=-0.2, ci=1), _l("arcs", rf=0.92, n=1, frac=0.15, sp=0.15),
                                        _l("core")]),
    ("halo_emerald", "Halo Emerald", "emerald", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                                 _l("ring", rf=0.74, lw=0.8, dash=[1.5, 3.5], sp=0.14, ci=1), _l("ticks", n=4, r1=1.04, r2=1.12, a=0.6, sp=0.05),
                                                 _l("core")]),
    ("halo_ice", "Halo Ice", "ice", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                     _l("ring", rf=0.62, lw=2.2, dash=[60, 20], sp=-0.2, ci=1), _l("dots", rf=0.5, n=24, sp=0.1), _l("core")]),
    ("halo_crimson", "Halo Crimson", "crimson", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("arcs", rf=0.86, n=3, frac=0.7, sp=-0.09, lw=1.4),
                                                 _l("ring", rf=0.74, lw=0.8, dash=[1.5, 3.5], sp=0.14, ci=1), _l("core")]),
    ("halo_violet", "Halo Violet", "violet", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                              _l("poly", rf=0.62, sides=6, sp=0.03, lw=1.0, ci=1), _l("core")]),
    ("halo_mono", "Halo Mono", "mono", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                        _l("ring", rf=0.74, lw=0.8, dash=[1.5, 3.5], sp=0.14), _l("ring", rf=0.62, lw=2.2, dash=[60, 20], sp=-0.2),
                                        _l("core")]),
    ("halo_sunset", "Halo Sunset", "sunset", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09, ci=1),
                                              _l("ring", rf=0.74, lw=0.8, dash=[1.5, 3.5], sp=0.14, ci=2), _l("sweep", rf=0.7, width=30, a=0.2),
                                              _l("core")]),
    ("halo_aqua", "Halo Aqua", "aqua", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                        _l("pulse", n=2, r1=0.7, lw=1.2), _l("core")]),
    ("halo_lime", "Halo Lime", "lime", [_l("ring", rf=0.98, lw=0.6, dash=[2, 6], sp=0.05), _l("ring", rf=0.86, lw=1.4, dash=[30, 8, 4, 8], sp=-0.09),
                                        _l("bars", rf=0.5, n=40, depth=0.2, lw=1.6), _l("core")]),
    ("dharma", "Dharma Wheel", "gold", [_l("ring", rf=0.92, lw=2.4), _l("spokes", r1=0.25, r2=0.92, n=8, sp=0.03, pulse=False, a=0.7, lw=2.0),
                                        _l("ring", rf=0.25, lw=2.0, ci=1), _l("ticks", r1=0.95, r2=1.04, n=8, sp=0.03, lw=3.0, a=0.7, ci=0),
                                        _l("core", kind="disc", k=0.8)]),
    ("snowflake", "Snowflake", "ice", [_l("spokes", r1=0.0, r2=0.9, n=6, sp=0.02, pulse=False, a=0.7, lw=1.4),
                                       _l("poly", rf=0.45, sides=6, star=0.6, sp=0.02, lw=1.0), _l("dots", rf=0.9, n=6, sp=0.02, size=2.4, tw=False),
                                       _l("ring", rf=0.98, lw=0.6, dash=[1, 4])]),
    ("sunburst", "Sunburst", "sunset", [_l("disc", a=0.3, ci=0), _l("spokes", r1=0.35, r2=0.98, n=32, sp=-0.01, a=0.5, lw=2.0),
                                        _l("core", ci=0, k=1.4)]),
    ("galaxy_ring", "Galaxy Ring", "violet", [_l("dots", rf=0.85, n=90, sp=0.04, size=1.0), _l("dots", rf=0.75, n=70, sp=-0.06, size=0.9, ci=1),
                                              _l("dots", rf=0.65, n=50, sp=0.08, size=0.8, ci=2), _l("core", kind="star")]),
    ("pendulum", "Pendulum", "mono", [_l("ring", rf=0.95, lw=1.0), _l("orbiters", rf=0.95, n=1, sp=0.25, trail=90),
                                      _l("orbiters", rf=0.6, n=1, sp=-0.35, ci=1, trail=90), _l("core", kind="disc")]),
    ("kaleido", "Kaleidoscope", "base", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("poly", rf=0.9, sides=3, sp=0.03, a=0.5), _l("poly", rf=0.9, sides=3, sp=-0.05, ci=1, a=0.5),
                                         _l("poly", rf=0.7, sides=4, sp=0.06, ci=2, a=0.5), _l("poly", rf=0.5, sides=5, sp=-0.08, a=0.5),
                                         _l("core")]),
    ("starfort", "Star Fort", "emerald", [_l("ring", rf=1.0, lw=1.0, a=0.45), _l("poly", rf=0.95, sides=8, star=0.7, sp=0.0, lw=1.6), _l("ring", rf=0.6, lw=1.0, dash=[4, 3], sp=0.1),
                                          _l("core", kind="star")]),
    ("aether", "Aether", "aqua", [_l("disc", a=0.18), _l("spiral", arms=3, turns=0.6, sp=0.08, a=0.45, lw=2.0),
                                  _l("ring", rf=0.95, lw=0.7, dash=[2, 5], sp=0.05), _l("core", kind="ring")]),
]
STUDIO = [(k, n, _studio(th_, ls)) for k, n, th_, ls in STUDIO_SPECS]
DRAW.update({k: f for k, _, f in STUDIO})
_NAMES.update({k: n for k, n, _ in STUDIO})
GROUPS[2] = ("Cosmic", ["supernova", "starburst", "stardust", "planetary", "orbitals", "radialeq", "ripple"])
GROUPS = GROUPS[:3] + [("Studio I", [k for k, _, _ in STUDIO[:25]]), ("Studio II", [k for k, _, _ in STUDIO[25:]])]
LOOKS = [(k, _NAMES[k]) for _, ks in GROUPS for k in ks]


# owner (9 Dec 02:35): bring back EVERY earlier look; drop the near-identical Halo colour copies
_NAMES.update({k: n for k, n, _ in COSMIC})
_NAMES.update({k: n for k, n, _ in PARTICLE})
_NAMES.update({"stars": "Nebula Star", "cluster": "Star Cluster", "galaxy": "Galaxy", "knot": "Ribbon"})
_STUDIO_KEEP = [k for k, _, _ in STUDIO if not k.startswith("halo_")]
GROUPS = [("Classic", ["atom", "galaxy", "nebula", "sphere", "halo", "aurora", "knot", "wave", "metal", "prism", "stars",
                       "cluster"]),
          ("Halo", [k for k, _, _ in HALOS]),
          ("Cosmic", [k for k, _, _ in COSMIC]),
          ("Particles", [k for k, _, _ in PARTICLE]),
          ("Studio I", _STUDIO_KEEP[:20]),
          ("Studio II", _STUDIO_KEEP[20:])]
LOOKS = [(k, _NAMES[k]) for _, ks in GROUPS for k in ks]


# ---- richer bodies so the studio looks don't all read as "thin rings + dot"
def _L_glass(c, rf=0.55, ci=1):
    C, WHITE, BG, mix = _C()
    cx, cy, R, al = c["cx"], c["cy"], c["R"] * rf * (1 + 0.06 * c["lv"]), c["al"]
    col = c["col"][ci]
    g = NSGradient.alloc().initWithColors_([C(mix(col, WHITE, 0.55), al * 0.9), C(col, al * 0.55), C(mix(col, BG, 0.7), al * 0.85)])
    g.drawInBezierPath_relativeCenterPosition_(_oval(cx, cy, R), (-0.35, 0.45))
    hg = NSGradient.alloc().initWithColors_([C(WHITE, al * 0.55), C(WHITE, 0.0)])
    hg.drawInBezierPath_relativeCenterPosition_(_oval(cx - R * 0.35, cy - R * 0.4, R * 0.35), (0, 0))


def _L_blob(c, rf=0.55, ci=0, a=0.55):
    C, WHITE, BG, mix = _C()
    t, lv = c["t"], c["lv"]
    p = NSBezierPath.bezierPath()
    for i in range(73):
        ang = i * math.tau / 72
        d = 0.07 * math.sin(ang * 3 + t * 1.3) + 0.05 * math.sin(ang * 5 - t * 1.9) + 0.06 * lv * math.sin(ang * 7 + t * 6)
        r = c["R"] * rf * (1 + d)
        (p.moveToPoint_ if i == 0 else p.lineToPoint_)((c["cx"] + math.cos(ang) * r, c["cy"] + math.sin(ang) * r))
    p.closePath()
    g = NSGradient.alloc().initWithColors_([C(mix(c["col"][ci], WHITE, 0.4), c["al"] * a), C(c["col"][(ci + 1) % 3], c["al"] * a * 0.6)])
    g.drawInBezierPath_angle_(p, math.degrees(t * 0.4))


def _L_dust(c, rf=0.85, ci=0, a=0.7, n=120):
    C, *_ = _C()
    t = c["t"]
    with _Add():
        for i, (u, v, w) in enumerate(_PARTICLES[:n]):
            ang = u * math.tau + t * (0.1 + 0.3 * w) * (1 + 2 * c["en"])
            r = c["R"] * rf * math.sqrt(v)
            C(c["col"][i % 3], c["al"] * a * (0.3 + 0.7 * _twinkle(t, 1 + 2 * w, u * 20))).set()
            _oval(c["cx"] + math.cos(ang) * r, c["cy"] + math.sin(ang) * r, c["R"] / 60 * (0.5 + 1.0 * w)).fill()


def _L_segments(c, rf=0.8, n=8, ci=0, a=0.55, th=0.12, sp=0.05):
    base = math.degrees(c["t"] * sp * math.tau * (1 + 2 * c["en"]))
    for i in range(n):
        a0 = base + i * 360 / n + 4
        on = 0.5 + 0.5 * math.sin(c["t"] * 2.4 + i * 1.1 + c["lv"] * 5)
        _arc(c["cx"], c["cy"], c["R"] * rf, a0, a0 + 360 / n - 8, c["R"] * th, c["col"][(ci + i) % 3],
             c["al"] * a * (0.4 + 0.6 * on), cap=0)


def _L_fillpetals(c, n=6, rf=0.42, pr=0.32, ci=0, a=0.28, sp=0.03):
    C, *_ = _C()
    rot = c["t"] * sp * math.tau * (1 + 2 * c["en"])
    with _Add():
        for i in range(n):
            ang = rot + i * math.tau / n
            C(c["col"][(ci + i) % 3], c["al"] * a).set()
            _oval(c["cx"] + math.cos(ang) * c["R"] * rf, c["cy"] + math.sin(ang) * c["R"] * rf,
                  c["R"] * pr * (1 + 0.1 * c["lv"])).fill()


_L.update({"glass": _L_glass, "blob": _L_blob, "dust": _L_dust, "segments": _L_segments, "fillpetals": _L_fillpetals})
_BODIES = [[_l("glass")], [_l("blob")], [_l("dust")], [_l("segments")], [_l("fillpetals")],
           [_l("blob", rf=0.4, ci=1), _l("dust", rf=0.9, n=60)], [_l("glass", rf=0.4, ci=0)],
           [_l("segments", rf=0.6, n=12, th=0.08, sp=-0.08)]]
_rebuilt = []
for _i, (k, n, th_, ls) in enumerate(STUDIO_SPECS):
    if k.startswith("halo_"):
        _rebuilt.append((k, n, th_, ls))
        continue
    body = _BODIES[_i % len(_BODIES)]
    # body goes behind the line work, the core stays on top
    _rebuilt.append((k, n, th_, body + ls))
STUDIO = [(k, n, _studio(th_, ls)) for k, n, th_, ls in _rebuilt]
DRAW.update({k: f for k, _, f in STUDIO})


# =========================================================================== 100 NEW (owner, 9 Dec 02:40)
# Five families, each its own renderer with many settings, so every look really differs:
#   Arc Reactor (HUD power cores) · Nebulae · Starfields · Planets · Deep Space (galaxies, wormholes, remnants...)
_PAL = {
    "cyan": ((0.45, 0.90, 1.0), (0.25, 0.60, 1.0), (0.85, 0.97, 1.0)),
    "gold": ((1.0, 0.78, 0.30), (1.0, 0.55, 0.18), (1.0, 0.93, 0.75)),
    "red": ((1.0, 0.30, 0.25), (0.95, 0.55, 0.15), (1.0, 0.80, 0.70)),
    "violet": ((0.70, 0.45, 1.0), (0.45, 0.30, 1.0), (0.92, 0.85, 1.0)),
    "white": ((0.92, 0.96, 1.0), (0.70, 0.80, 1.0), (1.0, 1.0, 1.0)),
    "green": ((0.40, 1.0, 0.60), (0.15, 0.80, 0.70), (0.85, 1.0, 0.90)),
    "magenta": ((1.0, 0.35, 0.75), (0.65, 0.30, 1.0), (1.0, 0.80, 0.95)),
    "teal": ((0.25, 0.95, 0.85), (0.20, 0.55, 0.95), (0.80, 1.0, 0.95)),
    "orange": ((1.0, 0.55, 0.20), (1.0, 0.30, 0.35), (1.0, 0.85, 0.60)),
    "ice": ((0.75, 0.92, 1.0), (0.50, 0.70, 1.0), (1.0, 1.0, 1.0)),
    "rose": ((1.0, 0.55, 0.65), (0.95, 0.35, 0.55), (1.0, 0.85, 0.88)),
    "emerald": ((0.25, 0.90, 0.55), (0.20, 0.65, 0.95), (0.80, 1.0, 0.85)),
}


def _pc(o, pal):
    """Fixed family colour, nudged by ULTRON's live mood palette so she still 'feels' up/down days."""
    C, WHITE, BG, mix = _C()
    base = o.palette()
    return tuple(mix(c, b, 0.15) for c, b in zip(_PAL[pal], base))


def _env(o):
    return time.time() - o.t0, o.level, o.energy


# ---------------------------------------------------------------- 1. ARC REACTOR family
def _poly_path(cx, cy, r, sides, rot):
    p = NSBezierPath.bezierPath()
    for i in range(sides + 1):
        a = rot + i * math.tau / sides - math.pi / 2
        (p.moveToPoint_ if i == 0 else p.lineToPoint_)((cx + math.cos(a) * r, cy + math.sin(a) * r))
    p.closePath()
    return p


def _reactor(s):
    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        ca, cb, cc = _pc(o, s["pal"])
        boost = 1 + 0.6 * lv + 0.4 * en
        # metal casing
        g = NSGradient.alloc().initWithColors_([C((0.32, 0.34, 0.38), alpha), C((0.10, 0.11, 0.13), alpha),
                                                C((0.22, 0.23, 0.26), alpha)])
        g.drawInBezierPath_angle_(_oval(cx, cy, R * 0.98), 60)
        C(BG, alpha).set()
        _oval(cx, cy, R * 0.86).fill()
        _ring(cx, cy, R * 0.98, 1.2, (0.75, 0.78, 0.85), alpha * 0.6)
        if s["outer"] == "bolts":
            for i in range(s["bolts"]):
                a = i * math.tau / s["bolts"] + 0.2
                C((0.65, 0.68, 0.74), alpha * 0.9).set()
                _oval(cx + math.cos(a) * R * 0.92, cy + math.sin(a) * R * 0.92, R * 0.025).fill()
        elif s["outer"] == "ticks":
            _ticks(cx, cy, R * 0.88, R * 0.95, 60, (0.7, 0.75, 0.8), alpha * 0.5, t * 0.05)
        # coils / segments
        n = s["n"]
        rot = t * s["spin"] * (1 + 2 * en)
        with _Add():
            _glow(cx, cy, R * 0.3, R * 0.9, ca, alpha * 0.18 * boost)
        for i in range(n):
            a0 = math.degrees(rot) + i * 360 / n
            span = 360 / n
            pulse = 0.6 + 0.4 * math.sin(t * 3 + i * (6.28 / n) * s["wave"])
            if s["coil"] == "block":
                _arc(cx, cy, R * 0.70, a0 + 3, a0 + span - 3, R * 0.17, mix(ca, WHITE, 0.15), alpha * (0.35 + 0.45 * pulse), cap=0)
                with _Add():
                    _arc(cx, cy, R * 0.70, a0 + 3, a0 + span - 3, R * 0.22, ca, alpha * 0.18 * pulse * boost, cap=0)
            elif s["coil"] == "coil":
                for k in range(6):
                    aa = math.radians(a0 + span * (0.15 + 0.7 * k / 5))
                    with _Add():
                        _line(cx + math.cos(aa) * R * 0.56, cy + math.sin(aa) * R * 0.56, cx + math.cos(aa) * R * 0.82,
                              cy + math.sin(aa) * R * 0.82, mix(cb, WHITE, 0.3), alpha * (0.3 + 0.6 * pulse), 1.6)
            else:
                aa = math.radians(a0 + span / 2)
                with _Add():
                    _glow(cx + math.cos(aa) * R * 0.7, cy + math.sin(aa) * R * 0.7, 0, R * 0.08, ca, alpha * pulse)
                C(WHITE, alpha * pulse).set()
                _oval(cx + math.cos(aa) * R * 0.7, cy + math.sin(aa) * R * 0.7, R * 0.022).fill()
        # inner bright ring + shape
        with _Add():
            _ring(cx, cy, R * 0.44, R * 0.05, ca, alpha * 0.5 * boost)
            _ring(cx, cy, R * 0.44, 1.6, mix(ca, WHITE, 0.6), alpha * 0.95)
            if s["shape"]:
                p = _poly_path(cx, cy, R * 0.40, s["shape"], -rot * s["inner"])
                p.setLineWidth_(R * 0.045)
                p.setLineJoinStyle_(1)
                C(mix(cc, WHITE, 0.3), alpha * 0.85).set()
                p.stroke()
            _glow(cx, cy, 0, R * (0.36 + 0.12 * lv), mix(ca, WHITE, 0.4), alpha * 0.85 * boost)
            _glow(cx, cy, 0, R * (0.15 + 0.08 * lv), WHITE, alpha)
        if s["sweep"]:
            a0 = math.degrees(t * 1.2 * (1 + 2 * en))
            with _Add():
                _arc(cx, cy, R * 0.92, a0, a0 + 40, 2.0, mix(ca, WHITE, 0.5), alpha * 0.8)
    return draw


_R_NAMES = ["Arc Prime", "Arc Classic", "Tri-Core", "Hex Core", "Penta Core", "Gold Core", "Crimson Core", "Violet Core",
            "White Dwarf Core", "Ion Core", "Fusion Cell", "Plasma Cell", "Repulsor", "Pulse Core", "Nano Core",
            "Titan Core", "Quantum Core", "Photon Core", "Reactor X", "Overdrive"]
_R_PALS = ["cyan", "cyan", "cyan", "teal", "ice", "gold", "red", "violet", "white", "teal", "orange", "magenta", "cyan",
           "green", "ice", "gold", "violet", "white", "red", "orange"]
REACTORS = []
for _i, _nm in enumerate(_R_NAMES):
    _s = {"pal": _R_PALS[_i], "n": [10, 12, 8, 6, 5, 10, 9, 14, 12, 16, 8, 10, 12, 7, 18, 6, 11, 13, 8, 20][_i],
          "shape": [0, 3, 3, 6, 5, 3, 0, 4, 0, 6, 3, 0, 5, 3, 0, 6, 4, 3, 3, 0][_i],
          "coil": ["block", "coil", "block", "block", "dots", "coil", "block", "dots", "coil", "block", "dots", "block",
                   "coil", "block", "dots", "block", "coil", "dots", "block", "coil"][_i],
          "outer": ["bolts", "ticks", "bolts", "ring", "ticks", "bolts", "bolts", "ticks", "ring", "bolts", "ticks",
                    "bolts", "ring", "ticks", "bolts", "bolts", "ticks", "ring", "bolts", "ticks"][_i],
          "bolts": [8, 10, 6, 12, 8, 10, 6, 8, 12, 10, 8, 6, 12, 10, 8, 6, 10, 8, 12, 10][_i],
          "spin": [0.0, 0.08, 0.15, -0.12, 0.25, 0.05, -0.2, 0.3, 0.1, -0.35, 0.4, 0.18, -0.08, 0.22, 0.5, -0.15, 0.28,
                   -0.4, 0.6, 0.7][_i],
          "inner": [1, -1.5, 1, -2, 1.5, 1, -1, 2, 1, -2, 1, 1.5, -1, 2, 1, -1, 1.5, -2, 2, 3][_i],
          "wave": [1, 2, 1, 3, 2, 1, 1, 2, 3, 1, 2, 4, 1, 3, 2, 1, 2, 3, 4, 5][_i], "sweep": _i % 3 == 1}
    REACTORS.append(("rx%02d" % _i, _nm, _reactor(_s)))


# ---------------------------------------------------------------- 2. NEBULA family
def _nebula(s):
    rnd = random.Random(s["seed"])
    lobes = []
    for k in range(s["lobes"]):
        if s["shape"] == "ring":
            a = k * math.tau / s["lobes"]
            x, y = math.cos(a) * 0.55, math.sin(a) * 0.5
        elif s["shape"] == "eye":
            a = k * math.tau / s["lobes"]
            x, y = math.cos(a) * 0.6, math.sin(a) * 0.32
        elif s["shape"] == "swirl":
            f = k / max(1, s["lobes"] - 1)
            a = f * 3.5
            x, y = math.cos(a) * f * 0.7, math.sin(a) * f * 0.7
        elif s["shape"] == "twin":
            side = 1 if k % 2 else -1
            x, y = side * rnd.uniform(0.25, 0.55), rnd.uniform(-0.35, 0.35)
        else:
            a, d = rnd.uniform(0, math.tau), math.sqrt(rnd.random()) * 0.5
            x, y = math.cos(a) * d, math.sin(a) * d
        lobes.append((x, y, rnd.uniform(0.3, 0.55), rnd.uniform(0.05, 0.2), rnd.uniform(0, 6.28), k % 3))
    stars = [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.random(), rnd.uniform(0, 6.28)) for _ in range(s["stars"])]

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        cols = _pc(o, s["pal"])
        cols = (cols[0], cols[1], _PAL[s["pal2"]][0])
        sp = 1 + 2 * en + lv
        with _Add():
            for x, y, r, dv, ph, ci in lobes:
                if s["shape"] == "swirl":
                    a = math.atan2(y, x) + t * 0.08 * sp
                    d = math.hypot(x, y)
                    x, y = math.cos(a) * d, math.sin(a) * d
                xx = cx + (x + 0.06 * math.sin(t * dv * sp + ph)) * R
                yy = cy + (y + 0.05 * math.cos(t * dv * sp + ph)) * R
                _glow(xx, yy, 0, R * r * (1 + 0.1 * lv), cols[ci], alpha * s["dens"])
            for x, y, w, ph in stars:
                if x * x + y * y > 0.95:
                    continue
                C(WHITE, alpha * (0.2 + 0.7 * _twinkle(t, 0.8 + 2 * w, ph))).set()
                _oval(cx + x * R, cy + y * R, R / 60 * (0.4 + 1.0 * w)).fill()
            if s["center"] == "star":
                _spark(cx, cy, R * (0.3 + 0.25 * lv), cols[0], alpha, 1.1)
            elif s["center"] == "double":
                for k in (-1, 1):
                    a = t * 0.6 + (k > 0) * math.pi
                    _spark(cx + math.cos(a) * R * 0.12, cy + math.sin(a) * R * 0.12, R * 0.2 * (1 + lv), cols[k > 0], alpha, 1.0)
            elif s["center"] == "pulse":
                ph = (t * 0.6) % 1
                _ring(cx, cy, R * (0.1 + 0.6 * ph), 1.5, mix(cols[0], WHITE, 0.5), alpha * (1 - ph) * 0.7)
                _glow(cx, cy, 0, R * 0.15, WHITE, alpha)
            # sparkles popping in different places
            for k in range(s["pops"]):
                per = 2.0 + 0.4 * k
                cyc = int((t + k) / per)
                pp = ((t + k) % per) / per
                x, y, w, ph = stars[(cyc * 31 + k * 17) % len(stars)]
                if x * x + y * y < 0.9:
                    a = math.sin(math.pi * pp) ** 2
                    _spark(cx + x * R, cy + y * R, R * 0.15 * a, cols[k % 3], alpha * a, 0.9)
    return draw


_N_NAMES = ["Rosette", "Lagoon", "Carina", "Helix Eye", "Cat's Eye", "Veil", "Tarantula", "Crab", "Eagle", "Trifid",
            "Butterfly", "Owl", "Horsehead", "Pillars", "Witch Head", "Flame", "Heart", "Soul", "Bubble", "Ghost"]
NEBULAE = []
for _i, _nm in enumerate(_N_NAMES):
    _s = {"seed": 100 + _i,
          "pal": ["rose", "magenta", "orange", "teal", "green", "violet", "red", "orange", "gold", "magenta", "violet",
                  "teal", "red", "gold", "ice", "orange", "rose", "magenta", "teal", "ice"][_i],
          "pal2": ["teal", "cyan", "violet", "rose", "violet", "cyan", "gold", "cyan", "teal", "cyan", "orange", "violet",
                   "violet", "teal", "violet", "red", "gold", "teal", "rose", "white"][_i],
          "shape": ["round", "round", "swirl", "ring", "eye", "ring", "round", "swirl", "round", "twin", "twin", "ring",
                    "round", "swirl", "eye", "round", "twin", "ring", "ring", "round"][_i],
          "lobes": [9, 8, 12, 14, 10, 16, 11, 12, 8, 10, 12, 12, 7, 10, 9, 8, 10, 14, 18, 6][_i],
          "stars": [70, 90, 110, 60, 50, 80, 120, 70, 90, 80, 60, 70, 100, 80, 70, 90, 60, 80, 50, 110][_i],
          "dens": [0.20, 0.18, 0.16, 0.22, 0.22, 0.14, 0.2, 0.18, 0.2, 0.18, 0.2, 0.2, 0.22, 0.18, 0.15, 0.24, 0.2, 0.18,
                   0.16, 0.12][_i],
          "center": ["star", "double", "star", "pulse", "star", "none", "double", "pulse", "star", "star", "double",
                     "pulse", "none", "star", "pulse", "star", "double", "star", "pulse", "none"][_i],
          "pops": [4, 5, 6, 3, 3, 5, 7, 4, 5, 4, 4, 3, 5, 6, 3, 4, 5, 4, 3, 6][_i]}
    NEBULAE.append(("nb%02d" % _i, _nm, _nebula(_s)))


# ---------------------------------------------------------------- 3. STARFIELD family
def _stars(s):
    rnd = random.Random(s["seed"])
    n = s["n"]
    pts = []
    for _ in range(n):
        u, v = rnd.random() * math.tau, math.acos(2 * rnd.random() - 1)
        d = min(1.0, abs(rnd.gauss(0, s["spread"]))) ** 0.8
        pts.append((math.sin(v) * math.cos(u) * d, math.cos(v) * d, math.sin(v) * math.sin(u) * d, rnd.random() ** 2.5,
                    rnd.uniform(0, 6.28), rnd.random()))

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        cols = _pc(o, s["pal"])
        kind = s["kind"]
        sp = 1 + 2 * en + lv
        with _Add():
            _glow(cx, cy, 0, R * 0.9, cols[1], alpha * 0.08)
            if kind in ("globe", "open"):
                rot = t * 0.15 * sp
                tilt = 0.4
                P = []
                for x, y, z, w, ph, cp in pts:
                    xr = x * math.cos(rot) + z * math.sin(rot)
                    zr = -x * math.sin(rot) + z * math.cos(rot)
                    yr = y * math.cos(tilt) - zr * math.sin(tilt)
                    P.append((zr, xr, yr, w, ph, cp))
                P.sort()
                sc = 0.88 if kind == "globe" else 1.0
                for z, x, y, w, ph, cp in P:
                    dpt = 0.5 + 0.5 * (z + 1) / 2
                    tw = 0.4 + 0.6 * _twinkle(t, 1 + 2 * cp, ph)
                    col = WHITE if cp < 0.5 else cols[int(cp * 7) % 3]
                    r = R / 60 * (0.5 + 1.6 * w) * dpt
                    C(col, alpha * dpt * tw).set()
                    _oval(cx + x * R * sc, cy + y * R * sc, r).fill()
                    if w > s["flare"] and tw > 0.7:
                        _spark(cx + x * R * sc, cy + y * R * sc, r * 6 * tw, col, alpha * (tw - 0.5) * 1.5, 0.7)
            elif kind == "warp":                          # flying through stars
                for x, y, z, w, ph, cp in pts:
                    a = math.atan2(y, x) if (x or y) else ph
                    f = ((t * 0.25 * sp + cp) % 1.0)
                    r1, r2 = R * f ** 2 * 1.0, R * min(1.0, f ** 2 * 1.0 + 0.05 + 0.15 * f)
                    _line(cx + math.cos(a) * r1, cy + math.sin(a) * r1, cx + math.cos(a) * r2, cy + math.sin(a) * r2,
                          cols[int(cp * 3) % 3] if cp > 0.6 else WHITE, alpha * f, 0.6 + 1.2 * f)
            elif kind == "ringed":                        # stars riding circular lanes
                for k in range(s["lanes"]):
                    rr = 0.3 + 0.6 * k / max(1, s["lanes"] - 1)
                    m = 10 + 6 * k
                    for i in range(m):
                        a = i * math.tau / m + t * sp * 0.25 * (1 if k % 2 else -1) / (1 + k * 0.3)
                        tw = 0.4 + 0.6 * _twinkle(t, 1.5 + (i % 4) * 0.5, i + k)
                        x, y = cx + math.cos(a) * R * rr, cy + math.sin(a) * R * rr
                        C(cols[k % 3] if i % 3 else WHITE, alpha * tw).set()
                        _oval(x, y, R / 60 * (0.8 + 0.8 * tw)).fill()
                        if i % 7 == 0 and tw > 0.8:
                            _spark(x, y, R * 0.1 * tw, cols[k % 3], alpha * (tw - 0.6) * 2, 0.7)
            elif kind == "shooting":
                _field(cx, cy, R, t, alpha, n=140, spread=1.0)
                for k in range(s["lanes"]):
                    per = 1.8 + 0.5 * k
                    ph = ((t * sp + k * 0.7) % per) / per
                    a = k * 2.4 + int((t + k * 0.7) / per) * 1.3
                    x0, y0 = cx + math.cos(a) * R * 0.9, cy + math.sin(a) * R * 0.9
                    dx, dy = math.cos(a + math.pi + 0.5), math.sin(a + math.pi + 0.5)
                    hx, hy = x0 + dx * R * 1.6 * ph, y0 + dy * R * 1.6 * ph
                    if (hx - cx) ** 2 + (hy - cy) ** 2 < R * R:
                        _line(hx, hy, hx - dx * R * 0.35, hy - dy * R * 0.35, cols[k % 3], alpha * 0.6 * math.sin(math.pi * ph), 1.4)
                        _glow(hx, hy, 0, R * 0.05, WHITE, alpha * math.sin(math.pi * ph))
            elif kind == "crown":                          # big flaring stars around one bright heart
                m = s["lanes"]
                for i in range(m):
                    a = t * 0.2 * sp + i * math.tau / m
                    x, y = cx + math.cos(a) * R * 0.62, cy + math.sin(a) * R * 0.62
                    tw = 0.6 + 0.4 * math.sin(t * 2 + i)
                    _spark(x, y, R * (0.16 + 0.06 * lv) * tw, cols[i % 3], alpha * tw, 0.9)
                _field(cx, cy, R, t, alpha * 0.8, n=90, spread=1.0)
            elif kind == "spiral":
                for x, y, z, w, ph, cp in pts:
                    d = 0.08 + 0.9 * abs(x)
                    arm = int(cp * s["lanes"])
                    a = arm * math.tau / s["lanes"] + d * 4 + t * 0.15 * sp * (1.4 - d)
                    tw = 0.4 + 0.6 * _twinkle(t, 1 + 2 * w, ph)
                    C(WHITE if cp < 0.4 else cols[arm % 3], alpha * tw * (1.1 - d * 0.6)).set()
                    _oval(cx + math.cos(a) * d * R, cy + math.sin(a) * d * R, R / 60 * (0.5 + 1.3 * w)).fill()
            elif kind == "web":                            # stars linked by faint threads
                P = [(cx + x * R * 0.92, cy + y * R * 0.92, w, ph) for x, y, z, w, ph, cp in pts[:40]]
                for i in range(len(P)):
                    for j in range(i + 1, len(P)):
                        d = math.hypot(P[i][0] - P[j][0], P[i][1] - P[j][1])
                        if d < R * 0.32:
                            _line(P[i][0], P[i][1], P[j][0], P[j][1], cols[(i + j) % 3], alpha * 0.3 * (1 - d / (R * 0.32)), 0.6)
                for x, y, w, ph in P:
                    tw = 0.4 + 0.6 * _twinkle(t, 1 + 2 * w, ph)
                    C(WHITE, alpha * tw).set()
                    _oval(x, y, R / 60 * (0.8 + 1.4 * w)).fill()
            _glow(cx, cy, 0, R * (0.12 + 0.15 * lv), WHITE, alpha * s["core"])
            if s["core"] > 0.5:
                _spark(cx, cy, R * (0.25 + 0.25 * lv), cols[0], alpha * s["core"], 1.0)
    return draw


_S_NAMES = ["Pleiades", "Hyades", "Omega", "Jewel Box", "Hyperspace", "Lightspeed", "Star Lanes", "Halo Lanes",
            "Meteor Shower", "Perseids", "Stellar Crown", "Seven Sisters", "Star Spiral", "Twin Arms", "Star Web",
            "Constellation Net", "Globular Gold", "Blue Giants", "Red Giants", "Diamond Dust"]
STARFIELDS = []
for _i, _nm in enumerate(_S_NAMES):
    _s = {"seed": 300 + _i,
          "kind": ["open", "open", "globe", "globe", "warp", "warp", "ringed", "ringed", "shooting", "shooting", "crown",
                   "crown", "spiral", "spiral", "web", "web", "globe", "open", "globe", "open"][_i],
          "pal": ["ice", "gold", "white", "magenta", "cyan", "violet", "teal", "gold", "white", "orange", "gold", "ice",
                  "violet", "teal", "cyan", "white", "gold", "cyan", "red", "white"][_i],
          "n": [70, 60, 160, 120, 110, 140, 0, 0, 0, 0, 0, 0, 180, 160, 40, 40, 170, 80, 150, 120][_i],
          "spread": [0.6, 0.65, 0.4, 0.45, 0.7, 0.7, 0.5, 0.5, 0.5, 0.5, 0.5, 0.5, 0.6, 0.6, 0.6, 0.6, 0.38, 0.6, 0.42, 0.7][_i],
          "lanes": [0, 0, 0, 0, 0, 0, 4, 6, 3, 5, 6, 7, 3, 2, 0, 0, 0, 0, 0, 0][_i],
          "flare": [0.4, 0.45, 0.55, 0.5, 1, 1, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 0.5, 0.35, 0.5, 0.3][_i],
          "core": [0.3, 0.3, 0.7, 0.6, 0.8, 0.8, 0.6, 0.7, 0.2, 0.2, 0.9, 0.9, 0.7, 0.7, 0.3, 0.3, 0.8, 0.3, 0.6, 0.2][_i]}
    STARFIELDS.append(("sf%02d" % _i, _nm, _stars(_s)))


# ---------------------------------------------------------------- 4. PLANET family
def _planet(s):
    rnd = random.Random(s["seed"])
    spots = [(rnd.uniform(-1, 1), rnd.uniform(-1, 1), rnd.uniform(0.05, 0.18)) for _ in range(14)]

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        c1, c2, c3 = _pc(o, s["pal"])
        pr = R * s["size"] * (1 + 0.04 * lv)
        tilt = s["tilt"]
        _field(cx, cy, R, t, alpha * 0.8, n=70, spread=1.05)
        with _Add():
            _glow(cx, cy, pr * 0.9, pr * 1.35, s["atmo"] and mix(c1, WHITE, 0.3) or c1, alpha * (0.25 + 0.2 * lv))

        def rings(front):
            if not s["rings"]:
                return
            for k in range(s["rings"]):
                rw = pr * (1.45 + 0.18 * k)
                rh = rw * tilt
                rect = NSMakeRect(cx - rw, cy - rh, 2 * rw, 2 * rh)
                p = NSBezierPath.bezierPath()
                p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((0, 0), 1, 0 if front else 180,
                                                                              180 if front else 360)
                from AppKit import NSAffineTransform
                tr = NSAffineTransform.transform()
                tr.translateXBy_yBy_(cx, cy)
                tr.scaleXBy_yBy_(rw, rh)
                p.transformUsingAffineTransform_(tr)
                p.setLineWidth_(pr * (0.08 if k == 0 else 0.04))
                C(mix(c2 if k % 2 else c3, WHITE, 0.2), alpha * (0.55 if front else 0.35)).set()
                p.stroke()
        rings(False)
        # moons behind
        moons = []
        for k in range(s["moons"]):
            a = t * (0.5 + 0.3 * k) * (1 + en) + k * 2.1
            mr = pr * (1.6 + 0.35 * k)
            moons.append((math.sin(a), cx + math.cos(a) * mr, cy + math.sin(a) * mr * 0.3, pr * (0.12 - 0.02 * k)))
        for z, x, y, r in moons:
            if z < 0:
                C(mix(c3, WHITE, 0.4), alpha * 0.7).set()
                _oval(x, y, r).fill()
        # the planet body
        body = _oval(cx, cy, pr)
        NSGraphicsContext.saveGraphicsState()
        body.addClip()
        g = NSGradient.alloc().initWithColors_([C(mix(c1, WHITE, 0.25), alpha), C(c1, alpha), C(mix(c2, BG, 0.4), alpha)])
        g.drawInBezierPath_relativeCenterPosition_(body, (-0.4, 0.4))
        if s["style"] in ("gas", "storm"):
            for k in range(9):
                yy = cy - pr + (k + 0.5) * 2 * pr / 9
                off = math.sin(t * 0.3 + k) * pr * 0.1
                C(c2 if k % 2 else c3, alpha * 0.22).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - pr * 1.3 + off, yy - pr * 0.08, pr * 2.6, pr * 0.16)).fill()
            if s["style"] == "storm":
                sx = cx + math.cos(t * 0.2) * pr * 0.4
                C(mix(c2, (1, 0.4, 0.3), 0.4), alpha * 0.7).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx - pr * 0.2, cy + pr * 0.2, pr * 0.4, pr * 0.2)).fill()
        elif s["style"] in ("rocky", "lava", "ocean", "ice"):
            for x, y, r in spots:
                xx = cx + ((x + t * 0.03) % 2 - 1) * pr
                col = {"rocky": mix(c2, BG, 0.3), "lava": (1.0, 0.55, 0.15), "ocean": mix(c3, (0.3, 0.8, 0.4), 0.5),
                       "ice": WHITE}[s["style"]]
                if s["style"] == "lava":
                    with _Add():
                        _glow(xx, cy + y * pr, 0, pr * r * 1.6, col, alpha * (0.4 + 0.3 * math.sin(t * 2 + x * 9)))
                else:
                    C(col, alpha * 0.45).set()
                    _oval(xx, cy + y * pr, pr * r).fill()
        # night side shadow
        sh = NSGradient.alloc().initWithColors_([C(BG, 0.0), C(BG, 0.0), C(BG, alpha * 0.75)])
        sh.drawFromCenter_radius_toCenter_radius_options_((cx - pr * 0.45, cy - pr * 0.45), 0, (cx - pr * 0.2, cy - pr * 0.2), pr * 1.5, 0)
        NSGraphicsContext.restoreGraphicsState()
        if s["aurora"]:
            with _Add():
                _arc(cx, cy, pr * 0.98, 200, 340, pr * 0.08 * (1 + lv), mix(c3, (0.4, 1.0, 0.6), 0.6), alpha * (0.4 + 0.3 * math.sin(t * 2)))
        _ring(cx, cy, pr, 1.0, mix(c1, WHITE, 0.6), alpha * 0.4)
        rings(True)
        for z, x, y, r in moons:
            if z >= 0:
                C(mix(c3, WHITE, 0.5), alpha * 0.95).set()
                _oval(x, y, r).fill()
    return draw


_P_NAMES = ["Saturnine", "Gas Giant", "Red Storm", "Ice World", "Lava World", "Ocean World", "Desert Moon", "Ringed Ice",
            "Violet Giant", "Emerald World", "Twin Moons", "Aurora World", "Golden Rings", "Crimson Dwarf", "Neptunian",
            "Uranian", "Molten Core", "Frost Rings", "Coral World", "Sunset Giant"]
PLANETS = []
for _i, _nm in enumerate(_P_NAMES):
    _s = {"seed": 500 + _i,
          "pal": ["gold", "orange", "red", "ice", "red", "teal", "gold", "ice", "violet", "emerald", "cyan", "teal", "gold",
                  "red", "cyan", "teal", "orange", "white", "rose", "orange"][_i],
          "style": ["gas", "gas", "storm", "ice", "lava", "ocean", "rocky", "ice", "gas", "ocean", "rocky", "ocean", "gas",
                    "rocky", "gas", "gas", "lava", "ice", "ocean", "storm"][_i],
          "rings": [2, 0, 0, 0, 0, 0, 0, 2, 1, 0, 0, 0, 3, 0, 1, 1, 0, 2, 0, 1][_i],
          "tilt": [0.28, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3, 0.45, 0.22, 0.3, 0.3, 0.3, 0.32, 0.3, 0.18, 0.6, 0.3, 0.38, 0.3, 0.25][_i],
          "moons": [1, 2, 1, 1, 0, 2, 1, 0, 2, 1, 2, 1, 1, 0, 1, 2, 1, 0, 2, 1][_i],
          "size": [0.42, 0.55, 0.55, 0.5, 0.5, 0.52, 0.45, 0.4, 0.45, 0.52, 0.45, 0.52, 0.38, 0.45, 0.45, 0.42, 0.55, 0.4, 0.5, 0.48][_i],
          "atmo": _i % 2 == 0, "aurora": _i in (3, 5, 11, 17)}
    PLANETS.append(("pl%02d" % _i, _nm, _planet(_s)))


# ---------------------------------------------------------------- 5. DEEP SPACE family
def _deep(s):
    rnd = random.Random(s["seed"])
    fil = [(rnd.uniform(0, math.tau), rnd.uniform(0.5, 0.95), rnd.uniform(10, 40), rnd.random()) for _ in range(60)]

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        ca, cb, cc = _pc(o, s["pal"])
        sp = 1 + 2 * en + lv
        kind = s["kind"]
        with _Add():
            if kind == "wormhole":                       # tunnel of rings rushing towards you
                for k in range(16):
                    f = ((k / 16) + t * 0.15 * sp) % 1.0
                    r = R * f ** 1.6
                    off = (1 - f) * R * 0.12
                    x, y = cx + math.cos(t * 0.7) * off, cy + math.sin(t * 0.7) * off
                    _ring(x, y, r, 0.6 + 2.0 * f, (ca, cb, cc)[k % 3], alpha * f * 0.8)
                _glow(cx, cy, 0, R * 0.2, WHITE, alpha * 0.8)
            elif kind == "remnant":                      # supernova shell of glowing filaments
                _glow(cx, cy, R * 0.4, R * 0.95, cb, alpha * 0.12)
                for a, r, span, w in fil:
                    rr = R * r * (1 + 0.03 * math.sin(t + a * 3) + 0.05 * lv)
                    a0 = math.degrees(a) + t * 3
                    _arc(cx, cy, rr, a0, a0 + span, 0.8 + 1.2 * w, (ca, cb, cc)[int(w * 3) % 3], alpha * (0.3 + 0.4 * w))
                _spark(cx, cy, R * (0.15 + 0.2 * lv), cc, alpha, 1.0)
            elif kind == "accretion":                    # face-on disk spiralling into a dark heart
                for k in range(140):
                    u, v, w = _PARTICLES[k]
                    d = 0.3 + 0.65 * u
                    a = v * math.tau + t * sp * (1.6 - d) * 1.2
                    col = mix(ca, cc, d) if k % 3 else mix(cb, WHITE, 0.3)
                    C(col, alpha * (1.1 - d)).set()
                    _oval(cx + math.cos(a) * d * R, cy + math.sin(a) * d * R, R / 60 * (0.6 + 1.4 * w)).fill()
                _glow(cx, cy, R * 0.22, R * 0.5, ca, alpha * 0.5)
            elif kind == "jets":                         # newborn star: disk + twin jets + glow
                for d in (-1, 1):
                    for i in range(26):
                        ph = (t * 0.6 * sp + i / 26) % 1.0
                        r = R * (0.12 + 0.8 * ph)
                        ang = s["angle"] + (0 if d > 0 else math.pi)
                        C(mix(ca, WHITE, 0.3), alpha * (1 - ph) * 0.8).set()
                        _oval(cx + math.cos(ang) * r, cy + math.sin(ang) * r, R / 60 * (2.2 - 1.6 * ph)).fill()
                _ring(cx, cy, R * 0.32, R * 0.05, cb, alpha * 0.45)
                _glow(cx, cy, 0, R * (0.35 + 0.2 * lv), cc, alpha * 0.6)
                _spark(cx, cy, R * 0.3, WHITE, alpha, 1.0)
            elif kind == "magnetar":                     # star with blazing field loops and bursts
                for k in range(8):
                    a = k * math.tau / 8 + t * 0.1
                    p = NSBezierPath.bezierPath()
                    p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_(
                        (cx + math.cos(a) * R * 0.35, cy + math.sin(a) * R * 0.35), R * 0.3, math.degrees(a) - 120, math.degrees(a) + 120)
                    p.setLineWidth_(1.1)
                    C((ca, cb, cc)[k % 3], alpha * 0.5).set()
                    p.stroke()
                ph = (t * 0.5 * sp) % 1.0
                _ring(cx, cy, R * (0.15 + 0.8 * ph), 2.0 * (1 - ph) + 0.5, mix(ca, WHITE, 0.5), alpha * (1 - ph))
                _glow(cx, cy, 0, R * 0.25, ca, alpha * 0.8)
                _spark(cx, cy, R * (0.3 + 0.3 * lv), WHITE, alpha, 1.1)
            elif kind == "galaxy":                       # face-on spiral with N arms and glowing knots
                arms = s["arms"]
                for i, (u, v, w) in enumerate(_PARTICLES):
                    arm = i % arms
                    d = 0.06 + 0.92 * u ** 0.65
                    a = arm * math.tau / arms + d * s["wind"] + t * 0.12 * sp * (1.3 - d) + (v - 0.5) * 0.4
                    col = (1.0, 0.5, 0.7) if i % 19 == 0 else mix(WHITE, (ca, cb)[arm % 2], d)
                    C(col, alpha * (0.35 + 0.6 * (1 - d))).set()
                    _oval(cx + math.cos(a) * d * R, cy + math.sin(a) * d * R, R / 60 * (0.5 + 1.2 * w) * (1.2 - d * 0.5)).fill()
                _glow(cx, cy, 0, R * 0.4, mix(ca, (1.0, 0.85, 0.6), 0.5), alpha * 0.55)
                _glow(cx, cy, 0, R * (0.14 + 0.12 * lv), WHITE, alpha)
            elif kind == "lens":                         # gravitational lens: Einstein ring + arcs
                _field(cx, cy, R, t, alpha, n=80, spread=1.0)
                _ring(cx, cy, R * 0.5, R * 0.05, ca, alpha * 0.35)
                _ring(cx, cy, R * 0.5, 1.2, mix(ca, WHITE, 0.6), alpha * 0.9)
                for k in range(4):
                    a0 = t * 8 + k * 90 + 20
                    _arc(cx, cy, R * (0.68 + 0.05 * k), a0, a0 + 35, 2.0, (cb, cc)[k % 2], alpha * 0.6)
                _glow(cx, cy, 0, R * (0.2 + 0.15 * lv), cc, alpha * 0.8)
            elif kind == "binaryhole":                   # two dark hearts circling, light swirling between
                for k in (0, 1):
                    a = t * 0.8 * sp + k * math.pi
                    x, y = cx + math.cos(a) * R * 0.3, cy + math.sin(a) * R * 0.3
                    _glow(x, y, R * 0.1, R * 0.35, (ca, cb)[k], alpha * 0.55)
                    for j in range(20):
                        aj = a - j * 0.08
                        C((ca, cb)[k], alpha * (1 - j / 20) * 0.6).set()
                        _oval(cx + math.cos(aj) * R * 0.3, cy + math.sin(aj) * R * 0.3, R / 60 * 1.5).fill()
            elif kind == "cosmicweb":
                rnd2 = random.Random(s["seed"])
                nodes = [(cx + rnd2.uniform(-0.8, 0.8) * R, cy + rnd2.uniform(-0.8, 0.8) * R) for _ in range(18)]
                nodes = [(x, y) for x, y in nodes if (x - cx) ** 2 + (y - cy) ** 2 < (R * 0.9) ** 2]
                for i in range(len(nodes)):
                    for j in range(i + 1, len(nodes)):
                        d = math.hypot(nodes[i][0] - nodes[j][0], nodes[i][1] - nodes[j][1])
                        if d < R * 0.55:
                            _line(*nodes[i], *nodes[j], (ca, cb, cc)[(i + j) % 3], alpha * 0.35 * (1 - d / (R * 0.55)), 1.0)
                for i, (x, y) in enumerate(nodes):
                    _glow(x, y, 0, R * (0.07 + 0.03 * math.sin(t * 2 + i)), (ca, cb, cc)[i % 3], alpha * 0.9)
        _ring(cx, cy, R * 1.0, 0.6, WHITE, alpha * 0.08)
    return draw


_D_NAMES = ["Wormhole", "Stargate", "Remnant", "Cassiopeia", "Event Disk", "Inferno Disk", "Protostar", "Herbig Jet",
            "Magnetar", "Neutron Fury", "Whirlpool", "Pinwheel", "Triangulum", "Sombrero Face", "Einstein Ring",
            "Lensing Arc", "Twin Abyss", "Merger", "Cosmic Web", "Filament"]
DEEPSPACE = []
for _i, _nm in enumerate(_D_NAMES):
    _s = {"seed": 700 + _i,
          "kind": ["wormhole", "wormhole", "remnant", "remnant", "accretion", "accretion", "jets", "jets", "magnetar",
                   "magnetar", "galaxy", "galaxy", "galaxy", "galaxy", "lens", "lens", "binaryhole", "binaryhole",
                   "cosmicweb", "cosmicweb"][_i],
          "pal": ["violet", "cyan", "orange", "magenta", "gold", "red", "teal", "ice", "cyan", "violet", "ice", "rose",
                  "teal", "gold", "white", "orange", "violet", "red", "magenta", "teal"][_i],
          "arms": [2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 2, 4, 3, 5, 2, 2, 2, 2, 2, 2][_i],
          "wind": [5, 5, 5, 5, 5, 5, 5, 5, 5, 5, 6.0, 4.0, 5.0, 3.0, 5, 5, 5, 5, 5, 5][_i],
          "angle": [0, 0, 0, 0, 0, 0, -1.2, -0.6, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0][_i]}
    DEEPSPACE.append(("ds%02d" % _i, _nm, _deep(_s)))


# owner (9 Dec 02:40): remove the Halo + Studio sets; keep the earlier looks as they were; add the 100 new in categories
for _fam in (REACTORS, NEBULAE, STARFIELDS, PLANETS, DEEPSPACE):
    DRAW.update({k: f for k, _, f in _fam})
    _NAMES.update({k: n for k, n, _ in _fam})
GROUPS = [("Classic", ["atom", "galaxy", "nebula", "sphere", "halo", "aurora", "knot", "wave", "metal", "prism", "stars",
                       "cluster"]),
          ("Cosmic", [k for k, _, _ in COSMIC]),
          ("Particles", [k for k, _, _ in PARTICLE]),
          ("Arc Reactor", [k for k, _, _ in REACTORS]),
          ("Nebulae", [k for k, _, _ in NEBULAE]),
          ("Starfields", [k for k, _, _ in STARFIELDS]),
          ("Planets", [k for k, _, _ in PLANETS]),
          ("Deep Space", [k for k, _, _ in DEEPSPACE])]
LOOKS = [(k, _NAMES[k]) for _, ks in GROUPS for k in ks]


# =========================================================================== 50 per category (owner, 9 Dec 11:00)
# Classic / Cosmic / Particles get new parametric renderers; the five spec families get 30 more specs each.
_XR = random.Random(2026)
_PALS = list(_PAL)


def _uniq(names, prefix):
    seen, out = set(_NAMES.values()), []
    for n in names:
        m, k = n, 2
        while m in seen:
            m, k = f"{n} {k}", k + 1
        seen.add(m)
        out.append(m)
    return out


# ---------------------------------------------------------------- Classic: glass orbs
def _glassorb(s):
    rnd = random.Random(s["seed"])
    inner = [(rnd.random(), rnd.uniform(0.1, 0.85), rnd.random(), rnd.uniform(0, 6.28)) for _ in range(s["dust"])]

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        ca, cb, cc = _pc(o, s["pal"])
        sp = 1 + 1.5 * en
        with _Add():
            _glow(cx, cy, R * 0.4, R * 1.05, ca, alpha * (0.16 + 0.2 * lv))
        r0 = R * s["size"] * (1 + 0.05 * lv)
        pts = []
        for i in range(97):
            a = i * math.tau / 96
            rr = r0 * (1 + s["amp"] * math.sin(s["lobes"] * a + t * s["spin"] * sp)
                       + s["amp"] * 0.5 * math.sin((s["lobes"] + 2) * a - t * 0.7 * sp))
            pts.append((cx + math.cos(a) * rr, cy + math.sin(a) * rr))
        body = NSBezierPath.bezierPath()
        for i, pt in enumerate(pts):
            (body.moveToPoint_ if i == 0 else body.lineToPoint_)(pt)
        body.closePath()
        NSGraphicsContext.saveGraphicsState()
        body.addClip()
        g = NSGradient.alloc().initWithColors_([C(mix(ca, WHITE, 0.6), alpha), C(cb, alpha), C(mix(cb, BG, 0.6), alpha)])
        g.drawFromCenter_radius_toCenter_radius_options_((cx - r0 * 0.35, cy - r0 * 0.4), 0, (cx, cy), r0 * 1.2, 0)
        with _Add():
            for u, d, z, ph in inner:
                a = u * math.tau + t * (0.3 + z) * s["swirl"] * sp
                C(mix(cc, WHITE, 0.4), alpha * (0.25 + 0.5 * z)).set()
                _oval(cx + math.cos(a) * d * r0, cy + math.sin(a) * d * r0, R / 70 * (0.6 + z)).fill()
            for k in range(s["bands"]):
                yy = cy + r0 * (-0.6 + 1.2 * ((k + 0.5) / s["bands"])) + math.sin(t * 0.5 + k) * r0 * 0.05
                C(WHITE, alpha * 0.05).set()
                NSBezierPath.fillRect_(NSMakeRect(cx - r0, yy, 2 * r0, r0 * 0.06))
        NSGraphicsContext.restoreGraphicsState()
        C(mix(ca, WHITE, 0.5), alpha * 0.5).set()
        body.setLineWidth_(1.0)
        body.stroke()
        C(WHITE, alpha * 0.55).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - r0 * 0.55, cy - r0 * 0.62, r0 * 0.38, r0 * 0.22)).fill()
        for k in range(s["orbits"]):
            tilt = s["tilt"] + k * math.pi / max(1, s["orbits"]) + t * 0.05 * sp
            rx, ry = R * (0.82 + 0.06 * k), R * 0.26
            p = NSBezierPath.bezierPath()
            for i in range(73):
                th = i * math.tau / 72
                x, y = rx * math.cos(th), ry * math.sin(th)
                q = (cx + x * math.cos(tilt) - y * math.sin(tilt), cy + x * math.sin(tilt) + y * math.cos(tilt))
                (p.moveToPoint_ if i == 0 else p.lineToPoint_)(q)
            p.setLineWidth_(0.8)
            C((ca, cc, cb)[k % 3], alpha * 0.45).set()
            p.stroke()
            th = t * (0.8 + 0.3 * k) * sp + k
            x, y = rx * math.cos(th), ry * math.sin(th)
            with _Add():
                _glow(cx + x * math.cos(tilt) - y * math.sin(tilt), cy + x * math.sin(tilt) + y * math.cos(tilt), 0,
                      R * 0.07, mix((ca, cc, cb)[k % 3], WHITE, 0.4), alpha)
        with _Add():
            if s["core"] == "spark":
                _spark(cx, cy, R * (0.22 + 0.15 * lv), ca, alpha * 0.8, 1.0)
            elif s["core"] == "pulse":
                ph = (t * 0.5) % 1
                _ring(cx, cy, r0 * (0.2 + 0.7 * ph), 1.2, mix(ca, WHITE, 0.5), alpha * (1 - ph) * 0.6)
            elif s["core"] == "glow":
                _glow(cx, cy, 0, r0 * 0.5, mix(ca, WHITE, 0.5), alpha * 0.5)
    return draw


_CL_NAMES = ["Glass Pearl", "Moonstone", "Opal", "Sapphire Glass", "Ruby Drop", "Amber Bead", "Jade", "Amethyst Glass", "Topaz",
             "Aquamarine", "Rose Quartz", "Obsidian", "Crystal Ball", "Dewdrop", "Soap Bubble", "Liquid Gold", "Mercury",
             "Ice Orb", "Lava Orb", "Plasma Orb", "Aurora Orb", "Ocean Drop", "Ember Orb", "Frost Orb", "Velvet",
             "Silk Orb", "Halo Pearl", "Saturn Bead", "Atom Glass", "Twin Orbit", "Triple Orbit", "Cosmic Pearl",
             "Neon Drop", "Mint Orb", "Coral Orb", "Lilac Orb", "Solar Bead", "Polar Orb"]
CLASSIC_X = []
for _i, _nm in enumerate(_uniq(_CL_NAMES, "Orb")):
    _s = {"seed": 900 + _i, "pal": _PALS[_i % len(_PALS)], "size": _XR.uniform(0.48, 0.62),
          "lobes": _XR.choice([0, 3, 4, 5, 6]), "amp": _XR.choice([0.0, 0.03, 0.05, 0.07]), "spin": _XR.uniform(0.3, 1.0),
          "dust": _XR.choice([0, 20, 40, 60]), "swirl": _XR.uniform(0.2, 0.8), "bands": _XR.choice([0, 0, 3, 5]),
          "orbits": [0, 1, 2, 3][_i % 4] if "Orbit" not in _nm else (2 if "Twin" in _nm else 3),
          "tilt": _XR.uniform(0, 3.1), "core": _XR.choice(["spark", "pulse", "glow", "none"])}
    CLASSIC_X.append(("cx%02d" % _i, _nm, _glassorb(_s)))


# ---------------------------------------------------------------- Cosmic: composite star events
def _cosmicx(s):
    rnd = random.Random(s["seed"])
    dust = [(rnd.uniform(0, 6.28), rnd.uniform(0.15, 1.0), rnd.random(), rnd.uniform(0, 6.28)) for _ in range(90)]

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        ca, cb, cc = _pc(o, s["pal"])
        sp = 1 + 1.5 * en
        fx = s["fx"]
        with _Add():
            _glow(cx, cy, 0, R * 0.95, cb, alpha * 0.10)
            if "dust" in fx:
                for a0, d, z, ph in dust:
                    a = a0 + t * 0.1 * sp * (1.2 - d)
                    C(mix(cc, WHITE, 0.4), alpha * (0.15 + 0.4 * z) * _twinkle(t, 1 + z, ph) ** 0.3).set()
                    _oval(cx + math.cos(a) * d * R * 0.9, cy + math.sin(a) * d * R * 0.9, R / 80 * (0.5 + z)).fill()
            if "arms" in fx:
                for arm in range(s["arms"]):
                    for k in range(28):
                        f = k / 27
                        a = arm * math.tau / s["arms"] + f * 3.2 + t * 0.15 * sp
                        _glow(cx + math.cos(a) * f * R * 0.85, cy + math.sin(a) * f * R * 0.85 * s["flat"], 0,
                              R * 0.07 * (1 - f * 0.5), (ca, cc)[arm % 2], alpha * 0.35 * (1 - f))
            if "rays" in fx:
                for k in range(s["rays"]):
                    a = k * math.tau / s["rays"] + t * 0.05 * sp
                    L = R * (0.55 + 0.3 * math.sin(t * 1.3 + k * 2.1))
                    _line(cx, cy, cx + math.cos(a) * L, cy + math.sin(a) * L, ca, alpha * 0.35, 1.0)
            if "jets" in fx:
                ang = s["jet"] + 0.15 * math.sin(t * 0.4)
                for side in (1, -1):
                    for k in range(14):
                        f = (k / 14 + t * 0.4 * sp) % 1.0
                        _glow(cx + math.cos(ang) * f * R * 0.95 * side, cy + math.sin(ang) * f * R * 0.95 * side, 0,
                              R * 0.08 * (1 - f * 0.6), mix(cc, WHITE, 0.3), alpha * 0.5 * (1 - f))
            if "shock" in fx:
                for k in range(3):
                    f = (t * 0.25 * sp + k / 3) % 1.0
                    _ring(cx, cy, R * (0.15 + 0.8 * f), 1.6 * (1 - f) + 0.4, mix(ca, cc, f), alpha * 0.6 * (1 - f))
            if "orbits" in fx:
                for k in range(s["moons"]):
                    r = R * (0.35 + 0.15 * k)
                    _ring(cx, cy, r, 0.6, ca, alpha * 0.18)
                    a = t * (1.2 - 0.25 * k) * sp + k * 2
                    _glow(cx + math.cos(a) * r, cy + math.sin(a) * r, 0, R * 0.06, (cc, ca, cb)[k % 3], alpha)
            if "flares" in fx:
                for k in range(4):
                    per = 3 + k
                    pp = ((t + k * 1.3) % per) / per
                    a = k * 1.7 + int((t + k * 1.3) / per)
                    if pp < 0.4:
                        q = math.sin(pp / 0.4 * math.pi)
                        _arc(cx, cy, R * (0.3 + 0.1 * q), math.degrees(a), math.degrees(a) + 40, R * 0.04 * q, mix(ca, WHITE, 0.3), alpha * q)
            if "disk" in fx:
                for k in range(5):
                    p = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * (0.4 + 0.1 * k), cy - R * (0.4 + 0.1 * k) * 0.25,
                                                                          2 * R * (0.4 + 0.1 * k), 2 * R * (0.4 + 0.1 * k) * 0.25))
                    p.setLineWidth_(R * 0.03)
                    C(mix(ca, cb, k / 4), alpha * 0.3).set()
                    p.stroke()
            core = s["core"]
            if core == "spark":
                _spark(cx, cy, R * (0.35 + 0.2 * lv), ca, alpha, 1.1)
            elif core == "double":
                for k in (0, 1):
                    a = t * 0.8 * sp + k * math.pi
                    _spark(cx + math.cos(a) * R * 0.14, cy + math.sin(a) * R * 0.14, R * 0.22, (ca, cc)[k], alpha, 1.0)
            elif core == "hole":
                _glow(cx, cy, R * 0.12, R * 0.35, mix(ca, WHITE, 0.3), alpha * 0.7)
            else:
                _glow(cx, cy, 0, R * (0.2 + 0.1 * lv), mix(ca, WHITE, 0.5), alpha)
        if core == "hole":
            C(BG, alpha).set()
            _oval(cx, cy, R * 0.14).fill()
    return draw


_CO_NAMES = ["Nova", "Hypernova", "Kilonova", "Gamma Burst", "Star Forge", "Cosmic Dawn", "Solar Wind", "Solar Corona",
             "Red Giant", "Blue Giant", "White Dwarf", "Neutron Star", "Star Nursery", "Twin Suns", "Trinary",
             "Event Horizon", "Accretion", "Galactic Core", "Spiral Arms", "Barred Spiral", "Star Stream", "Meteor Core",
             "Cosmic Rays", "Gravity Well", "Dark Star", "Dust Lane", "Zodiac", "Celestia", "Polaris", "Sirius",
             "Vega", "Rigel", "Betelgeuse", "Antares", "Altair", "Deneb"]
_FX = ["dust", "arms", "rays", "jets", "shock", "orbits", "flares", "disk"]
COSMIC_X = []
for _i, _nm in enumerate(_uniq(_CO_NAMES, "Cosmic")):
    _fx = _XR.sample(_FX, _XR.choice([2, 2, 3]))
    COSMIC_X.append(("co%02d" % _i, _nm, _cosmicx({
        "seed": 1100 + _i, "pal": _PALS[(_i * 5) % len(_PALS)], "fx": _fx, "arms": _XR.choice([2, 3, 4]),
        "flat": _XR.choice([1.0, 0.6, 0.4]), "rays": _XR.choice([8, 12, 16, 24]), "jet": _XR.uniform(-1.4, 1.4),
        "moons": _XR.choice([1, 2, 3]), "core": _XR.choice(["spark", "double", "hole", "glow"])})))


# ---------------------------------------------------------------- Particles: 3D point shapes
def _shape_pts(kind, n, rnd):
    pts = []
    for i in range(n):
        f = i / max(1, n - 1)
        u, v = rnd.random(), rnd.random()
        if kind == "sphere":
            y = 1 - 2 * f
            r = math.sqrt(max(0, 1 - y * y))
            a = i * _GOLD
            pts.append((math.cos(a) * r * 0.8, y * 0.8, math.sin(a) * r * 0.8))
        elif kind == "cylinder":
            a = u * math.tau
            pts.append((math.cos(a) * 0.55, (v - 0.5) * 1.5, math.sin(a) * 0.55))
        elif kind == "cone":
            a = u * math.tau
            h = v
            pts.append((math.cos(a) * 0.7 * h, 0.8 - 1.6 * h, math.sin(a) * 0.7 * h))
        elif kind == "disc":
            a, d = u * math.tau, math.sqrt(v)
            pts.append((math.cos(a) * d * 0.95, (rnd.random() - 0.5) * 0.06, math.sin(a) * d * 0.95))
        elif kind == "rings":
            k = i % 4
            a = u * math.tau
            r = 0.4 + 0.15 * k
            pts.append((math.cos(a) * r, (k - 1.5) * 0.25, math.sin(a) * r))
        elif kind == "spiral":
            a = f * 18
            pts.append((math.cos(a) * f * 0.9, (f - 0.5) * 0.4, math.sin(a) * f * 0.9))
        elif kind == "knot":
            a = f * math.tau
            p_, q_ = 2, 3
            r = 0.5 + 0.22 * math.cos(q_ * a)
            pts.append((r * math.cos(p_ * a), 0.22 * math.sin(q_ * a), r * math.sin(p_ * a)))
        elif kind == "octa":
            e = i % 12
            V = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]
            E = [(0, 2), (0, 3), (0, 4), (0, 5), (1, 2), (1, 3), (1, 4), (1, 5), (2, 4), (4, 3), (3, 5), (5, 2)]
            a_, b_ = V[E[e][0]], V[E[e][1]]
            pts.append(tuple(0.8 * (a_[j] + (b_[j] - a_[j]) * u) for j in range(3)))
        elif kind == "lissa":
            a = f * math.tau
            pts.append((0.8 * math.sin(3 * a), 0.8 * math.sin(2 * a + 0.5), 0.8 * math.sin(5 * a)))
        elif kind == "shell":
            y = 1 - 2 * f
            r = math.sqrt(max(0, 1 - y * y))
            a = i * _GOLD
            pts.append((math.cos(a) * r, y, math.sin(a) * r))
        elif kind == "cube":
            face = i % 6
            a_, b_ = u * 1.4 - 0.7, v * 1.4 - 0.7
            c_ = 0.7 * (1 if face % 2 else -1)
            pts.append(((c_, a_, b_), (a_, c_, b_), (a_, b_, c_))[face // 2])
        else:                                              # "wave" grid
            gx, gz = (i % 18) / 17 - 0.5, (i // 18) / max(1, n // 18) - 0.5
            pts.append((gx * 1.5, 0.0, gz * 1.5))
    return pts


def _shape3d(s):
    rnd = random.Random(s["seed"])
    base = _shape_pts(s["kind"], s["n"], rnd)

    def draw(o, cx, cy, R, alpha):
        C, WHITE, BG, mix = _C()
        t, lv, en = _env(o)
        ca, cb, cc = _pc(o, s["pal"])
        sp = 1 + 1.5 * en
        ay, ax = t * s["spin"] * sp, s["tilt"] + 0.25 * math.sin(t * 0.3)
        pts = []
        for i, (x, y, z) in enumerate(base):
            if s["kind"] == "wave":
                y = 0.18 * math.sin(x * 5 + t * 1.5 * sp) * math.cos(z * 4 - t)
            elif s["kind"] == "shell":
                k = 1 + 0.12 * math.sin(4 * math.atan2(z, x) + t * 1.2) * math.cos(3 * y + t)
                x, y, z = x * 0.75 * k, y * 0.75 * k, z * 0.75 * k
            if s["breath"]:
                k = 1 + 0.06 * math.sin(t * 1.4 + i * 0.05) + 0.08 * lv
                x, y, z = x * k, y * k, z * k
            X, Y, Z = _rot(x, y, z, ay, ax)
            pts.append((X, Y, Z, mix(ca, cc, (Y + 1) / 2)))
        with _Add():
            _glow(cx, cy, 0, R * 0.9, cb, alpha * (0.07 + 0.12 * lv))
        _dots(pts, cx, cy, R, alpha, s["size"])
    return draw


_PA_NAMES = ["Star Sphere", "Data Column", "Light Cone", "Dust Disc", "Ring Stack", "Spiral Disc", "Trefoil", "Octahedron",
             "Lissajous 3D", "Living Shell", "Data Cube", "Ocean Grid", "Pixel Globe", "Particle Tube", "Funnel",
             "Accretion Disc", "Saturn Stack", "Galaxy Disc", "Knotwork", "Crystal", "Orbit Path", "Pulse Shell",
             "Cube Cloud", "Wave Field", "Glitter Ball", "Silo", "Light Beacon", "Halo Disc", "Gyro Rings", "Coil"]
_KINDS = ["sphere", "cylinder", "cone", "disc", "rings", "spiral", "knot", "octa", "lissa", "shell", "cube", "wave"]
PARTICLE_X = []
for _i, _nm in enumerate(_uniq(_PA_NAMES, "Particle")):
    _k = _KINDS[_i % len(_KINDS)]
    PARTICLE_X.append(("px%02d" % _i, _nm, _shape3d({
        "seed": 1300 + _i, "kind": _k, "pal": _PALS[(_i * 7) % len(_PALS)],
        "n": {"wave": 216, "octa": 180, "cube": 220, "knot": 200, "lissa": 200}.get(_k, _XR.choice([160, 200, 240])),
        "spin": _XR.choice([0.15, 0.25, 0.4, 0.6]), "tilt": _XR.uniform(0.2, 0.9), "size": _XR.uniform(1.1, 1.7),
        "breath": _XR.random() < 0.5})))


# ---------------------------------------------------------------- 30 more specs for each spec family
def _more(prefix, count, names, make):
    out = []
    for i, nm in enumerate(_uniq(names, prefix)):
        out.append(("%s%02d" % (prefix, 20 + i), nm, make(i)))
    return out


REACTORS += _more("rx", 30, ["Arc Mk %d" % (k + 3) for k in range(10)] + [
    "Vibranium Core", "Cobalt Core", "Neon Core", "Rose Core", "Emerald Core", "Solar Core", "Polar Core", "Storm Core",
    "Nova Core", "Ember Core", "Glacier Core", "Lotus Core", "Prism Core", "Atlas Core", "Helios Core", "Orion Core",
    "Zenith Core", "Vector Core", "Pulse Reactor", "Jarvis Core"],
    lambda i: _reactor({"pal": _PALS[(i * 5 + 1) % len(_PALS)], "n": _XR.choice([5, 6, 8, 10, 12, 14, 16, 18, 20, 24]),
                        "shape": _XR.choice([0, 0, 3, 4, 5, 6]), "coil": _XR.choice(["block", "coil", "dots"]),
                        "outer": _XR.choice(["bolts", "ticks", "ring"]), "bolts": _XR.choice([6, 8, 10, 12]),
                        "spin": _XR.uniform(-0.5, 0.6), "inner": _XR.choice([-2, -1.5, -1, 1, 1.5, 2]),
                        "wave": _XR.choice([1, 2, 3, 4, 5]), "sweep": _XR.random() < 0.4}))
NEBULAE += _more("nb", 30, ["Orion Cloud", "Running Man", "Pelican", "North America", "Cocoon", "Iris Cloud", "Dumbbell",
                            "Ring Cloud", "Ant", "Boomerang", "Red Square", "Medusa", "Thor's Helmet", "Bubble Cloud",
                            "Cone", "Fox Fur", "Christmas Tree", "Elephant Trunk", "Wizard", "Pacman", "Seagull",
                            "Monkey Head", "Prawn", "Jellyfish Cloud", "Spirograph", "Skull", "Crescent", "Lobster",
                            "Angel", "Dragon"],
                 lambda i: _nebula({"seed": 150 + i, "pal": _PALS[(i * 7 + 3) % len(_PALS)],
                                    "pal2": _PALS[(i * 3 + 5) % len(_PALS)],
                                    "shape": _XR.choice(["round", "ring", "eye", "swirl", "twin"]),
                                    "lobes": _XR.choice([6, 8, 10, 12, 14, 16, 18]), "stars": _XR.choice([50, 70, 90, 110]),
                                    "dens": _XR.uniform(0.12, 0.24), "center": _XR.choice(["star", "double", "pulse", "none"]),
                                    "pops": _XR.choice([3, 4, 5, 6, 7])}))


def _sf_spec(i):
    kind = _XR.choice(["open", "globe", "warp", "ringed", "shooting", "crown", "spiral", "web"])
    lane = kind in ("ringed", "shooting", "crown")
    return _stars({"seed": 350 + i, "kind": kind, "pal": _PALS[(i * 5 + 2) % len(_PALS)],
                   "n": 0 if lane else (40 if kind == "web" else _XR.choice([60, 90, 120, 160])),
                   "spread": _XR.uniform(0.38, 0.7), "lanes": _XR.choice([3, 4, 5, 6, 7]) if lane else (_XR.choice([2, 3]) if kind == "spiral" else 0),
                   "flare": 1 if kind in ("warp", "spiral", "web") else _XR.uniform(0.3, 0.6), "core": _XR.uniform(0.2, 0.9)})


STARFIELDS += _more("sf", 30, ["Starlight", "Night Sky", "Big Dipper", "Southern Cross", "Andromeda Field", "Star Rain",
                               "Comet Trail", "Leonids", "Geminids", "Star Ring", "Star Halo", "Gold Dust", "Silver Dust",
                               "Cosmic Sand", "Star Lattice", "Signal Net", "Warp Ten", "Jump Gate", "Orbit Lanes",
                               "Star Crown II", "Galaxy Swirl", "Twin Spiral", "Ruby Field", "Ice Field", "Ember Field",
                               "Violet Field", "Emerald Field", "Rose Field", "Polar Lights", "Infinity"], _sf_spec)
PLANETS += _more("pl", 30, ["Jovian", "Kepler", "Proxima", "Trappist", "Gliese", "Titan", "Europa", "Io", "Ganymede",
                            "Callisto", "Enceladus", "Triton", "Pandora", "Arrakis", "Hoth", "Vulcan", "Krypton", "Tatooine",
                            "Naboo", "Endor", "Avalon", "Elysium", "Oasis", "Nimbus", "Cobalt World", "Amber World",
                            "Ruby World", "Glass World", "Storm Giant", "Ringworld"],
                 lambda i: _planet({"seed": 550 + i, "pal": _PALS[(i * 7 + 4) % len(_PALS)],
                                    "style": _XR.choice(["gas", "storm", "ice", "lava", "ocean", "rocky"]),
                                    "rings": _XR.choice([0, 0, 1, 2, 3]), "tilt": _XR.uniform(0.18, 0.55),
                                    "moons": _XR.choice([0, 1, 2]), "size": _XR.uniform(0.38, 0.55),
                                    "atmo": _XR.random() < 0.5, "aurora": _XR.random() < 0.2}))
DEEPSPACE += _more("ds", 30, ["Rift", "Abyss", "Star Portal", "Singularity", "Crab Remnant", "Vela", "Tycho", "Quasar Disk",
                              "Blazar", "Jet Stream", "Starquake", "Pulsar Wind", "Black Eye", "Cartwheel", "Hoag's Ring",
                              "Antennae", "Sunflower", "Cigar", "Arc Lens", "Halo Lens", "Dark Pair", "Spiral Merger",
                              "Void", "Great Wall", "Laniakea", "Nebula Web", "Hypergiant", "Event Ring", "Time Warp",
                              "Omega Point"],
                   lambda i: _deep({"seed": 750 + i, "pal": _PALS[(i * 5 + 3) % len(_PALS)],
                                    "kind": _XR.choice(["wormhole", "remnant", "accretion", "jets", "magnetar", "galaxy",
                                                        "lens", "binaryhole", "cosmicweb"]),
                                    "arms": _XR.choice([2, 3, 4, 5]), "wind": _XR.uniform(3, 6.5),
                                    "angle": _XR.uniform(-1.4, 1.4)}))

for _fam in (CLASSIC_X, COSMIC_X, PARTICLE_X, REACTORS, NEBULAE, STARFIELDS, PLANETS, DEEPSPACE):
    DRAW.update({k: f for k, _, f in _fam})
    _NAMES.update({k: n for k, n, _ in _fam})
GROUPS = [("Classic", GROUPS[0][1] + [k for k, _, _ in CLASSIC_X]),
          ("Cosmic", [k for k, _, _ in COSMIC] + [k for k, _, _ in COSMIC_X]),
          ("Particles", [k for k, _, _ in PARTICLE] + [k for k, _, _ in PARTICLE_X]),
          ("Arc Reactor", [k for k, _, _ in REACTORS]),
          ("Nebulae", [k for k, _, _ in NEBULAE]),
          ("Starfields", [k for k, _, _ in STARFIELDS]),
          ("Planets", [k for k, _, _ in PLANETS]),
          ("Deep Space", [k for k, _, _ in DEEPSPACE])]
LOOKS = [(k, _NAMES[k]) for _, ks in GROUPS for k in ks]
