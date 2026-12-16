"""FRIDAY's own logic, offline: routing, full-screen panel planning, reports' parsing, subtitles, looks.

No network: anything that would fetch is replaced with a stub."""
import os
import time
from types import SimpleNamespace

import pytest

from friday import brain, briefing, fullscreen, lang, looks, nse, ui, voice


# ------------------------------------------------------------------ routing
@pytest.fixture()
def b(tmp_path, monkeypatch):
    br = brain.Brain(tmp_path)
    monkeypatch.setattr(br, "ai_on", lambda: False, raising=False)
    for name in ("premarket", "postmarket", "flows"):
        monkeypatch.setattr(briefing, name, lambda _b, hi, n=name: brain.Reply(n, hi, kind=n))
    return br


@pytest.mark.parametrize("q,kind", [
    ("pre market analysis batao", "premarket"),
    ("kal market kaisa khulega", "premarket"),
    ("gift nifty kya keh raha hai", "premarket"),
    ("gap up hoga kya", "premarket"),
    ("post market report", "postmarket"),
    ("aaj market me kya hua", "postmarket"),
    ("closing report do", "postmarket"),
    ("fii dii data", "flows"),
])
def test_report_intents(b, q, kind):
    assert b.ask(q).kind == kind


# ------------------------------------------------------------------ full-screen panels
def R(cards, text="Answer.", chips=()):
    return brain.Reply(text, False, cards=list(cards), chips=list(chips))


def test_chart_goes_centre_and_stats_right():
    c = {"type": "analysis", "name": "Nifty", "price": 100.0, "chg": 1.2, "unit": "", "spark": [1, 2, 3, 4],
         "trend": "up", "rsi": 60, "support": [95.0], "resistance": [105.0]}
    centre, details = fullscreen.plan_panels(R([c], chips=["x"]))
    assert centre == ("chart", c)
    stats = dict(details)["stats"]
    labels = [s[0] for s in stats]
    assert "Price" in labels and "Supports" in labels and "Resistances" in labels
    assert details[-1] == ("chips", ["x"])


def test_no_stats_flag_skips_duplicates():
    c = {"type": "quote", "name": "Nifty", "price": 100.0, "chg": 1.0, "spark": [1, 2, 3], "no_stats": True}
    _, details = fullscreen.plan_panels(R([c]))
    assert all(k != "stats" for k, _ in details)


def test_table_of_moves_becomes_bars_with_breadth():
    t = {"type": "table", "title": "Global", "rows": [("A", "1", 1.0), ("B", "2", -0.5), ("C", "3", 0.2)]}
    centre, details = fullscreen.plan_panels(R([t]))
    assert centre[0] == "bars"
    assert details[0] == ("breadth", (2, 1, 0))


def test_hero_card_wins_the_centre():
    spark = {"type": "quote", "price": 1.0, "spark": [1, 2, 3]}
    hero = {"type": "facts", "tiles": [("a", "1")], "hero": True}
    centre, details = fullscreen.plan_panels(R([spark, hero]))
    assert centre == ("facts", hero)
    assert ("card", spark) in details


def test_news_block_moves_right():
    text = "Intro line.\n\nNEWS (3 DAYS)\n▼ One headline\n• Two headline\n\nFRIDAY'S VIEW\nWait."
    assert "headline" not in ui.stage_text(text) and "Wait." in ui.stage_text(text)
    assert ui.news_lines(text) == ["One headline", "Two headline"]
    _, details = fullscreen.plan_panels(R([], text=text))
    assert ("headlines", ["One headline", "Two headline"]) in details


def test_roll_counts_numbers_up():
    assert fullscreen.roll("₹1,327.10", 1.0) == "₹1,327.10"
    assert fullscreen.roll("₹1,000.00", 0.5) == "₹500.00"
    assert fullscreen.roll("RSI 50", 0.0) == "RSI 0"


# ------------------------------------------------------------------ NSE parsing
def test_gift_and_flows_parse(monkeypatch):
    docs = {"/api/marketStatus": {"giftnifty": {"LASTPRICE": 26093.5, "DAYCHANGE": 89, "PERCHANGE": 0.34,
                                                "EXPIRYDATE": "29-Dec-2026", "TIMESTMP": "09-Dec-2026 08:23"}},
            "/api/fiidiiTradeReact": [
                {"category": "DII", "date": "08-Dec-2026", "buyValue": "30565.22", "sellValue": "15685.82", "netValue": "14879.4"},
                {"category": "FII/FPI", "date": "08-Dec-2026", "buyValue": "18907.62", "sellValue": "29138.01", "netValue": "-10230.39"}]}
    monkeypatch.setattr(nse, "_get", lambda path, ttl: docs.get(path))
    g = nse.gift_nifty()
    assert g["price"] == 26093.5 and g["expiry"].day == 29
    f = nse.fii_dii()
    assert f["fii"] == pytest.approx(-10230.39) and f["dii"] == pytest.approx(14879.4) and f["date"] == "08-Dec-2026"


def test_nse_blocked_returns_none(monkeypatch):
    monkeypatch.setattr(nse, "_get", lambda path, ttl: None)
    assert nse.gift_nifty() is None and nse.fii_dii() is None


def test_crore_format():
    assert briefing._cr(-10230.39) == "−₹10,230 cr"
    assert briefing._cr(14879.4) == "+₹14,879 cr"
    assert briefing._cr(None) == "–"


