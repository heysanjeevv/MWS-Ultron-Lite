"""Turns what the user said ("reliance ka price", "sona kitna hai", "bank nifty", "निफ्टी") into instruments.

Sources: a hand-made alias table (indices, commodities, currencies, crypto, world markets, popular nicknames, in
English, Hinglish and Devanagari) plus NSE's official equity list (EQUITY_L.csv, public file, cached for a week)
so any listed company can be named by symbol or by name.
"""
from __future__ import annotations

import csv
import io
import os
import re
import threading
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

DATA_DIR = Path(os.getenv("FRIDAY_DATA", str(Path.home() / "Library/Application Support/Friday")))
EQ_URL = "https://nsearchives.nseindia.com/content/equities/EQUITY_L.csv"
N50_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty50list.csv"
N500_URL = "https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv"
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7)"


@dataclass(frozen=True)
class Inst:
    yahoo: str
    name: str
    kind: str          # index | stock | commodity | fx | crypto | world
    nse: str = ""      # NSE symbol for stocks / index name for indices

    @property
    def unit(self) -> str:
        if self.kind in ("stock",) or self.yahoo.endswith((".NS", ".BO")):
            return "₹"
        if self.kind == "fx":
            return "₹" if self.yahoo.endswith("INR=X") else ""
        if self.kind in ("commodity", "crypto"):
            return "$"
        return ""


def I(y, n, k, nse=""):
    return Inst(y, n, k, nse)


NIFTY = I("^NSEI", "Nifty 50", "index", "Nifty 50")
BANKNIFTY = I("^NSEBANK", "Bank Nifty", "index", "Nifty Bank")
SENSEX = I("^BSESN", "Sensex", "index")
VIX = I("^INDIAVIX", "India VIX", "index", "India VIX")
FINNIFTY = I("NIFTY_FIN_SERVICE.NS", "Fin Nifty", "index", "Nifty Financial Services")
MIDCAP = I("NIFTY_MIDCAP_100.NS", "Nifty Midcap 100", "index", "Nifty Midcap 100")
SMALLCAP = I("^CNXSC", "Nifty Smallcap 100", "index", "Nifty Smallcap 100")
GOLD = I("GC=F", "Gold", "commodity")
SILVER = I("SI=F", "Silver", "commodity")
CRUDE = I("CL=F", "Crude oil (WTI)", "commodity")
BRENT = I("BZ=F", "Brent crude", "commodity")
NATGAS = I("NG=F", "Natural gas", "commodity")
COPPER = I("HG=F", "Copper", "commodity")
USDINR = I("USDINR=X", "Dollar-Rupee", "fx")
EURINR = I("EURINR=X", "Euro-Rupee", "fx")
GBPINR = I("GBPINR=X", "Pound-Rupee", "fx")
DXY = I("DX-Y.NYB", "Dollar index", "fx")
BTC = I("BTC-USD", "Bitcoin", "crypto")
ETH = I("ETH-USD", "Ethereum", "crypto")
SPX = I("^GSPC", "S&P 500", "world")
NASDAQ = I("^IXIC", "Nasdaq", "world")
DOW = I("^DJI", "Dow Jones", "world")
NIKKEI = I("^N225", "Nikkei", "world")
HANGSENG = I("^HSI", "Hang Seng", "world")
FTSE = I("^FTSE", "FTSE 100", "world")
DAX = I("^GDAXI", "DAX", "world")
US10Y = I("^TNX", "US 10-year yield", "world")
GIFT = I("^NSEI", "Nifty 50", "index", "Nifty 50")

SECTORS = {
    "it": I("^CNXIT", "Nifty IT", "index", "Nifty IT"),
    "auto": I("^CNXAUTO", "Nifty Auto", "index", "Nifty Auto"),
    "pharma": I("^CNXPHARMA", "Nifty Pharma", "index", "Nifty Pharma"),
    "fmcg": I("^CNXFMCG", "Nifty FMCG", "index", "Nifty FMCG"),
    "metal": I("^CNXMETAL", "Nifty Metal", "index", "Nifty Metal"),
    "realty": I("^CNXREALTY", "Nifty Realty", "index", "Nifty Realty"),
    "energy": I("^CNXENERGY", "Nifty Energy", "index", "Nifty Energy"),
    "psu bank": I("^CNXPSUBANK", "Nifty PSU Bank", "index", "Nifty PSU Bank"),
    "media": I("^CNXMEDIA", "Nifty Media", "index", "Nifty Media"),
    "infra": I("^CNXINFRA", "Nifty Infra", "index", "Nifty Infra"),
    "bank": BANKNIFTY,
    "financial": FINNIFTY,
}

