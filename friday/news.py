"""Headlines from Google News RSS (public feed, India edition). Only the search words are sent."""
from __future__ import annotations

import html
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from typing import Optional

URL = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"
UA = "Mozilla/5.0 (ULTRON personal market assistant)"
_cache: dict = {}


@dataclass
class Item:
    title: str
    source: str
    link: str
    age_min: Optional[int]

    @property
    def age(self) -> str:
        if self.age_min is None:
            return ""
        if self.age_min < 60:
            return f"{self.age_min}m"
        if self.age_min < 48 * 60:
            return f"{self.age_min // 60}h"
        return f"{self.age_min // 1440}d"


def headlines(query: str, n: int = 4, max_age_h: float = 72) -> list[Item]:
    key = (query, n)
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < 300:
        return hit[1]
    url = URL.format(q=urllib.parse.quote(query + " when:3d"))
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=8) as r:
            root = ET.fromstring(r.read())
    except Exception:
        return []
    out, seen = [], set()
    now = time.time()
    for it in root.iter("item"):
        title = html.unescape(it.findtext("title") or "").strip()
        src = (it.findtext("source") or "").strip()
        if src and title.endswith(" - " + src):
            title = title[: -len(src) - 3].strip()
        age = None
        try:
            age = int((now - parsedate_to_datetime(it.findtext("pubDate")).timestamp()) // 60)
        except Exception:
            pass
        if age is not None and age > max_age_h * 60:
            continue
        k = re.sub(r"\W+", "", title.lower())[:50]
        if k in seen or not title:
            continue
        seen.add(k)
        out.append(Item(title, src, it.findtext("link") or "", age))
    out.sort(key=lambda x: x.age_min if x.age_min is not None else 10 ** 9)
    out = out[:n]
    _cache[key] = (time.time(), out)
    return out
