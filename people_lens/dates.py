"""Dates as whole days since 1970-01-01 (and months as year * 12 + month - 1).

Working in plain integers keeps every metric exact and fast, and makes period
arithmetic (month ends, quarters, rolling windows) simple.
"""
from __future__ import annotations

import calendar
import math
from datetime import date, datetime, timedelta

MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
MONTHS_LONG = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
               "October", "November", "December"]
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
YEAR = 365.25
MONTH = YEAR / 12
_EPOCH = date(1970, 1, 1).toordinal()


def ymd(y: int, m: int, d: int) -> int:
    return date(y, m, d).toordinal() - _EPOCH


def to_ymd(d: int) -> tuple[int, int, int]:
    x = date.fromordinal(int(d) + _EPOCH)
    return x.year, x.month, x.day


def to_date(d: int) -> date:
    return date.fromordinal(int(d) + _EPOCH)


def from_date(x: date | datetime) -> int:
    return x.toordinal() - _EPOCH


def dim(y: int, m: int) -> int:
    return calendar.monthrange(y, m)[1]


def weekday(d: int) -> int:
    return ((d + 3) % 7 + 7) % 7


def month_index(d: int) -> int:
    y, m, _ = to_ymd(d)
    return y * 12 + m - 1


def month_start(mi: int) -> int:
    return ymd(mi // 12, mi % 12 + 1, 1)


def month_end(mi: int) -> int:
    y, m = mi // 12, mi % 12 + 1
    return ymd(y, m, dim(y, m))


def add_months(d: int, n: int) -> int:
    y0, m0, d0 = to_ymd(d)
    mi = y0 * 12 + m0 - 1 + n
    y, m = mi // 12, mi % 12 + 1
    return ymd(y, m, min(d0, dim(y, m)))


def label(d: int) -> str:
    y, m, dd = to_ymd(d)
    return f"{MONTHS[m - 1]} {dd}, {y}"


def month_label(mi: int) -> str:
    return f"{MONTHS[mi % 12]} {mi // 12}"


def month_short(mi: int) -> str:
    return f"{MONTHS[mi % 12]} '{str(mi // 12)[2:]}"


def quarter_index(d: int) -> int:
    y, m, _ = to_ymd(d)
    return y * 4 + (m - 1) // 3


def quarter_label(qi: int) -> str:
    return f"Q{qi % 4 + 1} {qi // 4}"


def quarter_start(qi: int) -> int:
    return ymd(qi // 4, (qi % 4) * 3 + 1, 1)


def quarter_end(qi: int) -> int:
    return month_end((qi // 4) * 12 + (qi % 4) * 3 + 2)


def iso(d: int) -> str:
    y, m, dd = to_ymd(d)
    return f"{y}-{m:02d}-{dd:02d}"


def range_label(a: int, b: int) -> str:
    ya, ma, da = to_ymd(a)
    yb, mb, _ = to_ymd(b)
    if da == 1 and b == month_end(month_index(b)):
        A, B = month_index(a), month_index(b)
        if A == B:
            return month_label(A)
        if ya == yb:
            return f"{MONTHS[ma - 1]}–{MONTHS[mb - 1]} {yb}"
        return f"{month_label(A)} – {month_label(B)}"
    return f"{label(a)} – {label(b)}"


def months_between(a: int, b: int) -> float:
    if to_ymd(a)[2] == 1 and b == month_end(month_index(b)):
        return month_index(b) - month_index(a) + 1
    return (b - a + 1) / MONTH


def today() -> int:
    return from_date(date.today())


def is_num(v) -> bool:
    """True for a real, finite number (booleans excluded)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


__all__ = [n for n in dir() if not n.startswith("_")] + ["timedelta"]
