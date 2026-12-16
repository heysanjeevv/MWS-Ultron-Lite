"""Trade Room layouts: 20 ready-made combinations of the board's panels (pure data + rectangle maths, no drawing).

A layout = which ticker tapes run on top ("mk" markets, "nw" news) + columns left to right. Each column has a width
share and a stack of panels; a panel's weight > 20 is a fixed height in points, anything else shares what is left.
A panel name may carry an argument after ":" (bigchart:2 = the third desk chart big, tabs:watch = open on the watchlist).
"""
from __future__ import annotations

# (id, name, one-line description, tapes, columns)
LAYOUTS = [
    ("classic", "Classic Desk", "Mood, breadth, FII/DII, cues · orb with 3 charts · every index ADV/DEC", "mk nw",
     [(.23, [("mood", 68), ("breadth", 98), ("fii", 86), ("tabs", 1)]),
      (.46, [("orb", 1), ("charts", 130)]),
      (.27, [("wide", 1), ("sectors", 1.5)])]),
    ("movers", "Top Movers", "Nifty 500 gainers and losers · orb with charts · sector heatmap", "mk nw",
     [(.25, [("mood", 68), ("gainers", 1), ("losers", 1)]),
      (.44, [("orb", 1), ("charts", 130)]),
      (.27, [("heatmap", 1.3), ("breadth", 98), ("fii", 86)])]),
    ("heatmap", "Heatmap Wall", "Nifty 50 heatmap under the orb · sector heatmap · headlines", "mk",
     [(.22, [("mood", 68), ("breadth", 98), ("tabs", 1)]),
      (.50, [("orb", .75), ("n50map", 1.5)]),
      (.24, [("heatmap", 1), ("news", .8)])]),
    ("options", "Options Desk", "NIFTY + BANK NIFTY option chain · pivot levels · results calendar", "mk nw",
     [(.25, [("options", 1.4), ("fii", 86)]),
      (.44, [("orb", 1), ("charts", 130)]),
      (.27, [("levels", 1.2), ("events", 1)])]),
    ("chart", "Chart Focus", "One big Nifty chart · Nifty levels · gainers and losers", "mk nw",
     [(.22, [("mood", 68), ("levels", 1), ("breadth", 98)]),
      (.52, [("orb", .7), ("bigchart:0", 1.5)]),
      (.22, [("gainers", 1), ("losers", 1)])]),
    ("news", "News Room", "Big headlines column · orb with charts · mood and sector heatmap", "mk",
     [(.30, [("news", 1)]),
      (.40, [("orb", 1), ("charts", 130)]),
      (.26, [("mood", 68), ("breadth", 98), ("heatmap", 1)])]),
    ("global", "Global Macro", "Global cues · index tiles under the orb · charts stacked", "mk nw",
     [(.25, [("tabs:cues", 1)]),
      (.44, [("orb", 1), ("indices", 170)]),
      (.27, [("charts", 1)])]),
    ("breadth", "Breadth Lab", "Breadth, broad-market and sector advances / declines", "mk nw",
     [(.25, [("mood", 68), ("breadth", 98), ("wide", 1)]),
      (.44, [("orb", 1), ("charts", 130)]),
      (.27, [("sectors", 1)])]),
    ("minimal", "Minimal", "Only the essentials: mood, index tiles, the orb, 3 charts", "mk",
     [(.20, [("mood", 68), ("indices", 1)]),
      (.56, [("orb", 1)]),
      (.20, [("charts", 1)])]),
    ("pro", "Trader Pro", "Four columns, everything at once", "mk nw",
     [(.18, [("mood", 68), ("breadth", 98), ("fii", 86), ("levels", 1)]),
      (.18, [("gainers", 1), ("losers", 1)]),
      (.30, [("orb", 1), ("charts", 120)]),
      (.25, [("sectors", 1.3), ("options", 1)])]),
    ("index", "Index Watch", "Index tiles and Nifty levels · orb with charts · broad market", "mk nw",
     [(.25, [("indices", 1), ("levels", 1)]),
      (.44, [("orb", 1), ("charts", 130)]),
      (.27, [("wide", 1)])]),
    ("rotation", "Sector Rotation", "Sector heatmap · sector ADV/DEC · who leads, who lags", "mk nw",
     [(.27, [("heatmap", 1)]),
      (.40, [("orb", 1), ("charts", 130)]),
      (.29, [("sectors", 1.4), ("movers", .9)])]),
    ("premarket", "Pre-Market", "Global cues · Nifty levels · option chain · FII/DII · results due", "mk nw",
     [(.25, [("tabs:cues", 1)]),
      (.44, [("orb", 1), ("levels", 190)]),
      (.27, [("options", 1.2), ("fii", 86), ("events", .8)])]),
    ("postmarket", "Post-Market", "Mood, breadth, flows · gainers vs losers · heatmap and broad market", "mk nw",
     [(.23, [("mood", 68), ("breadth", 98), ("fii", 86), ("news", 1)]),
      (.46, [("orb", .9), ("movers", 1)]),
      (.27, [("heatmap", 1), ("wide", 1)])]),
    ("n50", "Nifty 50 Map", "Every Nifty 50 stock as a tile · gainers, losers · orb with charts", "nw",
     [(.22, [("mood", 68), ("breadth", 98), ("gainers", 1), ("losers", 1)]),
      (.52, [("n50map", 1)]),
      (.22, [("orb", 1), ("charts", 1.3)])]),
    ("gold", "Gold & Global", "XAUUSD big chart · global cues · index tiles and headlines", "mk nw",
     [(.25, [("tabs:cues", 1)]),
      (.46, [("orb", .75), ("bigchart:2", 1.4)]),
      (.25, [("indices", 1), ("news", 1)])]),
    ("levels", "Levels & Options", "Option chain · big Nifty chart · pivots and results", "mk",
     [(.25, [("options", 1)]),
      (.46, [("orb", .75), ("bigchart:0", 1.4)]),
      (.25, [("levels", 1), ("events", .8)])]),
    ("watch", "My Watchlist", "Your watchlist and alerts · orb with charts · movers and news", "mk nw",
     [(.25, [("tabs:watch", 1)]),
      (.44, [("orb", 1), ("charts", 130)]),
      (.27, [("movers", 1), ("news", .7)])]),
    ("wall", "Data Wall", "Maximum data, small orb: charts, two heatmaps, movers, sectors", "mk nw",
     [(.20, [("charts", 1)]),
      (.36, [("orb", .55), ("heatmap", 1), ("n50map", 1.3)]),
      (.18, [("gainers", 1), ("losers", 1)]),
      (.22, [("sectors", 1)])]),
    ("zen", "Zen", "No tapes: a big orb with 3 charts, mood on one side, flows on the other", "",
     [(.20, [("gap", 1), ("mood", 68), ("breadth", 98), ("gap", 1)]),
      (.56, [("orb", 1), ("charts", 120)]),
      (.20, [("gap", 1), ("fii", 86), ("levels", 230), ("gap", 1)])]),
]

