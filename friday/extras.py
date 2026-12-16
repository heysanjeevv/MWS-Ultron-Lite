"""More answers and tools: option chain, intraday view, results / events, smart alerts, Excel export, routines,
and the market context the AI brain gets for open questions."""
from __future__ import annotations

import csv
import datetime as dt
import re
import subprocess
import time
from pathlib import Path
from typing import Optional

from . import data, nse, session, symbols
from .briefing import _col, _cr
from .lang import indian, pct, px

UP_W, DOWN_W = "up", "down"


def L(hi, en, hn):
    return hn if hi else en


def _f(v):
    try:
        return float(str(v).replace(",", ""))
    except (TypeError, ValueError):
        return None


# ============================================================== option chain
def chain(symbol: str, equity: bool = False) -> Optional[dict]:
    """Nearest-expiry chain summary for an index (NIFTY, BANKNIFTY, FINNIFTY...) or an F&O stock."""
    kind = "Equity" if equity else "Indices"
    ci = nse._get(f"/api/option-chain-contract-info?symbol={symbol}", 3600)
    exps = (ci or {}).get("expiryDates") or []
    if not exps:
        return None
    exp = exps[0]
    oc = nse._get(f"/api/option-chain-v3?type={kind}&symbol={symbol}&expiry={exp}", 170)
    rec = (oc or {}).get("records") or {}
    rows, spot = rec.get("data") or [], _f(rec.get("underlyingValue"))
    if not rows or not spot:
        return None
    S = {}
    for r in rows:
        c, p = r.get("CE") or {}, r.get("PE") or {}
        k = _f(c.get("strikePrice") or p.get("strikePrice"))
        if k is None:
            continue
        S[k] = {"ce": _f(c.get("openInterest")) or 0, "pe": _f(p.get("openInterest")) or 0,
                "dce": _f(c.get("changeinOpenInterest")) or 0, "dpe": _f(p.get("changeinOpenInterest")) or 0,
                "civ": _f(c.get("impliedVolatility")) or 0, "piv": _f(p.get("impliedVolatility")) or 0,
                "cltp": _f(c.get("lastPrice")) or 0, "pltp": _f(p.get("lastPrice")) or 0}
    st = sorted(S)
    tc, tp = sum(v["ce"] for v in S.values()), sum(v["pe"] for v in S.values())
    dc, dp = sum(v["dce"] for v in S.values()), sum(v["dpe"] for v in S.values())
    pain = {x: sum(S[k]["ce"] * max(0, x - k) + S[k]["pe"] * max(0, k - x) for k in st) for x in st}
    atm = min(st, key=lambda k: abs(k - spot))
    above = [k for k in st if k >= spot] or st
    below = [k for k in st if k <= spot] or st
    ivs = [v for v in (S[atm]["civ"], S[atm]["piv"]) if v]
    return {"symbol": symbol, "spot": spot, "expiry": exp, "pcr": tp / tc if tc else None,
            "maxpain": min(pain, key=pain.get) if pain else None, "atm": atm,
            "iv": sum(ivs) / len(ivs) if ivs else None, "straddle": S[atm]["cltp"] + S[atm]["pltp"],
            "res": sorted(above, key=lambda k: -S[k]["ce"])[:3], "sup": sorted(below, key=lambda k: -S[k]["pe"])[:3],
            "dce": dc, "dpe": dp, "S": S}


