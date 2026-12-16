"""The facts behind an explanation, and the check that nothing else got into it (owner, 16 Dec: "everything data fact ho").

gather()  everything known about the market or one stock right now, each with its source and time
agree()   the same price from two independent sources
Checker   reads each sentence before it is spoken: a figure that is not in the facts, or the wrong direction, drops it"""
from __future__ import annotations

import json
import re
import time
from concurrent.futures import ThreadPoolExecutor

from . import data, newsdesk, nse, session

POOL = ThreadPoolExecutor(8)
NSE_NAME = {"^NSEI": "NIFTY 50", "^NSEBANK": "NIFTY BANK", "^CNXIT": "NIFTY IT", "^CNXAUTO": "NIFTY AUTO", "^CNXPHARMA": "NIFTY PHARMA",
            "^CNXFMCG": "NIFTY FMCG", "^CNXMETAL": "NIFTY METAL", "^CNXREALTY": "NIFTY REALTY", "^CNXENERGY": "NIFTY ENERGY",
            "^CNXPSUBANK": "NIFTY PSU BANK", "^CNXMEDIA": "NIFTY MEDIA", "^INDIAVIX": "INDIA VIX"}


def _f(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


def r2(v):
    return None if v is None else round(v, 2)


def contribution(index="NIFTY 50") -> list:
    """[(company, points added to / taken from the index, % move)], NSE's own arithmetic, largest effect first."""
    out = {}
    for flag in (0, 1):
        d = nse._get("/api/NextApi/apiClient/indexTrackerApi?functionName=getContributionData&&index="
                     f"{index.replace(' ', '%20')}&noofrecords=0&flag={flag}", 60)
        for r in (d or {}).get("data") or []:
            if _f(r.get("changePoints")) is not None:
                out[r["icSymbol"]] = (re.sub(r"\s*(Ltd\.?|Limited)$", "", r.get("icSecurity") or r["icSymbol"]), _f(r["changePoints"]), _f(r.get("changePer")))
    return sorted(out.values(), key=lambda r: -abs(r[1]))


def indices() -> dict:
    d = nse._get("/api/allIndices", 45) or {}
    rows = {r.get("index"): r for r in d.get("data") or []}
    return {"at": d.get("timestamp"), "rows": rows}


def agree(yahoo: str):
    """(price, % change, note): NSE's figure when there is one, and whether Yahoo says the same."""
    q = data.quote(yahoo)
    r = indices()["rows"].get(NSE_NAME.get(yahoo, ""))
    n, np = (_f(r.get("last")), _f(r.get("percentChange"))) if r else (None, None)
    if n and q and q.price:
        gap = abs(n - q.price) / n * 100
        return n, np, "NSE and Yahoo agree" if gap < .15 else f"NSE {n:,.2f}, Yahoo {q.price:,.2f}: NSE used"
    if n:
        return n, np, "NSE"
    return (q.price, q.change_pct, "Yahoo") if q else (None, None, "")


def _market() -> dict:
    ix = indices()
    R = ix["rows"]
    out = {"as_of": ix["at"] or session.now().strftime("%d-%b-%Y %H:%M"), "session": session.state()}

    def row(k):
        r = R.get(k)
        return r and {"last": _f(r.get("last")), "chg_points": _f(r.get("variation")), "chg_pct": _f(r.get("percentChange")), "open": _f(r.get("open")),
                      "high": _f(r.get("high")), "low": _f(r.get("low")), "prev_close": _f(r.get("previousClose")), "pe": _f(r.get("pe")),
                      "chg_30d_pct": _f(r.get("perChange30d")), "chg_1y_pct": _f(r.get("perChange365d"))}
    out["indices"] = {k: row(k) for k in ("NIFTY 50", "NIFTY BANK", "NIFTY MIDCAP 100", "NIFTY SMALLCAP 100", "INDIA VIX") if R.get(k)}
    for k in ("NIFTY 50", "NIFTY 500"):
        if R.get(k):
            out.setdefault("stocks_up_down", {})[k] = {"up": int(_f(R[k].get("advances")) or 0), "down": int(_f(R[k].get("declines")) or 0)}
    sec = sorted([(r["index"], _f(r.get("percentChange"))) for r in R.values() if r.get("key") == "SECTORAL INDICES" and _f(r.get("percentChange")) is not None],
                 key=lambda s: -s[1])
    out["sectors_best"], out["sectors_worst"] = sec[:3], sec[-3:][::-1]
    return out


def _options():
    from . import extras as X
    c = X.chain("NIFTY")
    return c and {"expiry": c["expiry"], "pcr": r2(c["pcr"]), "max_pain": c["maxpain"], "most_calls_sold_at": c["res"][0], "most_puts_sold_at": c["sup"][0]}


def _world():
    q = data.quotes(["^GSPC", "^IXIC", "ES=F", "^N225", "^HSI", "GC=F", "CL=F", "USDINR=X"])
    nm = {"^GSPC": "S&P 500 (last US session)", "^IXIC": "Nasdaq (last US session)", "ES=F": "S&P futures now", "^N225": "Nikkei", "^HSI": "Hang Seng",
          "GC=F": "Gold $", "CL=F": "WTI crude $", "USDINR=X": "Rupees per dollar"}
    return {nm[k]: {"last": r2(v.price), "chg_pct": r2(v.change_pct)} for k, v in q.items()}


def _stock(inst):
    from . import analysis, extras as X, fundamentals as F, symbols
    q = data.quote(inst.yahoo, inst.name)
    r = analysis.analyse(inst.yahoo, inst.name)
    o = {"name": inst.name}
    if q:
        o["price"] = {"last": r2(q.price), "chg_pct": r2(q.change_pct), "prev_close": r2(q.prev_close), "day_high": r2(q.day_high), "day_low": r2(q.day_low),
                      "high_52w": r2(q.high52), "low_52w": r2(q.low52)}
    if r:
        o["chart"] = {"trend": r.trend, "rsi": r2(r.rsi), "support": [r2(x) for x in r.support[:2]], "resistance": [r2(x) for x in r.resistance[:2]],
                      "avg_200_day": r2(r.ema200), "return_1m_pct": r2(r.ret_1m), "return_1y_pct": r2(r.ret_1y),
                      # a half-finished day always looks "light" next to full days: said only once the day is done
                      "volume_vs_20day_average": None if session.state() == "open" else r2(r.vol_ratio), "usual_daily_move": r2(r.atr)}
        p = r.price
        o["chart"]["distance_points"] = {"to_support": r2(p - r.support[0]) if r.support else None, "to_resistance": r2(r.resistance[0] - p) if r.resistance else None}
    if inst.kind == "stock":
        sym = inst.nse or inst.yahoo.replace(".NS", "")
        try:
            f = F.get(sym)
            R = F.research(f) if f else {}
            o["company"] = {k: r2(v) if isinstance(v, float) else v for k, v in R.items() if k in (
                "mcap", "pe", "pb", "roe", "roce", "divy", "promoter", "sales_yoy", "profit_yoy", "sales_3y", "profit_3y", "last_q", "opm", "debt_eq", "peg")
                and v is not None}
            if f and f.about:
                o["what_it_does"] = f.about[:350]
        except Exception as e:  # noqa: BLE001
            print("evidence company:", repr(e)[:100], flush=True)
        try:
            ev = X.next_event(sym)
            if ev:
                o["next_board_meeting"] = {"date": ev[0], "for": ev[1]}
            ind = next((x[2] for x in symbols.nifty500() if x[0] == sym), "")
            if ind:
                o["industry"] = ind
        except Exception as e:  # noqa: BLE001
            print("evidence event:", repr(e)[:100], flush=True)
    return o


def gather(inst=None, light=False) -> dict:
    """Everything needed to explain the market (inst None) or one instrument. Parts that fail are simply absent."""
    jobs = {"market": POOL.submit(_market), "fii_dii": POOL.submit(nse.fii_dii), "world": POOL.submit(_world)}
    if not light:
        jobs["nifty_options"] = POOL.submit(_options)
    jobs["movers"] = POOL.submit(contribution, "NIFTY BANK" if inst is not None and inst.yahoo == "^NSEBANK" else "NIFTY 50")
    single = inst is not None and inst.yahoo not in ("^NSEI", "^NSEBANK", "^BSESN")
    if inst is not None:
        jobs["asked"] = POOL.submit(_stock, inst)
        jobs["check"] = POOL.submit(agree, inst.yahoo)
    jobs["news"] = POOL.submit(newsdesk.company if single else newsdesk.market, *([inst] if single else []))
    if single:
        jobs["market_news"] = POOL.submit(newsdesk.market, 3)
    got, end = {}, time.time() + 6
    for k, f in jobs.items():
        try:
            got[k] = f.result(timeout=max(.1, end - time.time()))
        except Exception as e:  # noqa: BLE001
            print("evidence:", k, repr(e)[:100], flush=True)
    return got


def facts(g: dict) -> dict:
    """The same, as plain data for the AI."""
    o = {k: v for k, v in g.items() if k in ("market", "world", "nifty_options", "asked") and v}
    if g.get("fii_dii"):
        d = g["fii_dii"]
        o["fii_dii_net_crore"] = {"date": d.get("date"), "fii_net": d.get("fii"), "dii_net": d.get("dii"), "note": "last published day, not today's trades"
                                  if d.get("date") != session.now().strftime("%d-%b-%Y") else "today"}
    if g.get("movers"):
        mv = g["movers"]
        dn = [x for x in mv if x[1] < 0]
        o["index_points_together"] = {f"{a[0]} + {b[0]}": r2(a[1] + b[1]) for i, a in enumerate(dn[:5]) for b in dn[i + 1:5]}
        o["index_points_together"]["top 3 fallers"] = r2(sum(x[1] for x in dn[:3]))
        o["index_points_by_stock"] = {"pulled_down": [{"stock": n, "points": r2(p), "chg_pct": r2(c)} for n, p, c in mv if p < 0][:5],
                                      "pushed_up": [{"stock": n, "points": r2(p), "chg_pct": r2(c)} for n, p, c in mv if p > 0][:4]}
    for k in ("news", "market_news"):
        if g.get(k):
            o[k] = [s.fact() for s in g[k]]
    if g.get("check") and g["check"][2]:
        o["price_check"] = g["check"][2]
    return o


# ------------------------------------------------------------------ nothing unproven is spoken
_NUM = re.compile(r"(?<![\w.])([+\-−]?)(?:₹|\$|Rs\.?\s*)?(\d{1,3}(?:,\d{2,3})+|\d+)(\.\d+)?(?![\d])\s*(%|percent|per cent|lakh crore|trillion|billion|crore|lakh|points?)?", re.I)
_UP = re.compile(r"\b(up|upar|rose|rise|risen|gained|gains?|higher|jump\w*|climb\w*|badha|badhi|badhe|chadha|chadhe|chadhi|tezi|added|joda|jode)\b", re.I)
_DN = re.compile(r"\b(down|neeche|niche|fell|fall|fallen|lost|lower|slip\w*|drop\w*|declin\w*|gira|giri|gire|girawat|toota|ghata|ghati|ghate|dragged|kheencha)\b", re.I)
KNOWN = {1, 14, 20, 30, 50, 70, 100, 200, 52, 500, 250, 365, 9.15, 3.3}        # RSI bounds, averages, index names, 52 weeks


_SIGNED = re.compile(r"chg|points$|return_|yoy|_net|^sectors_")


def _walk(o, out, signed=None, key=""):
    if isinstance(o, bool) or o is None:
        return
    if isinstance(o, (int, float)):
        out.append(float(o))
        if signed is not None and _SIGNED.search(key):
            signed.add(float(o))
    elif isinstance(o, str):
        for m in _NUM.finditer(o):
            v = float((m[2] + (m[3] or "")).replace(",", ""))
            out.append(-v if m[1] in ("-", "−") else v)
    elif isinstance(o, dict):
        for k, v in o.items():
            _walk(str(k), out)
            _walk(v, out, signed, str(k))
    elif isinstance(o, (list, tuple, set)):
        for v in o:
            _walk(v, out, signed, key)


_BACKSTAGE = re.compile(r"source links?|tool output|search results? (?:also |ke |ended|told|asked)|\bCONTEXT\b|system prompt|instruction (?:tha|to (?:add|include|put))", re.I)


class Checker:
    def __init__(self, *known, strict=True):
        self.vals, self.strict, self.dropped, self.signed, self.web = [], strict, [], set(), False
        for k in known:
            _walk(k, self.vals, self.signed)

    def learn(self, text):
        """What a web search found: its figures may be said too."""
        _walk(text, self.vals)
        self.web = True

    def _find(self, v, dec, unit):
        """The facts this spoken figure can stand for, rounding allowed."""
        mult = {"lakh crore": 1e5, "lakh": 1e5, "crore": 1.0}.get(unit, 1.0)
        hits = []
        for a in self.vals:
            b = abs(a)
            for w in ({v, v * mult} if mult != 1 else {v}):
                if abs(b - w) < 1e-9 or abs(round(b, dec) - w) < 1e-9 or (b >= 20 and abs(b - w) / b <= (.005 if w >= 100 and w % 10 == 0 else .0012)) \
                        or (unit == "crore" and w and abs(b / 100 - w) / w < .005) or (mult != 1 and b >= 1000 and abs(b - w) / b < .02):
                    hits.append(a)
        return hits

    def why(self):
        return "; ".join(f"{a} in “{b[:70]}”" for a, b in self.dropped)

    def ok(self, s: str) -> bool:
        if _BACKSTAGE.search(s):
            return False                                      # about the tools, not about the answer
        if not self.strict and not re.search(r"nifty|sensex|vix|\bfii|\bdii|pcr|crude|gold|rupee|share|stock|market|index|\baaj\b|today|abhi\b", s, re.I):
            return True                                       # teaching a concept: examples may use any figure
        if not self.strict and re.search(r"\b(jaise|jaisa|example|suppose|imagine|maan lijiye|for instance|usually|aam ?taur)\b", s, re.I) \
                and not re.search(r"\b(aaj|abhi|today|now|currently)\b", s, re.I):
            return True
        for m in _NUM.finditer(s):
            v, dec, unit = float((m[2] + (m[3] or "")).replace(",", "")), len(m[3] or ".") - 1, (m[4] or "").lower()
            pct = unit in ("%", "percent", "per cent")
            if not self.strict and not unit and not dec and 1800 <= v <= 2100 and "," not in m[2]:
                continue                                      # a year
            if (v in KNOWN and not pct) or (v <= 12 and not dec and not pct and unit in ("", "point", "points") and "," not in m[2]):
                continue                                      # "do din", "3 wajah"
            hits = self._find(v, dec, unit)
            if not hits:
                self.dropped.append((m.group(0).strip(), s))
                return False
            if pct or unit.startswith("point"):
                clause = re.split(r"[,;:]| aur | and | while | jabki ", s[m.end():])[0]
                near = " ".join(re.findall(r"[\w']+", re.split(r"[,;:]", s[:m.start()])[-1])[-3:]) + " | " + " ".join(re.findall(r"[\w']+", clause)[:3])
                up, dn = bool(_UP.search(near)), bool(_DN.search(near))
                wrong = up != dn and ((up and all(h < 0 for h in hits)) or (dn and all(h > 0 and h in self.signed for h in hits)))
                if wrong:
                    self.dropped.append(("direction " + m.group(0).strip(), s))
                    return False
        return True


_ABBR = re.compile(r"(?:\b(?:Ltd|Rs|vs|No|Mr|Dr|Ms|St|approx|etc|Inc|Co|Corp|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)|\b[A-Z](?:\.[A-Z])*)\.$")


def sentences(txt: str, final=False):
    """(finished sentences, the unfinished rest)."""
    out, at = [], 0
    for m in re.finditer(r"[.!?।][\"')]*\s+|\n+", txt):
        s = txt[at:m.end()].strip()
        if _ABBR.search(s):
            continue
        if s:
            out.append(s)
        at = m.end()
    rest = txt[at:]
    if final and rest.strip():
        out.append(rest.strip())
        rest = ""
    return out, rest


def dumps(o):
    return json.dumps(o, ensure_ascii=False, default=str)