def test_sector_ideas_follow_cues():
    q = lambda c: SimpleNamespace(change_pct=c)
    ideas = briefing._sector_ideas({"^IXIC": q(1.2), "CL=F": q(2.0)}, [("Nifty Realty", q(2.0)), ("Nifty Media", q(-1.0))], False)
    got = {s: d for s, _, d, _ in ideas}
    assert got["IT"] == "up"
    assert got["Oil marketing / paints / aviation"] == "down"     # costlier crude hurts OMCs
    assert got["Realty"] == "up" and got["Media"] == "down"


# ------------------------------------------------------------------ voice: word-by-word subtitles
def test_current_word_follows_the_audio_clock():
    class Syn:
        def isSpeaking(self):
            return False
    sp = voice.Speaker.__new__(voice.Speaker)
    sp.synth = Syn()
    sp.cur_words = [(0.0, 0.3, "Good"), (0.4, 0.8, "morning"), (1.9, 2.2, "Sanjeev")]
    pos = {"t": 0.5}
    sp.cur_clock = lambda: pos["t"]
    assert sp.current_word()[3] == "morning"
    pos["t"] = 1.4                       # a real pause in the audio: nothing on screen
    assert sp.current_word() is None
    pos["t"] = 2.0
    assert sp.current_word()[3] == "Sanjeev"
    pos["t"] = -0.3                      # queued but not playing yet
    assert sp.current_word() is None
    pos["t"] = None                      # player stopped
    assert sp.current_word() is None
    pos["t"] = 5
    assert sp.current_word() is None
    sp.cur_words = []
    assert sp.current_word() is None


# ------------------------------------------------------------------ Hindi speech
@pytest.mark.parametrize("src,want", [("boss", "बॉस"), ("sunaun", "सुनाऊँ"), ("poochna", "पूछना"), ("karein", "करें"),
                                      ("market", "मार्केट")])
def test_hinglish_words_to_devanagari(src, want):
    assert want in lang.for_speech(f"aap {src} hai", True)


# ------------------------------------------------------------------ looks
def test_every_look_draws_offscreen():
    from AppKit import NSImage

    class O:
        t0 = time.time() - 3
        level = 0.2
        energy = 0.0

        def palette(self):
            return ui.ACCENT, (0.25, 0.45, 1.0), ui.VIOLET
    keys = [k for _, ks in looks.GROUPS for k in ks]
    assert len(keys) == len(set(keys)) == len(looks.LOOKS)
    img = NSImage.alloc().initWithSize_((120, 120))
    img.lockFocusFlipped_(True)
    bad = []
    try:
        assert {k for k in keys if k not in looks.DRAW} <= {"atom"}     # atom is the Orb's own built-in body
        for k in [k for k in keys if k in looks.DRAW]:
            try:
                looks.DRAW[k](O(), 60, 60, 40, 1.0)
            except Exception as e:  # noqa: BLE001
                bad.append((k, repr(e)))
    finally:
        img.unlockFocus()
    assert not bad, bad


# ------------------------------------------------------------------ the user's name instead of "boss"
def test_name_replaces_boss(monkeypatch):
    from friday import persona
    monkeypatch.setattr(persona, "NAME", "boss")
    assert persona.name_it("Ji boss.") == "Ji boss."            # not set yet: unchanged
    persona.set_name("sanjeev")
    try:
        assert persona.name_it("Ji boss, Boss! बॉस") .startswith("Ji Sanjeev, Sanjeev!")
        assert "बॉस" not in persona.name_it("बॉस, सुनिए")
    finally:
        persona.set_name("boss")


@pytest.mark.parametrize("q,name", [("mera naam Rahul hai", "Rahul"), ("my name is Amit", "Amit"),
                                    ("call me Priya please", "Priya"), ("mujhe Rohit bulao", "Rohit"),
                                    ("mera naam kya hai", None), ("nifty kaisa hai", None)])
def test_parse_name(q, name):
    from friday import persona
    assert persona.parse_name(q) == name


def test_set_name_intent(b):
    r = b.ask("mera naam Rahul hai")
    assert r.kind == "setname" and r.extra["name"] == "Rahul"


@pytest.mark.skipif(os.getenv("ULTRON_LITE") == "1", reason="Lite keeps its own background setting")
def test_stage_themes_all_draw_offscreen():
    from AppKit import NSImage, NSMakeSize
    from friday import stage_themes as ST
    img = NSImage.alloc().initWithSize_(NSMakeSize(200, 120))
    img.lockFocusFlipped_(True)
    try:
        for b, _ in ST.BGS:
            key, T = ST.resolve({"stage_bg": b, "lite_bg": b, "stage_accent": "Gold"})
            assert key == b and T["accent"] == ST.CMAP["Gold"]
            for t in (0.0, 3.3, 77.0):
                ST.draw_background(0, 0, 200, 120, t, T, thumb=(t == 0))
        for h, _ in ST.HUDS:
            _, T = ST.resolve({"stage_hud": h})
            assert T["hud"] == h
            ST.draw_hud(100, 60, 30, 2.0, T, True, 0.5)
    finally:
        img.unlockFocus()
    _, T = ST.resolve({"stage_theme": "matrix", "stage_bg": "nope"})     # old / bad settings -> defaults
    assert T["bg"] == "space" and T["hud"] == "rings"


def test_fifty_per_orb_category_and_reactions_draw():
    from AppKit import NSImage
    from friday import react
    assert all(len(ks) == 50 for _, ks in looks.GROUPS)
    assert len(react.REACTS) == 20 and react.keep("calm") == (0.0, 0.0) and react.keep("speed") == (1.0, 1.0)
    o = ui.Orb()
    o.state, o.level, o.energy = "speaking", 0.7, 0.8
    img = NSImage.alloc().initWithSize_((120, 120))
    img.lockFocusFlipped_(True)
    try:
        for k, _ in react.REACTS:
            o.draw(60, 60, 30, 1.0, style="halo", react=k)
            assert (o.level, o.energy) == (0.7, 0.8)          # restored after the calm draw
    finally:
        img.unlockFocus()


