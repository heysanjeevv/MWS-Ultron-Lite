"""Pre-market and post-market reports: everything a trader wants to know before the bell and after it.

Pre-market:  GIFT Nifty and the implied gap, gap-up / gap-down call, global cues, FII/DII, VIX-based expected
             range, levels, sectors to watch (with the reason), stocks to watch, how the day may play out, headlines.
Post-market: how the day went (open → close, gap filled or not), indices, breadth, sectors, gainers/losers,
             FII/DII, VIX, levels for tomorrow, GIFT Nifty after hours, headlines, the takeaway.
Rule-based on live public data; every forward-looking line is an estimate, never advice."""
from __future__ import annotations

import datetime as dt
import math

from . import analysis, data, news, nse, session, symbols
from .lang import indian, pct, px

UP, DOWN, AMBER = (0.19, 0.82, 0.35), (1.0, 0.27, 0.23), (1.0, 0.75, 0.25)


def L(hi, en, hn):
    return hn if hi else en


def _cr(v):
    return "–" if v is None else ("+" if v >= 0 else "−") + "₹" + indian(abs(v), 0) + " cr"


def _avg(qs, syms):
    v = [qs[s].change_pct for s in syms if s in qs and qs[s].change_pct is not None]
    return sum(v) / len(v) if v else None


def _col(v):
    return UP if (v or 0) > 0 else DOWN if (v or 0) < 0 else None


def _p(v):
    return px(v) if v is not None else "–"


GLOBAL = [("^GSPC", "S&P 500"), ("^IXIC", "Nasdaq"), ("^DJI", "Dow Jones"), ("ES=F", "S&P futures"),
          ("NQ=F", "Nasdaq futures"), ("^N225", "Nikkei"), ("^HSI", "Hang Seng"), ("^KS11", "Kospi"),
          ("CL=F", "Crude (WTI)"), ("GC=F", "Gold"), ("USDINR=X", "USD/INR"), ("^TNX", "US 10Y yield"),
          ("DX-Y.NYB", "Dollar index")]

# a cue moving hard -> which Indian sectors usually feel it, and a few names to look at
CUE_RULES = [
    ("^IXIC", 0.6, "IT", "Nasdaq", ["Infosys", "TCS", "HCL Tech"]),
    ("USDINR=X", 0.25, "IT", "weak rupee", ["Infosys", "Wipro"]),
    ("CL=F", 1.5, "Oil marketing / paints / aviation", "crude", ["BPCL", "IOC", "Asian Paints", "IndiGo"]),
    ("^HSI", 1.0, "Metals", "China / Hang Seng", ["Tata Steel", "Hindalco", "JSW Steel"]),
    ("GC=F", 1.0, "Gold financiers / jewellery", "gold", ["Muthoot Finance", "Manappuram", "Titan"]),
    ("^TNX", 2.0, "Banks / rate-sensitives", "US yields", ["HDFC Bank", "Bajaj Finance"]),
]


def _sector_ideas(qs, sq, hi):
    """[(sector, why, direction 'up'|'down'|'watch', names)]"""
    out = []
    for sym, thr, sec, cue, names in CUE_RULES:
        q = qs.get(sym)
        if not q or q.change_pct is None or abs(q.change_pct) < thr:
            continue
        c = q.change_pct
        if sym == "CL=F":                       # costlier crude hurts OMCs/paints/airlines; cheaper helps
            d = "down" if c > 0 else "up"
        elif sym == "^TNX":
            d = "down" if c > 0 else "up"
        else:
            d = "up" if c > 0 else "down"
        why = L(hi, f"{cue} {pct(c)}", f"{cue} {pct(c)}")
        out.append((sec, why, d, names))
    # last session's leaders and laggards: momentum or mean-reversion candidates
    rows = sorted([(n, q.change_pct) for n, q in sq if q and q.change_pct is not None], key=lambda r: -r[1])
    for n, c in rows[:2]:
        if c > 0.5:
            out.append((n.replace("Nifty ", ""), L(hi, f"led last session {pct(c)}", f"pichle session me aage {pct(c)}"),
                        "up", []))
    for n, c in rows[-2:]:
        if c < -0.5:
            out.append((n.replace("Nifty ", ""), L(hi, f"weakest last session {pct(c)}", f"pichle session me kamzor {pct(c)}"),
                        "down", []))
    seen, uniq = set(), []
    for o in out:
        if o[0] not in seen:
            seen.add(o[0]); uniq.append(o)
    return uniq[:6]


def _news_stocks(items, n50names):
    """Nifty 50 names mentioned in today's headlines -> [(name, headline)]."""
    out = []
    low = {nm.lower(): nm for nm in n50names}
    for it in items:
        t = it.title.lower()
        for k, nm in low.items():
            short = k.split()[0]
            if len(short) > 3 and (k in t or f" {short} " in f" {t} "):
                if nm not in [o[0] for o in out]:
                    out.append((nm, it.title))
                break
    return out[:3]