def chain_reply(inst, hi):
    from .brain import Reply
    y = inst.yahoo
    sym = {"^NSEI": "NIFTY", "^NSEBANK": "BANKNIFTY", "NIFTY_FIN_SERVICE.NS": "FINNIFTY"}.get(y)
    equity = False
    if not sym and y.endswith(".NS"):
        sym, equity = y[:-3], True
    if not sym:
        return Reply(L(hi, f"Option chain is available for Nifty, Bank Nifty, Fin Nifty and F&O stocks, not {inst.name}.",
                       f"Option chain Nifty, Bank Nifty, Fin Nifty aur F&O stocks ka milta hai, {inst.name} ka nahi."), hi)
    c = chain(sym, equity)
    if not c:
        return Reply(L(hi, f"Couldn't load the {inst.name} option chain from NSE right now (or it has no options).",
                       f"Abhi NSE se {inst.name} ka option chain nahi mila (ya iske options nahi hain)."), hi)
    S = c["S"]
    pcr = c["pcr"] or 0
    tone = (L(hi, "put writers are strong (supportive)", "put writers mazboot hain (support)") if pcr >= 1.2 else
            L(hi, "call writers dominate (capping)", "call writers haavi hain (upar dabav)") if pcr < 0.8 else
            L(hi, "balanced", "balanced"))
    build = ("PE" if c["dpe"] > c["dce"] else "CE")
    move = c["straddle"]
    txt = L(hi,
            f"{inst.name} option chain ({c['expiry']}): spot {px(c['spot'])}, PCR {pcr:.2f}: {tone}. "
            f"Biggest call OI (resistance) at {', '.join(f'{k:,.0f}' for k in c['res'])}; biggest put OI (support) at "
            f"{', '.join(f'{k:,.0f}' for k in c['sup'])}. Max pain {c['maxpain']:,.0f}. ATM {c['atm']:,.0f} straddle "
            f"₹{move:,.0f} = the market is pricing about ±{move:,.0f} pts by expiry. Today's fresh OI is heavier on the "
            f"{build} side.",
            f"{inst.name} option chain ({c['expiry']}): spot {px(c['spot'])}, PCR {pcr:.2f}, yaani {tone}. "
            f"Sabse zyada call OI (resistance) {', '.join(f'{k:,.0f}' for k in c['res'])} par, sabse zyada put OI "
            f"(support) {', '.join(f'{k:,.0f}' for k in c['sup'])} par. Max pain {c['maxpain']:,.0f}. ATM {c['atm']:,.0f} "
            f"straddle ₹{move:,.0f}, matlab expiry tak lagbhag ±{move:,.0f} points ka move price ho raha hai. Aaj naya OI "
            f"{build} side zyada bana hai.")
    tiles = [("PCR", f"{pcr:.2f}", _col(pcr - 1)), (L(hi, "Max pain", "Max pain"), f"{c['maxpain']:,.0f}", None),
             (L(hi, "Resistance (CE OI)", "Resistance (CE OI)"), f"{c['res'][0]:,.0f}", _col(-1)),
             (L(hi, "Support (PE OI)", "Support (PE OI)"), f"{c['sup'][0]:,.0f}", _col(1)),
             ("ATM IV", f"{c['iv']:.1f}%" if c["iv"] else "–", None),
             (L(hi, "Expected move", "Expected move"), f"±{move:,.0f}", None)]
    near = sorted(sorted(S, key=lambda k: abs(k - c["atm"]))[:11])       # as many strikes above the price as below
    rows = [(f"{k:,.0f}" + ("  ATM" if k == c["atm"] else ""),
             f"CE {indian(S[k]['ce'], 0)} ({S[k]['dce']:+,.0f})   PE {indian(S[k]['pe'], 0)} ({S[k]['dpe']:+,.0f})",
             None) for k in near[:11]]
    return Reply(txt, hi, kind="options", cards=[{"type": "facts", "title": f"{inst.name} · {c['expiry']}",
                                                  "tiles": tiles, "hero": True},
                                                 {"type": "table", "title": L(hi, "OI near ATM", "ATM ke paas OI"),
                                                  "rows": rows}])


# ============================================================== intraday view
def intraday(inst) -> Optional[dict]:
    b = data.bars(inst.yahoo, "5m", "1d")
    if not b or len(b) < 4:
        return None
    tp = [(h + l + c) / 3 for h, l, c in zip(b.h, b.l, b.c)]
    vol = b.v if sum(b.v) > 0 else [1] * len(b)
    cum_v = cum_pv = 0
    vwap = []
    for p, v in zip(tp, vol):
        cum_v += v
        cum_pv += p * v
        vwap.append(cum_pv / cum_v if cum_v else p)
    orh, orl = max(b.h[:3]), min(b.l[:3])                      # first 15 minutes
    last = b.c[-1]
    hh = sum(1 for i in range(1, len(b)) if b.h[i] > max(b.h[:i]))
    ll = sum(1 for i in range(1, len(b)) if b.l[i] < min(b.l[:i]))
    mom = (b.c[-1] - b.c[-7]) / b.c[-7] * 100 if len(b) >= 7 else 0
    return {"last": last, "vwap": vwap[-1], "orh": orh, "orl": orl, "hi": max(b.h), "lo": min(b.l), "open": b.o[0],
            "hh": hh, "ll": ll, "mom": mom, "closes": b.c, "n": len(b)}


