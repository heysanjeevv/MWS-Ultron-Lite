"""Fundamentals for NSE companies from the public company page on screener.in (allowed by its robots.txt).

One page per company, cached for 12 hours on this Mac. Parsed: top ratios (market cap, P/E, book value, dividend
yield, ROCE, ROE), quarterly results, yearly profit & loss, compounded growth, shareholding. Ultron's own research
note (valuation, growth, profitability, balance-sheet and ownership checks) is computed from these numbers in Python.
"""
from __future__ import annotations

import html as htmlmod
import json
import re
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from .settings import DATA_DIR

UA = "Mozilla/5.0 (Ultron personal market assistant)"
URL = "https://www.screener.in/company/{sym}/{kind}"
CACHE = DATA_DIR / "fund"
TTL = 12 * 3600


def _num(s) -> Optional[float]:
    if s is None:
        return None
    s = htmlmod.unescape(str(s)).replace(",", "").replace("%", "").replace("₹", "").strip()
    try:
        return float(s)
    except ValueError:
        return None


def _clean(s: str) -> str:
    return re.sub(r"\s+", " ", htmlmod.unescape(re.sub(r"<[^>]+>", " ", s))).strip()


def _fetch(sym: str) -> Optional[str]:
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{sym}.html"
    if p.exists() and time.time() - p.stat().st_mtime < TTL:
        return p.read_text(encoding="utf-8", errors="ignore")
    page = None
    for kind in ("consolidated/", ""):
        try:
            req = urllib.request.Request(URL.format(sym=sym, kind=kind), headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=12) as r:
                txt = r.read().decode("utf-8", errors="ignore")
        except Exception:
            continue
        # a consolidated page with no numbers (standalone-only company) -> try standalone
        if 'id="quarters"' in txt and re.search(r"<td class=\"[^\"]*\">\s*[\d,]+", txt):
            page = txt
            break
        page = page or txt
    if page:
        p.write_text(page, encoding="utf-8")
    elif p.exists():
        return p.read_text(encoding="utf-8", errors="ignore")
    return page


def _section(page: str, sid: str) -> str:
    i = page.find(f'id="{sid}"')
    if i < 0:
        return ""
    j = page.find("<section", i + 10)
    return page[i: j if j > 0 else i + 60000]


def _table(sec: str) -> tuple[list[str], dict[str, list[Optional[float]]]]:
    t = re.search(r"<table class=\"data-table.*?</table>", sec, re.S)
    if not t:
        return [], {}
    t = t.group(0)
    heads = [_clean(h) for h in re.findall(r"<th[^>]*>(.*?)</th>", t, re.S)][1:]
    rows = {}
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", t, re.S):
        tds = re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)
        if len(tds) < 2:
            continue
        name = _clean(tds[0]).replace("+", "").strip()
        if name and name not in rows:
            rows[name] = [_num(_clean(x)) for x in tds[1:]]
    return heads, rows


@dataclass
class Fund:
    symbol: str
    name: str = ""
    ratios: dict = field(default_factory=dict)
    q_heads: list = field(default_factory=list)
    quarters: dict = field(default_factory=dict)
    y_heads: list = field(default_factory=list)
    years: dict = field(default_factory=dict)
    growth: dict = field(default_factory=dict)       # {"Compounded Sales Growth": {"3 Years": 6, ...}}
    holding: dict = field(default_factory=dict)      # {"Promoters": [..], ...}
    h_heads: list = field(default_factory=list)
    about: str = ""
    key_points: str = ""
    pros: list = field(default_factory=list)
    cons: list = field(default_factory=list)
    unit: str = "Rs. Crores"

    def r(self, key) -> Optional[float]:
        return self.ratios.get(key)

    def q(self, row, i=-1):
        v = self.quarters.get(row) or []
        try:
            return v[i]
        except IndexError:
            return None


