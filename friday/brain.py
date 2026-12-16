"""Ultron's brain: understands a market question (English, Hindi or Hinglish), fetches real numbers, answers short.

Rule-based first: every number comes from data.py / analysis.py / the on-screen chart reader, so answers are fast,
free and never invented. If an AI key is configured (llm.py), questions the rules cannot place go to the model
with the live numbers attached.
"""
from __future__ import annotations

import json
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable, Optional

from . import analysis, convo, data, evidence, glossary, news, newsdesk, session, symbols
from .lang import for_speech, indian, is_hindi, lvl, pct, px
from .symbols import Inst

POOL = ThreadPoolExecutor(max_workers=8)


_DESK = re.compile(r"(trading|treding|tradin|ट्रेडिंग)\s*(desk|dask|desc|disk|des|डेस्क|डिस्क)"
                   r"|\b(trade|trades|tread|tred|traid|trading|ट्रेड|ट्रेडिंग)\s*-?\s*(room|rooms|rum|roam|rom|ruum|रूम|रुम)\b"
                   r"|\btraderoom\b", re.I)
_CLOSE = re.compile(r"\b(band|bandh|close|exit|hatao|hata do|off|बंद)\b", re.I)


def _desk(text: str):
    """'trade room (or the old trading desk) kholo / chalu karo / on' -> 'open'; '... band karo / close / exit' -> 'close'; else None."""
    if not _DESK.search(text or ""):
        return None
    return "close" if _CLOSE.search(text) else "open"


class Stream:
    """Sentences made in the background; read them with a for loop."""
    def __init__(self, work):
        import queue
        self.q = queue.Queue()

        def run():
            try:
                work(self.q.put)
            except Exception as e:  # noqa: BLE001
                print("explanation:", repr(e)[:200], flush=True)
            self.q.put(None)
        threading.Thread(target=run, daemon=True).start()

    def __iter__(self):
        while (s := self.q.get()) is not None:
            yield s


@dataclass
class Reply:
    text: str
    hindi: bool = False
    speech: str = ""
    cards: list = field(default_factory=list)
    chips: list = field(default_factory=list)
    kind: str = "info"
    mood: str = "neutral"          # up | down | neutral: tints the orb
    extra: dict = field(default_factory=dict)
    more: Optional["Stream"] = None    # the explanation that follows, sentence by sentence

    def __post_init__(self):
        if not self.speech:
            self.speech = self.text


def L(hi: bool, en: str, hn: str) -> str:
    return hn if hi else en


import random as _rnd


def opener(hi: bool) -> str:
    return _rnd.choice(["", "", "Dekhiye. ", "Achha. ", "Theek hai. "] if hi else ["", "", "Alright. ", "Okay. ", "Sure. "])


def sp_px(x, unit=""):
    """A price the way a person says it: 1,327.10 -> 1327, 3.456 -> 3.46."""
    if x is None:
        return ""
    v = round(x) if abs(x) >= 100 else round(x, 2)
    return f"{v}" + (" rupees" if unit == "₹" else " dollars" if unit == "$" else "")


def sp_move(chg, hi):
    if chg is None:
        return ""
    a = abs(chg)
    if a < 0.05:
        return L(hi, "flat today", "aaj lagbhag flat hai")
    n = f"{a:.1f}"
    if hi:
        return f"aaj {n} percent {'upar' if chg > 0 else 'neeche'}"
    return f"{'up' if chg > 0 else 'down'} {n} percent today"


def word_in(t: str, words) -> bool:
    return any(re.search(r"(?<![\w])" + re.escape(w) + r"(?![\w])", t) for w in words)


W_STOP = ["stop", "chup", "bas", "ruko", "ruk jao", "shut up", "quiet", "cancel", "चुप", "बस", "रुको"]
W_GREET = ["hello", "hi", "hey", "namaste", "namaskar", "good morning", "good evening", "kaise ho", "how are you",
           "नमस्ते", "हेलो"]
SMALL = [
    (["thank", "thanks", "thank you", "shukriya", "dhanyavad", "dhanyawad", "thnx", "thx"],
     ("Anytime. Anything else on the market?", "Koi baat nahi! Market me aur kuch dekhna hai?")),
    (["how are you", "kaisi ho", "kaise ho", "kya haal", "how's it going", "kaisa chal raha hai tumhara"],
     ("All good, and watching the market for you. What would you like to check?",
      "Main badhiya hoon, aapke liye market pe nazar rakh raha hoon. Bataiye kya dekhna hai?")),
    (["good night", "shubh ratri", "bye", "alvida", "see you", "baad me baat"],
     ("Good night, boss. I'll be right here in the notch when you need me.", "Good night boss! Jab zarurat ho, main yahin notch me hoon.")),
    (["who made you", "kisne banaya", "who built you", "tumhe kisne", "creator"],
     ("I was built for Markets with Sanjeevv, to be a market analyst you can talk to.",
      "Mujhe Markets with Sanjeevv ke liye banaya gaya hai, taaki aap market ke baare me mujhse baat kar sakein.")),
    (["you are smart", "smart ho", "great job", "well done", "badhiya", "awesome", "shabash", "nice"],
     ("Thank you! What next?", "Shukriya! Aur kya dekhein?")),
    (["joke", "mazak", "chutkula", "funny"],
     ("A trader's favourite exercise? Jumping to conclusions, and then averaging down.",
      "Trader ki favourite exercise kya hai? Jaldi conclusion pe jump karna, aur phir average down karna.")),
    (["are you there", "suno", "sun rahi", "sun rahe", "sun raha", "listening", "hello ultron", "hey ultron", "ultron", "altron", "ultran", "अल्ट्रॉन", "hello friday", "hey friday", "friday"],
     ("Yes, I'm here. Go ahead.", "Ji, main sun raha hoon. Boliye.")),
    (["sorry", "maaf"], ("No problem at all.", "Koi baat nahi.")),
    (["good morning", "suprabhat"], ("Good morning, boss! Want a quick market update?", "Good morning boss! Market ka quick update doon?")),
]
W_HELP = ["help", "kya kar sakti", "kya kar sakte", "what can you do", "madad", "features", "kya kya"]
W_WHO = ["who are you", "kaun ho", "tum kaun", "your name", "tumhara naam", "naam kya"]
W_TIME = ["market open", "market khula", "market khulega", "market band", "is market open", "market closed",
          "kab khulega", "kab band", "time kya", "kitne baje", "holiday", "chhutti", "chutti", "trading hours"]
W_CHART = ["chart", "screen", "is chart", "ye chart", "mera chart", "this chart", "my chart", "चार्ट", "स्क्रीन"]
W_SCREEN = ["screen", "screen pe", "screen par", "is page", "ye page", "this page", "on my screen", "screen dekho",
            "screen dekh", "mere screen", "meri screen", "is screen", "ye screen", "what am i looking", "kya dikh",
            "dekh ke batao", "dekh kar batao", "screenshot", "स्क्रीन"]
W_EXPLAIN = ["kya hai", "kya hota", "kya hote", "what is", "what are", "meaning", "matlab", "explain", "samjhao",
             "samjha do", "define", "kise kehte", "means", "क्या है", "क्या होता"]
W_NEWS = ["news", "khabar", "khabren", "samachar", "headline", "headlines", "kya hua", "why is", "kyun gira",
          "kyon gira", "kyu gira", "kyun bhaga", "kyu bhaga", "kyon bhaga", "kyu chadha", "kyun chadha", "न्यूज़",
          "खबर", "what happened", "why did"]
W_GAIN = ["gainer", "gainers", "top gainers", "sabse zyada bhaga", "sabse zyada chadha", "kaun bhaga", "upar kaun",
          "top stocks", "best stocks", "winners", "sabse upar"]
W_LOSE = ["loser", "losers", "top losers", "sabse zyada gira", "kaun gira", "neeche kaun", "worst", "sabse neeche",
          "girne wale"]
W_SECTOR = ["sector", "sectors", "sectoral", "sector wise", "kaunsa sector", "konsa sector", "सेक्टर"]
W_GLOBAL = ["global", "world market", "us market", "american market", "america", "wall street", "asian market",
            "asia", "europe", "global cues", "duniya", "videshi"]
W_PRE = ["pre market", "premarket", "pre-market", "pre market analysis", "market khulne se pehle", "khulne se pehle",
         "gift nifty", "sgx nifty", "gap up", "gap down", "gap-up", "gap-down", "kaisa khulega", "kaise khulega",
         "opening kaisi", "market kaisa khulega", "kal kaisa khulega", "morning report", "opening call", "pre open report"]
W_POST = ["post market", "postmarket", "post-market", "post market analysis", "closing report", "market wrap",
          "end of day", "eod", "aaj kya hua", "aaj market me kya hua", "aaj market mein kya hua", "din kaisa raha",
          "aaj ka din", "day summary", "closing analysis", "band hone ke baad", "market close report", "closing kaisi"]
W_FII = ["fii", "dii", "fpi", "fii dii", "fii/dii", "foreign investors", "institutional flows", "videshi niveshak"]
W_COMMOD = ["commodity", "commodities", "metals", "mcx"]
W_UPDATE = ["market update", "update", "market kaisa", "market kaise", "market ka haal", "market summary", "summary",
            "aaj market", "market status", "market today", "how is the market", "how's the market",
            "market kya", "bazaar", "bazar", "share market", "stock market", "market me kya", "brief", "briefing",
            "बाज़ार", "मार्केट", "market ki halat", "market kaha"]
W_COMPARE = ["compare", "vs", "versus", "ya", "or", "better", "behtar", "mukabla", "muqabla", "comparison"]
W_RETURN = ["return", "returns", "performance", "saal", "year", "mahine", "month", "week", "hafte", "ytd",
            "1 saal", "pichle"]
W_ADVICE = ["kharidu", "khareedu", "kharid", "buy karu", "buy karun", "buy kru", "should i buy", "should i sell",
            "bechu", "bech du", "sell karu", "lena chahiye", "le lu", "le lun", "invest karu", "entry", "exit karu",
            "hold karu", "hold", "target kya", "target"]
W_DRAW = ["banao", "bana", "bana do", "banake", "bana ke", "dikhao", "dikha", "dikha do", "draw", "mark", "lagao",
          "laga", "laga do", "show", "plot", "identify", "batao", "dekh", "dekho", "find", "nikalo", "highlight"]
FOCUS = [
    ("stoploss", ["stop loss", "stoploss", "stop-loss", "sl", "stop kahan", "stop lagau", "stop lagaun"]),
    ("entry", ["entry", "kab kharidu", "kab khareedu", "kahan se lu", "kahan se lun", "buy kab", "kab lu", "kab lun",
               "where to buy", "when to buy", "entry kahan"]),
    ("target", ["target", "kahan tak ja", "kahan tak jayega", "kitna upar", "upside", "kitna jayega", "how high",
                "kahan tak", "kitna ja sakta"]),
    ("support", ["support", "neeche kahan", "kahan tak girega", "kitna girega", "downside", "girega", "bottom"]),
    ("resistance", ["resistance", "rukawat", "upar kahan ruk"]),
    ("rsi", ["rsi", "overbought", "oversold", "momentum"]),
    ("vwap", ["vwap"]),
    ("trend", ["trend"]),
]


def focus_of(t: str) -> Optional[str]:
    for k, ws in FOCUS:
        if word_in(t, ws):
            return k
    return None


W_FEEL = ["mood kharab", "mood off", "loss ho gaya", "loss karwa", "loss hua", "nuksaan ho", "dukhi", "pareshan",
          "tension", "frustrated", "frustrating", "sad", "upset", "gussa", "dar lag", "darr lag", "scared", "panic",
          "stress", "pagal ho", "bura din", "bad day", "lost money", "wiped out", "sl hit", "stop loss hit",
          "stoploss hit", "bahut loss", "heavy loss", "dil toot", "himmat"]
W_OUTLOOK = ["upar jayega", "neeche jayega", "niche jayega", "upar jaega", "neeche jaega", "girega kya", "chadhega",
             "kal market", "kal nifty", "tomorrow", "next week", "agle hafte", "prediction", "predict", "will market",
             "will nifty", "market kidhar", "nifty kidhar", "direction kya", "kya lagta hai market", "market ka mood",
             "bullish hai ya bearish", "bearish hai ya bullish", "outlook"]


W_BUSINESS = ["business", "kya karti", "kya karta", "kya karti hai", "kaise kamati", "kaise kamata", "paise kaise",
              "revenue kahan se", "segments", "segment", "moat", "competitor", "competitors", "competition",
              "management", "what does", "what do they do", "how does it make money", "company ke baare",
              "company kya", "business model", "kamai"]
W_RESEARCH = ["kya lagta", "kya lagta hai", "what do you think", "your view", "your opinion", "research", "deep dive",
              "deep", "poora", "pura", "puri", "poori", "sab kuch", "everything", "kala chittha", "kacha chittha",
              "kachcha chittha", "kala kachcha", "report", "scene", "opinion", "raay", "rai", "detail mein",
              "detail me", "in detail", "full analysis", "complete analysis", "full report", "thoroughly",
              "analyse kar", "analyze kar", "analyse karo", "analyze karo", "analysis karo", "investment",
              "invest karna", "advisor", "adviser", "worth buying", "good stock", "achha stock", "accha stock"]
W_ANALYSE = ["analyse", "analyze", "analysis", "trend", "level", "levels", "support", "resistance", "view", "outlook",
             "technical", "kaisa", "kaise", "kaisi", "lagta", "dikhta", "setup", "rsi", "ema", "vwap", "breakout",
             "bullish", "bearish", "momentum", "kya lag", "chal raha", "chal rha", "how is", "how's", "doing"]
W_PRICE = ["price", "rate", "bhav", "bhaav", "daam", "kitna", "kitne", "kitni", "quote", "ltp", "kahan hai",
           "kaha hai", "where is", "at what", "भाव", "कितना"]
W_PRONOUN = ["iska", "uska", "iski", "uski", "iske", "uske", "isme", "usme", "it", "its", "this", "that", "ye", "wo",
             "same", "इसका", "उसका"]
W_FUND = ["fundamental", "fundamentals", "research", "equity research", "valuation", "valuations", "pe ratio",
          "p/e", "results", "result", "quarterly", "quarter", "earnings", "profit", "sales", "revenue", "promoter",
          "promoters", "shareholding", "holding pattern", "roe", "roce", "debt", "company kaisi", "business",
          "long term", "longterm", "invest", "investment", "report", "deep analysis", "full analysis",
          "complete analysis", "pura analysis", "poora analysis", "detail me", "detailed", "margin", "margins",
          "book value", "dividend", "market cap", "mcap", "eps", "growth", "kamai", "munafa", "multibagger"]
W_FULL = ["full analysis", "complete analysis", "pura analysis", "poora analysis", "deep analysis", "research report",
          "report", "detail me", "detailed", "equity research", "sab kuch", "everything", "360", "overall analysis"]
W_WATCH = ["watchlist", "watch list", "meri list", "my list"]
W_ALERT = ["alert", "alarm", "batana jab", "bata dena", "notify", "yaad dila"]
W_MORE = ["aur batao", "aur bata", "aur samjhao", "explain more", "tell me more", "more detail", "more details",
          "detail me batao", "vistar se", "kyun", "kyu", "why", "matlab", "elaborate", "aur kuch", "go on", "continue",
          "samjhao", "samjha do", "explain"]
W_CHAIN = ["option chain", "optionchain", "options chain", "pcr", "put call ratio", "max pain", "maxpain",
           "open interest", "oi data", "call writing", "put writing", "straddle", "option data", "ऑप्शन चेन"]
W_INTRA = ["intraday", "intra day", "vwap", "opening range", "aaj ka move", "aaj ka chart", "aaj kaisa chal",
           "aaj kaisa chala"]
W_RESULT = ["result", "results", "earnings", "quarterly", "quarter number", "board meeting", "q1", "q2", "q3", "q4",
            "nateeja", "नतीजे", "रिजल्ट"]
W_EXPORT = ["excel", "export", "csv", "spreadsheet", "sheet me", "sheet mein", "numbers me", "numbers mein"]
W_SNAP = ["snapshot", "screenshot", "screen shot", "save chart", "chart save", "photo le", "photo lo", "chart ki photo"]
W_HISTORY = ["alert history", "alerts history", "purane alert", "kaunse alert baje", "fired alerts", "alert log"]
_ZOOM = re.compile(r"(chart|graph)\s*(ko\s*)?(bada|badaa|badha|big|bigger|zoom|expand|full|khol)", re.I)
_UNZOOM = re.compile(r"(chart|graph)?\s*(ko\s*)?(chhota|chota|small|wapas|vapas|band|close|hata)", re.I)
_LAYOUT = re.compile(r"\b(layout|layouts|lay out|template|templates|templet|templat|leiaut|ले आउट|लेआउट|टेम्पलेट)\b", re.I)
_DESKSET = re.compile(r"desk\s*(pe|par|me|mein)\s+.*(chart)\s*(lagao|laga do|rakho|daalo|daal do|set)", re.I)
_FAV = re.compile(r"(favou?rite|fav)\b", re.I)
W_SIZE = ["position size", "kitne share", "kitne shares", "quantity", "qty", "how many shares", "lot size",
          "risk per trade"]