def intraday_reply(inst, hi):
    from .brain import Reply
    x = intraday(inst)
    if not x:
        return Reply(L(hi, f"No intraday data for {inst.name} yet.", f"{inst.name} ka intraday data abhi nahi hai."), hi)
    above = x["last"] > x["vwap"]
    if x["last"] > x["orh"]:
        orb = L(hi, "broke above the opening range", "opening range ke upar nikal gaya")
    elif x["last"] < x["orl"]:
        orb = L(hi, "broke below the opening range", "opening range ke neeche toot gaya")
    else:
        orb = L(hi, "is still inside the opening range", "abhi opening range ke andar hai")
    trend = ("up" if above and x["hh"] > x["ll"] else "down" if not above and x["ll"] > x["hh"] else "side")
    tw = {"up": L(hi, "Intraday trend is UP", "Intraday trend UP hai"),
          "down": L(hi, "Intraday trend is DOWN", "Intraday trend DOWN hai"),
          "side": L(hi, "Intraday it's SIDEWAYS / choppy", "Intraday SIDEWAYS / choppy hai")}[trend]
    u = inst.unit
    txt = L(hi,
            f"{tw}. {inst.name} {px(x['last'], u)} is {'above' if above else 'below'} VWAP {px(x['vwap'], u)} and "
            f"{orb} ({px(x['orl'], u)}–{px(x['orh'], u)}). Day range {px(x['lo'], u)}–{px(x['hi'], u)}; last 30 min "
            f"{x['mom']:+.2f}%. Bulls keep control above VWAP; a break of {px(x['lo'], u)} turns it weak.",
            f"{tw}. {inst.name} {px(x['last'], u)} VWAP {px(x['vwap'], u)} ke {'upar' if above else 'neeche'} hai aur "
            f"{orb} ({px(x['orl'], u)}–{px(x['orh'], u)}). Din ka range {px(x['lo'], u)}–{px(x['hi'], u)}; pichhle 30 "
            f"minute {x['mom']:+.2f}%. VWAP ke upar bulls control me; {px(x['lo'], u)} toota to kamzori.")
    q = data.quote(inst.yahoo, inst.name)
    cards = []
    if q:
        cards.append({"type": "quote", "name": inst.name + " · 5m", "price": q.price, "chg": q.change_pct, "unit": u,
                      "spark": x["closes"], "hi": x["hi"], "lo": x["lo"]})
    cards.append({"type": "facts", "title": L(hi, "Intraday", "Intraday"), "tiles": [
        ("VWAP", px(x["vwap"], u), _col(x["last"] - x["vwap"])),
        (L(hi, "Opening range", "Opening range"), f"{px(x['orl'], u)}–{px(x['orh'], u)}", None),
        (L(hi, "Day high", "Day high"), px(x["hi"], u), None), (L(hi, "Day low", "Day low"), px(x["lo"], u), None),
        (L(hi, "30-min momentum", "30-min momentum"), f"{x['mom']:+.2f}%", _col(x["mom"])),
        (L(hi, "Trend", "Trend"), trend.upper(), _col({"up": 1, "down": -1}.get(trend, 0)))]})
    return Reply(txt, hi, kind="intraday", cards=cards, mood="up" if trend == "up" else "down" if trend == "down" else "neutral")


# ============================================================== results + events
def results(sym: str) -> list[dict]:
    d = nse._get(f"/api/results-comparision?symbol={sym}", 3600)
    out = []
    for r in (d or {}).get("resCmpData") or []:
        out.append({"q": r.get("re_to_dt"), "sales": _f(r.get("re_net_sale")) or _f(r.get("re_total_inc")),
                    "pbt": _f(r.get("re_pro_loss_bef_tax")), "np": _f(r.get("re_con_pro_loss")) or _f(r.get("re_net_profit")),
                    "eps": _f(r.get("re_diluted_eps") or r.get("re_basic_eps_for_cont_dic_opr") or r.get("re_basic_eps"))})
    return out


