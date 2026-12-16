"""Short-term conversation memory: what was just said, and what a bare "haan", "nahi" or "aur TCS?" refers to.

The last turns are kept in conversation.json in the app's own data folder, on this Mac only, and dropped after 12 hours."""
from __future__ import annotations

import json
import os
import re
import time

KEEP, MAX_AGE, FRESH = 20, 12 * 3600, 15 * 60          # turns kept; seconds kept; seconds a bare follow-up stays meaningful

YES = set("haan han ha haa haanji hanji ji yes yeah yep yup ya sure ok okay bilkul zaroor zarur jaroor jarur "
          "हाँ हां हा जी हाँजी बिल्कुल ज़रूर ओके यस".split())
NO = set("nahi nahin nahii nai na naa no nope nah mat नहीं नही ना नो मत".split())
_DO = set("kar karo kardo karo batao bata batado bataiye bataye dikhao dikha dikhado dikhaiye sunao suna padho "
          "बताओ बता दिखाओ दिखा करो कर".split())
_FILL = set("do de dedo dena dijiye please plz to toh na bhi wo vo woh ye it that go ahead theek thik thek hai he h "
            "course of me tell show ab zara jara chalo mujhe main boss friday ultron दो दे भी वो ठीक है तो अब".split()) | _DO
_NOFILL = set("rehne rahne do de abhi zarurat jarurat need thanks thank you karo kar chahiye ji hai he please not now baad mein "
              "me theek thik to toh koi baat rehnedo boss friday ultron it that अभी रहने दो चाहिए ज़रूरत जरूरत है".split())
_NOPHRASE = re.compile(r"^(not now|leave it|rehne do|rahne do|rehne dijiye|baad me|baad mein|skip|skip it|रहने दो)$")
_ACK = re.compile(r"^((ok|okay|theek|thik|thek|achha|accha|acha|hmm+|hm+|samajh gaya|samajh gayi|got it|alright|i see|right|ठीक|अच्छा)"
                  r"( (hai|he|h|ok|okay|theek|ji|है))?)$")
RECALL = re.compile(r"(humne|hamne|hum ne|abhi tak|pehle|pahle|last|pichl\w*|maine|main ne)\b.*\b(baat|baatein|poocha|pucha|puchha|"
                    r"sawaal|sawal|question|bola|kaha)\b.*|what did (we|i) (talk|discuss|ask|say)|(last|previous) (question|conversation)", re.I)
_RECALL_Q = re.compile(r"\b(kya|kaunsa|konsa|what|batao|yaad|tell|thi|tha|the)\b", re.I)
FORGET = re.compile(r"(sab|saari|sari|purani|ye|hamari)\b.*\b(bhool|bhul) (ja|jao|jaiye|do)\b|"
                    r"(conversation|chat|baatein|baat cheet|memory)\b.*\b(clear|delete|reset|bhool|bhul|mita|hata)|"
                    r"(clear|delete|reset|forget)\b.*\b(conversation|chat|memory|everything|our talk)", re.I)
AND = re.compile(r"^\s*(aur|or|and|what about|how about|और)\s+", re.I)


def words(text: str) -> list:
    return re.sub(r"[?!.,;:\"।()\-]", " ", (text or "").lower()).split()


def is_yes(text: str, offered: bool) -> bool:
    w = words(text)
    if not w or len(w) > 6 or not set(w) <= (YES | _FILL):
        return False
    return bool(set(w) & YES) or (offered and (bool(set(w) & _DO) or bool(_ACK.match(" ".join(w)))))


def is_no(text: str) -> bool:
    w = words(text)
    if not w or len(w) > 6:
        return False
    if _NOPHRASE.match(" ".join(w)):
        return True
    return bool(set(w) & NO) and set(w) <= (NO | _NOFILL)


def is_ack(text: str) -> bool:
    return bool(_ACK.match(" ".join(words(text))))


def asks_recall(text: str) -> bool:
    return bool(RECALL.search(text) and _RECALL_Q.search(text)) and len(words(text)) <= 12


def lead(text: str) -> str:
    """'haan, fundamentals batao' -> 'fundamentals batao'; 'nahi, TCS batao' -> 'TCS batao'. Otherwise unchanged."""
    m = re.match(r"\s*([^\s,.!?]+)\s*([,.!]?)\s+(.+)$", text or "", re.S)
    if not m:
        return text
    first = m.group(1).lower()
    if first in YES or (first in NO and m.group(2)):
        return m.group(3)
    return text


def load(path) -> dict:
    try:
        d = json.loads(path.read_text(encoding="utf-8"))
        now = time.time()
        turns = [(float(a), str(q), str(r)) for a, q, r in d.get("turns", []) if now - float(a) < MAX_AGE]
        return {"turns": turns, "last": [list(map(str, i)) for i in d.get("last", [])] if turns else [],
                "kind": str(d.get("kind", "")) if turns else ""}
    except (OSError, ValueError, TypeError, AttributeError):
        return {"turns": [], "last": [], "kind": ""}


def store(path, turns, last, kind) -> None:
    try:
        tmp = path.with_suffix(".tmp")
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"turns": turns[-KEEP:], "kind": kind,
                       "last": [[i.yahoo, i.name, i.kind, i.nse] for i in last]}, f, ensure_ascii=False)
        tmp.replace(path)
    except (OSError, ValueError) as e:                        # never lose an answer because it could not be saved
        print("conversation save:", repr(e), flush=True)
