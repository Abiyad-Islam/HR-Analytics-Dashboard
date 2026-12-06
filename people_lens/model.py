"""Settings and the workforce model.

The model turns employee rows into employment spells (one per continuous period of
employment), builds daily headcount arrays, and tracks how each person's department,
location, level and manager change over time from job history. Every metric section
in metrics.py reads from it.
"""
from __future__ import annotations

import math
import re
from functools import cmp_to_key

import numpy as np

from . import dates as D
from .dates import is_num as finite
from .loader import Dataset

NAN = float("nan")
BIG = 10_000_000


# ------------------------------------------------------------------ small helpers
def median(a):
    s = sorted(x for x in a if finite(x))
    n = len(s)
    if not n:
        return NAN
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def mean(a):
    s = [x for x in a if finite(x)]
    return sum(s) / len(s) if s else NAN


def stat(a, how):
    return median(a) if how == "median" else mean(a)


def ratio(a, b):
    try:
        return a / b if b else NAN
    except TypeError:
        return NAN


def total(a):
    return sum(x for x in a if finite(x))


def suppress(n, mg):
    return finite(n) and 0 < n < mg


def cmp_str(a, b):
    return -1 if a < b else (1 if a > b else 0)


def stable_sort(arr, cmp):
    return sorted(arr, key=cmp_to_key(cmp))


def nz(v):
    """Python stand-in for JavaScript's `v || 0` on numbers that may be NaN."""
    return v if finite(v) and v else 0


# ------------------------------------------------------------------ settings
AVG_HC_METHODS = {
    "monthly": "Monthly average (average each month's daily headcount, then average the months)",
    "daily": "Daily average (sum of each day's headcount ÷ days)",
    "month_end_13": "13 month-end points (opening + each month-end) ÷ 13",
    "month_end_12": "Month-end points (each month-end) ÷ number of months",
    "two_point": "Two-point ((start + end) ÷ 2)",
}
TTF_STARTS = {"approved": "Requisition approved", "requested": "Requisition requested", "posted": "Job posted"}
TTF_ENDS = {"offer_accepted": "Offer accepted", "start": "Start date"}
EMPLOYMENT_TYPES = ["Permanent", "Fixed-term", "Intern", "Contractor", "Other"]
EXIT_TYPES = ["Voluntary", "Involuntary", "Retirement", "End of contract", "Death", "Other"]


def default_settings() -> dict:
    return dict(
        period_start=None, period_end=None, scope_types=["Permanent", "Fixed-term"], term_date_employed=True,
        tenure_from="original", part_time_rule="fte", avg_hc_method="monthly", annualisation="simple",
        excluded_exit_types=[], dept_transfers_as_exits=False, early_days=90, manager_rule="flag_or_reports",
        manager_levels=[], force_managers=[], force_ics=[], ttf_start="approved", ttf_end="offer_accepted",
        hold_handling="subtract", tth_use_sourced=True, stat="median", vacancy_include_hold=False,
        unplanned_types=None, long_term_days=20, workdays=[0, 1, 2, 3, 4], hours_per_day=8.0, grace_minutes=5,
        high_rating=None, promotion_rule="either", completion_window_days=90, include_contractor_cost=True,
        hr_departments=None, include_mandatory_hours=True, onboarding_days=30, min_group=5, currency="£",
    )


# ------------------------------------------------------------------ classification
def classify_employment(etype, wtype) -> str:
    w = (wtype or "").lower()
    if re.search(r"conting|contractor|agency|non.?employee|freelanc|consult|temp worker", w):
        return "Contractor"
    e = (etype or "").lower()
    if not e:
        return "Permanent"
    if re.search(r"intern|placement|work experience", e):
        return "Intern"
    if re.search(r"fixed|temporar|\btemp\b|seasonal|casual", e):
        return "Fixed-term"
    if re.search(r"contractor|agency|freelanc|consult|conting|contract worker", e):
        return "Contractor"
    if re.search(r"perman|regular|indefinite|employee|full|part|open.?ended|salaried|hourly", e):
        return "Permanent"
    return "Other"


def classify_exit(ttype, reason) -> str:
    for raw in (ttype, reason):
        s = (raw or "").lower()
        if not s:
            continue
        if re.search(r"death|deceased|died", s):
            return "Death"
        if re.search(r"retire", s):
            return "Retirement"
        if re.search(r"end of (fixed|contract)|fixed.?term|contract (end|expir)|expir|end of assignment|ended", s):
            return "End of contract"
        if re.search(r"involuntary|dismiss|terminat|redundan|layoff|laid off|fired|misconduct|performance|capability", s):
            return "Involuntary"
        if re.search(r"voluntary|resign|quit|left|better|career|relocat|personal|work.?life|pay", s):
            return "Voluntary"
    return "Other"