def premarket(b, hi):
    from .brain import POOL, Reply, for_speech
    f_n = POOL.submit(data.quotes, ["^NSEI", "^NSEBANK", "^INDIAVIX"])
    f_g = POOL.submit(data.quotes, [s for s, _ in GLOBAL])
    f_gift = POOL.submit(nse.gift_nifty)
    f_fii = POOL.submit(nse.fii_dii)
    secs = list(symbols.SECTORS.values())
    f_s = POOL.submit(data.quotes, [s.yahoo for s in secs])
    f_50 = POOL.submit(b._n50_quotes)
    f_ta = POOL.submit(analysis.analyse, "^NSEI", "Nifty 50")
    f_news = POOL.submit(news.headlines, "Nifty Sensex stock market India today", 6, 24)
    nq = f_n.result()
    nifty = nq.get("^NSEI")
    if not nifty:
        return b._no_data(symbols.NIFTY, hi)
    gq, gift, fl = f_g.result(), f_gift.result(), f_fii.result()
    sq = [(s.name, f_s.result().get(s.yahoo)) for s in secs]
    qs50, names50, _ = f_50.result()
    ta = f_ta.result()
    items = f_news.result() or []
    st = session.state()
    base = nifty.price if st != "open" else nifty.price / (1 + (nifty.change_pct or 0) / 100)
    vix = nq.get("^INDIAVIX")
    today = session.now().date()

    # ---- opening call ---------------------------------------------------------------
    us, fut, asia = (_avg(gq, ["^GSPC", "^IXIC", "^DJI"]), _avg(gq, ["ES=F", "NQ=F"]), _avg(gq, ["^N225", "^HSI", "^KS11"]))
    gap_pts = gap_pct = None
    gift_line = ""
    if gift:
        days = max(0, (gift["expiry"] - today).days) if gift.get("expiry") else 15
        prem = base * 0.065 * days / 365                       # fair futures premium over spot
        implied = gift["price"] - prem
        gap_pts, gap_pct = implied - base, (implied / base - 1) * 100
        gift_line = L(hi, f"GIFT Nifty {px(gift['price'])} ({pct(gift['pct'])}, as of {gift['time'][-5:]}). "
                          f"After the ~{prem:.0f}-pt futures premium that points to {gap_pts:+.0f} pts ({gap_pct:+.2f}%) vs the last close {px(base)}.",
                      f"GIFT Nifty {px(gift['price'])} ({pct(gift['pct'])}, {gift['time'][-5:]} tak). "
                      f"~{prem:.0f} pts futures premium hata ke ye last close {px(base)} se {gap_pts:+.0f} pts ({gap_pct:+.2f}%) dikhata hai.")
    cue = [v for v in (us, fut, asia) if v is not None]
    cue_score = (0.3 * (us or 0) + 0.3 * (fut or 0) + 0.4 * (asia or 0)) if cue else 0.0
    est = gap_pct if gap_pct is not None else cue_score * 0.6
    if est >= 0.8:
        call, mood = L(hi, "Strong gap-up", "Strong gap-up"), "up"
    elif est >= 0.25:
        call, mood = L(hi, "Gap-up", "Gap-up"), "up"
    elif est <= -0.8:
        call, mood = L(hi, "Strong gap-down", "Strong gap-down"), "down"
    elif est <= -0.25:
        call, mood = L(hi, "Gap-down", "Gap-down"), "down"
    else:
        call, mood = L(hi, "Flat to mild open", "Flat ya halka open"), "neutral"
    agree = (cue_score >= 0) == (est >= 0) if cue else True
    conf = L(hi, "global cues agree" if agree else "global cues disagree, so treat it cautiously",
             "global cues bhi isi taraf hain" if agree else "global cues ulta keh rahe hain, isliye savdhaani")
    open_est = base * (1 + est / 100)

    # ---- expected range -------------------------------------------------------------
    sigma = base * (vix.price / 100) / math.sqrt(252) if vix else (ta.atr if ta and ta.atr else base * 0.008)
    lo_r, hi_r = open_est - sigma, open_est + sigma

    # ---- text -----------------------------------------------------------------------
    day = session.now().strftime("%a %d %b")
    lines = [L(hi, f"Pre-market report · {day}", f"Pre-market report · {day}"), ""]
    lines.append(L(hi, "OPENING CALL", "OPENING CALL"))
    if gift_line:
        lines.append(gift_line)
    else:
        lines.append(L(hi, "GIFT Nifty isn't available right now, so this call uses global cues only.",
                       "GIFT Nifty abhi nahi mil raha, isliye ye call sirf global cues se hai."))
    lines.append(L(hi, f"Call: {call} (~{est:+.2f}%, open near {px(open_est)}); {conf}.",
                   f"Andaza: {call} (~{est:+.2f}%, open lagbhag {px(open_est)}); {conf}."))
    if st == "open":
        lines.append(L(hi, "Note: the market is already open, this is how the morning set up.",
                       "Note: market khul chuka hai, ye subah ka setup hai."))
    lines += ["", L(hi, "GLOBAL CUES", "GLOBAL CUES")]
    def gl(sym, nm):
        q = gq.get(sym)
        return f"{nm} {pct(q.change_pct)}" if q and q.change_pct is not None else None
    us_l = ", ".join(x for x in (gl("^GSPC", "S&P"), gl("^IXIC", "Nasdaq"), gl("^DJI", "Dow")) if x)
    as_l = ", ".join(x for x in (gl("^N225", "Nikkei"), gl("^HSI", "Hang Seng"), gl("^KS11", "Kospi")) if x)
    fu_l = ", ".join(x for x in (gl("ES=F", "S&P fut"), gl("NQ=F", "Nasdaq fut")) if x)
    if us_l:
        lines.append(L(hi, f"US close: {us_l}.", f"US close: {us_l}."))
    if as_l:
        lines.append(L(hi, f"Asia now: {as_l}.", f"Asia abhi: {as_l}."))
    if fu_l:
        lines.append(L(hi, f"US futures: {fu_l}.", f"US futures: {fu_l}."))
    cm = []
    for sym, nm in (("CL=F", "Crude"), ("GC=F", "Gold")):
        q = gq.get(sym)
        if q:
            cm.append(f"{nm} ${q.price:,.1f} ({pct(q.change_pct)})")
    q = gq.get("USDINR=X")
    if q:
        cm.append(f"USD/INR {q.price:.2f}")
    q = gq.get("^TNX")
    if q:
        cm.append(L(hi, f"US 10Y {q.price:.2f}%", f"US 10Y {q.price:.2f}%"))
    if cm:
        lines.append(", ".join(cm) + ".")
    lines += ["", "FII / DII"]
    if fl:
        lines.append(L(hi, f"{fl.get('date', '')}: FIIs {_cr(fl.get('fii'))}, DIIs {_cr(fl.get('dii'))} (cash market).",
                       f"{fl.get('date', '')}: FII {_cr(fl.get('fii'))}, DII {_cr(fl.get('dii'))} (cash market)."))
        f_, d_ = fl.get("fii") or 0, fl.get("dii") or 0
        lines.append(L(hi, "Domestic buying absorbed foreign selling." if f_ < 0 < d_ and d_ >= -f_ else
                           "Foreign selling outweighed domestic buying." if f_ < 0 < d_ else
                           "Both bought: supportive." if f_ > 0 and d_ > 0 else
                           "Both sold: a cautious signal." if f_ < 0 and d_ < 0 else "Mixed flows.",
                       "DII ki kharidari ne FII ki bikwali sambhal li." if f_ < 0 < d_ and d_ >= -f_ else
                       "FII ki bikwali DII ki kharidari se zyada rahi." if f_ < 0 < d_ else
                       "Dono ne kharida: support hai." if f_ > 0 and d_ > 0 else
                       "Dono ne becha: savdhaani ka signal." if f_ < 0 and d_ < 0 else "Flows mixed rahe."))
    else:
        lines.append(L(hi, "FII/DII data didn't load right now.", "FII/DII data abhi load nahi hua."))
    lines += ["", L(hi, "LEVELS & EXPECTED RANGE", "LEVELS AUR EXPECTED RANGE")]
    sup = (ta.support if ta else [])[:2]
    res = (ta.resistance if ta else [])[:2]
    if sup or res:
        lines.append(L(hi, f"Support {', '.join(px(v) for v in sup) or '–'} · Resistance {', '.join(px(v) for v in res) or '–'}.",
                       f"Support {', '.join(px(v) for v in sup) or '–'} · Resistance {', '.join(px(v) for v in res) or '–'}."))
    if nifty.day_high and nifty.day_low:                   # floor pivots from the last completed session
        ph, pl_ = nifty.day_high, nifty.day_low
        pc = base
        pp = (ph + pl_ + pc) / 3
        lines.append(f"Pivot {px(pp)} · R1 {px(2 * pp - pl_)} · S1 {px(2 * pp - ph)}.")
    lines.append(L(hi, f"Expected range today ≈ {px(lo_r)} – {px(hi_r)}" + (f" (VIX {vix.price:.1f})." if vix else "."),
                   f"Aaj ki expected range ≈ {px(lo_r)} – {px(hi_r)}" + (f" (VIX {vix.price:.1f})." if vix else ".")))
    ideas = _sector_ideas(gq, sq, hi)
    if ideas:
        lines += ["", L(hi, "SECTORS TO WATCH", "SECTORS TO WATCH")]
        for sec, why, d, nm in ideas:
            arrow = "▲" if d == "up" else "▼" if d == "down" else "•"
            lines.append(f"{arrow} {sec}: {why}" + (f" ({', '.join(nm[:3])})" if nm else ""))
    mv = sorted([(names50[s], q.change_pct, q.price) for s, q in qs50.items() if q and q.change_pct is not None],
                key=lambda x: -x[1])
    ns = _news_stocks(items, list(names50.values()))
    stock_rows = []
    if mv:
        lines += ["", L(hi, "STOCKS TO WATCH", "STOCKS TO WATCH")]
        for n, c, p in mv[:3]:
            lines.append(L(hi, f"▲ {n} {pct(c)} last session: does it follow through?",
                           f"▲ {n} pichle session {pct(c)}: kya aage bhi chalega?"))
            stock_rows.append((n, px(p, "₹"), c))
        for n, c, p in mv[-2:][::-1]:
            lines.append(L(hi, f"▼ {n} {pct(c)}: watch for more weakness or a bounce.",
                           f"▼ {n} {pct(c)}: aur kamzori ya bounce, dono par nazar."))
            stock_rows.append((n, px(p, "₹"), c))
        for n, title in ns:
            lines.append(f"• {n}: {L(hi, 'in the news', 'news me')}: {title[:80]}")
    lines += ["", L(hi, "HOW THE DAY MAY PLAY OUT", "DIN KAISA JA SAKTA HAI")]
    r1 = res[0] if res else hi_r
    s1 = sup[0] if sup else lo_r
    if mood == "up":
        lines.append(L(hi, f"A gap-up near {px(open_est)}: if the first 15 minutes hold above the open, a run to {px(r1)} is likely; "
                           f"if it slips back below {px(base)}, the gap may fill.",
                       f"Gap-up {px(open_est)} ke paas: pehle 15 minute open ke upar tike to {px(r1)} tak ja sakta hai; "
                       f"wapas {px(base)} ke neeche aaya to gap bhar sakta hai."))
    elif mood == "down":
        lines.append(L(hi, f"A gap-down near {px(open_est)}: holding {px(s1)} keeps it a dip that can be bought; "
                           f"a break below {px(s1)} opens more downside.",
                       f"Gap-down {px(open_est)} ke paas: {px(s1)} tika to ye sirf dip hai; "
                       f"{px(s1)} toota to aur neeche ja sakta hai."))
    else:
        lines.append(L(hi, f"A flat start: expect a range between {px(s1)} and {px(r1)} until one side breaks with volume.",
                       f"Flat shuruaat: jab tak volume ke saath ek taraf break na ho, {px(s1)} – {px(r1)} ki range me."))
    lines.append(L(hi, "These are estimates from live data, not advice.", "Ye live data se andaze hain, advice nahi."))
    if items:
        lines += ["", "NEWS"]
        lines += [f"• {it.title} ({it.source})" for it in items[:5]]

    # ---- cards ----------------------------------------------------------------------
    tiles = [("GIFT Nifty", px(gift["price"]) if gift else "–", _col(gift["pct"]) if gift else None),
             (L(hi, "Implied gap", "Implied gap"), f"{gap_pts:+.0f} pts" if gap_pts is not None else f"{est:+.2f}%", _col(est)),
             (L(hi, "Call", "Andaza"), call, _col(est)),
             ("India VIX", f"{vix.price:.1f}" if vix else "–", None),
             (L(hi, "Expected range", "Expected range"), f"{px(lo_r)}–{px(hi_r)}", None),
             (L(hi, "Last close", "Last close"), px(base), None),
             ("FII", _cr(fl.get("fii")) if fl else "–", _col(fl.get("fii")) if fl else None),
             ("DII", _cr(fl.get("dii")) if fl else "–", _col(fl.get("dii")) if fl else None),
             (L(hi, "Support / Res.", "Support / Res."), f"{px(sup[0]) if sup else '–'} / {px(res[0]) if res else '–'}", None)]
    cards = [{"type": "facts", "title": L(hi, "Opening call", "Opening call"), "tiles": tiles, "hero": True}]
    if ideas:
        cards.append({"type": "table", "title": L(hi, "Sectors to watch", "Sectors to watch"),
                      "rows": [(("▲ " if d == "up" else "▼ " if d == "down" else "") + sec, why, None)
                               for sec, why, d, _ in ideas]})
    if stock_rows:
        cards.append({"type": "table", "title": L(hi, "Stocks to watch", "Stocks to watch"), "rows": stock_rows})
    keep = ("^GSPC", "^IXIC", "ES=F", "^N225", "^HSI", "CL=F", "GC=F", "USDINR=X")
    grows = [(nm, (f"{gq[s_].price:,.2f}" if s_ in gq else "–"), gq[s_].change_pct) for s_, nm in GLOBAL
             if s_ in keep and s_ in gq and gq[s_].change_pct is not None]
    if grows:
        cards.append({"type": "table", "title": L(hi, "Global cues", "Global cues"), "rows": grows})

    speech = L(hi, f"Here's the pre-market picture, boss. {call} expected"
                   + (f", GIFT Nifty points to about {abs(gap_pts):.0f} points {'up' if gap_pts >= 0 else 'down'}" if gap_pts is not None else "")
                   + f". {('US closed ' + ('higher' if (us or 0) >= 0 else 'lower')) if us is not None else ''}"
                   + (f", Asia is {'up' if (asia or 0) >= 0 else 'down'}" if asia is not None else "") + ". "
                   + (f"FIIs {'bought' if (fl.get('fii') or 0) >= 0 else 'sold'} about {abs(fl.get('fii') or 0):,.0f} crore and DIIs "
                      f"{'bought' if (fl.get('dii') or 0) >= 0 else 'sold'} {abs(fl.get('dii') or 0):,.0f} crore. " if fl else "")
                   + f"Expected range roughly {round(lo_r)} to {round(hi_r)}."
                   + (f" Sectors to watch: {', '.join(i[0] for i in ideas[:3])}." if ideas else ""),
               f"Boss, pre-market ki tasveer ye hai. {call} ka andaza hai"
               + (f", GIFT Nifty lagbhag {abs(gap_pts):.0f} points {'upar' if gap_pts >= 0 else 'neeche'} dikha raha hai" if gap_pts is not None else "")
               + f". {('US market ' + ('upar' if (us or 0) >= 0 else 'neeche') + ' band hua') if us is not None else ''}"
               + (f", Asia {'upar' if (asia or 0) >= 0 else 'neeche'} hai" if asia is not None else "") + ". "
               + (f"FII ne lagbhag {abs(fl.get('fii') or 0):,.0f} crore {'kharide' if (fl.get('fii') or 0) >= 0 else 'beche'} aur DII ne "
                  f"{abs(fl.get('dii') or 0):,.0f} crore {'kharide' if (fl.get('dii') or 0) >= 0 else 'beche'}. " if fl else "")
               + f"Aaj ki expected range lagbhag {round(lo_r)} se {round(hi_r)}."
               + (f" Nazar rakhiye: {', '.join(i[0] for i in ideas[:3])}." if ideas else ""))
    return Reply("\n".join(lines), hi, speech=for_speech(speech, hi), cards=cards, kind="premarket", mood=mood,
                 chips=(["Post market report", "Sectors kaise hain", "Nifty analysis", "FII DII data"] if hi else
                        ["Post-market report", "Sectors", "Analyse Nifty", "FII DII data"]))