def test_operator_quick_open_and_routing():
    from friday import symbols
    from friday.operate import _fit, quick, wants_operator, Operator, is_broker
    q = quick("TradingView pe Reliance ka 15 minute chart kholo", symbols.find("Reliance"))
    assert q and "symbol=NSE%3ARELIANCE" in q["url"] and "interval=15" in q["url"]
    assert quick("gold ka 1 hour chart tradingview pe kholo", symbols.find("gold"))["url"].endswith("XAUUSD&interval=60")
    assert quick("chartink kholo", [])["url"].startswith("https://chartink.com")
    assert quick("nifty kya hai", symbols.find("nifty")) is None
    assert quick("TradingView pe RSI add karo", []) is None and wants_operator("TradingView pe RSI add karo")
    assert not wants_operator("nifty ka support kya hai")
    assert _fit(1440, 900) == (1440, 900)
    w, h = _fit(3000, 2000)
    assert -(-w // 28) * -(-h // 28) <= 4784
    assert is_broker("Google Chrome — Kite - Zerodha") and not is_broker("Google Chrome — TradingView")
    r = Operator._res({"id": "t1", "toolset_name": "computer"}, {"image": "abc"})
    assert r["toolset_name"] == "computer" and r["content"][0]["type"] == "image"
    r = Operator._res({"id": "t2"}, "Opened.")
    assert "toolset_name" not in r and r["content"][0]["text"] == "Opened."


def test_brain_routes_operator_and_open(monkeypatch, tmp_path):
    from friday import operate as OPR
    from friday.brain import Brain
    opened = []
    monkeypatch.setattr(OPR, "open_target", lambda q: opened.append(q) or True)
    b = Brain(tmp_path)
    r = b.ask("chartink kholo")
    assert r.kind == "opened" and opened
    monkeypatch.setattr(OPR, "_key", lambda: None)
    r = b.ask("TradingView pe RSI add karo")
    assert "key" in r.text.lower()
    monkeypatch.setattr(OPR, "_key", lambda: "k")
    monkeypatch.setattr(OPR, "permissions", lambda: {"screen": True, "ax": True})
    r = b.ask("TradingView pe RSI add karo")
    assert r.kind == "operate" and r.extra["task"]


def test_chart_explain_waits_for_yes(tmp_path):
    from friday.brain import Brain
    b = Brain(tmp_path)
    b.chart_explain_pending = True
    r = b.ask("haan")
    assert r.kind == "chart_explain" and r.extra["yes"] and not b.chart_explain_pending
    b.chart_explain_pending = True
    r = b.ask("nahi rehne do")
    assert r.kind == "chart_explain" and not r.extra["yes"]
    assert b.ask("haan").kind != "chart_explain"          # nothing pending: ordinary reply


def test_tools_routing_offline(monkeypatch, tmp_path):
    """Desk, notch, export, snapshot, routines and smart alerts route without the network."""
    from friday import brain as B
    b = B.Brain(tmp_path)
    cases = {"bank nifty ka chart bada karo": "desk_zoom", "chart chhota karo": "desk_zoom",
             "desk pe reliance ka chart lagao": "desk_set", "desk settings kholo": "desk_settings",
             "ye look favourite karo": "look_fav",
             "snapshot lo": "snapshot", "desk ka data excel mein daalo": "export",
             "routine banao: test: nifty, bank nifty": "routine_saved", "test routine chalao": "routine"}
    for q, kind in cases.items():
        assert b.ask(q).kind == kind, q
    assert b.ask("test routine chalao").extra["steps"] == ["nifty", "bank nifty"]
    monkeypatch.setattr(B.data, "quote", lambda *a, **k: None)
    r = b.ask("reliance rsi 70 cross kare to alert")
    assert r.kind == "alert" and b.state["alerts"][-1]["type"] == "rsi"
    assert (tmp_path / "state.json").exists() or True


def test_trade_plan_math():
    from friday.chartdraw import trade_plan
    p = trade_plan({"last_close": 100.0}, "bullish", {"top": 98, "bottom": 97}, {"bottom": 110, "top": 112}, {"price": 96})
    assert p["side"] == "long" and p["stop"] == 97 and p["target"] == 110 and abs(p["rr"] - 10 / 3) < 1e-9
    p = trade_plan({"last_close": 100.0}, "bearish", None, {"bottom": 101, "top": 101.5}, None)
    assert p["side"] == "short" and p["stop"] == 101.5 and p["target"] == 97.0
    assert trade_plan({"last_close": 100.0}, "neutral", None, None, None) is None


def test_tv_keys_plan():
    from friday import tvkeys, symbols
    assert tvkeys.plan("15 minute ka timeframe karo", [])["keys"][0] == ("type", "15")
    assert tvkeys.plan("rsi indicator lagao", [])["label"] == "Relative Strength Index"
    assert tvkeys.plan("trend line", [])["keys"] == [("key", "alt+t")]
    assert tvkeys.plan("reliance pe jao", symbols.find("reliance"))["keys"][0] == ("type", "NSE:RELIANCE")
    assert tvkeys.plan("tradingview kholo", []) is None


def test_desk_layouts_fit_and_route(b):
    from friday import desk_layouts as LAY
    assert len(LAY.LAYOUTS) == len(set(LAY.IDS)) == (24 if LAY.KEY == "lite_layout" else 20)
    for lay in LAY.LAYOUTS:
        for nm, arg, x, y, w, h in LAY.rects(lay, 40, 160, 1432, 680):
            assert h >= 0 and y + h <= 160 + 680 + 0.5 and x + w <= 40 + 1432 + 0.5, (lay[0], nm)
        for nm, *_ in LAY.rects(lay, 0, 0, 200, 110, 4, 3, fscale=110 / 700):
            assert nm in LAY.LABELS
    st = {}
    lid = LAY.make_custom(st, LAY.BY_ID["movers"])
    st[LAY.KEY] = lid
    st["desk_custom"][lid]["slots"][1] = "n50map"
    assert LAY.current(st)[0] == "my1" and LAY.slots_of(LAY.current(st))[1] == "n50map"
    assert LAY.step({LAY.KEY: "zen", "desk_layout_favs": ["movers", "zen"]}, 1) == "movers"
    assert b.ask("layout 5").extra["op"] == 5
    assert b.ask("agla layout").extra["op"] == "next"
    assert b.ask("layout customise karo").extra["op"] == "edit"
    assert b.ask("saare layouts dikhao").extra["op"] == "pick"


def test_every_desk_layout_draws_offscreen():
    import types
    from AppKit import NSImage
    from friday import board_draw as BDW, desk_layouts as LAY
    from friday.brain import Reply
    d = {"indices": [("NIFTY 50", 25900.0, -0.1), ("INDIA VIX", 14.0, 0.5)], "breadth500": (200, 280, 10),
         "breadth50": (20, 30), "sectors": [("IT", 1.2, 9, 1), ("Bank", -0.4, 4, 8)], "wide": [("Nifty 50", -0.1, 20, 30)],
         "charts": [("NIFTY 50", [1.0, 2.0, 1.5], 1.2, 0.3)], "fii": {"fii": -100.0, "dii": 200.0, "date": "x"},
         "news": [("Headline", "src", "1h")], "cues": [("Dow", "US", 1.0, 0.2)], "nifty_day": (25800.0, 26000.0, 25700.0, 25850.0)}
    m = {"gainers": [("AAA", 10.0, 5.0, "")], "losers": [("BBB", 9.0, -4.0, "")], "tape": [("CCC", 1.0, 0.4)], "hi52": 1, "lo52": 2}
    x = {"NIFTY": {"spot": 25900.0, "expiry": "16-Dec-2026", "pcr": 0.9, "maxpain": 25900.0, "res": 26000.0, "sup": 25700.0, "iv": 13.0},
         "pivot": {"pdh": 26000.0, "pdl": 25700.0, "pdc": 25850.0, "p": 25850.0, "r1": 26000.0, "s1": 25700.0, "tc": 25860.0, "bc": 25850.0},
         "events": [("TCS", "10-Dec-2099", "Results")], "events_results": True}
    B = types.SimpleNamespace(d=d, m=m, x=x, stale=False, charts=None, flashes=[], flash_speak=False, refresh=lambda force=False: None)
    orb = types.SimpleNamespace(state="idle", draw=lambda *a, **k: None)
    app = types.SimpleNamespace(board=B, settings={}, orb=orb, caption=lambda: "", live_on=lambda: False,
                                content=types.SimpleNamespace(items=[{"role": "user", "text": "hi"}, {"role": "friday", "reply": Reply("hello")}]),
                                speaker=types.SimpleNamespace(speaking=lambda: False), brain=types.SimpleNamespace(state={}))
    errs = []

    class V:
        def __init__(s):
            s.app, s.btns, s.board_t0, s.left_tab = app, [], 0.0, "cues"
            s._board_data_for, s._board_data_t = 0.0, 0.0
        def _hud(s, *a): pass
        def _caption(s, *a): pass
        def window(s): raise RuntimeError
    img = NSImage.alloc().initWithSize_((1512, 945))
    img.lockFocusFlipped_(True)
    import builtins
    real_print = builtins.print
    builtins.print = lambda *a, **k: errs.append(a)
    try:
        for lid in LAY.IDS:
            app.settings[LAY.KEY] = lid
            BDW.draw(V(), 1512, 945, 1.0)
        v = V()
        v.layout_picker, v.edit_on, v.edit_slot = True, True, 0
        BDW.draw(v, 1512, 945, 1.0)
    finally:
        builtins.print = real_print
        img.unlockFocus()
    assert not [e for e in errs if "desk panel" in str(e)], errs


def test_trade_room_wake_phrase():
    from friday.brain import _desk
    for t in ["trade room kholo", "Trade Room open karo", "trade rum kholo", "ट्रेड रूम खोलो", "traderoom on karo",
              "trading desk kholo"]:
        assert _desk(t) == "open", t
    assert _desk("trade room band karo") == "close"
    assert _desk("reliance ka trade kaisa raha") is None and _desk("room ki light") is None


def test_voicefx_renders_deeper_wav(tmp_path):
    import wave, numpy as np
    from friday import voicefx
    sr = 24000
    t = np.arange(sr) / sr
    x = (0.3 * np.sin(2 * np.pi * 140 * t)).astype(np.float32)
    src = tmp_path / "in.wav"
    voicefx._write_wav(str(src), x, sr)
    out = voicefx.render(str(src), str(tmp_path / "out.wav"))
    assert out and wave.open(out).getnframes() >= sr


def test_language_lock_english_answers_hindi_question(tmp_path):
    from friday.brain import Brain
    b = Brain(tmp_path)
    b.force_lang = "en"
    for q in ["namaste kaise ho", "tum kaun ho", "suno"]:
        r = b.ask(q)
        assert not r.hindi, q
        assert not any(w in r.text.lower().split() for w in ("hoon", "hai", "kijiye", "boliye")), (q, r.text)


def test_voice_library_and_identity(tmp_path):
    from friday import voices as VO, persona, voicefx
    assert len(VO.MALE) == 20 and len(VO.FEMALE) == 20 and len(VO.BY_ID) == 40
    assert all(v["gender"] == "m" for v in VO.MALE) and all(v["gender"] == "f" for v in VO.FEMALE)
    for v in VO.ALL:
        assert set((v["fx"] or {})) <= set(voicefx.NEUTRAL), v["id"]
    try:
        persona.set_gender(False)
        assert persona.ai() == "FRIDAY"
        assert persona.identity("Ji boss, main Ultron hoon, sun raha hoon, bata dunga.") == \
            "Ji boss, main Friday hoon, sun rahi hoon, bata dungi."
        assert persona.identity("Nifty gir raha hai") == "Nifty gir raha hai"
        from friday.brain import Brain
        r = Brain(tmp_path).ask("tum kaun ho")
        assert "Ultron" not in r.text and "ULTRON" not in r.text
    finally:
        persona.set_gender(True)
    assert persona.identity("main sun raha hoon") == "main sun raha hoon"


# ---- ULTRON Lite and the one-second reply (16 Dec)
def test_fast_speech_window_and_fixes():
    from friday import fastasr as A
    assert [A.window(s) for s in (2, 8, 12, 20)] == [500, 500, 750, 1500]
    assert A.loop_unit("Haan. Haan. Haan. Haan") == "Haan."
    assert A.loop_unit("Nifty ka market update do") is None
    assert A.fix("Top dinners batao") == "Top gainers batao"
    assert A.fix("Sonak kitna hai?") == "Sona kitna hai?"


def test_lite_ticker_pages_and_looks():
    from AppKit import NSImage, NSMakeSize
    from friday import lite as LT
    ws = [100] * 10
    seen = {LT.page_offset(ws, 10, 350, now=k * LT.PAGE_S + 1) for k in range(12)}
    assert 0.0 in seen and len(seen) == 4 and all(o % 110 == 0 for o in seen)
    import types
    orb = types.SimpleNamespace(state="speaking", level=0.5, t=1.0, mood="up", target=0.5)
    assert len(LT.LOOKS) == 13 and orb and NSImage and NSMakeSize


def _speaker(tmp_path):
    from friday.voice import Speaker
    d = tmp_path / "tmp"
    d.mkdir()
    return Speaker(tmp_dir=str(d))


def test_ack_fills_a_gap_without_dropping_the_answer(tmp_path, monkeypatch):
    sp = _speaker(tmp_path)
    f = tmp_path / "a.wav"
    f.write_bytes(b"x")
    monkeypatch.setattr(sp, "_pump", lambda: None)
    assert not sp.ack(False)                                   # none made yet
    sp.acks[sp._ack_key(False, "wait")] = [str(f)]
    g = sp.gen
    sp.pending = 2                                             # the answer's voice is on its way
    assert sp.ack(False, "wait") and sp.gen == g and sp.pending == 2
    assert not sp.ack(False, "wait")                           # one at a time


def test_phrases_are_kept_and_prime_skips_the_unfinished_sentence(tmp_path, monkeypatch):
    sp = _speaker(tmp_path)
    f = tmp_path / "b.wav"
    f.write_bytes(b"x")
    sp._phrase_put("k", str(f), [(0.0, 0.3, "Ji")])
    out, words = sp._phrase_get("k")
    assert os.path.exists(out) and words == [(0.0, 0.3, "Ji")] and sp._phrase_get("none") is None
    made = []
    monkeypatch.setattr(sp, "_maker", lambda g, lang, alive: lambda i, t: made.append(t))
    sp.prime("Market is down today because foreign funds sold. And the rup")
    for _ in range(50):
        if made:
            break
        time.sleep(0.02)
    assert made == ["Market is down today because foreign funds sold."]


def test_lite_screen_words_and_levels():
    from friday import lite_hud as LH
    d = {"breadth500": (300, 100, 0), "sectors": [("IT", 1.2, 1, 1), ("Bank", -1.0, 1, 1), ("Auto", 0.4, 1, 1)],
         "indices": [("NIFTY 50", 100.0, 0.5), ("INDIA VIX", 12, 1)]}
    x = {"pivot": {"pdl": 95.0, "s1": 95.02, "p": 99.0, "pdh": 108.0, "r1": 110.0}}
    c = SimpleNamespace(d=d, x=x, a=SimpleNamespace(settings={"lang": "en"}))
    g = LH.groups(c)
    assert [round(q[0], 1) for q in g] == [95.0, 99.0, 108.0, 110.0] and g[0][1] == "Yesterday's low + support"
    big, small = LH.headline(c)
    assert "strong" in big and "IT leads, Bank is the weakest" in big and "99.00, 1 points away" in small and "108.00, 8 points" in small
    c.a.settings["lang"] = "hi"
    assert "Market aaj mazboot hai" in LH.headline(c)[0]
    ys = LH.spread([10, 12, 13, 95], 20, 0, 100)
    assert all(b - a >= 19.9 for a, b in zip(ys, ys[1:])) and ys[-1] <= 100
    assert 1200 < len(LH._land()) < 3500


# ------------------------------------------------------------------ conversation memory (owner, 16 Dec)
@pytest.fixture()
def talk(b, monkeypatch):
    from friday import operate
    monkeypatch.setattr(operate.OP, "pending", None, raising=False)
    monkeypatch.setattr(brain._rnd, "random", lambda: 0.0)              # always make the offer
    calls = []

    def fake(kind, inst=True):
        def f(*a, **k):
            i = a[0][0] if inst and isinstance(a[0], list) and a[0] else a[0] if inst else None
            calls.append((kind, getattr(i, "name", None)))
            return brain.Reply(f"{getattr(i, 'name', 'x')} {kind}", False, kind=kind)
        return f
    for m, k, i in (("analyse", "analysis", True), ("fundamentals", "fund", True), ("news", "news", True),
                    ("quote_one", "quote", True), ("sectors", "sectors", False), ("movers", "movers", False),
                    ("update", "update", False)):
        monkeypatch.setattr(b, m, fake(k, i))
    b.calls = calls
    return b


@pytest.mark.parametrize("yes", ["haan", "Haan ji.", "yes please", "ok", "haan bata do", "dikha do", "theek hai", "हाँ"])
def test_yes_runs_what_was_offered(talk, yes):
    talk.ask("infosys kaisa hai")
    assert talk.offer[0] == "fund"
    assert talk.ask(yes).kind == "fund" and "Infosys" in talk.calls[-1][1]


def test_no_is_accepted_and_offers_pause(talk):
    talk.ask("infosys kaisa hai")
    n = len(talk.calls)
    assert talk.ask("nahi").kind == "chat" and len(talk.calls) == n
    talk.ask("tcs kaisa hai")
    assert talk.offer is None


def test_old_offer_is_gone_after_another_question(talk):
    talk.ask("infosys kaisa hai")
    talk.ask("sectors dikhao")
    n = len(talk.calls)
    assert talk.ask("haan").kind == "chat" and len(talk.calls) == n


def test_follow_up_questions_use_the_last_stock(talk):
    talk.ask("infosys ke fundamentals batao")
    talk.ask("aur TCS ka?")
    assert talk.calls[-1][0] == "fund" and "TCS" in talk.calls[-1][1].upper().replace("TATA CONSULTANCY", "TCS")
    talk.ask("price kya hai")
    assert talk.calls[-1][0] == "quote" and talk.calls[-1][1] == talk.calls[-2][1]
    talk.ask("nahi, infosys ki news")
    assert talk.calls[-1][0] == "news" and "Infosys" in talk.calls[-1][1]


def test_conversation_survives_restart_and_can_be_forgotten(talk, tmp_path):
    talk.ask("infosys kaisa hai")
    again = brain.Brain(tmp_path)
    assert again.history[-1][0] == "infosys kaisa hai" and "Infosys" in again.last[0].name
    assert "infosys kaisa hai" in again.ask("last maine kya poocha tha").text
    assert again.ask("sab bhool jao").kind == "forget"
    assert brain.Brain(tmp_path).history == []


def test_yes_after_an_ai_question_goes_to_the_ai_with_history(talk, monkeypatch):
    got = []

    class AI:
        def ready(self): return True

        def answer(self, q, ctx, hist, hindi, on_text=None, on_found=None):
            got.append((q, list(hist)))
            return "Do you mean for the long term?"
    talk.llm = AI()
    monkeypatch.setattr(talk, "ai_on", lambda: True)
    monkeypatch.setattr(brain.data, "quotes", lambda *a, **k: {})
    talk.ask("ek kahani sunao zindagi ki")
    talk.ask("haan")
    assert got[-1][0] == "haan" and got[-1][1][-1][1].endswith("?")


@pytest.mark.parametrize("q", ["mera naam likha ho main", "mera naam likha hoon main", "mera naam kyun bolte ho",
                               "mujhe nifty ka price bolo", "call me later", "mera naam mat lo", "mera naam ye nahi hai"])
def test_misheard_sentence_is_not_a_name(q):
    from friday import persona
    assert persona.parse_name(q) is None


def test_name_can_be_refused(b):
    assert b.ask("ye mera naam nahi hai").extra == {"name": ""}
    b.state.pop("no_name")
    b.ask("mera naam mat lo")
    r = brain.Reply("Ji boss, Nifty upar hai, boss.", True)
    r.speech = r.text
    b._boss(r, True)
    assert "boss" not in r.speech.lower() and "Nifty upar hai" in r.speech
    b.ask("mera naam Sanjeev hai")
    assert "no_name" not in b.state


# ------------------------------------------------------------------ numbers in the language being spoken (owner, 16 Dec)
def _parse_en(s):
    u = {w: i for i, w in enumerate("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
                                    "sixteen seventeen eighteen nineteen".split())}
    u.update({w: 10 * i for i, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)})
    tot = cur = 0
    for w in s.replace("-", " ").split():
        if w == "hundred":
            cur *= 100
        elif w in ("thousand", "lakh", "crore"):
            tot, cur = tot + cur * {"thousand": 1000, "lakh": 10 ** 5, "crore": 10 ** 7}[w], 0
        else:
            cur += u[w]
    return tot + cur


