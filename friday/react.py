"""How ULTRON reacts while she listens, thinks or speaks (owner, 9 Dec).

The old behaviour sped every look up, which some looks don't suit. Now it is a choice: 20 reactions. Except "Speed up"
and "Gentle speed", the look keeps its calm idle speed and the reaction is drawn as an effect around / on her."""
from __future__ import annotations

import math
import time

from AppKit import NSBezierPath

from .looks import _Add, _arc, _glow, _line, _oval, _ring, _spark

REACTS = [("glow", "Glow pulse"), ("calm", "Calm"), ("breathe", "Breathe"), ("heartbeat", "Heartbeat"),
          ("float", "Float"), ("aura", "Aura"), ("bloom", "Core bloom"), ("halo", "Halo flare"), ("ripple", "Ripple"),
          ("echo", "Echo rings"), ("wave", "Sound wave"), ("eq", "Equaliser"), ("sparkle", "Sparkles"),
          ("orbit", "Orbit lights"), ("rays", "Light rays"), ("burst", "Particle burst"), ("shimmer", "Shimmer"),
          ("colour", "Colour shift"), ("gentle", "Gentle speed"), ("speed", "Speed up")]
NAMES = dict(REACTS)
# how much of the live energy / level the look itself still gets (1 = old behaviour)
KEEP = {"speed": (1.0, 1.0), "gentle": (0.3, 0.5)}


def keep(mode):
    return KEEP.get(mode, (0.0, 0.0))


def amp(o):
    """0..1: how strongly to react now (voice loudness, with a floor while she is busy)."""
    busy = o.state in ("listening", "thinking", "speaking")
    return max(o.level, 0.35 * o.energy if busy else 0.0)


def shape(mode, o, cx, cy, R):
    """Effects that move or scale the body itself."""
    a = amp(o)
    t = time.time() - o.t0
    if mode == "breathe":
        R *= 1 + 0.09 * a
    elif mode == "heartbeat":
        ph = (t * 1.1) % 1.0
        beat = math.exp(-((ph - 0.1) / 0.05) ** 2) + 0.6 * math.exp(-((ph - 0.32) / 0.05) ** 2)
        R *= 1 + 0.07 * beat * min(1.0, a * 2)
    elif mode == "float":
        cy += math.sin(t * 1.6) * R * 0.06 * min(1.0, a * 2)
    return cx, cy, R