class Brain:
    def __init__(self, data_dir: Path, chart_reader: Optional[Callable[[], Optional[dict]]] = None, llm=None,
                 screen_reader: Optional[Callable[[], Optional[dict]]] = None):
        self.dir = data_dir
        self.dir.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.state = self._load()
        self.chart_reader = chart_reader
        self.screen_reader = screen_reader
        self.llm = llm
        self.convo_path = self.dir / "conversation.json"
        mem = convo.load(self.convo_path)                 # what we talked about, also after a restart
        self.turns: list = mem["turns"]                   # (time, question, answer)
        self.last: list[Inst] = [Inst(*i) for i in mem["last"] if len(i) == 4]
        self.last_kind: str = mem["kind"]
        self.offer: Optional[tuple] = None                # (action, instrument) she just offered: "haan" runs it
        self.teach = False                                # the app sets this: answers go on with an explanation
        self.taught = False
        self.declined = 0                                 # after a "no" she stops offering for a few turns
        self.force_lang: Optional[str] = None     # "hi" | "en" | None (auto)

    # ------------------------------------------------------------- state (watchlist, alerts)
    def _load(self) -> dict:
        try:
            s = json.loads(self.state_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            s = {}
        if not isinstance(s, dict):
            s = {}
        s.setdefault("watchlist", [])
        s.setdefault("alerts", [])
        return s

    def save(self):
        """Atomic: write a temp file, then rename, so a crash mid-write never leaves a broken state file."""
        try:
            tmp = self.state_path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state, indent=1, ensure_ascii=False), encoding="utf-8")
            tmp.replace(self.state_path)
        except OSError as e:
            print("state save:", repr(e), flush=True)

    # ------------------------------------------------------------- entry
    def wants_chart(self, text: str) -> bool:
        """Quick guess, before answering, that this question is about the chart on screen."""
        t = (text or "").lower()
        found = symbols.find(t)
        if word_in(t, W_CHART) and (not found or word_in(t, ["screen", "is chart", "ye chart", "mera chart",
                                                              "this chart", "my chart"])):
            return True
        # "order blocks dikhao", "Fibonacci laga do", "institutional zones banao": a drawing request on the chart
        from .chartdraw import wanted
        if not found and word_in(t, W_DRAW) and word_in(t, ["technical analysis", "chart analysis", "analysis",
                                                              "ta", "analyse", "analyze"]):
            return True
        return bool(not found and not word_in(t, W_EXPLAIN) and word_in(t, W_DRAW) and wanted(t))

    def ask(self, text: str) -> Reply:
        text = (text or "").strip()
        hi = is_hindi(text) if self.force_lang is None else self.force_lang == "hi"
        try:
            r = self._follow_up(text, hi) or self._route(self._resolved(text), hi)
        except Exception as e:                       # never crash the assistant on one bad answer
            r = Reply(L(hi, f"Something went wrong while answering ({type(e).__name__}). Try once more.",
                        f"Jawab dete waqt kuch gadbad hui ({type(e).__name__}). Ek baar phir poochiye."), hi)
        r.hindi = hi
        if r.speech == r.text:
            r.speech = for_speech(r.text, hi)
        self._teach(text, r, hi)
        self.taught = r.more is not None
        offer = self._offer(r, hi) if r.more is None else ""
        self._boss(r, hi)
        from . import persona
        if not persona.MALE:                         # a female voice: FRIDAY's name and feminine Hindi everywhere
            r.text, r.speech = persona.identity(r.text), persona.identity(r.speech)
            r.cards, r.chips = persona.identity_deep(r.cards), persona.identity_deep(r.chips)
        if r.cards:
            self.last_reply = r
        if r.kind not in ("stop", "forget"):
            said = r.text if not offer or offer in r.text else f"{r.text}\n{offer}"
            self.turns = (self.turns + [(time.time(), text, said[:1500])])[-convo.KEEP:]
            if r.kind != "chat":                          # "achha" / "nahi" don't change the subject
                self.last_kind = r.kind
            convo.store(self.convo_path, self.turns, self.last, self.last_kind)
        return r

    # ------------------------------------------------------------- questions beyond the screen (owner, 16 Dec)
    _ASKS = re.compile(
        r"\b(who|whose|whom|when|where|kaun(?!\s*s[aei]\b)|kisne|kiska|kiski|kahan|kaha|kab|ceo|cfo|md|chairman|chairperson|founder|owner|malik|"
        r"headquarters?|head office|plants?|factory|factories|merger|merge|demerger|acquisitions?|takeover|scam|fraud|ghotala|history|itihas|"
        r"founded|launched|group|groups|ipo|listing|listed|delisted|adr|announced?|brokerages?|broker house|income tax|tax slab|subsidiary|"
        r"subsidiaries|parent company|employees|net worth|project|projects|products?|customers?|clients?|controversy|case|court|"
        r"compare with|partnership|deal|contract|order book|future plans?|plans?)\b", re.I)
    _RULED = ["kab kharid", "kab khareed", "buy kab", "kab lu", "kab lun", "kab bech", "kab exit", "kab nikl", "kab band", "kab khul", "kahan se lu",
              "stop kahan", "kahan hai abhi", "abhi kahan"]
    _PLAIN = set("""ka ki ke ko se me mein main par pe hai hain ho hoga tha thi the aur ya to toh bhi hi na nahi ek do kya kyun kyu kyon kaise
        kaisa kaisi kitna kitne kitni kaunsa aaj abhi kal today now yesterday tomorrow the a an is are was of in on at for to and or me my mera meri mere
        mujhe tell about batao batao bata batana batado batae bataye bataiye dikhao dikha show give dedo dena de karo kar karke kijiye please zara thoda thodi poora pura
        full sab kuch iske uske iska uska iski uski baare bare barey share shares stock stocks company price market what whats how why which
        doing going chal raha rahi rha view analysis analyse analyze trend level levels chart look looking lagta lag dekho dekh dekhna
        aisa waisa friday ultron boss bhai hey hello hi ok okay haan acha achha theek sir yaar up down upar neeche gir gira bhaga
        badh chadha kyunki matlab detail details long short term good bad accha achcha sahi jara phir se fir wala wali status update position
        move moving movement performance perform chalega lena chahiye should would could will can i we you it this that index spot current currently""".split())

    def _beyond(self, text, t, found) -> bool:
        """A question the prices, levels and figures at hand do not answer, even though it names a stock: "Infosys ka CEO kaun hai"."""
        if not self.ai_on() or any(p in t for p in self._RULED) or word_in(t, W_ALERT + W_WATCH + W_SIZE + W_SCREEN + W_TIME):
            return False
        ask = self._ASKS.search(text)
        if ask and not (word_in(t, W_GAIN + W_LOSE + W_SECTOR) or (focus_of(t) and not re.search(r"brokerage", t))):
            return True
        # "Bitcoin kyun gir raha hai": no exchange evidence here for coins, metals and currencies
        return bool(found and found[0].kind not in ("stock", "index") and self._WHY.search(text))

    def _unplaced(self, t, found) -> bool:
        """Words the rules know nothing about, next to a stock's name: better a thought-out answer than a chart reading that ignores them."""
        if not self.ai_on() or focus_of(t):
            return False
        rest = [w for w in re.findall(r"[a-z]{4,}", t) if w not in self._PLAIN and not symbols.find(w)
                and not word_in(f" {w} ", W_PRICE + W_ANALYSE + W_ADVICE + W_FUND + W_RETURN + W_COMPARE)]
        names = {w for i in found for w in re.findall(r"[a-z]+", i.name.lower())}
        rest = [w for w in rest if w not in names]
        return len(rest) >= 2 or (len(rest) == 1 and word_in(t, ["kya", "kaise", "kitna", "kitne", "kitni", "what", "how", "which", "does", "did", "kyun", "why"]))

    # ------------------------------------------------------------- the explanation (owner, 16 Dec: like a professor and equity researcher)
    TASKS = {
        "update": "Why is the market moving like this today, and what does it mean?",
        "analysis": "Why is {who} where it is today, how is it doing against the market and its sector, and what does the chart mean?",
        "quote": "Why is {who} moving like this today?",
        "news": "What is the real story in this news on {who}, how well is it supported, and why does it matter for the price?",
        "fund": "What kind of business is {who}, what do these figures say about its health and its price, and what is the main risk?",
        "sectors": "Why are these sectors strong and weak today, and what does that say about where money is going?",
        "movers": "Why are these stocks moving most, and is it company news or the whole sector?",
        "options": "What do these option positions say about what big traders expect? Explain open interest, PCR and max pain in plain words as you use them.",
        "intraday": "What is the day's fight between buyers and sellers in {who}? Explain VWAP and the opening range in plain words as you use them.",
        "quotes": "Why are these moving like this, and what does it mean for Indian investors?",
        "compare": "What explains the difference between these companies?",
        "flows": "What do these FII and DII figures mean for the market?",
        "results": "What do these results say about the company: growth, margin, and what to watch next?",
        "global": "What do the world markets mean for India today?",
    }
    _BRIEF = re.compile(r"\b(short|sirf|jaldi|quick|quickly|only|just|ek line|briefly|chhota|chhote)\b", re.I)
    _WHY = re.compile(r"\b(why|kyun|kyu|kyon|wajah|reason|karan|kaaran)\b|क्यों", re.I)

    def _teach(self, text, r, hi):
        """The figures are said at once by the code; the why follows while they are being spoken."""
        if not self.teach or r.more is not None or r.kind not in self.TASKS or self._BRIEF.search(text):
            return
        if r.kind == "quote" and not self._WHY.search(text):
            return                                          # "price kya hai" wants a price
        t = " " + symbols.norm(text) + " "
        if r.kind == "analysis" and focus_of(t) and not self._WHY.search(text):
            return                                          # one exact level was asked for, and given
        named = symbols.find(text)
        inst = self.last[0] if self.last and r.kind in ("analysis", "quote", "fund", "options", "intraday", "results") else named[0] if named else None
        who = inst.name if inst else L(hi, "the market", "market")
        said, hist = r.text[:900] + "\n" + (r.speech if len(r.speech) < 900 else ""), self._recent()

        def work(put):
            g = evidence.gather(inst, light=r.kind not in ("update", "options", "analysis"))
            r.extra["evid"] = g
            fx = evidence.facts(g)
            chk = evidence.Checker(fx, said, text)
            n = 0

            def emit(s):
                nonlocal n
                n += 1
                put(s)
            if self.ai_on():
                q = (f"He asked: {text}\nYou have ALREADY said this, do not repeat it:\n{said}\n\nGo straight on from there. "
                     + self.TASKS[r.kind].format(who=who) +
                     "\nOrder: the two or three things that really drive it, each tied to a figure or a named report in CONTEXT; one idea "
                     "explained simply, with an everyday comparison if it helps; what it means; and last the one level, date or event to watch. "
                     "Do not search the web, CONTEXT already holds today's facts. 5 to 7 short sentences, about 100 words, one thought each. If a report has only a single source, say 'one report says'. "
                     "If the facts do not explain the move, say so honestly. fii_dii_net_crore is for the date given, not for today unless it says so.")
                self._stream(q, fx, [], hi, chk, emit)
            if n < 2:
                for s in self._plain_lesson(g, inst, hi, r.kind):
                    emit(s)
        r.more = Stream(work)

    def _recent(self):
        return [(q, a) for at, q, a in self.turns if time.time() - at < 3 * 3600][-8:]

    def _stream(self, q, ctx, hist, hi, chk, put):
        """The AI's answer, each sentence checked against the facts before it goes out."""
        done = 0

        def out(ss):
            nonlocal done
            for s in ss[done:]:
                done += 1
                if chk.ok(s):
                    put(s)

        ans = self.llm.answer(q, ctx, hist, hindi=hi, on_text=lambda t: out(evidence.sentences(t)[0]), on_found=chk.learn)
        if ans:
            out(evidence.sentences(ans, True)[0])
        if chk.dropped:
            print("fact check: left out", chk.why(), flush=True)
        return ans

    def _plain_lesson(self, g, inst, hi, kind):
        """Without the AI: the same reasons, put together from the facts."""
        out, mv = [], g.get("movers") or []
        m = g.get("market") or {}
        if inst is None or inst.kind == "index":
            dn, up = [x for x in mv if x[1] < 0][:2], [x for x in mv if x[1] > 0][:2]
            if len(dn) == 2 and len(up) == 2:
                out.append(L(hi, f"By NSE's own count, {dn[0][0]} alone took away about {abs(dn[0][1]):.0f} points and {dn[1][0]} another {abs(dn[1][1]):.0f}, "
                                 f"while {up[0][0]} added {up[0][1]:.0f}.",
                             f"NSE ke hisaab se akele {dn[0][0]} ne lagbhag {abs(dn[0][1]):.0f} points ghataye aur {dn[1][0]} ne {abs(dn[1][1]):.0f}, "
                             f"jabki {up[0][0]} ne {up[0][1]:.0f} points jode."))
                out.append(L(hi, "Think of the index as a class average: a few heavy students can pull the whole average down.",
                             "Index ko class ke average jaisa samjhiye: kuch bhaari students poora average kheench lete hain."))
            if m.get("sectors_worst") and m.get("sectors_best"):
                b, w = m["sectors_best"][0], m["sectors_worst"][0]
                out.append(L(hi, f"By sector, {w[0].title()} is the weakest at {w[1]:+.1f} percent and {b[0].title()} the strongest at {b[1]:+.1f} percent.",
                             f"Sectors mein {w[0].title()} sabse kamzor hai, {w[1]:+.1f} percent, aur {b[0].title()} sabse aage, {b[1]:+.1f} percent."))
        elif (a := g.get("asked") or {}).get("price"):
            nf = ((m.get("indices") or {}).get("NIFTY 50") or {}).get("chg_pct")
            p = a["price"].get("chg_pct")
            if nf is not None and p is not None:
                out.append(L(hi, f"Against the market, {inst.name} is at {p:+.1f} percent while Nifty is at {nf:+.1f} percent, so "
                                 + ("this is more about the company or its sector than the whole market." if abs(p - nf) > 1 else "it is mostly moving with the market."),
                             f"Market se tulna karein to {inst.name} {p:+.1f} percent par hai aur Nifty {nf:+.1f} percent par, yaani "
                             + ("wajah company ya uske sector mein zyada hai." if abs(p - nf) > 1 else "ye zyadatar market ke saath hi chal raha hai.")))
        ns = g.get("news") or []
        if ns and kind != "news":
            s = ns[0]
            out.append(L(hi, f"{'A company filing says' if s.filing else s.source + ' reports'}: ⟦{s.title}⟧.", f"{'Company ki NSE filing' if s.filing else s.source + ' ki report'} hai: ⟦{s.title}⟧."))
        c = (g.get("asked") or {}).get("chart") or {}
        if c.get("support"):
            out.append(L(hi, f"The level to watch is {c['support'][0]:,.0f}; a close below it would weaken the picture.",
                         f"Nazar {c['support'][0]:,.0f} par rakhiye; iske neeche close aaya to tasveer kamzor hogi."))
        return out

    def finish(self, r, text):
        """The explanation is complete: the conversation remembers all of it."""
        if self.turns and r.more is not None:
            at, q, _ = self.turns[-1]
            self.turns[-1] = (at, q, text[:1800])
            convo.store(self.convo_path, self.turns, self.last, self.last_kind)

    # ------------------------------------------------------------- what was just said
    @property
    def history(self) -> list:
        return [(q, a) for _, q, a in self.turns]

    def _fresh(self, sec=convo.FRESH) -> bool:
        return bool(self.turns) and time.time() - self.turns[-1][0] < sec

    def _ai_asked(self) -> bool:
        """The AI's last answer asked something, so the next words are probably the answer to it."""
        return (self.last_kind == "ai" or self.taught) and self._fresh(300) and self.ai_on() and \
            "?" in self.turns[-1][2]

    def _offer(self, r, hi) -> str:
        """Now and then end with one natural next step, and remember it so that "haan" does it."""
        if r.kind == "chat" and re.search(r"quick market update\?|quick update doon\?", r.text):
            self.offer = ("update", None)
            return ""
        i = self.last[0] if self.last else None
        act, en, hn = {
            "analysis": (("fund", "Want the fundamentals too?", "Iske fundamentals bhi bata doon?") if i and i.kind == "stock" else
                         ("sectors", "Want the sector picture too?", "Sectors ka haal bhi bata doon?") if i and i.kind == "index"
                         else (None, "", "")),
            "fund": ("analysis", "Want the technical view as well?", "Iska technical view bhi bata doon?"),
            "update": ("movers", "Shall I show the top movers?", "Top movers bhi dikhaun?"),
            "news": ("analysis", "Want my read on the chart as well?", "Iska chart view bhi doon?"),
            "quote": ("analysis", "Want a quick analysis?", "Iska quick analysis karun?")}.get(r.kind, (None, "", ""))
        if not act or self.offer or len(r.speech) >= 420:
            return ""
        if act in ("fund", "analysis") and (not i or (r.kind == "news" and i.name.split()[0].lower() not in r.text.lower())):
            return ""                                     # general news: there is no one stock to offer
        recent = getattr(self, "_did", [])
        key = (act, i.yahoo if i and act in ("fund", "analysis") else "")
        done = (r.kind, i.yahoo if i and r.kind in ("fund", "analysis") else "")
        self._did = (recent + [done])[-6:]
        if self.declined > 0:
            self.declined -= 1
            return ""
        if key in recent or _rnd.random() > 0.4:
            return ""
        self._did = (self._did + [key])[-6:]
        self.offer = (act, i)
        o = L(hi, en, hn)
        r.speech = r.speech.rstrip() + " " + for_speech(o, hi)
        return o

    def _accept(self, act, i, hi):
        if act in ("fund", "analysis") and i:
            self.last = [i]
            return self.fundamentals(i, hi) if act == "fund" and i.kind == "stock" else self.analyse(i, hi)
        return {"sectors": lambda: self.sectors(hi), "movers": lambda: self.movers(" ", hi),
                "update": lambda: self.update(hi)}[act]()

    def _follow_up(self, text, hi):
        """"haan" / "nahi" / "achha" / "last kya poocha tha" / "aur TCS ka?": answered from the conversation so far."""
        from . import operate as OPR
        offer, self.offer = self.offer, None
        if getattr(self, "chart_explain_pending", False) or OPR.OP.pending:
            return None                                   # a chart or click question is open: _route handles its yes / no
        if convo.FORGET.search(text):
            self.turns, self.last, self.last_kind, self.ctx = [], [], "", None
            convo.store(self.convo_path, [], [], "")
            return Reply(L(hi, "Done, I've cleared our conversation.", "Theek hai, purani baatcheet bhula di."), hi, kind="forget")
        fresh = self._fresh()
        if convo.asks_recall(text):
            qs = [q.strip(" .?!") for q, _ in self.history if not (convo.is_yes(q, True) or convo.is_no(q) or convo.is_ack(q)
                                                                or convo.asks_recall(q))][-3:]
            if not qs:
                return Reply(L(hi, "We haven't talked about anything yet today.", "Abhi tak humne kuch baat nahi ki hai."), hi, kind="chat")
            if len(qs) == 1:
                return Reply(L(hi, f"You asked: \"{qs[0]}\".", f"Aapne poocha tha: \"{qs[0]}\"."), hi, kind="chat")
            seq = L(hi, ", then ", ", phir ").join(f'"{q}"' for q in qs)
            return Reply(L(hi, f"Most recently you said {seq}.", f"Aapne abhi ye kaha tha: {seq}."), hi, kind="chat")
        if convo.is_no(text):
            if self._ai_asked():
                return self.ask_llm(text, hi)
            self.declined = 4
            return Reply(L(hi, "Okay, no problem.", "Theek hai, koi baat nahi."), hi, kind="chat")
        if convo.is_yes(text, bool(offer)):
            if offer and fresh:
                return self._accept(*offer, hi)
            if self._ai_asked() or ((self.last_kind == "ai" or self.taught) and fresh and self.ai_on() and not convo.is_ack(text)):
                return self.ask_llm(text, hi)
            if convo.is_ack(text):
                return Reply(L(hi, "Alright.", "Ji."), hi, kind="chat")
            if set(convo.words(text)) & convo.YES:
                return Reply(L(hi, "Yes, go ahead. What would you like to know?", "Ji, boliye. Kya jaanna hai?"), hi, kind="chat")
            return None
        if convo.is_ack(text):
            return Reply(L(hi, "Alright.", "Ji."), hi, kind="chat")
        if not fresh:
            return None
        t = " " + symbols.norm(text) + " "
        n = len(t.split())
        found = symbols.find(text)
        own = word_in(t, W_ANALYSE + W_FUND + W_PRICE + W_NEWS + W_ADVICE + W_CHAIN + W_RESULT + W_CHART + W_WATCH + W_ALERT
                      + W_RETURN + W_COMPARE[1:3] + W_EXPLAIN + W_SECTOR + W_BUSINESS) or focus_of(t)
        if found and n <= 6 and not own and convo.AND.match(text):     # "aur TCS ka?" = the same thing, for TCS
            k = self.last_kind
            self.last = found[:3]
            if k == "fund" and found[0].kind == "stock":
                return self.fundamentals(found[0], hi)
            if k == "news":
                return self.news(found, hi, why=self.teach and bool(self._WHY.search(text)))
            if k == "quote":
                return self.quote_one(found[0], hi)
            if k == "ai" and self.ai_on():
                return self.ask_llm(text, hi)
            return self.analyse(found[0], hi)
        if found:
            return None
        if (self.last_kind == "ai" or self.taught) and self.ai_on() and n <= 5 and (
                word_in(t, W_MORE) or (self._ai_asked() and not own and not word_in(
                    t, W_STOP + W_UPDATE + W_GAIN + W_LOSE + W_HELP + W_WHO + W_SCREEN + W_GREET + W_GLOBAL + W_TIME)
                    and not _LAYOUT.search(text) and not _desk(text))):
            return self.ask_llm(text, hi)
        return None

    def _resolved(self, text):
        """Name the stock we were just talking about when a short question leaves it out: "fundamentals?", "price kya hai"."""
        rest = convo.lead(text)
        if rest != text and [i.yahoo for i in symbols.find(rest)] == [i.yahoo for i in symbols.find(text)]:
            text = rest
        t = " " + symbols.norm(text) + " "
        n = len(t.split())
        if not self._fresh() or not self.last or symbols.find(text) or word_in(t, W_TIME + W_SIZE + W_ALERT + W_WATCH):
            return text
        i = self.last[0]
        about = (i.kind == "stock" and n <= 5 and word_in(t, W_FUND) and not word_in(t, W_EXPLAIN)) or (n <= 4 and word_in(t, W_PRICE)) or \
                (n <= 5 and word_in(t, W_NEWS) and (convo.AND.match(text) or word_in(t, W_PRONOUN)))
        cand = f"{i.name} {text}"
        return cand if about and [x.yahoo for x in symbols.find(cand)] == [i.yahoo] else text

    # ------------------------------------------------------------- router
    def _route(self, text: str, hi: bool) -> Reply:
        t = " " + symbols.norm(text) + " "
        raw = text.lower()
        if not t.strip():
            return self.help(hi)
        if word_in(t, W_STOP) and len(t.split()) <= 3:
            return Reply("", hi, kind="stop")
        if getattr(self, "chart_explain_pending", False) and len(t.split()) <= 6:
            if re.search(r"\b(haan|han|ha|yes|yeah|ok|okay|kar do|karo|explain|samjhao|batao|ji|bilkul)\b", t):
                self.chart_explain_pending = False
                return Reply(L(hi, "Explaining it step by step.", "Theek hai, step by step samjhaata hoon."), hi,
                             kind="chart_explain", extra={"yes": True})
            if re.search(r"\b(nahi|nahin|no|mat|rehne do|zarurat nahi)\b", t):
                self.chart_explain_pending = False
                return Reply(L(hi, "Okay, the drawing stays on the chart.", "Theek hai, drawing chart pe rahegi."), hi,
                             kind="chart_explain", extra={"yes": False})
        from . import operate as OPR
        if OPR.OP.pending and len(t.split()) <= 6:
            if re.search(r"\b(haan|han|ha|yes|yeah|ok|okay|kar do|karo|go ahead|confirm|ji)\b", t):
                return Reply(L(hi, "Going ahead.", "Theek hai, kar raha hoon."), hi, kind="op_confirm", extra={"yes": True})
            if re.search(r"\b(nahi|nahin|no|mat|cancel|rehne do)\b", t):
                return Reply(L(hi, "Okay, skipped.", "Theek hai, nahi karta."), hi, kind="op_confirm", extra={"yes": False})
        desk = _desk(text)
        if desk:
            return Reply(L(hi, "Trade Room is ready." if desk == "open" else "Closing the Trade Room.",
                           "Trade Room ready hai." if desk == "open" else "Trade Room band kar raha hoon."),
                         hi, kind="desk_" + desk, extra={"keep_board": True})
        from . import persona
        no = persona.refuses_name(text)
        if no:                                            # "mera naam mat lo" / "mera naam ye nahi hai"
            self.state["no_name"] = True
            self.save()
            if no == "wrong":
                return Reply(L(hi, "Sorry about that, I've removed that name. Say \"my name is …\" to set the right one.",
                               "Sorry, wo naam hata diya. Sahi naam ke liye boliye \"mera naam … hai\"."),
                             hi, kind="setname", extra={"name": ""})
            return Reply(L(hi, "Okay, I won't say your name.", "Theek hai, ab naam nahi lunga."), hi, kind="chat")
        nm = persona.parse_name(text)
        if nm:
            if self.state.pop("no_name", None):
                self.save()
            return Reply(L(hi, f"Got it, {nm}. If I heard that wrong, say \"that's not my name\".",
                           f"Theek hai, {nm}. Galat suna ho to boliye \"ye mera naam nahi hai\"."),
                         hi, kind="setname", extra={"name": nm})
        if re.search(r"mera naam kya|what'?s my name|what is my name|mujhe kya bulati", raw):
            return Reply(L(hi, f"You're {persona.NAME}." if persona.is_set() else "You haven't told me your name yet. Say \"my name is …\".",
                           f"Aap {persona.NAME} hain." if persona.is_set() else "Aapne abhi apna naam nahi bataya. Boliye \"mera naam … hai\"."),
                         hi, kind="chat")
        if word_in(t, W_MORE) and len(t.split()) <= 5 and not symbols.find(text) and not glossary.lookup(t) \
                and getattr(self, "ctx", None):
            return self.more(hi)
        found = symbols.find(text)
        tv = self._tv(text, found, hi)
        if tv is not None:
            return tv
        op = self._operate(text, t, found, hi)
        if op is not None:
            return op
        pron = word_in(t, W_PRONOUN)
        if not found and pron and self.last:
            found = list(self.last)
        if word_in(t, W_WHO):
            return self.who(hi)
        if word_in(t, W_HELP):
            return self.help(hi)
        if not found and len(t.split()) <= 6:
            for keys, (en, hn) in SMALL:
                if word_in(t, keys):
                    chips = self.default_chips(hi) if "update" in en or "market" in en.lower() else []
                    return Reply(L(hi, en, hn), hi, kind="chat", chips=chips)
        if word_in(t, W_GREET) and len(t.split()) <= 4 and not found:
            return self.greet(hi)
        if self.ai_on() and re.search(r"\bresults?\b|earnings", t) and re.search(r"\b(kab|when|date|agla|agle|next|upcoming)\b", t):
            self.last = found[:3] or self.last               # a date still to come, not the last quarter's figures
            return self.ask_llm(text, hi)
        tool = self._tools(text, t, raw, found, hi)
        if tool is not None:
            return tool
        if self._beyond(text, t, found):
            if found and found[0].kind in ("stock", "index") and not re.search(r"scam|ghotala|fraud", t):
                self.last = found[:3]
            return self.ask_llm(text, hi)
        if word_in(t, W_WATCH):
            return self.watchlist(t, found, hi)
        if word_in(t, W_ALERT):
            return self.alert(text, t, found, hi)
        if word_in(t, W_SIZE):
            return self.size(text, found, hi)
        g = glossary.lookup(t)
        if g and word_in(t, W_EXPLAIN) and not (found and found[0].kind != "index" and g != "vix") \
                and not (found and focus_of(t)):            # "Nifty ka support kya hai" = the level, not the definition
            return self.explain(g, hi)
        if word_in(t, W_TIME) and not found:
            return self.market_time(hi, kal=bool(re.search(r"\b(kal|tomorrow)\b", t)))
        if word_in(t, W_PRE) and not (found and found[0].kind == "stock"):
            from . import briefing
            return briefing.premarket(self, hi)
        if word_in(t, W_POST) and not (found and found[0].kind == "stock"):
            from . import briefing
            return briefing.postmarket(self, hi)
        if self.wants_chart(text):
            return self.read_chart(hi, question=text)
        if word_in(t, W_SCREEN):
            return self.read_screen(text, hi)
        if word_in(t, W_FII) and not found:
            from . import briefing
            return briefing.flows(self, hi)
        if word_in(t, W_NEWS):
            return self.news(found, hi, why=self.teach and bool(self._WHY.search(text)))
        if word_in(t, W_GAIN) or word_in(t, W_LOSE):
            return self.movers(t, hi, losers_first=word_in(t, W_LOSE) and not word_in(t, W_GAIN))
        if word_in(t, W_SECTOR) and not (found and found[0].kind == "index" and found[0].yahoo in
                                          [s.yahoo for s in symbols.SECTORS.values()] and len(found) == 1
                                          and not word_in(t, ["sectors", "kaunsa sector", "konsa sector", "sector wise"])):
            return self.sectors(hi)
        if word_in(t, W_GLOBAL) and not found:
            return self.global_markets(hi)
        if word_in(t, W_COMMOD) and not found:
            found = [symbols.GOLD, symbols.SILVER, symbols.CRUDE, symbols.NATGAS, symbols.COPPER]
            return self.quotes(found, hi, title=L(hi, "Commodities", "Commodities"))
        if len(found) >= 2 and word_in(t, W_COMPARE):
            return self.compare(found, hi)
        if found and found[0].kind == "stock" and word_in(t, W_BUSINESS) and len(found) == 1:
            self.last = found[:1]
            return self.business(found[0], text, hi)
        if found and found[0].kind in ("stock", "index") and word_in(t, W_RESEARCH) and len(found) == 1:
            self.last = found[:1]
            return self.research(found[0], hi)
        if found and found[0].kind == "stock" and word_in(t, W_FUND) and not word_in(t, ["profit booking"]):
            self.last = found[:3]
            return self.fundamentals(found[0], hi, full=word_in(t, W_FULL) or word_in(t, W_ADVICE))
        if word_in(t, W_FEEL) and not (found and focus_of(t)):
            return self.feel(text, hi)
        if word_in(t, W_OUTLOOK) and (not found or found[0].kind == "index"):
            return self.outlook(found[0] if found else None, text, hi)
        if found and word_in(t, W_RETURN) and not word_in(t, W_ANALYSE):
            return self.returns(found, hi)
        if not found and (word_in(t, W_UPDATE) or t.strip() in ("market", "markets", "मार्केट")):
            return self.update(hi)
        if found:
            self.last = found[:3]
            if self._unplaced(t, found):
                return self.ask_llm(text, hi)
            if len(found) >= 2 and not word_in(t, W_ANALYSE + W_ADVICE):
                return self.quotes(found, hi)
            advice = word_in(t, W_ADVICE)
            if word_in(t, W_PRICE) and not word_in(t, W_ANALYSE) and not advice:
                return self.quote_one(found[0], hi)
            return self.analyse(found[0], hi, advice=advice, focus=focus_of(t) or ("advice" if advice else None))
        if (word_in(t, W_ANALYSE) or focus_of(t)) and self.last and not self._unplaced(t, []):
            return self.analyse(self.last[0], hi, focus=focus_of(t))
        if self.llm and self.llm.ready():
            return self.ask_llm(text, hi)
        return self.not_sure(text, hi)

    # ------------------------------------------------------------- tools: options, intraday, results, desk, export…
    def _tv(self, text, found, hi):
        """TradingView in front: interval / symbol / indicator / drawing tool by its own keyboard shortcuts."""
        from . import tvkeys
        try:
            pl = tvkeys.plan(text, found)
            if pl and tvkeys.tv_front():
                return Reply(L(hi, f"TradingView: {pl['label']}.", f"TradingView pe {pl['label']} kar diya."), hi,
                             kind="tv_keys", extra={"steps": pl["keys"]})
        except Exception as e:  # noqa: BLE001
            print("tvkeys:", repr(e), flush=True)
        return None

    def _tools(self, text, t, raw, found, hi):
        from . import extras as X
        inst = found[0] if found else None
        # desk layouts: "layout 5", "agla layout", "pichla template", "favourite layout", "layouts dikhao"
        if _LAYOUT.search(raw):
            mn = re.search(r"\b(\d{1,2})\b", raw)
            if re.search(r"custom|customi[sz]e|edit|apna|khud|badalna hai", raw):
                op = "edit"
            elif re.search(r"favou?rite|fav\b|pasand", raw) and re.search(r"(me|mein|main)\s*(daalo|daal do|add|rakho)|save|add", raw):
                op = "save"
            elif re.search(r"favou?rite|fav\b|pasandida", raw):
                op = "fav"
            elif mn:
                op = int(mn.group(1))
            elif re.search(r"pichla|pichhla|previous|prev\b|peeche|back", raw):
                op = "prev"
            elif re.search(r"dikhao|dikha|show|list|sab|saare|sare|kholo|options", raw):
                op = "pick"
            else:
                op = "next"
            return Reply(L(hi, "Layout changed.", "Layout badal diya."), hi, kind="desk_layout",
                         extra={"op": op, "keep_board": True})
        # desk: zoom a chart, set its charts, show a tab
        if _ZOOM.search(raw) and (inst or "desk" in raw):
            target = inst or symbols.find("nifty")[0]
            return Reply(L(hi, f"{target.name} chart, big.", f"{target.name} ka chart bada kar diya."), hi,
                         kind="desk_zoom", extra={"y": target.yahoo, "n": target.name, "keep_board": True})
        if re.search(r"(chart|graph).*(chhota|chota|small|wapas|vapas)|(chhota|chota) karo", raw) and not inst:
            return Reply(L(hi, "Back to the board.", "Wapas board pe."), hi, kind="desk_zoom",
                         extra={"y": None, "keep_board": True})
        if _DESKSET.search(raw) and inst:
            slot = 0 if re.search(r"pehl|first|1st|pahl", raw) else 1 if re.search(r"doosr|dusr|second|2nd", raw) else 2
            return Reply(L(hi, f"{inst.name} is on the desk now.", f"{inst.name} ka chart desk pe laga diya."), hi,
                         kind="desk_set", extra={"slot": slot, "y": inst.yahoo, "n": inst.name.upper(), "keep_board": True})
        if re.search(r"desk.*(setting|settings)|(setting|settings).*desk", raw):
            return Reply(L(hi, "Desk settings are open.", "Desk settings khol di."), hi, kind="desk_settings",
                         extra={"keep_board": True})
        if re.search(r"desk.*(flash|alert).*(band|off|bandh)", raw) or re.search(r"(flash).*(band|off)", raw):
            return Reply(L(hi, "Desk flashes off.", "Desk flashes band."), hi, kind="desk_flash", extra={"on": False, "keep_board": True})
        if re.search(r"desk.*(flash|alert).*(chalu|on|shuru)", raw) or re.search(r"(flash).*(chalu|on)", raw):
            return Reply(L(hi, "Desk flashes on.", "Desk flashes chalu."), hi, kind="desk_flash", extra={"on": True, "keep_board": True})
        if "desk" in raw and re.search(r"watch\s*list|alert|cues", raw) and re.search(r"dikhao|dikha|show|kholo", raw):
            tab = "watch" if "watch" in raw else "alerts" if "alert" in raw else "cues"
            return Reply(L(hi, "On the desk.", "Desk pe dikha diya."), hi, kind="desk_tab", extra={"tab": tab, "keep_board": True})
        # notch looks / colour
        if _FAV.search(raw) and re.search(r"look|style|orb|design", raw):
            if re.search(r"(agla|next|badlo|change|dusra|doosra|cycle)", raw):
                return Reply(L(hi, "Next favourite look.", "Agla favourite look."), hi, kind="look_fav", extra={"op": "next"})
            if re.search(r"(hatao|remove|nikalo|hata do)", raw):
                return Reply(L(hi, "Removed from favourites.", "Favourites se hata diya."), hi, kind="look_fav", extra={"op": "remove"})
            return Reply(L(hi, "Saved this look to favourites.", "Ye look favourites mein save kar diya."), hi,
                         kind="look_fav", extra={"op": "add"})
        # snapshot / export / routines
        if word_in(t, W_SNAP):
            return Reply(L(hi, "Snapshot saved.", "Snapshot save kar liya."), hi, kind="snapshot")
        if word_in(t, W_EXPORT):
            what = "board" if re.search(r"desk|board|market|indices|sector", raw) or not getattr(self, "last_reply", None) else "last"
            return Reply(L(hi, "Opening it in Excel.", "Excel mein khol raha hoon."), hi, kind="export", extra={"what": what})
        rt = self._routine(text, raw, hi)
        if rt is not None:
            return rt
        if word_in(t, W_HISTORY):
            return self.alert_history(hi)
        # answers
        if word_in(t, W_CHAIN):
            target = inst if inst else symbols.find("nifty")[0]
            self.last = [target]
            return X.chain_reply(target, hi)
        if word_in(t, W_RESULT) and not word_in(t, W_ALERT):
            stocks = [i for i in (found or self.last or []) if i.kind == "stock"]
            if stocks:
                self.last = stocks[:2]
                return X.results_reply(stocks[:2], hi)
        if word_in(t, W_INTRA) and not self.wants_chart(text) and not (
                self.ai_on() and re.search(r"swing|delivery|long.?term|seekh|sikh|learn|beginner|mere liye|for me", raw)):
            target = inst or (self.last[0] if self.last else symbols.find("nifty")[0])
            self.last = [target]
            return X.intraday_reply(target, hi)
        return None

    def _routine(self, text, raw, hi):
        from . import extras as X
        rts = self.state.setdefault("routines", {})
        m = re.search(r"(?:routine|setup)\s+(?:banao|bana do|save karo|save|create)\s*[:\-]?\s*(\w+)\s*[:\-]\s*(.+)", raw) or \
            re.search(r"(\w+)\s+(?:naam\s+se\s+|naam ka\s+)?(?:routine|setup)\s+(?:banao|bana do|save karo|save)\s*[:\-]\s*(.+)", raw)
        if m:
            name, cmds = m.group(1), [c.strip() for c in re.split(r"[,;]| phir | then | aur fir ", m.group(2)) if c.strip()]
            rts[name] = cmds
            self.save()
            return Reply(L(hi, f"Routine '{name}' saved: {len(cmds)} steps. Say \"{name} routine chalao\".",
                           f"'{name}' routine save ho gaya: {len(cmds)} steps. Boliye \"{name} routine chalao\"."), hi, kind="routine_saved")
        if re.search(r"routines?\s*(list|dikhao|kaunse|batao)|(kaunse|saare)\s*routines?", raw):
            allr = {**X.DEFAULT_ROUTINES, **rts}
            rows = [(k, " → ".join(v)) for k, v in allr.items()]
            return Reply(L(hi, f"{len(allr)} routines.", f"{len(allr)} routines hain."), hi, kind="routine_list",
                         cards=[{"type": "table", "title": "Routines", "rows": rows}])
        if re.search(r"(routine|setup)", raw) and re.search(r"(chalao|chala do|run|start|shuru|karo|kar do)", raw):
            name = X.routine_name(text)
            allr = {**X.DEFAULT_ROUTINES, **rts}
            if name in allr:
                return Reply(L(hi, f"Running the {name} routine: {len(allr[name])} steps.",
                               f"{name} routine chala raha hoon: {len(allr[name])} steps."), hi, kind="routine",
                             extra={"steps": allr[name], "name": name})
            return Reply(L(hi, "I don't know that routine. Say \"routines dikhao\" to see them, or make one: "
                               "\"routine banao: name: step one, step two\".",
                           "Ye routine nahi mila. \"routines dikhao\" boliye, ya naya banaiye: "
                           "\"routine banao: naam: pehla kaam, doosra kaam\"."), hi, kind="routine_list")
        return None

    def alert_history(self, hi):
        h = self.state.get("alert_history") or []
        if not h:
            return Reply(L(hi, "No alert has fired yet.", "Abhi tak koi alert nahi baja."), hi, kind="alert")
        rows = [(x["n"], x["msg"] + " · " + time.strftime("%d %b %H:%M", time.localtime(x["at"]))) for x in reversed(h[-12:])]
        return Reply(L(hi, f"Last {len(rows)} alerts.", f"Pichhle {len(rows)} alerts."), hi, kind="alert",
                     cards=[{"type": "table", "title": "Alert history", "rows": rows}])

    # ------------------------------------------------------------- small talk
    def greet(self, hi):
        h = session.now().hour
        part = "morning" if h < 12 else "afternoon" if h < 17 else "evening"
        st = session.state()
        tail_en = {"open": "The market is open. Ask me anything: Nifty, any stock, news or your chart.",
                   "preopen": "Pre-open is running; the market opens at 9:15.",
                   }.get(st, "The market is closed right now, but I can give you the last session, news and levels.")
        tail_hi = {"open": "Market khula hai. Kuch bhi poochiye: Nifty, koi bhi stock, news ya aapka chart.",
                   "preopen": "Pre-open chal raha hai, market 9:15 par khulega.",
                   }.get(st, "Abhi market band hai, par main last session, news aur levels bata sakta hoon.")
        return Reply(L(hi, f"Good {part}. Ultron here. {tail_en}", f"Namaste! Main Ultron. {tail_hi}"), hi,
                     chips=self.default_chips(hi), kind="greet")

    def who(self, hi):
        return Reply(L(hi, "I'm Ultron, your market assistant. I read your chart, track Nifty, stocks, gold and "
                           "global markets, and answer in English or Hindi. Numbers are live from the market, "
                           "nothing is made up, and I never give buy or sell advice.",
                       "Main Ultron hoon, aapka market assistant. Main aapka chart padhta hoon, Nifty, stocks, gold "
                       "aur global markets track karta hoon, aur Hindi ya English dono me jawab deta hoon. Saare "
                       "numbers live market se aate hain, kuch bhi banaya nahi jata, aur main buy ya sell advice "
                       "nahi deti."), hi, chips=self.default_chips(hi))

    def help(self, hi):
        lines_en = ["Try:", "• \"Market update\"", "• \"Reliance kaisa hai?\" / \"Analyse HDFC Bank\"",
                    "• \"Read my chart\"", "• \"Top gainers\", \"Sectors\", \"Global markets\"",
                    "• \"Sona kitna hai?\", \"Dollar rate\"", "• \"News on Infosys\"",
                    "• \"Compare TCS vs Infosys\", \"Nifty 1 year return\"",
                    "• \"Alert Reliance above 1400\", \"Add ITC to watchlist\"", "• \"RSI kya hai?\""]
        lines_hi = ["Aise poochiye:", "• \"Market update do\"", "• \"Reliance kaisa hai?\"",
                    "• \"Mera chart padho\"", "• \"Top gainers\", \"Sectors kaise hain\", \"Global market\"",
                    "• \"Sona kitna hai?\", \"Dollar ka rate\"", "• \"Infosys ki news\"",
                    "• \"TCS aur Infosys compare karo\", \"Nifty ka 1 saal ka return\"",
                    "• \"Reliance 1400 ke upar jaye to alert\", \"ITC watchlist me daalo\"", "• \"RSI kya hai?\""]
        txt = "\n".join(lines_hi if hi else lines_en)
        sp = L(hi, "You can ask me for a market update, any stock or index, your chart, top gainers, sectors, "
                   "global markets, gold, news, comparisons, alerts, or what a term means.",
               "Aap mujhse market update, koi bhi stock ya index, aapka chart, top gainers, sectors, global market, "
               "gold, news, comparison, alerts, ya kisi term ka matlab pooch sakte hain.")
        return Reply(txt, hi, speech=for_speech(sp, hi), chips=self.default_chips(hi), kind="help")

    def default_chips(self, hi):
        return ([ "Market update", "Mera chart padho", "Top gainers", "Sona kitna hai?", "Global market"] if hi else
                ["Market update", "Read my chart", "Top gainers", "Gold price", "Global markets"])

    def feel(self, text, hi):
        """He's upset about a loss or the market: answer like a person first, then something useful."""
        if self.ai_on():
            r = self.ask_llm(text + L(hi, " (He is upset. Empathise first in one line like a trusted colleague, then one or two "
                                          "practical, calming steps. No lecture, no market data dump.)",
                                      " (Wo pareshan hai. Pehle ek line mein ek bharosemand saathi ki tarah samjho, phir ek-do "
                                      "practical, shaant karne wale steps. Lecture nahi, data dump nahi.)"), hi,
                             fallback=lambda: None)
            if r:
                return r
        en = _rnd.choice([
            "That's a rough day, boss, and it's completely normal to feel it. Every serious trader has these. "
            "Close the screen for a bit; no revenge trades today. Tomorrow, write down what went wrong in one line and "
            "trade half your usual size until the confidence is back.",
            "I hear you, boss. Losses sting, but one bad day doesn't define your trading. Step away for now, "
            "don't try to win it back today, and check whether the stop and the position size were what you planned."])
        hn = _rnd.choice([
            "Boss, aisa din sabke saath aata hai, aur bura lagna bilkul normal hai. Thodi der screen band kar dijiye, aaj "
            "revenge trade bilkul nahi. Kal ek line mein likhiye kya galat hua, aur jab tak confidence wapas na aaye, "
            "aadhi size mein trade kijiye.",
            "Samajh sakta hoon boss. Loss chubhta hai, par ek bura din aapki trading tay nahi karta. Abhi break lijiye, aaj hi "
            "wapas kamane ki koshish mat kijiye, aur dekhiye ki stop aur position size plan ke hisaab se the ya nahi."])
        return Reply(L(hi, en, hn), hi, kind="chat")

    def outlook(self, inst, text, hi):
        """'Kal market upar jayega?' Nobody knows tomorrow; give the honest picture and the levels that decide it."""
        inst = inst or symbols.find("nifty")[0]
        r = analysis.analyse(inst.yahoo, inst.name)
        if not r:
            return self.not_sure(text, hi)
        u = inst.unit
        s1 = r.support[0] if r.support else None
        r1 = r.resistance[0] if r.resistance else None
        vix = None
        try:
            vq = data.quote("^INDIAVIX", "India VIX")
            vix = vq.price if vq else None
        except Exception:
            pass
        if self.ai_on():
            ctx = {"instrument": inst.name, "price": r.price, "chg_pct": r.change_pct, "trend": r.trend,
                   "trend_score_of_5": r.score, "rsi": r.rsi, "support": r.support[:2], "resistance": r.resistance[:2],
                   "india_vix": vix, "ret_1m_pct": r.ret_1m}
            a = self.ask_llm(text + L(hi, " (Be honest that nobody knows tomorrow, then give the bias from this data and the "
                                          "exact levels that would confirm or cancel it. 3-4 sentences.)",
                                      " (Imaandari se boliye ki kal koi nahi jaanta, phir is data se jhukaav aur wo levels "
                                      "jo isse pakka ya cancel karenge. 3-4 sentences.)"), hi, ctx, fallback=lambda: None)
            if a:
                self.last = [inst]
                return a
        bias_e = {"up": "the bias is still up", "down": "the bias is still down", "sideways": "there's no clear bias, it's ranging"}[r.trend]
        bias_h = {"up": "jhukaav abhi bhi upar ka hai", "down": "jhukaav abhi bhi neeche ka hai", "sideways": "koi saaf jhukaav nahi, range chal rahi hai"}[r.trend]
        vix_e = (f" India VIX is {vix:.0f}, so " + ("expect bigger swings." if vix >= 18 else "moves should stay fairly normal.")) if vix else ""
        vix_h = (f" India VIX {vix:.0f} hai, to " + ("bade swings ke liye tayyar rahiye." if vix >= 18 else "move normal range mein rehne chahiye.")) if vix else ""
        sp = L(hi, f"Honestly, boss, nobody can tell you what {inst.name} does tomorrow. What the chart says is that {bias_e}."
                   + (f" Holding above {sp_px(s1, u)} keeps that intact, and a close above {sp_px(r1, u)} would add strength." if s1 and r1 else "")
                   + vix_e,
               f"Sach kahun boss, kal {inst.name} kya karega ye koi pakka nahi bata sakta. Chart ye keh raha hai ki {bias_h}."
               + (f" {sp_px(s1, u)} ke upar tika raha to ye bana rahega, aur {sp_px(r1, u)} ke upar close aaya to aur mazbooti aayegi." if s1 and r1 else "")
               + vix_h)
        lines = [L(hi, f"{inst.name}: {r.trend} bias (score {r.score:+d}/5)", f"{inst.name}: {dict(up='upar ka', down='neeche ka', sideways='sideways').get(r.trend, r.trend)} jhukaav (score {r.score:+d}/5)")]
        if s1 and r1:
            lines.append(L(hi, f"Holds above {lvl(s1, u)} = bias intact · close above {lvl(r1, u)} = stronger · below {lvl(s1, u)} = caution",
                           f"{lvl(s1, u)} ke upar = jhukaav kayam · {lvl(r1, u)} ke upar close = mazboot · {lvl(s1, u)} ke neeche = savdhaan"))
        if vix:
            lines.append(f"India VIX {vix:.1f}")
        lines.append(L(hi, "Not a prediction; levels to watch.", "Prediction nahi; dekhne layak levels."))
        self.last = [inst]
        self.ctx = ("analysis", inst, r)
        card = {"type": "analysis", "name": inst.name, "price": r.price, "chg": r.change_pct, "unit": u, "spark": r.spark, "ohlc": getattr(r, "ohlc", None), "tlab": getattr(r, "tlab", None),
                "trend": r.trend, "score": r.score, "rsi": r.rsi, "support": r.support, "resistance": r.resistance, "vwap": r.vwap}
        return Reply("\n".join(lines), hi, speech=for_speech(sp, hi), cards=[card], kind="analysis",
                     mood="up" if r.trend == "up" else "down" if r.trend == "down" else "neutral",
                     chips=self._follow_chips(inst, hi))

    def not_sure(self, text, hi):
        return Reply(L(hi, "Sorry, I didn't quite get that one. Try a stock or index name, a market update, news, "
                           "sectors or your chart. For open-ended chat, switch on the AI brain in Connections.",
                       "Sorry, ye wala main theek se pakad nahi paayi. Kisi stock ya index ka naam boliye, ya market "
                       "update, news, sectors ya chart ke baare mein poochiye. Khuli baat-cheet ke liye Connections mein "
                       "AI brain on kar dijiye."), hi,
                     chips=self.default_chips(hi), kind="unsure")

    # ------------------------------------------------------------- market clock
    def market_time(self, hi, kal=False):
        if kal:
            d = session.now().date() + timedelta(days=1)
            day, hol = d.strftime("%A %d %b"), session.HOLIDAYS.get(d.isoformat())
            nxt = session.next_open(datetime.combine(d, session.CLOSE, session.IST)).strftime("%A %d %b")
            if session.is_trading_day(d):
                txt = L(hi, f"Yes, the market is open tomorrow, {day}, from 9:15 AM to 3:30 PM.", f"Haan, kal {day} ko market khulega, 9:15 se 3:30 tak.")
            else:
                why = hol or L(hi, "the weekend", "weekend")
                txt = L(hi, f"No, the market is closed tomorrow, {day}, for {why}. It opens next on {nxt}.", f"Nahi, kal {day} ko market band hai, {why} ki wajah se. Agla open {nxt} ko.")
            return Reply(txt, hi, speech=for_speech(txt, hi), kind="time")
        st = session.state()
        now = session.now()
        nxt = session.next_open(now)
        when = nxt.strftime("%A %d %b, 9:15 AM")
        hol = session.HOLIDAYS.get(now.date().isoformat())
        if st == "open":
            m = session.mins_to_close(now)
            txt = L(hi, f"Yes, NSE is open. It closes at 3:30 PM, {m // 60}h {m % 60}m from now.",
                    f"Haan, NSE khula hai. 3:30 baje band hoga, abhi {m // 60} ghante {m % 60} minute baaki hain.")
        elif st == "preopen":
            txt = L(hi, "Pre-open session is on (9:00–9:15). Normal trading starts at 9:15 AM.",
                    "Pre-open chal raha hai (9:00–9:15). Normal trading 9:15 baje shuru hogi.")
        else:
            why = {"weekend": L(hi, "It's the weekend.", "Aaj weekend hai."),
                   "holiday": L(hi, f"Today is a market holiday ({hol}).", f"Aaj market holiday hai ({hol})."),
                   "closed_before": L(hi, "Not open yet.", "Abhi market khula nahi hai."),
                   "closed_after": L(hi, "Today's session is over.", "Aaj ka session khatam ho gaya.")}[st]
            txt = why + " " + L(hi, f"Next open: {when}.", f"Agla open: {when}.")
        ahead = sorted((d, n) for d, n in session.HOLIDAYS.items() if d > now.date().isoformat())[:2]
        if ahead:
            txt += "\n" + L(hi, "Next holidays: ", "Agli chhuttiyan: ") + ", ".join(f"{d[8:]}/{d[5:7]} {n}" for d, n in ahead)
        return Reply(txt, hi, speech=for_speech(txt.split("\n")[0], hi), kind="time")

    def _state_prefix(self, hi):
        st = session.state()
        if st == "open":
            return ""
        if st == "preopen":
            return L(hi, "Pre-open. Last session: ", "Pre-open chal raha hai. Pichla session: ")
        return L(hi, "Market closed. Last session: ", "Market band hai. Pichla session: ")

    # ------------------------------------------------------------- quotes
    def _card(self, inst: Inst, q: data.Quote, spark=None):
        return {"type": "quote", "name": inst.name, "price": q.price, "chg": q.change_pct, "unit": inst.unit,
                "spark": spark or [], "hi": q.day_high, "lo": q.day_low}

    def _intraday(self, inst):
        b = data.bars(inst.yahoo, "5m", "1d")
        if b and len(b) > 5:
            return b.c
        b = data.bars(inst.yahoo, "1d", "3mo")
        return b.c[-60:] if b else []

    def quote_one(self, inst: Inst, hi):
        q = data.quote(inst.yahoo, inst.name)
        if not q:
            return self._no_data(inst, hi)
        spark = self._intraday(inst)
        mood = "up" if q.up else "down"
        txt = self._state_prefix(hi) + L(hi, f"{inst.name} is at {px(q.price, inst.unit)}, {pct(q.change_pct)} today.",
                                          f"{inst.name} {px(q.price, inst.unit)} par hai, aaj {pct(q.change_pct)}.")
        if q.day_high and q.day_low:
            txt += L(hi, f" Day range {px(q.day_low, inst.unit)}–{px(q.day_high, inst.unit)}.",
                     f" Aaj ki range {px(q.day_low, inst.unit)}–{px(q.day_high, inst.unit)}.")
        extra = self._inr_view(inst, q, hi)
        if extra:
            txt += "\n" + extra
        speech = opener(hi) + L(hi, f"{inst.name} is at {sp_px(q.price, inst.unit)}, {sp_move(q.change_pct, hi)}.",
                                f"{inst.name} abhi {sp_px(q.price, inst.unit)} par hai, {sp_move(q.change_pct, hi)}.")
        if extra:
            speech += " " + extra.split("(")[0]
        if session.state() != "open" and inst.kind in ("stock", "index"):
            speech += L(hi, " That's the last close; the market is shut right now.", " Ye last close hai, abhi market band hai.")
        return Reply(txt, hi, speech=for_speech(speech, hi), cards=[self._card(inst, q, spark)], mood=mood,
                     kind="quote", chips=self._follow_chips(inst, hi))

    def _inr_view(self, inst, q, hi):
        """Gold/silver in rupees (international rate converted, before Indian duty/GST)."""
        if inst.yahoo not in ("GC=F", "SI=F"):
            return ""
        fx = data.quote("USDINR=X")
        if not fx:
            return ""
        per_g = q.price * fx.price / 31.1035
        if inst.yahoo == "GC=F":
            v = per_g * 10
            return L(hi, f"≈ ₹{indian(v, 0)} per 10 g at the international rate (Indian price is higher after duty and GST).",
                     f"International rate se ≈ ₹{indian(v, 0)} har 10 gram ka (India me duty aur GST ke baad zyada hota hai).")
        v = per_g * 1000
        return L(hi, f"≈ ₹{indian(v, 0)} per kg at the international rate (before duty and GST).",
                 f"International rate se ≈ ₹{indian(v, 0)} per kg (duty aur GST se pehle).")

    def quotes(self, insts, hi, title=""):
        qs = data.quotes([i.yahoo for i in insts])
        rows, parts = [], []
        for i in insts:
            q = qs.get(i.yahoo)
            if not q:
                continue
            rows.append((i.name, px(q.price, i.unit), q.change_pct))
            parts.append(f"{i.name} {px(q.price, i.unit)} ({pct(q.change_pct)})")
        if not rows:
            return self._no_data(insts[0], hi)
        txt = self._state_prefix(hi) + ", ".join(parts) + "."
        self.last = insts[:3]
        ups = sum(1 for r in rows if (r[2] or 0) >= 0)
        best = max(rows, key=lambda r: r[2] if r[2] is not None else -99)
        worst = min(rows, key=lambda r: r[2] if r[2] is not None else 99)
        if len(rows) <= 2:
            speech = " ".join(L(hi, f"{n} is {sp_move(c, hi)}.", f"{n} {sp_move(c, hi)}.") for n, _, c in rows)
        else:
            speech = L(hi, f"{ups} of {len(rows)} are up. {best[0]} is the strongest, {sp_move(best[2], hi)}, "
                           f"and {worst[0]} the weakest, {sp_move(worst[2], hi).replace(' today', '')}.",
                       f"{len(rows)} me se {ups} upar hain. Sabse strong {best[0]} hai, {sp_move(best[2], hi)}, "
                       f"aur sabse kamzor {worst[0]}, {sp_move(worst[2], hi).replace('aaj ', '')}.")
        return Reply(txt, hi, speech=for_speech(opener(hi) + speech, hi),
                     cards=[{"type": "table", "title": title, "rows": rows}], kind="quotes",
                     mood="up" if ups > len(rows) / 2 else "down")

    def _no_data(self, inst, hi):
        if data.rate_limited():
            return Reply(L(hi, "The data source is asking me to slow down. Give it a minute.",
                           "Data source thoda ruk ne ko keh raha hai. Ek minute baad poochiye."), hi, kind="error")
        return Reply(L(hi, f"I couldn't get live data for {inst.name} right now.",
                       f"Abhi {inst.name} ka live data nahi mil paya."), hi, kind="error")

    def _follow_chips(self, inst, hi):
        n = inst.name.split()[0] if inst.kind == "stock" else inst.name
        return ([f"{n} analysis", f"{n} news", f"{n} 1 saal return"] if hi else
                [f"Analyse {n}", f"{n} news", f"{n} 1 year return"])

    # ------------------------------------------------------------- analysis
    def _boss(self, r, hi):
        """He's the owner: now and then (never twice in a row) she calls him boss, the way a real analyst would."""
        if self.state.get("no_name"):                      # "mera naam mat lo"
            def bare(x):
                x = re.sub(r"^\s*(?:(ji|जी|dekhiye|देखिए|sure|right|yes|haan)\s*,?\s+)?(?:boss|बॉस)\s*[,.!]\s*(\w?)",
                           lambda m: (m[1].capitalize() + ", " + m[2]) if m[1] else m[2].upper(), x, flags=re.I)
                return re.sub(r",?\s*\b(?:boss|बॉस)(?=\W|$)", "", x, flags=re.I)
            r.speech, r.text = bare(r.speech or ""), bare(r.text or "")
            return
        n = getattr(self, "_boss_gap", 2)
        sp = r.speech or ""
        if not sp or r.kind in ("stop",) or re.search(r"boss|बॉस", sp, re.I):
            self._boss_gap = 0 if re.search(r"boss|बॉस", sp, re.I) else n + 1
            return
        self._boss_gap = n + 1
        if n < 6 or len(sp) < 40 or _rnd.random() > 0.4:
            return
        self._boss_gap = 0
        dev = bool(re.search(r"[\u0900-\u097F]", sp))
        if _rnd.random() < 0.6:
            pre = _rnd.choice(["जी बॉस, ", "बॉस, ", "देखिए बॉस, "] if dev else
                              (["Ji boss, ", "Boss, ", "Dekhiye boss, "] if hi else ["Sure boss. ", "Boss, ", "Right, boss. "]))
            first = sp[0].lower() + sp[1:] if (pre.endswith(", ") and sp[:1].isupper() and sp[1:2].islower()
                                                and sp.split()[0] not in ("I", "I'm", "I've")) else sp
            # don't stack openers: drop a leading filler like "Dekhiye." / "Alright."
            first = re.sub(r"^(देखिए|अच्छा|ठीक है|alright|okay|so|right|dekhiye|achha)[.,!]?\s+", "", first, flags=re.I)
            r.speech = pre + first
        else:
            r.speech = re.sub(r"([.!?।])?\s*$", (", बॉस." if dev else ", boss."), sp.rstrip(), count=1)

    def _focused(self, inst, r, hi, focus):
        """Answers the exact question first ("support kya hai" -> the support), then one line of context."""
        u = inst.unit
        n = inst.name
        p = r.price
        s1 = r.support[0] if r.support else None
        s2 = r.support[1] if len(r.support) > 1 else None
        r1 = r.resistance[0] if r.resistance else None
        r2 = r.resistance[1] if len(r.resistance) > 1 else None
        atr = r.atr or 0
        dist = lambda x: abs(x / p - 1) * 100 if x and p else None  # noqa: E731

        def dsp(x):                       # spoken distance: "half a percent" style precision only when small
            d = dist(x) or 0
            return f"{d:.1f}" if d < 2 else f"{d:.0f}"
        tr_h = {"up": "trend upar ka hai", "down": "trend neeche ka hai", "sideways": "range mein hai"}[r.trend]
        tr_e = {"up": "the trend is up", "down": "the trend is down", "sideways": "it's in a range"}[r.trend]
        lines, sp = [], ""
        if focus == "support":
            if not s1:
                return None
            lines.append(L(hi, f"First support {lvl(s1, u)} ({dist(s1):.1f}% below)" + (f", then {lvl(s2, u)}." if s2 else "."),
                           f"Pehla support {lvl(s1, u)} ({dist(s1):.1f}% neeche)" + (f", uske baad {lvl(s2, u)}." if s2 else ".")))
            sp = L(hi, f"{n}'s first support is around {sp_px(s1, u)}, about {dsp(s1)} percent below the current price"
                       + (f", and the next one near {sp_px(s2, u)}." if s2 else ".") + f" Right now {tr_e}, "
                       + ("so dips toward support have been getting bought." if r.trend == "up" else
                          "so a break of support could drag it lower quickly." if r.trend == "down" else
                          "so support is where buyers have stepped in before."),
                   f"{n} ka pehla support {sp_px(s1, u)} ke aas-paas hai, abhi ke price se lagbhag {dsp(s1)} percent neeche"
                   + (f", aur uske baad {sp_px(s2, u)} ke paas." if s2 else ".") + f" Abhi {tr_h}, "
                   + ("isliye support ke paas aate hi buying aa rahi hai." if r.trend == "up" else
                      "isliye support toota to tezi se aur neeche ja sakta hai." if r.trend == "down" else
                      "aur support wahi jagah hai jahan pehle buyers aaye the."))
        elif focus in ("resistance", "target"):
            if not r1:
                return None
            wk = atr * (5 ** 0.5) if atr else None
            if wk and wk > 50:
                wk = round(wk)
            lines.append(L(hi, f"First resistance {lvl(r1, u)} ({dist(r1):.1f}% above)" + (f", then {lvl(r2, u)}." if r2 else "."),
                           f"Pehla resistance {lvl(r1, u)} ({dist(r1):.1f}% upar)" + (f", uske baad {lvl(r2, u)}." if r2 else ".")))
            if wk:
                lines.append(L(hi, f"Normal 1-week swing: about ±{lvl(wk, u)} ({lvl(p - wk, u)}–{lvl(p + wk, u)}).",
                               f"Ek hafte ka normal swing: lagbhag ±{lvl(wk, u)} ({lvl(p - wk, u)}–{lvl(p + wk, u)})."))
            if r.high52:
                lines.append(L(hi, f"52-week high {lvl(r.high52, u)}.", f"52-week high {lvl(r.high52, u)}."))
            sp = L(hi, f"The first hurdle for {n} is around {sp_px(r1, u)}, about {dsp(r1)} percent away"
                       + (f"; if it closes above that, the next stop is near {sp_px(r2, u)}." if r2 else ".")
                       + (f" A normal week moves it roughly {sp_px(wk, u)} either way, so anything far beyond that needs real news." if wk else "")
                       + f" Keep in mind {tr_e}.",
                   f"{n} ke liye pehli rukawat {sp_px(r1, u)} ke aas-paas hai, lagbhag {dsp(r1)} percent upar"
                   + (f"; uske upar close aaya to agla padaav {sp_px(r2, u)} ke paas hai." if r2 else ".")
                   + (f" Ek normal hafte mein ye lagbhag {sp_px(wk, u)} upar-neeche hota hai, usse zyada ke liye koi badi wajah chahiye." if wk else "")
                   + f" Dhyaan rahe, abhi {tr_h}.")
        elif focus == "stoploss":
            if not s1:
                return None
            sl = s1 - 0.5 * atr if atr else s1 * 0.99
            lines.append(L(hi, f"Technical stop for a long: below support {lvl(s1, u)}, about {lvl(sl, u)} ({dist(sl):.1f}% risk).",
                           f"Long ke liye technical stop: support {lvl(s1, u)} ke neeche, lagbhag {lvl(sl, u)} ({dist(sl):.1f}% risk)."))
            lines.append(L(hi, "Size the position so this loss is what you can afford; not personal advice.",
                           "Position itni rakhiye ki ye loss aap jhel sakein; ye personal advice nahi."))
            sp = L(hi, f"For a long in {n}, the logical stop sits just under support at {sp_px(s1, u)}, so roughly {sp_px(sl, u)}. "
                       f"That's about {dsp(sl)} percent from here. If that feels like too much risk, take a smaller position rather than a tighter stop.",
                   f"{n} mein long ho to logical stop support {sp_px(s1, u)} ke thoda neeche banta hai, yaani lagbhag {sp_px(sl, u)}. "
                   f"Ye yahan se karib {dsp(sl)} percent hai. Agar itna risk zyada lage, to stop tight karne ki jagah position chhoti rakhiye.")
        elif focus == "advice":
            if not (s1 and r1):
                return None
            sl = s1 - 0.5 * atr if atr else s1 * 0.99
            room_up, room_dn = dist(r1), dist(sl)
            rr = room_up / room_dn if room_dn else 0
            good = r.trend == "up" and rr >= 1.2
            bad = r.trend == "down"
            verdict_e = ("The chart is on your side here" if good else
                         "The chart isn't on your side right now" if bad else "It's a mixed picture")
            verdict_h = ("Chart abhi aapke favour mein hai" if good else
                         "Chart abhi aapke favour mein nahi hai" if bad else "Tasveer mili-juli hai")
            lines.append(L(hi, f"{verdict_e}: trend {r.trend}, stop near {lvl(sl, u)} ({room_dn:.1f}%), first hurdle {lvl(r1, u)} ({room_up:.1f}%).",
                           f"{verdict_h}: trend {r.trend}, stop {lvl(sl, u)} ke paas ({room_dn:.1f}%), pehli rukawat {lvl(r1, u)} ({room_up:.1f}%)."))
            lines.append(L(hi, "Your call, not personal advice: fix the stop and size first.",
                           "Faisla aapka, ye personal advice nahi: pehle stop aur size tay kijiye."))
            sp = L(hi, f"I can't make that call for you, but here's how I'd look at {n}. {verdict_e}: {tr_e}. "
                       f"If you buy here, a sensible stop is just under support, around {sp_px(sl, u)}, that's {dsp(sl)} percent of risk, "
                       f"while the first hurdle is {dsp(r1)} percent away at {sp_px(r1, u)}. "
                       + ("That's a fair trade-off." if good else
                          "Risk and reward are roughly balanced, so there's no rush." if not bad else
                          "I'd rather wait for it to stop falling first."),
                   f"Ye faisla main aapke liye nahi le sakta, par {n} ko main aise dekhta hoon. {verdict_h}: {tr_h}. "
                   f"Agar yahan lete hain, to sahi stop support ke thoda neeche, lagbhag {sp_px(sl, u)} pe banta hai, yaani {dsp(sl)} percent risk, "
                   f"aur pehli rukawat {dsp(r1)} percent door {sp_px(r1, u)} pe hai. "
                   + ("Ye trade-off theek lagta hai." if good else
                      "Risk aur reward lagbhag barabar hain, to jaldbazi ki zarurat nahi." if not bad else
                      "Main pehle girawat rukne ka intezaar karti."))
        elif focus == "entry":
            if not (s1 and r1):
                return None
            if r.trend == "up":
                lines.append(L(hi, f"Trend up: better entries on dips toward {lvl(s1, u)}, or on a close above {lvl(r1, u)}.",
                               f"Trend up: behtar entry {lvl(s1, u)} ki taraf dip pe, ya {lvl(r1, u)} ke upar close pe."))
                sp = L(hi, f"{n} is in an uptrend, so I wouldn't chase it here. Better entries come on a dip toward {sp_px(s1, u)}, "
                           f"or on a clean close above {sp_px(r1, u)} if you trade breakouts. Keep the stop under support.",
                       f"{n} uptrend mein hai, isliye yahan peeche bhaagna theek nahi. Behtar entry {sp_px(s1, u)} ki taraf dip pe milti hai, "
                       f"ya agar aap breakout trade karte hain to {sp_px(r1, u)} ke upar saaf close pe. Stop support ke neeche rakhiye.")
            elif r.trend == "down":
                lines.append(L(hi, f"Trend down: no long entry until a close above {lvl(r1, u)}.",
                               f"Trend down: {lvl(r1, u)} ke upar close se pehle long entry nahi."))
                sp = L(hi, f"{n} is in a downtrend, so catching it here is risky. I'd wait for a close above {sp_px(r1, u)} before thinking of buying.",
                       f"{n} downtrend mein hai, girte chaaku ko pakadna risky hai. Kharidne ki sochne se pehle {sp_px(r1, u)} ke upar close ka intezaar kijiye.")
            else:
                lines.append(L(hi, f"Range {lvl(s1, u)}–{lvl(r1, u)}: buy near the bottom or on a breakout above {lvl(r1, u)}.",
                               f"Range {lvl(s1, u)}–{lvl(r1, u)}: neeche ke paas ya {lvl(r1, u)} ke upar breakout pe."))
                sp = L(hi, f"{n} is stuck between {sp_px(s1, u)} and {sp_px(r1, u)}. Buying near the bottom of that range, or after a breakout above it, makes more sense than the middle.",
                       f"{n} {sp_px(s1, u)} aur {sp_px(r1, u)} ke beech atka hai. Beech mein kharidne se behtar hai range ke neeche ke paas, ya upar breakout ke baad.")
        elif focus == "rsi":
            if r.rsi is None:
                return None
            z = "overbought" if r.rsi >= 70 else "oversold" if r.rsi <= 30 else "neutral"
            lines.append(f"RSI {r.rsi:.0f} · {z}")
            sp = L(hi, f"{n}'s RSI is about {r.rsi:.0f}, "
                       + ("which is stretched; it often cools off or moves sideways before the next leg." if z == "overbought" else
                          "which is oversold; a bounce can come, but in a downtrend oversold can stay oversold." if z == "oversold" else
                          "right in the middle, so momentum isn't extreme either way."),
                   f"{n} ka RSI lagbhag {r.rsi:.0f} hai, "
                   + ("yaani garam hai; aksar agle move se pehle thoda thanda hota hai ya sideways jaata hai." if z == "overbought" else
                      "yaani oversold; bounce aa sakta hai, par downtrend mein oversold lamba bhi reh sakta hai." if z == "oversold" else
                      "bilkul beech mein, matlab momentum kisi taraf extreme nahi hai."))
        elif focus == "vwap":
            if not r.vwap:
                return None
            above = p > r.vwap
            lines.append(f"VWAP {lvl(r.vwap, u)} · {'above' if above else 'below'}")
            sp = L(hi, f"{n} is trading {'above' if above else 'below'} today's VWAP near {sp_px(r.vwap, u)}, so intraday {'buyers' if above else 'sellers'} have the edge for now.",
                   f"{n} aaj ke VWAP {sp_px(r.vwap, u)} ke {'upar' if above else 'neeche'} hai, matlab intraday abhi {'buyers' if above else 'sellers'} ka palda bhaari hai.")
        elif focus == "trend":
            e200 = r.ema200
            lt = (L(hi, "above", "upar") if e200 and p > e200 else L(hi, "below", "neeche")) if e200 else ""
            lines.append(L(hi, f"Trend: {r.trend} (score {r.score:+d}/5)" + (f" · {lt} the 200-day average" if lt else ""),
                           f"Trend: {r.trend} (score {r.score:+d}/5)" + (f" · 200-day average ke {lt}" if lt else "")))
            sp = L(hi, f"{n}: {tr_e}" + (f", and it's {lt} its 200-day average, which is the long-term line most funds watch." if lt else ".")
                       + (f" Over the past month it's {r.ret_1m:+.1f}%." if r.ret_1m is not None else ""),
                   f"{n} ka {tr_h}" + (f", aur ye 200-day average ke {lt} hai, jise zyadatar funds long-term line maante hain." if lt else ".")
                   + (f" Pichle ek mahine mein {r.ret_1m:+.1f}%." if r.ret_1m is not None else ""))
        else:
            return None
        self.ctx = ("analysis", inst, r)
        self.last = [inst]
        card = {"type": "analysis", "name": n, "price": r.price, "chg": r.change_pct, "unit": u, "spark": r.spark, "ohlc": getattr(r, "ohlc", None), "tlab": getattr(r, "tlab", None),
                "trend": r.trend, "score": r.score, "rsi": r.rsi, "support": r.support, "resistance": r.resistance, "vwap": r.vwap}
        return Reply("\n".join(lines), hi, speech=for_speech(sp, hi), cards=[card], kind="analysis",
                     mood="up" if r.trend == "up" else "down" if r.trend == "down" else "neutral",
                     chips=self._follow_chips(inst, hi))

    def analyse(self, inst: Inst, hi, advice=False, focus: Optional[str] = None):
        r = analysis.analyse(inst.yahoo, inst.name)
        if not r:
            return self.quote_one(inst, hi)
        u = inst.unit
        if focus:
            fr = self._focused(inst, r, hi, focus)
            if fr:
                return fr
        s1 = r.support[0] if r.support else None
        r1 = r.resistance[0] if r.resistance else None
        s2 = r.support[1] if len(r.support) > 1 else None
        r2 = r.resistance[1] if len(r.resistance) > 1 else None
        trend_en = {"up": "uptrend", "down": "downtrend", "sideways": "sideways"}[r.trend]
        trend_hi = {"up": "uptrend", "down": "downtrend", "sideways": "sideways"}[r.trend]
        head = L(hi, f"{inst.name} {px(r.price, u)} ({pct(r.change_pct)}). Trend: {trend_en}, score {r.score:+d}/5",
                 f"{inst.name} {px(r.price, u)} ({pct(r.change_pct)}). Trend {trend_hi} hai, score {r.score:+d}/5")
        if r.rsi is not None:
            head += f", RSI {r.rsi:.0f}"
        head += "."
        lv = L(hi, f"Support {px(s1, u)}" + (f" / {px(s2, u)}" if s2 else "") + f", resistance {px(r1, u)}"
               + (f" / {px(r2, u)}" if r2 else "") + ".",
               f"Support {px(s1, u)}" + (f" / {px(s2, u)}" if s2 else "") + f", resistance {px(r1, u)}"
               + (f" / {px(r2, u)}" if r2 else "") + ".")
        if r.trend == "up":
            view = L(hi, f"Above {px(s1, u)} buyers stay in control; a close over {px(r1, u)} opens "
                         f"{px(r2, u) if r2 else 'new highs'}.",
                     f"Jab tak {px(s1, u)} ke upar hai, buyers ka control hai; {px(r1, u)} ke upar close aaya to "
                     f"{px(r2, u) if r2 else 'naye high'} khul sakte hain.")
        elif r.trend == "down":
            view = L(hi, f"Below {px(r1, u)} sellers stay in control; a close under {px(s1, u)} opens "
                         f"{px(s2, u) if s2 else 'lower levels'}.",
                     f"Jab tak {px(r1, u)} ke neeche hai, sellers ka control hai; {px(s1, u)} ke neeche close aaya to "
                     f"{px(s2, u) if s2 else 'aur neeche ke level'} khul sakte hain.")
        else:
            view = L(hi, f"Range {px(s1, u)}–{px(r1, u)}; wait for a close outside it.",
                     f"{px(s1, u)}–{px(r1, u)} ki range me hai; iske bahar close ka wait karna behtar.")
        extra = []
        if r.intraday == "above_vwap":
            extra.append(L(hi, "intraday above VWAP", "intraday VWAP ke upar"))
        elif r.intraday == "below_vwap":
            extra.append(L(hi, "intraday below VWAP", "intraday VWAP ke neeche"))
        if "rsi_hot" in r.notes:
            extra.append(L(hi, "RSI stretched, chase carefully", "RSI garam hai, peeche mat bhaago"))
        if "rsi_cold" in r.notes:
            extra.append(L(hi, "RSI oversold", "RSI oversold hai"))
        if "near_52w_high" in r.notes:
            extra.append(L(hi, "near its 52-week high", "52-week high ke paas"))
        if "near_52w_low" in r.notes:
            extra.append(L(hi, "near its 52-week low", "52-week low ke paas"))
        if "high_volume" in r.notes:
            extra.append(L(hi, f"volume {r.vol_ratio:.1f}× average", f"volume average ka {r.vol_ratio:.1f} guna"))
        # screen text: the card already shows price, change, trend, RSI and the level map -> keep words for meaning
        if r.trend == "up":
            gist = L(hi, f"Uptrend. Holding above {lvl(s1, u)} keeps buyers in control; a close over {lvl(r1, u)} is the next trigger.",
                     f"Uptrend hai. {lvl(s1, u)} ke upar tike rehne tak buyers ka control; {lvl(r1, u)} ke upar close agla trigger hai.")
        elif r.trend == "down":
            gist = L(hi, f"Downtrend. Below {lvl(r1, u)} sellers stay in control; losing {lvl(s1, u)} opens {lvl(s2, u) if s2 else 'lower levels'}.",
                     f"Downtrend hai. {lvl(r1, u)} ke neeche sellers ka control; {lvl(s1, u)} toota to {lvl(s2, u) if s2 else 'aur neeche'} khul sakta hai.")
        else:
            lean = ""
            if r.score > 0:
                lean = L(hi, ", leaning to buyers", ", buyers ki taraf jhukaav")
            elif r.score < 0:
                lean = L(hi, ", leaning to sellers", ", sellers ki taraf jhukaav")
            gist = L(hi, f"Range-bound between {lvl(s1, u)} and {lvl(r1, u)}{lean}. Wait for a close outside it.",
                     f"{lvl(s1, u)}–{lvl(r1, u)} ki range me hai{lean}. Iske bahar close ka wait karna behtar.")
        meta = list(extra)
        if r.atr:
            meta.append(L(hi, f"typical daily move {lvl(r.atr, u)}", f"roz ka aam move {lvl(r.atr, u)}"))
        txt = gist
        if meta:
            txt += "\n" + " · ".join(x[0].upper() + x[1:] for x in meta) + "."
        if advice:
            txt += "\n" + L(hi, "This is a technical read, not advice: decide your stop-loss and size before any trade.",
                            "Ye technical read hai, advice nahi: koi bhi trade se pehle apna stop-loss aur size fix kar lijiye.")
        tw_hi = {"up": "trend upar ki taraf hai, aur kaafi saaf hai", "down": "trend kamzor hai, neeche ki taraf",
                 "sideways": "abhi ye ek range me ghoom raha hai"}[r.trend]
        tw_en = {"up": "the trend is pointing up, and it's clean", "down": "the trend is weak, pointing down",
                 "sideways": "it's moving sideways in a range"}[r.trend]
        if abs(r.score) in (1, 2) and r.trend == "sideways":
            tw_hi += ", " + ("thoda buyers ki taraf jhukaav ke saath" if r.score > 0 else "thoda sellers ki taraf jhukaav ke saath")
            tw_en += ", " + ("leaning slightly to buyers" if r.score > 0 else "leaning slightly to sellers")
        if r.trend == "up":
            vs = L(hi, f"As long as it holds {sp_px(s1, u)}, buyers are in charge. A close above {sp_px(r1, u)} would be the next trigger.",
                   f"Jab tak {sp_px(s1, u)} bacha hua hai, control buyers ke haath me hai. {sp_px(r1, u)} ke upar close aaya to agla move ban sakta hai.")
        elif r.trend == "down":
            vs = L(hi, f"Below {sp_px(r1, u)} sellers stay in control. If {sp_px(s1, u)} breaks, it can slide further.",
                   f"{sp_px(r1, u)} ke neeche sellers ka control hai. Agar {sp_px(s1, u)} toota to ye aur neeche ja sakta hai.")
        else:
            vs = L(hi, f"I'd wait for a clean close outside {sp_px(s1, u)} to {sp_px(r1, u)} before reading direction.",
                   f"Main {sp_px(s1, u)} se {sp_px(r1, u)} ke bahar saaf close ka wait karunga, tabhi direction samajh aayegi.")
        rsi_s = ""
        if "rsi_hot" in r.notes:
            rsi_s = L(hi, " RSI is stretched, so chasing here is risky.", " RSI garam hai, isliye yahan peeche bhaagna risky hai.")
        elif "rsi_cold" in r.notes:
            rsi_s = L(hi, " RSI is oversold, a bounce is possible but not a signal.", " RSI oversold hai, bounce aa sakta hai par ye signal nahi hai.")
        mood_hi = ("thoda dabav me hai" if (r.change_pct or 0) < -0.3 else "achhi taakat dikha raha hai"
                   if (r.change_pct or 0) > 0.3 else "aaj shaant hai")
        mood_en = ("is under a little pressure" if (r.change_pct or 0) < -0.3 else "is showing strength"
                   if (r.change_pct or 0) > 0.3 else "is quiet today")
        opening = _rnd.choice([
            L(hi, f"{inst.name} {mood_en}, {sp_move(r.change_pct, hi).replace(' today', '')} at {sp_px(r.price, u)}.",
              f"{inst.name} {mood_hi}, {sp_px(r.price, u)} par, {sp_move(r.change_pct, hi)}."),
            L(hi, f"Right now {inst.name} trades near {sp_px(r.price, u)}, {sp_move(r.change_pct, hi)}.",
              f"Abhi {inst.name} {sp_px(r.price, u)} ke aas-paas hai, {sp_move(r.change_pct, hi)}."),
        ])
        picture = _rnd.choice([L(hi, f"Zooming out, {tw_en}.", f"Bada picture dekhein to {tw_hi}."),
                               L(hi, f"Overall, {tw_en}.", f"Overall {tw_hi}.")])
        levels = _rnd.choice([
            L(hi, f"Buyers have defended {sp_px(s1, u)}, and sellers wait near {sp_px(r1, u)}.",
              f"Neeche {sp_px(s1, u)} pe buyers khade hain, aur upar {sp_px(r1, u)} pe sellers."),
            L(hi, f"Support is near {sp_px(s1, u)}, resistance near {sp_px(r1, u)}.",
              f"Support {sp_px(s1, u)} ke paas hai aur resistance {sp_px(r1, u)} ke paas."),
        ])
        speech = opener(hi) + f"{opening} {picture} {levels} {vs}{rsi_s}"
        if advice:
            speech += L(hi, " And remember, this is a read of the chart, not advice. Fix your stop-loss first.",
                        " Aur haan, ye chart ka read hai, advice nahi. Pehle apna stop-loss fix kar lijiye.")
        self.ctx = ("analysis", inst, r)
        card = {"type": "analysis", "name": inst.name, "price": r.price, "chg": r.change_pct, "unit": u,
                "spark": r.spark, "ohlc": getattr(r, "ohlc", None), "tlab": getattr(r, "tlab", None), "trend": r.trend, "score": r.score, "rsi": r.rsi, "support": r.support,
                "resistance": r.resistance, "vwap": r.vwap}
        self.last = [inst]
        return Reply(txt, hi, speech=for_speech(speech, hi), cards=[card], kind="analysis",
                     mood="up" if r.score > 0 else "down" if r.score < 0 else "neutral",
                     chips=self._follow_chips(inst, hi)[1:] + [L(hi, "Read my chart", "Mera chart padho")])

    def returns(self, insts, hi):
        rows, parts = [], []
        for i in insts[:4]:
            b = data.bars(i.yahoo, "1d", "5y")
            if not b:
                continue
            c = b.c
            def ret(n):
                return (c[-1] / c[-1 - n] - 1) * 100 if len(c) > n else None
            r1w, r1m, r6m, r1y, r3y = ret(5), ret(21), ret(126), ret(250), ret(750)
            rows.append((i.name, f"1W {pct(r1w)} · 1M {pct(r1m)} · 6M {pct(r6m)}", r1y))
            parts.append(L(hi, f"{i.name}: 1 year {pct(r1y)}, 6 months {pct(r6m)}, 1 month {pct(r1m)}"
                               + (f", 3 years {pct(r3y)}" if r3y is not None else ""),
                           f"{i.name}: 1 saal {pct(r1y)}, 6 mahine {pct(r6m)}, 1 mahina {pct(r1m)}"
                           + (f", 3 saal {pct(r3y)}" if r3y is not None else "")))
        if not rows:
            return self._no_data(insts[0], hi)
        self.last = insts[:3]
        sp = []
        for i, (name, _, r1y) in zip(insts, rows):
            b = data.bars(i.yahoo, "1d", "5y")
            c = b.c if b else []
            r6 = (c[-1] / c[-127] - 1) * 100 if len(c) > 127 else None
            if r1y is None:
                continue
            tone = (L(hi, "almost flat", "lagbhag flat") if abs(r1y) < 3 else
                    L(hi, f"a solid {r1y:.0f} percent", f"badhiya {r1y:.0f} percent") if r1y > 15 else
                    L(hi, f"about {r1y:.0f} percent", f"lagbhag {r1y:.0f} percent") if r1y > 0 else
                    L(hi, f"a loss of about {abs(r1y):.0f} percent", f"lagbhag {abs(r1y):.0f} percent ka nuksaan"))
            line = L(hi, f"Over one year {name} gave {tone}", f"Ek saal me {name} ne {tone} diya")
            if r6 is not None and (r6 > 0) != (r1y > 0) and abs(r6) > 5:
                line += L(hi, f", but the last six months turned it around, {r6:+.0f} percent.",
                          f", lekin pichle 6 mahine me tasveer badli hai, {r6:+.0f} percent.")
            else:
                line += "."
            sp.append(line)
        return Reply(". ".join(parts) + ".", hi, speech=for_speech(opener(hi) + " ".join(sp), hi),
                     cards=[{"type": "table", "title": L(hi, "Returns (1Y)", "Returns (1 saal)"), "rows": rows}],
                     kind="returns")

    def compare(self, insts, hi):
        rows = []
        best = None
        for i in insts[:4]:
            r = analysis.analyse(i.yahoo, i.name)
            if not r:
                continue
            rows.append((i.name, f"{L(hi, 'today', 'aaj')} {pct(r.change_pct)} · 1M {pct(r.ret_1m)} · "
                                 f"{r.trend}", r.ret_1y))
            if best is None or (r.ret_1y or -999) > (best[1].ret_1y or -999):
                best = (i, r)
        if not rows:
            return self._no_data(insts[0], hi)
        parts = [f"{n}: {v}, 1Y {pct(y)}" for n, v, y in rows]
        txt = "\n".join(parts)
        if best and len(rows) >= 2:
            txt += "\n" + L(hi, f"Stronger over the past year: {best[0].name}. Past strength isn't a forecast.",
                            f"Pichle 1 saal me zyada strong: {best[0].name}. Purani strength aage ki guarantee nahi.")
        self.last = insts[:3]
        speech = ""
        if best and len(rows) >= 2:
            others = [r[0] for r in rows if r[0] != best[0].name]
            speech = L(hi, f"Over the past year {best[0].name} has done better than {', '.join(others)}, "
                           f"{best[1].ret_1y:+.1f} percent against {', '.join(f'{r[2]:+.1f} percent' for r in rows if r[0] != best[0].name and r[2] is not None)}. ",
                       f"Pichle ek saal me {best[0].name} ne {', '.join(others)} se behtar kiya, "
                       f"{best[1].ret_1y:+.1f} percent ke mukable {', '.join(f'{r[2]:+.1f} percent' for r in rows if r[0] != best[0].name and r[2] is not None)}. ")
            speech += L(hi, "Remember, past strength isn't a forecast.", "Par yaad rahe, purani strength aage ki guarantee nahi.")
        return Reply(txt, hi, speech=for_speech(opener(hi) + speech, hi) if speech else "",
                     cards=[{"type": "table", "title": L(hi, "Comparison", "Comparison"), "rows": rows}],
                     kind="compare")

    # ------------------------------------------------------------- market wide
    def _n50_quotes(self, universe="50"):
        lst = symbols.nifty500() if universe == "500" else symbols.nifty50()
        syms = [s + ".NS" for s, _, _ in lst]
        qs = data.quotes(syms)
        names = {s + ".NS": symbols.stock(s).name for s, _, _ in lst}
        inds = {s + ".NS": ind for s, _, ind in lst}
        return qs, names, inds

    def update(self, hi):
        heads = [symbols.NIFTY, symbols.BANKNIFTY, symbols.SENSEX, symbols.VIX]
        f_heads = POOL.submit(data.quotes, [i.yahoo for i in heads])
        f_n50 = POOL.submit(self._n50_quotes)
        f_glob = POOL.submit(data.quotes, ["^GSPC", "GC=F", "CL=F", "USDINR=X"])
        f_news = POOL.submit(newsdesk.market, 2)
        hq = f_heads.result()
        qs, names, _ = f_n50.result()
        gq = f_glob.result()
        nifty = hq.get("^NSEI")
        if not nifty:
            return self._no_data(symbols.NIFTY, hi)
        parts = []
        for i in heads[:3]:
            q = hq.get(i.yahoo)
            if q:
                parts.append(f"{i.name} {px(q.price)} ({pct(q.change_pct)})")
        line1 = self._state_prefix(hi) + ", ".join(parts) + "."
        lines = [line1]
        movers = sorted([(names[s], q.change_pct) for s, q in qs.items() if q.change_pct is not None],
                        key=lambda x: -x[1])
        if movers:
            adv = sum(1 for _, c in movers if c > 0)
            dec = sum(1 for _, c in movers if c < 0)
            g, l = movers[0], movers[-1]
            lines.append(L(hi, f"Nifty 50 breadth: {adv} up, {dec} down. Leader {g[0]} {pct(g[1])}, laggard {l[0]} {pct(l[1])}.",
                           f"Nifty 50 me {adv} stocks upar, {dec} neeche. Sabse aage {g[0]} {pct(g[1])}, sabse peeche {l[0]} {pct(l[1])}."))
        vix = hq.get("^INDIAVIX")
        if vix:
            mood = (L(hi, "calm", "market shaant hai") if vix.price < 13 else
                    L(hi, "normal", "normal hai") if vix.price < 18 else L(hi, "nervous", "ghabrahat hai"))
            lines.append(L(hi, f"VIX {vix.price:.1f} ({mood}).", f"VIX {vix.price:.1f}, yaani {mood}."))
        gl = []
        for sym, nm in (("^GSPC", "S&P 500"), ("GC=F", "Gold"), ("CL=F", "Crude"), ("USDINR=X", "USD/INR")):
            q = gq.get(sym)
            if q:
                gl.append(f"{nm} {pct(q.change_pct)}" if sym != "USDINR=X" else f"{nm} {q.price:.2f}")
        if gl:
            lines.append(L(hi, "Cues: ", "Global: ") + ", ".join(gl) + ".")
        heads_n = f_news.result()
        if heads_n:
            lines.append(L(hi, "Top story: ", "Badi khabar: ") + f"{heads_n[0].title} ({heads_n[0].source}, {heads_n[0].age})")
        txt = "\n".join(lines)
        nf = nifty.change_pct or 0
        bn = hq.get("^NSEBANK")
        if abs(nf) < 0.15:
            tone = L(hi, "a quiet, flat session", "kaafi shaant, flat session")
        elif nf > 0:
            tone = L(hi, "a positive day" if nf < 0.8 else "a strong day", "achha din" if nf < 0.8 else "kaafi strong din")
        else:
            tone = L(hi, "a soft day" if nf > -0.8 else "a weak day", "thoda dabav wala din" if nf > -0.8 else "kamzor din")
        live = session.state() == "open"
        speech = opener(hi) + L(hi, (f"Right now it's {tone}." if live else f"The last session was {tone}.") + f" Nifty is at {sp_px(nifty.price)}, {sp_move(nifty.change_pct, hi)}",
                                (f"Abhi {tone} chal raha hai." if live else f"Pichla session {tone} raha.") + f" Nifty {sp_px(nifty.price)} par hai, {sp_move(nifty.change_pct, hi)}")
        if bn:
            speech += L(hi, f", and Bank Nifty is {sp_move(bn.change_pct, hi).replace(' today', '')}.",
                        f", aur Bank Nifty {sp_move(bn.change_pct, hi).replace('aaj ', '')}.")
        if movers:
            speech += L(hi, f" Breadth is {'positive' if adv > dec else 'negative'}, {adv} up and {dec} down. {g[0]} led the gains.",
                        f" Breadth {'positive' if adv > dec else 'negative'} hai, {adv} stocks upar aur {dec} neeche. Sabse aage {g[0]} raha.")
        if vix:
            speech += L(hi, f" VIX at {vix.price:.0f} says the mood is {mood}.", f" VIX {vix.price:.0f} hai, yaani {mood}.")
        rows = [(i.name, px(hq[i.yahoo].price), hq[i.yahoo].change_pct) for i in heads if i.yahoo in hq]
        cards = [{"type": "table", "title": L(hi, "Market", "Market"), "rows": rows}]
        sp = self._intraday(symbols.NIFTY)
        if sp:
            cards.insert(0, {"type": "quote", "name": "Nifty 50", "price": nifty.price, "chg": nifty.change_pct,
                             "unit": "", "spark": sp, "hi": nifty.day_high, "lo": nifty.day_low})
        return Reply(txt, hi, speech=for_speech(speech, hi), cards=cards, kind="update",
                     mood="up" if nifty.up else "down",
                     chips=([ "Top gainers", "Sectors kaise hain", "Nifty analysis", "Global market"] if hi else
                            ["Top gainers", "Sectors", "Analyse Nifty", "Global markets"]))

    def movers(self, t, hi, losers_first=False):
        uni = "500" if word_in(t, ["500", "midcap", "smallcap", "broad", "all stocks", "saare"]) else "50"
        qs, names, _ = self._n50_quotes(uni)
        mv = sorted([(names[s], q.change_pct, q.price) for s, q in qs.items() if q.change_pct is not None],
                    key=lambda x: -x[1])
        if not mv:
            return self._no_data(symbols.NIFTY, hi)
        g, l = mv[:5], mv[-5:][::-1]
        show = (l, g) if losers_first else (g, l)
        t1 = L(hi, "Top losers" if losers_first else "Top gainers", "Sabse zyada gire" if losers_first else "Sabse zyada bhaage")
        t2 = L(hi, "Top gainers" if losers_first else "Top losers", "Sabse zyada bhaage" if losers_first else "Sabse zyada gire")
        lab = f"Nifty {uni}"
        txt = (self._state_prefix(hi) + f"{lab} · {t1}: " + ", ".join(f"{n} {pct(c)}" for n, c, _ in show[0][:3])
               + f". {t2}: " + ", ".join(f"{n} {pct(c)}" for n, c, _ in show[1][:3]) + ".")
        cards = [{"type": "table", "title": f"{lab} · {t1}", "rows": [(n, px(p, '₹'), c) for n, c, p in show[0]]},
                 {"type": "table", "title": t2, "rows": [(n, px(p, '₹'), c) for n, c, p in show[1]]}]
        adv = sum(1 for _, c, _ in mv if c > 0)
        speech = L(hi, f"{g[0][0]} led {lab}, {sp_move(g[0][1], hi).replace(' today', '')}, followed by {g[1][0]}. "
                       f"The biggest drag was {l[0][0]}, {sp_move(l[0][1], hi).replace(' today', '')}. "
                       f"Overall {adv} of {len(mv)} stocks closed higher.",
                   f"{lab} me sabse aage {g[0][0]} raha, {sp_move(g[0][1], hi).replace('aaj ', '')}, uske baad {g[1][0]}. "
                   f"Sabse zyada dabav {l[0][0]} me tha, {sp_move(l[0][1], hi).replace('aaj ', '')}. "
                   f"Kul mila ke {len(mv)} me se {adv} stocks upar rahe.")
        return Reply(txt, hi, speech=for_speech(opener(hi) + speech, hi), cards=cards, kind="movers",
                     mood="down" if losers_first else "up")

    def sectors(self, hi):
        secs = [(k, v) for k, v in symbols.SECTORS.items()]
        qs = data.quotes([v.yahoo for _, v in secs])
        rows = sorted([(v.name, px(qs[v.yahoo].price), qs[v.yahoo].change_pct) for _, v in secs
                       if v.yahoo in qs and qs[v.yahoo].change_pct is not None], key=lambda r: -r[2])
        if not rows:
            return self._no_data(symbols.NIFTY, hi)
        best, worst = rows[:2], rows[-2:][::-1]
        txt = self._state_prefix(hi) + L(hi, "Strongest: " + ", ".join(f"{n} {pct(c)}" for n, _, c in best)
                                         + ". Weakest: " + ", ".join(f"{n} {pct(c)}" for n, _, c in worst) + ".",
                                         "Sabse strong: " + ", ".join(f"{n} {pct(c)}" for n, _, c in best)
                                         + ". Sabse kamzor: " + ", ".join(f"{n} {pct(c)}" for n, _, c in worst) + ".")
        ups = sum(1 for r in rows if r[2] > 0)
        def short(n):
            return n.replace("Nifty ", "")
        speech = L(hi, f"{short(best[0][0])} and {short(best[1][0])} led the day, while {short(worst[0][0])} and "
                       f"{short(worst[1][0])} lagged. {ups} of {len(rows)} sectors were green, so the "
                       f"{'buying was broad' if ups >= len(rows) * 0.7 else 'mood was selective' if ups >= len(rows) * 0.4 else 'pressure was broad'}.",
                   f"Aaj {short(best[0][0])} aur {short(best[1][0])} sabse aage rahe, jabki {short(worst[0][0])} aur "
                   f"{short(worst[1][0])} peeche. {len(rows)} me se {ups} sectors green the, yaani "
                   f"{'kharidari har taraf thi' if ups >= len(rows) * 0.7 else 'market selective tha' if ups >= len(rows) * 0.4 else 'dabav har taraf tha'}.")
        return Reply(txt, hi, speech=for_speech(opener(hi) + speech, hi),
                     cards=[{"type": "table", "title": L(hi, "Sectors", "Sectors"), "rows": rows}],
                     kind="sectors", mood="up" if rows[len(rows) // 2][2] >= 0 else "down")

    def global_markets(self, hi):
        insts = [symbols.SPX, symbols.NASDAQ, symbols.DOW, symbols.NIKKEI, symbols.HANGSENG, symbols.FTSE,
                 symbols.DAX, symbols.GOLD, symbols.CRUDE, symbols.USDINR, symbols.US10Y]
        fut = data.quotes(["ES=F", "NQ=F"])
        r = self.quotes(insts, hi, title=L(hi, "Global markets", "Global markets"))
        if r.kind == "error":
            return r
        us = [i for i in insts[:3]]
        qs = data.quotes([i.yahoo for i in insts])
        ups = [i.name for i in insts[:7] if i.yahoo in qs and (qs[i.yahoo].change_pct or 0) > 0]
        downs = [i.name for i in insts[:7] if i.yahoo in qs and (qs[i.yahoo].change_pct or 0) < 0]
        line = L(hi, f"Up: {', '.join(ups) or 'none'}. Down: {', '.join(downs) or 'none'}.",
                 f"Upar: {', '.join(ups) or 'koi nahi'}. Neeche: {', '.join(downs) or 'koi nahi'}.")
        es = fut.get("ES=F")
        if es and es.change_pct is not None:
            line += L(hi, f" US futures {pct(es.change_pct)}.", f" US futures {pct(es.change_pct)}.")
        r.text = line + "\n" + r.text
        usq = [qs.get(i.yahoo) for i in insts[:3]]
        us_up = sum(1 for q in usq if q and (q.change_pct or 0) > 0)
        asia = [qs.get(i.yahoo) for i in insts[3:5]]
        eu = [qs.get(i.yahoo) for i in insts[5:7]]
        tone = lambda qq: (sum(1 for q in qq if q and (q.change_pct or 0) > 0), len([q for q in qq if q]))
        a_up, a_n = tone(asia)
        e_up, e_n = tone(eu)
        nas = qs.get("^IXIC")
        cr = qs.get("CL=F")
        speech = L(hi, f"Global cues are {'positive' if us_up >= 2 else 'negative' if us_up == 0 else 'mixed'}. "
                       f"Wall Street closed {'higher' if us_up >= 2 else 'lower' if us_up == 0 else 'mixed'}"
                       + (f", Nasdaq {sp_move(nas.change_pct, hi).replace(' today', '')}" if nas else "") + ". "
                       f"Asia is {'green' if a_up == a_n else 'red' if a_up == 0 else 'mixed'}, Europe "
                       f"{'green' if e_up == e_n else 'red' if e_up == 0 else 'mixed'}."
                       + (f" Crude is near {cr.price:.0f} dollars." if cr else ""),
                   f"Global cues {'positive' if us_up >= 2 else 'negative' if us_up == 0 else 'mixed'} hain. "
                   f"US market {'upar' if us_up >= 2 else 'neeche' if us_up == 0 else 'mixed'} band hua"
                   + (f", Nasdaq {sp_move(nas.change_pct, hi).replace('aaj ', '')}" if nas else "") + ". "
                   f"Asia {'green' if a_up == a_n else 'red' if a_up == 0 else 'mixed'} hai, Europe "
                   f"{'green' if e_up == e_n else 'red' if e_up == 0 else 'mixed'}."
                   + (f" Crude {cr.price:.0f} dollar ke paas hai." if cr else ""))
        r.speech = for_speech(opener(hi) + speech, hi)
        r.kind = "global"
        return r

    # ------------------------------------------------------------- news
    def news(self, found, hi, why=False):
        """Fresh, about the thing asked for, and with how well each story is supported (newsdesk.py)."""
        inst = found[0] if found else None
        if inst is not None:
            self.last = found[:3]
        wide = inst is None or inst.kind == "index"
        items = newsdesk.market(5) if wide else newsdesk.company(inst, 5)
        who = inst.name if inst else L(hi, "the market", "market")
        q = data.quote(inst.yahoo, inst.name) if inst else data.quote("^NSEI", "Nifty 50")
        move = f"{q.name if inst is None else inst.name} {px(q.price, inst.unit if inst else '')} ({pct(q.change_pct)})" if q else ""
        if not items:
            txt = L(hi, f"I found no dependable report that names {who} in the last 3 days.", f"Pichle 3 din mein {who} ka naam lene wali koi bharosemand khabar nahi mili.")
            return Reply((move + ". " if move else "") + txt, hi, kind="news", cards=[])
        lines = [f"• {s.title} ({s.source}, {s.age}, {s.badge(hi)})" for s in items]
        txt = (move + ". " if move else "") + L(hi, f"Latest on {who}:", f"{who} ki taaza khabar:") + "\n" + "\n".join(lines)
        s = items[0]
        src = L(hi, "The company told NSE", "Company ne NSE ko bataya") if s.filing else L(hi, f"{s.source} reports", f"{s.source} ki report hai")
        sure = {"filing": "", "many": L(hi, f" {1 + len(s.also)} outlets carry it.", f" Ye {1 + len(s.also)} jagah chhapi hai."),
                "one": L(hi, " So far it is a single report.", " Abhi tak ye ek hi report hai.")}[s.status]
        head = f"{who if inst else 'Nifty'} {sp_move(q.change_pct, hi)}. " if q and q.change_pct is not None and not hi else \
            f"{who if inst else 'Nifty'} {sp_move(q.change_pct, hi)} hai. ".replace("hai hai", "hai") if q and q.change_pct is not None else ""
        head = head.replace(" up ", " is up ", 1).replace(" down ", " is down ", 1).replace(" flat ", " is flat ", 1) if not hi else head
        speech = head + f"{src}, {s.spoken_age(hi)}: ⟦{s.title.rstrip('.')}⟧.{sure}"
        if why and head and inst is not None and inst.yahoo != "^NSEI":      # "why": the comparison first, the reasons follow
            n = data.quote("^NSEI", "Nifty 50")
            if n and n.change_pct is not None and q.change_pct is not None:
                own = abs(q.change_pct - n.change_pct) > 1
                speech = head + L(hi, f"Nifty itself is {sp_move(n.change_pct, hi).replace(' today', '')}, so " + (
                    "this is more than just the market." if own else "a good part of this is the whole market.") + " Let's look at the reasons.",
                    f"Nifty khud {sp_move(n.change_pct, hi).replace('aaj ', '')} hai, yaani " + (
                    "ye sirf market ki wajah se nahi hai." if own else "iska bada hissa poore market ki wajah se hai.") + " Wajah dekhte hain.")
        elif why and head:
            speech = head + L(hi, "Let's look at the reasons.", "Wajah dekhte hain.")
        title = f"{inst.name} news" if inst else "Market news"
        return Reply(txt, hi, speech=for_speech(speech, hi), kind="news", cards=[{"type": "news", "title": title, "items": [
            (s.age, s.source, s.title, s.link, s.badge(hi), s.text) for s in items]}])

    # ------------------------------------------------------------- operator mode
    def _operate(self, text, t, found, hi):
        """'X kholo' -> open it now (no AI). A real on-screen task -> operator mode (AI computer use)."""
        from . import operate as OPR
        q = OPR.quick(text, found)
        if q:
            ok = OPR.open_target(q)
            head = L(hi, f"Opened {q['label']}." if ok else f"Couldn't open {q['label']}.",
                     f"{q['label']} khol diya." if ok else f"{q['label']} nahi khul paya.")
            if ok and q.get("sym") is not None:
                try:
                    r = self.fundamentals(q["sym"], hi)
                    r.text = head + " " + r.text
                    r.speech = head + " " + (r.speech or "")
                    return r
                except Exception:  # noqa: BLE001
                    pass
            return Reply(head, hi, kind="opened")
        if not OPR.wants_operator(text):
            return None
        if not OPR._key():
            return Reply(L(hi, "Operator mode needs an AI key. Add ANTHROPIC_API_KEY to ~/Library/Application Support/"
                               "Friday/.env (or sign in with the plug button), then ask again. Opening pages and apps "
                               "works without it: say \"TradingView pe Reliance kholo\".",
                           "Operator mode ke liye AI key chahiye. ~/Library/Application Support/Friday/.env me "
                           "ANTHROPIC_API_KEY daal dijiye, phir boliye. Pages aur apps kholna bina key ke chalta hai, "
                           "jaise \"TradingView pe Reliance kholo\"."), hi, kind="chat")
        pm = OPR.permissions()
        miss = [n for k, n in (("screen", "Screen Recording"), ("ax", "Accessibility")) if not pm[k]]
        if miss:
            return Reply(L(hi, f"To work your Mac I need {' and '.join(miss)} permission. I've opened the Permissions "
                               f"panel: turn them on, restart Ultron, and ask again.",
                           f"Mac chalane ke liye mujhe {' aur '.join(miss)} ki permission chahiye. Permissions panel "
                           f"khol diya hai: on kijiye, Ultron restart kijiye, phir boliye."), hi, kind="perm_operator")
        return Reply(L(hi, "On it, boss. Press Esc or say 'stop' to stop me.",
                       "Ji boss, kar raha hoon. Rokna ho to Esc dabaiye ya 'ruk jao' boliye."),
                     hi, kind="operate", extra={"task": text})

    # ------------------------------------------------------------- chart on screen
    def read_screen(self, question, hi):
        """Looks at the front window: a chart is read as a chart; anything else is read as text."""
        if self.chart_reader:
            r = self.chart_reader()
            if r is not None:
                return self.read_chart(hi, reading=r, question=question)
        if not self.screen_reader:
            return Reply(L(hi, "Screen reading isn't available here.", "Screen reading yahan available nahi hai."), hi)
        s = self.screen_reader()
        if not s:
            return Reply(L(hi, "I can't see your screen yet. Allow Screen Recording for Ultron in System Settings › "
                               "Privacy & Security, then ask again.",
                           "Abhi main screen nahi dekh pa raha. System Settings › Privacy & Security me Ultron ko "
                           "Screen Recording ki permission dijiye, phir poochiye."), hi, kind="screen")
        if self.llm and self.llm.ready():
            ans = self.llm.answer(question, {"screen_app": s["app"], "screen_title": s["title"],
                                             "screen_text": s["text"]}, self.history[-4:], hindi=hi)
            if ans:
                return Reply(ans, hi, kind="screen")
        found = symbols.find(s["title"] + "\n" + s["text"][:3000], limit=6)
        found = [f for f in found if f.kind in ("stock", "index", "commodity", "crypto", "fx")]
        head = L(hi, f"On your screen: {s['app']}" + (f", \"{s['title'][:60]}\"" if s['title'] else "") + ".",
                 f"Screen par {s['app']} khula hai" + (f", \"{s['title'][:60]}\"" if s['title'] else "") + ".")
        if not found:
            words = len(s["text"].split())
            return Reply(head + " " + L(hi, f"I read {words} words but no stock, index or commodity name in them. "
                                            "Open a chart or a stock page and ask again.",
                                        f"Maine {words} words padhe, par koi stock, index ya commodity ka naam nahi mila. "
                                        "Koi chart ya stock page kholiye aur phir poochiye."), hi, kind="screen")
        self.last = found[:3]
        main = found[0]
        r = self.analyse(main, hi)
        others = [f.name for f in found[1:5]]
        r.text = head + " " + L(hi, f"Main item: {main.name}.", f"Main naam: {main.name}.") + (
            L(hi, " Also seen: ", " Saath me: ") + ", ".join(others) + "." if others else "") + "\n" + r.text
        r.speech = for_speech(head + " " + r.speech if not hi else head, hi) if False else for_speech(
            head, hi) + " " + r.speech
        r.kind = "screen"
        return r

    def read_chart(self, hi, reading=None, question=""):
        if not self.chart_reader and reading is None:
            return Reply(L(hi, "The chart reader isn't available here.", "Chart reader yahan available nahi hai."), hi)
        r = reading if reading is not None else self.chart_reader()
        if r is None and self.screen_reader and question:
            s = self.screen_reader()
            if s and symbols.find(s["title"] + "\n" + s["text"][:3000]):
                return self.read_screen(question, hi)
        if r is None and getattr(getattr(self.chart_reader, "__self__", None), "last_error", "") == "permission":
            return Reply(L(hi, "I need Screen Recording permission to see your chart. I've opened the settings: turn on "
                               "Ultron under Privacy & Security › Screen Recording, then quit and reopen Ultron.",
                           "Chart dekhne ke liye mujhe Screen Recording permission chahiye. Settings khol di hai: Privacy & "
                           "Security › Screen Recording mein Ultron on kijiye, phir Ultron ko band karke dobara kholiye."),
                         hi, kind="perm_screen")
        if r is None:
            return Reply(L(hi, "I don't see a chart on your screen. Open a candlestick chart (TradingView, broker, "
                               "MWS Charts) and ask again. Screen Recording permission is needed.",
                           "Screen par koi chart nahi dikh raha. Koi candlestick chart kholiye (TradingView, broker, "
                           "MWS Charts) aur phir poochiye. Screen Recording permission chahiye."), hi, kind="chart")
        self.ctx = ("chart", None, r)
        if "htf" not in r:
            try:                                      # the daily picture for the multi-timeframe step (worker thread)
                from .chartdraw import htf_context
                r["htf"] = htf_context(r)
            except Exception as e:  # noqa: BLE001
                print("htf:", repr(e), flush=True)
                r["htf"] = None
        m = r.get("meta", {})
        sym = m.get("symbol") or L(hi, "This chart", "Ye chart")
        tf = m.get("timeframe") or ""
        b = r.get("bias", {})
        bias = b.get("bias", "neutral")
        conf = b.get("confidence")
        u = r.get("unit") or "₹"
        last = r.get("last_close")
        bias_hi = {"bullish": "bullish", "bearish": "bearish", "neutral": "neutral"}.get(bias, bias)
        head = L(hi, f"{sym} {tf}: {bias} ({conf}% confidence), last {px(last, u)}.",
                 f"{sym} {tf}: {bias_hi} hai ({conf}% confidence), last price {px(last, u)}.")
        reasons = ", ".join(b.get("reasons", [])[:3])
        if reasons:
            head += L(hi, f" Why: {reasons}.", f" Kyun: {reasons}.")
        sup = [l for l in r.get("levels", []) if l["kind"] == "support" and last and l["price"] < last]
        res = [l for l in r.get("levels", []) if l["kind"] == "resistance" and last and l["price"] > last]
        sup.sort(key=lambda l: -l["price"]); res.sort(key=lambda l: l["price"])
        lines = [head]
        if sup or res:
            lines.append(L(hi, "Support " + (px(sup[0]["price"], u) if sup else "–") + ", resistance "
                           + (px(res[0]["price"], u) if res else "–") + ".",
                           "Support " + (px(sup[0]["price"], u) if sup else "–") + ", resistance "
                           + (px(res[0]["price"], u) if res else "–") + "."))
        inv = r.get("invalidation") or {}
        plain = r.get("plain") or []
        flip = next((p for p in plain if "changes if" in p), "")
        if flip:
            lines.append(flip)
        watch = next((p for p in plain if p.startswith("Watch first")), "")
        if watch:
            lines.append(watch.split(".")[0] + ".")
        ev = [e for e in r.get("events", []) if e.get("scope") != "internal"][-1:] or r.get("events", [])[-1:]
        if ev:
            e = ev[0]
            lines.append(L(hi, f"Last structure event: {e['kind']} {e['direction']} at {px(e['level'], u)}.",
                           f"Aakhri structure event: {e['kind']} {e['direction']} {px(e['level'], u)} par."))
        fresh = [z for z in r.get("obs", []) + r.get("fvgs", []) if z.get("status") in ("fresh", "partial")]
        if fresh and last:
            z = min(fresh, key=lambda z: min(abs(z["top"] - last), abs(z["bottom"] - last)))
            lines.append(L(hi, f"Nearest fresh zone: {z['label']} {px(z['bottom'], u)}–{px(z['top'], u)}.",
                           f"Sabse paas fresh zone: {z['label']} {px(z['bottom'], u)}–{px(z['top'], u)}."))
        live = None
        if m.get("symbol"):
            fl = symbols.find(m["symbol"])
            if fl:
                self.last = fl[:1]
                live = data.quote(fl[0].yahoo)
                if live and m.get("timeframe_min", 0) >= 1440 or (live and session.state() != "open"):
                    pass
        txt = "\n".join(lines)
        bw = {"bullish": L(hi, "bullish", "bullish"), "bearish": L(hi, "bearish", "bearish")}.get(bias, L(hi, "neutral", "neutral"))
        speech = L(hi, f"Your chart shows {sym}{' on the ' + tf if tf else ''}, and it reads {bw}, about {conf} percent confidence.",
                   f"Aapke chart pe {sym}{' ' + tf if tf else ''} hai, aur ye {bw} dikh raha hai, lagbhag {conf} percent confidence.")
        if reasons:
            speech += L(hi, f" Mainly because of {reasons}.", f" Wajah: {reasons}.")
        if sup:
            speech += L(hi, f" The nearest support is around {sp_px(sup[0]['price'], u)}", f" Sabse paas support {sp_px(sup[0]['price'], u)} ke aas-paas hai")
            speech += (L(hi, f" and resistance around {sp_px(res[0]['price'], u)}.", f" aur resistance {sp_px(res[0]['price'], u)} ke paas.") if res else ".")
        import re as _re
        m_flip = _re.search(r"above ₹?([\d,\.]+)|below ₹?([\d,\.]+)", flip or "")
        if m_flip:
            lvl_ = (m_flip.group(1) or m_flip.group(2)).replace(",", "")
            up_ = m_flip.group(1) is not None
            speech += L(hi, f" The trend changes only on a close {'above' if up_ else 'below'} {lvl_}.",
                        f" Trend tabhi badlega jab {lvl_} ke {'upar' if up_ else 'neeche'} close aaye.")
        card = {"type": "chart", "name": f"{sym} {tf}", "bias": bias, "conf": conf, "price": last, "unit": u,
                "support": [l["price"] for l in sup[:2]], "resistance": [l["price"] for l in res[:2]],
                "spark": [c[3] if isinstance(c, (list, tuple)) else getattr(c, "c", None) for c in r.get("bars", [])][-80:]}
        card["spark"] = [x for x in card["spark"] if isinstance(x, (int, float))]
        return Reply(txt, hi, speech=for_speech(speech, hi), cards=[card], kind="chart",
                     mood="up" if bias == "bullish" else "down" if bias == "bearish" else "neutral",
                     chips=[L(hi, "Explain more", "Aur samjhao")] + (self._follow_chips(self.last[0], hi)[1:2] if self.last else []))

    # ------------------------------------------------------------- fundamentals / equity research
    def fundamentals(self, inst: Inst, hi, full=False):
        from . import fundamentals as F
        f = F.get(inst.nse or inst.yahoo.replace(".NS", ""))
        if not f:
            r = self.analyse(inst, hi)
            r.text = L(hi, "I couldn't load this company's financials just now, so here is the chart view.\n",
                       "Abhi is company ke financials load nahi ho paye, isliye chart ka view de raha hoon.\n") + r.text
            return r
        R = F.research(f)
        self.ctx = ("fund", inst, (f, R))
        bank = "Financing Margin %" in f.quarters
        q = data.quote(inst.yahoo)
        price = q.price if q else f.r("Current Price")
        tiles = [("Market cap", f"₹{indian(R['mcap'], 0)} Cr" if R.get("mcap") else "–"),
                 ("P/E", f"{R['pe']:.1f}" if R.get("pe") else "–"),
                 ("P/B", f"{R['pb']:.1f}" if R.get("pb") else "–"),
                 ("ROE", f"{R['roe']:.1f}%" if R.get("roe") is not None else "–"),
                 ("ROCE" if not bank else "Div. yield",
                  (f"{R['roce']:.1f}%" if R.get("roce") is not None else "–") if not bank else
                  (f"{R['divy']:.2f}%" if R.get("divy") is not None else "–")),
                 ("Promoters", f"{R['promoter']:.1f}%" if R.get("promoter") is not None else "–")]
        cards = [{"type": "facts", "title": f"{inst.name} · fundamentals", "tiles": tiles}]
        sales_row = "Revenue" if bank else "Sales"
        rows = []
        for i in range(-4, 0):
            if len(f.q_heads) >= -i:
                sv, pv = f.q(sales_row, i), f.q("Net Profit", i)
                prev_p = f.q("Net Profit", i - 4) if len(f.q_heads) >= 4 - i else None
                yoy = ((pv / prev_p - 1) * 100 if pv is not None and prev_p not in (None, 0) and prev_p > 0 else None)
                rows.append((f.q_heads[i], f"{indian(sv, 0) if sv is not None else '–'} / {indian(pv, 0) if pv is not None else '–'}", yoy))
        if rows:
            cards.append({"type": "table", "title": L(hi, f"Quarterly {sales_row.lower()} / net profit (₹ Cr) · profit YoY",
                                                      f"Quarterly {sales_row.lower()} / net profit (₹ Cr) · profit YoY"),
                          "rows": rows})
        checks = [c for c in R["checks"] if not (bank and c[0] == "margins")]
        cards.append({"type": "checks", "title": L(hi, "Ultron's checklist", "Ultron ki checklist"), "rows": checks})
        good = [c[2] for c in checks if c[1] == "good"]
        weak = [c[2] for c in checks if c[1] == "weak"]
        score = sum({"good": 1, "ok": 0, "weak": -1}[c[1]] for c in checks)
        verdict = ("strong" if score >= 3 else "decent" if score >= 1 else "mixed" if score >= -1 else "weak")
        v_hi = {"strong": "strong", "decent": "theek-thaak, positive side pe", "mixed": "mixed", "weak": "kamzor"}[verdict]
        txt = L(hi, f"Fundamentals look {verdict}. " + (f"Positives: {', '.join(good[:3])}. " if good else "")
                + (f"Watch: {', '.join(weak[:3])}." if weak else ""),
                f"Fundamentals {v_hi} lagte hain. " + (f"Achhi baatein: {', '.join(good[:3])}. " if good else "")
                + (f"Dhyaan dene wali: {', '.join(weak[:3])}." if weak else ""))
        g3 = []
        if R.get("sales_3y") is not None:
            g3.append(L(hi, f"3-yr sales CAGR {R['sales_3y']:.0f}%", f"3 saal ka sales CAGR {R['sales_3y']:.0f}%"))
        if R.get("profit_3y") is not None:
            g3.append(L(hi, f"profit CAGR {R['profit_3y']:.0f}%", f"profit CAGR {R['profit_3y']:.0f}%"))
        if g3:
            txt += "\n" + " · ".join(g3) + "."
        # spoken: like an analyst talking
        parts = []
        if R.get("sales_yoy") is not None and R.get("profit_yoy") is not None:
            parts.append(L(hi, f"In the {R['last_q']} quarter, {sales_row.lower()} grew {R['sales_yoy']:.0f} percent and profit {R['profit_yoy']:.0f} percent over last year.",
                           f"{R['last_q']} quarter me {sales_row.lower()} pichle saal se {R['sales_yoy']:.0f} percent aur profit {R['profit_yoy']:.0f} percent badha."))
        if R.get("roe") is not None:
            base = R["roe"] if bank else (R.get("roce") or R["roe"])
            qual = ("strong" if base >= (15 if bank else 18) else "average" if base >= 11 else "weak")
            parts.append(L(hi, f"Return ratios are {qual}, ROE around {R['roe']:.0f} percent.",
                           f"Return ratios {dict(strong='achhe', average='average', weak='kamzor')[qual]} hain, ROE lagbhag {R['roe']:.0f} percent."))
        if R.get("pe"):
            peg = R.get("peg")
            vtxt = (L(hi, "cheap for its growth", "growth ke hisaab se sasta") if peg and peg < 1.2 else
                    L(hi, "fairly priced", "theek daam par") if peg and peg < 2.2 else
                    L(hi, "expensive for its growth", "growth ke hisaab se thoda mehenga"))
            parts.append(L(hi, f"At a P/E of {R['pe']:.0f}, it looks {vtxt}.", f"P/E {R['pe']:.0f} par ye {vtxt} lagta hai."))
        if R.get("fii_chg") is not None and abs(R["fii_chg"]) >= 1:
            parts.append(L(hi, f"FIIs have {'added' if R['fii_chg'] > 0 else 'cut'} about {abs(R['fii_chg']):.0f} points in a year.",
                           f"FIIs ne ek saal me lagbhag {abs(R['fii_chg']):.0f} point {'badhaya' if R['fii_chg'] > 0 else 'ghataya'} hai."))
        speech = opener(hi) + L(hi, f"{inst.name}'s fundamentals look {verdict}. ", f"{inst.name} ke fundamentals {v_hi} lagte hain. ") + " ".join(parts)
        if full:
            ta = analysis.analyse(inst.yahoo, inst.name)
            if ta:
                tr = {"up": L(hi, "in an uptrend", "uptrend me"), "down": L(hi, "in a downtrend", "downtrend me"),
                      "sideways": L(hi, "range-bound", "range me")}[ta.trend]
                s1 = ta.support[0] if ta.support else None
                r1 = ta.resistance[0] if ta.resistance else None
                txt += "\n" + L(hi, f"Chart: {tr}, support {lvl(s1, '₹')}, resistance {lvl(r1, '₹')}.",
                                 f"Chart: {tr}, support {lvl(s1, '₹')}, resistance {lvl(r1, '₹')}.")
                speech += L(hi, f" On the chart it's {tr}, with support near {sp_px(s1, '₹')} and resistance near {sp_px(r1, '₹')}.",
                            f" Chart pe ye {tr} hai, support {sp_px(s1, '₹')} ke paas aur resistance {sp_px(r1, '₹')} ke paas.")
                cards.insert(0, {"type": "analysis", "name": inst.name, "price": ta.price, "chg": ta.change_pct, "unit": "₹",
                                 "spark": ta.spark, "ohlc": getattr(ta, "ohlc", None), "tlab": getattr(ta, "tlab", None), "trend": ta.trend, "score": ta.score, "rsi": ta.rsi,
                                 "support": ta.support, "resistance": ta.resistance})
            txt += "\n" + L(hi, "Research view, not a recommendation; size positions to your own risk.",
                             "Ye research view hai, recommendation nahi; position apne risk ke hisaab se rakhiye.")
            speech += L(hi, " This is a research view, not a recommendation.", " Ye research view hai, recommendation nahi.")
        return Reply(txt, hi, speech=for_speech(speech, hi), cards=cards, kind="fund",
                     mood="up" if score > 0 else "down" if score < -1 else "neutral",
                     chips=([f"{inst.name.split()[0]} chart analysis", f"{inst.name.split()[0]} news", f"{inst.name.split()[0]} full analysis"] if hi else
                            [f"Analyse {inst.name.split()[0]}", f"{inst.name.split()[0]} news", f"{inst.name.split()[0]} full report"]))

    # ------------------------------------------------------------- research desk
    def research(self, inst, hi):
        from . import research as RS
        rep = RS.stock_report(inst, hi) if inst.kind == "stock" else RS.index_report(inst, hi)
        if not rep:
            return self.analyse(inst, hi)
        lines = [L(hi, f"{inst.name}: full research", f"{inst.name}: poori research")]
        for title, ls in rep["sections"]:
            lines.append("")
            lines.append(title.upper())
            lines += ls
        cards = []
        ta = rep.get("ta")
        if ta:
            cards.append({"type": "analysis", "name": inst.name, "price": ta.price, "chg": ta.change_pct, "unit": inst.unit,
                          "spark": ta.spark, "ohlc": getattr(ta, "ohlc", None), "tlab": getattr(ta, "tlab", None), "trend": ta.trend, "score": ta.score, "rsi": ta.rsi,
                          "support": ta.support, "resistance": ta.resistance})
        R = rep.get("R")
        if R and R.get("checks"):
            cards.append({"type": "checks", "title": L(hi, "Fundamental checklist", "Fundamental checklist"),
                          "rows": [(a.capitalize(), v, t) for a, v, t in R["checks"]]})
        self.ctx = ("research", inst, rep)
        first = inst.name.split()[0]
        if self.ai_on():
            ai = self.llm.answer(L(hi, f"You are briefing me as a senior research analyst on {inst.name}. Using ONLY this report, give a "
                                       "6-8 sentence spoken view: business quality, valuation, chart, news, your stance, what to watch. No prices read out digit by digit; round them.",
                                   f"Senior research analyst ki tarah {inst.name} pe brief karo. SIRF is report se 6-8 bolne wale sentences: business "
                                   "quality, valuation, chart, news, aapka stance, kya dekhna hai. Prices round karke bolo."),
                                 {"report": rep["sections"], "stance": rep["label"]}, [], hindi=hi)
            if ai:
                rep["speech"] = ai
        return Reply("\n".join(lines), hi, speech=for_speech(rep["speech"], hi), cards=cards, kind="research",
                     mood=rep["mood"], chips=[f"{first} news", L(hi, f"Analyse {first} chart", f"{first} chart analysis"),
                                              L(hi, "Market update", "Market update")])

    # ------------------------------------------------------------- follow-up: "aur batao"
    def more(self, hi):
        kind, inst, obj = self.ctx
        if kind == "analysis":
            r = obj
            u = inst.unit
            lines = []
            if r.rsi is not None:
                zone = (L(hi, "overbought territory", "overbought zone") if r.rsi >= 70 else
                        L(hi, "oversold territory", "oversold zone") if r.rsi <= 30 else
                        L(hi, "healthy momentum", "healthy momentum") if r.rsi >= 55 else
                        L(hi, "weak momentum", "kamzor momentum") if r.rsi <= 45 else L(hi, "neutral momentum", "neutral momentum"))
                lines.append(L(hi, f"RSI {r.rsi:.0f}: {zone}.", f"RSI {r.rsi:.0f} hai, yaani {zone}."))
            e = [("20", r.ema20), ("50", r.ema50), ("200", r.ema200)]
            above = [n for n, v in e if v and r.price > v]
            below = [n for n, v in e if v and r.price <= v]
            if above or below:
                lines.append(L(hi, f"Price is above the {', '.join(above) or 'none'} EMA" + (f" and below the {', '.join(below)}." if below else "."),
                               f"Price {', '.join(above) or 'kisi'} EMA ke upar" + (f" aur {', '.join(below)} EMA ke neeche hai." if below else " hai.")))
            if r.ret_1m is not None and r.ret_1y is not None:
                lines.append(L(hi, f"Returns: 1 week {pct(r.ret_1w)}, 1 month {pct(r.ret_1m)}, 3 months {pct(r.ret_3m)}, 1 year {pct(r.ret_1y)}.",
                               f"Returns: 1 hafta {pct(r.ret_1w)}, 1 mahina {pct(r.ret_1m)}, 3 mahine {pct(r.ret_3m)}, 1 saal {pct(r.ret_1y)}."))
            if r.high52 and r.low52:
                pos = (r.price - r.low52) / (r.high52 - r.low52) * 100 if r.high52 > r.low52 else 50
                lines.append(L(hi, f"52-week range {lvl(r.low52, u)}–{lvl(r.high52, u)}; it sits at {pos:.0f}% of that range.",
                               f"52-week range {lvl(r.low52, u)}–{lvl(r.high52, u)}; abhi us range ke {pos:.0f}% par hai."))
            if r.pivot:
                p = r.pivot
                lines.append(L(hi, f"Today's pivots: P {lvl(p['P'], u)}, R1 {lvl(p['R1'], u)}, S1 {lvl(p['S1'], u)}.",
                               f"Aaj ke pivots: P {lvl(p['P'], u)}, R1 {lvl(p['R1'], u)}, S1 {lvl(p['S1'], u)}."))
            if r.vol_ratio:
                lines.append(L(hi, f"Volume is {r.vol_ratio:.1f}× its 20-day average.", f"Volume 20 din ke average ka {r.vol_ratio:.1f} guna hai."))
            stop = (r.support[0] - (r.atr or 0) * 0.5) if r.support else None
            if stop and r.trend != "down":
                lines.append(L(hi, f"A long idea would usually keep its stop below {lvl(stop, u)} (support minus half a day's move).",
                               f"Long idea me stop aam taur par {lvl(stop, u)} ke neeche rakha jaata hai (support se aadha din ka move neeche)."))
            txt = "\n".join(lines)
            mom = lines[0] if lines else ""
            speech = L(hi, f"A bit more on {inst.name}. {mom} ", f"{inst.name} ke baare me thoda aur. {mom} ")
            if r.ret_1y is not None:
                speech += L(hi, f"Over a year it's {sp_move(r.ret_1y, hi).replace(' today', '')}, and over a month {sp_move(r.ret_1m, hi).replace(' today', '')}.",
                            f"Saal bhar me ye {sp_move(r.ret_1y, hi).replace('aaj ', '')}, aur mahine me {sp_move(r.ret_1m, hi).replace('aaj ', '')} hai.")
            return Reply(txt, hi, speech=for_speech(speech, hi), kind="more")
        if kind == "fund":
            f, R = obj
            lines = [f"{'+' if v == 'good' else '–' if v == 'weak' else '•'} {a.capitalize()}: {t}" for a, v, t in R["checks"]]
            g = f.growth
            for k in ("Compounded Sales Growth", "Compounded Profit Growth", "Stock Price CAGR", "Return on Equity"):
                if g.get(k):
                    lines.append(k + ": " + ", ".join(f"{kk} {vv:.0f}%" for kk, vv in g[k].items() if vv is not None))
            if f.pros:
                lines.append(L(hi, "Screener pros: ", "Screener pros: ") + "; ".join(f.pros[:2]))
            if f.cons:
                lines.append(L(hi, "Screener cons: ", "Screener cons: ") + "; ".join(f.cons[:2]))
            weak = [t for a, v, t in R["checks"] if v == "weak"]
            good = [t for a, v, t in R["checks"] if v == "good"]
            speech = L(hi, f"The strong points are {', '.join(good[:2]) or 'few'}, and the weak ones are {', '.join(weak[:2]) or 'none major'}. "
                           "Long-term, watch whether growth keeps up and return ratios improve.",
                       f"Strong points hain {', '.join(good[:2]) or 'kam'}, aur kamzor points {', '.join(weak[:2]) or 'koi bada nahi'}. "
                       "Long term ke liye dekhiye ki growth bani rahe aur return ratios sudhrein.")
            return Reply("\n".join(lines), hi, speech=for_speech(speech, hi), kind="more")
        if kind == "chart":
            plain = obj.get("plain") or []
            txt = "\n".join(plain[:7]) or L(hi, "Nothing more to add on this chart.", "Is chart pe aur kuch khaas nahi.")
            sp = plain[1].split("·")[0] if len(plain) > 1 else txt
            return Reply(txt, hi, speech=for_speech(L(hi, "Here's the detail. ", "Ye rahi detail. ") + sp, hi), kind="more")
        return self.not_sure("", hi)

    # ------------------------------------------------------------- glossary
    def explain(self, key, hi):
        en, hn = glossary.GLOSSARY[key]
        txt = L(hi, en, hn)
        first = re.split(r"(?<=[.!?])\s+", txt)[0]
        rest = len(re.split(r"(?<=[.!?])\s+", txt)) > 1
        intro = _rnd.choice([L(hi, "Simply put, ", "Simple bhasha me, "), L(hi, "In short, ", "Seedhi baat, "),
                             L(hi, "Think of it this way: ", "Aise samajhiye: ")])
        keep = len(first) > 1 and (not first[1].islower() or first.split()[0].isupper())
        speech = intro + (first if keep else first[0].lower() + first[1:])
        if rest:
            speech += L(hi, " I've put the finer point on screen.", " Baaki detail maine screen pe likh di hai.")
        return Reply(txt, hi, speech=for_speech(speech, hi), kind="explain")

    # ------------------------------------------------------------- watchlist / alerts / sizing
    def watchlist(self, t, found, hi):
        wl = self.state["watchlist"]
        if found and word_in(t, ["add", "daalo", "dalo", "jodo", "daal do", "dal do", "rakh", "save", "include"]):
            for i in found:
                if i.yahoo not in [w["y"] for w in wl]:
                    wl.append({"y": i.yahoo, "n": i.name, "u": i.unit})
            self.save()
            return Reply(L(hi, "Added " + ", ".join(i.name for i in found) + " to your watchlist.",
                           ", ".join(i.name for i in found) + " watchlist me daal diya."), hi, kind="watch")
        if found and word_in(t, ["remove", "hatao", "hata do", "delete", "nikalo", "nikaal"]):
            ys = {i.yahoo for i in found}
            self.state["watchlist"] = [w for w in wl if w["y"] not in ys]
            self.save()
            return Reply(L(hi, "Removed " + ", ".join(i.name for i in found) + ".",
                           ", ".join(i.name for i in found) + " hata diya."), hi, kind="watch")
        if not wl:
            return Reply(L(hi, "Your watchlist is empty. Say \"add Reliance to watchlist\".",
                           "Watchlist khaali hai. Boliye \"Reliance watchlist me daalo\"."), hi, kind="watch")
        insts = [Inst(w["y"], w["n"], "stock" if w["y"].endswith(".NS") else "index") for w in wl]
        r = self.quotes(insts, hi, title=L(hi, "Watchlist", "Watchlist"))
        r.kind = "watch"
        return r

    def alert(self, text, t, found, hi):
        al = self.state["alerts"]
        if word_in(t, ["list", "dikhao", "show", "kaunse", "sab", "all"]) and not found:
            if not al:
                return Reply(L(hi, "No alerts set.", "Koi alert set nahi hai."), hi, kind="alert")
            from . import extras as X
            rows = [(a["n"], X.smart_label(a) if a.get("type") else
                     ("≥ " if a["dir"] == "above" else "≤ ") + px(a["lvl"], a.get("u", "")), None) for a in al]
            return Reply(L(hi, f"{len(al)} alerts active.", f"{len(al)} alerts active hain."), hi,
                         cards=[{"type": "table", "title": "Alerts", "rows": rows}], kind="alert")
        if word_in(t, ["clear", "hatao", "delete", "remove", "band karo"]):
            n = len(al)
            self.state["alerts"] = [a for a in al if found and a["y"] not in {i.yahoo for i in found}] if found else []
            self.save()
            return Reply(L(hi, "Alerts cleared.", "Alerts hata diye."), hi, kind="alert")
        if not found and self.last:
            found = self.last
        from . import extras as X
        spec = X.parse_smart(text)
        if found and spec:
            inst = found[0]
            a = {"y": inst.yahoo, "n": inst.name, "u": inst.unit, "type": spec["type"], "at": time.time(), **spec}
            al.append(a)
            self.save()
            lab = X.smart_label(a)
            return Reply(L(hi, f"Smart alert set: {inst.name} {lab}. I'll check it while Ultron is running.",
                           f"Smart alert laga diya: {inst.name} {lab}. Ultron chalte waqt check karta rahunga."), hi, kind="alert")
        nums = [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", text)]
        if not found or not nums:
            return Reply(L(hi, "Tell me the stock and the price, like \"alert Reliance above 1400\".",
                           "Stock aur price boliye, jaise \"Reliance 1400 ke upar jaye to alert\"."), hi, kind="alert")
        inst = found[0]
        lvl = nums[-1]
        q = data.quote(inst.yahoo)
        if word_in(t, ["above", "upar", "cross", "paar", "over", "ऊपर"]):
            d = "above"
        elif word_in(t, ["below", "neeche", "niche", "under", "toote", "tute", "नीचे"]):
            d = "below"
        else:
            d = "above" if (q and lvl > q.price) else "below"
        al.append({"y": inst.yahoo, "n": inst.name, "u": inst.unit, "lvl": lvl, "dir": d, "at": time.time()})
        self.save()
        now_s = (L(hi, f" Now {px(q.price, inst.unit)}.", f" Abhi {px(q.price, inst.unit)} hai.") if q else "")
        return Reply(L(hi, f"Done. I'll tell you when {inst.name} goes {d} {px(lvl, inst.unit)}.{now_s} "
                           "(While Ultron is running.)",
                       f"Ho gaya. {inst.name} {px(lvl, inst.unit)} ke {'upar' if d == 'above' else 'neeche'} jayega "
                       f"to bata dunga.{now_s} (Jab tak Ultron chal raha hai.)"), hi, kind="alert")

    def check_alerts(self) -> list[Reply]:
        """Called by the app every ~30 s while the market is open. Returns the alerts that fired (once each)."""
        from . import extras as X
        al = self.state["alerts"]
        if not al:
            return []
        plain = [a for a in al if not a.get("type")]
        qs = data.quotes(list({a["y"] for a in plain})) if plain else {}
        fired, keep = [], []
        hi = self.force_lang != "en"
        hist = self.state.setdefault("alert_history", [])
        for a in al:
            if a.get("type"):
                try:
                    msg = X.check_smart(a)
                except Exception as e:  # noqa: BLE001
                    print("smart alert:", repr(e), flush=True)
                    msg = None
                if msg:
                    fired.append(Reply(L(hi, f"Smart alert: {a['n']} {X.smart_label(a)}, {msg}.",
                                         f"Smart alert: {a['n']} {X.smart_label(a)}, {msg}."), hi, kind="alert_hit",
                                       mood="down" if a["type"] in ("daylow",) or a.get("dir") in ("below", "down") else "up"))
                    hist.append({"n": a["n"], "msg": f"{X.smart_label(a)} · {msg}", "at": time.time()})
                else:
                    keep.append(a)
                continue
            q = qs.get(a["y"])
            if q and ((a["dir"] == "above" and q.price >= a["lvl"]) or (a["dir"] == "below" and q.price <= a["lvl"])):
                fired.append(Reply(L(hi, f"Alert: {a['n']} is {a['dir']} {px(a['lvl'], a.get('u', ''))}, now "
                                         f"{px(q.price, a.get('u', ''))} ({pct(q.change_pct)}).",
                                     f"Alert: {a['n']} {px(a['lvl'], a.get('u', ''))} ke "
                                     f"{'upar' if a['dir'] == 'above' else 'neeche'} aa gaya, abhi "
                                     f"{px(q.price, a.get('u', ''))} ({pct(q.change_pct)})."), hi, kind="alert_hit",
                                   mood="up" if a["dir"] == "above" else "down"))
                hist.append({"n": a["n"], "msg": f"{'≥' if a['dir'] == 'above' else '≤'} {px(a['lvl'], a.get('u', ''))} · "
                                                 f"hit {px(q.price, a.get('u', ''))}", "at": time.time()})
            else:
                keep.append(a)
        if fired:
            self.state["alerts"] = keep
            self.state["alert_history"] = hist[-40:]
            self.save()
        return fired

    def size(self, text, found, hi):
        """Position size from capital, risk %, entry and stop spoken as numbers."""
        t = text.lower().replace(",", "")
        cap = None
        m = re.search(r"(\d+(?:\.\d+)?)\s*(lakh|lac|l\b|k\b|thousand|hazaar|hazar|crore|cr)", t)
        if m:
            mult = {"lakh": 1e5, "lac": 1e5, "l": 1e5, "k": 1e3, "thousand": 1e3, "hazaar": 1e3, "hazar": 1e3,
                    "crore": 1e7, "cr": 1e7}[m.group(2)]
            cap = float(m.group(1)) * mult
            t = t[:m.start()] + t[m.end():]
        rp = re.search(r"(\d+(?:\.\d+)?)\s*(%|percent|pratishat)", t)
        risk_pct = float(rp.group(1)) if rp else 1.0
        if rp:
            t = t[:rp.start()] + t[rp.end():]
        nums = [float(x) for x in re.findall(r"\d+(?:\.\d+)?", t)]
        entry = stop = None
        if len(nums) >= 2:
            entry, stop = nums[-2], nums[-1]
        elif len(nums) == 1 and found:
            q = data.quote(found[0].yahoo)
            entry, stop = (q.price if q else None), nums[0]
        if cap and entry and stop and entry != stop:
            risk = cap * risk_pct / 100
            per = abs(entry - stop)
            qty = int(risk // per)
            qty_cap = int(cap // entry)
            qty = min(qty, qty_cap)
            txt = L(hi, f"Risk {risk_pct:g}% of ₹{indian(cap, 0)} = ₹{indian(risk, 0)}. Entry {px(entry, '₹')}, stop "
                        f"{px(stop, '₹')} → ₹{per:.2f} a share. Size: {qty} shares (≈ ₹{indian(qty * entry, 0)}).",
                    f"₹{indian(cap, 0)} ka {risk_pct:g}% risk = ₹{indian(risk, 0)}. Entry {px(entry, '₹')}, stop "
                    f"{px(stop, '₹')} → ₹{per:.2f} per share. Size: {qty} shares (≈ ₹{indian(qty * entry, 0)}).")
            return Reply(txt, hi, kind="size")
        return Reply(L(hi, "Give me capital, risk %, entry and stop, like \"position size 1 lakh 1% entry 1330 stop 1300\".",
                       "Capital, risk %, entry aur stop boliye, jaise \"position size 1 lakh 1% entry 1330 stop 1300\"."),
                     hi, kind="size")

    # ------------------------------------------------------------- AI fallback
    def ai_on(self) -> bool:
        return bool(self.llm and self.llm.ready())

    _US = {"nvidia": "NVDA", "apple": "AAPL", "microsoft": "MSFT", "google": "GOOGL", "alphabet": "GOOGL", "amazon": "AMZN", "tesla": "TSLA", "meta": "META",
           "facebook": "META", "netflix": "NFLX", "amd": "AMD", "intel": "INTC", "broadcom": "AVGO", "tsmc": "TSM", "oracle": "ORCL", "palantir": "PLTR",
           "micron": "MU", "berkshire": "BRK-B", "jpmorgan": "JPM", "coinbase": "COIN", "disney": "DIS", "boeing": "BA", "walmart": "WMT", "uber": "UBER",
           "accenture": "ACN", "cognizant": "CTSH"}
    _MARKETY = re.compile(r"market|nifty|sensex|share|stock|\bfii|\bdii|option|trade|trading|invest|kharid|bech|\bbuy|\bsell|sector|\bvix|crude|gold|rupee|dollar|"
                          r"\brate|\bfed\b|\brbi\b|inflation|gir |gira|chadh|bull|bear|crash|rally|portfolio|risk|profit|loss", re.I)

    def _no_answer(self, chk, hi):
        """No answer came: say which of the reasons it was."""
        why = getattr(self.llm, "error", "")
        if chk.dropped:
            txt = L(hi, "I found something on this, but I couldn't confirm the figures, so I won't quote them. Ask me once more in a slightly different way.",
                    "Is par kuch mila, par figures confirm nahi ho paaye, isliye koi galat number nahi. Ek baar thoda alag tareeke se poochiye.")
        elif why == "limit":
            at = getattr(self.llm, "resets", "")
            txt = L(hi, f"My AI limit on your Claude plan is used up for now, so I can't answer open questions until {at or 'it resets'}. Prices, charts, news and fundamentals still work.",
                    f"Aapke Claude plan ki AI limit abhi khatam ho gayi hai, {at + ' tak' if at else 'reset hone tak'} khule sawaalon ka jawab nahi aayega. Price, chart, news aur fundamentals chalte rahenge.")
        elif why == "login":
            txt = L(hi, "Claude is signed out on this Mac. Open Terminal, type claude and sign in, then ask me again.",
                    "Is Mac par Claude sign out ho gaya hai. Terminal mein claude likhkar sign in kijiye, phir poochiye.")
        else:
            txt = L(hi, "I couldn't reach the internet for this one. Please ask me again in a moment.",
                    "Iske liye internet se jawab nahi aa paya. Thodi der mein ek baar phir poochiye.")
        return Reply(txt, hi, kind="unsure", chips=self.default_chips(hi))

    def ask_llm(self, text, hi, extra: Optional[dict] = None, fallback=None):
        ctx = dict(extra or {})
        named = symbols.find(text)
        tq = " " + symbols.norm(text) + " "
        idea = word_in(tq, W_EXPLAIN) and not word_in(tq, W_PRONOUN)      # "PCR kya hota hai" is not about the last stock
        if not named and not word_in(tq, W_PRONOUN) and self._unplaced(tq, []):
            self.last = []                                   # a new subject (Nvidia, Delhi): "uska CEO" now means that, not the last stock
        inst = named[0] if named else self.last[0] if self.last and self._fresh() and not idea else None
        g = {}
        # "India ka PM kaun hai" needs no prices: it goes straight to the AI
        if named or self._MARKETY.search(text) or word_in(tq, W_PRONOUN) or (len(tq.split()) <= 4 and self._fresh()):
            try:
                g = evidence.gather(inst)
                ctx.update(evidence.facts(g))
            except Exception as e:  # noqa: BLE001
                print("evidence:", repr(e), flush=True)
        abroad = [(n, y) for n, y in self._US.items() if re.search(rf"\b{n}\b", text, re.I)][:3]
        if abroad:                                           # a web page's price is often weeks old; the feed's is not
            try:
                qs = data.quotes([y for _, y in abroad])
                ctx["us_shares_last_price"] = {n: {"price_usd": round(qs[y].price, 2), "chg_pct": round(qs[y].change_pct, 2),
                                                   "note": "latest US session, Yahoo Finance"} for n, y in abroad if qs.get(y)}
            except Exception as e:  # noqa: BLE001
                print("us shares:", repr(e), flush=True)
        ctx["market_state"] = session.state()
        ctx["ist_time"] = session.now().strftime("%A %Y-%m-%d %H:%M")
        if self.last:
            ctx["last_discussed"] = [i.name for i in self.last]
        if self.state.get("no_name"):
            ctx["address"] = "Do not address the user by name or as boss."
        hist = self._recent()
        chk = evidence.Checker(ctx, text, hist, strict=False)
        chips = self._follow_chips(self.last[0], hi) if self.last else self.default_chips(hi)
        st = Stream(lambda put: self._stream(text, ctx, hist, hi, chk, put))
        first = []
        for s in st:
            first.append(s)
            if self.teach and len(" ".join(first)) >= 40:       # start talking; the rest is still being written
                return Reply(" ".join(first), hi, kind="ai", chips=chips, more=st, extra={"evid": g})
        if not first:
            return fallback() if fallback else self._no_answer(chk, hi)
        return Reply(" ".join(first), hi, kind="ai", chips=chips, extra={"evid": g})

    # ------------------------------------------------------------- business explainer
    def business(self, inst, text, hi):
        """What the company does, how it earns, segments, moat, risks. AI engine when on, else screener's profile."""
        from . import fundamentals as F
        f = F.get(inst.nse or inst.yahoo.replace(".NS", ""))
        q = data.quote(inst.yahoo, inst.name)
        ctx = {"company": inst.name, "nse_symbol": inst.nse}
        if q:
            ctx["price"] = {"ltp": q.price, "chg_pct": q.change_pct}
        if f:
            R = F.research(f)
            ctx.update(about=f.about[:1500], key_points=f.key_points[:1800], pros=f.pros[:4], cons=f.cons[:4],
                       ratios={k: v for k, v in f.ratios.items() if v is not None},
                       growth=f.growth, checks=[c[2] for c in R["checks"]])
        if self.ai_on():
            r = self.ask_llm(text + L(hi, " (Explain the business: segments, how it makes money, moat, key risks, what to watch.)",
                                      " (Business samjhao: segments, kamai kaise hoti hai, moat, risks, kya dekhna hai.)"),
                             hi, ctx, fallback=lambda: None)
            if r:
                return r
        if not f or not (f.about or f.key_points):
            return self.fundamentals(inst, hi)
        lines = [L(hi, f"{inst.name}: business", f"{inst.name}: business")]
        if f.key_points:
            lines.append(f.key_points[:900])
        if f.about:
            lines += ["", f.about[:500]]
        if f.pros:
            lines += ["", L(hi, "Strengths", "Taakat")] + ["+ " + p for p in f.pros[:3]]
        if f.cons:
            lines += ["", L(hi, "Weaknesses", "Kamzori")] + ["− " + c for c in f.cons[:3]]
        first = (f.key_points or f.about).split(". ")[0]
        sp = L(hi, f"Here's what {inst.name} does. ", f"{inst.name} kya karti hai, suniye. ") + first + ". " + \
            L(hi, "For segment-wise detail and the business story, turn on the AI engine in Connections.",
              "Segment-wise detail aur poori business story ke liye Connections mein AI engine on kar dijiye.")
        return Reply("\n".join(lines), hi, speech=for_speech(sp, hi), kind="business",
                     chips=[f"{inst.name.split()[0]} fundamentals", f"{inst.name.split()[0]} full research"])