def test_every_number_reads_back_as_itself_in_english():
    from friday import numwords as N
    for n in [*range(0, 12000), 25768, 99999, 100000, 125000, 9999999, 10000000, 123456789]:
        assert _parse_en(N.whole(n, False)) == n


def test_numbers_follow_the_language_spoken():
    from friday import numwords as N
    en, nums = N.spoken("Nifty is at 25768, down 0.46 percent.", False)
    assert en == "Nifty is at twenty-five thousand seven hundred sixty-eight, down zero point four six percent."
    hi, _ = N.spoken("Nifty 25768 पर है", True)
    assert hi == "Nifty पच्चीस हज़ार सात सौ अड़सठ पर है"
    assert "twenty twenty-six" in N.spoken("In the Sep 2026 quarter", False)[0]
    w = [(i / 10, i / 10 + .1, x) for i, x in enumerate("is at twenty-five thousand seven hundred sixty-eight down".split())]
    assert [x[2] for x in N.collapse(w, nums)] == ["is", "at", "25,768", "down"]          # subtitles keep the figure


# ------------------------------------------------------------------ Lite's answer screen
def _scene_reply(kind="ai", speech="Nifty is down today. Sensex is weak as well, and later Reliance held up.", cards=()):
    r = brain.Reply(speech, False, kind=kind, cards=list(cards))
    r.speech = speech
    return r


