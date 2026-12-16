"""ULTRON's notch UI: a Dynamic-Island style pill that opens into an assistant panel.

Collapsed: hugs the notch, a small living orb on the left and a market ticker on the right.
Open: the orb, what you asked, ULTRON's answer with cards (sparklines, level maps, tables, news), suggestion chips
and an input line. ⌥Space anywhere opens it and starts listening; Esc closes it.

Everything is drawn by hand with AppKit (no web view): crisp text, 60 Hz-capable animation, low CPU when idle.
"""
from __future__ import annotations

import math
import os
import sys
import re
import threading
import time
from pathlib import Path
from typing import Optional

import objc
from AppKit import (NSAnimationContext, NSApp, NSApplication, NSApplicationActivationPolicyAccessory,
                    NSAttributedString, NSBackingStoreBuffered, NSBezierPath, NSColor, NSCursor, NSEvent, NSFont,
                    NSFontAttributeName, NSForegroundColorAttributeName, NSGradient, NSGraphicsContext,
                    NSKernAttributeName, NSLineBreakByTruncatingTail, NSLineBreakByWordWrapping, NSMakePoint,
                    NSMakeRect, NSMutableParagraphStyle, NSPanel, NSParagraphStyleAttributeName, NSScreen,
                    NSScrollView, NSStringDrawingUsesLineFragmentOrigin, NSTextField, NSTrackingActiveAlways,
                    NSTrackingArea, NSTrackingInVisibleRect, NSTrackingMouseEnteredAndExited,
                    NSTrackingMouseMoved, NSView, NSWindowCollectionBehaviorCanJoinAllSpaces,
                    NSWindowCollectionBehaviorFullScreenAuxiliary, NSWindowCollectionBehaviorIgnoresCycle,
                    NSWindowCollectionBehaviorStationary, NSWindowStyleMaskBorderless,
                    NSWindowStyleMaskNonactivatingPanel, NSFocusRingTypeNone, NSStatusBar, NSMenu, NSMenuItem,
                    NSWorkspace, NSURL, NSWindow, NSSecureTextField)
from Foundation import NSObject, NSPointInRect, NSTimer
from PyObjCTools import AppHelper
from Quartz import CAMediaTimingFunction

from . import brain as brainmod
from . import data, session, symbols
from .lang import lvl, pct, px
from .settings import DATA_DIR, load as load_settings, save as save_settings
from . import lite as LT

LEVEL = 27                      # above the menu bar
COLLAPSED_WING = 118            # width of each side of the pill next to the notch
OPEN_W = 620
MIN_H, MAX_H = 168, 760
EASE = (0.22, 1.0, 0.36, 1.0)   # fast out, soft landing

# palette (sRGB 0..1)
BG = (0.035, 0.035, 0.04)
WHITE = (1, 1, 1)
DIM = (0.56, 0.56, 0.6)
FAINT = (0.36, 0.36, 0.4)
UP = (0.19, 0.82, 0.35)
DOWN = (1.0, 0.27, 0.23)
ACCENT = (0.39, 0.82, 1.0)
if __import__("friday.lite", fromlist=["LITE"]).LITE:    # ULTRON Lite's HUD palette: cyan is ULTRON, green up, red down
    ACCENT, UP, DOWN = (0.08, 0.90, 0.93), (0.24, 0.82, 0.55), (1.0, 0.42, 0.38)
PERMS = [("mic", "Microphone", "To hear you when you tap ⌥ Option, the mic button or the orb"),
         ("screen", "Screen Recording", "To see and read the chart or page on your screen"),
         ("ax", "Accessibility", "For the ⌥ Option tap-to-talk key in every app")]
PERM_URL = {"mic": "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone",
            "screen": "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture",
            "ax": "x-apple.systempreferences:com.apple.preference.security?Privacy_Accessibility"}
VIOLET = (0.55, 0.45, 1.0)


def C(c, a=1.0):
    return NSColor.colorWithSRGBRed_green_blue_alpha_(c[0], c[1], c[2], a)


def font(size, weight=0.0, mono=False):
    if mono:
        return NSFont.monospacedDigitSystemFontOfSize_weight_(size, weight)
    return NSFont.systemFontOfSize_weight_(size, weight)


from . import persona as _persona
_ident_cache: dict = {}


def _ident(s):
    if not isinstance(s, str):
        return s
    r = _ident_cache.get(s)
    if r is None:
        if len(_ident_cache) > 4000:
            _ident_cache.clear()
        r = _ident_cache[s] = _persona.identity(s)
    return r


def attr(s, size=13, col=WHITE, a=1.0, weight=0.0, mono=False, kern=0.0, wrap=False, trunc=False, align=None):
    if not _persona.MALE:                          # a female voice: every word on screen says FRIDAY
        s = _ident(s)
    d = {NSFontAttributeName: font(size, weight, mono), NSForegroundColorAttributeName: C(col, a)}
    if kern:
        d[NSKernAttributeName] = kern
    if wrap or trunc or align is not None:
        ps = NSMutableParagraphStyle.alloc().init()
        ps.setLineBreakMode_(NSLineBreakByTruncatingTail if trunc else NSLineBreakByWordWrapping)
        if wrap:
            ps.setLineSpacing_(2.5)
        if align is not None:
            ps.setAlignment_(align)
        d[NSParagraphStyleAttributeName] = ps
    return NSAttributedString.alloc().initWithString_attributes_(str(s), d)


def tw(a) -> float:
    return a.size().width


def th(a, w) -> float:
    return a.boundingRectWithSize_options_((w, 100000), NSStringDrawingUsesLineFragmentOrigin).size.height


def draw_in(a, x, y, w, h=None):
    a.drawWithRect_options_(NSMakeRect(x, y, w, h if h is not None else th(a, w) + 2),
                            NSStringDrawingUsesLineFragmentOrigin)


def rrect(x, y, w, h, r):
    return NSBezierPath.bezierPathWithRoundedRect_xRadius_yRadius_(NSMakeRect(x, y, w, h), r, r)


def lerp(a, b, t):
    return a + (b - a) * t


def mix(c1, c2, t):
    return tuple(lerp(a, b, t) for a, b in zip(c1, c2))


def look_lists():
    """(GROUPS, LOOKS) the orb can wear: 400 bodies, or the flat ones in ULTRON Lite."""
    if LT.LITE:
        return LT.GROUPS, LT.LOOKS
    from .looks import GROUPS, LOOKS
    return GROUPS, LOOKS


def _breath():
    return 1.0 if LT.LITE else math.sin(time.time() * 3.2)


def chg_col(v):
    return UP if (v or 0) >= 0 else DOWN


# ====================================================================== the orb
class Orb:
    """ULTRON's body: a small glass sphere with liquid light inside.

    Shaded like a real object (key light top-left, rim light, soft contact glow, specular highlight); the light
    inside drifts slowly when idle, swirls while thinking, and swells with the real loudness of the voice or mic.
    Sonar rings leave it on voice peaks."""

    def __init__(self):
        self.level = 0.0
        self.target = 0.0
        self.state = "idle"
        self.mood = "neutral"
        self.t0 = time.time()
        self.energy = 0.0
        self.spin = 0.0
        self.rings: list = []           # [(born, strength)]
        self.style = "atom"
        self.react = "glow"             # how she reacts while busy (react.py)
        self.hover = 0.0                # 0..1, mouse over ULTRON
        self._last_ring = 0.0
        self._prev = 0.0

    def step(self, speaking_amp: float = 0.0):
        tgt = self.target
        if self.state == "speaking":
            tgt = max(tgt, speaking_amp)
        k = 0.45 if tgt > self.level else 0.14
        self.level += (tgt - self.level) * k
        want = {"idle": 0.0, "listening": 0.55, "thinking": 1.0, "speaking": 0.6}.get(self.state, 0)
        self.energy += (want - self.energy) * 0.07
        ke, kl = (0.0, 0.0) if LT.LITE else __import__("friday.react", fromlist=["keep"]).keep(self.react)
        self.spin += 0.012 + 0.07 * self.energy * ke + 0.05 * self.level * kl
        now = time.time()
        if self.state in ("speaking", "listening") and self.level - self._prev > 0.12 and now - self._last_ring > 0.35:
            self.rings.append((now, min(1.0, self.level)))
            self._last_ring = now
        self._prev = self.level
        self.rings = [r for r in self.rings if now - r[0] < 1.4]

    def palette(self):
        a, b, c = ACCENT, (0.25, 0.45, 1.0), VIOLET
        if self.state == "thinking":
            a, b, c = (0.70, 0.50, 1.0), VIOLET, ACCENT
            if LT.LITE:
                a = (1.0, 0.69, 0.13)                    # the HUD's amber
        elif self.state == "speaking" and self.mood in ("up", "down"):
            tint = UP if self.mood == "up" else DOWN
            a, b, c = mix(ACCENT, tint, 0.6), b, mix(VIOLET, tint, 0.25)
        return a, b, c

    def draw(self, cx, cy, R, alpha=1.0, atom=True, style=None, react=None):
        """Draws ULTRON in the chosen look (looks.py); "atom" is the default body below."""
        if LT.LITE:
            return LT.draw_orb(self, cx, cy, R, alpha, style)
        st = style or self.style
        R = R * (1.0 + 0.06 * self.hover)
        from . import react as RX
        mode = react or self.react
        cx, cy, R = RX.shape(mode, self, cx, cy, R)
        ke, kl = RX.keep(mode)
        lv, en = self.level, self.energy
        self.level, self.energy = lv * kl, en * ke          # the look itself stays calm unless "speed" is chosen
        try:
            fn = None
            if st != "atom":
                from .looks import DRAW
                fn = DRAW.get(st)
            if fn:
                fn(self, cx, cy, R, alpha)
            else:
                self._atom(cx, cy, R, alpha, atom)
        finally:
            self.level, self.energy = lv, en
        RX.draw(mode, self, cx, cy, R, alpha)

    def mini(self, cx, cy, R, alpha=1.0):
        """Small, calm emblem for the closed pill: a glass core with two thin orbits, all inside radius R.
        Still when idle; the orbits turn only while ULTRON listens, thinks or speaks."""
        if LT.LITE:
            return LT.draw_orb(self, cx, cy, R * 0.9, alpha)
        active = self.state in ("listening", "thinking", "speaking")
        t = time.time() - self.t0
        ca, cb, cc = self.palette()
        ang = (t * (1.6 + 2 * self.level)) if active else t * 0.35
        for k, col in enumerate((ca, cc)):
            tilt = ang * (1 if k == 0 else -0.8) + k * math.pi / 2.6
            p = NSBezierPath.bezierPath()
            for i in range(49):
                th_ = 2 * math.pi * i / 48
                x, y = R * math.cos(th_), R * 0.36 * math.sin(th_)
                q = (cx + x * math.cos(tilt) - y * math.sin(tilt), cy + x * math.sin(tilt) + y * math.cos(tilt))
                (p.moveToPoint_ if i == 0 else p.lineToPoint_)(q)
            p.setLineWidth_(0.9)
            C(col, alpha * (0.75 if active else 0.5)).set()
            p.stroke()
        core = R * (0.48 + (0.08 * self.level if active else 0))
        g = NSGradient.alloc().initWithColors_([C(mix(ca, WHITE, 0.55), alpha), C(cb, alpha), C(mix(cb, BG, 0.5), alpha)])
        g.drawFromCenter_radius_toCenter_radius_options_((cx - core * 0.3, cy - core * 0.35), 0, (cx, cy), core, 0)
        if active:
            _gl = NSGradient.alloc().initWithColors_([C(ca, alpha * 0.35 * (0.5 + self.level)), C(ca, 0.0)])
            _gl.drawFromCenter_radius_toCenter_radius_options_((cx, cy), core, (cx, cy), R * 1.05, 0)

    def _atom(self, cx, cy, R, alpha=1.0, atom=True):
        """The full body: HUD ring, voice bars, three orbits with electrons around the glass core."""
        if not atom or R < 9:
            return self._sphere(cx, cy, R, alpha)
        t = time.time() - self.t0
        lv, en = self.level, self.energy
        ca, cb, cc = self.palette()
        core = R * 0.46
        # ---- HUD ring with ticks (slow), and three bright arc segments (counter-rotating)
        hr = R * 1.0
        rot = t * 6 + self.spin * 8
        ring = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - hr, cy - hr, 2 * hr, 2 * hr))
        ring.setLineWidth_(0.8)
        C(ca, alpha * 0.18).set()
        ring.stroke()
        ticks = NSBezierPath.bezierPath()
        for i in range(72):
            a = math.radians(i * 5 + rot)
            l = R * (0.05 if i % 6 else 0.1)
            ticks.moveToPoint_((cx + math.cos(a) * hr, cy + math.sin(a) * hr))
            ticks.lineToPoint_((cx + math.cos(a) * (hr - l), cy + math.sin(a) * (hr - l)))
        ticks.setLineWidth_(0.8)
        C(ca, alpha * 0.28).set()
        ticks.stroke()
        for k in range(3):
            a0 = -rot * 2.2 + k * 120
            arc = NSBezierPath.bezierPath()
            arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), hr + R * 0.06, a0, a0 + 34 + 20 * en)
            arc.setLineWidth_(1.8)
            arc.setLineCapStyle_(1)
            C(mix(ca, WHITE, 0.3), alpha * (0.55 + 0.3 * en)).set()
            arc.stroke()
        # ---- circular voice bars
        bars_on = lv > 0.03 or self.state in ("listening", "speaking", "thinking")
        if bars_on:
            n = 64
            br0 = R * 0.80
            bp = NSBezierPath.bezierPath()
            for i in range(n):
                a = 2 * math.pi * i / n + t * 0.3
                if self.state == "thinking":
                    h = R * (0.03 + 0.07 * (0.5 + 0.5 * math.sin(i * 0.6 - t * 7)))
                else:
                    wob = 0.5 + 0.5 * math.sin(i * 1.7 + t * 9) * math.sin(i * 0.37 - t * 4)
                    h = R * (0.015 + 0.16 * lv * (0.35 + 0.65 * wob))
                bp.moveToPoint_((cx + math.cos(a) * br0, cy + math.sin(a) * br0))
                bp.lineToPoint_((cx + math.cos(a) * (br0 + h), cy + math.sin(a) * (br0 + h)))
            bp.setLineWidth_(1.6)
            bp.setLineCapStyle_(1)
            C(mix(ca, WHITE, 0.2), alpha * 0.75).set()
            bp.stroke()
        # ---- orbits (3D ellipses) and electrons, back halves first
        orbits = []
        for k, col in enumerate((ca, cb, cc)):
            tilt = math.radians(k * 60 + t * 4)
            orbits.append((tilt, col, R * 0.70, R * 0.70 * (0.30 + 0.04 * k), 1.0 + 0.35 * k))

        def pt(o, th_):
            tilt, _, a, b, _ = o
            x, y = a * math.cos(th_), b * math.sin(th_)
            return (cx + x * math.cos(tilt) - y * math.sin(tilt), cy + x * math.sin(tilt) + y * math.cos(tilt))

        def orbit_half(o, front):
            path = NSBezierPath.bezierPath()
            rng = [math.pi * i / 40 for i in range(41)]
            if not front:
                rng = [math.pi + x for x in rng]
            for i, th_ in enumerate(rng):
                (path.moveToPoint_ if i == 0 else path.lineToPoint_)(pt(o, th_))
            path.setLineWidth_(1.1 if front else 0.8)
            C(o[1], alpha * (0.55 if front else 0.22)).set()
            path.stroke()
        speed = 0.9 + 2.2 * en + 2.0 * lv
        electrons = []
        for k, o in enumerate(orbits):
            th_e = (t * speed * o[4] + k * 2.1) % (2 * math.pi)
            electrons.append((o, th_e))
        for o in orbits:
            orbit_half(o, False)
        for o, th_e in electrons:
            if math.sin(th_e) < 0:
                self._electron(pt(o, th_e), o[1], R, alpha * 0.5, 0.75, o, th_e, pt)
        # glow + core
        self._sphere(cx, cy, core, alpha, glow=True)
        for o in orbits:
            orbit_half(o, True)
        for o, th_e in electrons:
            if math.sin(th_e) >= 0:
                self._electron(pt(o, th_e), o[1], R, alpha, 1.0, o, th_e, pt)

    def _electron(self, p, col, R, alpha, scale, o, th_e, pt):
        # short trail
        for j in range(1, 7):
            q = pt(o, th_e - j * 0.09)
            r = R * 0.030 * scale * (1 - j / 8)
            C(col, alpha * 0.35 * (1 - j / 7)).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(q[0] - r, q[1] - r, 2 * r, 2 * r)).fill()
        gr = R * 0.10 * scale
        g = NSGradient.alloc().initWithColors_([C(WHITE, alpha), C(col, alpha * 0.6), C(col, 0.0)])
        g.drawFromCenter_radius_toCenter_radius_options_(p, 0, p, gr, 0)
        r = R * 0.028 * scale
        C(WHITE, alpha).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(p[0] - r, p[1] - r, 2 * r, 2 * r)).fill()

    def _sphere(self, cx, cy, R, alpha=1.0, glow=True):
        t = time.time() - self.t0
        lv, en = self.level, self.energy
        ca, cb, cc = self.palette()
        R = R * (1 + 0.035 * math.sin(t * 1.6) * (1 - en) + 0.10 * lv)
        # sonar rings
        for born, st in self.rings:
            age = min(1.0, max(0.0, (time.time() - born) / 1.4))
            rr = R * (1.05 + 0.9 * age)
            ring = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - rr, cy - rr, 2 * rr, 2 * rr))
            ring.setLineWidth_(max(0.8, R * 0.05 * (1 - age)))
            C(ca, alpha * 0.45 * st * (1 - age) ** 1.5).set()
            ring.stroke()
        # ambient glow
        gr = R * (1.9 + 0.5 * lv + 0.2 * en)
        g = NSGradient.alloc().initWithColors_([C(ca, alpha * (0.20 + 0.25 * lv + 0.1 * en)), C(cb, alpha * 0.06),
                                                C(cb, 0.0)])
        g.drawFromCenter_radius_toCenter_radius_options_((cx, cy), R * 0.6, (cx, cy), gr, 0)
        sphere = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R, cy - R, 2 * R, 2 * R))
        NSGraphicsContext.saveGraphicsState()
        sphere.addClip()
        # body: deep glass, lit from the top-left (flipped view: y grows downward)
        body = NSGradient.alloc().initWithColors_([C((0.16, 0.24, 0.42), alpha), C((0.05, 0.08, 0.18), alpha),
                                                   C((0.02, 0.02, 0.05), alpha)])
        body.drawFromCenter_radius_toCenter_radius_options_((cx - R * 0.35, cy - R * 0.4), 0, (cx, cy), R * 1.25, 0)
        # liquid light: three soft lobes orbiting inside
        sp = self.spin
        lobes = [(ca, 0.0, 0.62), (cb, 2.1, 0.70), (cc, 4.2, 0.58)]
        for i, (col, ph, size) in enumerate(lobes):
            orbit = R * (0.30 + 0.12 * math.sin(t * 0.7 + ph) + 0.1 * en)
            lx = cx + orbit * math.cos(sp * (1 + 0.25 * i) + ph)
            ly = cy + orbit * 0.8 * math.sin(sp * (1.1 + 0.2 * i) + ph * 1.3) + R * 0.12
            lr = R * (size + 0.35 * lv + 0.08 * math.sin(t * 2.3 + ph))
            lg = NSGradient.alloc().initWithColors_([C(mix(col, WHITE, 0.25), alpha * (0.85 + 0.15 * lv)),
                                                     C(col, alpha * 0.45), C(col, 0.0)])
            lg.drawFromCenter_radius_toCenter_radius_options_((lx, ly), 0, (lx, ly), lr, 0)
        # inner core brightens with voice
        cr = R * (0.22 + 0.3 * lv)
        cg = NSGradient.alloc().initWithColors_([C(WHITE, alpha * (0.35 + 0.5 * lv)), C(ca, alpha * 0.15),
                                                 C(ca, 0.0)])
        cg.drawFromCenter_radius_toCenter_radius_options_((cx, cy + R * 0.08), 0, (cx, cy + R * 0.08), cr * 1.8, 0)
        # shading: darker toward the bottom-right edge (gives volume)
        sh = NSGradient.alloc().initWithColors_([C(BG, 0.0), C(BG, 0.0), C(BG, alpha * 0.55)])
        sh.drawFromCenter_radius_toCenter_radius_options_((cx - R * 0.25, cy - R * 0.3), 0, (cx, cy), R * 1.02, 0)
        NSGraphicsContext.restoreGraphicsState()
        # rim light (fresnel)
        rim = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R + 0.5, cy - R + 0.5, 2 * R - 1, 2 * R - 1))
        rim.setLineWidth_(max(0.8, R * 0.045))
        C(mix(ca, WHITE, 0.5), alpha * (0.35 + 0.3 * lv)).set()
        rim.stroke()
        # specular highlight, top-left
        hx, hy, hw, hh = cx - R * 0.62, cy - R * 0.78, R * 0.75, R * 0.42
        hl = NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(hx, hy, hw, hh))
        hg = NSGradient.alloc().initWithColors_([C(WHITE, alpha * 0.55), C(WHITE, 0.0)])
        hg.drawInBezierPath_angle_(hl, 90)
        dot = R * 0.11
        C(WHITE, alpha * 0.8).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx - R * 0.48, cy - R * 0.62, dot, dot * 0.8)).fill()
        if self.state == "thinking":       # a thin orbiting arc, like a moon
            arc = NSBezierPath.bezierPath()
            a0 = (t * 240) % 360
            arc.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_((cx, cy), R * 1.3, a0, a0 + 80)
            arc.setLineWidth_(max(1.2, R * 0.06))
            arc.setLineCapStyle_(1)
            C(mix(ca, WHITE, 0.4), 0.8 * alpha).set()
            arc.stroke()