def draw(mode, o, cx, cy, R, alpha):
    """The effect drawn over the look."""
    from .ui import C, WHITE, mix
    a = amp(o)
    if a < 0.01 or mode in ("calm", "speed", "gentle", "breathe", "heartbeat", "float"):
        return
    t = time.time() - o.t0
    ca, cb, cc = o.palette()
    with _Add():
        if mode == "glow":
            _glow(cx, cy, R * 0.5, R * (1.25 + 0.2 * a), ca, alpha * 0.35 * a)
        elif mode == "aura":
            _glow(cx, cy, R * 0.3, R * 1.8, mix(ca, cc, 0.5 + 0.5 * math.sin(t * 0.8)), alpha * 0.22 * a)
        elif mode == "bloom":
            _glow(cx, cy, 0, R * (0.35 + 0.35 * a), WHITE, alpha * 0.55 * a)
        elif mode == "halo":
            _ring(cx, cy, R * 1.04, R * 0.06 * (0.5 + a), ca, alpha * 0.25 * a)
            _ring(cx, cy, R * 1.04, 1.4, mix(ca, WHITE, 0.6), alpha * 0.8 * a)
        elif mode == "ripple":
            for k in range(3):
                f = (t * 0.6 + k / 3) % 1.0
                _ring(cx, cy, R * (1.0 + 0.8 * f), 1.6 * (1 - f) + 0.3, ca, alpha * 0.6 * a * (1 - f))
        elif mode == "echo":
            for k in range(4):
                r = R * (1.12 + 0.16 * k)
                lit = max(0.0, math.sin(t * 3 - k * 0.9))
                _ring(cx, cy, r, 1.0, ca, alpha * a * (0.12 + 0.5 * lit) * (1 - k * 0.18))
        elif mode == "wave":
            pts = []
            for i in range(121):
                th = i * math.tau / 120
                r = R * (1.12 + 0.06 * a * math.sin(6 * th + t * 4) + 0.04 * a * math.sin(11 * th - t * 6))
                pts.append((cx + math.cos(th) * r, cy + math.sin(th) * r))
            p = NSBezierPath.bezierPath()
            for i, pt in enumerate(pts):
                (p.moveToPoint_ if i == 0 else p.lineToPoint_)(pt)
            p.closePath()
            p.setLineWidth_(1.4)
            C(ca, alpha * 0.8 * a).set()
            p.stroke()
        elif mode == "eq":
            n = 48
            p = NSBezierPath.bezierPath()
            for i in range(n):
                th = i * math.tau / n
                q = 0.3 + 0.7 * abs(math.sin(i * 1.7 + t * 5) * math.sin(i * 0.37 - t * 2.3))
                r1, r2 = R * 1.1, R * (1.1 + 0.35 * q * a)
                p.moveToPoint_((cx + math.cos(th) * r1, cy + math.sin(th) * r1))
                p.lineToPoint_((cx + math.cos(th) * r2, cy + math.sin(th) * r2))
            p.setLineWidth_(max(1.0, R * 0.03))
            C(ca, alpha * 0.75).set()
            p.stroke()
        elif mode == "sparkle":
            for k in range(7):
                per = 1.1 + 0.23 * k
                cyc = int((t + k * 0.4) / per)
                pp = ((t + k * 0.4) % per) / per
                th = (cyc * 2.39 + k * 1.3) % math.tau
                d = R * (1.05 + 0.3 * ((cyc * 7 + k) % 5) / 5)
                q = math.sin(math.pi * pp) ** 2
                _spark(cx + math.cos(th) * d, cy + math.sin(th) * d, R * 0.14 * q * (0.5 + a), ca, alpha * q * a * 1.4, 0.9)
        elif mode == "orbit":
            for k in range(3):
                th = t * (0.9 + 0.3 * k) + k * 2.1
                r = R * (1.15 + 0.12 * k)
                x, y = cx + math.cos(th) * r, cy + math.sin(th) * r
                _glow(x, y, 0, R * 0.12, (ca, cc, cb)[k], alpha * a)
                C(WHITE, alpha * min(1.0, a * 1.5)).set()
                _oval(x, y, R * 0.02).fill()
        elif mode == "rays":
            for k in range(16):
                th = k * math.tau / 16 + t * 0.15
                L = R * (0.25 + 0.25 * a * (0.5 + 0.5 * math.sin(t * 3 + k * 1.9)))
                _line(cx + math.cos(th) * R * 1.08, cy + math.sin(th) * R * 1.08, cx + math.cos(th) * (R * 1.08 + L),
                      cy + math.sin(th) * (R * 1.08 + L), mix(ca, WHITE, 0.3), alpha * 0.6 * a, 1.2)
        elif mode == "burst":
            for k in range(26):
                f = (t * 0.5 + k * 0.137) % 1.0
                th = k * 2.399
                d = R * (1.0 + 0.9 * f)
                C(mix(ca, WHITE, 0.4), alpha * a * (1 - f)).set()
                _oval(cx + math.cos(th) * d, cy + math.sin(th) * d, R * 0.02 * (1 - f * 0.5)).fill()
        elif mode == "shimmer":
            a0 = math.degrees(t * 2.2)
            _arc(cx, cy, R * 1.02, a0, a0 + 70, R * 0.05, mix(ca, WHITE, 0.5), alpha * 0.6 * a)
            _arc(cx, cy, R * 1.02, a0 + 180, a0 + 230, R * 0.03, mix(cc, WHITE, 0.4), alpha * 0.4 * a)
        elif mode == "colour":
            _glow(cx, cy, 0, R * 1.0, mix(cc, cb, 0.5 + 0.5 * math.sin(t * 1.5)), alpha * 0.35 * a)