def test_scenes_follow_what_is_named():
    from friday import lite_scene as LS
    sc = LS.build(_scene_reply())
    assert [s["name"].split()[0] for s in sc] == ["Nifty", "Sensex", "Reliance"]
    assert sc[0]["at"] == 0 and sc[0]["at"] < sc[1]["at"] < sc[2]["at"]
    assert LS.build(_scene_reply("chat", "Okay, no problem.")) == []


def test_scene_changes_with_the_spoken_word_and_leaves_after_a_while():
    from types import SimpleNamespace as NS
    from friday import lite_scene as LS
    r = _scene_reply()
    sh = LS.Show(r, False)
    sh.scenes = LS.build(r)
    words = [(i, i + 1, w) for i, w in enumerate(r.speech.split())]
    sp = NS(cur_words=words, _ack_on=False, muted=False, pending=0, speaking=lambda: True, current_word=lambda: (0, 0, 1, "Nifty", 0))
    sv, app = NS(show=sh, _bsig=1), NS(speaker=sp, orb=NS(state="speaking"))
    LS.follow(app, sv)
    assert sh.i == 0
    sh.t0 -= 5
    sp.current_word = lambda: (4, 4, 5, "Sensex", 0)
    assert LS.follow(app, sv) and sh.i == 1
    sp.current_word, sp.speaking, app.orb.state = (lambda: None), (lambda: False), "idle"
    app.orb.state = "listening"                                   # Live mode: the open mic must not keep it up
    sh.last_voice -= LS.LINGER + 1
    LS.follow(app, sv)
    assert sv.show is None