ALIASES: dict[str, Inst] = {
    # indices
    "nifty 50": NIFTY, "nifty50": NIFTY, "nifty fifty": NIFTY, "nifty": NIFTY, "nifti": NIFTY, "nifti 50": NIFTY,
    "निफ्टी": NIFTY, "निफ़्टी": NIFTY,
    "bank nifty": BANKNIFTY, "banknifty": BANKNIFTY, "nifty bank": BANKNIFTY, "bank nifti": BANKNIFTY,
    "बैंक निफ्टी": BANKNIFTY, "बैंकनिफ्टी": BANKNIFTY,
    "sensex": SENSEX, "sensecs": SENSEX, "sensax": SENSEX, "सेंसेक्स": SENSEX, "bse": SENSEX,
    "india vix": VIX, "vix": VIX, "विक्स": VIX,
    "fin nifty": FINNIFTY, "finnifty": FINNIFTY, "financial services": FINNIFTY,
    "midcap": MIDCAP, "mid cap": MIDCAP, "midcap 100": MIDCAP, "smallcap": SMALLCAP, "small cap": SMALLCAP,
    "nifty it": SECTORS["it"], "it index": SECTORS["it"], "nifty auto": SECTORS["auto"],
    "nifty pharma": SECTORS["pharma"], "nifty fmcg": SECTORS["fmcg"], "nifty metal": SECTORS["metal"],
    "nifty realty": SECTORS["realty"], "nifty energy": SECTORS["energy"], "psu bank": SECTORS["psu bank"],
    "nifty media": SECTORS["media"], "nifty infra": SECTORS["infra"],
    # commodities
    "gold": GOLD, "sona": GOLD, "sone": GOLD, "xauusd": GOLD, "xau": GOLD, "सोना": GOLD, "सोने": GOLD,
    "silver": SILVER, "chandi": SILVER, "chaandi": SILVER, "xagusd": SILVER, "चांदी": SILVER, "चाँदी": SILVER,
    "crude oil": CRUDE, "crude": CRUDE, "kachcha tel": CRUDE, "kacha tel": CRUDE, "oil price": CRUDE, "wti": CRUDE,
    "कच्चा तेल": CRUDE, "क्रूड": CRUDE, "brent": BRENT, "natural gas": NATGAS, "natgas": NATGAS, "copper": COPPER,
    # currency
    "dollar": USDINR, "usdinr": USDINR, "usd inr": USDINR, "rupee": USDINR, "rupaya": USDINR, "rupaye": USDINR,
    "डॉलर": USDINR, "रुपया": USDINR, "रुपये": USDINR, "euro": EURINR, "pound": GBPINR, "dollar index": DXY, "dxy": DXY,
    # crypto
    "bitcoin": BTC, "btc": BTC, "बिटकॉइन": BTC, "ethereum": ETH, "eth": ETH,
    # world
    "s&p 500": SPX, "s&p": SPX, "s and p": SPX, "sp500": SPX, "nasdaq": NASDAQ, "dow jones": DOW, "dow": DOW,
    "nikkei": NIKKEI, "japan": NIKKEI, "hang seng": HANGSENG, "hong kong": HANGSENG, "ftse": FTSE, "dax": DAX,
    "bond yield": US10Y, "us yield": US10Y, "10 year": US10Y,
}

