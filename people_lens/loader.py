"""Read HR exports (CSV, TSV, Excel, JSON, or a link), match them to tables and convert the values.

A dataset is a dict of tables, each a list of row dicts with clean Python values:
ids and text as str, booleans as bool, numbers as float, dates as whole days since
1970-01-01, months as year * 12 + month - 1 and date-times as minutes since 1970.
Missing numbers and dates are NaN; missing text, ids and booleans are None.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
from dataclasses import dataclass, field
from datetime import date, datetime, time
from pathlib import Path
from typing import Callable

from . import dates as D
from .schema import TABLE_ORDER, TABLES, Table

NAN = float("nan")
MON3 = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"]


# ------------------------------------------------------------------ readers
@dataclass
class Source:
    name: str
    fields: list
    rows: list  # list of dicts keyed by field


def _unique_headers(hs) -> list[str]:
    seen: dict[str, int] = {}
    out = []
    for k, h in enumerate(hs):
        name = str("" if h is None else h).strip() or f"Column {k + 1}"
        if name in seen:
            seen[name] += 1
            name = f"{name} ({seen[name]})"
        else:
            seen[name] = 1
        out.append(name)
    return out


def parse_delimited(text: str) -> tuple[list, list]:
    """CSV/TSV with delimiter sniffing (comma, semicolon, tab, pipe). Values stay as text."""
    text = str(text or "").lstrip("﻿")
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delim, best = ",", 0
    for d in [",", ";", "\t", "|"]:
        n, q = 0, False
        for ch in first:
            if ch == '"':
                q = not q
            elif not q and ch == d:
                n += 1
        if n > best:
            best, delim = n, d
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delim) if any(c.strip() for c in r)]
    if not rows:
        return [], []
    fields = _unique_headers(rows[0])
    out = [{h: (r[k].strip() if k < len(r) and r[k] is not None else "") for k, h in enumerate(fields)} for r in rows[1:]]
    return fields, out


def _read_xlsx(data: bytes) -> list[tuple[str, list, list]]:
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    sheets = []
    for ws in wb.worksheets:
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        rows = [r for r in rows if any(c is not None and str(c).strip() != "" for c in r)]
        if not rows:
            continue
        fields = _unique_headers(rows[0])
        out = [{h: (r[k] if k < len(r) else None) for k, h in enumerate(fields)} for r in rows[1:]]
        sheets.append((ws.title, fields, out))
    return sheets


def read_file(data: bytes, filename: str) -> list[Source]:
    """Turn one uploaded file into one or more sources (an Excel workbook gives one per sheet)."""
    ext = Path(filename).suffix.lower()
    if ext in (".xlsx", ".xlsm"):
        sheets = _read_xlsx(data)
        return [Source(f"{filename} › {s}" if len(sheets) > 1 else filename, f, r) for s, f, r in sheets]
    if ext == ".xls":
        raise ValueError(f"{filename}: old .xls files are not supported. Save as .xlsx or CSV.")
    text = data.decode("utf-8-sig", errors="replace")
    if ext == ".json":
        j = json.loads(text)
        if isinstance(j, dict) and "data" not in j and "rows" not in j:
            return [Source(f"{filename} › {k}", list((v[0] if v else {}).keys()), v) for k, v in j.items() if isinstance(v, list)]
        rows = j if isinstance(j, list) else (j.get("data") or j.get("rows") or [])
        return [Source(filename, list((rows[0] if rows else {}).keys()), rows)]
    fields, rows = parse_delimited(text)
    return [Source(filename, fields, rows)]


def read_folder(folder: str | Path) -> list[Source]:
    out = []
    for p in sorted(Path(folder).glob("*")):
        if p.suffix.lower() in (".csv", ".tsv", ".txt", ".xlsx", ".xlsm", ".json"):
            out.extend(read_file(p.read_bytes(), p.name))
    return out


def google_sheet_csv_url(url: str) -> str:
    """Turn a Google Sheets share link into its CSV export link (other links are returned unchanged)."""
    m = re.search(r"docs\.google\.com/spreadsheets/d/([\w-]+)", url)
    if not m:
        return url
    gid = re.search(r"[#&?]gid=(\d+)", url)
    return f"https://docs.google.com/spreadsheets/d/{m.group(1)}/export?format=csv" + (f"&gid={gid.group(1)}" if gid else "")


# ------------------------------------------------------------------ parsing
def parse_number(v) -> float:
    if v is None:
        return NAN
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v).strip()
    if not s:
        return NAN
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    s = re.sub(r"[^\d.,\-%]", "", s)
    if not re.search(r"\d", s):
        return NAN
    s = s.replace("%", "", 1)
    if re.match(r"^-?\d{1,3}(\.\d{3})+(,\d+)?$", s):
        s = s.replace(".", "").replace(",", ".", 1)
    elif re.match(r"^-?\d+,\d{1,2}$", s):
        s = s.replace(",", ".", 1)
    else:
        s = s.replace(",", "")
    m = re.match(r"^-?(?:\d+\.?\d*|\.\d+)", s)
    if not m:
        return NAN
    n = float(m.group(0))
    return -n if neg else n


def _mk(y, mo, d, hh=None, mi=None):
    if not (1 <= mo <= 12 and 1 <= d <= 31 and 1900 < y < 2200):
        return None
    if d > D.dim(y, mo):
        return None
    return D.ymd(y, mo, d), (int(hh) if hh else 0) * 60 + (int(mi) if mi else 0)


def _month_from_name(s: str) -> int:
    s = s.lower()
    for i, m in enumerate(MON3):
        if s.startswith(m):
            return i + 1
    return 0


def parse_date(v, dmy: bool = False):
    """Return (day, minutes_into_day) or None."""
    if v is None or v == "":
        return None
    if isinstance(v, datetime):
        return D.from_date(v.date()), v.hour * 60 + v.minute
    if isinstance(v, date):
        return D.from_date(v), 0
    if isinstance(v, bool):
        return None
    if isinstance(v, (int, float)):
        if 20000 < v < 80000:  # Excel serial date
            ms = (v - 25569) * 86400000
            dd = math.floor(ms / 86400000)
            return dd, round((ms - dd * 86400000) / 60000)
        return None
    s = str(v).strip()
    if not s:
        return None
    m = re.match(r"^(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})(?:[T ](\d{1,2}):(\d{2}))?", s)
    if m:
        return _mk(int(m[1]), int(m[2]), int(m[3]), m[4], m[5])
    m = re.match(r"^(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})(?:[T ,]+(\d{1,2}):(\d{2})(?::\d{2})?\s*([ap]m)?)?", s, re.I)
    if m:
        y = int(m[3])
        if y < 100:
            y += 2000 if y < 70 else 1900
        a, b = int(m[1]), int(m[2])
        mo, d = (b, a) if dmy else (a, b)
        hh = m[4]
        if hh and m[6]:
            hh = int(hh) % 12 + (12 if m[6].lower() == "pm" else 0)
        return _mk(y, mo, d, hh, m[5])
    m = re.match(r"^(\d{1,2})[\s\-]([A-Za-z]{3,9})[\s\-,]+(\d{2,4})", s)
    if m:
        y = int(m[3])
        if y < 100:
            y += 2000
        return _mk(y, _month_from_name(m[2]), int(m[1]))
    m = re.match(r"^([A-Za-z]{3,9})\.?\s+(\d{1,2}),?\s+(\d{4})", s)
    if m:
        return _mk(int(m[3]), _month_from_name(m[1]), int(m[2]))
    if re.search(r"[a-z]{3}", s, re.I) and re.search(r"\d{4}", s):
        try:
            from dateutil import parser as dp
            x = dp.parse(s)
            return D.from_date(x.date()), x.hour * 60 + x.minute
        except (ValueError, OverflowError, ImportError):
            return None
    return None


def make_date_parser(samples) -> Callable:
    """Decide day-first vs month-first from samples where one part is above 12."""
    day_first = month_first = False
    for s in samples:
        if not isinstance(s, str):
            continue
        m = re.match(r"^\s*(\d{1,2})[-/.](\d{1,2})[-/.](\d{2,4})", s)
        if m:
            if int(m[1]) > 12:
                day_first = True
            if int(m[2]) > 12:
                month_first = True
    dmy = day_first and not month_first

    def f(v):
        return parse_date(v, dmy)
    f.dmy = dmy
    f.ambiguous = not day_first and not month_first
    return f


# ------------------------------------------------------------------ matching
def norm(s) -> str:
    s = str("" if s is None else s).lower().replace("&", " and ")
    s = re.sub(r"[^a-z0-9%]+", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def _words_in(hay: str, needle: str) -> bool:
    return re.search(r"(^| )" + re.escape(needle) + r"( |$)", hay) is not None


def identify_by_name(source: str) -> str | None:
    base = source.split("›")[-1] if "›" in source else re.sub(r"\.[^.]*$", "", source).split("/")[-1]
    n = norm(base)
    best, best_score = None, 0
    for key in TABLE_ORDER:
        for h in TABLES[key].names:
            hn = norm(h)
            if n == hn:
                s = 100 + len(hn)
            elif _words_in(n, hn) or (len(hn) > 4 and hn in n):
                s = 50 + len(hn)
            else:
                s = 0
            if s > best_score:
                best, best_score = key, s
    return best


def map_columns(table: Table, headers: list) -> dict:
    cands = []
    nh = [(h, norm(h)) for h in headers]
    for col in table.columns:
        aliases = [norm(col.name)] + [norm(a) for a in col.aliases]
        for h, n in nh:
            best = 0
            for i, a in enumerate(aliases):
                if n == a:
                    best = max(best, 100 - i)
                elif _words_in(n, a):
                    best = max(best, 50 - i - (len(n) - len(a)) * 0.3)
            if best > 0:
                cands.append((best, col.name, h))
    cands.sort(key=lambda c: -c[0])
    mapping, used = {}, set()
    for _, c, h in cands:
        if c not in mapping and h not in used:
            mapping[c] = h
            used.add(h)
    return mapping


def identify_by_columns(headers: list) -> str | None:
    best, best_score = None, 0
    for key in TABLE_ORDER:
        t = TABLES[key]
        m = map_columns(t, headers)
        req = [c.name for c in t.columns if c.required]
        if not all(r in m for r in req):
            continue
        score = len(m) + 3 * len(req)
        if score > best_score:
            best, best_score = key, score
    return best


# ------------------------------------------------------------------ converting
def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and not v.strip())


def _to_id(v):
    if _blank(v):
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, int) and not isinstance(v, bool):
        return str(v)
    return str(v).strip()


def _to_text(v):
    return None if _blank(v) else str(v).strip()


_TRUE = {"true", "yes", "y", "1", "x", "t"}
_FALSE = {"false", "no", "n", "0", "f"}


def _to_bool(v):
    if _blank(v):
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v != 0
    s = norm(v)
    if s in _TRUE:
        return True
    if s in _FALSE or re.match(r"^(non|not|un|no)\b", s):
        return False
    if re.search(r"regret|critical|mandatory|required|escalat|internal|manager|compulsory", s):
        return True
    return None


def _parser_for(vals):
    return make_date_parser([v for v in vals[:3000] if isinstance(v, str)])


def _to_day(v, dp) -> float:
    if _blank(v):
        return NAN
    r = dp(v)
    return r[0] if r else NAN


def _to_minutes(v, dp):
    if _blank(v):
        return NAN, NAN
    if isinstance(v, datetime):
        return D.from_date(v.date()) * 1440 + v.hour * 60 + v.minute, NAN
    if isinstance(v, time):
        return NAN, v.hour * 60 + v.minute
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        if 0 <= v < 1:
            return NAN, round(v * 1440)
        if 20000 < v < 80000:
            return round((v - 25569) * 1440), NAN
        return NAN, NAN
    s = str(v).strip()
    m = re.match(r"^\s*(\d{1,2}):(\d{2})(?::\d{2})?\s*([ap]m)?\s*$", s, re.I)
    if m:
        h = int(m[1]) % 24
        if m[3]:
            h = h % 12 + (12 if m[3].lower() == "pm" else 0)
        return NAN, h * 60 + int(m[2])
    r = dp(s)
    return (r[0] * 1440 + r[1], NAN) if r else (NAN, NAN)


def _to_month(v, dp) -> float:
    if _blank(v):
        return NAN
    if isinstance(v, str):
        m = re.match(r"^\s*(\d{4})[-/.](\d{1,2})\s*$", v)
        if m and 1 <= int(m[2]) <= 12:
            return int(m[1]) * 12 + int(m[2]) - 1
        m = re.match(r"^\s*([A-Za-z]{3,9})[\s\-']+(\d{2,4})\s*$", v)
        if m and m[1][:3].lower() in MON3:
            y = int(m[2])
            if y < 100:
                y += 2000
            return y * 12 + MON3.index(m[1][:3].lower())
    d = _to_day(v, dp)
    return NAN if math.isnan(d) else D.month_index(int(d))


def convert(table: Table, rows: list, mapping: dict) -> list[dict]:
    cols: dict[str, list] = {}
    n = len(rows)
    for col in table.columns:
        h = mapping.get(col.name)
        if h is None:
            cols[col.name] = [NAN if col.kind in ("date", "number", "month", "datetime") else None] * n
            continue
        vals = [r.get(h) for r in rows]
        k = col.kind
        if k == "id":
            cols[col.name] = [_to_id(v) for v in vals]
        elif k == "text":
            cols[col.name] = [_to_text(v) for v in vals]
        elif k == "bool":
            cols[col.name] = [_to_bool(v) for v in vals]
        elif k == "number":
            cols[col.name] = [NAN if _blank(v) else parse_number(v) for v in vals]
        elif k == "date":
            dp = _parser_for(vals)
            cols[col.name] = [_to_day(v, dp) for v in vals]
        elif k == "month":
            dp = _parser_for(vals)
            cols[col.name] = [_to_month(v, dp) for v in vals]
        elif k == "datetime":
            dp = _parser_for(vals)
            pr = [_to_minutes(v, dp) for v in vals]
            cols[col.name] = [p[0] for p in pr]
            cols[col.name + "__tod"] = [p[1] for p in pr]
    for col in table.columns:
        if col.kind == "datetime":
            tod = cols.pop(col.name + "__tod")
            if "date" in cols:
                vals, days = cols[col.name], cols["date"]
                for i in range(n):
                    if math.isnan(vals[i]) and not math.isnan(tod[i]) and not math.isnan(days[i]):
                        vals[i] = days[i] * 1440 + tod[i]
    keys = list(cols)
    return [{k: cols[k][i] for k in keys} for i in range(n)]


# ------------------------------------------------------------------ dataset
@dataclass
class Dataset:
    tables: dict = field(default_factory=dict)
    raw: dict = field(default_factory=dict)
    info: dict = field(default_factory=dict)
    unrecognised: list = field(default_factory=list)
    label: str = ""

    def has(self, k: str) -> bool:
        return bool(self.tables.get(k))


def build_dataset(sources: list[Source], table_overrides: dict | None = None,
                  column_overrides: dict | None = None, label: str = "") -> Dataset:
    table_overrides = table_overrides or {}
    column_overrides = column_overrides or {}
    ds = Dataset(label=label)
    for src in sources:
        key = table_overrides.get(src.name)
        if key == "ignore" or (not key and norm(src.name.split("›")[-1]) in ("read me", "readme", "instructions")):
            continue
        if not key:
            key = identify_by_name(src.name) or identify_by_columns(src.fields)
        if not key or key not in TABLES:
            ds.unrecognised.append(src.name)
            continue
        rows, fields, source = src.rows, list(src.fields), src.name
        if key in ds.raw:
            prev = ds.raw[key]
            rows = prev["rows"] + rows
            fields = prev["fields"] + [f for f in fields if f not in prev["fields"]]
            source = ds.info[key]["source"] + " + " + source
        t = TABLES[key]
        mapping = map_columns(t, fields)
        for c, h in (column_overrides.get(key) or {}).items():
            if h is None:
                mapping.pop(c, None)
            elif h in fields:
                for k in [k for k, v in mapping.items() if v == h]:
                    del mapping[k]
                mapping[c] = h
        missing = [c.name for c in t.columns if c.required and c.name not in mapping]
        used = set(mapping.values())
        ds.raw[key] = {"fields": fields, "rows": rows}
        ds.info[key] = {"key": key, "source": source, "rows": len(rows), "mapping": mapping,
                        "missing_required": missing, "unused": [h for h in fields if h not in used]}
        if not missing:
            ds.tables[key] = convert(t, rows, mapping)
    return ds


SAMPLE_DIR = Path(__file__).resolve().parent.parent / "data" / "sample"


def load_sample() -> Dataset:
    return build_dataset(read_folder(SAMPLE_DIR), label="Marlow & Finch sample")