def postmarket(b, hi):
    from .brain import POOL, Reply, for_speech
    heads = [symbols.NIFTY, symbols.BANKNIFTY, symbols.SENSEX, symbols.MIDCAP, symbols.SMALLCAP, symbols.FINNIFTY]
    f_h = POOL.submit(data.quotes, [i.yahoo for i in heads] + ["^INDIAVIX"])
    f_bars = POOL.submit(data.bars, "^NSEI", "5m", "1d")
    secs = list(symbols.SECTORS.values())
    f_s = POOL.submit(data.quotes, [s.yahoo for s in secs])
    f_50 = POOL.submit(b._n50_quotes)
    f_fii = POOL.submit(nse.fii_dii)
    f_gift = POOL.submit(nse.gift_nifty)
    f_g = POOL.submit(data.quotes, ["ES=F", "NQ=F", "^FTSE", "^GDAXI", "CL=F", "GC=F", "USDINR=X"])
    f_news = POOL.submit(news.headlines, "Sensex Nifty closing stock market today", 6, 24)
    hq = f_h.result()
    nifty = hq.get("^NSEI")
    if not nifty:
        return b._no_data(symbols.NIFTY, hi)
    bars = f_bars.result()
    sq = sorted([(s.name, f_s.result()[s.yahoo]) for s in secs if s.yahoo in f_s.result()
                 and f_s.result()[s.yahoo].change_pct is not None], key=lambda r: -r[1].change_pct)
    qs50, names50, _ = f_50.result()
    fl, gift, gq = f_fii.result(), f_gift.result(), f_g.result()
    items = f_news.result() or []
    vix = hq.get("^INDIAVIX")
    st = session.state()
    close = nifty.price
    prev = close / (1 + (nifty.change_pct or 0) / 100)       # Yahoo's prev_close field can be stale
    opn = bars.o[0] if bars and len(bars) and bars.o[0] else None
    dh, dl = nifty.day_high, nifty.day_low
    chg = nifty.change_pct or 0
    day = session.now().strftime("%a %d %b")
    if bars and len(bars) and bars.t:                       # name the session the numbers belong to
        day = dt.datetime.fromtimestamp(bars.t[0]).strftime("%a %d %b")
    lines = [L(hi, f"Post-market report · {day}", f"Post-market report · {day}")]
    if st == "open":
        lines.append(L(hi, "(The market is still open: this is the picture so far.)", "(Market abhi khula hai: ye ab tak ki tasveer hai.)"))
    lines += ["", L(hi, "THE DAY", "AAJ KA DIN")]
    tone = (L(hi, "a strong day", "kaafi strong din") if chg >= 0.8 else L(hi, "a positive day", "achha din") if chg >= 0.2 else
            L(hi, "a weak day", "kamzor din") if chg <= -0.8 else L(hi, "a soft day", "halka kamzor din") if chg <= -0.2 else
            L(hi, "a flat day", "flat din"))
    lines.append(L(hi, f"Nifty closed {px(close)} ({pct(chg)}, {close - prev:+.0f} pts): {tone}.",
                   f"Nifty {px(close)} par band ({pct(chg)}, {close - prev:+.0f} pts): {tone}."))
    if opn:
        gap = (opn / prev - 1) * 100
        gtxt = (L(hi, f"Opened {px(opn)} ({gap:+.2f}% gap)", f"{px(opn)} par khula ({gap:+.2f}% gap)") if abs(gap) >= 0.15 else
                L(hi, f"Opened flat at {px(opn)}", f"{px(opn)} par flat khula"))
        moved = close - opn
        if abs(gap) >= 0.15:
            filled = (gap > 0 and dl is not None and dl <= prev) or (gap < 0 and dh is not None and dh >= prev)
            gtxt += L(hi, ", the gap got filled" if filled else ", the gap held", ", gap bhar gaya" if filled else ", gap tika raha")
        gtxt += L(hi, f", then {'gained' if moved >= 0 else 'lost'} {abs(moved):.0f} pts into the close.",
                  f", phir close tak {abs(moved):.0f} pts {'upar' if moved >= 0 else 'neeche'} gaya.")
        lines.append(gtxt)
    if dh and dl:
        pos = (close - dl) / ((dh - dl) or 1)
        lines.append(L(hi, f"Range {px(dl)} – {px(dh)} ({dh - dl:.0f} pts); closed {'near the high' if pos > 0.75 else 'near the low' if pos < 0.25 else 'mid-range'}.",
                       f"Range {px(dl)} – {px(dh)} ({dh - dl:.0f} pts); close {'high ke paas' if pos > 0.75 else 'low ke paas' if pos < 0.25 else 'beech me'} hua."))
    idx = []
    for i in heads[1:]:
        q = hq.get(i.yahoo)
        if q:
            idx.append(f"{i.name} {pct(q.change_pct)}")
    if idx:
        lines.append(", ".join(idx) + ".")
    if vix:
        lines.append(L(hi, f"India VIX {vix.price:.1f} ({pct(vix.change_pct)}).", f"India VIX {vix.price:.1f} ({pct(vix.change_pct)})."))
    mv = sorted([(names50[s], q.change_pct, q.price) for s, q in qs50.items() if q and q.change_pct is not None],
                key=lambda x: -x[1])
    if mv:
        adv = sum(1 for _, c, _ in mv if c > 0)
        dec = sum(1 for _, c, _ in mv if c < 0)
        lines += ["", L(hi, "BREADTH & MOVERS", "BREADTH AUR MOVERS")]
        lines.append(L(hi, f"Nifty 50: {adv} up, {dec} down ({'broad buying' if adv >= 35 else 'broad selling' if dec >= 35 else 'mixed'}).",
                       f"Nifty 50: {adv} upar, {dec} neeche ({'har taraf kharidari' if adv >= 35 else 'har taraf bikwali' if dec >= 35 else 'mixed'})."))
        lines.append(L(hi, "Top gainers: ", "Sabse aage: ") + ", ".join(f"{n} {pct(c)}" for n, c, _ in mv[:3]) + ".")
        lines.append(L(hi, "Top losers: ", "Sabse peeche: ") + ", ".join(f"{n} {pct(c)}" for n, c, _ in mv[-3:][::-1]) + ".")
    if sq:
        lines += ["", L(hi, "SECTORS", "SECTORS")]
        lines.append(L(hi, "Leaders: ", "Aage: ") + ", ".join(f"{n.replace('Nifty ', '')} {pct(q.change_pct)}" for n, q in sq[:3]) + ".")
        lines.append(L(hi, "Laggards: ", "Peeche: ") + ", ".join(f"{n.replace('Nifty ', '')} {pct(q.change_pct)}" for n, q in sq[-3:][::-1]) + ".")
        ups = sum(1 for _, q in sq if q.change_pct > 0)
        lines.append(L(hi, f"{ups} of {len(sq)} sectors green.", f"{len(sq)} me se {ups} sectors green."))
    lines += ["", "FII / DII"]
    if fl:
        is_today = fl.get("date", "").startswith(session.now().strftime("%d-%b"))
        lines.append(L(hi, f"{fl.get('date', '')}: FIIs {_cr(fl.get('fii'))}, DIIs {_cr(fl.get('dii'))}.",
                       f"{fl.get('date', '')}: FII {_cr(fl.get('fii'))}, DII {_cr(fl.get('dii'))}."))
        if not is_today:
            lines.append(L(hi, "Today's provisional figures usually come out in the evening (after ~6 pm).",
                           "Aaj ke provisional figures aksar shaam ~6 baje ke baad aate hain."))
    else:
        lines.append(L(hi, "FII/DII data didn't load right now.", "FII/DII data abhi load nahi hua."))
    lines += ["", L(hi, "LEVELS FOR TOMORROW", "KAL KE LEVELS")]
    if dh and dl:
        p_ = (dh + dl + close) / 3
        r1, s1, r2, s2 = 2 * p_ - dl, 2 * p_ - dh, p_ + (dh - dl), p_ - (dh - dl)
        lines.append(f"Pivot {px(p_)} · R1 {px(r1)} · R2 {px(r2)} · S1 {px(s1)} · S2 {px(s2)}.")
    else:
        p_ = r1 = s1 = None
    if gift and st != "open":
        gap_now = gift["price"] - close
        lines.append(L(hi, f"GIFT Nifty now {px(gift['price'])} ({gift_line_note(gap_now, hi)}).",
                       f"GIFT Nifty abhi {px(gift['price'])} ({gift_line_note(gap_now, hi)})."))
    cues = []
    for sym, nm in (("ES=F", "S&P fut"), ("NQ=F", "Nasdaq fut"), ("^FTSE", "FTSE"), ("^GDAXI", "DAX"), ("CL=F", "Crude")):
        q = gq.get(sym)
        if q and q.change_pct is not None:
            cues.append(f"{nm} {pct(q.change_pct)}")
    if cues:
        lines.append(L(hi, "Global right now: ", "Global abhi: ") + ", ".join(cues) + ".")
    lines += ["", L(hi, "TAKEAWAY", "NICHOD")]
    take = []
    if dh and dl:
        pos = (close - dl) / ((dh - dl) or 1)
        take.append(L(hi, "A close near the high shows buyers in control into tomorrow." if pos > 0.75 else
                          "A close near the low shows sellers pressing; watch for follow-through." if pos < 0.25 else
                          "A mid-range close: no side won decisively.",
                      "High ke paas close: kal ke liye buyers ka haath upar." if pos > 0.75 else
                      "Low ke paas close: sellers hawi; kal follow-through dekhiye." if pos < 0.25 else
                      "Beech me close: koi side saaf nahi jeeti."))
    if r1 and s1:
        take.append(L(hi, f"Above {px(r1)} opens upside; below {px(s1)} weakens it.",
                      f"{px(r1)} ke upar tezi khul sakti hai; {px(s1)} ke neeche kamzori."))
    lines += take
    lines.append(L(hi, "Read from live data, not advice.", "Live data se padha gaya, advice nahi."))
    if items:
        lines += ["", "NEWS"]
        lines += [f"• {it.title} ({it.source})" for it in items[:5]]

    # ---- cards ----------------------------------------------------------------------
    cards = []
    sp = bars.c if bars and len(bars) > 5 else []
    if sp:
        cards.append({"type": "quote", "name": L(hi, "Nifty 50 · today", "Nifty 50 · aaj"), "price": close, "chg": chg,
                      "unit": "", "spark": [v for v in sp if v is not None], "hi": dh, "lo": dl,
                      "support": [s1] if s1 else [], "resistance": [r1] if r1 else [], "no_stats": True})
    tiles = [(L(hi, "Close", "Close"), px(close), _col(chg)), (L(hi, "Points", "Points"), f"{close - prev:+.0f}", _col(chg)),
             (L(hi, "Open", "Open"), px(opn) if opn else "–", None), ("High", _p(dh), None), ("Low", _p(dl), None),
             ("India VIX", f"{vix.price:.1f}" if vix else "–", _col(-(vix.change_pct or 0)) if vix else None),
             ("FII", _cr(fl.get("fii")) if fl else "–", _col(fl.get("fii")) if fl else None),
             ("DII", _cr(fl.get("dii")) if fl else "–", _col(fl.get("dii")) if fl else None),
             ("Breadth", f"{adv}↑ {dec}↓" if mv else "–", _col(adv - dec) if mv else None)]
    cards.append({"type": "facts", "title": L(hi, "Day summary", "Din ka saar"), "tiles": tiles})
    if sq:
        cards.append({"type": "table", "title": L(hi, "Sectors", "Sectors"),
                      "rows": [(n, px(q.price), q.change_pct) for n, q in (sq[:4] + sq[-3:] if len(sq) > 7 else sq)]})
    if mv:
        cards.append({"type": "table", "title": L(hi, "Top gainers / losers", "Top gainers / losers"),
                      "rows": [(n, px(p, "₹"), c) for n, c, p in mv[:4] + mv[-4:][::-1]]})
    speech = L(hi, f"Here's how the day went, boss. Nifty closed at {round(close)}, {'up' if chg >= 0 else 'down'} "
                   f"{abs(close - prev):.0f} points, {tone}. "
                   + (f"{adv} of 50 stocks rose. " if mv else "")
                   + (f"{sq[0][0].replace('Nifty ', '')} led, {sq[-1][0].replace('Nifty ', '')} lagged. " if sq else "")
                   + (f"FIIs {'bought' if (fl.get('fii') or 0) >= 0 else 'sold'} {abs(fl.get('fii') or 0):,.0f} crore. " if fl else "")
                   + " ".join(take[:1]),
               f"Boss, aaj ka din aisa raha. Nifty {round(close)} par band hua, {abs(close - prev):.0f} points "
               f"{'upar' if chg >= 0 else 'neeche'}, {tone}. "
               + (f"50 me se {adv} stocks badhe. " if mv else "")
               + (f"{sq[0][0].replace('Nifty ', '')} sabse aage, {sq[-1][0].replace('Nifty ', '')} sabse peeche raha. " if sq else "")
               + (f"FII ne {abs(fl.get('fii') or 0):,.0f} crore {'kharide' if (fl.get('fii') or 0) >= 0 else 'beche'}. " if fl else "")
               + " ".join(take[:1]))
    return Reply("\n".join(lines), hi, speech=for_speech(speech, hi), cards=cards, kind="postmarket",
                 mood="up" if chg >= 0 else "down",
                 chips=(["Pre market report", "Top gainers", "Sectors kaise hain", "Global market"] if hi else
                        ["Pre-market report", "Top gainers", "Sectors", "Global markets"]))