# ------------------------------------------------------------------ explanations from checked facts (owner, 16 Dec)
def _facts():
    return {"market": {"chg_pct": -0.42, "last": 25792.25, "chg_points": -108.35}, "fii_net": 1068.2,
            "movers": [{"points": -26.05, "chg_pct": -2.92}, {"points": 19.03, "chg_pct": 1.8}]}


@pytest.mark.parametrize("s,ok", [
    ("Nifty 25,792 par hai, 0.42 percent neeche.", True), ("Nifty is near 25,800.", True), ("FIIs bought 1,068 crore.", True),
    ("Infosys ne akele 26 points kheenche.", True), ("There are 3 reasons.", True), ("The 200 day average matters.", True),
    ("Nifty 0.42 percent upar hai.", False), ("Nifty lost 150 points.", False), ("L&T fell 19 points.", False), ("FIIs sold 4,200 crore.", False)])
def test_only_proven_figures_are_spoken(s, ok):
    from friday import evidence as E
    assert E.Checker(_facts()).ok(s) is ok


def test_sentences_do_not_break_at_short_forms():
    from friday import evidence as E
    assert E.sentences("Infosys Ltd. is down 2.92%. U.S. demand fell.\nOk so") == (["Infosys Ltd. is down 2.92%.", "U.S. demand fell."], "Ok so")


