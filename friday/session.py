"""NSE trading hours in IST and the 2026-2027 holiday list (from NSE's published calendar)."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
HOLIDAYS = {
    "2026-01-15": "Municipal election (Maharashtra)", "2026-01-26": "Republic Day", "2026-02-15": "Mahashivratri",
    "2026-03-03": "Holi", "2026-03-21": "Id-Ul-Fitr", "2026-03-26": "Ram Navami", "2026-03-31": "Mahavir Jayanti",
    "2026-04-03": "Good Friday", "2026-04-14": "Ambedkar Jayanti", "2026-05-01": "Maharashtra Day",
    "2026-05-28": "Bakri Id", "2026-06-26": "Muharram", "2026-08-15": "Independence Day",
    "2026-09-14": "Ganesh Chaturthi", "2026-10-02": "Gandhi Jayanti", "2026-10-20": "Dussehra",
    "2026-11-08": "Diwali Laxmi Pujan", "2026-11-10": "Diwali Balipratipada", "2026-11-24": "Guru Nanak Jayanti",
    "2026-12-25": "Christmas",
    "2027-01-26": "Republic Day", "2027-03-05": "Mahashivratri", "2027-03-22": "Holi", "2027-03-26": "Good Friday",
    "2027-04-14": "Ambedkar Jayanti", "2027-04-15": "Ram Navami", "2027-04-20": "Mahavir Jayanti",
    "2027-05-01": "Maharashtra Day", "2027-05-17": "Bakri Id", "2027-06-16": "Muharram",
    "2027-08-15": "Independence Day", "2027-09-03": "Ganesh Chaturthi", "2027-10-02": "Gandhi Jayanti",
    "2027-10-09": "Dussehra", "2027-10-28": "Diwali Laxmi Pujan", "2027-10-29": "Diwali Balipratipada",
    "2027-11-13": "Guru Nanak Jayanti", "2027-12-25": "Christmas",
}
PRE_OPEN, OPEN, CLOSE = dtime(9, 0), dtime(9, 15), dtime(15, 30)


def now() -> datetime:
    return datetime.now(IST)


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d.isoformat() not in HOLIDAYS


def state(t: datetime | None = None) -> str:
    """open | preopen | closed_before | closed_after | holiday | weekend"""
    t = t or now()
    d = t.date()
    if d.weekday() >= 5:
        return "weekend"
    if d.isoformat() in HOLIDAYS:
        return "holiday"
    if t.time() < PRE_OPEN:
        return "closed_before"
    if t.time() < OPEN:
        return "preopen"
    if t.time() < CLOSE:
        return "open"
    return "closed_after"


def next_open(t: datetime | None = None) -> datetime:
    t = t or now()
    d = t.date()
    if is_trading_day(d) and t.time() < OPEN:
        return datetime.combine(d, OPEN, IST)
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return datetime.combine(d, OPEN, IST)


def mins_to_close(t: datetime | None = None) -> int:
    t = t or now()
    return int((datetime.combine(t.date(), CLOSE, IST) - t).total_seconds() // 60)
