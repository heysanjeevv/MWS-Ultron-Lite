"""The full-screen market board: everything worth knowing about the market right now, without asking.

Indices, breadth (advances / declines), sectors (who leads, who lags), Nifty 500 top gainers / losers, FII / DII,
GIFT Nifty, a few global cues and the latest market headlines. Fetched in the background only while the full
screen is open (NSE every 60 s, the 500-stock scan every 2 min), cached, and NSE's backoff rules respected."""
from __future__ import annotations

import json
import threading
import time
from pathlib import Path

from . import data, news, nse, session, symbols

BROAD = [("NIFTY 50", "NIFTY 50"), ("NIFTY BANK", "BANK NIFTY"), ("NIFTY FINANCIAL SERVICES", "FIN NIFTY"),
         ("NIFTY MIDCAP 100", "MIDCAP 100"), ("NIFTY SMALLCAP 100", "SMALLCAP 100"), ("NIFTY NEXT 50", "NEXT 50"),
         ("INDIA VIX", "INDIA VIX")]
WIDE = [("NIFTY 50", "Nifty 50"), ("NIFTY NEXT 50", "Next 50"), ("NIFTY 100", "Nifty 100"), ("NIFTY 200", "Nifty 200"),
        ("NIFTY 500", "Nifty 500"), ("NIFTY MIDCAP 50", "Midcap 50"), ("NIFTY MIDCAP 100", "Midcap 100"),
        ("NIFTY MIDCAP 150", "Midcap 150"), ("NIFTY SMALLCAP 50", "Smallcap 50"), ("NIFTY SMALLCAP 100", "Smallcap 100"),
        ("NIFTY SMALLCAP 250", "Smallcap 250"), ("NIFTY MICROCAP 250", "Microcap 250"),
        ("NIFTY TOTAL MARKET", "Total Market")]
GLOBAL = [("^BSESN", "SENSEX"), ("USDINR=X", "USD/INR"), ("GC=F", "GOLD"), ("CL=F", "CRUDE"), ("^GSPC", "S&P 500")]
# left-column global cues: (yahoo, label, group)
CUES = [("^BSESN", "Sensex", "INDIA"), ("USDINR=X", "USD / INR", "INDIA"), ("^DJI", "Dow Jones", "US"), ("^IXIC", "Nasdaq", "US"), ("ES=F", "S&P fut", "US"), ("NQ=F", "Nasdaq fut", "US"),
        ("^N225", "Nikkei", "ASIA"), ("^HSI", "Hang Seng", "ASIA"), ("^GDAXI", "DAX", "EUROPE"), ("^FTSE", "FTSE 100", "EUROPE"),
        ("DX-Y.NYB", "Dollar idx", "MACRO"), ("^TNX", "US 10Y %", "MACRO"), ("BZ=F", "Brent", "MACRO"),
        ("SI=F", "Silver", "MACRO"), ("BTC-USD", "Bitcoin", "MACRO")]
# bottom-centre mini charts: (yahoo, label). Yahoo has no spot XAUUSD, so gold is COMEX gold futures.
CHARTS = [("^NSEI", "NIFTY 50"), ("^NSEBANK", "BANK NIFTY"), ("GC=F", "XAUUSD")]