def level_rank(v) -> float:
    if v is None:
        return NAN
    m = re.search(r"(\d+(?:\.\d+)?)", str(v))
    return float(m.group(1)) if m else NAN


TENURE_BANDS = [("< 1 year", 0, 1), ("1–2 years", 1, 2), ("2–5 years", 2, 5), ("5–10 years", 5, 10), ("10+ years", 10, 999)]
AGE_BANDS = [("Under 25", 0, 25), ("25–34", 25, 35), ("35–44", 35, 45), ("45–54", 45, 55), ("55+", 55, 999)]
HISTORY_DIMS = ["department", "location", "job_code", "job_title", "job_level", "manager_id"]


def _val(v) -> str:
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "Unknown"
    s = str(v).strip()
    return s or "Unknown"


def data_end_of(ds: Dataset) -> int:
    """Latest date in the data that is not in the future."""
    cols = {
        "employees": ["hire_date", "termination_date"], "job_history": ["effective_from"],
        "requisitions": ["approved_date", "filled_date"], "candidates": ["applied_date", "offer_date", "offer_accepted_date"],
        "stage_history": ["entered_date"], "absence": ["start_date"], "timesheets": ["date"],
        "learning": ["enrolment_date", "completion_date"], "onboarding": ["completed_date"],
        "performance": ["review_completed_date"],
    }
    today = D.today()
    best = -BIG
    for k, cs in cols.items():
        if not ds.has(k):
            continue
        for c in cs:
            for r in ds.tables[k]:
                v = r[c]
                if finite(v) and best < v <= today:
                    best = v
    if ds.has("hr_cases"):
        for r in ds.tables["hr_cases"]:
            if finite(r["opened_at"]):
                v = math.floor(r["opened_at"] / 1440)
                if best < v <= today:
                    best = v
    return int(best) if best > -BIG else today


class Spell(dict):
    """One continuous period of employment for one person (a row dict with extra fields)."""
    __getattr__ = dict.get