# ====================================================================== card drawing helpers
def sparkline(vals, x, y, w, h, col, fill=True):
    vals = [v for v in vals if v is not None]
    if len(vals) < 2:
        return
    lo, hi = min(vals), max(vals)
    rng = (hi - lo) or 1
    pts = [(x + w * i / (len(vals) - 1), y + h - (v - lo) / rng * h) for i, v in enumerate(vals)]
    p = NSBezierPath.bezierPath()
    p.moveToPoint_(pts[0])
    for q in pts[1:]:
        p.lineToPoint_(q)
    if fill:
        f = p.copy()
        f.lineToPoint_((x + w, y + h))
        f.lineToPoint_((x, y + h))
        f.closePath()
        g = NSGradient.alloc().initWithColors_([C(col, 0.28), C(col, 0.0)])
        g.drawInBezierPath_angle_(f, 90)        # flipped view: 90° runs top -> bottom
    C(col, 0.95).set()
    p.setLineWidth_(1.6)
    p.setLineJoinStyle_(1)
    p.stroke()
    ex, ey = pts[-1]
    C(col).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ex - 2.5, ey - 2.5, 5, 5)).fill()
    C(col, 0.25).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ex - 5.5, ey - 5.5, 11, 11)).fill()


def level_map(x, y, w, price, sup, res, unit):
    """A horizontal ruler: supports on the left, resistances on the right, price as a marker."""
    pts = [v for v in (sup or []) + (res or []) if v] + [price]
    lo, hi = min(pts), max(pts)
    pad = (hi - lo) * 0.08 or price * 0.01
    lo, hi = lo - pad, hi + pad

    def X(v):
        return x + (v - lo) / (hi - lo) * w
    C(WHITE, 0.10).set()
    rrect(x, y + 13, w, 3, 1.5).fill()
    if sup:
        g = NSGradient.alloc().initWithColors_([C(UP, 0.0), C(UP, 0.55)])
        g.drawInRect_angle_(NSMakeRect(X(min(sup)), y + 13, max(1, X(price) - X(min(sup))), 3), 0)
    if res:
        g = NSGradient.alloc().initWithColors_([C(DOWN, 0.55), C(DOWN, 0.0)])
        g.drawInRect_angle_(NSMakeRect(X(price), y + 13, max(1, X(max(res)) - X(price)), 3), 0)
    placed = []                     # label spans already drawn, to avoid overlaps

    def label(v, col, strong):
        xx = X(v)
        C(col, 0.9 if strong else 0.55).set()
        rrect(xx - 1, y + 8, 2, 13, 1).fill()
        a = attr(lvl(v, unit), 10, col, 0.85 if strong else 0.6, mono=True)
        lx = max(x, min(x + w - tw(a), xx - tw(a) / 2))
        if any(not (lx + tw(a) + 6 < p0 or lx > p1 + 6) for p0, p1 in placed):
            return
        placed.append((lx, lx + tw(a)))
        a.drawAtPoint_((lx, y + 24))
    for i, v in enumerate(sup or []):
        label(v, UP, i == 0)
    for i, v in enumerate(res or []):
        label(v, DOWN, i == 0)
    xp = X(price)
    C(WHITE).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(xp - 5, y + 9.5, 10, 10)).fill()
    C(BG).set()
    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(xp - 2, y + 12.5, 4, 4)).fill()
    lab = attr(px(price, unit), 10, WHITE, 0.95, 0.4, mono=True)
    lab.drawAtPoint_((max(x, min(x + w - tw(lab), xp - tw(lab) / 2)), y - 6))


def pill(x, y, text_, col, size=11, weight=0.45, bg_a=0.16):
    a = attr(text_, size, col, 1.0, weight, mono=True)
    w = tw(a) + 14
    C(col, bg_a).set()
    rrect(x, y, w, size + 9, (size + 9) / 2).fill()
    a.drawAtPoint_((x + 7, y + 4))
    return w


# ====================================================================== scrollable conversation
def _blocks(text):
    return [b for b in text.split("\n\n")]


def _is_news_block(b):
    head = b.strip().split("\n")[0].strip()
    return head.isupper() and (head.startswith("NEWS") or head.startswith("KHABAR") or head.startswith("HEADLINES"))


def stage_text(text):
    """Full-screen left column: her words minus the headline list (that goes to the right column)."""
    return "\n\n".join(b for b in _blocks(text) if not _is_news_block(b)).strip()


def news_lines(text):
    out = []
    for b in _blocks(text):
        if _is_news_block(b):
            out += [ln.strip(" •▼▲") for ln in b.strip().split("\n")[1:] if ln.strip()]
    return out


class ContentView(NSView):
    def initWithFrame_(self, f):
        self = objc.super(ContentView, self).initWithFrame_(f)
        if self is None:
            return None
        self.items = []         # [{"role": "user"|"friday", "reply": Reply|None, "text": str}]
        self.links = []         # (rect, url)
        self.fade = 1.0
        self.collapsible = False   # notch panel: history can fold to just the latest exchange
        self.collapsed = False
        self.text_only = False     # full-screen left column: words only, the data lives in the centre/right
        self.on_toggle = None
        self.toggle_rect = None
        self.revealing = False
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, e):
        return True

    @objc.python_method
    def layout_height(self, w):
        return self._render(w, draw=False)

    def drawRect_(self, rect):
        try:
            self._render(self.bounds().size.width, draw=True)
        except Exception as e:  # never let a drawing bug kill the app
            print("draw error:", repr(e), flush=True)

    def mouseDown_(self, e):
        p = self.convertPoint_fromView_(e.locationInWindow(), None)
        tr = self.toggle_rect
        if tr and tr[0] <= p.x <= tr[0] + tr[2] and tr[1] <= p.y <= tr[1] + tr[3]:
            if self.on_toggle:
                self.on_toggle()
            return
        for r, url in self.links:
            if r[0] <= p.x <= r[0] + r[2] and r[1] <= p.y <= r[1] + r[3]:
                NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(url))
                return

    @objc.python_method
    def _render(self, W, draw):
        x0, w = 22, W - 44
        y = 4
        self.links = []
        self.toggle_rect = None
        if draw:
            self.revealing = False
        items = self.items[-6:]
        last_u = max((i for i, it in enumerate(items) if it["role"] == "user"), default=0)
        earlier = last_u
        if self.collapsible and earlier > 0:
            # a small "History" pill: fold everything before the latest question
            lab = (f"History  ·  {earlier // 2 or 1} earlier  ▾" if self.collapsed else "Hide history  ▴")
            la = attr(lab, 10.5, DIM, 1.0, 0.45, kern=0.4)
            pw = tw(la) + 22
            r_ = (x0 + w - pw, y, pw, 20)
            if draw:
                C(WHITE, 0.06).set()
                rrect(*r_, 10).fill()
                la.drawAtPoint_((r_[0] + 11, y + 3))
            self.toggle_rect = r_
            y += 28
            if self.collapsed:
                items = items[last_u:]
        for it in items:
            if it["role"] == "user":
                a = attr(it["text"], 12.5, DIM, 1.0, 0.0, wrap=True)
                h = th(a, w - 18)
                if draw:
                    C(ACCENT, 0.9).set()
                    rrect(x0, y + 3, 2, max(12, h - 4), 1).fill()
                    draw_in(a, x0 + 12, y, w - 18)
                y += h + 10
                continue
            r = it["reply"]
            if r is None:
                continue
            from . import persona
            txt = persona.name_it(r.text)
            if self.text_only:
                txt = stage_text(txt)
            body = attr(txt, 14.5, WHITE, 0.93, 0.0, wrap=True)
            h = th(body, w)
            if draw:
                if self.text_only:
                    # full screen: her words type themselves out instead of appearing all at once
                    now = time.time()
                    t0 = it.setdefault("_t0", now)
                    n = int((now - t0 - 0.35) * 170)
                    if n < len(txt):
                        self.revealing = True
                        body = attr(txt[:max(0, n)], 14.5, WHITE, 0.93, 0.0, wrap=True)
                draw_in(body, x0, y, w)
            y += h + 12
            if not self.text_only:
                for c in (r.cards[:1] if (self.collapsible and self.collapsed) else r.cards):
                    y = self._card(c, x0, y, w, draw) + 10
            y += 8
        return y + 4

    # ---- cards
    @objc.python_method
    def _box(self, x, y, w, h, draw):
        if draw:
            C(WHITE, 0.045).set()
            rrect(x, y, w, h, 14).fill()
            C(WHITE, 0.06).set()
            p = rrect(x + 0.5, y + 0.5, w - 1, h - 1, 14)
            p.setLineWidth_(1)
            p.stroke()

    @objc.python_method
    def _card(self, c, x, y, w, draw):
        t = c.get("type")
        if t in ("quote", "analysis", "chart"):
            return self._quote_card(c, x, y, w, draw)
        if t == "table":
            return self._table(c, x, y, w, draw)
        if t == "news":
            return self._news(c, x, y, w, draw)
        if t == "facts":
            return self._facts(c, x, y, w, draw)
        if t == "checks":
            return self._checks(c, x, y, w, draw)
        return y

    @objc.python_method
    def _quote_card(self, c, x, y, w, draw):
        has_map = bool(c.get("support") or c.get("resistance")) and c.get("price")
        h = 86 + (52 if has_map else 0)
        self._box(x, y, w, h, draw)
        if not draw:
            return y + h
        u = c.get("unit", "")
        name = attr(c.get("name", ""), 12, DIM, 1.0, 0.5, kern=0.2, trunc=True)
        draw_in(name, x + 16, y + 13, w * 0.5)
        price = c.get("price")
        pa = attr(px(price, u) if price else "–", 25, WHITE, 1.0, 0.35, mono=True)
        pa.drawAtPoint_((x + 16, y + 32))
        chg = c.get("chg")
        bx = x + 16
        by = y + 64
        if chg is not None:
            bx += pill(bx, by, ("▲ " if chg >= 0 else "▼ ") + f"{abs(chg):.2f}%", chg_col(chg)) + 6
        if c.get("type") == "analysis":
            tr = c.get("trend", "")
            col = UP if tr == "up" else DOWN if tr == "down" else DIM
            bx += pill(bx, by, {"up": "UPTREND", "down": "DOWNTREND"}.get(tr, "RANGE"), col, 10) + 6
            if c.get("rsi") is not None:
                bx += pill(bx, by, f"RSI {c['rsi']:.0f}", WHITE, 10, bg_a=0.08) + 6
        if c.get("type") == "chart":
            b = c.get("bias", "neutral")
            col = UP if b == "bullish" else DOWN if b == "bearish" else DIM
            bx += pill(bx, by, f"{b.upper()} {c.get('conf') or ''}%".strip(), col, 10) + 6
            pill(bx, by, "FROM SCREEN", ACCENT, 9.5, bg_a=0.12)
        sp = c.get("spark") or []
        if len(sp) > 2:
            col = chg_col(chg if chg is not None else (sp[-1] - sp[0]))
            sw = min(230, w * 0.42)
            sparkline(sp, x + w - sw - 16, y + 16, sw, 56, col)
        if has_map:
            level_map(x + 22, y + 98, w - 44, price, c.get("support") or [], c.get("resistance") or [], u)
        return y + h

    @objc.python_method
    def _table(self, c, x, y, w, draw):
        rows = c.get("rows", [])
        title = c.get("title", "")
        h = 14 + (22 if title else 0) + 26 * len(rows) + 6
        self._box(x, y, w, h, draw)
        if not draw:
            return y + h
        yy = y + 12
        if title:
            attr(title.upper(), 10, DIM, 1.0, 0.6, kern=1.1).drawAtPoint_((x + 16, yy))
            yy += 22
        for i, row in enumerate(rows):
            name, val, ch = (list(row) + [None, None])[:3]
            if i:
                C(WHITE, 0.05).set()
                rrect(x + 16, yy - 3, w - 32, 0.6, 0).fill()
            draw_in(attr(name, 13, WHITE, 0.92, 0.0, trunc=True), x + 16, yy + 2, w * 0.45, 18)
            va = attr(val, 13, WHITE, 0.92, 0.0, mono=True)
            vx = x + w - 16 - (86 if ch is not None else 0) - tw(va)
            va.drawAtPoint_((vx, yy + 3))
            if ch is not None:
                ca = attr(pct(ch), 12.5, chg_col(ch), 1.0, 0.45, mono=True)
                ca.drawAtPoint_((x + w - 16 - tw(ca), yy + 3))
            yy += 26
        return y + h

    @objc.python_method
    def _news(self, c, x, y, w, draw):
        items = c.get("items", [])
        heights = []
        for age, src, title, link in items:
            heights.append(th(attr(title, 13, WHITE, 1, wrap=True), w - 32) + 22)
        h = 34 + sum(heights) + 4
        self._box(x, y, w, h, draw)
        if not draw:
            return y + h
        attr(c.get("title", "News").upper(), 10, DIM, 1.0, 0.6, kern=1.1).drawAtPoint_((x + 16, y + 12))
        yy = y + 34
        for (age, src, title, link), hh in zip(items, heights):
            meta = attr(f"{src}  ·  {age}", 10.5, ACCENT, 0.85, 0.4)
            meta.drawAtPoint_((x + 16, yy))
            ta = attr(title, 13, WHITE, 0.92, 0.0, wrap=True)
            draw_in(ta, x + 16, yy + 15, w - 32)
            if link:
                self.links.append(((x, yy, w, hh), link))
            yy += hh
        return y + h

    @objc.python_method
    def _facts(self, c, x, y, w, draw):
        """A grid of label/value tiles (fundamentals)."""
        tiles = c.get("tiles", [])
        cols = 3
        rows = (len(tiles) + cols - 1) // cols
        title = c.get("title", "")
        h = (34 if title else 12) + rows * 46 + 6
        self._box(x, y, w, h, draw)
        if not draw:
            return y + h
        if title:
            attr(title.upper(), 10, DIM, 1.0, 0.6, kern=1.1).drawAtPoint_((x + 16, y + 12))
        cw = (w - 32) / cols
        for i, tile in enumerate(tiles):
            lab, val = tile[0], tile[1]
            col = tile[2] if len(tile) > 2 and tile[2] else WHITE
            cx = x + 16 + (i % cols) * cw
            cy = y + (34 if title else 12) + (i // cols) * 46
            attr(lab, 10.5, DIM, 1.0, 0.3).drawAtPoint_((cx, cy))
            draw_in(attr(val, 15, col, 0.95, 0.35, mono=True, trunc=True), cx, cy + 15, cw - 8, 20)
        return y + h


def _checks_impl(self, c, x, y, w, draw):
    rows = c.get("rows", [])
    title = c.get("title", "")
    h = 14 + (22 if title else 0) + 26 * len(rows) + 6
    self._box(x, y, w, h, draw)
    if not draw:
        return y + h
    yy = y + 12
    if title:
        attr(title.upper(), 10, DIM, 1.0, 0.6, kern=1.1).drawAtPoint_((x + 16, yy))
        yy += 22
    for area, verdict, txt in rows:
        col = UP if verdict == "good" else DOWN if verdict == "weak" else (1.0, 0.75, 0.25)
        C(col).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x + 16, yy + 6, 7, 7)).fill()
        attr(area.capitalize(), 12, DIM, 1.0, 0.4).drawAtPoint_((x + 32, yy + 2))
        draw_in(attr(txt, 13, WHITE, 0.92, 0.0, trunc=True), x + 120, yy + 1, w - 136, 18)
        yy += 26
    return y + h


ContentView._checks = objc.python_method(_checks_impl)


class ScrollDoc(NSScrollView):
    def acceptsFirstMouse_(self, e):
        return True

    def tile(self):                                    # never let AppKit bring a scroll bar back
        objc.super(ScrollDoc, self).tile()
        for sc in (self.verticalScroller(), self.horizontalScroller()):
            if sc is not None:
                sc.setHidden_(True)


class InputField(NSTextField):
    def acceptsFirstMouse_(self, e):
        return True


# ====================================================================== root view
CONN_FIELDS = [("api_key", "API key", False), ("client_code", "Client code (login ID)", False),
               ("mpin", "MPIN", True), ("totp_secret", "TOTP secret (from Enable TOTP)", True)]