def _f(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def _short(name: str) -> str:
    n = name.replace("NIFTY ", "").replace("Nifty ", "").title()
    return {"Psu Bank": "PSU Bank", "It": "IT", "Fmcg": "FMCG", "Pvt Bank": "Pvt Bank", "Oil & Gas": "Oil & Gas",
            "Financial Services": "Fin Services", "Healthcare Index": "Healthcare", "Consumer Durables": "Cons Durables",
            "Financial Services 25/50": "Fin Svc 25/50", "Midsmall Healthcare": "MidSm Health",
            "Midsmall Financial Services": "MidSm Fin", "Midsmall It & Telecom": "MidSm IT",
            "Financial Services Ex-Bank": "Fin ex-Bank", "Bank": "Bank", "Reits & Realty": "REITs"}.get(n, n)


def gather(charts_list=None, watch=None) -> dict:
    out: dict = {"t": time.time()}
    # ---- NSE: every index with its own breadth
    doc = nse._get("/api/allIndices", 60)
    rows = (doc or {}).get("data") if isinstance(doc, dict) else None
    if rows:
        by = {r.get("index"): r for r in rows}
        out["indices"] = [(lab, _f(by[k].get("last")), _f(by[k].get("percentChange")))
                          for k, lab in BROAD if k in by]
        secs = []
        for r in rows:
            if (r.get("key") == "SECTORAL INDICES" or r.get("index") in ("NIFTY BANK", "NIFTY FINANCIAL SERVICES")) \
                    and r.get("index") not in ("NIFTY500 HEALTHCARE", "NIFTY FINANCIAL SERVICES 25/50"):
                p = _f(r.get("percentChange"))
                if p is not None:
                    secs.append((_short(r["index"]), p, int(_f(r.get("advances")) or 0), int(_f(r.get("declines")) or 0)))
        out["sectors"] = sorted(secs, key=lambda s: -s[1])
        wide = []                                    # broad-market indices with their own advances / declines
        for k, lab in WIDE:
            r = by.get(k)
            if r and _f(r.get("percentChange")) is not None:
                wide.append((lab, _f(r.get("percentChange")), int(_f(r.get("advances")) or 0),
                             int(_f(r.get("declines")) or 0)))
        out["wide"] = wide
        n5 = by.get("NIFTY 500")
        if n5:
            out["breadth500"] = (int(_f(n5.get("advances")) or 0), int(_f(n5.get("declines")) or 0),
                                 int(_f(n5.get("unchanged")) or 0))
        n50 = by.get("NIFTY 50")
        if n50:
            out["breadth50"] = (int(_f(n50.get("advances")) or 0), int(_f(n50.get("declines")) or 0))
            out["nifty_day"] = (_f(n50.get("open")), _f(n50.get("high")), _f(n50.get("low")), _f(n50.get("previousClose")))
    else:                                            # NSE unreachable: sectors from Yahoo
        qs = data.quotes([v.yahoo for v in symbols.SECTORS.values()] + [symbols.NIFTY.yahoo, symbols.BANKNIFTY.yahoo,
                                                                         symbols.VIX.yahoo])
        out["sectors"] = sorted([(_short(v.name), qs[v.yahoo].change_pct, 0, 0) for v in symbols.SECTORS.values()
                                 if v.yahoo in qs and qs[v.yahoo].change_pct is not None], key=lambda s: -s[1])
        out["indices"] = [(lab, qs[i.yahoo].price, qs[i.yahoo].change_pct) for i, lab in
                          ((symbols.NIFTY, "NIFTY 50"), (symbols.BANKNIFTY, "BANK NIFTY"), (symbols.VIX, "INDIA VIX"))
                          if i.yahoo in qs]
    # ---- every section on its own: one failing source never blanks the rest of the board
    try:
        gq = data.quotes([s for s, _ in GLOBAL] + [s for s, _, _ in CUES])
        out["global"] = [(lab, gq[s].price, gq[s].change_pct) for s, lab in GLOBAL if s in gq]
        out["cues"] = [(lab, grp, gq[s].price, gq[s].change_pct if gq[s].change_pct is None or abs(gq[s].change_pct) < 20
                        else None) for s, lab, grp in CUES if s in gq]   # Yahoo sometimes reports a broken % (US10Y -50%)
    except Exception as e:  # noqa: BLE001
        print("board cues:", repr(e), flush=True)
    charts = []
    for s, lab in (charts_list or CHARTS):           # today's 5-minute line + where yesterday closed
        try:
            ser = series(s)
            if ser:
                charts.append((lab, ser[0], ser[1], ser[2]))
        except Exception as e:  # noqa: BLE001
            print("board chart:", s, repr(e), flush=True)
    out["charts"] = charts
    if watch:
        try:
            wq = data.quotes([w["y"] for w in watch])
            out["watch"] = [(w["n"], wq[w["y"]].price, wq[w["y"]].change_pct) for w in watch if w["y"] in wq]
        except Exception as e:  # noqa: BLE001
            print("board watch:", repr(e), flush=True)
    for key, fn in (("gift", nse.gift_nifty), ("fii", nse.fii_dii)):
        try:
            v = fn()
            if v:
                out[key] = (v["price"], v["pct"]) if key == "gift" else v
        except Exception as e:  # noqa: BLE001
            print("board", key, repr(e), flush=True)
    try:
        from . import newsdesk
        its = newsdesk.market(14) or news.headlines("Sensex Nifty stock market today", 14)
        out["news"] = [(i.title, i.source, i.age) for i in its]
    except Exception:  # noqa: BLE001
        out["news"] = []
    return out


def series(s: str):
    """(5-minute closes for today [the last 24 h for round-the-clock markets], yesterday's close, % change) or None."""
    b = data.bars(s, "5m", "1d" if (s.startswith("^") or s.endswith(".NS") or s.endswith(".BO")) else "2d")
    if b and not (s.startswith("^") or s.endswith(".NS") or s.endswith(".BO")):
        b.c = b.c[-288:]
    q = data.quote(s)
    prev = None
    if q and q.price and q.change_pct is not None:
        prev = q.price / (1 + q.change_pct / 100)
    if b and len(b) > 1:
        return list(b.c), prev, (q.change_pct if q else None)
    return None


def gather_movers() -> dict:
    """Nifty 500 scan: top gainers / losers, and how many sit at 52-week highs / lows."""
    lst = symbols.nifty500()
    qs = data.quotes([s + ".NS" for s, _, _ in lst])
    mv = []
    hi52 = lo52 = 0
    for s, _, ind in lst:
        q = qs.get(s + ".NS")
        if not q or q.change_pct is None:
            continue
        mv.append((s, q.price, q.change_pct, ind))
        if q.high52 and q.price >= q.high52 * 0.997:
            hi52 += 1
        if q.low52 and q.price <= q.low52 * 1.003:
            lo52 += 1
    by = {r[0]: r for r in mv}
    n50 = [s for s, _, _ in (symbols.nifty50() or [])]
    miss = [s for s in n50 if s not in by]
    if miss:                                         # a Nifty 50 name outside the 500 list (rare)
        q2 = data.quotes([s + ".NS" for s in miss])
        for s in miss:
            q = q2.get(s + ".NS")
            if q and q.change_pct is not None:
                by[s] = (s, q.price, q.change_pct, "")
    tape = [(s, by[s][1], by[s][2]) for s in n50 if s in by]
    mv.sort(key=lambda r: -r[2])
    return {"gainers": mv[:8], "losers": mv[-8:][::-1], "hi52": hi52, "lo52": lo52, "n": len(mv), "mt": time.time(),
            "tape": tape}


def mood(d: dict) -> tuple[str, str, int]:
    """(word, one-line reason, -1/0/1) from Nifty move + breadth + sectors."""
    idx = dict((n, p) for n, _, p in d.get("indices", []))
    nifty = idx.get("NIFTY 50")
    adv, dec = (d.get("breadth500") or d.get("breadth_all") or (0, 0, 0))[:2]
    secs = d.get("sectors") or []
    up = sum(1 for s in secs if s[1] > 0)
    score = 0
    if nifty is not None:
        score += 1 if nifty > 0.3 else -1 if nifty < -0.3 else 0
    if adv + dec:
        r = adv / max(1, dec)
        score += 1 if r > 1.5 else -1 if r < 0.67 else 0
    if secs:
        score += 1 if up >= len(secs) * 0.7 else -1 if up <= len(secs) * 0.3 else 0
    word = "Bullish" if score >= 2 else "Bearish" if score <= -2 else "Mildly positive" if score == 1 else \
        "Mildly negative" if score == -1 else "Sideways"
    bits = []
    if adv + dec:
        bits.append(f"{adv} up vs {dec} down")
    if secs:
        bits.append(f"{up}/{len(secs)} sectors green")
    if nifty is not None:
        bits.append(f"Nifty {nifty:+.2f}%")
    return word, " · ".join(bits), (1 if score > 0 else -1 if score < 0 else 0)


def _chain(symbol: str) -> dict | None:
    """Nearest-expiry option chain summary: PCR, max pain, call / put OI walls, ATM IV, expiry dates."""
    ci = nse._get(f"/api/option-chain-contract-info?symbol={symbol}", 3600)
    exps = (ci or {}).get("expiryDates") or []
    if not exps:
        return None
    exp = exps[0]
    oc = nse._get(f"/api/option-chain-v3?type=Indices&symbol={symbol}&expiry={exp}", 170)
    rows = ((oc or {}).get("records") or {}).get("data") or []
    spot = _f(((oc or {}).get("records") or {}).get("underlyingValue"))
    if not rows or not spot:
        return None
    st, ce, pe, civ, piv = [], {}, {}, {}, {}
    for r in rows:
        k = _f((r.get("CE") or r.get("PE") or {}).get("strikePrice"))
        if k is None:
            continue
        st.append(k)
        c, p_ = r.get("CE") or {}, r.get("PE") or {}
        ce[k], pe[k] = _f(c.get("openInterest")) or 0, _f(p_.get("openInterest")) or 0
        civ[k], piv[k] = _f(c.get("impliedVolatility")) or 0, _f(p_.get("impliedVolatility")) or 0
    st = sorted(set(st))
    tc, tp = sum(ce.values()), sum(pe.values())
    pain = {x: sum(ce[k] * max(0, x - k) + pe[k] * max(0, k - x) for k in st) for x in st}
    atm = min(st, key=lambda k: abs(k - spot))
    ivs = [v for v in (civ.get(atm), piv.get(atm)) if v]
    above = [k for k in st if k >= spot] or st
    below = [k for k in st if k <= spot] or st
    return {"spot": spot, "expiry": exp, "next": exps[1] if len(exps) > 1 else None,
            "pcr": tp / tc if tc else None, "maxpain": min(pain, key=pain.get) if pain else None,
            "res": max(above, key=lambda k: ce[k]), "sup": max(below, key=lambda k: pe[k]),
            "iv": sum(ivs) / len(ivs) if ivs else None}


def gather_deriv() -> dict:
    """Option-chain summaries (NIFTY, BANKNIFTY), Nifty pivot levels and upcoming results. Every ~3 min."""
    out: dict = {"dt": time.time()}
    for sym in ("NIFTY", "BANKNIFTY"):
        try:
            out[sym] = _chain(sym)
        except Exception as e:  # noqa: BLE001
            print("board chain:", sym, repr(e), flush=True)
    b = data.bars("^NSEI", "1d", "10d")             # yesterday's bar -> classic pivot + CPR
    if b and len(b) >= 2:
        today = time.strftime("%Y-%m-%d", time.localtime(b.t[-1]))
        i = -2 if today == session.now().date().isoformat() else -1
        h, l, c = b.h[i], b.l[i], b.c[i]
        pv = (h + l + c) / 3
        bc = (h + l) / 2
        out["pivot"] = {"pdh": h, "pdl": l, "pdc": c, "p": pv, "r1": 2 * pv - l, "s1": 2 * pv - h,
                        "tc": 2 * pv - bc, "bc": bc}
    ev = nse._get("/api/event-calendar", 3600)
    if isinstance(ev, list):
        res = [e for e in ev if "result" in (e.get("purpose", "") + e.get("bm_desc", "")).lower()]
        out["events"] = [(e.get("symbol"), e.get("date"), e.get("purpose")) for e in (res or ev)]
        out["events_results"] = bool(res)
    return out


CACHE = Path.home() / "Library" / "Application Support" / "Friday" / "board_cache.json"


class Board:
    """Three slots fetched on their own clocks while the desk is open. The last good data is kept on disk, so the desk
    opens filled (marked stale) even before the first fetch, and a failed fetch never wipes what is showing."""

    def __init__(self):
        self.d: dict = {}
        self.m: dict = {}
        self.x: dict = {}
        self.stale = False
        self.charts = None          # desk settings: [(yahoo, label)] for the bottom-centre charts
        self.watch = None           # the watchlist, for the desk's WATCH tab
        self.flash_on, self.flash_pct, self.flash_speak = True, 0.3, True
        self.flashes: list = []     # (time, label, change since last refresh, % today)
        self._busy = self._mbusy = self._xbusy = False
        self._last = self._mlast = self._xlast = 0.0
        try:
            c = json.loads(CACHE.read_text(encoding="utf-8"))
            self.d, self.m, self.x = c.get("d") or {}, c.get("m") or {}, c.get("x") or {}
            self.stale = bool(self.d)
        except (OSError, ValueError):
            pass

    def refresh(self, force: bool = False):
        now = time.time()
        if not self._busy and (force or now - self._last > 60):
            self._busy, self._last = True, now
            threading.Thread(target=self._run, args=(lambda: gather(self.charts, self.watch), "d"), daemon=True).start()
        if not self._mbusy and (force or now - self._mlast > 120):
            self._mbusy, self._mlast = True, now
            threading.Thread(target=self._run, args=(gather_movers, "m"), daemon=True).start()
        if not self._xbusy and (force or now - self._xlast > 180):
            self._xbusy, self._xlast = True, now
            threading.Thread(target=self._run, args=(gather_deriv, "x"), daemon=True).start()

    def _flash_check(self, old: dict, new: dict):
        """Big moves between two refreshes (only while the desk is open: nothing runs otherwise)."""
        if not (self.flash_on and old and not self.stale):
            return
        def pcts(d):
            out = {lab: p for lab, _, p in d.get("indices") or [] if p is not None}
            out.update({c[0]: c[3] for c in d.get("charts") or [] if c[3] is not None})
            return out
        a, b = pcts(old), pcts(new)
        for lab, p in b.items():
            if lab in a and abs(p - a[lab]) >= (self.flash_pct * (8 if "VIX" in lab else 1)):
                self.flashes.append((time.time(), lab, p - a[lab], p))
        self.flashes = self.flashes[-6:]

    def _run(self, fn, slot):
        try:
            res = fn()
            if res:
                if slot == "d":
                    self._flash_check(self.d, res)
                    if not res.get("indices") and self.d.get("indices"):   # NSE down this round: keep the last good
                        res["indices"], res["sectors"], res["wide"] = self.d["indices"], self.d.get("sectors", []), self.d.get("wide", [])
                setattr(self, slot, res)
                if slot == "d":
                    self.stale = False
                self._save()
        except Exception as e:  # noqa: BLE001
            print("board:", slot, repr(e), flush=True)
        finally:
            if slot == "d":
                self._busy = False
            elif slot == "m":
                self._mbusy = False
            else:
                self._xbusy = False

    def _save(self):
        try:
            tmp = CACHE.with_suffix(".tmp")
            tmp.write_text(json.dumps({"d": self.d, "m": self.m, "x": self.x}, default=str))
            tmp.replace(CACHE)
        except (OSError, TypeError, ValueError) as e:
            print("board cache:", repr(e), flush=True)