def gift_line_note(gap_now, hi):
    return L(hi, f"{gap_now:+.0f} pts vs today's close, before the futures premium",
             f"aaj ke close se {gap_now:+.0f} pts, futures premium ke saath")


def flows(b, hi):
    from .brain import Reply, for_speech
    fl = nse.fii_dii()
    if not fl:
        return Reply(L(hi, "FII/DII data didn't load right now. Try again in a few minutes.",
                       "FII/DII data abhi load nahi hua. Thodi der baad poochiye."), hi, kind="error")
    f_, d_ = fl.get("fii") or 0, fl.get("dii") or 0
    txt = L(hi, f"FII / DII · {fl.get('date', '')} (cash market)\nFIIs net {_cr(f_)} (bought {_cr(fl.get('fii_buy'))[1:]}, sold {_cr(fl.get('fii_sell'))[1:]}).\n"
                f"DIIs net {_cr(d_)} (bought {_cr(fl.get('dii_buy'))[1:]}, sold {_cr(fl.get('dii_sell'))[1:]}).\nCombined {_cr(f_ + d_)}.",
            f"FII / DII · {fl.get('date', '')} (cash market)\nFII net {_cr(f_)} (kharida {_cr(fl.get('fii_buy'))[1:]}, becha {_cr(fl.get('fii_sell'))[1:]}).\n"
            f"DII net {_cr(d_)} (kharida {_cr(fl.get('dii_buy'))[1:]}, becha {_cr(fl.get('dii_sell'))[1:]}).\nMila ke {_cr(f_ + d_)}.")
    speech = L(hi, f"On {fl.get('date', '')}, foreign investors {'bought' if f_ >= 0 else 'sold'} about {abs(f_):,.0f} crore, "
                   f"and domestic institutions {'bought' if d_ >= 0 else 'sold'} {abs(d_):,.0f} crore.",
               f"{fl.get('date', '')} ko FII ne lagbhag {abs(f_):,.0f} crore {'kharide' if f_ >= 0 else 'beche'}, "
               f"aur DII ne {abs(d_):,.0f} crore {'kharide' if d_ >= 0 else 'beche'}.")
    tiles = [("FII net", _cr(f_), _col(f_)), ("DII net", _cr(d_), _col(d_)), (L(hi, "Combined", "Mila ke"), _cr(f_ + d_), _col(f_ + d_)),
             ("FII buy", _cr(fl.get("fii_buy"))[1:], None), ("FII sell", _cr(fl.get("fii_sell"))[1:], None), ("Date", fl.get("date", ""), None),
             ("DII buy", _cr(fl.get("dii_buy"))[1:], None), ("DII sell", _cr(fl.get("dii_sell"))[1:], None)]
    return Reply(txt, hi, speech=for_speech(speech, hi), cards=[{"type": "facts", "title": "FII / DII", "tiles": tiles}],
                 kind="flows", mood="up" if f_ + d_ >= 0 else "down")
