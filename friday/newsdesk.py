"""News that can be trusted (owner, 16 Dec): fetched fresh, dated, about the thing asked for, and checked against others.

Sources: the RSS feeds of Indian business papers (headline + their own summary), Google News for one company, and the
filings companies make with NSE. Every item carries how well it is supported:
  filing   the company told the exchange itself
  many     two or more different outlets report it
  one      a single report; she says so"""
from __future__ import annotations

import datetime as dt
import html
import re
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from email.utils import parsedate_to_datetime

from . import news as G
from . import nse

FEEDS = [("Economic Times", "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"),
         ("Mint", "https://www.livemint.com/rss/markets"),
         ("NDTV Profit", "https://feeds.feedburner.com/ndtvprofit-latest"),
         ("CNBC-TV18", "https://www.cnbctv18.com/commonfeeds/v1/cne/rss/market.xml"),
         ("BusinessLine", "https://www.thehindubusinessline.com/markets/feeder/default.rss"),
         ("Business Standard", "https://www.business-standard.com/rss/markets-106.rss")]
GOOD = re.compile(r"economic times|economictimes|mint|ndtv|cnbc|businessline|business line|business standard|moneycontrol|reuters|bloomberg|"
                  r"financial express|the hindu|times of india|business today|pti|press trust|ians|zee business|forbes|fortune india|"
                  r"india today|indian express|hindustan times|outlook business|investing\.com|upstox|et now|wsj|financial times|bbc", re.I)
JUNK = re.compile(r"share price (today )?live|share price\s*-|is it the right time|which .* best placed|live updates on|stock price, .*price|stock insights|bids offers|f&o quotes|forecast news|"
                  r"target tomorrow|multibagger|gmp\b.*(latest|tracker)|horoscope|stocks? to buy|buy or sell|hot stocks|price prediction|"
                  r"technical (analysis )?chart|share/stock price", re.I)
MARKET = re.compile(r"sensex|nifty|stock market|share market|markets?\b|d-street|dalal|fii|fpi|rbi|rupee|crude|fed\b|inflation|gdp|tariff|"
                    r"bond|rate (cut|hike)|selloff|sell-off|rally|bank stocks|it stocks|sebi|gold", re.I)
TTL = 120
_c: dict = {}
_lk = threading.Lock()
POOL = ThreadPoolExecutor(8)