def next_event(sym: str) -> Optional[tuple]:
    ev = nse._get("/api/event-calendar", 3600)
    for e in ev if isinstance(ev, list) else []:
        if (e.get("symbol") or "").upper() == sym.upper():
            return e.get("date"), e.get("purpose"), e.get("bm_desc")
    return None


def _qlabel(s):
    try:
        d = dt.datetime.strptime(s, "%d-%b-%Y")
        return f"Q{(d.month - 4) % 12 // 3 + 1} FY{(d.year + (1 if d.month > 3 else 0)) % 100:02d}"
    except (TypeError, ValueError):
        return s or "?"


def results_reply(insts, hi):
    from .brain import Reply
    stocks = [i for i in insts if i.kind == "stock"][:2]
    if not stocks:
        return Reply(L(hi, "Tell me the company, like \"Reliance ka result\".", "Company boliye, jaise \"Reliance ka result\"."), hi)
    cards, lines = [], []
    for inst in stocks:
        sym = inst.nse or inst.yahoo.replace(".NS", "")
        rs = results(sym)
        ev = next_event(sym)
        if rs:
            a = rs[0]
            yoy = next((r for r in rs if r["q"] and a["q"] and r["q"][3:6] == a["q"][3:6] and r is not a), None)
            prev = rs[1] if len(rs) > 1 else None

            def g(cur, old):
                return (cur - old) / abs(old) * 100 if cur is not None and old else None
            s_q, s_y = g(a["sales"], prev and prev["sales"]), g(a["sales"], yoy and yoy["sales"])
            p_q, p_y = g(a["np"], prev and prev["np"]), g(a["np"], yoy and yoy["np"])
            m = a["np"] / a["sales"] * 100 if a["np"] is not None and a["sales"] else None
            lines.append(L(hi,
                           f"{inst.name} {_qlabel(a['q'])}: revenue ₹{indian((a['sales'] or 0) / 100, 0)} cr "
                           f"({pct(s_y)} YoY, {pct(s_q)} QoQ), net profit ₹{indian((a['np'] or 0) / 100, 0)} cr "
                           f"({pct(p_y)} YoY, {pct(p_q)} QoQ), margin {m:.1f}%." if m is not None else
                           f"{inst.name} {_qlabel(a['q'])}: results loaded.",
                           f"{inst.name} {_qlabel(a['q'])}: revenue ₹{indian((a['sales'] or 0) / 100, 0)} cr "
                           f"({pct(s_y)} YoY, {pct(s_q)} QoQ), net profit ₹{indian((a['np'] or 0) / 100, 0)} cr "
                           f"({pct(p_y)} YoY, {pct(p_q)} QoQ), margin {m:.1f}%." if m is not None else
                           f"{inst.name} {_qlabel(a['q'])}: results mil gaye."))
            cards.append({"type": "table", "title": f"{inst.name} · ₹ cr (NSE filings)", "rows": [
                (_qlabel(r["q"]), f"Sales {indian((r['sales'] or 0) / 100, 0)}  ·  NP {indian((r['np'] or 0) / 100, 0)}",
                 _col(r["np"])) for r in rs[:5]]})
        else:
            lines.append(L(hi, f"No results filing found for {inst.name}.", f"{inst.name} ke results NSE pe nahi mile."))
        if ev:
            lines.append(L(hi, f"Next board meeting: {ev[0]} ({ev[1]}).", f"Agli board meeting: {ev[0]} ({ev[1]})."))
    if len(stocks) == 2:
        lines.append(L(hi, "Compare growth and margin above; higher, steadier profit growth usually wins.",
                       "Upar growth aur margin compare kijiye; zyada aur steady profit growth wala aamtaur pe behtar."))
    return Reply(" ".join(lines), hi, kind="results", cards=cards)