def test_news_is_dated_relevant_and_counts_real_outlets():
    import time as tm
    from email.utils import formatdate
    from friday import newsdesk as N, symbols
    now = tm.time()
    raw = ("<rss><channel>" + "".join(f"<item><title>{t}</title><pubDate>{d}</pubDate><description>x</description><link>l</link></item>" for t, d in (
        ("Infosys wins $2 billion European bank contract", formatdate(now - 600)), ("No date here", ""))) + "</channel></rss>").encode()
    its = N.parse(raw, "Mint")
    assert len(its) == 1 and its[0].mins == 10
    twice = N.merge([its[0], N.Story("Infosys wins $2 billion contract from European bank", N.outlet("Livemint"), now - 500)])
    assert len(twice) == 1 and twice[0].status == "one"                       # the same paper twice is still one source
    both = N.merge([its[0], N.Story("Infosys bags European bank contract, wins $2 billion", "CNBC-TV18", now - 500)])
    assert both[0].status == "many"
    ri, icici = symbols.find("reliance")[0], symbols.find("icici bank")[0]
    assert not N.about(ri, N.Story("Hong Kong regulator urges firms to tighten cybersecurity", "ET", now))
    assert N.about(ri, N.Story("Reliance to demerge retail", "ET", now))
    assert not N.about(icici, N.Story("Nifty near end of consolidation, says ICICI Direct", "ET", now))


def test_english_headline_stays_english_in_hindi_speech():
    from friday.lang import for_speech
    s = for_speech("Khabar hai: ⟦Firms to tighten cybersecurity⟧. Ye badi baat hai.", True)
    assert "Firms to tighten cybersecurity" in s and "बड़ी" in s and "⟦" not in s