@dataclass
class Story:
    title: str
    source: str
    ts: float                          # unix seconds it was published
    text: str = ""                     # the outlet's own summary
    link: str = ""
    also: list = field(default_factory=list)     # other outlets with the same story
    filing: bool = False

    @property
    def mins(self):
        return max(0, int((time.time() - self.ts) // 60))

    @property
    def age(self):
        m = self.mins
        return f"{m}m" if m < 60 else f"{m // 60}h" if m < 48 * 60 else f"{m // 1440}d"

    @property
    def status(self):
        return "filing" if self.filing else "many" if self.also else "one"

    def spoken_age(self, hi):
        m = self.mins
        if m < 60:
            return f"{max(1, m)} minute pehle" if hi else f"{max(1, m)} minutes ago"
        if m < 24 * 60:
            h = m // 60
            return f"{h} ghante pehle" if hi else f"{h} hour{'s' if h > 1 else ''} ago"
        d = m // 1440
        return f"{d} din pehle" if hi else f"{d} day{'s' if d > 1 else ''} ago"

    def badge(self, hi):
        return {"filing": "NSE filing", "many": (f"{1 + len(self.also)} jagah chhapi" if hi else f"{1 + len(self.also)} outlets report it"),
                "one": "ek hi report" if hi else "single report"}[self.status]

    def fact(self):
        return {"title": self.title, "summary": self.text[:260], "source": self.source, "age": self.age, "support": {
            "filing": "company filing on NSE", "many": "also in " + ", ".join(self.also[:3]), "one": "single report, not confirmed elsewhere"}[self.status]}


def outlet(s):
    """One paper, one name: "Livemint" backing up "Mint" is not a second source."""
    k = re.sub(r"[^a-z0-9]", "", s.lower())
    for rx, nm in (("mint", "Mint"), ("economictimes|etmarkets|etnow", "Economic Times"), ("cnbc", "CNBC-TV18"), ("ndtv", "NDTV Profit"),
                   ("businessline", "BusinessLine"), ("businessstandard", "Business Standard"), ("moneycontrol", "Moneycontrol"),
                   ("financialexpress", "Financial Express")):
        if re.search(rx, k):
            return nm
    return s


def clean(s):
    s = html.unescape(html.unescape(s or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>|[​﻿]|&?#39;", lambda m: "'" if "39" in m.group(0) else " ", s)).strip()


def parse(raw: bytes, src: str) -> list:
    """RSS items, also from feeds whose XML is slightly broken."""
    rows = []
    try:
        rows = [{k: i.findtext(k) or "" for k in ("title", "pubDate", "description", "link")} for i in ET.fromstring(raw).iter("item")]
    except ET.ParseError:
        t = raw.decode("utf-8", "replace")
        for b in re.findall(r"<item\b.*?</item>", t, re.S):
            g = lambda k: re.sub(r"^\s*<!\[CDATA\[|\]\]>\s*$", "", (re.search(rf"<{k}[^>]*>(.*?)</{k}>", b, re.S) or [0, ""])[1].strip())  # noqa: E731,B023
            rows.append({k: g(k) for k in ("title", "pubDate", "description", "link")})
    out = []
    for r in rows:
        try:
            d = parsedate_to_datetime(r["pubDate"].strip())
            ts = (d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)).timestamp()      # "-0000" means UTC, not local time
        except (TypeError, ValueError):
            continue                                  # no date = cannot say it is fresh
        if clean(r["title"]) and ts < time.time() + 900:
            out.append(Story(clean(r["title"]), src, ts, clean(r["description"])[:400], r["link"].strip()))
    return out


def _feed(src, url):
    with _lk:
        hit = _c.get(url)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": G.UA}), timeout=5) as r:
            out = parse(r.read(), src)
    except Exception as e:  # noqa: BLE001
        print("news feed:", src, type(e).__name__, flush=True)
        return hit[1] if hit else []
    with _lk:
        _c[url] = (time.time(), out)
    return out


def feeds() -> list:
    fs = [POOL.submit(_feed, s, u) for s, u in FEEDS]
    return [x for f in fs for x in f.result()]


_STOP = set("the a an of to in on for and or is are as at by with from its it his after over amid today share shares stock stocks price market "
            "markets why what how here live updates update says will be has have new up down rs india indian nifty sensex check details".split())


def _keys(t):
    return {w[:6] for w in re.findall(r"[a-z0-9]+", t.lower()) if len(w) > 2 and w not in _STOP}


def same(a, b):
    """Two headlines about the same event."""
    x, y = _keys(a), _keys(b)
    n = len(x & y)
    return n >= 3 and n / max(1, min(len(x), len(y))) >= .5


def merge(items: list) -> list:
    """One story per event, newest first kept, the other outlets noted."""
    out = []
    for s in sorted(items, key=lambda q: (not q.filing, not q.text, -q.ts)):
        for o in out:
            if same(s.title, o.title):
                if s.source != o.source and s.source not in o.also:
                    o.also.append(s.source)
                o.ts = max(o.ts, s.ts) if not o.filing else o.ts
                break
        else:
            out.append(s)
    return sorted(out, key=lambda q: -q.ts)


def _fresh(s):
    return Story(s.title, s.source, s.ts, s.text, s.link, [], s.filing)


def market(n=6, hours=14) -> list:
    """What moves the whole market now; stories several papers carry come first."""
    now = time.time()
    its = [_fresh(s) for s in feeds() if now - s.ts < hours * 3600 and not JUNK.search(s.title) and MARKET.search(s.title)]
    m = merge(its)
    m.sort(key=lambda s: -(len(s.also) * 2 + 5 * bool(re.search(r"sensex|nifty|stock market", s.title, re.I)) - 4 * bool(re.search(r"\bipo\b|debut|listing", s.title, re.I)) + bool(s.text) - s.mins / 120))
    return m[:n]


_SUFFIX = re.compile(r"\b(limited|ltd|industries|company|corporation|corp|india|enterprises|technologies|services|the|and|of|bank)\b\.?", re.I)


def names(inst) -> list:
    """The words a headline must contain to be about this company."""
    full = inst.name.strip()
    core = re.sub(r"\s+", " ", _SUFFIX.sub(" ", full)).strip(" &.")
    out = {full.lower()}
    if "bank" in full.lower():                                        # "ICICI" alone is also ICICI Direct's research notes
        out.add(full.lower())
    elif len(core) > 2:
        out.add(core.lower())
    if inst.nse and len(inst.nse) > 2:
        out.add(inst.nse.lower())
    return sorted(out, key=len, reverse=True)


_BROKER = re.compile(r"\b(icici|hdfc|axis|kotak|sbi|jm|iifl)\s*(direct|securities|sec\b|capital|mf|mutual)", re.I)


def about(inst, s) -> bool:
    t = " " + s.title.lower() + " "
    return any(re.search(r"(?<!\w)" + re.escape(x) + r"(?!\w)", t) for x in names(inst)) and not _BROKER.search(s.title)


_ROUTINE = re.compile(r"newspaper|trading window|certificate under|loss of (share )?certificate|duplicate|schedule of meet|esop|allotment of equity|"
                      r"analysts?/institutional|investor meet|compliance certificate|shareholders? meeting", re.I)


def filings(sym: str, days=7, n=3) -> list:
    """What the company itself told NSE in the last days, routine paperwork left out."""
    d = nse._get(f"/api/corporate-announcements?index=equities&symbol={urllib.request.quote(sym)}", 300)
    out = []
    for r in (d if isinstance(d, list) else [])[:40]:
        try:
            ts = dt.datetime.strptime(r["an_dt"], "%d-%b-%Y %H:%M:%S").replace(tzinfo=dt.timezone(dt.timedelta(hours=5, minutes=30))).timestamp()
        except (KeyError, TypeError, ValueError):
            continue
        txt = clean(r.get("attchmntText"))
        if time.time() - ts > days * 86400 or _ROUTINE.search(f"{r.get('desc')} {txt}"):
            continue
        m = re.search(r"'([^']{12,})'", txt)
        title = m.group(1) if m else re.sub(r"^.*?informed the exchange (?:about|regarding|that)\s*", "", txt, flags=re.I)
        gist = clean(r.get("voiceSummary"))
        if (len(title) < 25 or re.search(r"regulation 30|^a press release|^disclosure", title, re.I)) and gist:
            title = re.split(r"(?<=[a-z]{3}\.)\s", gist)[0]          # "Credit Rating" says nothing; NSE's own summary does
        out.append(Story((title or r.get("desc") or "")[:170], "NSE", ts, clean(r.get("voiceSummary") or txt)[:300], r.get("attchmntFile") or "", [], True))
    return out[:n]


def company(inst, n=5, hours=72) -> list:
    """Only stories that name the company, plus its own filings."""
    f1 = POOL.submit(feeds)
    f2 = POOL.submit(G.headlines, f'"{inst.name}"' + (" share" if inst.kind == "stock" else ""), 25)
    f3 = POOL.submit(filings, inst.nse) if inst.kind == "stock" and inst.nse else None
    now, its = time.time(), []
    its += [_fresh(s) for s in f1.result()]
    for g in f2.result():
        if g.age_min is not None and GOOD.search(g.source or ""):
            its.append(Story(clean(g.title), outlet(g.source), now - g.age_min * 60, "", g.link))
    its = [s for s in its if now - s.ts < hours * 3600 and not JUNK.search(s.title) and about(inst, s)]
    m = merge(its + (f3.result() if f3 else []))
    # about the company first; round-ups that only mention it ("Sensex slides…; Infosys among drags") last
    m.sort(key=lambda s: (bool(re.search(r"sensex|nifty|stock market|stocks? to|, others", s.title, re.I)), s.mins > 24 * 60, -s.ts))
    return m[:n]