# popular names that the company list alone would not catch
NICK = {
    "reliance": "RELIANCE", "ril": "RELIANCE", "रिलायंस": "RELIANCE", "tcs": "TCS", "infosys": "INFY", "infy": "INFY",
    "इंफोसिस": "INFY", "hdfc bank": "HDFCBANK", "hdfc": "HDFCBANK", "icici bank": "ICICIBANK", "icici": "ICICIBANK",
    "sbi": "SBIN", "state bank": "SBIN", "एसबीआई": "SBIN", "airtel": "BHARTIARTL", "bharti airtel": "BHARTIARTL",
    "itc": "ITC", "l&t": "LT", "l and t": "LT", "larsen": "LT", "kotak": "KOTAKBANK", "kotak bank": "KOTAKBANK",
    "axis bank": "AXISBANK", "axis": "AXISBANK", "maruti": "MARUTI", "maruti suzuki": "MARUTI",
    "tata motors": "TMPV", "tata steel": "TATASTEEL", "tata power": "TATAPOWER", "tata consumer": "TATACONSUM",
    "tata elxsi": "TATAELXSI", "tata chemicals": "TATACHEM", "tata comm": "TATACOMM", "titan": "TITAN",
    "wipro": "WIPRO", "hcl": "HCLTECH", "hcl tech": "HCLTECH", "tech mahindra": "TECHM", "m&m": "M&M",
    "mahindra": "M&M", "bajaj finance": "BAJFINANCE", "bajaj finserv": "BAJAJFINSV", "bajaj auto": "BAJAJ-AUTO",
    "adani enterprises": "ADANIENT", "adani": "ADANIENT", "adani ports": "ADANIPORTS", "adani green": "ADANIGREEN",
    "adani power": "ADANIPOWER", "asian paints": "ASIANPAINT", "sun pharma": "SUNPHARMA", "dr reddy": "DRREDDY",
    "cipla": "CIPLA", "nestle": "NESTLEIND", "hindustan unilever": "HINDUNILVR", "hul": "HINDUNILVR",
    "ultratech": "ULTRACEMCO", "power grid": "POWERGRID", "ntpc": "NTPC", "ongc": "ONGC", "coal india": "COALINDIA",
    "jsw steel": "JSWSTEEL", "hindalco": "HINDALCO", "vedanta": "VEDL", "zomato": "ETERNAL", "eternal": "ETERNAL",
    "swiggy": "SWIGGY", "paytm": "PAYTM", "nykaa": "NYKAA", "irctc": "IRCTC", "irfc": "IRFC", "rvnl": "RVNL",
    "hal": "HAL", "bel": "BEL", "bhel": "BHEL", "idea": "IDEA", "vodafone": "IDEA", "vodafone idea": "IDEA",
    "yes bank": "YESBANK", "suzlon": "SUZLON", "jio financial": "JIOFIN", "jio": "JIOFIN", "lic": "LICI",
    "dmart": "DMART", "avenue supermarts": "DMART", "trent": "TRENT", "eicher": "EICHERMOT", "hero": "HEROMOTOCO",
    "hero motocorp": "HEROMOTOCO", "tvs": "TVSMOTOR", "pnb": "PNB", "bank of baroda": "BANKBARODA", "bob": "BANKBARODA",
    "indusind": "INDUSINDBK", "shriram finance": "SHRIRAMFIN", "grasim": "GRASIM", "britannia": "BRITANNIA",
    "apollo hospitals": "APOLLOHOSP", "apollo": "APOLLOHOSP", "divis": "DIVISLAB", "bpcl": "BPCL", "ioc": "IOC",
    "indigo": "INDIGO", "interglobe": "INDIGO", "dixon": "DIXON", "polycab": "POLYCAB", "mazagon": "MAZDOCK",
    "cochin shipyard": "COCHINSHIP", "zydus": "ZYDUSLIFE", "lupin": "LUPIN", "pidilite": "PIDILITIND",
    "havells": "HAVELLS", "dabur": "DABUR", "godrej consumer": "GODREJCP", "siemens": "SIEMENS", "abb": "ABB",
    "tata": "TMPV", "hdfc life": "HDFCLIFE", "sbi life": "SBILIFE", "sbi card": "SBICARD", "mrf": "MRF",
}

GENERIC = {"the", "and", "ltd", "limited", "india", "indian", "bank", "national", "state", "new", "great", "first",
           "global", "united", "general", "power", "steel", "capital", "finance", "industries", "tech", "life",
           "energy", "auto", "motors", "infra", "home", "gold", "silver", "star", "sun", "jain", "shree", "sri",
           "share", "price", "market", "today", "kya", "hai", "aaj", "kal", "bhai", "ka", "ki", "ke", "chart", "news",
           "level", "levels", "support", "resistance", "nifty", "sensex", "stock", "stocks", "kaisa", "kaise", "batao",
           "abhi", "kitna", "kitne", "upar", "niche", "gaya", "raha", "rha", "rahi", "update", "best", "top", "good",
           "aur", "bata", "dikhao", "karo", "kro", "please", "friday", "hello", "hey", "what", "how", "is", "are",
           "trend", "buy", "sell", "long", "short", "time", "open", "close", "high", "low", "max", "min", "one",
           "all", "any", "asian", "pharma", "metal", "media", "realty", "hindustan", "bharat", "tata", "adani",
           "bajaj", "mahindra", "godrej", "birla", "jindal", "reliance", "hdfc", "icici", "kotak", "axis"}

_eq_lock = threading.Lock()
_eq: Optional[dict] = None         # symbol -> company name
_n50: Optional[list] = None
_n500: Optional[list] = None


def _fetch(url: str, path: Path, max_age_days: float = 7) -> Optional[str]:
    try:
        if path.exists() and time.time() - path.stat().st_mtime < max_age_days * 86400:
            return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        pass
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "*/*"})
        with urllib.request.urlopen(req, timeout=15) as r:
            txt = r.read().decode("utf-8", errors="ignore")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(txt, encoding="utf-8")
        return txt
    except Exception:
        return path.read_text(encoding="utf-8", errors="ignore") if path.exists() else None


def equities() -> dict:
    global _eq
    with _eq_lock:
        if _eq is None:
            txt = _fetch(EQ_URL, DATA_DIR / "nse" / "EQUITY_L.csv") or ""
            d = {}
            for row in csv.DictReader(io.StringIO(txt)):
                row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
                if row.get("SYMBOL"):
                    d[row["SYMBOL"]] = row.get("NAME OF COMPANY", row["SYMBOL"])
            _eq = d
        return _eq