def get(sym: str) -> Optional[Fund]:
    page = _fetch(sym.upper())
    if not page or 'id="top-ratios"' not in page:
        return None
    f = Fund(sym.upper())
    m = re.search(r"<h1[^>]*>(.*?)</h1>", page, re.S)
    f.name = _clean(m.group(1)) if m else sym
    top = _section(page, "top-ratios")
    for li in re.findall(r"<li[^>]*>(.*?)</li>", top, re.S):
        nm = re.search(r'class="name">(.*?)</span>', li, re.S)
        nums = re.findall(r'class="number">([^<]*)</span>', li)
        if not nm:
            continue
        k = _clean(nm.group(1))
        if k == "High / Low" and len(nums) >= 2:
            f.ratios["High"], f.ratios["Low"] = _num(nums[0]), _num(nums[1])
        elif nums:
            f.ratios[k] = _num(nums[0])
    ab = re.search(r'class="[^"]*\babout\b[^"]*"[^>]*>(.*?)</div>', page, re.S)
    if ab:
        f.about = _clean(ab.group(1))[:700]
    i = page.find('<div class="title">Key Points</div>')
    if i >= 0:
        chunk = page[i + 35: i + 9000]
        for stop in ('<div class="title">', 'id="peers"', '<section'):
            j = chunk.find(stop)
            if j > 0:
                chunk = chunk[:j]
        chunk = re.sub(r"<(strong|b)>(.*?)</\1>", r"\2: ", chunk, flags=re.S)
        chunk = re.sub(r"</p>|<br\s*/?>|</li>", " ", chunk)
        txt = re.sub(r"\[\d+\]", "", _clean(chunk))
        txt = re.split(r"\bWebsite\b|\bMarket Cap\b", txt)[0]
        f.key_points = re.sub(r"\s+", " ", txt.replace("Read More", "").replace("::", ":")).strip()[:2000]
    f.q_heads, f.quarters = _table(_section(page, "quarters"))
    pl = _section(page, "profit-loss")
    f.y_heads, f.years = _table(pl)
    for tb in re.findall(r'<table class="ranges-table">(.*?)</table>', pl, re.S):
        title = re.search(r"<th[^>]*>(.*?)</th>", tb, re.S)
        if not title:
            continue
        d = {}
        for a, b in re.findall(r"<td>(.*?)</td>\s*<td>(.*?)</td>", tb, re.S):
            d[_clean(a).rstrip(":")] = _num(_clean(b))
        f.growth[_clean(title.group(1))] = d
    sh = _section(page, "shareholding")
    f.h_heads, f.holding = _table(sh)
    an = _section(page, "analysis")
    pros = re.search(r'class="pros".*?<ul>(.*?)</ul>', an, re.S)
    cons = re.search(r'class="cons".*?<ul>(.*?)</ul>', an, re.S)
    f.pros = [_clean(x) for x in re.findall(r"<li>(.*?)</li>", pros.group(1), re.S)] if pros else []
    f.cons = [_clean(x) for x in re.findall(r"<li>(.*?)</li>", cons.group(1), re.S)] if cons else []
    return f


def _yoy(vals: list) -> Optional[float]:
    if len(vals) >= 5 and vals[-1] is not None and vals[-5] not in (None, 0):
        return (vals[-1] / vals[-5] - 1) * 100 * (1 if vals[-5] > 0 else -1)
    return None


def _qoq(vals: list) -> Optional[float]:
    if len(vals) >= 2 and vals[-1] is not None and vals[-2] not in (None, 0):
        return (vals[-1] / vals[-2] - 1) * 100 * (1 if vals[-2] > 0 else -1)
    return None


