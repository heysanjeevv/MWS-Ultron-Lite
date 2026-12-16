"""Numbers written out as words before they reach the voice (owner, 16 Dec).

One Hindi voice speaks both languages, and it reads digits in Hindi even inside an English sentence. Words leave it no
choice: "25768" is sent as "twenty-five thousand seven hundred sixty-eight" in an English answer and as
"पच्चीस हज़ार सात सौ अड़सठ" in a Hindi one. Subtitles still show the figure (collapse)."""
from __future__ import annotations

import re

_E1 = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen "
       "eighteen nineteen").split()
_E10 = ["", "", "twenty", "thirty", "forty", "fifty", "sixty", "seventy", "eighty", "ninety"]
_H = ("ज़ीरो एक दो तीन चार पाँच छह सात आठ नौ दस ग्यारह बारह तेरह चौदह पंद्रह सोलह सत्रह अठारह उन्नीस "
      "बीस इक्कीस बाईस तेईस चौबीस पच्चीस छब्बीस सत्ताईस अट्ठाईस उनतीस तीस इकतीस बत्तीस तैंतीस चौंतीस पैंतीस छत्तीस सैंतीस अड़तीस उनतालीस "
      "चालीस इकतालीस बयालीस तैंतालीस चवालीस पैंतालीस छियालीस सैंतालीस अड़तालीस उनचास पचास इक्यावन बावन तिरपन चौवन पचपन छप्पन सत्तावन "
      "अट्ठावन उनसठ साठ इकसठ बासठ तिरसठ चौंसठ पैंसठ छियासठ सड़सठ अड़सठ उनहत्तर सत्तर इकहत्तर बहत्तर तिहत्तर चौहत्तर पचहत्तर छिहत्तर "
      "सतहत्तर अठहत्तर उनासी अस्सी इक्यासी बयासी तिरासी चौरासी पचासी छियासी सत्तासी अट्ठासी नवासी नब्बे इक्यानवे बानवे तिरानवे चौरानवे "
      "पचानवे छियानवे सत्तानवे अट्ठानवे निन्यानवे").split()
assert len(_H) == 100


def _two(n, hi):
    if hi:
        return _H[n]
    return _E1[n] if n < 20 else _E10[n // 10] + ("-" + _E1[n % 10] if n % 10 else "")


def whole(n: int, hi: bool) -> str:
    """Indian counting: crore, lakh, thousand, hundred."""
    if n == 0:
        return _H[0] if hi else "zero"
    out = []
    for size, en, hn in ((10 ** 7, "crore", "करोड़"), (10 ** 5, "lakh", "लाख"), (1000, "thousand", "हज़ार"), (100, "hundred", "सौ")):
        if n >= size:
            out.append((whole(n // size, hi) if size == 10 ** 7 else _two(n // size, hi)) + " " + (hn if hi else en))
            n %= size
    if n:
        out.append(_two(n, hi))
    return " ".join(out)


_MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?|(?:in|since|by|year|fy|until|till)"
_TOKEN = re.compile(r"(?<![\w.,])(?P<h>\d{1,2}):(?P<m>\d\d)(?![\d:])"                              # 9:15
                    r"|(?<![\d.,])(?P<o>\d{1,2})(?:st|nd|rd|th)\b"                                   # 21st
                    r"|(?<![\d.])(?P<n>\d{1,3}(?:,\d{2,3})+|\d+)(?:\.(?P<d>\d+))?")
_ORD = {1: "first", 2: "second", 3: "third", 5: "fifth", 8: "eighth", 9: "ninth", 12: "twelfth"}


def _ordinal(n):
    if n in _ORD:
        return _ORD[n]
    if n < 20:
        return _E1[n] + "th"
    return _E10[n // 10][:-1] + "ieth" if n % 10 == 0 else _E10[n // 10] + "-" + (_ORD.get(n % 10) or _E1[n % 10] + "th")


def _say(m, text, hi):
    if m["h"]:
        mi = int(m["m"])
        return _two(int(m["h"]), hi) + ("" if not mi else " " + (("ज़ीरो " if hi else "oh ") if mi < 10 else "") + _two(mi, hi))
    if m["o"]:
        return _H[int(m["o"])] if hi else _ordinal(int(m["o"]))
    raw, dec = m["n"], m["d"]
    n = int(raw.replace(",", ""))
    if not hi and not dec and "," not in raw and 1990 <= n <= 2099 and re.search(r"\b(?:" + _MONTH + r")[\s\-]*$", text[:m.start()], re.I):
        return ("two thousand" + (" " + _two(n % 100, hi) if n % 100 else "")) if 2000 <= n < 2010 else _two(n // 100, hi) + " " + (
            _two(n % 100, hi) if n % 100 > 9 else "oh " + _two(n % 100, hi) if n % 100 else "hundred")     # Sep 2026 = twenty twenty-six
    s = " ".join(_two(int(c), hi) for c in raw) if len(raw) > 11 and "," not in raw else whole(n, hi)
    if dec and int(dec):
        s += (" पॉइंट " if hi else " point ") + " ".join(_two(int(c), hi) for c in dec.rstrip("0"))
    return s


def spoken(text: str, hi: bool):
    """(text for the voice, [(words of one number, the figure to show)])."""
    nums, out, at = [], [], 0
    for m in _TOKEN.finditer(text):
        w = _say(m, text, hi)
        before, after = text[:m.start()][-1:], text[m.end():m.end() + 1]
        fig = m.group(0)
        if m["n"] and "," not in fig and len(m["n"]) > 4:
            from .lang import indian
            fig = indian(int(m["n"]), 0) + ("." + m["d"] if m["d"] else "")
        nums.append((w, fig))
        out += [text[at:m.start()], " " if before.isalpha() else "", w, " " if after.isalpha() else ""]
        at = m.end()
    return "".join(out) + text[at:], nums


def _tok(s):
    return [x for x in re.split(r"[\s\-,.;:!?।]+", s.lower()) if x]


def collapse(words, nums):
    """Word timings from the voice -> the same with every spoken-out number joined back into its figure."""
    if not nums or not words:
        return words
    flat = [(t, i) for i, (_, _, w) in enumerate(words) for t in _tok(w)]
    out, done, pos = [], 0, 0
    for w, fig in nums:
        want = _tok(w)
        hit = next((k for k in range(pos, len(flat) - len(want) + 1) if [t for t, _ in flat[k:k + len(want)]] == want), None)
        if hit is None:
            continue
        a, b = flat[hit][1], flat[hit + len(want) - 1][1]
        if a < done:
            continue
        out += words[done:a]
        out.append((words[a][0], words[b][1], fig))
        done, pos = b + 1, hit + len(want)
    return out + list(words[done:])