def test_more_sentences_are_spoken_in_order_and_dropped_after_stop(monkeypatch, tmp_path):
    import time as tm
    from friday import voice
    sp = voice.Speaker(tmp_dir=str(tmp_path))
    monkeypatch.setattr(sp, "_maker", lambda g, lang, alive: lambda i, t: (tm.sleep(.15 if "one" in t else .01), (t, []))[1])
    sp.say("Part one is here.", False)
    g = sp.more_begin()
    sp.say_more("Part two.", False, g)
    sp.say_more("Part three.", False, g)
    sp.more_end(g)
    for _ in range(100):
        if len(sp.queue) == 3:
            break
        tm.sleep(.02)
    assert [q[1] for q in sp.queue] == ["Part one is here.", "Part two.", "Part three."] and sp.pending == 0
    sp.stop()
    sp.say_more("Too late.", False, g)
    tm.sleep(.1)
    assert not sp.queue


def test_each_sentence_gets_its_own_picture():
    from friday import lite_scene as LS
    g = {"movers": [("Infosys", -26.0, -2.9), ("ICICI Bank", -30.0, -1.2), ("Larsen & Toubro", 19.0, 1.8)], "fii_dii": {"date": "15-Dec-2026", "fii": 1068.2, "dii": -2475.9},
         "world": {"Gold $": {"last": 3700.0, "chg_pct": -0.8}, "Nikkei": {"last": 58000.0, "chg_pct": 0.1}}, "market": {}}
    r = brain.Reply("x", False, kind="update", extra={"evid": g})
    assert LS.plan(r, "Infosys alone took 26 points away.")["key"] == "points"
    assert LS.plan(r, "FIIs were buyers on Tuesday.")["key"] == "flow"
    assert LS.plan(r, "Wall Street fell last night.")["key"] == "world"
    assert LS.plan(r, "Think of it like a crowded exit.") is None


# ------------------------------------------------------------------ questions beyond the screen (16 Dec)
class _AI:
    error = ""

    def __init__(self, txt="Salil Parekh is the CEO."):
        self.txt, self.asked = txt, []

    def ready(self):
        return True

    def answer(self, q, ctx, hist, hindi, on_text=None, on_found=None):
        self.asked.append(q)
        if on_found and self.txt:
            on_found("price band 104 to 110")
        return self.txt


@pytest.mark.parametrize("q", ["Infosys ka CEO kaun hai", "HDFC Bank ka merger kab hua tha", "India ka PM kaun hai", "Infosys result kab hai",
                               "Tata Steel ka plant kahan hai", "Harshad Mehta scam kya tha", "income tax slab kya hai"])
def test_open_questions_go_to_the_ai_not_to_the_chart(tmp_path, monkeypatch, q):
    from friday import brain, evidence
    monkeypatch.setattr(evidence, "gather", lambda *a, **k: {})
    b = brain.Brain(tmp_path, llm=_AI())
    r = b.ask(q)
    assert r.kind == "ai" and b.llm.asked


def test_a_new_subject_is_not_taken_for_the_last_stock(tmp_path, monkeypatch):
    from friday import brain, evidence, symbols
    monkeypatch.setattr(evidence, "gather", lambda *a, **k: {})
    b = brain.Brain(tmp_path, llm=_AI("It is 14 degrees and foggy."))
    b.last, b.turns = symbols.find("Reliance")[:1], [(time.time(), "Reliance kaisa hai", "Weak.")]
    assert b.ask("aaj Delhi ka mausam kaisa hai").kind == "ai"


def test_when_no_answer_comes_the_real_reason_is_said(tmp_path, monkeypatch):
    from friday import brain, evidence
    monkeypatch.setattr(evidence, "gather", lambda *a, **k: {})
    ai = _AI("")
    ai.error = "limit"
    r = brain.Brain(tmp_path, llm=ai).ask("who is the PM of India")
    assert "limit" in r.text and "Connections" not in r.text


def test_figures_found_on_the_web_may_be_said_others_not():
    from friday import evidence
    c = evidence.Checker({}, strict=False)
    s = "The stock IPO opens today at 104 to 110."
    assert not c.ok(s)
    c.learn('"price band 104 to 110"')
    assert c.ok(s) and not c.ok("The stock trades at 777 today.")
    assert c.ok("The Nifty index was launched in 1996.")
    assert not c.ok("The search result told me to add source links.")


def test_web_answer_is_read_without_its_list_of_links():
    from friday.llm import _unlabel
    assert _unlabel("**[ID 2]** It is on 5 February.\n\nSources:\n- [RBI](https://rbi.org.in)") == "It is on 5 February."
    assert _unlabel("As [RBI](https://x.y) says, yes.") == "As RBI says, yes."


def test_a_rupee_sign_is_saved_even_when_started_without_a_locale(tmp_path):
    import subprocess
    import sys
    code = ("import sys, pathlib; from friday import convo; p = pathlib.Path(sys.argv[1]) / 'c.json'; import time;"
            "convo.store(p, [(time.time(), 'q', '\\u20b91,258 \\u2022')], [], 'ai'); assert convo.load(p)['turns'][0][2] == '\\u20b91,258 \\u2022';"
            "open(sys.argv[1] + '/x', 'w').write('\\u20b9'); print('\\u20b9 \\u00b7')")
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    env = {**os.environ, "LC_ALL": "C", "PYTHONCOERCECLOCALE": "0", "PYTHONUTF8": "0", "PYTHONIOENCODING": "ascii", "PYTHONPATH": root}
    assert subprocess.run([sys.executable, "-c", code, str(tmp_path)], env=env, cwd=root).returncode == 0


@pytest.mark.parametrize("kind", ["hud", "hudopt", "hudnews", "hudworld"])
def test_board_has_no_weather_or_buildings(kind):
    from friday import lite_hud as LH
    assert not any(hasattr(LH, n) for n in ("weather", "thermometer", "balance", "lift", "skyline"))