# ============================================================== smart alerts
def parse_smart(text: str) -> Optional[dict]:
    """'Reliance RSI 70 cross kare', 'day high tode', 'volume spike', '2% gire' -> a smart alert spec (or None)."""
    t = text.lower()
    m = re.search(r"rsi\s*(?:\w+\s*){0,2}?(\d{1,2})", t)
    if "rsi" in t and m:
        lvl = float(m.group(1))
        d = "below" if re.search(r"neeche|below|niche|under", t) else "above"
        return {"type": "rsi", "lvl": lvl, "dir": d}
    if re.search(r"day\s*high|din ka high|high tod|high todе|high break|breakout", t):
        return {"type": "dayhigh"}
    if re.search(r"day\s*low|din ka low|low tod|breakdown", t):
        return {"type": "daylow"}
    if re.search(r"volume", t):
        return {"type": "volume", "x": 2.0}
    m = re.search(r"(\d+(?:\.\d+)?)\s*(%|percent|pratishat)", t)
    if m:
        d = "down" if re.search(r"gire|girta|down|neeche|fall|drop", t) else "up" if re.search(r"badhe|up|upar|rise|chadhe", t) else "any"
        return {"type": "move", "pct": float(m.group(1)), "dir": d}
    return None


def _rsi(closes, n=14):
    if len(closes) <= n:
        return None
    g = l_ = 0.0
    for i in range(1, n + 1):
        d = closes[i] - closes[i - 1]
        g, l_ = g + max(d, 0), l_ + max(-d, 0)
    g, l_ = g / n, l_ / n
    for i in range(n + 1, len(closes)):
        d = closes[i] - closes[i - 1]
        g = (g * (n - 1) + max(d, 0)) / n
        l_ = (l_ * (n - 1) + max(-d, 0)) / n
    return 100 - 100 / (1 + g / l_) if l_ else 100.0


def check_smart(a: dict) -> Optional[str]:
    """True-ish message when the smart alert's condition holds now."""
    y, typ = a["y"], a["type"]
    if typ == "rsi":
        b = data.bars(y, "1d", "6mo")
        r = _rsi(b.c) if b else None
        if r is not None and ((a["dir"] == "above" and r >= a["lvl"]) or (a["dir"] == "below" and r <= a["lvl"])):
            return f"RSI {r:.0f}"
        return None
    b = data.bars(y, "5m", "1d")
    if not b or len(b) < 4:
        return None
    if typ == "dayhigh" and b.c[-1] >= max(b.h[:-1]) and len(b) > 3:
        return f"new day high {b.c[-1]:,.2f}"
    if typ == "daylow" and b.c[-1] <= min(b.l[:-1]) and len(b) > 3:
        return f"new day low {b.c[-1]:,.2f}"
    if typ == "volume" and sum(b.v) > 0 and len(b) > 8:
        avg = sum(b.v[:-1]) / (len(b.v) - 1)
        if avg and b.v[-1] >= a.get("x", 2.0) * avg:
            return f"volume {b.v[-1] / avg:.1f}x the day's average"
    if typ == "move":
        q = data.quote(y)
        if q and q.change_pct is not None:
            c = q.change_pct
            if (a["dir"] in ("any", "up") and c >= a["pct"]) or (a["dir"] in ("any", "down") and c <= -a["pct"]):
                return f"{c:+.2f}% today"
    return None


def smart_label(a: dict) -> str:
    return {"rsi": f"RSI {'≥' if a.get('dir') == 'above' else '≤'} {a.get('lvl', 0):.0f}",
            "dayhigh": "breaks day high", "daylow": "breaks day low", "volume": "volume spike",
            "move": f"moves {'±' if a.get('dir') == 'any' else '+' if a.get('dir') == 'up' else '−'}{a.get('pct', 0):g}%"
            }.get(a.get("type"), a.get("type", ""))


# ============================================================== Excel export
EXPORT_DIR = Path.home() / "Documents" / "ULTRON exports"


def export_rows(name: str, header: list, rows: list) -> Path:
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = session.now().strftime("%Y-%m-%d %H%M")
    p = EXPORT_DIR / f"{name} {stamp}.csv"
    with open(p, "w", newline="", encoding="utf-8-sig") as f:      # BOM: Excel opens ₹ and Hindi correctly
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)
    return p