def conn_geom(W, y0):
    """Rects (flipped coords) for the Connections panel: fields and buttons."""
    g = {}
    fw = (W - 48 - 12) / 2
    g["angel_card"] = (24, y0 + 22, W - 48, 172)
    for i, (k, _, _) in enumerate(CONN_FIELDS):
        g[k] = (40 + (i % 2) * (fw - 4), y0 + 58 + (i // 2) * 40, fw - 20, 30)
    by = y0 + 144
    g["angel_connect"] = (40, by, 104, 30)
    g["angel_disconnect"] = (152, by, 104, 30)
    g["angel_forget"] = (264, by, 90, 30)
    g["ai_card"] = (24, y0 + 206, W - 48, 150)
    sw = 118
    for i, k in enumerate(("ai_eng_off", "ai_eng_cc", "ai_eng_api")):
        g[k] = (40 + i * (sw + 6), y0 + 240, sw, 28)
    g["ai_key"] = (40, y0 + 280, W - 48 - 32 - 112 - 108, 30)
    g["ai_save"] = (W - 24 - 16 - 100 - 108, y0 + 280, 100, 30)
    g["ai_forget"] = (W - 24 - 16 - 100, y0 + 280, 100, 30)
    return g


class FloatOrbView(NSView):
    """ULTRON's body, floating at the top centre under the notch while she explains a chart (the panel is folded into the notch)."""
    def isFlipped(self):
        return True

    def drawRect_(self, rect):
        try:
            a = self.app
            b = self.bounds().size
            a.orb.draw(b.width / 2, b.height / 2, 46, 0.82, style=a.orb.style)
        except Exception as e:  # noqa: BLE001
            print("float orb draw error:", repr(e), flush=True)


def make_float_orb(app):
    S = 190
    scr = app._screen().frame()
    vf = app._screen().visibleFrame()
    top = vf.origin.y + vf.size.height             # just under the menu bar / notch
    w = NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(
        NSMakeRect(app._pill_xy(scr)[0] - S / 2, min(top, app._pill_xy(scr)[1] - app.bar_h) - S + 28, S, S),
        NSWindowStyleMaskBorderless, NSBackingStoreBuffered, False)
    w.setOpaque_(False)
    w.setBackgroundColor_(NSColor.clearColor())
    w.setIgnoresMouseEvents_(True)
    w.setHasShadow_(False)
    w.setLevel_(LEVEL - 1)
    w.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorStationary)
    v = FloatOrbView.alloc().initWithFrame_(NSMakeRect(0, 0, S, S))
    v.app = app
    w.setContentView_(v)
    w.setAlphaValue_(0.0)
    return w, v


class RootView(NSView):
    def mouseDragged_(self, e):
        a = self.app
        d = getattr(self, "_down", None)
        if not d or not getattr(self, "_drag_ok", False):
            return
        loc = NSEvent.mouseLocation()
        dx, dy = loc.x - d[0].x, loc.y - d[0].y
        if not getattr(a, "dragging", False) and dx * dx + dy * dy < 36:
            return
        a.dragging = True
        a.panel.setFrameOrigin_((d[1].x + dx, d[1].y + dy))

    def mouseUp_(self, e):
        a = self.app
        if getattr(a, "dragging", False):
            a.end_drag()
        elif not a.expanded and getattr(self, "_down", None):
            a.open(focus=True)
        self._down = None

    def initWithFrame_(self, f):
        self = objc.super(RootView, self).initWithFrame_(f)
        if self is None:
            return None
        self.app = None
        self.chip_rects = []
        self.btn_rects = []
        self.look_rects = []
        self.hover_chip = -1
        self.hover_btn = None
        self.hover_look = -1
        ta = NSTrackingArea.alloc().initWithRect_options_owner_userInfo_(
            self.bounds(), NSTrackingMouseEnteredAndExited | NSTrackingMouseMoved | NSTrackingActiveAlways
            | NSTrackingInVisibleRect, self, None)
        self.addTrackingArea_(ta)
        return self

    def isFlipped(self):
        return True

    def acceptsFirstMouse_(self, e):
        return True

    def mouseEntered_(self, e):
        self.app.hover(True)

    def mouseExited_(self, e):
        self.hover_chip = -1
        self.hover_btn = None
        self.hover_look = -1
        self.app.orb_hover = False
        self.app.hover(False)

    def mouseMoved_(self, e):
        p = self.convertPoint_fromView_(e.locationInWindow(), None)

        def inside(r):
            return r[0] <= p.x <= r[0] + r[2] and r[1] <= p.y <= r[1] + r[3]
        self.hover_chip = next((i for i, (r, _) in enumerate(self.chip_rects) if inside(r)), -1)
        self.hover_btn = next((act for r, act in self.btn_rects if inside(r)), None)
        self.hover_look = next((i for i, (r, _) in enumerate(self.look_rects) if inside(r)), -1)
        self.hover_key = self.look_rects[self.hover_look][1] if self.hover_look >= 0 else None
        self.app.orb_hover = self.hover_btn == "mic" and self.app.expanded
        hand = self.hover_chip >= 0 or self.hover_btn is not None or self.hover_look >= 0
        (NSCursor.pointingHandCursor() if hand else NSCursor.arrowCursor()).set()

    def mouseDown_(self, e):
        p = self.convertPoint_fromView_(e.locationInWindow(), None)
        a = self.app
        a.interacted = True
        a.hot_until = time.time() + 1.5
        self._down = (NSEvent.mouseLocation(), a.panel.frame().origin)
        on_btn = any(r[0] <= p.x <= r[0] + r[2] and r[1] <= p.y <= r[1] + r[3] for r, _ in self.btn_rects)
        self._drag_ok = (not a.expanded) or (p.y < a.bar_h + 44 and not on_btn)   # the pill, or the open header
        if not a.expanded:
            return                                       # opens on mouse-up, unless it was a drag
        for r, act in self.btn_rects:
            if r[0] <= p.x <= r[0] + r[2] and r[1] <= p.y <= r[1] + r[3]:
                a.button(act)
                return
        for r, chip in self.chip_rects:
            if r[0] <= p.x <= r[0] + r[2] and r[1] <= p.y <= r[1] + r[3]:
                a.submit(chip)
                return
        for r, key in self.look_rects:
            if r[0] <= p.x <= r[0] + r[2] and r[1] <= p.y <= r[1] + r[3]:
                if key.startswith("tab:"):
                    a.look_tab = key[4:]
                elif key.startswith("fav:"):
                    favs = list(a.settings.get("fav_looks", []))
                    k_ = key[4:]
                    favs.remove(k_) if k_ in favs else favs.append(k_)
                    a.settings["fav_looks"] = favs
                    save_settings(a.settings)
                elif key.startswith("page:"):
                    _G = a.look_groups()
                    tab = a.current_look_tab()
                    pages = max(1, -(-len(dict(_G)[tab]) // 18))
                    a.look_pages = getattr(a, "look_pages", {})
                    a.look_pages[tab] = (a.look_pages.get(tab, 0) + int(key[5:])) % pages
                else:
                    a.set_look(key)
                return
        a.focus_input()

    def drawRect_(self, rect):
        try:
            self._draw()
        except Exception as e:
            print("draw error:", repr(e), flush=True)

    @objc.python_method
    def _shape(self, W, H, open_t):
        """Notch-like silhouette: flat top, concave shoulders, round bottom corners. Away from the top edge it is a
        free-floating capsule (closed) / rounded card (open)."""
        if not self.app.docked() or getattr(self.app, "dragging", False):
            r = lerp(H / 2, 26, open_t) if open_t < 1 else 26
            return rrect(0, 0, W, H, min(r, H / 2, W / 2))
        rb = lerp(10, 30, open_t)       # bottom radius
        sh = lerp(6, 12, open_t)        # shoulder radius
        p = NSBezierPath.bezierPath()
        p.moveToPoint_((0, 0))
        p.curveToPoint_controlPoint1_controlPoint2_((sh, sh), (sh * 0.55, 0), (sh, sh * 0.45))
        p.lineToPoint_((sh, H - rb))
        p.curveToPoint_controlPoint1_controlPoint2_((sh + rb, H), (sh, H - rb * 0.45), (sh + rb * 0.45, H))
        p.lineToPoint_((W - sh - rb, H))
        p.curveToPoint_controlPoint1_controlPoint2_((W - sh, H - rb), (W - sh - rb * 0.45, H), (W - sh, H - rb * 0.45))
        p.lineToPoint_((W - sh, sh))
        p.curveToPoint_controlPoint1_controlPoint2_((W, 0), (W - sh, sh * 0.45), (W - sh * 0.55, 0))
        p.closePath()
        return p

    @objc.python_method
    def _draw(self):
        a = self.app
        b = self.bounds()
        W, H = b.size.width, b.size.height
        ot = a.open_t
        shape = self._shape(W, H, ot)
        C(BG).set()
        shape.fill()
        if not a.docked() or getattr(a, "dragging", False):   # floating: a faint edge so it reads on dark windows
            C(WHITE, 0.14).set()
            shape.setLineWidth_(1.0)
            shape.stroke()
        if ot > 0.02:
            g = NSGradient.alloc().initWithColors_([C(ACCENT, 0.0), C(ACCENT, 0.035 * ot), C(ACCENT, 0.0)])
            g.drawInBezierPath_angle_(shape, 90)
        self.chip_rects, self.btn_rects, self.look_rects = [], [], []
        if ot < 0.5:
            self._collapsed(W, H, 1 - ot * 2)
        else:
            self._expanded(W, H, (ot - 0.5) * 2)

    @objc.python_method
    def _collapsed(self, W, H, alpha):
        a = self.app
        sh = 6
        r = max(7.0, H / 2 - 6)          # stays well inside the pill: never touches its edges
        ocx = sh + 12 + r
        if a.orb.style == "atom":
            a.orb.mini(ocx, H / 2, r, alpha)
        else:
            NSGraphicsContext.saveGraphicsState()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ocx - r - 2, H / 2 - r - 2, 2 * r + 4, 2 * r + 4)).addClip()
            a.orb.draw(ocx, H / 2, r * 0.95, alpha)
            NSGraphicsContext.restoreGraphicsState()
        if a.live_on():                  # small breathing green dot: the mic is live
            pa = 0.55 + 0.45 * _breath()
            C(UP, alpha * pa).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(ocx + r - 3, H / 2 - r - 1, 6, 6)).fill()
        ops = getattr(a, "op_status", "")
        if ops:
            pa_ = 0.6 + 0.4 * math.sin(time.time() * 4)
            C(ACCENT, alpha * pa_).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(W - sh - 18, H / 2 - 3, 6, 6)).fill()
            oa = attr(ops, 10.5, WHITE, alpha * 0.9, 0.45, trunc=True)
            room = (W - sh - 26) - (W / 2 + a.notch_w / 2 + 6) if a.notch_w else W - sh - 40 - (sh + 22 + 2 * r)
            x0 = W - sh - 26 - min(tw(oa), room)
            draw_in(oa, x0, H / 2 - 7.5, min(tw(oa), room) + 2, 15)
            return
        tk = a.ticker_text()
        if tk:
            name, val, ch = tk
            na = attr(name, 11, DIM, alpha, 0.5)
            ca = attr(pct(ch), 11, chg_col(ch), alpha, 0.5, mono=True)
            va = attr(val, 11.5, WHITE, alpha, 0.45, mono=True)
            x = W - sh - 14 - tw(ca)
            ca.drawAtPoint_((x, H / 2 - 7))
            x -= tw(va) + 6
            va.drawAtPoint_((x, H / 2 - 7.5))
            x -= tw(na) + 6
            busy = a.orb.state in ("listening", "thinking", "speaking")
            if (a.notch_w and x > W / 2 + a.notch_w / 2) or (not a.notch_w and not busy and x > sh + 22 + 2 * r):
                na.drawAtPoint_((x, H / 2 - 7))
        if a.orb.state in ("listening", "thinking", "speaking"):
            lab = {"listening": "Listening", "thinking": "Thinking", "speaking": "ULTRON"}[a.orb.state]
            la = attr(lab, 11, ACCENT, alpha, 0.5)
            if sh + 30 + 2 * r + tw(la) < W / 2 - a.notch_w / 2 or not a.notch_w:
                la.drawAtPoint_((sh + 22 + 2 * r, H / 2 - 7))

    @objc.python_method
    def _expanded(self, W, H, alpha):
        a = self.app
        top = a.bar_h
        # header -----------------------------------------------------------------
        hy = top + 10
        big = a.big_orb_t
        name_a = attr("ULTRON", 13, WHITE, alpha, 0.62, kern=2.6)
        name_a.drawAtPoint_((24, hy + 5))
        st = a.status_text()
        sx0 = 24 + tw(name_a) + 12
        if LT.LITE:
            attr("LITE", 8.5, ACCENT, alpha, 0.7, kern=1.2).drawAtPoint_((sx0 - 8, hy + 8))
            sx0 += 28
        # everything else lives behind one menu button (owner, 9 Dec: the header should say little)
        menu = getattr(a, "menu_open", False) or a.picking
        mr_ = (W - 26 - 24, hy + 2, 24, 24)
        self.btn_rects.append((mr_, "menu"))
        hov = self.hover_btn == "menu"
        C(ACCENT if menu else WHITE, (0.30 if menu else 0.14 if hov else 0.06) * alpha).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(*mr_)).fill()
        cxm, cym = mr_[0] + 12, mr_[1] + 12
        C(WHITE, 0.85 * alpha).set()
        if menu:                                   # open: an x
            pm = NSBezierPath.bezierPath()
            pm.setLineWidth_(1.4)
            pm.setLineCapStyle_(1)
            pm.moveToPoint_((cxm - 4, cym - 4)); pm.lineToPoint_((cxm + 4, cym + 4))
            pm.moveToPoint_((cxm + 4, cym - 4)); pm.lineToPoint_((cxm - 4, cym + 4))
            pm.stroke()
        else:                                      # closed: three dots
            for dx in (-5, 0, 5):
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cxm + dx - 1.4, cym - 1.4, 2.8, 2.8)).fill()
        if not a.perms_ok() and not menu:          # a missing permission still shows: a small amber dot on the menu
            C((1.0, 0.7, 0.2), alpha).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(mr_[0] + 18, mr_[1], 6, 6)).fill()
        right = mr_[0] - 8
        if menu:
            bx = right
            for act in ("close", "full", "mute", "voice", "lang", "looks", "perms", "conn"):
                bw = 24
                r = (bx - bw, hy + 2, bw, 24)
                self.btn_rects.append((r, act))
                self._icon(act, r, alpha, hover=self.hover_btn == act,
                           on=(a.picking and act == getattr(a, "pick_kind", "looks")),
                           alert=(act == "perms" and not a.perms_ok()))
                bx -= bw + 6
            live = a.live_on()
            hov = self.hover_btn == "live"
            la = attr("LIVE ON" if live else "LIVE OFF", 9.5, UP if live else DIM, alpha, 0.6, kern=1.0)
            lw = tw(la) + 46
            lr = (bx - 4 - lw, hy + 3, lw, 22)
            C(UP if live else WHITE, (0.16 if live else 0.06) * alpha * (1.4 if hov else 1.0)).set()
            rrect(*lr, 11).fill()
            sx, sy = lr[0] + 8, lr[1] + 6
            C(UP if live else FAINT, alpha * 0.9).set()
            rrect(sx, sy, 18, 10, 5).fill()
            C(WHITE, alpha).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx + (9 if live else 1), sy + 1, 8, 8)).fill()
            la.drawAtPoint_((lr[0] + 32, lr[1] + 5))
            self.btn_rects.append((lr, "live"))
            right = lr[0] - 8
        elif a.live_on():                          # live mic: just a green dot next to the name
            C(UP, alpha * (0.55 + 0.45 * _breath())).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(sx0 - 6, hy + 4, 5, 5)).fill()
        sa = attr(st, 12, ACCENT if a.orb.state != "idle" else DIM, alpha, 0.3, trunc=True)
        if right - sx0 - 10 > 30:
            draw_in(sa, sx0, hy + 6, right - sx0 - 10, 18)
        # stage: ULTRON herself ---------------------------------------------------------
        sy = top + 44
        sh_ = a.stage_h()
        R = lerp(52, 74, big)
        cy_ = sy + sh_ / 2 - 8
        a.orb.draw(W / 2, cy_, R, alpha)
        self.btn_rects.append(((W / 2 - R, cy_ - R, 2 * R, 2 * R), "mic"))
        cap = a.caption()
        if cap:
            ca = attr(cap, 12, DIM if a.orb.state == "idle" else ACCENT, alpha * 0.9, 0.3, align=1, trunc=True)
            draw_in(ca, 40, cy_ + R + 12, W - 80, 18)
        if a.picking:
            if getattr(a, "pick_kind", "looks") == "perms":
                self._perms(W, sy + sh_, alpha)
            elif getattr(a, "pick_kind", "looks") == "conn":
                self._conn(W, sy + sh_, alpha)
            elif getattr(a, "pick_kind", "looks") == "voice":
                self._voices(W, sy + sh_, alpha)
            else:
                self._picker(W, sy + sh_, alpha)
        # chips ----------------------------------------------------------------------
        chips = a.chips
        cy = H - 98
        if chips and big < 0.5:
            cx = 22
            for i, ch in enumerate(chips):
                ca = attr(ch, 12, WHITE, alpha * 0.9, 0.2)
                cw = tw(ca) + 22
                if cx + cw > W - 22:
                    break
                hov = i == self.hover_chip
                C(WHITE, (0.11 if hov else 0.06) * alpha).set()
                rrect(cx, cy, cw, 26, 13).fill()
                ca.drawAtPoint_((cx + 11, cy + 5))
                self.chip_rects.append(((cx, cy, cw, 26), ch))
                cx += cw + 8
        # input bar -------------------------------------------------------------------
        iy = H - 60
        C(WHITE, 0.07 * alpha).set()
        rrect(18, iy, W - 36, 40, 20).fill()
        # mic button
        mr = (W - 18 - 40, iy, 40, 40)
        self.btn_rects.append((mr, "mic"))
        listening = a.orb.state == "listening"
        C(ACCENT if listening else WHITE, (0.9 if listening else 0.12) * alpha).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(mr[0] + 5, iy + 5, 30, 30)).fill()
        self._mic_glyph(mr[0] + 20, iy + 20, BG if listening else WHITE, alpha)

    @objc.python_method
    def _picker(self, W, y0, alpha):
        LOOKS = look_lists()[1]
        a = self.app
        GROUPS = a.look_groups()
        attr("LOOKS", 10, DIM, alpha, 0.6, kern=1.2).drawAtPoint_((24, y0 + 2))
        tab = a.current_look_tab()
        # tabs: left to right after the label, wrapping onto a second row when they don't fit
        tx, ty = 24 + 62, y0 - 3
        for gname, keys in GROUPS:
            la = attr(f"{gname} {len(keys)}", 10, WHITE if gname == tab else DIM, alpha, 0.55)
            w_ = tw(la) + 18
            if tx + w_ > W - 24:
                tx, ty = 24 + 62, ty + 28
            r_ = (tx, ty, w_, 22)
            C(ACCENT if gname == tab else WHITE, (0.22 if gname == tab else 0.06) * alpha).set()
            rrect(*r_, 11).fill()
            la.drawAtPoint_((tx + 9, ty + 4))
            self.look_rects.append((r_, "tab:" + gname))
            tx += w_ + 6
        extra = ty - (y0 - 3)
        a.look_tab_extra = extra
        y0 += extra
        names = dict(LOOKS)
        allk = dict(GROUPS)[tab]
        per = 18                                     # 50 per category: show 3 rows a page
        pages = max(1, -(-len(allk) // per))
        pg = min(getattr(a, "look_pages", {}).get(tab, 0), pages - 1)
        shown = [(k, names[k]) for k in allk[pg * per:(pg + 1) * per]]
        if pages > 1:
            pa = attr(f"{pg + 1} / {pages}", 10, DIM, alpha, 0.5)
            px = W - 24 - 26 - tw(pa) - 34
            for lab, act, rx in (("‹", "page:-1", px), ("›", "page:1", W - 24 - 26)):
                r_ = (rx, y0 + 4, 26, 20)
                C(WHITE, 0.07 * alpha).set()
                rrect(*r_, 10).fill()
                draw_in(attr(lab, 13, WHITE, alpha, 0.5, align=1), rx, y0 + 5, 26, 18)
                self.look_rects.append((r_, act))
            pa.drawAtPoint_((px + 34, y0 + 7))
        y0 += 6
        cols, cw, chh = 6, (W - 48) / 6, 96
        for i, (key, name) in enumerate(shown):
            x = 24 + (i % cols) * cw
            y = y0 + 22 + (i // cols) * (chh + 8)
            sel = key == a.orb.style
            hov = key == getattr(self, "hover_key", None)
            C(ACCENT if sel else WHITE, (0.16 if sel else 0.09 if hov else 0.04) * alpha).set()
            rrect(x + 3, y, cw - 6, chh, 14).fill()
            if sel:
                b = rrect(x + 3.5, y + 0.5, cw - 7, chh - 1, 14)
                b.setLineWidth_(1.2)
                C(ACCENT, 0.8 * alpha).set()
                b.stroke()
            NSGraphicsContext.saveGraphicsState()
            rrect(x + 3, y, cw - 6, chh - 22, 14).addClip()
            a.orb.draw(x + cw / 2, y + 38, 25 * (1.08 if hov else 1.0), alpha, style=key)
            NSGraphicsContext.restoreGraphicsState()
            la = attr(name, 11, WHITE if sel or hov else DIM, alpha, 0.45, align=1)
            draw_in(la, x, y + chh - 22, cw, 16)
            fav = key in a.settings.get("fav_looks", [])
            if sel or fav or hov:                        # star: add / remove from favourites
                sr = (x + cw - 26, y + 5, 18, 18)
                draw_in(attr("★" if fav else "☆", 13, (1.0, 0.8, 0.3) if fav else DIM, alpha, 0.4, align=1), sr[0], sr[1], sr[2], 18)
                self.look_rects.append((sr, "fav:" + key))
            self.look_rects.append(((x + 3, y, cw - 6, chh), key))

    @objc.python_method
    def _conn(self, W, y0, alpha):
        a = self.app
        g = conn_geom(W, y0)
        attr("CONNECTIONS  ·  saved only on this Mac", 10, DIM, alpha, 0.6, kern=1.0).drawAtPoint_((24, y0 + 2))
        GOOD, WARN, BAD = (0.3, 0.85, 0.55), (1.0, 0.75, 0.25), (0.96, 0.4, 0.4)

        def card(r):
            C(WHITE, 0.045 * alpha).set()
            rrect(*r, 14).fill()

        def status(x, y, txt, col):
            C(col, alpha).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x, y + 4, 8, 8)).fill()
            attr(txt, 11.5, col, alpha, 0.4, trunc=True).drawAtPoint_((x + 14, y))

        def button(key, label, primary=False, danger=False):
            r = g[key]
            hov = self.hover_btn == key
            col = ACCENT if primary else (BAD if danger else WHITE)
            C(col, ((0.9 if hov else 0.75) if primary else (0.16 if hov else 0.08)) * alpha).set()
            rrect(*r, r[3] / 2).fill()
            la = attr(label, 12, BG if primary else (BAD if danger else WHITE), alpha, 0.55, align=1)
            draw_in(la, r[0], r[1] + (r[3] - 16) / 2, r[2], 18)
            self.btn_rects.append((r, key))

        # Angel One
        card(g["angel_card"])
        cx, cy = g["angel_card"][0] + 16, g["angel_card"][1] + 12
        attr("Angel One  ·  live prices, option chain, MCX, holdings", 13, WHITE, alpha, 0.55).drawAtPoint_((cx, cy))
        st = a.angel.state
        txt, col = ((f"Connected{' · ' + a.angel.user if a.angel.user else ''}", GOOD) if a.angel.ready() else
                    ("Connecting…", WARN) if st == "connecting" else
                    (st.replace("error: ", "Error: ")[:60], BAD) if st.startswith("error") else
                    ("Saved, not connected" if a.angel.has_creds() else "Not set up", DIM))
        status(g["angel_card"][0] + g["angel_card"][2] - 200, cy + 1, txt, col)
        for k, _, _ in CONN_FIELDS:
            r = g[k]
            C(WHITE, 0.07 * alpha).set()
            rrect(r[0] - 6, r[1], r[2] + 12, r[3], 9).fill()
        button("angel_connect", "Connect", primary=True)
        button("angel_disconnect", "Disconnect")
        button("angel_forget", "Forget", danger=True)
        draw_in(attr("From smartapi.angelone.in › My Apps. Read-only: ULTRON never places orders.", 10.5, FAINT,
                     alpha, 0.0, wrap=True), 372, g["angel_connect"][1] - 1, W - 372 - 40)

        # AI
        card(g["ai_card"])
        ax, ay = g["ai_card"][0] + 16, g["ai_card"][1] + 12
        attr("AI brain  ·  open conversation, business explainers", 13, WHITE, alpha, 0.55).drawAtPoint_((ax, ay))
        llm = getattr(a.brain, "llm", None)
        on = bool(llm and llm.ready())
        eng = llm.engine if llm else "off"
        status(g["ai_card"][0] + g["ai_card"][2] - 200, ay + 1, ("On · " + llm.label()) if on else
               ("Off (rules only)" if eng == "off" else llm.label()), GOOD if on else (DIM if eng == "off" else WARN))
        for key, lab, e in (("ai_eng_off", "Off", "off"), ("ai_eng_cc", "Claude Code", "claude_code"),
                            ("ai_eng_api", "API key", "api")):
            r = g[key]
            sel = eng == e
            hov = self.hover_btn == key
            C(ACCENT if sel else WHITE, (0.85 if sel else 0.12 if hov else 0.06) * alpha).set()
            rrect(*r, r[3] / 2).fill()
            draw_in(attr(lab, 12, BG if sel else WHITE, alpha, 0.55, align=1), r[0], r[1] + 6, r[2], 18)
            self.btn_rects.append((r, key))
        r = g["ai_key"]
        C(WHITE, 0.07 * alpha).set()
        rrect(r[0] - 6, r[1], r[2] + 12, r[3], 9).fill()
        button("ai_save", "Save key", primary=True)
        if llm and llm.has_key():
            button("ai_forget", "Remove key", danger=True)
        hint = {"off": "ULTRON answers with its own rules and live data. Turn on an engine for open conversation.",
                "claude_code": "Uses your Claude Code login on this Mac (no API key). Questions + live numbers go to Claude.",
                "api": "Anthropic (sk-ant-…) or OpenAI (sk-…) key. Questions + live numbers go to that AI."}[eng]
        attr(hint, 10.5, FAINT, alpha, 0.0, trunc=True).drawAtPoint_((40, g["ai_key"][1] + 40))

    @objc.python_method
    def _voices(self, W, y0, alpha):
        """Voice library: 20 male (ULTRON) and 20 female (FRIDAY). Click one to choose it and hear it."""
        from . import voices as VO
        a = self.app
        cur = VO.current(a.settings)
        tab = getattr(a, "voice_tab", None) or cur["gender"]
        attr("VOICE  ·  click one to choose it and hear it", 10, DIM, alpha, 0.6, kern=1.0).drawAtPoint_((24, y0 + 2))
        tx = W - 24
        for key, lab in (("f", "FEMALE · FRIDAY"), ("m", "MALE · ULTRON")):
            on = tab == key
            la = attr(lab, 9.5, WHITE if on else DIM, alpha, 0.6, kern=1.0)
            bw = tw(la) + 22
            r = (tx - bw, y0 - 2, bw, 22)
            C(ACCENT if on else WHITE, (0.30 if on else 0.10 if self.hover_btn == "vtab:" + key else 0.05) * alpha).set()
            rrect(*r, 11).fill()
            la.drawAtPoint_((r[0] + 11, r[1] + 5))
            self.btn_rects.append((r, "vtab:" + key))
            tx -= bw + 6
        lst = VO.MALE if tab == "m" else VO.FEMALE
        cols, gap = 4, 8
        cw = (W - 48 - gap * (cols - 1)) / cols
        ch = 66
        for i, v in enumerate(lst):
            cx = 24 + (i % cols) * (cw + gap)
            cy = y0 + 28 + (i // cols) * (ch + gap)
            sel = v["id"] == cur["id"]
            hov = self.hover_btn == "voice:" + v["id"]
            C(ACCENT if sel else WHITE, (0.26 if sel else 0.10 if hov else 0.045) * alpha).set()
            rrect(cx, cy, cw, ch, 12).fill()
            if sel:
                C(ACCENT, 0.9 * alpha).set()
                b = rrect(cx + 0.5, cy + 0.5, cw - 1, ch - 1, 12)
                b.setLineWidth_(1.2)
                b.stroke()
            # little level bars: how deep / heavy the recipe is
            fx = v.get("fx") or {}
            depth = min(1.0, max(0.0, (-(fx.get("main_cents", 0)) / 600 + fx.get("sub_gain", 0)) / 1.4 + (0.15 if v["gender"] == "m" else 0)))
            for k in range(5):
                C(ACCENT if k < round(depth * 5) else WHITE, (0.9 if k < round(depth * 5) else 0.15) * alpha).set()
                rrect(cx + cw - 12 - (4 - k) * 4, cy + 12 - k * 1.5, 2.4, 4 + k * 1.5, 1).fill()
            draw_in(attr(("✓ " if sel else "") + v["name"], 12, WHITE, alpha, 0.55, trunc=True), cx + 10, cy + 9, cw - 40, 18)
            draw_in(attr(v["desc"], 9.5, DIM, alpha, 0.0, wrap=True), cx + 10, cy + 29, cw - 16, 32)
            self.btn_rects.append(((cx, cy, cw, ch), "voice:" + v["id"]))

    @objc.python_method
    def _perms(self, W, y0, alpha):
        a = self.app
        attr("PERMISSIONS  ·  click one to open its page in System Settings", 10, DIM, alpha, 0.6, kern=1.0).drawAtPoint_((24, y0 + 2))
        st = a.perm_status()
        y = y0 + 24
        for key, name, why in PERMS:
            ok = st.get(key)
            hov = self.hover_btn == "perm:" + key
            C(WHITE, (0.09 if hov else 0.045) * alpha).set()
            rrect(24, y, W - 48, 56, 14).fill()
            # status dot
            col = (0.3, 0.85, 0.55) if ok else (1.0, 0.62, 0.2)
            C(col, alpha).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(42, y + 23, 10, 10)).fill()
            C(col, 0.25 * alpha).set()
            NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(38, y + 19, 18, 18)).fill()
            attr(name, 13.5, WHITE, alpha, 0.5).drawAtPoint_((68, y + 9))
            attr(why, 11, DIM, alpha, 0.0).drawAtPoint_((68, y + 30))
            lab = attr("Allowed" if ok else "Open Settings  ›", 11.5, col if ok else WHITE, alpha, 0.5)
            lw = tw(lab) + 24
            bx = W - 24 - 14 - lw
            C(col if not ok else WHITE, (0.9 if not ok and hov else 0.22 if not ok else 0.05) * alpha).set()
            rrect(bx, y + 15, lw, 26, 13).fill()
            lab.drawAtPoint_((bx + 12, y + 20))
            self.btn_rects.append(((24, y, W - 48, 56), "perm:" + key))
            y += 64
        rs = attr("Turned one on? Restart ULTRON so macOS applies it  ›", 11.5, ACCENT, alpha, 0.4)
        rs.drawAtPoint_((W / 2 - tw(rs) / 2, y + 4))
        self.btn_rects.append(((W / 2 - tw(rs) / 2 - 8, y, tw(rs) + 16, 24), "restart"))

    @objc.python_method
    def _mic_glyph(self, cx, cy, col, alpha):
        C(col, alpha).set()
        rrect(cx - 3.2, cy - 8, 6.4, 11, 3.2).fill()
        p = NSBezierPath.bezierPath()
        p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx, cy - 1), 6, 0, 180, False)
        p.setLineWidth_(1.5)
        p.stroke()
        rrect(cx - 0.75, cy + 5, 1.5, 3.5, 0.5).fill()

    @objc.python_method
    def _icon(self, act, r, alpha, hover=False, on=False, alert=False):
        x, y, w, h = r
        cx, cy = x + w / 2, y + h / 2
        C(ACCENT if on else WHITE, (0.30 if on else 0.14 if hover else 0.06) * alpha).set()
        NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x, y, w, h)).fill()
        C(WHITE, 0.75 * alpha).set()
        p = NSBezierPath.bezierPath()
        p.setLineWidth_(1.4)
        p.setLineCapStyle_(1)
        if act == "close":
            p.moveToPoint_((cx - 4, cy - 4)); p.lineToPoint_((cx + 4, cy + 4))
            p.moveToPoint_((cx + 4, cy - 4)); p.lineToPoint_((cx - 4, cy + 4))
            p.stroke()
        elif act == "mute":
            sp = NSBezierPath.bezierPath()
            sp.moveToPoint_((cx - 6, cy - 2.5)); sp.lineToPoint_((cx - 3, cy - 2.5)); sp.lineToPoint_((cx + 1, cy - 6))
            sp.lineToPoint_((cx + 1, cy + 6)); sp.lineToPoint_((cx - 3, cy + 2.5)); sp.lineToPoint_((cx - 6, cy + 2.5))
            sp.closePath()
            sp.fill()
            if self.app.speaker_muted():
                p.moveToPoint_((cx + 3.5, cy - 3)); p.lineToPoint_((cx + 8, cy + 3))
                p.moveToPoint_((cx + 8, cy - 3)); p.lineToPoint_((cx + 3.5, cy + 3))
            else:
                p.appendBezierPathWithArcWithCenter_radius_startAngle_endAngle_clockwise_((cx + 1, cy), 4.5, -45, 45, False)
            p.stroke()
        elif act == "looks":
            for dx in (-3.5, 3.5):
                for dy in (-3.5, 3.5):
                    NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(cx + dx - 2, cy + dy - 2, 4, 4)).fill()
        elif act == "conn":
            # a plug: two prongs and a body
            p.moveToPoint_((cx - 2.5, cy - 7)); p.lineToPoint_((cx - 2.5, cy - 3.5))
            p.moveToPoint_((cx + 2.5, cy - 7)); p.lineToPoint_((cx + 2.5, cy - 3.5))
            p.moveToPoint_((cx, cy + 3)); p.lineToPoint_((cx, cy + 7))
            p.stroke()
            rrect(cx - 5, cy - 3.5, 10, 6.5, 2.5).fill()
            if self.app.angel.ready():
                C((0.3, 0.85, 0.55), alpha).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x + w - 7, y + 1, 6, 6)).fill()
        elif act == "perms":
            # a shield
            sh = NSBezierPath.bezierPath()
            sh.moveToPoint_((cx, cy - 6.5))
            sh.curveToPoint_controlPoint1_controlPoint2_((cx + 5.5, cy - 3.5), (cx + 2.5, cy - 4.8), (cx + 4.5, cy - 4.2))
            sh.curveToPoint_controlPoint1_controlPoint2_((cx, cy + 6.5), (cx + 5.5, cy + 2), (cx + 3, cy + 5))
            sh.curveToPoint_controlPoint1_controlPoint2_((cx - 5.5, cy - 3.5), (cx - 3, cy + 5), (cx - 5.5, cy + 2))
            sh.curveToPoint_controlPoint1_controlPoint2_((cx, cy - 6.5), (cx - 4.5, cy - 4.2), (cx - 2.5, cy - 4.8))
            sh.setLineWidth_(1.3)
            sh.stroke()
            if alert:
                C((1.0, 0.62, 0.2), alpha).set()
                NSBezierPath.bezierPathWithOvalInRect_(NSMakeRect(x + w - 7, y + 1, 6, 6)).fill()
        elif act == "full":
            # four corner brackets: go full screen
            for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
                ex, ey = cx + sx * 5.5, cy + sy * 5.5
                p.moveToPoint_((ex, ey - sy * 3.5)); p.lineToPoint_((ex, ey)); p.lineToPoint_((ex - sx * 3.5, ey))
            p.stroke()
        elif act == "voice":
            # sound bars: the voice library
            for i, hh in enumerate((4, 9, 13, 9, 4)):
                rrect(cx - 7 + i * 3.2, cy - hh / 2, 1.8, hh, 0.9).fill()
        elif act == "lang":
            lab = {"hi": "हि", "en": "EN"}.get(self.app.lang_mode(), "A")
            la = attr(lab, 9.5, WHITE, 0.8 * alpha, 0.6)
            la.drawAtPoint_((cx - tw(la) / 2, cy - 6.5))