class Model:
    def __init__(self, ds: Dataset, st: dict):
        self.ds, self.st, self.issues = ds, st, []
        emp = [Spell(r) for r in ds.tables["employees"]]
        for r in emp:
            r["etype"] = classify_employment(r["employment_type"], r["worker_type"])
            r["contingent"] = r["etype"] == "Contractor"
            r["exit_kind"] = classify_exit(r["termination_type"], r["termination_reason"]) if finite(r["termination_date"]) else None

        def bad(r):
            return (not finite(r["hire_date"]) or (finite(r["termination_date"]) and r["termination_date"] < r["hire_date"])
                    or r["employee_id"] is None)
        bad_n = sum(1 for r in emp if bad(r))
        if bad_n:
            self.issue("employees", f"{bad_n} employee rows skipped: missing ID or hire date, or termination before hire.", "warn")
        emp = [r for r in emp if not bad(r)]
        for r in emp:
            r["hire_date"] = int(r["hire_date"])
            if finite(r["termination_date"]):
                r["termination_date"] = int(r["termination_date"])
        self.raw = emp
        order = sorted(range(len(emp)), key=lambda i: (emp[i]["employee_id"], emp[i]["hire_date"], i))
        srt = [emp[i] for i in order]
        keep, merged, cur_id, cur = [], 0, None, None
        for i, r in enumerate(srt):
            if r["employee_id"] != cur_id:
                cur_id, cur = r["employee_id"], None
            h = r["hire_date"]
            end = r["termination_date"] if finite(r["termination_date"]) else BIG
            if cur and h <= cur[1]:
                merged += 1
                if end >= cur[1]:
                    keep[-1][1] = i
                    cur = [cur[0], end]
                continue
            keep.append([i, i])
            cur = [h, end]
        if merged:
            self.issue("employees", f"{merged} overlapping records for the same person were merged so each person is counted once.", "warn")
        sp = [Spell(srt[l], hire_date=srt[f]["hire_date"]) for f, l in keep]
        for r in sp:
            r["term"] = r["termination_date"]
            r["end"] = r["term"] if finite(r["term"]) else BIG
            r["e"] = r["end"] if st["term_date_employed"] else (r["end"] - 1 if r["end"] < BIG else BIG)
            o = r["original_hire_date"]
            r["svc"] = o if (st["tenure_from"] == "original" and finite(o) and o <= r["hire_date"]) else r["hire_date"]
            r["in_scope"] = (not r["contingent"]) and r["etype"] in st["scope_types"]
            r["fte_v"] = r["fte"] if finite(r["fte"]) and r["fte"] > 0 else 1.0
            r["pt_fte"] = finite(r["fte"]) and r["fte"] < 1
            r["pt_contract"] = bool(r["contract_hours"]) and "part" in str(r["contract_hours"]).lower()
        self.sp = sp
        self.data_end = data_end_of(ds)
        pe = st.get("period_end")
        if pe is None:
            de = self.data_end
            pe = de if de == D.month_end(D.month_index(de)) else D.month_end(D.month_index(de) - 1)
        ps = st.get("period_start")
        if ps is None:
            ps = D.month_start(D.month_index(pe) - 11)
        self.ps, self.pe = ps, pe
        self.months = D.months_between(ps, pe)
        n_days = pe - ps + 1
        if D.to_ymd(ps)[2] == 1 and pe == D.month_end(D.month_index(pe)):
            k = D.month_index(pe) - D.month_index(ps) + 1
            self.pps, self.ppe = D.month_start(D.month_index(ps) - k), ps - 1
        else:
            self.pps, self.ppe = ps - n_days, ps - 1
        min_hire = min((r["hire_date"] for r in sp), default=None)
        self.lo = min(min_hire, self.pps - 800) if sp else self.pps - 800
        self.hi = max(self.pe, self.data_end) + 1
        self.cache: dict = {}
        self.hist = self._prepare_history()

    def issue(self, area, text, level="info"):
        self.issues.append({"area": area, "text": text, "level": level})

    def has(self, k):
        return self.ds.has(k)

    def t(self, k):
        return self.ds.tables[k]

    # -------------------------------------------------- daily arrays
    def _span(self, a, b):
        lo, hi = self.lo, self.hi
        return min(max(a, lo), hi + 1) - lo, min(max(b + 1, lo), hi + 1) - lo

    def daily(self, idx=None, weights=None):
        n = self.hi - self.lo + 2
        diff = np.zeros(n)
        lst = idx if idx is not None else range(len(self.sp))
        for k, i in enumerate(lst):
            r = self.sp[i]
            a, b = self._span(r["hire_date"], r["e"])
            w = weights[k] if weights is not None else 1
            if b > a:
                diff[a] += w
                diff[b] -= w
        return np.cumsum(diff)[:-1]

    def at(self, arr, day) -> float:
        i = int(day) - self.lo
        return float(arr[i]) if 0 <= i < len(arr) else 0.0

    def avg(self, arr, ps, pe, method=None) -> float:
        method = method or self.st["avg_hc_method"]
        if pe < ps:
            return NAN
        lo = self.lo

        def seg_mean(a, b):
            return float(arr[a - lo:b - lo + 1].sum()) / (b - a + 1)
        if method == "daily":
            return seg_mean(ps, pe)
        months = []
        mi = D.month_index(ps)
        while D.month_start(mi) <= pe:
            months.append((max(ps, D.month_start(mi)), min(pe, D.month_end(mi))))
            mi += 1
        if method == "monthly":
            return mean([seg_mean(a, b) for a, b in months])
        if method == "two_point":
            return (self.at(arr, ps - 1) + self.at(arr, pe)) / 2
        pts = [self.at(arr, b) for _, b in months]
        if method == "month_end_13":
            pts = [self.at(arr, ps - 1)] + pts
        return mean(pts)

    # -------------------------------------------------- job history and segments
    def _prepare_history(self):
        if not self.has("job_history"):
            return None
        h = [(r, i) for i, r in enumerate(self.t("job_history")) if r["employee_id"] is not None and finite(r["effective_from"])]
        h.sort(key=lambda x: (x[0]["employee_id"], x[0]["effective_from"], x[1]))
        by: dict = {}
        cols = ["effective_from", "department", "location", "job_code", "job_title", "job_level", "manager_id", "change_reason"]
        for r, _ in h:
            g = by.get(r["employee_id"])
            if g is None:
                g = {"n": 0, **{c: [] for c in cols}}
                by[r["employee_id"]] = g
            for c in cols:
                g[c].append(r[c])
            g["n"] += 1
        known = {r["employee_id"] for r in self.sp}
        unknown = sum(1 for k in by if k not in known)
        if unknown:
            self.issue("job_history", f"{unknown} people in job history are not in the employees table.", "warn")
        seen, missing = set(), []
        for r in self.sp:
            if r["in_scope"] and r["employee_id"] not in seen:
                seen.add(r["employee_id"])
                if r["employee_id"] not in by:
                    missing.append(r["employee_id"])
        if missing:
            self.issue("job_history", f"{len(missing)} employees have no job history rows; their employees-table values are used.", "info")
        return by

    def intervals(self, dim):
        key = "iv:" + dim
        if key in self.cache:
            return self.cache[key]
        sp = self.sp
        spell, value, A, B = [], [], [], []

        def push(i, v, x, y):
            spell.append(i)
            value.append(v)
            A.append(x)
            B.append(y)
        if dim in ("tenure_band", "age_band"):
            bands = TENURE_BANDS if dim == "tenure_band" else AGE_BANDS
            for i, r in enumerate(sp):
                base = r["svc"] if dim == "tenure_band" else r["birth_date"]
                if not finite(base):
                    push(i, "Unknown", r["hire_date"], r["e"])
                    continue
                for name, lo, hi in bands:
                    x0 = max(r["hire_date"], base + math.ceil(lo * D.YEAR)) if lo > 0 else r["hire_date"]
                    x1 = min(r["e"], base + math.ceil(hi * D.YEAR) - 1) if hi < 999 else r["e"]
                    if x1 >= x0:
                        push(i, name, x0, x1)
        elif self.hist is not None and dim in HISTORY_DIMS:
            for i, r in enumerate(sp):
                g = self.hist.get(r["employee_id"])
                h0, e = r["hire_date"], r["e"]
                if not g:
                    push(i, _val(r[dim]), h0, e)
                    continue
                days, vals = g["effective_from"], g[dim]
                k0 = -1
                for k in range(g["n"]):
                    if days[k] <= h0:
                        k0 = k
                cur = vals[k0] if k0 >= 0 else vals[0]
                if cur is None:
                    cur = r[dim]
                start = h0
                for k in range(g["n"]):
                    d, v = days[k], vals[k]
                    if d <= h0 or d > e:
                        continue
                    if v is None:
                        v = cur
                    if v == cur:
                        continue
                    push(i, _val(cur), start, d - 1)
                    start, cur = d, v
                push(i, _val(cur), start, e)
        else:
            for i, r in enumerate(sp):
                if dim == "gender":
                    v = r["gender"]
                elif dim == "employment_type":
                    v = r["etype"]
                elif dim == "contract":
                    pt = r["pt_contract"] if self.st["part_time_rule"] == "contract" else r["pt_fte"]
                    v = "Part-time" if pt else "Full-time"
                else:
                    v = r.get(dim)
                push(i, _val(v), r["hire_date"], r["e"])
        iv = {"spell": spell, "value": value, "a": A, "b": B}
        self.cache[key] = iv
        return iv

    def values_at(self, dim, spell_idx, days):
        iv = self.intervals(dim)
        key = "srt:" + dim
        by_spell = self.cache.get(key)
        if by_spell is None:
            order = sorted(range(len(iv["spell"])), key=lambda j: (iv["spell"][j], iv["a"][j], j))
            by_spell = {}
            for j in order:
                by_spell.setdefault(iv["spell"][j], []).append(j)
            self.cache[key] = by_spell
        out = []
        for s, d in zip(spell_idx, days):
            js = by_spell.get(s)
            if not js:
                out.append("Unknown")
                continue
            pick = js[0]
            for j in js:
                if iv["a"][j] <= d:
                    pick = j
            out.append(iv["value"][pick])
        return out

    def segment_daily(self, dim, scope=True, weight=None):
        key = f"segd:{dim}:{scope}:{weight}"
        if key in self.cache:
            return self.cache[key]
        iv = self.intervals(dim)
        n = self.hi - self.lo + 2
        vals = sorted({iv["value"][j] for j, s in enumerate(iv["spell"]) if not scope or self.sp[s]["in_scope"]})
        res = {v: np.zeros(n) for v in vals}
        for j, s in enumerate(iv["spell"]):
            if scope and not self.sp[s]["in_scope"]:
                continue
            a, b = self._span(iv["a"][j], iv["b"][j])
            if b > a:
                w = self.sp[s][weight] if weight else 1
                res[iv["value"][j]][a] += w
                res[iv["value"][j]][b] -= w
        res = {v: np.cumsum(arr)[:-1] for v, arr in res.items()}
        self.cache[key] = res
        return res

    def active_idx(self, day, scope=True, contingent=False):
        out = []
        for i, r in enumerate(self.sp):
            if not (r["hire_date"] <= day and r["e"] >= day):
                continue
            if contingent:
                if r["contingent"]:
                    out.append(i)
            elif scope:
                if r["in_scope"]:
                    out.append(i)
            elif not r["contingent"]:
                out.append(i)
        return out

    def is_part_time(self, r):
        return bool(r["pt_contract"]) if self.st["part_time_rule"] == "contract" else bool(r["pt_fte"])

    def exits(self, ps, pe, scope=True):
        ex = self.st["excluded_exit_types"]
        return [Spell(r, _i=i) for i, r in enumerate(self.sp)
                if finite(r["term"]) and ps <= r["term"] <= pe and (not scope or r["in_scope"]) and r["exit_kind"] not in ex]

    def hires(self, ps, pe, scope=True):
        return [r for r in self.sp if ps <= r["hire_date"] <= pe and (not scope or r["in_scope"])]
