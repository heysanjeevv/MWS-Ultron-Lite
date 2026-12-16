"""Research desk: Ultron's full report on a stock or an index, the way a senior research analyst would brief you.

Stock ("Infosys ke baare mein kya lagta hai?", "Infosys ka poora research"):
  business, fundamentals checklist (growth, quality, margins, valuation, ownership), what the company does well and
  where it is weak (screener.in pros / cons), the chart (trend, momentum, levels), how it did against the Nifty, the
  last 3 days of news with their tone, then a verdict with an investor's view, a trader's plan and the risks.
Index ("Nifty analyse karo, kya scene hai?"):
  trend and levels, breadth (how many Nifty 50 stocks are up), sectors leading and lagging, India VIX, global cues
  and news, then the same kind of verdict.

All numbers are live (Yahoo, NSE lists, screener.in public pages, Google News); nothing is invented. The verdict is a
research view built from those numbers by fixed rules, not personal advice.
"""
from __future__ import annotations

import concurrent.futures as cf
from typing import Optional

from . import analysis, data, news, symbols
from .lang import lvl, pct, px

L = lambda hi, en, hn: hn if hi else en  # noqa: E731

POS = ["beat", "beats", "surge", "surges", "jump", "jumps", "rally", "rallies", "record", "high", "upgrade", "upgrades",
       "wins", "win", "order", "orders", "profit rises", "growth", "strong", "buy", "outperform", "gains", "soar",
       "soars", "boost", "expands", "approval", "deal", "acquire", "dividend", "bonus", "raises", "positive"]
NEG = ["miss", "misses", "fall", "falls", "drop", "drops", "plunge", "plunges", "slump", "crash", "downgrade",
       "downgrades", "loss", "losses", "weak", "cut", "cuts", "sell", "underperform", "probe", "penalty", "fine",
       "fraud", "raid", "resigns", "resignation", "default", "pledge", "lawsuit", "ban", "decline", "declines",
       "warning", "slowdown", "layoff", "layoffs", "negative", "sebi notice", "tumble", "tumbles"]


def tone(title: str) -> int:
    """+1 / -1 / 0 from headline words."""
    import re
    t = title.lower()
    hit = lambda ws: sum(1 for w in ws if re.search(r"(?<![a-z])" + re.escape(w) + r"(?![a-z])", t))  # noqa: E731
    p, n = hit(POS), hit(NEG)
    return (p > n) - (n > p)


def _news(query: str, n=6):
    try:
        items = news.headlines(query, n)
    except Exception:
        items = []
    scored = [(it, tone(it.title)) for it in items]
    return scored, sum(s for _, s in scored)