def _index_list(url, name) -> list[tuple[str, str, str]]:
    txt = _fetch(url, DATA_DIR / "nse" / name) or ""
    out = []
    for row in csv.DictReader(io.StringIO(txt)):
        row = {k.strip(): (v or "").strip() for k, v in row.items() if k}
        if row.get("Symbol"):
            out.append((row["Symbol"], row.get("Company Name", ""), row.get("Industry", "")))
    return out


def nifty50() -> list[tuple[str, str, str]]:
    global _n50
    if _n50 is None:
        _n50 = _index_list(N50_URL, "nifty50.csv")
    return _n50


def nifty500() -> list[tuple[str, str, str]]:
    global _n500
    if _n500 is None:
        _n500 = _index_list(N500_URL, "nifty500.csv")
    return _n500


def stock(sym: str, label: str = "") -> Inst:
    sym = sym.upper()
    name = equities().get(sym, "") or sym
    name = re.sub(r"\s+(Limited|Ltd\.?)$", "", name, flags=re.I)
    if name.isupper() and len(name) > 4:
        name = name.title()
    if len(name) > 22:
        name = label.title() if label and label.isascii() and len(label) > 3 else sym.title() if len(sym) > 5 else sym
    return Inst(sym + ".NS", name, "stock", sym)


_name_idx: Optional[dict] = None
_words: Optional[set] = None


def _english_words() -> set:
    global _words
    if _words is None:
        try:
            _words = {w.strip().lower() for w in open("/usr/share/dict/words", encoding="utf-8", errors="ignore")
                      if 2 < len(w.strip()) < 9}
        except OSError:
            _words = set()
    return _words


def _names() -> dict:
    """'tata motors' / 'infosys' -> symbol, from company names (first one or two words, when unique)."""
    global _name_idx
    if _name_idx is None:
        one, two = {}, {}
        for sym, name in equities().items():
            ws = re.findall(r"[a-z0-9&]+", name.lower())
            ws = [w for w in ws if w not in ("the",)]
            if not ws:
                continue
            if len(ws[0]) >= 4 and ws[0] not in GENERIC:
                one.setdefault(ws[0], []).append(sym)
            if len(ws) >= 2:
                two.setdefault(ws[0] + " " + ws[1], []).append(sym)
        idx = {k: v[0] for k, v in one.items() if len(v) == 1}
        idx.update({k: v[0] for k, v in two.items() if len(v) == 1 and k.split()[1] not in ("limited", "ltd")})
        _name_idx = idx
    return _name_idx


def norm(text: str) -> str:
    t = text.lower().replace("’", "'")
    t = re.sub(r"[?!.,;:\"()\[\]{}]", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def find(text: str, limit: int = 6) -> list[Inst]:
    """Every instrument named in the text, in the order spoken."""
    t = " " + norm(text) + " "
    hits: list[tuple[int, Inst]] = []
    taken = [False] * len(t)

    def claim(i, j):
        if any(taken[i:j]):
            return False
        for k in range(i, j):
            taken[k] = True
        return True

    def scan(table, make):
        for key in sorted(table, key=len, reverse=True):
            pat = r"(?<![\w&])" + re.escape(key) + r"(?![\w&])"
            for m in re.finditer(pat, t):
                if claim(m.start(), m.end()):
                    hits.append((m.start(), make(table[key], key)))

    # sector words only count as a sector when said with "sector"/"index"
    for key, inst in SECTORS.items():
        for m in re.finditer(r"(?<!\w)" + re.escape(key) + r"\s+(sector|index|stocks|shares)(?!\w)", t):
            if claim(m.start(), m.end()):
                hits.append((m.start(), inst))
    scan(ALIASES, lambda v, k: v)
    scan(NICK, lambda v, k: stock(v, k))
    eq = equities()
    names = _names()
    two = {k: v for k, v in names.items() if " " in k}
    scan(two, lambda v, k: stock(v, k))
    words = _english_words()
    for m in re.finditer(r"[a-z0-9&\-]+", t):
        w = m.group(0)
        if any(taken[m.start():m.end()]) or w in GENERIC or len(w) < 3:
            continue
        sym = w.upper()
        if sym in eq and (w not in words or len(w) <= 3 and w in ("itc", "lic", "hal", "bel")):
            if claim(m.start(), m.end()):
                hits.append((m.start(), stock(sym)))
        elif w in names and w not in words:
            if claim(m.start(), m.end()):
                hits.append((m.start(), stock(names[w])))
    hits.sort(key=lambda x: x[0])
    out, seen = [], set()
    for _, inst in hits:
        if inst.yahoo not in seen:
            seen.add(inst.yahoo)
            out.append(inst)
    return out[:limit]
