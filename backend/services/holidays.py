"""DSNY collection holidays and upcoming pickup dates.

DSNY lists the holidays it recognizes on its Holiday Schedule page (checked 11 Dec 2026). On these
days there is normally no trash, curbside composting or recycling collection. DSNY also says holiday
service is subject to change (for example, Lincoln's Birthday 2026 became a normal collection day
after a storm), so every answer carries that warning and the official link. The dates below are
the calendar dates of those holidays; nothing here guesses make-up days.
"""

from datetime import date, timedelta

SOURCE_URL = "https://www.nyc.gov/site/dsny/collection/residents/holiday-schedule.page"
VERIFIED = "2026-12-11"
NOTE = ("DSNY recognizes these holidays, but holiday service can change (storms, special notices). "
        "Check nyc.gov/sanitation or 311 for make-up instructions.")

DAY_NAMES = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")  # date.weekday() order
STREAMS = ("trash", "recycling", "compost")
MAX_WEEKS = 8


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> date:
    """n-th weekday (0 = Monday) of a month; n = -1 means the last one."""
    if n > 0:
        first = date(year, month, 1)
        return first + timedelta(days=(weekday - first.weekday()) % 7 + 7 * (n - 1))
    nxt = date(year + (month == 12), month % 12 + 1, 1)
    last = nxt - timedelta(days=1)
    return last - timedelta(days=(last.weekday() - weekday) % 7)


def holidays(year: int) -> list[tuple[date, str]]:
    """DSNY's recognized holidays for a year, as (date, name), in date order."""
    first_monday_nov = _nth_weekday(year, 11, 0, 1)
    days = [
        (date(year, 1, 1), "New Year's Day"),
        (_nth_weekday(year, 1, 0, 3), "Martin Luther King, Jr. Day"),
        (date(year, 2, 12), "Lincoln's Birthday"),
        (_nth_weekday(year, 2, 0, 3), "Presidents' Day"),
        (_nth_weekday(year, 5, 0, -1), "Memorial Day"),
        (date(year, 6, 19), "Juneteenth"),
        (date(year, 7, 4), "Independence Day"),
        (_nth_weekday(year, 9, 0, 1), "Labor Day"),
        (_nth_weekday(year, 10, 0, 2), "Columbus Day / Italian Heritage Day / Indigenous Peoples' Day"),
        (first_monday_nov + timedelta(days=1), "Election Day"),
        (date(year, 11, 11), "Veterans Day"),
        (_nth_weekday(year, 11, 3, 4), "Thanksgiving Day"),
        (date(year, 12, 25), "Christmas Day"),
    ]
    return sorted(days)


def holidays_between(start: date, end: date) -> dict[date, str]:
    out = {}
    for year in range(start.year, end.year + 1):
        for d, name in holidays(year):
            if start <= d <= end:
                out[d] = name
    return out


def parse_days(text: str) -> set[int]:
    """'Tue, Thu, Sat' or 'MONDAY THURSDAY' → weekday numbers. Anything unreadable is ignored."""
    out = set()
    for part in (text or "").replace(",", " ").split():
        key = part[:3].title()
        if key in DAY_NAMES:
            out.add(DAY_NAMES.index(key))
    return out


def upcoming(schedule: dict, start: date, weeks: int = 4) -> dict:
    """Upcoming pickup dates from DSNY's weekly frequencies, with holidays marked (never moved)."""
    weeks = max(1, min(weeks, MAX_WEEKS))
    end = start + timedelta(days=7 * weeks - 1)
    by_stream = {s: parse_days(schedule.get(s, "")) for s in STREAMS}
    hol = holidays_between(start, end)
    days = []
    d = start
    while d <= end:
        streams = [s for s in STREAMS if d.weekday() in by_stream[s]]
        if streams:
            days.append({"date": d.isoformat(), "weekday": DAY_NAMES[d.weekday()], "streams": streams,
                         "holiday": hol.get(d)})
        d += timedelta(days=1)
    year_ahead = holidays_between(start, start + timedelta(days=365))
    return {
        "days": days,
        "unreadable": [s for s in STREAMS if schedule.get(s) and not by_stream[s]],
        "missing": [s for s in STREAMS if not schedule.get(s)],
        "holidays": [{"date": k.isoformat(), "name": v} for k, v in sorted(year_ahead.items())],
        "holiday_source": SOURCE_URL, "holiday_verified": VERIFIED, "holiday_note": NOTE,
    }