def research(f: Fund) -> dict:
    """Ultron's checklist: each check is (area, verdict good|ok|weak, text)."""
    out = {"checks": [], "score": 0}
    pe, roe, roce = f.r("Stock P/E"), f.r("ROE"), f.r("ROCE")
    price, bv = f.r("Current Price"), f.r("Book Value")
    sales = f.quarters.get("Sales") or f.quarters.get("Revenue") or []
    profit = f.quarters.get("Net Profit") or []
    opm = f.quarters.get("OPM %") or f.quarters.get("Financing Margin %") or []
    sy, py = _yoy(sales), _yoy(profit)
    g = f.growth
    s3 = (g.get("Compounded Sales Growth") or {}).get("3 Years")
    p3 = (g.get("Compounded Profit Growth") or {}).get("3 Years")
    roe3 = (g.get("Return on Equity") or {}).get("3 Years")
    prom = [v for v in (f.holding.get("Promoters") or []) if v is not None]
    fii = [v for v in (f.holding.get("FIIs") or []) if v is not None]
    dii = [v for v in (f.holding.get("DIIs") or []) if v is not None]
    out.update(pe=pe, roe=roe, roce=roce, sales_yoy=sy, profit_yoy=py, sales_3y=s3, profit_3y=p3, roe_3y=roe3,
               pb=(price / bv if price and bv else None), opm=opm[-1] if opm else None,
               opm_prev=opm[-5] if len(opm) >= 5 else None, promoter=prom[-1] if prom else None,
               promoter_chg=(prom[-1] - prom[-5]) if len(prom) >= 5 else None, fii=fii[-1] if fii else None,
               fii_chg=(fii[-1] - fii[-5]) if len(fii) >= 5 else None, dii=dii[-1] if dii else None,
               last_q=f.q_heads[-1] if f.q_heads else "", mcap=f.r("Market Cap"), divy=f.r("Dividend Yield"))

    def add(area, v, txt):
        out["checks"].append((area, v, txt))
        out["score"] += {"good": 1, "ok": 0, "weak": -1}[v]
    if sy is not None:
        add("growth", "good" if sy >= 12 else "ok" if sy >= 0 else "weak", f"sales {sy:+.0f}% YoY")
    if py is not None:
        add("growth", "good" if py >= 15 else "ok" if py >= 0 else "weak", f"profit {py:+.0f}% YoY")
    bank = "Financing Margin %" in f.quarters
    out["bank"] = bank
    if bank and roe is not None:
        add("quality", "good" if roe >= 15 else "ok" if roe >= 11 else "weak", f"ROE {roe:.0f}% (bank)")
    else:
        best_r = roce if roce is not None else roe
        if best_r is not None:
            add("quality", "good" if best_r >= 18 else "ok" if best_r >= 11 else "weak",
                f"{'ROCE' if roce is not None else 'ROE'} {best_r:.0f}%")
    if out["opm"] is not None and out["opm_prev"] is not None and not bank:
        d = out["opm"] - out["opm_prev"]
        add("margins", "good" if d >= 1 else "ok" if d > -1.5 else "weak", f"operating margin {out['opm']:.0f}% ({d:+.1f} pts YoY)")
    if pe is not None:
        grow = p3 if p3 is not None else (py if py is not None else 0)
        peg = pe / grow if grow and grow > 0 else None
        out["peg"] = peg
        if pe <= 0:
            add("valuation", "weak", "loss-making (no P/E)")
        elif peg is not None:
            add("valuation", "good" if peg < 1.2 else "ok" if peg < 2.2 else "weak", f"P/E {pe:.0f}, PEG {peg:.1f}")
        else:
            add("valuation", "ok" if pe < 30 else "weak", f"P/E {pe:.0f}")
    if out["promoter"] is not None and out["promoter_chg"] is not None:
        c = out["promoter_chg"]
        add("ownership", "good" if c > 0.3 else "ok" if c > -1 else "weak", f"promoters {out['promoter']:.1f}% ({c:+.1f} pts in a year)")
    if out["fii_chg"] is not None:
        c = out["fii_chg"]
        add("ownership", "good" if c > 0.5 else "ok" if c > -1 else "weak", f"FIIs {out['fii']:.1f}% ({c:+.1f} pts in a year)")
    return out