import os as _os

if _os.getenv("ULTRON_LITE") == "1":                     # ULTRON Lite's own flat control-room screens come first
    LAYOUTS[:0] = [
        ("hud", "Market Today", "Nifty's day, weather, fear, buyers vs sellers, the lift of levels, sector skyline", "", [(1, [("hud:hud", 1)])]),
        ("hudopt", "Options", "Where the big option sellers stand, expiry, results coming up", "", [(1, [("hud:hudopt", 1)])]),
        ("hudnews", "News & Movers", "Headlines, who rose and fell the most, sector skyline", "", [(1, [("hud:hudnews", 1)])]),
        ("hudworld", "World & Money", "World map of markets, FII and DII money, gold, oil, dollar", "", [(1, [("hud:hudworld", 1)])])]
HUDS = ("hud", "hudopt", "hudnews", "hudworld")

IDS = [l[0] for l in LAYOUTS]
BY_ID = {l[0]: l for l in LAYOUTS}
DEFAULT = "hud" if "hud" in BY_ID else "classic"
KEY = "lite_layout" if "hud" in BY_ID else "desk_layout"     # Lite remembers its own layout

# short names for the wireframe previews
LABELS = {"mood": "Mood", "breadth": "Breadth", "fii": "FII/DII", "tabs": "Cues", "orb": "", "charts": "Charts",
          "bigchart": "Chart", "wide": "Broad mkt", "sectors": "Sectors", "gainers": "Gainers", "losers": "Losers",
          "movers": "Movers", "heatmap": "Sector map", "n50map": "Nifty 50 map", "news": "News", "options": "Options",
          "levels": "Levels", "hud": "HUD", "events": "Results", "indices": "Indices", "gap": ""}