def open_in_excel(p: Path):
    app = next((a for a in ("Microsoft Excel", "Numbers") if Path(f"/Applications/{a}.app").exists()), None)
    subprocess.Popen(["open", "-a", app, str(p)] if app else ["open", str(p)])


def board_rows(d: dict, m: dict) -> list:
    rows = []
    for n, v, p in d.get("indices", []):
        rows.append(("Index", n, v, p, "", ""))
    for n, p, a, de in d.get("wide", []):
        rows.append(("Broad market", n, "", p, a, de))
    for n, p, a, de in d.get("sectors", []):
        rows.append(("Sector", n, "", p, a, de))
    for n, grp, v, p in d.get("cues", []):
        rows.append(("Global " + grp.title(), n, v, p, "", ""))
    for s, price, p in (m or {}).get("tape", []):
        rows.append(("Nifty 50 stock", s, price, p, "", ""))
    f = d.get("fii") or {}
    if f:
        rows.append(("FII cash ₹cr", f.get("date", ""), f.get("fii"), "", "", ""))
        rows.append(("DII cash ₹cr", f.get("date", ""), f.get("dii"), "", "", ""))
    return rows


def cards_rows(reply) -> list:
    rows = []
    for c in getattr(reply, "cards", []) or []:
        title = c.get("title") or c.get("name") or c.get("type")
        for r in c.get("rows", []) or []:
            rows.append((title, *[str(x) for x in r[:2]]))
        for t in c.get("tiles", []) or []:
            rows.append((title, str(t[0]), str(t[1])))
        if c.get("type") == "quote":
            rows.append((title, "price", c.get("price")))
            rows.append((title, "change %", c.get("chg")))
    return rows


# ============================================================== routines
DEFAULT_ROUTINES = {
    "subah": ["trade room kholo", "TradingView pe Nifty ka 5 minute chart kholo", "pre market analysis"],
    "closing": ["post market", "fii dii"],
}


def routine_name(text: str) -> Optional[str]:
    t = text.lower()
    m = re.search(r"(\w+)\s+(?:wala\s+|ka\s+)?(?:routine|setup)", t)
    if m:
        w = m.group(1)
        return {"morning": "subah", "subah": "subah", "evening": "closing", "shaam": "closing",
                "closing": "closing"}.get(w, w)
    return None


# ============================================================== AI context for open questions
def market_context() -> dict:
    """A compact live snapshot for the AI brain: indices, breadth, leaders / laggards, VIX, FII/DII, option levels."""
    ctx = {}
    try:
        doc = nse._get("/api/allIndices", 60)
        rows = (doc or {}).get("data") or []
        by = {r.get("index"): r for r in rows}
        for k in ("NIFTY 50", "NIFTY BANK", "INDIA VIX", "NIFTY MIDCAP 100", "NIFTY SMALLCAP 100"):
            if k in by:
                ctx[k] = {"last": by[k].get("last"), "chg_pct": by[k].get("percentChange")}
        n5 = by.get("NIFTY 500")
        if n5:
            ctx["breadth_nifty500"] = {"adv": n5.get("advances"), "dec": n5.get("declines")}
        secs = sorted([(r["index"], _f(r.get("percentChange")) or 0) for r in rows if r.get("key") == "SECTORAL INDICES"],
                      key=lambda s: -s[1])
        if secs:
            ctx["sector_leaders"], ctx["sector_laggards"] = secs[:3], secs[-3:]
    except Exception:  # noqa: BLE001
        pass
    try:
        f = nse.fii_dii()
        if f:
            ctx["fii_dii_cash_cr"] = f
    except Exception:  # noqa: BLE001
        pass
    try:
        c = chain("NIFTY")
        if c:
            ctx["nifty_options"] = {"pcr": round(c["pcr"] or 0, 2), "max_pain": c["maxpain"], "call_wall": c["res"][0],
                                    "put_wall": c["sup"][0], "expiry": c["expiry"]}
    except Exception:  # noqa: BLE001
        pass
    return ctx