def _rel(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b is None else a - b


def _stance(score: float, hi: bool) -> tuple[str, str, str]:
    """(label, mood, one-line meaning)"""
    if score >= 3:
        return L(hi, "Strong", "Strong"), "up", L(hi, "Most things line up in its favour.", "Zyada tar cheezein iske favour mein hain.")
    if score >= 1.2:
        return L(hi, "Positive", "Positive"), "up", L(hi, "More positives than negatives.", "Negatives se zyada positives hain.")
    if score > -1.2:
        return L(hi, "Neutral / wait", "Neutral / wait"), "neutral", L(hi, "Mixed signals; no clear edge right now.", "Signals mixed hain; abhi clear edge nahi.")
    if score > -3:
        return L(hi, "Cautious", "Cautious"), "down", L(hi, "More negatives than positives.", "Positives se zyada negatives hain.")
    return L(hi, "Weak", "Weak"), "down", L(hi, "Most things are against it right now.", "Abhi zyada tar cheezein iske khilaaf hain.")


# ====================================================================== stock
def stock_report(inst, hi: bool) -> Optional[dict]:
    from . import fundamentals as F
    sym = inst.nse or inst.yahoo.replace(".NS", "").replace(".BO", "")
    with cf.ThreadPoolExecutor(4) as ex:
        f_ta = ex.submit(analysis.analyse, inst.yahoo, inst.name)
        f_nf = ex.submit(analysis.analyse, symbols.NIFTY.yahoo, "Nifty 50")
        f_fu = ex.submit(F.get, sym)
        f_nw = ex.submit(_news, f"{inst.name} share", 6)
        ta, nf, fu, (nws, ntone) = f_ta.result(), f_nf.result(), f_fu.result(), f_nw.result()
    if not ta and not fu:
        return None
    R = F.research(fu) if fu else None
    u = "₹"
    pts = 0.0
    sections = []          # (title, [lines])
    pos, neg = [], []

    # snapshot
    snap = []
    if ta:
        snap.append(f"{px(ta.price, u)} ({pct(ta.change_pct)})")
        if ta.high52 and ta.low52:
            pos52 = (ta.price - ta.low52) / max(ta.high52 - ta.low52, 1e-9) * 100
            snap.append(L(hi, f"52-wk {lvl(ta.low52, u)}–{lvl(ta.high52, u)} (at {pos52:.0f}% of range)",
                          f"52-wk {lvl(ta.low52, u)}–{lvl(ta.high52, u)} (range ke {pos52:.0f}% par)"))
    if R and R.get("mcap"):
        snap.append(f"M-cap ₹{R['mcap']:,.0f} Cr")
    sections.append((L(hi, "Snapshot", "Snapshot"), [" · ".join(snap)]))
    if fu and fu.about:
        about = fu.about.split(". ")[0].strip()
        sections.append((L(hi, "Business", "Business"), [about[:260] + ("." if not about.endswith(".") else "")]))

    # fundamentals
    if R:
        fl = []
        for area, v, txt in R["checks"]:
            mark = {"good": "✓", "ok": "•", "weak": "✗"}[v]
            fl.append(f"{mark} {area.capitalize()}: {txt}")
            (pos if v == "good" else neg if v == "weak" else []).append(txt)
        if R.get("sales_3y") is not None or R.get("profit_3y") is not None:
            fl.append(L(hi, f"3-yr CAGR: sales {R.get('sales_3y', '–')}%, profit {R.get('profit_3y', '–')}%",
                        f"3 saal CAGR: sales {R.get('sales_3y', '–')}%, profit {R.get('profit_3y', '–')}%"))
        if R.get("divy"):
            fl.append(L(hi, f"Dividend yield {R['divy']:.1f}%", f"Dividend yield {R['divy']:.1f}%"))
        sections.append((L(hi, "Fundamentals", "Fundamentals"), fl))
        pts += max(-2.5, min(2.5, R["score"] * 0.6))
        if fu.pros:
            sections.append((L(hi, "Strengths", "Taakat"), ["+ " + p for p in fu.pros[:3]]))
        if fu.cons:
            sections.append((L(hi, "Weaknesses", "Kamzori"), ["− " + c for c in fu.cons[:3]]))

    # technicals
    if ta:
        tr = {"up": L(hi, "Uptrend", "Uptrend"), "down": L(hi, "Downtrend", "Downtrend"),
              "sideways": L(hi, "Sideways", "Sideways")}[ta.trend]
        tl = [f"{tr} · score {ta.score:+d}/5" + (f" · RSI {ta.rsi:.0f}" if ta.rsi else "")]
        emas = []
        for nm, v in (("20", ta.ema20), ("50", ta.ema50), ("200", ta.ema200)):
            if v:
                emas.append(f"{'above' if ta.price > v else 'below'} {nm}-EMA" if not hi else
                            f"{nm}-EMA ke {'upar' if ta.price > v else 'neeche'}")
        if emas:
            tl.append(", ".join(emas))
        tl.append(f"Support {', '.join(lvl(s, u) for s in ta.support[:2]) or '–'} · "
                  f"Resistance {', '.join(lvl(s, u) for s in ta.resistance[:2]) or '–'}")
        if nf:
            r3, r1y = _rel(ta.ret_3m, nf.ret_3m), _rel(ta.ret_1y, nf.ret_1y)
            if r3 is not None:
                tl.append(L(hi, f"vs Nifty: 3M {r3:+.1f} pts" + (f", 1Y {r1y:+.1f} pts" if r1y is not None else ""),
                            f"Nifty ke mukable: 3M {r3:+.1f} pts" + (f", 1Y {r1y:+.1f} pts" if r1y is not None else "")))
                pts += 0.6 if r3 > 3 else -0.6 if r3 < -3 else 0
                (pos if r3 > 3 else neg if r3 < -3 else []).append(
                    L(hi, f"{'beating' if r3 > 0 else 'lagging'} the Nifty by {abs(r3):.0f} pts in 3 months",
                      f"3 mahine mein Nifty se {abs(r3):.0f} pts {'aage' if r3 > 0 else 'peeche'}"))
        if ta.ret_1m is not None:
            tl.append(f"1M {pct(ta.ret_1m)} · 3M {pct(ta.ret_3m)} · 1Y {pct(ta.ret_1y)}")
        sections.append((L(hi, "Chart", "Chart"), tl))
        pts += ta.score * 0.35
        (pos if ta.score >= 2 else neg if ta.score <= -2 else []).append(
            L(hi, f"{tr.lower()} on the chart", f"chart {tr.lower()} mein"))
        if ta.rsi and ta.rsi > 75:
            neg.append(L(hi, f"overbought (RSI {ta.rsi:.0f})", f"overbought (RSI {ta.rsi:.0f})"))
        elif ta.rsi and ta.rsi < 28:
            pos.append(L(hi, f"oversold (RSI {ta.rsi:.0f}), bounce possible", f"oversold (RSI {ta.rsi:.0f}), bounce ho sakta hai"))

    # news
    if nws:
        nl = [("▲ " if s > 0 else "▼ " if s < 0 else "• ") + it.title[:110] + f"  ({it.source})" for it, s in nws[:5]]
        sections.append((L(hi, "News (3 days)", "News (3 din)"), nl))
        pts += max(-1.0, min(1.0, ntone * 0.35))
        if ntone >= 2:
            pos.append(L(hi, "news flow positive", "news flow positive"))
        elif ntone <= -2:
            neg.append(L(hi, "news flow negative", "news flow negative"))

    label, mood, meaning = _stance(pts, hi)
    # plans
    inv, trd = "", ""
    if R:
        peg = R.get("peg")
        v = {a_: v_ for a_, v_, _ in R["checks"]}
        quality = v.get("quality")
        growth_good = any(a_ == "growth" and v_ == "good" for a_, v_, _ in R["checks"])
        growth_weak = any(a_ == "growth" and v_ == "weak" for a_, v_, _ in R["checks"])
        cheap = peg is not None and peg < 1.2
        dear = (peg is not None and peg > 2.2) or (R.get("pe") or 0) > 60
        if quality == "good" and growth_good and not dear:
            inv = L(hi, "High-quality business growing well at a sensible price: fits a long-term portfolio; build it in parts.",
                    "High quality business, achhi growth, sahi daam: long term portfolio ke layak; thoda-thoda karke banaiye.")
        elif quality == "good" and not dear:
            inv = L(hi, "Quality business (strong return ratios) at a fair price, but growth is slow; returns depend on growth picking up, so accumulate on dips rather than chase.",
                    "Business quality achhi hai (return ratios strong), daam fair hai, par growth dheemi hai; return growth badhne pe depend karega, isliye chase mat kijiye, dips pe accumulate kijiye.")
        elif quality == "good" and dear:
            inv = L(hi, "Great business, but the price already assumes a lot. Better to wait for a correction or for earnings to catch up.",
                    "Business shaandaar hai, par price pehle se bahut kuch maan ke chal raha hai. Correction ya earnings ke catch-up ka intezaar behtar.")
        elif cheap and not growth_weak:
            inv = L(hi, "Looks cheap for its growth, but quality is average: a value idea, keep position size modest.",
                    "Growth ke hisaab se sasta lagta hai, par quality average hai: value idea hai, position chhoti rakhiye.")
        elif growth_weak or quality == "weak":
            inv = L(hi, "Fundamentals are not convincing yet: track the next 2 quarters before committing.",
                    "Fundamentals abhi convincing nahi: commit karne se pehle agle 2 quarters dekhiye.")
        else:
            inv = L(hi, "Average on most counts: no strong reason to own it over a Nifty index fund right now.",
                    "Zyada tar cheezon mein average hai: abhi Nifty index fund ke muqable ise rakhne ki koi strong wajah nahi.")
    if ta and ta.support and ta.resistance:
        s1, r1 = ta.support[0], ta.resistance[0]
        stop = s1 - (ta.atr or 0) * 0.5
        if ta.trend == "up":
            trd = L(hi, f"Trend up: dips towards {lvl(s1, u)} are the better entries; a close below {lvl(stop, u)} breaks the setup. "
                        f"Upside first {lvl(r1, u)}.",
                    f"Trend up hai: {lvl(s1, u)} ki taraf dips better entry hain; {lvl(stop, u)} ke neeche close aaye to setup toot jayega. "
                    f"Upar pehla target {lvl(r1, u)}.")
        elif ta.trend == "down":
            trd = L(hi, f"Trend down: avoid catching it; wait for a close above {lvl(r1, u)}. Support {lvl(s1, u)}.",
                    f"Trend down hai: girte chaaku ko mat pakdiye; {lvl(r1, u)} ke upar close ka intezaar kijiye. Support {lvl(s1, u)}.")
        else:
            trd = L(hi, f"Range {lvl(s1, u)}–{lvl(r1, u)}: buy near the bottom, book near the top, or trade the breakout.",
                    f"Range {lvl(s1, u)}–{lvl(r1, u)}: neeche ke paas khareed, upar ke paas booking, ya breakout pe trade.")
    v = [f"{label}. {meaning}"]
    if inv:
        v.append(L(hi, "Investor: ", "Investor: ") + inv)
    if trd:
        v.append(L(hi, "Trader: ", "Trader: ") + trd)
    if neg:
        v.append(L(hi, "Risks: ", "Risks: ") + "; ".join(neg[:4]) + ".")
    v.append(L(hi, "Research view from live numbers, not personal advice.", "Live numbers se research view, personal advice nahi."))
    sections.append((L(hi, "Ultron's view", "Ultron ka view"), v))

    # speech: like a senior analyst briefing you
    name = inst.name
    sp = []
    sp.append(L(hi, f"Here's my full read on {name}. ", f"{name} pe meri poori research ye hai. "))
    if fu and fu.about:
        pass
    if pos:
        sp.append(L(hi, "On the plus side: " + ", ".join(pos[:3]) + ". ", "Positive side pe: " + ", ".join(pos[:3]) + ". "))
    if neg:
        sp.append(L(hi, "What worries me: " + ", ".join(neg[:3]) + ". ", "Chinta ki baat ye hai: " + ", ".join(neg[:3]) + ". "))
    sp.append(L(hi, f"Overall I'd call it {label.lower()}. ", f"Overall main ise {label.lower()} kahunga. "))
    if inv:
        sp.append(inv + " ")
    if trd:
        sp.append(trd.split(";")[0] + ". ")
    sp.append(L(hi, "The full breakdown is on screen.", "Poora breakdown screen pe hai."))
    return {"sections": sections, "speech": "".join(sp), "mood": mood, "label": label, "ta": ta, "R": R}


# ====================================================================== index
def index_report(inst, hi: bool) -> Optional[dict]:
    with cf.ThreadPoolExecutor(5) as ex:
        f_ta = ex.submit(analysis.analyse, inst.yahoo, inst.name)
        f_n50 = ex.submit(lambda: data.quotes([s + ".NS" for s, _, _ in (symbols.nifty50() or [])][:50]))
        f_sec = ex.submit(lambda: data.quotes([s.yahoo for s in symbols.SECTORS.values()]))
        f_glb = ex.submit(lambda: data.quotes(["^GSPC", "^IXIC", "^N225", "^HSI", "CL=F", "INR=X", "^INDIAVIX"]))
        f_nw = ex.submit(_news, f"{inst.name} stock market India", 6)
        ta, n50, sec, glb, (nws, ntone) = (f_ta.result(), f_n50.result(), f_sec.result(), f_glb.result(), f_nw.result())
    if not ta:
        return None
    u = inst.unit
    pts = ta.score * 0.45
    sections, pos, neg = [], [], []
    tr = {"up": "Uptrend", "down": "Downtrend", "sideways": "Sideways"}[ta.trend]
    tl = [f"{px(ta.price, u)} ({pct(ta.change_pct)}) · {tr} · score {ta.score:+d}/5" + (f" · RSI {ta.rsi:.0f}" if ta.rsi else ""),
          f"Support {', '.join(lvl(s, u) for s in ta.support[:2]) or '–'} · Resistance {', '.join(lvl(s, u) for s in ta.resistance[:2]) or '–'}",
          f"1W {pct(ta.ret_1w)} · 1M {pct(ta.ret_1m)} · 3M {pct(ta.ret_3m)} · 1Y {pct(ta.ret_1y)}"]
    if ta.ema50 and ta.ema200:
        tl.append(L(hi, f"{'Above' if ta.price > ta.ema200 else 'Below'} the 200-EMA ({lvl(ta.ema200, u)}): long-term "
                        f"{'bull' if ta.price > ta.ema200 else 'bear'} side",
                    f"200-EMA ({lvl(ta.ema200, u)}) ke {'upar' if ta.price > ta.ema200 else 'neeche'}: long term "
                    f"{'bullish' if ta.price > ta.ema200 else 'bearish'} side"))
    sections.append((L(hi, "Trend & levels", "Trend & levels"), tl))
    (pos if ta.score >= 2 else neg if ta.score <= -2 else []).append(L(hi, f"{tr.lower()} on the chart", f"chart pe {tr.lower()}"))

    if n50:
        ch = [q.change_pct for q in n50.values() if q.change_pct is not None]
        up, dn = sum(1 for c in ch if c > 0), sum(1 for c in ch if c < 0)
        if ch:
            sections.append((L(hi, "Breadth (Nifty 50)", "Breadth (Nifty 50)"),
                             [L(hi, f"{up} up, {dn} down", f"{up} upar, {dn} neeche")]))
            if up >= 33:
                pos.append(L(hi, f"broad buying ({up} of 50 up)", f"broad buying ({up}/50 upar)")); pts += 0.7
            elif dn >= 33:
                neg.append(L(hi, f"broad selling ({dn} of 50 down)", f"broad selling ({dn}/50 neeche)")); pts -= 0.7
    if sec:
        rows = sorted(((n, sec[s.yahoo].change_pct) for n, s in symbols.SECTORS.items()
                       if s.yahoo in sec and sec[s.yahoo].change_pct is not None), key=lambda x: -x[1])
        if rows:
            lead = ", ".join(f"{n.title()} {pct(c)}" for n, c in rows[:3])
            lag = ", ".join(f"{n.title()} {pct(c)}" for n, c in rows[-3:][::-1])
            sections.append((L(hi, "Sectors", "Sectors"), [L(hi, "Leading: ", "Aage: ") + lead, L(hi, "Lagging: ", "Peeche: ") + lag]))
    if glb:
        names = {"^GSPC": "S&P 500", "^IXIC": "Nasdaq", "^N225": "Nikkei", "^HSI": "Hang Seng", "CL=F": "Crude", "INR=X": "USD/INR"}
        gl = [f"{names[k]} {pct(glb[k].change_pct)}" for k in names if k in glb]
        if gl:
            sections.append((L(hi, "Global cues", "Global cues"), [" · ".join(gl)]))
        us = [glb[k].change_pct for k in ("^GSPC", "^IXIC") if k in glb and glb[k].change_pct is not None]
        if us and sum(us) / len(us) > 0.6:
            pos.append(L(hi, "US markets strong", "US markets strong")); pts += 0.4
        elif us and sum(us) / len(us) < -0.6:
            neg.append(L(hi, "US markets weak", "US markets weak")); pts -= 0.4
        vix = glb.get("^INDIAVIX")
        if vix:
            sections.append(("India VIX", [f"{vix.price:.1f} ({pct(vix.change_pct)})" + L(
                hi, " · calm" if vix.price < 13 else " · nervous" if vix.price > 18 else " · normal",
                " · shaant" if vix.price < 13 else " · ghabrahat" if vix.price > 18 else " · normal")]))
            if vix.price > 18:
                neg.append(L(hi, f"VIX high at {vix.price:.0f}", f"VIX {vix.price:.0f} pe high")); pts -= 0.4
    if nws:
        sections.append((L(hi, "News", "News"), [("▲ " if s > 0 else "▼ " if s < 0 else "• ") + it.title[:110] for it, s in nws[:5]]))
        pts += max(-0.8, min(0.8, ntone * 0.3))

    label, mood, meaning = _stance(pts, hi)
    s1 = ta.support[0] if ta.support else None
    r1 = ta.resistance[0] if ta.resistance else None
    plan = L(hi, f"Above {lvl(r1, u)} opens more upside; below {lvl(s1, u)} the pressure builds. In between, it's a range: trade the edges.",
             f"{lvl(r1, u)} ke upar aur tezi khulegi; {lvl(s1, u)} ke neeche pressure badhega. Beech mein range hai: kinaaron pe trade kijiye.")
    sections.append((L(hi, "Ultron's view", "Ultron ka view"), [f"{label}. {meaning}", plan] +
                     ([L(hi, "Risks: ", "Risks: ") + "; ".join(neg[:3]) + "."] if neg else []) +
                     [L(hi, "Research view from live numbers, not personal advice.", "Live numbers se research view, personal advice nahi.")]))
    sp = L(hi, f"Here's the scene on {inst.name}. It's {tr.lower()} at the moment, around {lvl(ta.price, u)}. ",
           f"{inst.name} ka scene ye hai. Abhi ye {tr.lower()} mein hai, {lvl(ta.price, u)} ke aas-paas. ")
    if pos:
        sp += L(hi, "Supporting it: " + ", ".join(pos[:3]) + ". ", "Support kar raha hai: " + ", ".join(pos[:3]) + ". ")
    if neg:
        sp += L(hi, "Against it: " + ", ".join(neg[:3]) + ". ", "Khilaaf ja raha hai: " + ", ".join(neg[:3]) + ". ")
    sp += L(hi, f"My overall view: {label.lower()}. ", f"Mera overall view: {label.lower()}. ") + plan.split(";")[0] + ". "
    sp += L(hi, "Details are on screen.", "Baaki details screen pe hain.")
    return {"sections": sections, "speech": sp, "mood": mood, "label": label, "ta": ta, "R": None}


# ====================================================================== scorecard (chart side panel)
AREAS = [("growth", "Growth"), ("quality", "Quality"), ("margins", "Margins"), ("valuation", "Valuation"),
         ("ownership", "Ownership")]


def scorecard(symbol: str) -> Optional[dict]:
    """Compact fundamental scorecard for the chart's side card: per-area scores out of 10, valuation call, key ratios."""
    from . import fundamentals as F
    f = F.get(symbol)
    if not f:
        return None
    R = F.research(f)
    pts = {"good": 10, "ok": 6, "weak": 2}
    areas = []
    for key, name in AREAS:
        vs = [pts[v] for a, v, _ in R["checks"] if a == key]
        if vs:
            areas.append((name, round(sum(vs) / len(vs), 1), "; ".join(t for a, v, t in R["checks"] if a == key)))
    overall = round(sum(a[1] for a in areas) / len(areas), 1) if areas else None
    pe, peg = R.get("pe"), R.get("peg")
    if pe is not None and pe <= 0:
        val = ("Loss-making", "weak")
    elif peg is not None:
        val = ("Undervalued", "good") if peg < 1.0 else ("Fairly valued", "ok") if peg < 2.0 else ("Overvalued", "weak")
    elif pe is not None:
        val = ("Fairly valued", "ok") if pe < 30 else ("Expensive", "weak")
    else:
        val = ("–", "ok")
    ratios = []
    if R.get("mcap"):
        ratios.append(("M-cap", f"₹{R['mcap'] / 1e5:.2f} L Cr" if R["mcap"] >= 1e5 else f"₹{R['mcap']:,.0f} Cr"))
    if pe:
        ratios.append(("P/E", f"{pe:.1f}"))
    if peg:
        ratios.append(("PEG", f"{peg:.1f}"))
    if R.get("pb"):
        ratios.append(("P/B", f"{R['pb']:.1f}"))
    if R.get("roce") is not None and not R.get("bank"):
        ratios.append(("ROCE", f"{R['roce']:.0f}%"))
    if R.get("roe") is not None:
        ratios.append(("ROE", f"{R['roe']:.0f}%"))
    if R.get("sales_yoy") is not None:
        ratios.append(("Sales YoY", f"{R['sales_yoy']:+.0f}%"))
    if R.get("profit_yoy") is not None:
        ratios.append(("Profit YoY", f"{R['profit_yoy']:+.0f}%"))
    if R.get("divy"):
        ratios.append(("Div yield", f"{R['divy']:.1f}%"))
    return {"name": f.name or symbol, "areas": areas, "overall": overall, "valuation": val, "ratios": ratios[:8],
            "quarter": R.get("last_q", "")}