# your own layouts: start from any layout, then click a box to change what it shows (settings["desk_custom"])
CUSTOM = ["my1", "my2", "my3", "my4", "my5"]
CHOICES = [("mood", "Market mood"), ("breadth", "Advances / declines"), ("fii", "FII / DII flows"),
           ("tabs", "Cues · watchlist · alerts"), ("orb", "ULTRON orb"), ("charts", "3 mini charts"),
           ("bigchart:0", "Big chart 1"), ("bigchart:1", "Big chart 2"), ("bigchart:2", "Big chart 3"),
           ("wide", "Broad market ADV/DEC"), ("sectors", "Sectors ADV/DEC"), ("gainers", "Top gainers"),
           ("losers", "Top losers"), ("movers", "Gainers + losers"), ("heatmap", "Sector heatmap"),
           ("n50map", "Nifty 50 heatmap"), ("news", "Headlines"), ("options", "Option chain"),
           ("levels", "Nifty levels"), ("events", "Results calendar"), ("indices", "Index tiles"), ("gap", "Empty")]
CHOICE_LABEL = dict(CHOICES)


def slots_of(lay) -> list:
    return [name for _, stk in lay[4] for name, _ in stk]


def customs(settings: dict) -> dict:
    return {k: v for k, v in (settings.get("desk_custom") or {}).items() if k in CUSTOM and v.get("base") in BY_ID}


def custom(settings: dict, lid: str):
    c = customs(settings).get(lid)
    if not c:
        return None
    base = BY_ID[c["base"]]
    it = iter(list(c.get("slots") or []))
    cols = [(frac, [(next(it, n), wt) for n, wt in stk]) for frac, stk in base[4]]
    return (lid, c.get("name") or f"My Layout {CUSTOM.index(lid) + 1}", f"Your layout · arranged like {base[1]}",
            c.get("tapes", base[3]), cols)


def get(settings: dict, lid: str):
    return BY_ID.get(lid) or custom(settings, lid)


def current(settings: dict):
    return get(settings, settings.get(KEY) or DEFAULT) or BY_ID[DEFAULT]


def is_custom(lid: str) -> bool:
    return lid in CUSTOM


def make_custom(settings: dict, from_lay):
    """Copy a layout into the first free 'My Layout' slot. Returns the new id, or None when all five are used."""
    cs = settings.setdefault("desk_custom", {})
    free = [k for k in CUSTOM if k not in customs(settings)]
    if not free:
        return None
    if from_lay[0] in HUDS:                              # a HUD screen is one piece: start yours from the classic desk
        from_lay = BY_ID["classic"]
    base = from_lay[0] if from_lay[0] in BY_ID else cs[from_lay[0]]["base"]
    cs[free[0]] = {"base": base, "slots": slots_of(from_lay), "tapes": from_lay[3]}
    return free[0]


def index_of(lid: str) -> int:
    return IDS.index(lid) if lid in IDS else 0


def tag(lid: str) -> str:
    return f"M{CUSTOM.index(lid) + 1}" if lid in CUSTOM else f"{index_of(lid) + 1:02d}"


def favourites(settings: dict) -> list:
    cs = customs(settings)
    return [f for f in settings.get("desk_layout_favs") or [] if f in BY_ID or f in cs]


def step(settings: dict, d: int) -> str:
    """Next / previous layout id: walks the favourites when there are two or more, else all of them."""
    cur = (settings.get(KEY) or DEFAULT)
    ring = favourites(settings)
    if len(ring) < 2:
        ring = IDS + [k for k in CUSTOM if k in customs(settings)]
    if cur not in ring:
        return ring[0] if d > 0 else ring[-1]
    return ring[(ring.index(cur) + d) % len(ring)]


def tapes_of(lay) -> list:
    return lay[3].split()


def rects(lay, x, y, w, h, gap_x=16.0, gap_y=8.0, fscale=1.0):
    """[(panel, arg, x, y, w, h)] for a layout drawn in the box (x, y, w, h). fscale shrinks fixed heights (previews)."""
    cols = lay[4]
    tot = sum(c[0] for c in cols) or 1
    usable = w - gap_x * (len(cols) - 1)
    out = []
    cx = x
    for frac, stack in cols:
        cw = usable * frac / tot
        fixed = sum(wt for _, wt in stack if wt > 20) * fscale
        flex = sum(wt for _, wt in stack if wt <= 20)
        nflex = sum(1 for _, wt in stack if wt <= 20)
        room = h - gap_y * (len(stack) - 1)
        need = 60 * fscale * nflex                  # every flexible panel keeps at least this much
        k = 1.0
        if fixed and fixed > room - need:
            k = max(0.0, (room - need) / fixed)
        left = max(0.0, room - fixed * k)
        cy = y
        for name, wt in stack:
            ph = wt * fscale * k if wt > 20 else (left * wt / flex if flex else 0)
            nm, _, arg = name.partition(":")
            out.append((nm, arg, cx, cy, cw, ph))
            cy += ph + gap_y
        cx += cw + gap_x
    return out