# ====================================================================== panel
def _screen_access():
    """(granted, stale): macOS caches CGPreflightScreenCaptureAccess for the life of the process, so a permission
    given while ULTRON runs never showed. Other apps' window titles are only visible with Screen Recording, and
    that check is live. stale=True means granted now but this process still needs a relaunch to capture."""
    try:
        import Quartz
        if Quartz.CGPreflightScreenCaptureAccess():
            return True, False
        me = os.getpid()
        for w in Quartz.CGWindowListCopyWindowInfo(Quartz.kCGWindowListOptionOnScreenOnly, Quartz.kCGNullWindowID) or []:
            if w.get("kCGWindowOwnerPID") != me and w.get("kCGWindowOwnerName") not in ("Window Server", "Dock") \
                    and w.get("kCGWindowName"):
                return True, True
    except Exception:
        pass
    return False, False


class FridayPanel(NSPanel):
    def constrainFrameRect_toScreen_(self, rect, screen):
        return rect

    def canBecomeKeyWindow(self):
        return True

    def cancelOperation_(self, s):
        if self.app:
            self.app.close()


# ====================================================================== app
class FridayApp(NSObject):
    def init(self):
        self = objc.super(FridayApp, self).init()
        if self is None:
            return None
        self.settings = load_settings()
        from . import persona
        persona.set_name(self.settings.get("user_name"))
        self.orb = Orb()
        self.expanded = False
        self.open_t = 0.0
        self.open_target = 0.0
        self.big_orb_t = 0.0
        self.big_target = 0.0
        self.partial = ""
        self.chips = []
        self.state_note = ""
        self.inside = False
        self.last_activity = time.time()
        self.ticker = []          # [(name, val, chg)]
        self.ticker_i = 0
        self.ticker_at = 0.0
        self.busy = False
        self.content_h = 0
        self.engine = None
        self.picking = False
        self.orb_hover = False
        self.hover_at = 0.0
        # set here because asking an Objective-C object for a name it doesn't have costs ~0.5-2 ms, and these are asked
        # for every frame (16 Dec: that alone was a fifth of a core)
        self.live = self.walk = self.stage_win = self.float_win = None
        self.dragging = self.menu_open = self.hover_block = self.hover_opened = False
        self.hot_until = 0.0
        return self

    # ------------------------------------------------------------- setup
    def applicationDidFinishLaunching_(self, n):
        NSApp.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
        self._geom()
        from Foundation import NSNotificationCenter
        NSNotificationCenter.defaultCenter().addObserver_selector_name_object_(
            self, "screensChanged:", "NSApplicationDidChangeScreenParametersNotification", None)
        from AppKit import NSWorkspace as _NSW            # another desktop: the notch folds back to its small size
        _NSW.sharedWorkspace().notificationCenter().addObserver_selector_name_object_(
            self, "spaceChanged:", "NSWorkspaceActiveSpaceDidChangeNotification", None)
        self.open_h = MIN_H

        from .chartread import ChartReader
        from .broker.angel import Angel
        self.angel = Angel(DATA_DIR)
        if self.angel.has_creds():
            AppHelper.callLater(1.5, self.connect_angel)
        self.reader = ChartReader(DATA_DIR)
        from .llm import LLM
        self.brain = brainmod.Brain(DATA_DIR, chart_reader=self.reader.read, llm=LLM(self.settings),
                                    screen_reader=self.reader.screen_text)
        if LT.LITE:
            self.orb.style, self.orb.react = LT.look(self.settings), "calm"
        else:
            from .looks import LOOKS as _LK
            self.orb.style = self.settings.get("look") if self.settings.get("look") in dict(_LK) else "halo"
            from .react import NAMES as _RN
            self.orb.react = self.settings.get("react") if self.settings.get("react") in _RN else "glow"
        lm = self.settings.get("lang")
        self.brain.force_lang = lm if lm in ("hi", "en") else None
        from .voice import Listener, Speaker
        self.speaker = Speaker(rate=self.settings.get("rate", 225), neural=self.settings.get("neural_voice", True),
                               tmp_dir=str(DATA_DIR / "tmp"))
        self.speaker.muted = bool(self.settings.get("muted"))
        try:
            self.speaker.speed = max(-30, min(60, int(self.settings.get("voice_speed", 20))))
            self.speaker.fx = bool(self.settings.get("voice_fx", True))
            self.speaker.pitch_adj = max(-30, min(20, int(self.settings.get("voice_pitch_adj", 0))))
        except (TypeError, ValueError):
            pass
        self.apply_voice(self.settings.get("voice_id"), save=False)
        self.listener = Listener(on_level=self._lvl, on_text=self._heard, on_state=self._lstate)
        self.listener.on_end = lambda: AppHelper.callAfter(self._ack)
        AppHelper.callLater(4.0, self._warm_acks)
        def _mic_check():                            # off the start path (AVFoundation load ~0.3 s)
            from .voice import mic_status, request_mic
            _ms = mic_status()
            print("mic: status at start", _ms, flush=True)
            if _ms == "undetermined":
                request_mic()
        AppHelper.callLater(1.2, _mic_check)

        self.panel = FridayPanel.alloc().initWithContentRect_styleMask_backing_defer_(
            self._rect(0), NSWindowStyleMaskBorderless | NSWindowStyleMaskNonactivatingPanel,
            NSBackingStoreBuffered, False)
        self.panel.app = self
        self.panel.setOpaque_(False)
        self.panel.setBackgroundColor_(NSColor.clearColor())
        self.panel.setFloatingPanel_(True)
        self.panel.setLevel_(LEVEL)
        self.panel.setHasShadow_(True)
        self.panel.setHidesOnDeactivate_(False)
        self.panel.setBecomesKeyOnlyIfNeeded_(True)
        self.panel.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces
                                          | NSWindowCollectionBehaviorStationary
                                          | NSWindowCollectionBehaviorIgnoresCycle
                                          | NSWindowCollectionBehaviorFullScreenAuxiliary)
        self.root = RootView.alloc().initWithFrame_(self.panel.contentView().bounds())
        self.root.app = self
        self.root.setAutoresizingMask_(18)
        self.panel.setContentView_(self.root)

        # conversation (scrolls)
        self.scroll = ScrollDoc.alloc().initWithFrame_(NSMakeRect(0, 0, OPEN_W, 100))
        self.scroll.setDrawsBackground_(False)
        self.scroll.setHasVerticalScroller_(False)     # owner: no visible scroll bar (wheel / trackpad still scroll)
        self.scroll.setHasHorizontalScroller_(False)
        self.scroll.setHorizontalScrollElasticity_(1)  # no sideways bounce
        self.scroll.setBorderType_(0)
        self.content = ContentView.alloc().initWithFrame_(NSMakeRect(0, 0, OPEN_W, 100))
        self.content.collapsible = True
        self.content.collapsed = not self.settings.get("history_open", False)
        self.content.on_toggle = self.toggle_history
        self.scroll.setDocumentView_(self.content)
        self.scroll.setHidden_(True)
        self.root.addSubview_(self.scroll)

        # input
        self.input = InputField.alloc().initWithFrame_(NSMakeRect(0, 0, 100, 22))
        self.input.setBezeled_(False)
        self.input.setDrawsBackground_(False)
        self.input.setFocusRingType_(NSFocusRingTypeNone)
        self.input.setTextColor_(C(WHITE, 0.95))
        self.input.setFont_(font(14))
        self.input.setPlaceholderAttributedString_(attr("Ask ULTRON anything about the market…   tap ⌥ Option to talk",
                                                        14, FAINT))
        self.input.cell().setUsesSingleLineMode_(True)
        self.input.cell().setScrollable_(True)
        self.input.setTarget_(self)
        self.input.setAction_("inputEntered:")
        self.input.setHidden_(True)
        self.root.addSubview_(self.input)
        # Connections panel fields (Angel One + AI key)
        self.conn_fields = {}
        for k, ph, secure in CONN_FIELDS + [("ai_key", "Paste your AI API key", True)]:
            f = (NSSecureTextField if secure else NSTextField).alloc().initWithFrame_(NSMakeRect(0, 0, 100, 22))
            f.setBezeled_(False)
            f.setDrawsBackground_(False)
            f.setFocusRingType_(NSFocusRingTypeNone)
            f.setTextColor_(C(WHITE, 0.95))
            f.setFont_(font(13))
            saved = self.angel.masked().get(k) if k != "ai_key" else ""
            f.setPlaceholderAttributedString_(attr(f"{ph}" + (f"  ({saved})" if saved else ""), 13, FAINT))
            f.cell().setUsesSingleLineMode_(True)
            f.cell().setScrollable_(True)
            f.setHidden_(True)
            self.root.addSubview_(f)
            self.conn_fields[k] = f
        self._layout()

        self.panel.orderFrontRegardless()
        print(time.strftime("%H:%M:%S"), (LT.NAME if LT.LITE else "ULTRON") + " started", "| text", __import__("locale").getencoding(), flush=True)
        from . import modtap
        tap = self.settings.get("tap_key", "left_option")
        if tap and tap != "off":
            if not modtap.trusted():
                modtap.trusted(prompt=True)
            if modtap.trusted():
                self._tap_ok = True
                modtap.install(tap, lambda: AppHelper.callAfter(self.hotkey), lambda: AppHelper.callAfter(self.toggle_live))
            print(time.strftime("%H:%M:%S"), f"tap-to-talk: {tap} ({'ready' if modtap.trusted() else 'needs Accessibility permission'})", flush=True)
        self._status_item()
        AppHelper.callLater(3.5, self._ask_screen_once)
        AppHelper.callLater(3.0, lambda: print(time.strftime("%H:%M:%S"), "permissions:", ", ".join(
            f"{k} {'on' if v else 'off'}" for k, v in self.perm_status().items()), flush=True))
        if "user_name" not in self.settings:          # first run for a new user: ask their name once
            AppHelper.callLater(2.5, self.ask_user_name, True)
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1 / 30 if LT.LITE else 1 / 40, self, "frame:", None, True)
        # a click anywhere outside ULTRON (another app, the desktop) folds the open panel back into the notch
        self._outside_mon = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
            (1 << 1) | (1 << 3) | (1 << 25), lambda e: self._outside_click())
        NSTimer.scheduledTimerWithTimeInterval_target_selector_userInfo_repeats_(1.0, self, "tick:", None, True)
        threading.Thread(target=self._ticker_loop, daemon=True).start()
        threading.Thread(target=lambda: (symbols.equities(), symbols.nifty50()), daemon=True).start()
        if os.getenv("FRIDAY_OPEN"):
            AppHelper.callLater(0.4, self.open, True)
            if os.getenv("FRIDAY_FULL") == "1":
                AppHelper.callLater(1.5, self.enter_full)
            if os.getenv("FRIDAY_LIVE") == "1":
                AppHelper.callLater(3.0, self.toggle_live)
            if os.getenv("FRIDAY_ASK"):
                for k, q in enumerate(os.getenv("FRIDAY_ASK").split("||")):
                    AppHelper.callLater(1.0 + 7.0 * k, self.submit, q)
            if os.getenv("FRIDAY_SHOW") == "perms":
                AppHelper.callLater(0.8, self.menuPerms_, None)
            elif os.getenv("FRIDAY_SHOW") in ("looks", "conn", "voice"):
                AppHelper.callLater(0.8, self.button, os.getenv("FRIDAY_SHOW"))
        else:
            AppHelper.callLater(0.8, self._hello)

    @objc.python_method
    def _status_item(self):
        self.item = NSStatusBar.systemStatusBar().statusItemWithLength_(-1)
        self.item.button().setTitle_("F")
        self.item.button().setFont_(font(13, 0.7))
        m = NSMenu.alloc().init()
        for title, sel in (("Open ULTRON  (tap ⌥ Option to talk)", "menuOpen:"),
                           ("Live conversation on/off  (double-tap ⌥ Option)", "menuLive:"),
                           ("Full screen", "menuFull:"), ("Mute voice", "menuMute:"),
                           ("Language: Auto / Hindi / English", "menuLang:"), ("Your name…", "menuName:"),
                           ("Permissions…", "menuPerms:"), ("Quit ULTRON", "menuQuit:")):
            it = NSMenuItem.alloc().initWithTitle_action_keyEquivalent_(title, sel, "")
            it.setTarget_(self)
            m.addItem_(it)
        self.item.setMenu_(m)
        self._identity_ui()

    def spaceChanged_(self, n):
        """Switched desktop (e.g. away from the full screen): fold the notch so it isn't left open there."""
        try:
            if self.expanded:
                self.close(stop_voice=False)
        except Exception as e:  # noqa: BLE001
            print("space change:", repr(e), flush=True)

    def menuOpen_(self, s):
        self.open(True)

    def menuName_(self, s):
        self.ask_user_name()

    @objc.python_method
    def set_user_name(self, name):
        from . import persona
        persona.set_name(name)
        self.settings["user_name"] = persona.NAME if persona.is_set() else ""
        save_settings(self.settings)
        self._refresh() if hasattr(self, "_refresh") else None

    @objc.python_method
    def ask_user_name(self, first=False):
        """A small native dialog: 'What should ULTRON call you?'"""
        from AppKit import NSAlert
        from . import persona
        NSApp.activateIgnoringOtherApps_(True)
        al = NSAlert.alloc().init()
        al.setMessageText_(f"What should {_persona.ai()} call you?" if not first else f"Hi! I'm {_persona.ai()}. What's your name?")
        al.setInformativeText_("She'll use your name instead of \"boss\". You can change it any time from the F menu "
                               "or just say \"my name is …\".")
        al.addButtonWithTitle_("Save")
        al.addButtonWithTitle_("Cancel" if not first else "Skip")
        tf = NSTextField.alloc().initWithFrame_(NSMakeRect(0, 0, 240, 24))
        tf.setStringValue_(persona.NAME if persona.is_set() else "")
        tf.setPlaceholderString_("Your name")
        al.setAccessoryView_(tf)
        al.window().setInitialFirstResponder_(tf)
        al.window().setLevel_(LEVEL + 3)
        if al.runModal() == 1000:
            n = str(tf.stringValue()).strip()
            if n:
                self.set_user_name(n)
        elif first:
            self.settings["user_name"] = ""          # asked once; don't nag again
            save_settings(self.settings)

    def menuMute_(self, s):
        self.button("mute")

    def menuLang_(self, s):
        self.button("lang")

    def menuQuit_(self, s):
        NSApp.terminate_(None)

    @objc.python_method
    def _hello(self):
        """A short pulse at launch so the user sees ULTRON is alive."""
        self.orb.state = "speaking"
        AppHelper.callLater(1.2, self._settle)

    @objc.python_method
    def _settle(self):
        if self.orb.state == "speaking" and not self.speaker.speaking():
            self.orb.state = "idle"

    # ------------------------------------------------------------- geometry
    @objc.python_method
    def _screen(self):
        """The monitor ULTRON is on: the one the mouse was on when it last opened (owner, 10 Dec), else the one it
        was last dropped on (by name), else the main display."""
        scrs = list(NSScreen.screens() or [])
        cur = getattr(self, "_cur_screen", None)
        if cur is not None and cur in scrs:
            return cur
        name = self.settings.get("screen")
        for sc in scrs:
            try:
                if name and str(sc.localizedName()) == name:
                    return sc
            except Exception:  # noqa: BLE001
                pass
        return scrs[0] if scrs else NSScreen.mainScreen()

    @objc.python_method
    def mouse_screen(self):
        loc = NSEvent.mouseLocation()
        scrs = list(NSScreen.screens() or [])
        for sc in scrs:
            if NSPointInRect(loc, sc.frame()):
                return sc
        return min(scrs, key=lambda sc: abs(sc.frame().origin.x + sc.frame().size.width / 2 - loc.x)) if scrs else None

    @objc.python_method
    def follow_mouse(self) -> bool:
        """Move ULTRON to the monitor under the mouse and re-measure it (resolution, menu bar, notch).
        True when it moved."""
        sc = self.mouse_screen()
        if sc is None or sc == self._screen():
            return False
        self._cur_screen = sc
        self._geom()
        if getattr(self, "panel", None) is not None:
            self.panel.setFrame_display_(self._rect(self.open_t), False)
            self._layout()
        return True

    @objc.python_method
    def _geom(self):
        """Notch / menu-bar size of the notch's monitor (a built-in notch, or a plain menu bar on an external one)."""
        scr = self._screen()
        f = scr.frame()
        inset = scr.safeAreaInsets().top if hasattr(scr, "safeAreaInsets") else 0
        self.has_notch = inset > 0
        vf = scr.visibleFrame()
        menu_h = (f.origin.y + f.size.height) - (vf.origin.y + vf.size.height)
        self.bar_h = inset if self.has_notch else (menu_h if 18 <= menu_h <= 44 else 24)
        try:
            l, r = scr.auxiliaryTopLeftArea(), scr.auxiliaryTopRightArea()
            self.notch_w = f.size.width - l.size.width - r.size.width if self.has_notch else 0
        except Exception:  # noqa: BLE001
            self.notch_w = 0
        fx_, top_ = self.anchor()
        if top_ > 0.5 or abs(fx_ - 0.5) > 0.01:          # away from the camera: no notch gap to draw around
            self.notch_w = 0
        self.collapsed_w = max(self.notch_w, 120) + 2 * COLLAPSED_WING
        try:
            nm = str(scr.localizedName())
        except Exception:  # noqa: BLE001
            nm = "?"
        print(f"screen: {nm} {int(f.size.width)}x{int(f.size.height)} notch={self.has_notch} bar={self.bar_h:.0f}", flush=True)

    def screensChanged_(self, n):
        """A monitor was plugged in / out or a resolution changed: re-measure and put the notch back in place."""
        try:
            self._geom()
            if getattr(self, "panel", None) is not None and not getattr(self, "dragging", False):
                self.panel.setFrame_display_(self._rect(self.open_t), True)
                self._layout()
        except Exception as e:  # noqa: BLE001
            print("screens changed:", repr(e), flush=True)

    @objc.python_method
    def end_drag(self):
        """Dropped: it stays where it was let go (docks to the top edge when close to it, and back over the camera
        when close to the top middle); the monitor and the spot are remembered."""
        loc = NSEvent.mouseLocation()
        scrs = list(NSScreen.screens() or [])
        tgt = next((sc for sc in scrs if NSPointInRect(loc, sc.frame())), None)
        if tgt is None and scrs:
            tgt = min(scrs, key=lambda sc: abs(sc.frame().origin.x + sc.frame().size.width / 2 - loc.x))
        if tgt is not None:
            try:
                self.settings["screen"] = str(tgt.localizedName())
                self._cur_screen = tgt
                tf, pf = tgt.frame(), self.panel.frame()
                cx = pf.origin.x + pf.size.width / 2
                top = (tf.origin.y + tf.size.height) - (pf.origin.y + pf.size.height)
                if top < 40:                             # near the top edge: dock to it
                    top = 0.0
                fx = (cx - tf.origin.x) / max(1.0, tf.size.width)
                if top == 0.0 and abs(fx - 0.5) * tf.size.width < 60:
                    fx = 0.5                             # near the middle of the top: back over the camera notch
                self.settings["notch_anchor"] = {"fx": round(min(1, max(0, fx)), 4), "top": round(max(0.0, top), 1)}
                self.settings.pop("notch_pos", None)
                save_settings(self.settings)
            except Exception:  # noqa: BLE001
                pass
        self.dragging = False
        self._geom()
        sw = getattr(self, "stage_win", None)
        if sw is not None and not self.full_on():      # the desk is rebuilt on the new monitor next time
            sw.orderOut_(None)
            self.stage_win = None
        self.panel.setFrame_display_(self._rect(self.open_t), True)
        self._layout()
        self.hover_block = True

    @objc.python_method
    def anchor(self):
        """Where the closed pill sits (owner, 10 Dec: drag it anywhere): (fx, top) = its centre as a fraction of the
        screen width, and its top edge in points below the top of the screen (0 = docked to the top edge)."""
        a = self.settings.get("notch_anchor") or {}
        try:
            return min(1.0, max(0.0, float(a.get("fx", 0.5)))), max(0.0, float(a.get("top", 0)))
        except (TypeError, ValueError):
            return 0.5, 0.0

    @objc.python_method
    def docked(self) -> bool:
        return self.anchor()[1] <= 0.5

    @objc.python_method
    def _pill_xy(self, f):
        """(centre x, top y) of the closed pill in screen coordinates."""
        fx, top = self.anchor()
        return f.origin.x + fx * f.size.width, f.origin.y + f.size.height - top

    @objc.python_method
    def _rect(self, t):
        f = self._screen().frame()
        w = lerp(self.collapsed_w, OPEN_W, t)
        h = lerp(self.bar_h, self.open_h, t)
        cx, ytop = self._pill_xy(f)
        m = 6
        x = min(max(cx - w / 2, f.origin.x + m), f.origin.x + f.size.width - w - m)
        y = ytop - h                                     # opens downward from the pill...
        if y < f.origin.y + m:                           # ...or upward when there is no room below
            y = min(ytop - self.bar_h, f.origin.y + f.size.height - h)
            y = max(y, f.origin.y + m)
        return NSMakeRect(x, y, w, h)

    @objc.python_method
    def _layout(self):
        b = self.root.bounds()
        W, H = b.size.width, b.size.height
        top = self.bar_h + 44 + self.stage_h()
        bottom = 108 if self.chips else 72
        # NSView (non-flipped superview? root is flipped) -> frames are in flipped coords
        self.scroll.setFrame_(NSMakeRect(0, top, W, max(0, H - top - bottom)))
        self.input.setFrame_(NSMakeRect(36, H - 60 + 10, W - 36 - 66, 22))
        show_conn = self.picking and getattr(self, "pick_kind", "") == "conn" and self.open_t > 0.85
        if getattr(self, "conn_fields", None):
            g = conn_geom(W, top - self.stage_h() + self.stage_h())
            for k, f in self.conn_fields.items():
                if show_conn:
                    r = g[k]
                    f.setFrame_(NSMakeRect(r[0], r[1] + 7, r[2], 18))
                if f.isHidden() == show_conn:
                    f.setHidden_(not show_conn)
        cw = W - 2
        h = max(self.content.layout_height(cw), self.scroll.frame().size.height)
        self.content.setFrame_(NSMakeRect(0, 0, cw, h))

    @objc.python_method
    def _want_height(self):
        base = self.bar_h + 44 + self.stage_h() + (108 if self.chips else 72)
        if self.picking:
            _G = self.look_groups()
            rows = (min(18, len(dict(_G)[self.current_look_tab()])) + 5) // 6
            return int(base + {"perms": 250, "conn": 370, "voice": 400}.get(getattr(self, "pick_kind", "looks"), 36 + getattr(self, "look_tab_extra", 28) + rows * 104))
        if not self.content.items:
            return int(base)
        ch = self.content.layout_height(OPEN_W - 2)
        lim = self._screen().frame().size.height - 70
        return int(min(MAX_H, lim, base + ch))

    # ------------------------------------------------------------- open / close
    @objc.python_method
    def open(self, focus=False):
        self.hover_opened = False
        if focus:
            self.interacted = True
        if not self.expanded:
            if self.open_t < 0.05:
                self.follow_mouse()                      # open on the monitor the mouse is on
            self.expanded = True
            self.open_target = 1.0
            self.open_h = self._want_height()
            self.content.setNeedsDisplay_(True)
            if not self.chips:
                self.chips = self.brain.default_chips(self.brain.force_lang == "hi" or True)
        self.last_activity = time.time()
        if focus:
            self.focus_input()

    @objc.python_method
    def _outside_click(self):
        try:
            if not self.expanded:
                return
            sw = getattr(self, "stage_win", None)
            if sw is not None and sw.isVisible() and getattr(self, "stage_fade", 0) > 0 and sw.isOnActiveSpace():
                return                                   # full screen is up here: the notch isn't what's showing
            print("outside click: folding the panel", flush=True)
            self.close(stop_voice=False)                 # fold up; an answer being spoken keeps playing
        except Exception as e:  # noqa: BLE001
            print("outside click:", repr(e), flush=True)

    @objc.python_method
    def close(self, stop_voice=True):
        self.picking = False
        self.menu_open = False
        if self.listener.busy:
            self.listener.cancel()
        self.expanded = False
        self.open_target = 0.0
        self.big_target = 0.0
        self.hover_opened = False
        # don't let hover re-open it while the mouse is still on the notch; leave and come back to open again
        self.hover_block = bool(self.inside)
        if stop_voice and not (getattr(self, "walk", None) is not None and self.walk.view.reading is not None):
            try:
                self.speaker.stop()
            except Exception:
                pass
        self.panel.makeFirstResponder_(None)
        self.panel.resignKeyWindow()

    @objc.python_method
    def focus_input(self):
        self.panel.makeKeyAndOrderFront_(None)
        self.panel.makeFirstResponder_(self.input)

    @objc.python_method
    def hover(self, inside):
        if inside and not self.inside:
            self.hover_at = time.time()
        if not inside and self.inside:
            self.left_at = time.time()
            self.hover_block = False
        self.inside = inside
        if inside:
            self.last_activity = time.time()

    # ------------------------------------------------------------- animation clock
    def frame_(self, t):
        if LT.LITE and self._asleep():
            return
        moved = False
        # click outside ULTRON while the panel is open -> fold back into the notch (polled: needs no permission)
        btn = NSEvent.pressedMouseButtons()
        if btn and not getattr(self, "_btn_prev", 0) and self.expanded:
            try:
                loc = NSEvent.mouseLocation()
                ours = any(w.isVisible() and not w.ignoresMouseEvents() and w.alphaValue() > 0.05
                           and NSPointInRect(loc, w.frame()) for w in NSApp.windows())
                if not ours:
                    self._outside_click()
            except Exception as e:  # noqa: BLE001
                print("outside click:", repr(e), flush=True)
        self._btn_prev = btn
        sw = getattr(self, "stage_win", None)
        if sw is not None and sw.isVisible():
            want = getattr(self, "stage_fade", 0.0)
            al = sw.alphaValue()
            if al != want:
                al += (want - al) * 0.18
                if abs(al - want) < 0.01:
                    al = want                    # snap: stopping at 0.99 left the desktop faintly showing through
                sw.setAlphaValue_(al)
                if want == 0.0 and al < 0.03:
                    sw.orderOut_(None)
            # 40 fps while an answer animates in (uneven frame skipping made the bars judder); evenly 20 fps when idle
            self._stage_tick = getattr(self, "_stage_tick", 0) + 1
            sv = self.stage_view
            if LT.LITE:
                self._stage_lite(sv)
            else:
                busy = (getattr(sv, "anim_age", 9) < 4.0 or getattr(sv, "board", False)) and not getattr(sv, "picker", False)
                if busy or self._stage_tick % 2 == 0 or al < 1.0:
                    self.stage_view.setNeedsDisplay_(True)
        # open/close spring
        if abs(self.open_t - self.open_target) > 0.001:
            d = self.open_target - self.open_t
            self.open_t += d * (0.22 if d > 0 else 0.28)
            if abs(self.open_target - self.open_t) < 0.004:
                self.open_t = self.open_target
            moved = True
        want_h = self._want_height() if self.expanded else self.open_h
        if self.expanded and abs(want_h - self.open_h) > 0.5:
            self.open_h += (want_h - self.open_h) * 0.25
            if abs(want_h - self.open_h) < 1:
                self.open_h = want_h
            moved = True
        if abs(self.big_orb_t - self.big_target) > 0.001:
            self.big_orb_t += (self.big_target - self.big_orb_t) * 0.18
            if abs(self.big_orb_t - self.big_target) < 0.004:
                self.big_orb_t = self.big_target
            moved = True
        if moved and not getattr(self, "dragging", False):
            self.panel.setFrame_display_(self._rect(self.open_t), False)
            self._layout()
        # owner, 10 Dec: no notch on screen while closed; tap Option and it grows out of the top centre
        if self.settings.get("hide_closed", True):
            want_a = min(1.0, self.open_t * 5) if (self.expanded or self.open_t > 0.01) else 0.0
            if abs(self.panel.alphaValue() - want_a) > 0.01:
                self.panel.setAlphaValue_(want_a)
            hide = want_a < 0.05
            if self.panel.ignoresMouseEvents() != hide:
                self.panel.setIgnoresMouseEvents_(hide)
        elif self.panel.alphaValue() < 1.0 or self.panel.ignoresMouseEvents():
            self.panel.setAlphaValue_(1.0)
            self.panel.setIgnoresMouseEvents_(False)
        show = self.open_t > 0.85
        if self.input.isHidden() == show:
            self.input.setHidden_(not show)
        want_scroll = show and not self.picking
        if self.scroll.isHidden() == want_scroll:
            self.scroll.setHidden_(not want_scroll)
        self.orb.hover += ((1.0 if self.orb_hover else 0.0) - self.orb.hover) * 0.2
        if getattr(self, "walk", None) is not None:
            self.walk.tick()
        # hover-to-open: rest the mouse on the pill for a moment
        if (not self.expanded and self.inside and self.settings.get("hover_open", True)
                and not self.settings.get("hide_closed", True)
                and not getattr(self, "hover_block", False) and not getattr(self, "dragging", False)
                and not NSEvent.pressedMouseButtons()
                and time.time() - self.hover_at > 0.22):
            self.open()
            self.hover_opened = True
            self.interacted = False
        # opened by hover and never used: close soon after the mouse leaves
        if (self.expanded and getattr(self, "hover_opened", False) and not getattr(self, "interacted", True)
                and not self.inside and time.time() - getattr(self, "left_at", 0) > 1.0
                and not self.listener.busy and not self.busy and not self.speaker.speaking()
                and not str(self.input.stringValue())):
            self.close()
        if show:
            self.scroll.setAlphaValue_(min(1.0, (self.open_t - 0.85) / 0.15))
        amp = 0.0
        if self.speaker.speaking():
            amp = self.speaker.amp()
            if self.orb.state not in ("listening", "thinking"):
                self.orb.state = "speaking"
            self.last_activity = time.time()
        elif self.orb.state == "speaking" and not getattr(self, "_pulse", False):
            self.orb.state = "idle"
        self.orb.step(max(0.0, amp))
        # floating body while a chart walkthrough is on screen (fades in/out)
        w = getattr(self, "walk", None)
        want = 0.0                                   # owner, 9 Dec: no floating orb under the notch during analysis
        if want or getattr(self, "float_win", None) is not None:
            if getattr(self, "float_win", None) is None:
                self.float_win, self.float_view = make_float_orb(self)
            fa = self.float_win.alphaValue()
            if abs(fa - want) > 0.01:
                fa += (want - fa) * 0.15
                self.float_win.setAlphaValue_(fa)
                if fa > 0.02 and not self.float_win.isVisible():
                    self.float_win.orderFrontRegardless()
                elif fa <= 0.02 and want == 0 and self.float_win.isVisible():
                    self.float_win.orderOut_(None)
            if self.float_win.isVisible():
                self.float_view.setNeedsDisplay_(True)
        # redraw cadence: full rate when open or active, slow when idle
        if LT.LITE:
            return self._panel_lite(moved)
        active = self.expanded or self.orb.state != "idle" or moved
        self._skip = (getattr(self, "_skip", 0) + 1) % (1 if active else 2)
        if self._skip == 0 and (moved or self.panel.alphaValue() > 0.02):     # hidden while closed: nothing to draw
            self.root.setNeedsDisplay_(True)

    # ---- ULTRON Lite: draw only what changed, only when it changed
    @objc.python_method
    def _asleep(self) -> bool:
        """Closed and silent: five of six clock ticks do nothing at all."""
        sp = self.speaker
        if (self.expanded or self.open_t != self.open_target or self.orb.state != "idle" or self.busy
                or self.stage_win is not None and self.stage_win.isVisible() or self.walk is not None
                or sp.player is not None or sp.queue or sp.pending):
            return False
        self._nap = getattr(self, "_nap", 0) + 1
        return self._nap % 6 != 0

    @objc.python_method
    def _panel_lite(self, moved):
        if self.panel.alphaValue() < 0.02 and not moved:
            return                                       # closed: nothing on screen, nothing to draw
        now = time.time()
        r = self.root
        sig = (self.orb.state, self.state_note, self.partial, self.picking, getattr(self, "pick_kind", ""),
               getattr(self, "menu_open", False), tuple(self.chips or ()), getattr(self, "op_status", ""), self.live_on(),
               r.hover_chip, r.hover_btn, r.hover_look, self.orb.style, self.brain.force_lang, self.speaker.muted,
               self.angel.state, self.perms_ok() if self.picking else None)
        busy = self.orb.state in ("listening", "thinking", "speaking")
        every = 1 / LT.ACTIVE_FPS if busy else 0.1 if now < getattr(self, "hot_until", 0) else 1.0
        if moved or sig != getattr(self, "_lite_sig", None) or now - getattr(self, "_lite_at", 0) >= every - 0.01:
            self._lite_sig, self._lite_at = sig, now
            r.setNeedsDisplay_(True)

    @objc.python_method
    def _stage_lite(self, sv):
        now = time.time()
        sig = (self.orb.state, self.state_note, len(self.content.items), self.busy, self.live_on(), self.speaker.muted)
        if sv.show is not None:
            from . import lite_scene
            if lite_scene.follow(self, sv):
                sv.setNeedsDisplay_(True)
        hot = now < getattr(sv, "hot_until", 0) or getattr(sv, "picker", False)
        if sig != getattr(sv, "_lsig", None) or now - getattr(sv, "_lat", 0) >= (0.12 if hot else 3.0):
            sv._lsig, sv._lat = sig, now
            sv.setNeedsDisplay_(True)
        ov = getattr(sv, "orb_view", None)
        busy = self.orb.state in ("listening", "thinking", "speaking")
        if ov is not None and not ov.isHidden() and (busy or self.orb.state != getattr(ov, "_st", "")) \
                and now - getattr(ov, "_at", 0) >= 1 / LT.ACTIVE_FPS - 0.01:
            ov._at, ov._st = now, self.orb.state
            ov.setNeedsDisplay_(True)

    def tick_(self, t):
        tap = self.settings.get("tap_key", "left_option")
        if tap and tap != "off" and not getattr(self, "_tap_ok", False):
            from . import modtap
            if modtap.trusted():
                self._tap_ok = True
                modtap.install(tap, lambda: AppHelper.callAfter(self.hotkey), lambda: AppHelper.callAfter(self.toggle_live))
                print(time.strftime("%H:%M:%S"), "tap-to-talk ready", flush=True)
        # live mode switches itself off after 10 quiet minutes (mic never left on by mistake)
        if self.live_on() and not self.busy and not self.speaker.speaking() \
                and time.time() - max(self.live.last_heard, getattr(self, "live_started", 0)) > 600:
            self.live_off("Live mode off (10 quiet minutes).")
        # auto-close when idle, mouse away, nothing typed
        if (self.expanded and not self.inside and not self.listener.busy and not self.busy
                and not self.speaker.speaking() and not str(self.input.stringValue())
                and time.time() - self.last_activity > float(self.settings.get("auto_close_s", 25))):
            self.close()
        # alerts while the market is open (every 30 s)
        if session.state() == "open" and time.time() - getattr(self, "_alerts_at", 0) > 30:
            self._alerts_at = time.time()
            threading.Thread(target=self._check_alerts, daemon=True).start()
        if not self.expanded and time.time() - self.ticker_at > 4:
            self.ticker_at = time.time()
            if self.ticker:
                self.ticker_i = (self.ticker_i + 1) % len(self.ticker)

    @objc.python_method
    def _check_alerts(self):
        for r in self.brain.check_alerts():
            AppHelper.callAfter(self._show_reply, "", r, True)
            from .settings import notify
            notify(f"{_persona.ai()} alert", _persona.identity(r.text))

    # ------------------------------------------------------------- ticker
    @objc.python_method
    def _ticker_loop(self):
        base = [("NIFTY", "^NSEI", ""), ("BANKNIFTY", "^NSEBANK", ""), ("SENSEX", "^BSESN", ""),
                ("GOLD", "GC=F", "$"), ("USDINR", "USDINR=X", "")]
        while True:
            wl = [(w["n"].split()[0].upper()[:10], w["y"], w.get("u", "")) for w in self.brain.state.get("watchlist", [])]
            items = base + wl[:6]
            qs = data.quotes([y for _, y, _ in items])
            tk = [(n, px(qs[y].price, u), qs[y].change_pct) for n, y, u in items if y in qs]
            if tk:
                self.ticker = tk
            time.sleep(60 if session.state() == "open" else 600)

    @objc.python_method
    def ticker_text(self):
        if not self.ticker:
            return None
        return self.ticker[self.ticker_i % len(self.ticker)]

    @objc.python_method
    def look_groups(self):
        """The picker's tabs, with the owner's favourites first when there are any."""
        GROUPS, LOOKS = look_lists()
        ok = dict(LOOKS)
        favs = [k for k in self.settings.get("fav_looks", []) if k in ok]
        return ([("Favourites", favs)] if favs else []) + list(GROUPS)

    @objc.python_method
    def current_look_tab(self):
        GROUPS = self.look_groups()
        tab = getattr(self, "look_tab", None)
        if tab not in dict(GROUPS):
            tab = next((g for g, ks in GROUPS if self.orb.style in ks), GROUPS[0][0])
            self.look_tab = tab
        return tab

    @objc.python_method
    def set_look(self, key):
        self.orb.style = key
        self.settings["lite_look" if LT.LITE else "look"] = key
        save_settings(self.settings)
        self.state_note = dict(look_lists()[1]).get(key, key)
        AppHelper.callLater(1.2, self._clear_note)

    @objc.python_method
    def stage_h(self):
        return lerp(150, 200, self.big_orb_t)

    @objc.python_method
    def caption(self):
        from . import persona
        return persona.name_it(self._caption_raw())

    @objc.python_method
    def _caption_raw(self):
        s = self.orb.state
        if s == "speaking" and not self.full_on():
            cw = self.speaker.current_word() if hasattr(self.speaker, "current_word") else None
            if cw:
                return cw[3]                     # notch: the word she is saying right now
        if self.live_on():
            if s == "speaking":
                return "Live · just start talking to interrupt"
            if s == "thinking":
                return self.state_note or "Thinking…"
            if s == "listening":
                return "Live · listening…"
            return "Live · just talk, boss  ·  double-tap ⌥ to end"
        if s == "listening":
            return "Listening… speak naturally, Hindi or English" if not self.partial else self.partial
        if s == "thinking":
            return self.state_note or "Thinking…"
        if s == "speaking":
            return "Tap me to stop"
        if self.state_note:
            return self.state_note
        return "Tap ⌥ Option or tap me to talk"

    # ------------------------------------------------------------- status
    @objc.python_method
    def status_text(self):
        s = self.orb.state
        if s == "listening":
            return "Listening…" if self.listener.model_ready else "Listening… (warming up voice)"
        if s == "thinking":
            return self.state_note or "Thinking…"
        if s == "speaking":
            return "Speaking"
        return self.state_note or "Ready"

    @objc.python_method
    def speaker_muted(self):
        return self.speaker.muted

    @objc.python_method
    def lang_mode(self):
        return self.brain.force_lang or "auto"

    # ------------------------------------------------------------- buttons
    @objc.python_method
    def button(self, act):
        self.last_activity = time.time()
        if act == "menu":
            if self.picking:                       # the x closes an open panel and the menu together
                self.picking = False
                self.scroll.setHidden_(False)
                self.menu_open = False
            else:
                self.menu_open = not getattr(self, "menu_open", False)
            self._refresh()
            return
        if act == "close":
            self.close()
        elif act == "full":
            self.enter_full()
        elif act == "live":
            self.toggle_live()
        elif act == "mute":
            self.speaker.muted = not self.speaker.muted
            if self.speaker.muted:
                self.speaker.stop()
            self.settings["muted"] = self.speaker.muted
            save_settings(self.settings)
        elif act == "lang":
            order = [None, "hi", "en"]
            cur = order.index(self.brain.force_lang) if self.brain.force_lang in order else 0
            self.brain.force_lang = order[(cur + 1) % 3]
            self.settings["lang"] = self.brain.force_lang
            save_settings(self.settings)
            self.state_note = {"hi": "Hindi", "en": "English"}.get(self.brain.force_lang, "Auto language")
            AppHelper.callLater(1.5, self._clear_note)
            self._warm_acks()
        elif act == "angel_connect":
            vals = {k: str(self.conn_fields[k].stringValue()) for k, _, _ in CONN_FIELDS}
            if not any(vals.values()) and not self.angel.has_creds():
                self.state_note = "Fill in your Angel One details first"
                return
            if any(vals.values()):
                self.angel.save(vals)
            for k, _, _ in CONN_FIELDS:
                self.conn_fields[k].setStringValue_("")
                m = self.angel.masked().get(k)
                ph = dict((a_, b_) for a_, b_, _ in CONN_FIELDS)[k]
                self.conn_fields[k].setPlaceholderAttributedString_(attr(f"{ph}" + (f"  ({m})" if m else ""), 13, FAINT))
            self.connect_angel()
        elif act == "angel_disconnect":
            self.angel.disconnect()
            data.LIVE = data.LIVE_MANY = None
        elif act == "angel_forget":
            self.angel.forget()
            data.LIVE = data.LIVE_MANY = None
            for k, _, _ in CONN_FIELDS:
                ph = dict((a_, b_) for a_, b_, _ in CONN_FIELDS)[k]
                self.conn_fields[k].setPlaceholderAttributedString_(attr(ph, 13, FAINT))
        elif act == "ai_save":
            self.save_ai_key(str(self.conn_fields["ai_key"].stringValue()).strip())
            self.conn_fields["ai_key"].setStringValue_("")
        elif act == "ai_forget":
            self.save_ai_key("")
        elif act in ("ai_eng_off", "ai_eng_cc", "ai_eng_api"):
            self.settings["ai_engine"] = {"ai_eng_off": "off", "ai_eng_cc": "claude_code", "ai_eng_api": "api"}[act]
            save_settings(self.settings)
            llm = getattr(self.brain, "llm", None)
            if llm:
                llm.settings = self.settings
            self.state_note = "AI engine: " + (llm.label() if llm else self.settings["ai_engine"])
            AppHelper.callLater(1.8, self._clear_note)
        elif act in ("looks", "perms", "conn", "voice"):
            if self.picking and getattr(self, "pick_kind", "looks") == act:
                self.picking = False
            else:
                self.picking = True
                self.pick_kind = act
                if act == "voice":
                    self.warm_demos()
            self.scroll.setHidden_(self.picking)
        elif act.startswith("perm:"):
            self.request_perm(act[5:])
        elif act.startswith("vtab:"):
            self.voice_tab = act[5:]
        elif act.startswith("voice:"):
            self.apply_voice(act[6:], preview=True)
        elif act == "restart":
            self.restart()
        elif act == "mic":
            if self.speaker.speaking():
                self.speaker.stop()
                self.orb.state = "idle"
                return
            self.listen()

    @objc.python_method
    def connect_angel(self):
        def work():
            ok = self.angel.connect()
            if ok:
                data.LIVE = self.angel.quote
                data.LIVE_MANY = self.angel.quote_many
                try:
                    data._cache.clear()
                except Exception:
                    pass
            AppHelper.callAfter(self.root.setNeedsDisplay_, True)
        threading.Thread(target=work, daemon=True).start()

    @objc.python_method
    def save_ai_key(self, key: str):
        """Writes (or removes) the AI key in ~/Library/Application Support/Friday/.env (mode 600)."""
        p = DATA_DIR / ".env"
        try:
            lines = [l for l in p.read_text(encoding="utf-8").splitlines()
                     if not l.startswith(("ANTHROPIC_API_KEY=", "OPENAI_API_KEY="))]
        except OSError:
            lines = []
        if key:
            lines.append(("ANTHROPIC_API_KEY=" if key.startswith("sk-ant-") else "OPENAI_API_KEY=") + key)
            self.settings["ai_engine"] = "api"
            save_settings(self.settings)
        fd = os.open(p, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + ("\n" if lines else ""))
        os.chmod(p, 0o600)
        llm = getattr(self.brain, "llm", None)
        if llm:
            llm.reload()
        self.state_note = "AI key saved" if key else "AI key removed"
        AppHelper.callLater(1.5, self._clear_note)

    @objc.python_method
    def perm_status(self) -> dict:
        now = time.time()
        if now - getattr(self, "_perm_t", 0) > 1.0:
            self._perm_t = now
            st = {}
            try:
                from .voice import mic_status
                st["mic"] = mic_status() == "granted"
            except Exception:
                st["mic"] = False
            st["screen"], stale = _screen_access()
            try:
                from . import modtap
                st["ax"] = bool(modtap.trusted(False))
            except Exception:
                st["ax"] = False
            prev = getattr(self, "_perm", None)
            if prev is not None and prev != st:            # owner: notice a permission the moment it is given
                print(time.strftime("%H:%M:%S"), "permissions now:",
                      ", ".join(f"{k} {'on' if v else 'off'}" for k, v in st.items()), flush=True)
                gained = [k for k in st if st[k] and not prev.get(k)]
                if gained:
                    names = {"mic": "Microphone", "screen": "Screen Recording", "ax": "Accessibility"}
                    en = self.settings.get("lang") == "en"
                    self.state_note = " + ".join(names[k] for k in gained) + (" permission granted ✓" if en else " permission mil gayi ✓")
                if "screen" in gained and stale:           # macOS only lets a running app capture after a relaunch
                    self.state_note = ("Screen Recording granted ✓ · restarting ULTRON" if self.settings.get("lang") == "en"
                                       else "Screen Recording mil gayi ✓ · ULTRON restart ho raha hai")
                    AppHelper.callLater(2.0, self._restart_for_screen)
            self._perm = st
        return self._perm

    @objc.python_method
    def _ask_screen_once(self):
        """A rebuilt app is a new app to macOS: ask for Screen Recording once per build so ULTRON shows up in the list."""
        try:
            if self.perm_status().get("screen"):
                return
            exe = os.path.realpath(sys.executable if not getattr(sys, "frozen", False) else sys.argv[0])
            from Foundation import NSBundle
            stamp = str(int(os.path.getmtime(str(NSBundle.mainBundle().executablePath() or exe))))
            if self.settings.get("screen_asked") == stamp:
                return
            self.settings["screen_asked"] = stamp
            save_settings(self.settings)
            import Quartz
            Quartz.CGRequestScreenCaptureAccess()
        except Exception as e:  # noqa: BLE001
            print("screen ask failed:", e, flush=True)

    @objc.python_method
    def _restart_for_screen(self):
        if self.busy or self.speaker.speaking() or self.live_on():
            AppHelper.callLater(3.0, self._restart_for_screen)    # never cut her off mid-answer
            return
        print(time.strftime("%H:%M:%S"), "restarting so Screen Recording takes effect", flush=True)
        self.restart()

    @objc.python_method
    def perms_ok(self) -> bool:
        return all(self.perm_status().values())

    @objc.python_method
    def apply_voice(self, vid, save=True, preview=False):
        """Choose a voice from the library. A male voice makes the assistant ULTRON, a female one FRIDAY, everywhere."""
        from . import persona, voices as VO
        v = VO.get(vid)
        was_male = persona.MALE
        persona.set_gender(v["gender"] == "m")
        self.speaker.preset = v
        if save:
            self.settings["voice_id"] = v["id"]
            save_settings(self.settings)
        if was_male != persona.MALE or not save:
            self._identity_ui()
        if preview:
            self.voice_demo(v)
            AppHelper.callLater(6.0, self._warm_acks)

    # ---- speed (owner, 16 Dec): a reply starts within a second of your last word
    @objc.python_method
    def _ack_hi(self):
        return self.settings.get("lang") != "en"

    @objc.python_method
    def _warm_acks(self):
        if self.settings.get("quick_ack", True) and not self.speaker.muted:
            self.speaker.warm_acks(self._ack_hi())

    @objc.python_method
    def _ack(self, kind="go"):
        """"Ji, dekhta hoon." at once, while the question is understood and the data is fetched."""
        if self.settings.get("quick_ack", True) and not self.listener.busy_again():
            self.speaker.ack(self._ack_hi(), kind)

    @objc.python_method
    def _prefetch(self):
        """The prices most questions need, fetched while you are still talking."""
        if time.time() - getattr(self, "_prefetch_at", 0) < 20:
            return
        self._prefetch_at = time.time()
        if self.brain.llm is not None:
            threading.Thread(target=self.brain.llm.warm, daemon=True).start()
        from . import evidence
        evidence.POOL.submit(evidence.gather)                # the facts an explanation needs, ready by the time you finish
        threading.Thread(target=lambda: data.quotes(["^NSEI", "^NSEBANK", "^BSESN", "^INDIAVIX", "GC=F", "USDINR=X"]),
                         daemon=True).start()

    @objc.python_method
    def _demo_path(self, v, hi):
        d = DATA_DIR / "voice_demos"
        d.mkdir(parents=True, exist_ok=True)
        base = d / f"v1_{v['id']}_{'hi' if hi else 'en'}"
        for ext in (".wav", ".mp3"):
            if (base.with_suffix(ext)).exists():
                return str(base.with_suffix(ext)), str(base)
        return None, str(base)

    @objc.python_method
    def voice_demo(self, v):
        """Click on a voice card: its demo line plays at once (cached on disk), or is made now and then played."""
        from . import voices as VO
        hi = self.settings.get("lang") != "en"
        text = VO.demo_text(v, hi)
        self._demo_want = v["id"]
        have, base = self._demo_path(v, hi)
        if have and self.speaker.play_file(have, text):
            self.state_note = f"▶  {v['name']}"
            AppHelper.callLater(3.5, self._clear_note)
            return
        self.state_note = f"{v['name']}: demo taiyaar ho raha hai…" if hi else f"{v['name']}: preparing the demo…"

        def work():
            ok = self._demo_make(v, hi, text, base)
            def done():
                if getattr(self, "_demo_want", None) != v["id"]:
                    return                                  # another voice was clicked meanwhile
                pth, _ = self._demo_path(v, hi)
                if ok and pth and self.speaker.play_file(pth, text):
                    self.state_note = f"▶  {v['name']}"
                else:
                    self.state_note = "Demo nahi ban paya (internet?)" if hi else "Couldn't make the demo (internet?)"
                AppHelper.callLater(3.5, self._clear_note)
            AppHelper.callAfter(done)
        threading.Thread(target=work, daemon=True).start()

    @objc.python_method
    def _demo_make(self, v, hi, text, base):
        busy = getattr(self, "_demo_busy_set", None)
        if busy is None:
            busy = self._demo_busy_set = set()
        key = (v["id"], hi)
        t0 = time.time()
        while key in busy and time.time() - t0 < 40:       # the background warm-up is making this one: wait for it
            time.sleep(0.2)
        if self._demo_path(v, hi)[0]:
            return True
        busy.add(key)
        try:
            return self.speaker.render_demo(v, text, base + ".wav")
        finally:
            busy.discard(key)

    @objc.python_method
    def warm_demos(self):
        """When the voice panel opens: make every demo in the background once, so each click plays instantly."""
        if getattr(self, "_demos_warming", False):
            return
        self._demos_warming = True
        from . import voices as VO
        hi = self.settings.get("lang") != "en"
        cur = VO.current(self.settings)["gender"]
        order = (VO.MALE + VO.FEMALE) if cur == "m" else (VO.FEMALE + VO.MALE)

        def work():
            try:
                for v in order:
                    if not self._demo_path(v, hi)[0]:
                        self._demo_make(v, hi, VO.demo_text(v, hi), self._demo_path(v, hi)[1])
            finally:
                self._demos_warming = False
        threading.Thread(target=work, daemon=True).start()

    @objc.python_method
    def _identity_ui(self):
        """Re-label what is not drawn every frame: the menu bar item, its menu, the input placeholder."""
        from . import persona
        nm = persona.ai()
        item = getattr(self, "item", None)
        if item is not None:
            item.button().setTitle_(nm[0])
            m = item.menu()
            if m is not None and m.numberOfItems() >= 8:
                m.itemAtIndex_(0).setTitle_(f"Open {nm}  (tap ⌥ Option to talk)")
                m.itemAtIndex_(m.numberOfItems() - 1).setTitle_(f"Quit {nm}")
        inp = getattr(self, "input", None)
        if inp is not None:
            inp.setPlaceholderAttributedString_(attr(f"Ask {nm} anything about the market…   tap ⌥ Option to talk",
                                                     14, FAINT))
        try:
            self.root.setNeedsDisplay_(True)
        except Exception:
            pass

    @objc.python_method
    def request_perm(self, key):
        """Asks macOS (the system prompt also adds ULTRON to the list), then opens the right Settings page."""
        try:
            if key == "mic":
                from .voice import mic_status, request_mic
                if mic_status() == "undetermined":
                    request_mic()
                    return
            elif key == "screen":
                import Quartz
                Quartz.CGRequestScreenCaptureAccess()
            elif key == "ax":
                from . import modtap
                modtap.trusted(True)
        except Exception as e:  # noqa: BLE001
            print("permission request failed:", e, flush=True)
        NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(PERM_URL[key]))
        self._perm_t = 0

    @objc.python_method
    def restart(self):
        import subprocess
        from Foundation import NSBundle
        b = str(NSBundle.mainBundle().bundlePath())
        if b.endswith(".app"):
            subprocess.Popen(["/bin/sh", "-c", f"sleep 1.2; /usr/bin/open -n '{b}'"], start_new_session=True)
        else:
            subprocess.Popen(["/bin/sh", "-c", f"sleep 1.2; cd '{os.getcwd()}' && exec /bin/zsh ./start.sh"],
                             start_new_session=True)
        NSApp.terminate_(None)

    def menuLive_(self, s):
        self.toggle_live()

    def menuFull_(self, s):
        self.enter_full()

    def stageEntered_(self, s):
        txt = str(self.stage_tf.stringValue()).strip()
        if txt:
            self.stage_tf.setStringValue_("")
            self.submit(txt)

    def menuPerms_(self, s):
        self.open(True)
        if not (self.picking and getattr(self, "pick_kind", "") == "perms"):
            self.button("perms")

    @objc.python_method
    def _clear_note(self):
        self.state_note = ""

    # ------------------------------------------------------------- voice
    @objc.python_method
    def hotkey(self):
        if self.live_on():               # live: a single tap just cuts her off
            self.speaker.stop()
            self.orb.state = "idle"
            return
        if self.listener.busy:
            self.listener.stop()
            return
        self.open(focus=False)
        self.listen()

    # ------------------------------------------------------------- full-screen stage
    @objc.python_method
    def full_on(self) -> bool:
        return bool(getattr(self, "stage_win", None) is not None and self.stage_win.isVisible()
                    and getattr(self, "stage_fade", 0.0) > 0.5)

    @objc.python_method
    def _esc_monitors(self):
        """Esc always leaves full screen (owner, 10 Dec). The text box ate Esc before the window saw it, and with
        another app in front the window never got it: a local monitor catches it first, a global one catches it
        when ULTRON isn't the active app (needs Accessibility, which tap-to-talk already has)."""
        if getattr(self, "_esc_full_mons", None):
            return

        def fire():
            if self.full_on() and getattr(self, "stage_win", None) is not None:
                self.stage_win.handle_esc()
                return True
            return False

        def local(e):
            if e.keyCode() == 53 and not (e.modifierFlags() & (1 << 20)) and fire():
                return None                                  # handled: the text box never sees it
            return e

        def glob(e):
            if e.keyCode() == 53:
                AppHelper.callAfter(fire)
        self._esc_full_mons = [NSEvent.addLocalMonitorForEventsMatchingMask_handler_(1 << 10, local),
                               NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(1 << 10, glob)]

    @objc.python_method
    def enter_full(self):
        if self.full_on():
            return
        from .fullscreen import make_stage
        self.follow_mouse()
        sw = getattr(self, "stage_win", None)
        if sw is not None:                               # built for another monitor / resolution: build it again
            f = self._screen().frame()
            sf = sw.frame()
            if (sf.origin.x, sf.origin.y, sf.size.width, sf.size.height) != (f.origin.x, f.origin.y, f.size.width, f.size.height):
                sw.orderOut_(None)
                self.stage_win = None
        if getattr(self, "stage_win", None) is None:
            (self.stage_win, self.stage_view, self.stage_scroll,
             self.stage_content, self.stage_tf) = make_stage(self)
        for it in self.content.items:
            it.setdefault("_t0", 0.0)
        self.close()
        self.hover_block = True
        self.stage_win.setAlphaValue_(0.0)
        NSApp.activateIgnoringOtherApps_(True)
        self.stage_win.makeKeyAndOrderFront_(None)
        self.stage_win.makeFirstResponder_(self.stage_tf)
        self._esc_monitors()
        self.stage_fade = 1.0
        self._stage_sync()
        self._ensure_board()
        self.stage_view.board, self.stage_view.board_t0 = True, time.time()
        self.stage_view.left_tab = self.settings.get("desk_left_tab", "cues")
        self.stage_view._views_state = None
        self.board.refresh(force=True)
        if (os.getenv("FRIDAY_SHOW") or "").startswith("themes"):
            self.stage_view.picker_tab = (os.getenv("FRIDAY_SHOW") + ":bg").split(":")[1]
            AppHelper.callLater(1.2, self.stage_view.set_picker, True)
        self.full_started_live = not self.live_on()
        if self.full_started_live:
            AppHelper.callLater(0.6, self.toggle_live)

    @objc.python_method
    def _operate(self, r):
        """Operator mode: fold into the notch (screen clear for her), run the task, report back when done."""
        from . import operate as OPR
        hi = r.hindi

        def status(txt):
            AppHelper.callAfter(self._op_set, txt)

        def done(txt, ok):
            from .brain import Reply
            AppHelper.callAfter(self._op_set, "")
            AppHelper.callAfter(self._show_reply, "", Reply(txt, hi, kind="op_done", mood="neutral" if ok else "down"),
                                False)
        if self.full_on():
            self.exit_full()
        AppHelper.callLater(0.6, self.close, False)      # after the ack starts speaking
        self.hover_block = True
        self.op_status = "Operator…"
        if getattr(self, "_esc_mon", None) is None:       # Esc anywhere stops her (key events need Accessibility)
            self._esc_mon = NSEvent.addGlobalMonitorForEventsMatchingMask_handler_(
                1 << 10, lambda e: OPR.OP.stop() if e.keyCode() == 53 and OPR.OP.running else None)
        if r.kind == "op_confirm":
            OPR.OP.resume(bool(r.extra.get("yes")), status, done, hi)
        else:
            OPR.OP.start(r.extra.get("task", ""), status, done, hi)

    @objc.python_method
    def _ensure_board(self):
        if getattr(self, "board", None) is None:
            from .board import Board
            self.board = Board()
            st = self.settings
            if st.get("desk_charts"):
                self.board.charts = [tuple(c) for c in st["desk_charts"]][:3]
            self.board.flash_on = st.get("desk_flash", True)
            self.board.flash_pct = st.get("desk_flash_pct", 0.3)
            self.board.flash_speak = st.get("desk_flash_speak", True)
        self.board.watch = list(self.brain.state.get("watchlist", []))
        return self.board

    @objc.python_method
    def set_desk_charts(self, charts):
        B = self._ensure_board()
        B.charts = [tuple(c) for c in charts][:3]
        self.settings["desk_charts"] = [list(c) for c in B.charts]
        save_settings(self.settings)
        if B.d:
            B.d = dict(B.d, charts=[])               # redraw from the new list on the next fetch
        B.refresh(force=True)

    @objc.python_method
    def desk_zoom(self, arg):
        """Click (or 'Bank Nifty ka chart bada karo'): one chart big in the desk's centre. arg 'yahoo|label' or None."""
        sv = getattr(self, "stage_view", None)
        if sv is None:
            return
        if not arg:
            sv.zoom = None
            return
        y, _, lab = arg.partition("|")
        z = {"y": y, "n": lab or y, "t0": time.time(), "ser": None}
        B = self._ensure_board()
        for c in (B.d or {}).get("charts") or []:
            if c[0] == lab:
                z["ser"] = (c[1], c[2], c[3])
        sv.zoom = z

        def load():
            yy = y
            if not yy:
                f = symbols.find(lab)
                yy = f[0].yahoo if f else ""
            try:
                from .board import series
                ser = series(yy) if yy else None
            except Exception as e:  # noqa: BLE001
                print("zoom:", repr(e), flush=True)
                ser = None
            if sv.zoom is z:
                if ser:
                    z["ser"] = ser
                elif not z["ser"]:
                    z["failed"] = True
        threading.Thread(target=load, daemon=True).start()

    @objc.python_method
    def _tool_kind(self, r) -> bool:
        """Side effects for the tool replies. True = fully handled here (already spoken)."""
        k, ex = r.kind, r.extra or {}
        if k.startswith("desk_") and k not in ("desk_open", "desk_close"):
            if not self.full_on():
                self.enter_full()
            sv = self.stage_view
            sv.board = True
            if k == "desk_zoom":
                AppHelper.callLater(0.05 if sv.board_t0 < time.time() - 2 else 1.6, self.desk_zoom,
                                    (ex["y"] + "|" + ex["n"]) if ex.get("y") else None)
            elif k == "desk_set":
                cur = list(self._ensure_board().charts or __import__("friday.board", fromlist=["CHARTS"]).CHARTS)
                cur[min(ex["slot"], len(cur) - 1)] = (ex["y"], ex["n"][:14])
                self.set_desk_charts(cur)
            elif k == "desk_settings":
                sv.desk_settings = True
            elif k == "desk_layout":
                from . import board_draw
                nm = board_draw.voice_layout(sv, ex.get("op", "next"))
                if nm:
                    r.text = r.speech = (f"{nm} laga diya." if r.hindi else f"{nm} is on.") if ex.get("op") != "save" \
                        else (f"{nm} favourite mein daal diya." if r.hindi else f"{nm} added to favourites.")
            elif k == "desk_flash":
                self._ensure_board().flash_on = bool(ex.get("on"))
                self.settings["desk_flash"] = bool(ex.get("on"))
                save_settings(self.settings)
            elif k == "desk_tab":
                sv.left_tab = ex.get("tab", "cues")
            return False
        if k == "tv_keys":
            r.extra["no_open"] = True                       # keep TradingView in front and uncovered
            from . import tvkeys
            threading.Thread(target=tvkeys.run, args=(ex.get("steps") or [],), daemon=True).start()
            return False
        if k == "look_fav":
            favs = list(self.settings.get("fav_looks", []))
            if ex.get("op") == "add" and self.orb.style not in favs:
                favs.append(self.orb.style)
            elif ex.get("op") == "remove" and self.orb.style in favs:
                favs.remove(self.orb.style)
            elif ex.get("op") == "next":
                if not favs:
                    r.text = r.speech = ("Abhi koi favourite look nahi hai. Look pasand aaye to boliye \"ye look favourite karo\"."
                                         if r.hindi else "No favourite looks yet. Say \"favourite this look\".")
                else:
                    i = favs.index(self.orb.style) if self.orb.style in favs else -1
                    self.set_look(favs[(i + 1) % len(favs)])
            self.settings["fav_looks"] = favs
            save_settings(self.settings)
            return False
        if k == "market_color":
            self.settings["market_color"] = bool(ex.get("on"))
            save_settings(self.settings)
            return False
        if k == "snapshot":
            self._snapshot(r)
            return False
        if k == "export":
            self._export(r, ex.get("what", "last"))
            return False
        if k == "routine":
            steps = list(ex.get("steps") or [])
            for i, cmd in enumerate(steps):                 # one after another, a few seconds apart
                AppHelper.callLater(2.5 + i * 9.0, self.submit, cmd)
            return False
        return False

    @objc.python_method
    def _snapshot(self, r):
        """The whole screen as it is now (chart + her drawing on it), saved to Pictures/ULTRON."""
        import subprocess
        r.extra["no_open"] = True
        d = Path.home() / "Pictures" / _persona.ai()
        d.mkdir(parents=True, exist_ok=True)
        f = d / time.strftime(f"{_persona.ai()} %Y-%m-%d %H%M%S.png")
        was = self.expanded
        if was:
            self.close(False)

        def shoot():
            try:
                subprocess.run(["screencapture", "-x", "-m", str(f)], timeout=15, check=False)
                ok = f.exists()
            except Exception as e:  # noqa: BLE001
                print("snapshot:", repr(e), flush=True)
                ok = False
            if ok:
                subprocess.Popen(["open", "-R", str(f)])
            self.state_note = ("Snapshot: " + f.name) if ok else "Snapshot failed (Screen Recording permission?)"
            AppHelper.callLater(3.0, self._clear_note)
        AppHelper.callLater(0.7, lambda: threading.Thread(target=shoot, daemon=True).start())
        r.text = (f"Snapshot save ho gaya: Pictures › ULTRON › {f.name}" if r.hindi else f"Snapshot saved: Pictures › ULTRON › {f.name}")

    @objc.python_method
    def _export(self, r, what):
        from . import extras as X
        try:
            if what == "board":
                B = self._ensure_board()
                if not B.d:
                    r.text = r.speech = ("Desk ka data abhi load nahi hua. Trade Room kholiye, phir boliye."
                                         if r.hindi else "The desk has no data yet. Open the Trade Room, then ask again.")
                    return
                path = X.export_rows("ULTRON desk", ["Group", "Name", "Value", "Change %", "Advances", "Declines"],
                                     X.board_rows(B.d, B.m))
            else:
                last = getattr(self.brain, "last_reply", None)
                rows = X.cards_rows(last) if last else []
                if not rows:
                    r.text = r.speech = ("Export ke liye abhi koi table nahi hai. Pehle kuch poochiye, jaise option chain ya results."
                                         if r.hindi else "Nothing to export yet. Ask for a table first, like the option chain or results.")
                    return
                path = X.export_rows("ULTRON answer", ["Section", "Item", "Value"], rows)
            X.open_in_excel(path)
            r.text = (f"Excel mein khol diya: Documents › ULTRON exports › {path.name}" if r.hindi
                      else f"Opened in Excel: Documents › ULTRON exports › {path.name}")
        except Exception as e:  # noqa: BLE001
            print("export:", repr(e), flush=True)
            r.text = r.speech = f"Export failed ({type(e).__name__})."

    @objc.python_method
    def _op_set(self, txt):
        self.op_status = txt
        if getattr(self, "root", None) is not None:
            self.root.setNeedsDisplay_(True)

    @objc.python_method
    def _desk(self, on: bool):
        """'Trade Room' voice command: open the full screen on the market board (and replay its entrance).
        Opens on the owner's favourite layout: if the saved one isn't a favourite, the first favourite is used."""
        if not on:
            self.exit_full()
            return
        try:
            from . import desk_layouts as LAY
            favs = LAY.favourites(self.settings)
            if favs and not LT.LITE and (self.settings.get("desk_layout") or LAY.DEFAULT) not in favs:
                self.settings["desk_layout"] = favs[0]
                save_settings(self.settings)
        except Exception as e:
            print("trade room favourite:", repr(e), flush=True)
        if self.full_on():
            sv = self.stage_view
            sv.board, sv.board_t0 = True, time.time()
            sv._views_state = None
            if getattr(self, "board", None) is not None:
                self.board.refresh(force=True)
        else:
            self.enter_full()

    @objc.python_method
    def exit_full(self):
        if not self.full_on():
            return
        self.stage_fade = 0.0
        if getattr(self, "full_started_live", False) and self.live_on():
            self.live_off()

    @objc.python_method
    def _stage_sync(self):
        """Mirror the conversation into the stage's left column and keep it scrolled to the newest."""
        if getattr(self, "stage_content", None) is None:
            return
        cv = self.stage_content
        cv.items = self.content.items
        w = self.stage_scroll.frame().size.width
        h = max(self.stage_scroll.frame().size.height, cv.layout_height(w))
        cv.setFrameSize_((w, h))
        cv.setNeedsDisplay_(True)
        # show the start of the latest exchange (her answer types itself out downwards from there)
        items = cv.items
        idx = max((i for i, it in enumerate(items[-6:]) if it["role"] == "user"), default=0)
        keep = cv.items
        cv.items = keep[-6:][:idx]
        y_before = cv.layout_height(w) - 4 if idx else 0
        cv.items = keep
        clip = self.stage_scroll.contentView()
        clip.scrollToPoint_((0, max(0, min(y_before, h - self.stage_scroll.frame().size.height))))
        self.stage_scroll.reflectScrolledClipView_(clip)

    # ------------------------------------------------------------- live conversation
    @objc.python_method
    def live_on(self) -> bool:
        lv = getattr(self, "live", None)
        return bool(lv is not None and lv.running)

    @objc.python_method
    def toggle_live(self):
        """Double-tap ⌥: ULTRON keeps listening and talks back; start speaking any time to interrupt her."""
        if self.listener.busy:
            self.listener.cancel()
        if self.live_on():
            return self.live_off("Okay boss, I'm right here. Double-tap Option whenever you need me.",
                                 "Theek hai boss, main yahin hoon. Zaroorat ho to Option double-tap kariye.")
        from .live import Live
        if getattr(self, "live", None) is None:
            self.live = Live(self.listener.transcribe,
                             on_text=lambda t: AppHelper.callAfter(self._live_text, t),
                             on_barge=lambda: AppHelper.callAfter(self._live_barge),
                             on_level=self._live_level,
                             on_state=lambda st: AppHelper.callAfter(self._live_state, st))
            self.live.begin, self.live.collect = self.listener.begin, self.listener.finish
            self.live.ext_speaking = lambda: bool(self.speaker.synth.isSpeaking())
        from .voice import mic_status
        if mic_status() != "granted":
            return self._on_lstate("mic_denied")
        self.speaker.stop()
        if not self.live.start():
            self.state_note = "Live mode couldn't start the mic: " + (self.live.error or "unknown error")
            self.open()
            return
        self.speaker.sink = self.live
        self.live_started = time.time()
        if not self.full_on():
            self.open(focus=False)
        self.interacted = True
        self.orb.state = "idle"
        hi = self.settings.get("lang") != "en"
        msg, chips = self._live_hello(hi)
        if chips:
            self.chips = chips
        self.state_note = msg
        AppHelper.callLater(6.0, self._clear_note)
        self.live.said_recent = msg
        # never talk over an answer: skip the spoken hello if a question is already in flight
        busy = (self.orb.state in ("thinking", "speaking") or self.speaker.speaking()
                or time.time() - getattr(self, "last_submit", 0) < 8)
        if busy:
            return
        from .lang import for_speech
        self.speaker.say(for_speech(msg, hi), hi)

    @objc.python_method
    def _live_hello(self, hi):
        """A warm, time- and market-aware welcome instead of a robotic 'live mode on'."""
        import random
        now = session.now()
        h = now.hour
        st = session.state()
        nifty = next(((v, c) for n, v, c in (self.ticker or []) if str(n).upper().startswith("NIFTY")), None)
        nf = ""
        if nifty and nifty[1] is not None:
            nf = (f" Nifty abhi {nifty[0]}, {'upar' if nifty[1] >= 0 else 'neeche'} {abs(nifty[1]):.1f} percent."
                  if hi else f" Nifty is at {nifty[0]}, {'up' if nifty[1] >= 0 else 'down'} {abs(nifty[1]):.1f} percent.")
        greet = ("Good morning" if h < 12 else "Good afternoon" if h < 17 else "Good evening")
        weekend = now.weekday() >= 5
        if weekend:
            opts = [f"Hi boss, welcome! Weekend hai, market band hai. Hafte ka recap chahiye ya kisi stock ki research karein?",
                    f"Hello boss! Aaj market chhutti pe hai, par main haazir hoon. Kya dekhna hai?"] if hi else \
                   [f"Hi boss, welcome! It's the weekend, markets are shut. Want a weekly recap or some stock research?",
                    f"Hello boss! Markets are off today, but I'm here. What shall we look at?"]
            chips = ["Weekly recap: Nifty 1 week return", "Sectors kaise hain", "Global market"] if hi else \
                    ["Nifty 1 week return", "Sectors", "Global markets"]
        elif st == "preopen" or (h < 9 or (h == 9 and now.minute < 15)):
            mins = max(0, (9 * 60 + 15) - (h * 60 + now.minute))
            left = (f"{mins // 60} ghante {mins % 60} minute" if mins >= 60 else f"{mins} minute") if hi else \
                   (f"{mins // 60}h {mins % 60}m" if mins >= 60 else f"{mins} minutes")
            opts = [f"{greet} boss! Market khulne mein {left} baaki hain. Pre-market report sunaun, ya kuch aur poochna hai?",
                    f"{greet} boss, welcome! Aaj ki opening ka andaza chahiye? Bas bol dijiye."] if hi else \
                   [f"{greet} boss! The market opens in {left}. Shall I run the pre-market report, or is there something else?",
                    f"{greet} boss, welcome! Want to know how today might open? Just ask."]
            chips = ["Pre market report", "Gift Nifty", "Global market", "FII DII data"]
        elif st == "open":
            opts = [f"Hi boss, welcome back!{nf} Kya dekhna hai, koi stock, sector ya chart?",
                    f"Haan boss, main sun raha hoon.{nf} Puchiye jo bhi poochna hai.",
                    f"Welcome boss! Market live hai.{nf} Kahan se shuru karein?"] if hi else \
                   [f"Hi boss, welcome back!{nf} What shall we look at, a stock, a sector or your chart?",
                    f"I'm listening, boss.{nf} Ask me anything.",
                    f"Welcome boss! The market is live.{nf} Where do we start?"]
            chips = ["Market update", "Top gainers", "Sectors kaise hain", "Mera chart padho"] if hi else \
                    ["Market update", "Top gainers", "Sectors", "Read my chart"]
        elif h < 22:
            opts = [f"{greet} boss, welcome! Aaj ka din kaisa raha, post-market report sunaun? Ya kuch aur poochiye.",
                    f"Hi boss! Market band ho chuka hai.{nf} Din ka poora analysis chahiye ya kal ki taiyari karein?"] if hi else \
                   [f"{greet} boss, welcome! Want the post-market report on how today went? Or ask me anything.",
                    f"Hi boss! The market has closed.{nf} Full day analysis, or shall we prepare for tomorrow?"]
            chips = ["Post market report", "FII DII data", "Top gainers", "Global market"]
        else:
            opts = ["Hello boss, der raat tak kaam chal raha hai? Bataiye, kya madad karun?",
                    "Hi boss, welcome! US market chal raha hai, global cues dekhein ya kuch aur?"] if hi else \
                   ["Hello boss, working late? Tell me how I can help.",
                    "Hi boss, welcome! US markets are trading now. Global cues, or something else?"]
            chips = ["Global market", "Gift Nifty", "Post market report"]
        return random.choice(opts), chips

    @objc.python_method
    def live_off(self, en="Live mode off.", hn="Live mode band."):
        lv = getattr(self, "live", None)
        self.speaker.stop()
        self.speaker.sink = None
        if lv is not None:
            lv.stop()
        self.orb.state = "idle"
        self.orb.target = 0.0
        self.state_note = hn if self.settings.get("lang") != "en" else en
        AppHelper.callLater(2.5, self._clear_note)

    @objc.python_method
    def _live_level(self, v):
        if self.orb.state in ("idle", "listening"):
            self.orb.target = v

    @objc.python_method
    def _live_barge(self):
        self.speaker.stop()
        w = getattr(self, "walk", None)
        if w is not None and w.active:
            w.active = False
            w.done_at = time.time()
        self.orb.state = "listening"
        self.last_activity = time.time()

    @objc.python_method
    def _live_state(self, st):
        if not self.live_on():
            return
        self.last_activity = time.time()
        if st == "hearing":
            self.orb.state = "listening"
            self.listener.warm()
            self._prefetch()
        elif st == "transcribing":
            self.orb.state = "thinking"
            self.state_note = "Understanding…"
        elif st == "live" and self.orb.state in ("listening", "thinking") and not self.busy:
            self.orb.state = "idle"
            self.state_note = ""

    @objc.python_method
    def _live_text(self, text):
        if not self.live_on():
            return
        t = text.lower().strip(" .!?")
        if re.search(r"\b(live|conversation)\b.*\b(band|off|stop|khatam|bandh)\b|\b(stop|end) (live|listening|conversation)\b|"
                     r"\b(bye|goodbye|alvida) (friday|ultron|altron)\b|^bas itna hi$|^(ok |theek hai )?bye$", t):
            return self.live_off()
        if re.fullmatch(r"(ruko|ruk jao|bas|chup|chup raho|stop|wait|hold on|ek minute)", t):
            self.speaker.stop()
            self.orb.state = "idle"
            return
        if len(t.split()) > 1:
            self._ack()
        self.submit(text, voice=True)

    @objc.python_method
    def listen(self):
        if self.live_on():
            self.speaker.stop()
            self.orb.state = "idle"
            return
        self.interacted = True
        if self.listener.busy:
            self.listener.stop()
            return
        self.speaker.stop()
        self.partial = ""
        self.orb.state = "listening"
        if not self.content.items:
            self.big_target = 1.0
        self.listener.start()
        self._prefetch()

    @objc.python_method
    def _lvl(self, v):
        self.orb.target = v

    @objc.python_method
    def _lstate(self, s):
        AppHelper.callAfter(self._on_lstate, s)

    @objc.python_method
    def _on_lstate(self, s):
        self.last_activity = time.time()
        if s == "listening":
            self.orb.state = "listening"
            w = getattr(self, "walk", None)
            if w is not None and w.active:
                w.active = False          # stop explaining (drawings stay) while you talk
                w.done_at = time.time()
        elif s == "transcribing":
            self.orb.state = "thinking"
            self.state_note = "Understanding…"
        elif s == "no_speech":
            self.orb.state = "idle"
            self.big_target = 0.0
            self.state_note = "Didn't catch that"
            AppHelper.callLater(2.0, self._clear_note)
        elif s == "mic_denied":
            self.orb.state = "idle"
            self.big_target = 0.0
            self.state_note = "Mic blocked: System Settings › Privacy › Microphone › turn on ULTRON"
            self.open()
            self.picking, self.pick_kind = True, "perms"
            self.scroll.setHidden_(True)
            try:
                NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(
                    "x-apple.systempreferences:com.apple.preference.security?Privacy_Microphone"))
            except Exception:
                pass
        elif s.startswith("mic_error"):
            self.orb.state = "idle"
            self.big_target = 0.0
            self.state_note = "Microphone not available: allow it in System Settings › Privacy › Microphone"
        else:
            self.orb.state = "idle"
            self.big_target = 0.0

    @objc.python_method
    def _heard(self, text):
        AppHelper.callAfter(self.submit, text, True)

    # ------------------------------------------------------------- ask
    def inputEntered_(self, s):
        txt = str(self.input.stringValue()).strip()
        if txt:
            self.input.setStringValue_("")
            from .voice import TIMING
            TIMING.clear()
            self.submit(txt)

    @objc.python_method
    def submit(self, text, voice=False):
        self.interacted = True
        self.last_submit = time.time()
        text = (text or "").strip()
        if not text:
            return
        if getattr(self, "walk", None) is not None:
            self.walk.stop()
        self.chart_mode = False
        try:
            self.chart_mode = self.brain.wants_chart(text)
        except Exception:
            pass
        self.speaker.stop(keep_ack=True)
        if self.chart_mode and self.full_on():
            self.exit_full()
        if self.full_on():
            pass
        elif self.chart_mode:
            # squeeze back into the notch so the chart is clear, then read and draw on it
            self.close()
            self.hover_block = True
        else:
            self.open()
        self.big_target = 0.0
        self.busy = True
        self.orb.state = "thinking"
        self.state_note = ""
        self.content.items.append({"role": "user", "text": text})
        self.content.items = self.content.items[-12:]
        self.content.collapsed = True                    # a new question: fold the old chat away (History pill shows it)
        self._refresh(scroll=True)

        from .voice import TIMING
        TIMING["submit"] = time.time()
        if voice:                                        # a slow answer: one more short line instead of dead air
            mine = self.last_submit

            def still():
                if self.last_submit == mine and self.speaker.answer_at < mine and (self.busy or self.speaker.pending):
                    self._ack("wait")
            AppHelper.callLater(3.5, still)
            AppHelper.callLater(8.0, still)

        hi = self._ack_hi()
        if self.brain.llm is not None:                   # voice the first sentences while the rest is being written
            self.brain.llm.on_partial = lambda t: self.speaker.prime(t, hi)

        asked = self.last_submit

        def web():                                       # the answer needs the internet: say so, and show it
            def tell():
                if self.last_submit == asked and self.busy:
                    self.state_note = "Searching the web…"
                    self._ack("web")
                    self._refresh()
            AppHelper.callAfter(tell)
        if self.brain.llm is not None:
            self.brain.llm.on_web = web

        def work():
            self.brain.teach = True
            try:
                r = self.brain.ask(text)
            except Exception as e:  # noqa: BLE001            a question must never end in silence
                import traceback
                from .brain import Reply
                print("answer failed:", traceback.format_exc(limit=5), flush=True)
                r = Reply("Jawab dete waqt gadbad ho gayi. Ek baar phir poochiye." if hi else
                          f"Something went wrong while answering ({type(e).__name__}). Please ask once more.", hi, kind="unsure")
            TIMING["answer"] = time.time()
            AppHelper.callAfter(self._show_reply, text, r, False)
            if r.more is None:
                return
            full = r.text
            for k, s in enumerate(self._safely(r.more)):     # the explanation, a sentence at a time
                if self.last_submit != asked:
                    return                                   # another question has been asked
                s = s if _persona.MALE else _persona.identity(s)
                plain = s.replace("⟦", "").replace("⟧", "")
                full += ("\n\n" if k == 0 and r.kind != "ai" else " ") + plain
                pic = None
                if LT.LITE:
                    from . import lite_scene
                    pic = lite_scene.plan(r, plain)
                from .lang import for_speech
                AppHelper.callAfter(self._more, r, full, for_speech(s, r.hindi), pic, asked)
            AppHelper.callAfter(self._more_done, r, full, asked)
        threading.Thread(target=work, daemon=True).start()

    @objc.python_method
    def _safely(self, it):
        """An explanation that breaks off ends there; what was said stays, and the voice is told it is complete."""
        try:
            yield from it
        except Exception as e:  # noqa: BLE001
            print("explanation stopped:", repr(e), flush=True)

    @objc.python_method
    def _more(self, r, full, speech, pic, asked):
        """The next sentence of an explanation: on screen, in the picture and in the voice."""
        if self.last_submit != asked:
            return
        self.last_activity = time.time()
        r.text = full
        if LT.LITE:
            from . import lite_scene
            lite_scene.extend(self, r, speech, pic)
        if self.live_on():
            self.live.said_recent = (getattr(self.live, "said_recent", "") + " " + full + " " + speech)[-4000:]
        self.speaker.say_more(speech, r.hindi, getattr(r, "_gen", -1))
        self._refresh(scroll=True)

    @objc.python_method
    def _more_done(self, r, full, asked):
        self.speaker.more_end(getattr(r, "_gen", -1))
        if self.last_submit == asked:
            self.brain.finish(r, full)

    @objc.python_method
    def _show_reply(self, q, r, is_alert):
        self.busy = False
        if self.state_note == "Searching the web…":
            self.state_note = ""
        self.last_activity = time.time()
        if r.kind == "stop":
            from . import operate as OPR
            if OPR.OP.running or OPR.OP.pending:
                OPR.OP.stop()
                self.op_status = ""
            self.speaker.stop()
            if self.content.items and self.content.items[-1]["role"] == "user":
                self.content.items.pop()
            self.orb.state = "idle"
            self._refresh()
            return
        if r.kind == "chart_explain":
            w = getattr(self, "walk", None)
            if r.extra.get("yes") and w is not None and w.explain():
                if self.expanded:
                    self.close(False)                     # keep the chart clear while she explains
                self.hover_block = True
                self.orb.state = "speaking"
                return
            if r.extra.get("yes"):
                r.text = r.speech = ("Chart ab screen pe nahi dikh raha, boss. Chart khol ke phir 'chart padho' boliye."
                                     if r.hindi else "I can't see that chart on screen any more. Open it and ask again.")
            if not r.extra.get("yes"):
                if w is not None and w.view.ask:
                    w.view.ask = False
                self.speaker.say(r.speech, r.hindi)
                return
        if r.kind in ("operate", "op_confirm"):
            self._operate(r)
        if r.kind == "perm_operator":
            self.picking, self.pick_kind = True, "perms"
            self.scroll.setHidden_(True)
        if r.kind in ("desk_open", "desk_close"):
            self._desk(r.kind == "desk_open")
            self.content.items.append({"role": "friday", "reply": r})
            self.content.items = self.content.items[-12:]
            self.orb.state = "speaking" if not self.speaker.muted else "idle"
            self._refresh(scroll=True)
            self.speaker.say(r.speech, r.hindi)
            return
        if LT.LITE:
            from . import lite_scene
            lite_scene.start(self, r)
        if r.kind == "setname":
            self.set_user_name(r.extra["name"])
        try:
            self._tool_kind(r)
        except Exception as e:  # noqa: BLE001         # a tool failing never takes the answer down with it
            print("tool reply:", r.kind, repr(e), flush=True)
        if is_alert:
            self.open()
            self.content.items.append({"role": "user", "text": "Alert"})
        self.content.items.append({"role": "friday", "reply": r})
        self.content.items = self.content.items[-12:]
        self.chips = r.chips or self.chips
        self.orb.mood = r.mood
        self.orb.state = "speaking" if not self.speaker.muted else "idle"
        if r.kind == "perm_screen":
            self.picking, self.pick_kind = True, "perms"
            self.scroll.setHidden_(True)
            try:
                NSWorkspace.sharedWorkspace().openURL_(NSURL.URLWithString_(
                    "x-apple.systempreferences:com.apple.preference.security?Privacy_ScreenCapture"))
            except Exception:
                pass
        if r.kind == "chart" and self._walkthrough(r, q):
            self._refresh(scroll=True)
            return
        if not self.expanded and not self.full_on() and not r.extra.get("no_open"):
            self.open()
        self._refresh(scroll=True)
        if self.live_on():
            self.live.said_recent = (r.text or "") + " " + (r.speech or "")
        self.speaker.say(r.speech, r.hindi)
        if r.more is not None:
            r._gen = self.speaker.more_begin()
        if self.speaker.muted:
            self.orb.state = "idle"

    @objc.python_method
    def _walkthrough(self, r, q="") -> bool:
        """Draws the chart reading on the chart, step by step, while explaining (panel stays in the notch)."""
        ctx = getattr(self.brain, "ctx", None)
        if not ctx or ctx[0] != "chart" or not isinstance(ctx[2], dict):
            print("walkthrough: no reading in ctx", (ctx or ("",))[0], flush=True)
            return False
        try:
            if getattr(self, "walk", None) is None:
                from .chartdraw import Walkthrough
                self.walk = Walkthrough(self.speaker)
            if self.expanded:
                self.close()
                self.hover_block = True
            from .chartdraw import wanted
            only = wanted(q)
            print(f"walkthrough: asked for {sorted(only) if only else 'everything'}", flush=True)
            hi = r.hindi
            self.brain.chart_explain_pending = False

            def drawn():                                  # all steps drawn: ask before explaining
                self.brain.chart_explain_pending = True
                self.speaker.say("Analysis draw ho gaya, boss. Kya main isko explain kar doon?" if hi else
                                 "The analysis is drawn. Shall I explain it?", hi)
            ok = self.walk.start(ctx[2], r.hindi, only, silent=True, on_drawn=drawn)
            print(f"walkthrough: start={ok} window={'window' in ctx[2]} steps={len(self.walk.view.steps or [])}", flush=True)
            if ok:
                self.state_note = ""
            return ok
        except Exception as e:  # noqa: BLE001
            import traceback
            print("walkthrough failed:", traceback.format_exc(limit=5), flush=True)
            return False

    @objc.python_method
    def _refresh(self, scroll=False):
        if self.full_on():
            self._stage_sync()
        self._layout()
        self.content.setNeedsDisplay_(True)
        self.root.setNeedsDisplay_(True)
        if scroll:
            AppHelper.callLater(0.05, self._scroll_to_last)

    @objc.python_method
    def toggle_history(self):
        cv = self.content
        cv.collapsed = not cv.collapsed
        self.settings["history_open"] = not cv.collapsed
        save_settings(self.settings)
        if self.expanded and not self.picking:
            self.open_h = self._want_height()
        self._layout()
        cv.setNeedsDisplay_(True)
        AppHelper.callLater(0.05, self._scroll_to_last)

    @objc.python_method
    def _scroll_to_last(self):
        self._layout()
        if self.content.collapsed:
            self.scroll.contentView().scrollToPoint_((0, 0))
            self.scroll.reflectScrolledClipView_(self.scroll.contentView())
            return
        # show the start of the latest answer (the last user line), not the very bottom
        ch = self.content.frame().size.height
        vh = self.scroll.frame().size.height
        # find y of last user entry by re-rendering the items before it
        items = self.content.items
        idx = max((i for i, it in enumerate(items) if it["role"] == "user"), default=0)
        keep = self.content.items
        self.content.items = keep[:idx]
        y_before = self.content.layout_height(self.content.frame().size.width) if idx else 0
        self.content.items = keep
        y = max(0, min(y_before - 4, ch - vh))
        self.scroll.contentView().scrollToPoint_((0, y))
        self.scroll.reflectScrolledClipView_(self.scroll.contentView())


_LOCK = None


def _single_instance() -> bool:
    global _LOCK
    import fcntl
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    _LOCK = open(DATA_DIR / "friday.lock", "w")
    try:
        fcntl.flock(_LOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return True
    except OSError:
        return False


def _swap() -> bool:
    """ULTRON and ULTRON Lite share the ⌥ key and the settings, so opening one closes the other."""
    from AppKit import NSRunningApplication
    other = "local.friday.assistant" if LT.LITE else "local.ultron.lite"
    found = list(NSRunningApplication.runningApplicationsWithBundleIdentifier_(other) or [])
    if not found:
        return False
    print("closing", other, "to switch", flush=True)
    for x in found:
        x.terminate()
    for _ in range(40):
        time.sleep(0.2)
        if _single_instance():
            return True
    return False


def run():
    if not _single_instance() and not _swap():
        print("ULTRON is already running.", flush=True)
        return
    app = NSApplication.sharedApplication()
    delegate = FridayApp.alloc().init()
    app.setDelegate_(delegate)
    AppHelper.runEventLoop()
