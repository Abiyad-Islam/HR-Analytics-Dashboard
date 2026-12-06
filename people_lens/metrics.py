"""Every metric section: workforce, turnover, recruitment, absence, time and attendance,
productivity and HR operations, learning, performance, mobility and succession.

`run(dataset, settings)` computes the selected period and the prior period of the same
length, checks data quality and ranks insights. Results are plain dicts so they are easy
to show, test and export.
"""
from __future__ import annotations

import math
import re
from collections import Counter

import numpy as np

from . import dates as D
from .dates import is_num as finite
from .loader import Dataset
from .model import (AGE_BANDS, AVG_HC_METHODS, BIG, NAN, TENURE_BANDS, TTF_ENDS, TTF_STARTS, Model, cmp_str,
                    default_settings, level_rank, mean, median, ratio, stable_sort, stat, suppress, total)


def group_by(rows, fn):
    out: dict = {}
    for r in rows:
        out.setdefault(fn(r), []).append(r)
    return out


def sorted_keys(m):
    return sorted(m, key=lambda k: str(k))


def cnt(rows, fn=None):
    return sum(1 for r in rows if (fn(r) if fn else r))


def _num_desc(f):
    return lambda a, b: f(b) - f(a)


# ================================================================ workforce helpers
def status_n(s) -> str:
    s = (s or "").lower()
    if re.search(r"hold|pause|frozen|freeze", s):
        return "On hold"
    if re.search(r"cancel|withdrawn|abandon|closed without", s):
        return "Cancelled"
    if re.search(r"fill|hired|complete", s):
        return "Filled"
    if re.search(r"open|active|sourcing|live|approved|posted|interview|offer", s):
        return "Open"
    if "closed" in s:
        return "Filled"
    return "Open" if not s else "Other"


def req_frame(m: Model):
    if not m.has("requisitions"):
        return None
    order = {"approved": ["approved_date", "posted_date", "requested_date"],
             "requested": ["requested_date", "approved_date", "posted_date"],
             "posted": ["posted_date", "approved_date", "requested_date"]}[m.st["ttf_start"]]
    out = []
    for r in m.t("requisitions"):
        start = next((r[c] for c in order if finite(r[c])), NAN)
        out.append({**r, "start": start, "status_n": status_n(r["status"]),
                    "openings_n": math.trunc(r["openings"]) if finite(r["openings"]) and r["openings"] >= 1 else 1,
                    "hold": r["hold_days"] if finite(r["hold_days"]) and r["hold_days"] > 0 else 0})
    return out


def fills_frame(m: Model):
    reqs, rows = req_frame(m), []
    if m.has("candidates"):
        req_by = {r["requisition_id"]: i for i, r in enumerate(reqs)} if reqs else {}
        for x in m.t("candidates"):
            if not (finite(x["offer_accepted_date"]) or "accept" in (x["offer_status"] or "").lower()):
                continue
            accept = x["offer_accepted_date"]
            if not finite(accept):
                continue
            ri = req_by.get(x["requisition_id"])
            rr = reqs[ri] if ri is not None else None
            internal = (bool(x["is_internal"]) or str(x["source"] or "").lower() == "internal"
                        or (rr is not None and "internal" in str(rr["fill_source"] or "").lower()))
            rows.append({"req": x["requisition_id"], "accept": accept, "start": x["start_date"], "applied": x["applied_date"],
                         "sourced": x["sourced_date"], "offer": x["offer_date"], "source": x["source"] or "Unknown",
                         "internal": internal, "dept": (rr["department"] if rr else None) or "Unknown",
                         "req_start": rr["start"] if rr else NAN, "hold": rr["hold"] if rr else 0,
                         "status": rr["status_n"] if rr else None})
    elif reqs:
        for rr in reqs:
            if finite(rr["filled_date"]):
                rows.append({"req": rr["requisition_id"], "accept": rr["filled_date"], "start": NAN, "applied": NAN,
                             "sourced": NAN, "offer": NAN, "source": "Unknown",
                             "internal": "internal" in str(rr["fill_source"] or "").lower(),
                             "dept": rr["department"] or "Unknown", "req_start": rr["start"], "hold": rr["hold"],
                             "status": rr["status_n"]})
    return rows


def org_structure(m: Model, day):
    st = m.st
    idx = m.active_idx(day, False)
    ids = [m.sp[i]["employee_id"] for i in idx]
    mgr = ["" if v == "Unknown" else v for v in m.values_at("manager_id", idx, [day] * len(idx))]
    levels = m.values_at("job_level", idx, [day] * len(idx))
    flags = [m.sp[i]["is_manager"] for i in idx]
    active, reports = set(ids), Counter()
    for e, mm in zip(ids, mgr):
        if mm and mm in active and mm != e:
            reports[mm] += 1
    fm, fi = set(st["force_managers"] or []), set(st["force_ics"] or [])
    is_mgr = {}
    for k, e in enumerate(ids):
        n, f, lv = reports.get(e, 0), flags[k], levels[k]
        rule = st["manager_rule"]
        if rule == "flag":
            v = bool(f)
        elif rule == "reports":
            v = n > 0
        elif rule == "levels":
            v = lv in (st["manager_levels"] or [])
        else:
            v = bool(f) or n > 0
        if e in fm:
            v = True
        if e in fi:
            v = False
        is_mgr[e] = v
    managers = [e for e in ids if is_mgr[e]]
    ics = [e for e in ids if not is_mgr[e]]
    spans = [reports.get(e, 0) for e in managers]
    with_r = [s for s in spans if s > 0]
    zero = [e for e in managers if not reports.get(e, 0)]
    unflagged = [e for e in ids if reports.get(e, 0) > 0 and not is_mgr[e]]
    flag_none = [e for k, e in enumerate(ids) if flags[k] and not reports.get(e, 0)]
    children, roots, orphans = {}, [], []
    for e, mm in zip(ids, mgr):
        if not mm or mm == e:
            roots.append(e)
        elif mm not in active:
            orphans.append(e)
        else:
            children.setdefault(mm, []).append(e)
    depth = {}
    q = [(r, 1) for r in roots]
    h = 0
    while h < len(q):
        e, d = q[h]
        h += 1
        if e in depth:
            continue
        depth[e] = d
        q.extend((c, d + 1) for c in children.get(e, []))
    orphan_tree, q, h = set(), list(orphans), 0
    while h < len(q):
        e = q[h]
        h += 1
        if e in orphan_tree or e in depth:
            continue
        orphan_tree.add(e)
        q.extend(children.get(e, []))
    in_cycle = [e for e in ids if e not in depth and e not in orphan_tree]
    lc = Counter(depth.values())
    bands = [("1–2", 1, 2), ("3–5", 3, 5), ("6–8", 6, 8), ("9–12", 9, 12), ("13+", 13, 1e6)]
    return {
        "people": len(ids), "managers": len(managers), "ics": len(ics), "manager_ratio": ratio(len(managers), len(ics)),
        "span_mean": mean(with_r), "span_median": median(with_r), "span_variant": ratio(len(ics), len(managers)),
        "managers_with_reports": len(with_r), "zero_report_managers": len(zero), "unflagged_with_reports": len(unflagged),
        "flagged_without_reports": len(flag_none),
        "span_bands": [{"band": b, "managers": cnt(with_r, lambda s, lo=lo, hi=hi: lo <= s <= hi)} for b, lo, hi in bands],
        "narrow": cnt(with_r, lambda s: s <= 2), "wide": cnt(with_r, lambda s: s >= 13),
        "layers": max(depth.values()) if depth else 0,
        "layer_counts": [{"layer": k, "people": lc[k]} for k in sorted(lc)],
        "roots": len(roots), "orphans": len(orphans), "orphan_ids": orphans[:20], "in_cycle": len(in_cycle),
        "cycle_ids": in_cycle[:20], "rule": st["manager_rule"],
    }


COMPOSITION_DIMS = [("department", "Department"), ("location", "Location"), ("job_level", "Job level"),
                    ("employment_type", "Employment type"), ("contract", "Full-time / part-time"), ("gender", "Gender"),
                    ("age_band", "Age band"), ("tenure_band", "Tenure band")]


def workforce(m: Model, ps, pe):
    st, sp = m.st, m.sp
    scope_idx = [i for i, r in enumerate(sp) if r["in_scope"]]
    hc = m.daily(scope_idx)
    fte = m.daily(scope_idx, [sp[i]["fte_v"] for i in scope_idx])
    R = {}
    R["headcount"] = m.at(hc, pe)
    R["opening"] = m.at(hc, ps - 1)
    R["growth"] = ratio(R["headcount"] - R["opening"], R["opening"])
    R["headcount_year_ago"] = m.at(hc, D.add_months(pe, -12))
    R["growth_yoy"] = ratio(R["headcount"] - R["headcount_year_ago"], R["headcount_year_ago"])
    R["avg_methods"] = [{"method": k, "label": v, "value": m.avg(hc, ps, pe, k)} for k, v in AVG_HC_METHODS.items()]
    R["avg_hc"] = m.avg(hc, ps, pe)
    R["avg_fte"] = m.avg(fte, ps, pe)
    R["fte"] = m.at(fte, pe)
    raw = m.raw

    def in_s(r):
        return not r["contingent"] and r["etype"] in st["scope_types"]
    hires_n = cnt(raw, lambda r: ps <= r["hire_date"] <= pe and in_s(r))
    rehires_n = cnt(raw, lambda r: ps <= r["hire_date"] <= pe and in_s(r) and finite(r["original_hire_date"])
                    and r["original_hire_date"] < r["hire_date"])
    exits_n = cnt(raw, lambda r: finite(r["termination_date"]) and ps <= r["termination_date"] <= pe and in_s(r))
    last_day = cnt(raw, lambda r: finite(r["termination_date"]) and r["termination_date"] == pe and in_s(r)) if st["term_date_employed"] else 0
    expected = R["opening"] + hires_n - exits_n + last_day
    R["movement"] = {"opening": R["opening"], "hires": hires_n, "rehires": rehires_n, "exits": exits_n,
                     "last_day_leavers": last_day, "closing": R["headcount"], "expected": expected,
                     "balanced": abs(expected - R["headcount"]) < 0.5, "difference": R["headcount"] - expected}
    dept_rows = []
    if m.has("job_history"):
        iv, segd = m.intervals("department"), m.segment_daily("department")
        stats = {v: [0, 0, 0, 0, 0] for v in segd}
        for j in range(len(iv["value"])):
            s = iv["spell"][j]
            r = sp[s]
            if not r["in_scope"]:
                continue
            x = stats.get(iv["value"][j])
            if x is None:
                continue
            a, b = iv["a"][j], iv["b"][j]
            if ps <= a <= pe:
                x[0 if a == r["hire_date"] else 1] += 1
            if ps - 1 <= b <= pe - 1 and b < r["e"]:
                x[2] += 1
            t = r["term"]
            if b == r["e"] and finite(t) and ps <= t <= pe:
                x[3] += 1
                if st["term_date_employed"] and t == pe:
                    x[4] += 1
        for v, arr in segd.items():
            op, cl = m.at(arr, ps - 1), m.at(arr, pe)
            h, tin, tout, ex, ld = stats[v]
            exp = op + h + tin - tout - ex + ld
            dept_rows.append({"department": v, "opening": op, "hires": h, "transfers_in": tin, "transfers_out": tout,
                              "exits": ex, "last_day_leavers": ld, "closing": cl, "balanced": abs(exp - cl) < 0.5})
    R["movement_by_department"] = dept_rows
    idx = m.active_idx(pe)
    comp = {}
    for dim, lab in COMPOSITION_DIMS:
        if dim in ("department", "location", "job_level", "tenure_band", "age_band"):
            vals = m.values_at(dim, idx, [pe] * len(idx))
        elif dim == "employment_type":
            vals = [sp[i]["etype"] for i in idx]
        elif dim == "contract":
            vals = ["Part-time" if m.is_part_time(sp[i]) else "Full-time" for i in idx]
        else:
            vals = [sp[i][dim] or "Unknown" for i in idx]
        if dim == "gender" and all(v == "Unknown" for v in vals):
            continue
        if dim == "age_band" and all(not finite(sp[i]["birth_date"]) for i in idx):
            continue
        counts = Counter(vals)
        tot = len(vals)
        order = ([b[0] for b in TENURE_BANDS] if dim == "tenure_band"
                 else [b[0] for b in AGE_BANDS] + ["Unknown"] if dim == "age_band" else None)
        if order:
            keys = [k for k in order if k in counts] + [k for k in counts if k not in order]
        else:
            keys = sorted(counts, key=lambda k: (-counts[k], str(k)))
        comp[dim] = {"label": lab, "total": tot, "rows": [{"value": k, "count": counts[k], "share": counts[k] / tot if tot else NAN,
                                                           "suppressed": suppress(counts[k], st["min_group"])} for k in keys]}
    R["composition"] = comp
    pt_f = cnt(idx, lambda i: sp[i]["pt_fte"])
    pt_c = cnt(idx, lambda i: sp[i]["pt_contract"])
    has_ch = any(r["contract_hours"] is not None for r in sp)
    has_f = any(finite(r["fte"]) for r in sp)
    disagree = cnt(idx, lambda i: bool(sp[i]["pt_fte"]) != bool(sp[i]["pt_contract"])) if has_ch and has_f else 0
    pt = pt_c if st["part_time_rule"] == "contract" else pt_f
    R["part_time"] = {"count": pt, "share": ratio(pt, len(idx)), "by_fte": pt_f, "by_contract": pt_c,
                      "disagree": disagree, "rule": st["part_time_rule"]}
    cont = m.daily([i for i, r in enumerate(sp) if r["contingent"]])
    allemp = m.daily([i for i, r in enumerate(sp) if not r["contingent"]])
    c_now, e_now = m.at(cont, pe), m.at(allemp, pe)
    ac, ae = m.avg(cont, ps, pe), m.avg(allemp, ps, pe)
    R["contingent"] = {"count": c_now, "employees": e_now, "share": ratio(c_now, c_now + e_now), "avg_share": ratio(ac, ac + ae)}
    R["org"] = org_structure(m, pe)
    ten = [(pe - sp[i]["svc"]) / D.YEAR for i in idx]
    R["tenure"] = {"mean": mean(ten), "median": median(ten),
                   "bands": [{"band": n, "count": cnt(ten, lambda t, lo=lo, hi=hi: lo <= t < hi)} for n, lo, hi in TENURE_BANDS]}
    ages = [(pe - sp[i]["birth_date"]) / D.YEAR for i in idx if finite(sp[i]["birth_date"])]
    if ages:
        bands = []
        for n, lo, hi in AGE_BANDS:
            c = cnt(ages, lambda a, lo=lo, hi=hi: lo <= a < hi)
            bands.append({"band": n, "count": c, "suppressed": suppress(c, st["min_group"])})
        R["age"] = {"mean": mean(ages), "median": median(ages), "known": len(ages), "unknown": len(idx) - len(ages), "bands": bands}
    else:
        R["age"] = None
    R["vacancy"] = None
    reqs = req_frame(m)
    if reqs:
        filled_by = Counter(f["req"] for f in fills_frame(m) if finite(f["accept"]) and f["accept"] <= pe)
        open_n = hold_n = 0
        by_dept: dict = {}
        for r in reqs:
            if not finite(r["start"]) or r["start"] > pe:
                continue
            closed = r["closed_date"] if finite(r["closed_date"]) else (
                r["filled_date"] if finite(r["filled_date"]) and r["openings_n"] <= 1 else NAN)
            if finite(closed) and closed <= pe:
                continue
            if r["status_n"] == "Cancelled" and not finite(r["closed_date"]):
                continue
            remaining = max(0, r["openings_n"] - filled_by.get(r["requisition_id"], 0))
            if not remaining:
                continue
            if r["status_n"] == "On hold":
                hold_n += remaining
                if not st["vacancy_include_hold"]:
                    continue
            open_n += remaining
            d = r["department"] or "Unknown"
            by_dept[d] = by_dept.get(d, 0) + remaining
        R["vacancy"] = {"open": open_n, "on_hold": hold_n, "rate": ratio(open_n, R["headcount"] + open_n),
                        "by_department": [{"department": k, "open": v} for k, v in
                                          stable_sort(list(by_dept.items()), lambda a, b: b[1] - a[1])]}
    R["plan"] = _plan(m, ps, pe, hc, fte)
    trend = []
    mi1 = D.month_index(pe)
    for mi in range(mi1 - 23, mi1 + 1):
        me = D.month_end(mi)
        if me < m.lo or D.month_start(mi) > m.hi:
            continue
        trend.append({"month": mi, "headcount": m.at(hc, me), "hires": len(m.hires(D.month_start(mi), me)),
                      "exits": len(m.exits(D.month_start(mi), me))})
    R["trend"] = trend
    R["_hc"] = hc
    return R


def _plan(m: Model, ps, pe, hc, fte):
    if not m.has("plan"):
        return None
    p = m.t("plan")
    use_fte = all(not finite(r["planned_headcount"]) for r in p) and any(finite(r["planned_fte"]) for r in p)
    col = "planned_fte" if use_fte else "planned_headcount"
    mi0, mi1 = D.month_index(ps), D.month_index(pe)
    p = [r for r in p if finite(r["month"]) and finite(r[col]) and mi0 <= r["month"] <= mi1]
    if not p:
        return None
    src = m.segment_daily("department", True, "fte_v" if use_fte else None)
    months = []
    for mi in sorted({r["month"] for r in p}):
        me = min(D.month_end(int(mi)), pe)
        rows = [r for r in p if r["month"] == mi]
        planned = total(r[col] for r in rows)
        if any(r["department"] is not None for r in rows):
            actual = sum(m.at(src[r["department"]], me) if r["department"] in src else 0 for r in rows)
        else:
            actual = m.at(fte if use_fte else hc, me)
        months.append({"month": int(mi), "planned": planned, "actual": actual, "variance": actual - planned,
                       "variance_pct": ratio(actual - planned, planned)})
    last_mi = int(max(r["month"] for r in p))
    me = min(D.month_end(last_mi), pe)
    by_dept = []
    for r in p:
        if r["month"] != last_mi or r["department"] is None:
            continue
        a = m.at(src[r["department"]], me) if r["department"] in src else 0
        by_dept.append({"department": r["department"], "planned": r[col], "actual": a, "variance": a - r[col],
                        "variance_pct": ratio(a - r[col], r[col])})
    return {"unit": "FTE" if use_fte else "heads", "months": months, "latest_month": last_mi,
            "by_department": stable_sort(by_dept, lambda a, b: a["variance"] - b["variance"])}


# ================================================================ turnover
def annualise(rate, months, how):
    if not finite(rate) or not months:
        return NAN
    if how == "compounded":
        return 1 if rate >= 1 else 1 - (1 - rate) ** (12 / months)
    return rate * 12 / months


def kaplan_meier(durations, events, max_months=36):
    ordr = sorted(range(len(durations)), key=lambda i: (durations[i], i))
    d = [durations[i] for i in ordr]
    e = [events[i] for i in ordr]
    n, times, surv = len(d), [0], [1.0]
    s, i = 1.0, 0
    while i < n:
        t, j, deaths = d[i], i, 0
        while j < n and d[j] == t:
            deaths += 1 if e[j] else 0
            j += 1
        at_risk = n - i
        if deaths:
            s *= 1 - deaths / at_risk
            times.append(t)
            surv.append(s)
        i = j
    darr = np.array(d, dtype=float)
    out, med = [], None
    for mth in range(max_months + 1):
        tt = mth * D.MONTH
        k = -1
        for q, tq in enumerate(times):
            if tq <= tt:
                k = q
        v = surv[max(k, 0)]
        out.append({"month": mth, "survival": v, "at_risk": int((darr >= tt).sum())})
        if med is None and v <= 0.5:
            med = mth
    return out, med


def rate_block(m: Model, ps, pe, avg_hc):
    st = m.st
    ex = m.exits(ps, pe)
    n, months = len(ex), D.months_between(ps, pe)
    rate = ratio(n, avg_hc)
    vol = cnt(ex, lambda r: r["exit_kind"] == "Voluntary")
    inv = cnt(ex, lambda r: r["exit_kind"] == "Involuntary")
    reg = cnt(ex, lambda r: r["exit_kind"] == "Voluntary" and r["regretted"] is True)
    reg_known = cnt(ex, lambda r: r["exit_kind"] == "Voluntary" and r["regretted"] is not None)
    how = st["annualisation"]
    return {"exits": n, "avg_hc": avg_hc, "months": months, "rate": rate, "annualised": annualise(rate, months, how),
            "annualised_simple": annualise(rate, months, "simple"), "annualised_compounded": annualise(rate, months, "compounded"),
            "voluntary": vol, "voluntary_rate": ratio(vol, avg_hc), "voluntary_annualised": annualise(ratio(vol, avg_hc), months, how),
            "involuntary": inv, "involuntary_rate": ratio(inv, avg_hc), "regretted": reg, "regretted_rate": ratio(reg, avg_hc),
            "regretted_share": ratio(reg, reg_known) if reg_known else NAN}


SEGMENT_DIMS = [("department", "Department"), ("location", "Location"), ("job_level", "Job level"),
                ("manager_id", "Manager (team)"), ("gender", "Gender"), ("employment_type", "Employment type"),
                ("tenure_band", "Tenure band"), ("age_band", "Age band")]


def turnover(m: Model, ps, pe, avg_hc, hc_arr):
    st, sp = m.st, m.sp
    R = rate_block(m, ps, pe, avg_hc)
    ex = m.exits(ps, pe)
    kinds = Counter(r["exit_kind"] for r in ex)
    R["by_type"] = [{"type": k, "exits": v, "rate": ratio(v, avg_hc)}
                    for k, v in stable_sort(list(kinds.items()), lambda a, b: b[1] - a[1])]
    R["excluded_exits"] = cnt(sp, lambda r: finite(r["term"]) and ps <= r["term"] <= pe and r["in_scope"]
                              and r["exit_kind"] in st["excluded_exit_types"])
    reasons: dict = {}
    for r in ex:
        k = r["termination_reason"] or "Not recorded"
        x = reasons.setdefault(k, {"reason": k, "exits": 0, "voluntary": 0})
        x["exits"] += 1
        x["voluntary"] += 1 if r["exit_kind"] == "Voluntary" else 0
    R["reasons"] = stable_sort(list(reasons.values()), lambda a, b: b["exits"] - a["exits"])[:10]
    trend = []
    mi1 = D.month_index(pe)
    for mi in range(mi1 - 23, mi1 + 1):
        a, b = D.month_start(mi), D.month_end(mi)
        if a - 1 < m.lo:
            continue
        av, n = m.avg(hc_arr, a, b), len(m.exits(a, b))
        r12a = D.month_start(mi - 11)
        roll = ratio(len(m.exits(r12a, b)), m.avg(hc_arr, r12a, b)) if r12a - 1 >= m.lo else NAN
        trend.append({"month": mi, "exits": n, "avg_hc": av, "rate": ratio(n, av), "rolling_12m": roll})
    R["trend"] = trend
    cohort = [r for r in sp if r["in_scope"] and r["hire_date"] <= ps - 1 and r["e"] >= ps - 1]
    kept = [r for r in cohort if r["e"] >= pe]
    R["retention"] = {"cohort": len(cohort), "retained": len(kept), "rate": ratio(len(kept), len(cohort))}
    stab = [r for r in cohort if (ps - 1 - r["svc"]) >= 365]
    stab_k = cnt(stab, lambda r: r["e"] >= pe)
    R["stability"] = {"cohort": len(stab), "retained": stab_k, "rate": ratio(stab_k, len(stab))}
    N = math.trunc(st["early_days"])
    pool = [r for r in sp if r["in_scope"] and r["etype"] != "Fixed-term"]
    q1 = D.quarter_index(pe)
    cohorts = []
    for q in range(q1 - 7, q1 + 1):
        a, b = D.quarter_start(q), D.quarter_end(q)
        h = [r for r in pool if a <= r["hire_date"] <= b]
        left = [r for r in h if finite(r["term"]) and (r["term"] - r["hire_date"] < N)
                and r["exit_kind"] not in st["excluded_exit_types"]]
        cohorts.append({"quarter": q, "hires": len(h), "left": len(left), "rate": ratio(len(left), len(h)), "mature": b + N <= pe})
    mat = [c for c in cohorts if c["mature"]][-4:]
    hm, lm = sum(c["hires"] for c in mat), sum(c["left"] for c in mat)
    R["early"] = {"days": N, "cohorts": cohorts, "hires": hm, "left": lm, "rate": ratio(lm, hm), "quarters": [c["quarter"] for c in mat]}
    seg, company_rate = {}, R["rate"]
    for dim, lab in SEGMENT_DIMS:
        if dim == "manager_id" and not (any(r["manager_id"] is not None for r in sp) or m.has("job_history")):
            continue
        if dim == "gender" and all(r["gender"] is None for r in sp):
            continue
        if dim == "age_band" and all(not finite(r["birth_date"]) for r in sp):
            continue
        segd = m.segment_daily(dim)
        vals = m.values_at(dim, [r["_i"] for r in ex], [min(r["term"], r["e"]) for r in ex])
        counts, why = Counter(), {}
        for k, v in enumerate(vals):
            counts[v] += 1
            rsn = ex[k]["termination_reason"]
            if rsn:
                w = why.setdefault(v, Counter())
                w[rsn] += 1
        transfers = Counter()
        if dim == "department" and st["dept_transfers_as_exits"] and m.has("job_history"):
            iv = m.intervals("department")
            for j in range(len(iv["value"])):
                s = iv["spell"][j]
                if sp[s]["in_scope"] and ps <= iv["b"][j] + 1 <= pe and iv["b"][j] < sp[s]["e"]:
                    transfers[iv["value"][j]] += 1
        rows = []
        for v, arr in segd.items():
            av = m.avg(arr, ps, pe)
            n = counts.get(v, 0) + transfers.get(v, 0)
            if av <= 0 and n == 0:
                continue
            r = ratio(n, av)
            top = sorted(why[v].items(), key=lambda x: (-x[1], x[0])) if v in why else []
            rows.append({"value": v, "exits": n, "transfers_out": transfers.get(v, 0), "avg_hc": av, "rate": r,
                         "top_reason": top[0][0] if top and not suppress(av, st["min_group"]) else None,
                         "top_reason_n": top[0][1] if top else 0,
                         "annualised": annualise(r, R["months"], st["annualisation"]),
                         "vs_company": ratio(r, company_rate) if finite(r) else NAN,
                         "suppressed": 0 < av < st["min_group"], "volatile": av < 20})
        if dim == "manager_id":
            rows = [r for r in rows if r["value"] != "Unknown"]
        band = dim in ("tenure_band", "age_band")
        rows = stable_sort(rows, lambda a, b: ((0 if band else -a["avg_hc"]) - (0 if band else -b["avg_hc"]))
                           or cmp_str(str(a["value"]), str(b["value"])))
        if band:
            order = [b[0] for b in (TENURE_BANDS if dim == "tenure_band" else AGE_BANDS)] + ["Unknown"]
            rows = sorted(rows, key=lambda r: order.index(r["value"]) if r["value"] in order else 99)
        seg[dim] = {"label": lab, "rows": rows}
    R["segments"] = seg
    ten = [(r["term"] - r["svc"]) / D.YEAR for r in ex]
    R["leaver_tenure"] = {"mean": mean(ten), "median": median(ten), "n": len(ten)}
    qtr = []
    for q in range(q1 - 7, q1 + 1):
        a, b = D.quarter_start(q), min(D.quarter_end(q), pe)
        tq = [(r["term"] - r["svc"]) / D.YEAR for r in m.exits(a, b)]
        qtr.append({"quarter": q, "exits": len(tq), "median_years": median(tq), "mean_years": mean(tq)})
    R["leaver_tenure"]["trend"] = qtr
    kp_idx = [i for i, r in enumerate(sp) if r["in_scope"] and r["etype"] != "Fixed-term"
              and pe - math.trunc(5 * D.YEAR) <= r["hire_date"] <= pe]

    def km_for(lst):
        dur, ev = [], []
        for i in lst:
            r = sp[i]
            if finite(r["term"]) and r["term"] <= pe:
                dur.append(r["term"] - r["hire_date"])
                ev.append(r["exit_kind"] not in st["excluded_exit_types"])
            else:
                dur.append(pe - r["hire_date"])
                ev.append(False)
        return kaplan_meier(dur, ev)
    curve, med = km_for(kp_idx)
    groups = []
    if kp_idx:
        dv = m.values_at("department", kp_idx, [sp[i]["hire_date"] for i in kp_idx])
        g: dict = {}
        for i, v in zip(kp_idx, dv):
            g.setdefault(v, []).append(i)
        for v in sorted_keys(g):
            lst = g[v]
            if len(lst) >= 20:
                c, md = km_for(lst)
                groups.append({"value": v, "hires": len(lst), "curve": c, "median_months": md,
                               "s12": c[12]["survival"] if len(c) > 12 else NAN})
        groups = stable_sort(groups, lambda a, b: a["s12"] - b["s12"])
    R["survival"] = {"hires": len(kp_idx), "curve": curve, "median_months": med, "s3": curve[3]["survival"],
                     "s12": curve[12]["survival"], "s24": curve[24]["survival"], "by_department": groups}
    return R


# ================================================================ recruitment
TERMINAL = re.compile(r"^(hired|rejected|withdrawn|declined|closed|archived|not selected)$", re.I)
TTF_BUCKETS = [("Under 15 days", 0, 15), ("15–29", 15, 30), ("30–44", 30, 45), ("45–59", 45, 60), ("60–89", 60, 90), ("90+", 90, 1e6)]


def summary(vals, how):
    v = [x for x in vals if finite(x)]
    return {"n": len(v), "value": stat(v, how), "median": median(v), "mean": mean(v)}


def start_from(a, s, use):
    return a if finite(a) else (s if use and finite(s) else NAN)


def offer_status(s, acc):
    s = (s or "").lower()
    if finite(acc) or "accept" in s:
        return "accepted"
    if re.search(r"declin|reject|withdr|turned down|lapsed|rescind", s):
        return "declined"
    return "pending"


def _desc_finite(key):
    return lambda a, b: (-a[key] if finite(a[key]) else 0) - (-b[key] if finite(b[key]) else 0)


def recruiting(m: Model, ps, pe):
    st = m.st
    reqs, fills = req_frame(m), fills_frame(m)
    if not reqs and not m.has("candidates"):
        return None
    how = st["stat"]
    R = {"definition": {"ttf_start": st["ttf_start"], "ttf_end": st["ttf_end"], "hold": st["hold_handling"], "stat": how}}

    def end_of(f):
        return f["accept"] if st["ttf_end"] == "offer_accepted" else f["start"]
    f = []
    for x in fills:
        e = end_of(x)
        if finite(e) and ps <= e <= pe:
            raw = e - x["req_start"]
            f.append({**x, "end": e, "raw": raw, "ttf": raw - x["hold"] if st["hold_handling"] == "subtract" else raw})
    ok = [x for x in f if finite(x["ttf"]) and x["ttf"] >= 0]
    R["ttf"] = summary([x["ttf"] for x in ok], how)
    R["ttf"].update(fills=len(f), missing_start=cnt(f, lambda x: not finite(x["ttf"])),
                    with_hold=cnt(f, lambda x: x["hold"] > 0), hold_days=total(x["hold"] for x in f if x["hold"] > 0))
    per_req = group_by(ok, lambda x: x["req"])
    R["ttf"]["multi_opening_reqs"] = cnt(per_req.values(), lambda g: len(g) > 1) if ok else 0
    gd = group_by(ok, lambda x: x["dept"])
    R["ttf"]["by_department"] = stable_sort([{"department": d, "fills": len(gd[d]), "value": stat([x["ttf"] for x in gd[d]], how),
                                              "median": median([x["ttf"] for x in gd[d]])} for d in sorted_keys(gd)], _desc_finite("value"))
    R["ttf"]["buckets"] = [{"bucket": n, "fills": cnt(ok, lambda x, lo=lo, hi=hi: lo <= x["ttf"] < hi)} for n, lo, hi in TTF_BUCKETS]
    R["ttf"]["longest"] = [{"requisition": r["req"], "department": r["dept"], "days": r["ttf"], "hold_days": r["hold"]}
                           for r in stable_sort(ok, lambda a, b: b["ttf"] - a["ttf"])[:10]]
    R["ttf"]["flagged_holds"] = ([{"requisition": r["req"], "department": r["dept"], "days": r["raw"], "hold_days": r["hold"]}
                                  for r in f if r["hold"] > 0] if st["hold_handling"] == "flag" else [])
    h = []
    for x in fills:
        if finite(x["accept"]) and ps <= x["accept"] <= pe:
            fr = start_from(x["applied"], x["sourced"], st["tth_use_sourced"])
            h.append({**x, "from": fr, "tth": x["accept"] - fr})
    hv = [x for x in h if finite(x["tth"]) and x["tth"] >= 0]
    R["tth"] = summary([x["tth"] for x in hv], how)
    R["tth"].update(hires=len(h), missing_applied=cnt(h, lambda x: not finite(x["from"])),
                    sourced_used=cnt(h, lambda x: not finite(x["applied"]) and finite(x["sourced"])) if st["tth_use_sourced"] else 0)
    gs = group_by(h, lambda x: x["source"])
    R["sources"] = stable_sort([{"source": s, "hires": len(gs[s]), "share": len(gs[s]) / len(h) if h else NAN,
                                 "tth": stat([x["tth"] for x in gs[s] if finite(x["tth"]) and x["tth"] >= 0], how)}
                                for s in sorted_keys(gs)], lambda a, b: b["hires"] - a["hires"])
    int_n = cnt(h, lambda x: x["internal"])
    R["internal_fill"] = {"fills": len(h), "internal": int_n if h else 0, "rate": ratio(int_n, len(h)) if h else NAN}
    R["tto"] = R["acceptance"] = R["tts"] = None
    if m.has("candidates"):
        c = m.t("candidates")
        off = [x for x in c if finite(x["offer_date"]) and ps <= x["offer_date"] <= pe]
        tto = [x["offer_date"] - start_from(x["applied_date"], x["sourced_date"], st["tth_use_sourced"]) for x in off]
        R["tto"] = summary([v for v in tto if finite(v) and v >= 0], how)
        R["tto"]["offers"] = len(off)
        status = [offer_status(x["offer_status"], x["offer_accepted_date"]) for x in off]
        acc, dec = status.count("accepted"), status.count("declined")
        R["acceptance"] = {"offers": len(off), "accepted": acc, "declined": dec, "pending": status.count("pending"),
                           "rate": ratio(acc, acc + dec)}
        stt = [x for x in c if finite(x["start_date"]) and finite(x["offer_accepted_date"]) and ps <= x["start_date"] <= pe]
        R["tts"] = summary([v for v in (x["start_date"] - x["offer_accepted_date"] for x in stt) if v >= 0], how)
        R["tts"]["starts"] = len(stt)
        if reqs:
            dmap = {r["requisition_id"]: r["department"] for r in reqs}
            g = group_by(stt, lambda x: dmap.get(x["requisition_id"]) or "Unknown")
            R["tts"]["by_department"] = stable_sort(
                [{"department": d, "starts": len(g[d]), "value": stat([x["start_date"] - x["offer_accepted_date"] for x in g[d]], how)}
                 for d in sorted_keys(g)], lambda a, b: b["value"] - a["value"])
    if reqs:
        opened = [r for r in reqs if finite(r["start"]) and ps <= r["start"] <= pe]
        cancelled = [r for r in reqs if r["status_n"] == "Cancelled" and finite(r["closed_date"]) and ps <= r["closed_date"] <= pe]
        cost_reqs = {x["req"] for x in f}
        rc = [r for r in reqs if r["requisition_id"] in cost_reqs and finite(r["recruiting_cost"])]
        rc_ids = {r["requisition_id"] for r in rc}
        nf = cnt(fills, lambda x: x["req"] in rc_ids)
        ct = total(r["recruiting_cost"] for r in rc)
        R["requisitions"] = {"opened": len(opened), "cancelled": len(cancelled), "filled": len(f),
                             "on_hold_now": cnt(reqs, lambda r: r["status_n"] == "On hold"),
                             "cost_per_hire": ratio(ct, nf) if rc else NAN, "cost_total": ct if rc else NAN}
    trend, mi1 = [], D.month_index(pe)
    fa = [{"end": end_of(x), "ttf": end_of(x) - x["req_start"] - (x["hold"] if st["hold_handling"] == "subtract" else 0)} for x in fills]
    for mi in range(mi1 - 11, mi1 + 1):
        g = [x for x in fa if finite(x["end"]) and D.month_start(mi) <= x["end"] <= D.month_end(mi) and finite(x["ttf"]) and x["ttf"] >= 0]
        trend.append({"month": mi, "fills": len(g), "value": stat([x["ttf"] for x in g], how)})
    R["ttf_trend"] = trend
    R["stages"] = R["funnel"] = None
    if m.has("stage_history"):
        sh = [{**r, "_i": i, "key": str(r["candidate_id"]) + "|" + ("" if r["requisition_id"] is None else str(r["requisition_id"]))}
              for i, r in enumerate(m.t("stage_history")) if r["candidate_id"] is not None and finite(r["entered_date"]) and r["stage"] is not None]
        sh.sort(key=lambda r: (r["key"], r["entered_date"], r["_i"]))
        for k, r in enumerate(sh):
            nxt = sh[k + 1]["entered_date"] if k + 1 < len(sh) and sh[k + 1]["key"] == r["key"] else NAN
            r["exit"] = r["exited_date"] if finite(r["exited_date"]) else nxt
            r["pos"] = sh[k - 1]["pos"] + 1 if k > 0 and sh[k - 1]["key"] == r["key"] else 0
            r["terminal"] = bool(TERMINAL.match(str(r["stage"]).strip()))
        gp = group_by(sh, lambda r: r["stage"])
        stages = [s for s, _ in stable_sort([(s, mean([r["pos"] for r in gp[s]])) for s in sorted_keys(gp)], lambda a, b: a[1] - b[1])]
        done = []
        for r in sh:
            if not r["terminal"] and finite(r["exit"]) and ps <= r["exit"] <= pe:
                d = r["exit"] - r["entered_date"]
                if d >= 0:
                    done.append({**r, "d": d})
        prog = [r for r in sh if not r["terminal"] and r["entered_date"] <= pe and (not finite(r["exit"]) or r["exit"] > pe)]
        rows = []
        for s in stages:
            if TERMINAL.match(str(s).strip()):
                continue
            g = [r["d"] for r in done if r["stage"] == s]
            p = [r for r in prog if r["stage"] == s]
            rows.append({"stage": s, "n": len(g), "mean": mean(g), "median": median(g), "value": stat(g, how),
                         "in_progress": len(p), "in_progress_age": median([pe - r["entered_date"] for r in p]) if p else NAN})
        bott = None
        for r in rows:
            if r["n"] >= 5 and finite(r["value"]) and (bott is None or r["value"] > bott["value"]):
                bott = r
        R["stages"] = {"rows": rows, "bottleneck": bott["stage"] if bott else None}
        if m.has("candidates"):
            apps = set()
            for x in m.t("candidates"):
                fr = start_from(x["applied_date"], x["sourced_date"], True)
                if finite(fr) and ps <= fr <= pe:
                    apps.add(x["candidate_id"])
        else:
            apps = {r["candidate_id"] for r in sh if r["pos"] == 0 and ps <= r["entered_date"] <= pe}
        reached: dict = {}
        for r in sh:
            if r["candidate_id"] in apps:
                reached.setdefault(r["stage"], set()).add(r["candidate_id"])
        fun = [{"stage": "Applications", "candidates": len(apps), "conversion": NAN}]
        prev = len(apps)
        for s in stages:
            n = len(reached.get(s, ()))
            if not n or (len(fun) == 1 and n == prev):
                continue
            fun.append({"stage": s, "candidates": n, "conversion": ratio(n, prev)})
            prev = n
        R["funnel"] = {"applications": len(apps), "rows": fun}
    R["productivity"] = _productivity(m, ps, pe, how)
    return R


def _productivity(m: Model, ps, pe, how):
    sp = m.sp
    if not any(finite(r["productive_date"]) for r in sp):
        return None
    p_idx = [i for i, r in enumerate(sp) if finite(r["productive_date"])]
    has_ramp = set(m.values_at("department", p_idx, [sp[i]["hire_date"] for i in p_idx]))
    pool_idx = [i for i, r in enumerate(sp) if r["in_scope"]]
    d0 = m.values_at("department", pool_idx, [sp[i]["hire_date"] for i in pool_idx])
    pool = [{**sp[i], "dept0": d, "ramp": sp[i]["productive_date"] - sp[i]["hire_date"]}
            for i, d in zip(pool_idx, d0) if d in has_ramp]
    reached = [r for r in pool if finite(r["productive_date"]) and ps <= r["productive_date"] <= pe]
    q1, cohorts = D.quarter_index(pe), []
    for q in range(q1 - 7, q1 + 1):
        a, b = D.quarter_start(q), D.quarter_end(q)
        g = [r for r in pool if a <= r["hire_date"] <= b]
        dg = [r for r in g if finite(r["productive_date"]) and r["productive_date"] <= pe]
        left = [r for r in g if not finite(r["productive_date"]) and finite(r["term"]) and r["term"] <= pe]
        cohorts.append({"quarter": q, "starts": len(g), "reached": len(dg), "left_before": len(left),
                        "ramping": len(g) - len(dg) - len(left), "median_days": median([r["ramp"] for r in dg])})
    gd = group_by(reached, lambda r: r["dept0"])
    out = summary([r["ramp"] for r in reached], how)
    out.update(departments=sorted(has_ramp, key=str), cohorts=cohorts,
               by_department=[{"department": d, "n": len(gd[d]), "value": stat([r["ramp"] for r in gd[d]], how)} for d in sorted_keys(gd)])
    return out


# ================================================================ absence & time
UNPLANNED_AUTO = re.compile(r"sick|\bill|illness|unauth|awol|no.?show|absent without|unexplained|injur", re.I)


def is_unplanned(m: Model, t) -> bool:
    if m.st["unplanned_types"] is not None:
        return t in m.st["unplanned_types"]
    return bool(t) and bool(UNPLANNED_AUTO.search(t))


class Workdays:
    def __init__(self, lo, hi, wds):
        self.lo, self.hi = int(lo), int(hi)
        n = self.hi - self.lo + 1
        wd = (np.arange(self.lo, self.hi + 1) + 3) % 7
        self.mask = np.isin(wd, list(wds)).astype(np.int64)
        self.cum = np.concatenate([[0], np.cumsum(self.mask)])
        assert len(self.mask) == n

    def count(self, a, b) -> int:
        a, b = max(math.trunc(a), self.lo), min(math.trunc(b), self.hi)
        if b < a:
            return 0
        return int(self.cum[b - self.lo + 1] - self.cum[a - self.lo])

    def is_work(self, d) -> bool:
        return self.lo <= d <= self.hi and bool(self.mask[d - self.lo])

    def add(self, start, n) -> int:
        d, k = math.trunc(start), 0
        while d <= self.hi:
            if self.is_work(d):
                k += 1
                if k >= n:
                    return d
            d += 1
        return self.hi


def _spell_lookup(m: Model):
    by: dict = {}
    for i, r in enumerate(m.sp):
        by.setdefault(r["employee_id"], []).append((r["hire_date"], r["e"], i, r["in_scope"]))
    return by


def _find_spell(by, eid, day):
    for h, e, i, sc in by.get(eid, ()):
        if h <= day <= e:
            return i, sc
    return None, False


def _prepare_absence(m: Model):
    a = [{**r, "_i": i} for i, r in enumerate(m.t("absence")) if r["employee_id"] is not None and finite(r["start_date"])]
    ends = [r["end_date"] for r in a if finite(r["end_date"])]
    starts = [r["start_date"] for r in a]
    lo = min(min(starts), m.lo) - 7
    hi = max(max(ends) if ends else max(starts), m.hi) + 400
    wd = Workdays(lo, hi, m.st["workdays"])
    for r in a:
        e = r["end_date"]
        if not finite(e):
            e = wd.add(r["start_date"], math.ceil(r["days"])) if finite(r["days"]) and r["days"] >= 1 else r["start_date"]
        e = max(e, r["start_date"])
        full = wd.count(r["start_date"], e)
        r["end"] = e
        r["total"] = r["days"] if finite(r["days"]) else (r["hours"] / m.st["hours_per_day"] if finite(r["hours"]) else full)
        r["full_wd"] = full
    by = _spell_lookup(m)
    for r in a:
        r["spell"], r["scope"] = _find_spell(by, r["employee_id"], r["start_date"])
        r["unplanned"] = is_unplanned(m, r["absence_type"])
    return a, wd


def _days_in(rows, wd, ps, pe):
    out = []
    for r in rows:
        if r["end"] < ps or r["start_date"] > pe:
            out.append(0)
            continue
        ov = wd.count(max(r["start_date"], ps), min(r["end"], pe))
        out.append(r["total"] * ov / r["full_wd"] if r["full_wd"] > 0 else (r["total"] if ps <= r["start_date"] <= pe else 0))
    return out


def _merge_spells(a, wd):
    u = sorted([r for r in a if r["unplanned"] and r["scope"]], key=lambda r: (r["employee_id"], r["start_date"]))
    spells, cur = [], None
    for r in u:
        if cur and cur["eid"] == r["employee_id"] and wd.count(cur["end"] + 1, r["start_date"] - 1) == 0:
            cur["end"] = max(cur["end"], r["end"])
            cur["total"] += r["total"]
            cur["rows"].append(r)
            continue
        cur = {"eid": r["employee_id"], "start": r["start_date"], "end": r["end"], "total": r["total"], "rows": [r]}
        spells.append(cur)
    return spells


def absence(m: Model, ps, pe, avg_hc, hc_arr):
    if not m.has("absence"):
        return None
    st = m.st
    a, wd = _prepare_absence(m)
    unknown = cnt(a, lambda r: r["spell"] is None)
    if unknown:
        m.issue("absence", f"{unknown} absence rows could not be matched to an employment record and were ignored.", "info")
    a = [r for r in a if r["scope"]]
    wdays = wd.count(ps, pe)
    for r, v in zip(a, _days_in(a, wd, ps, pe)):
        r["in_p"] = v
    un = [r for r in a if r["unplanned"]]
    lost = total(r["in_p"] for r in un)
    avail, months = avg_hc * wdays, D.months_between(ps, pe)
    spells = _merge_spells(a, wd)
    long_row = {id(r) for s in spells if s["total"] > st["long_term_days"] for r in s["rows"]}
    long_days = total(r["in_p"] for r in un if id(r) in long_row)
    started = [s for s in spells if ps <= s["start"] <= pe]
    min_s = min((r["start_date"] for r in a), default=None)
    max_e = max((r["end"] for r in a), default=None)
    R = {
        "unplanned_types": sorted({r["absence_type"] for r in a if r["unplanned"]}, key=str),
        "planned_types": sorted({r["absence_type"] for r in a if not r["unplanned"] and r["absence_type"]}, key=str),
        "days_lost": lost, "working_days": wdays, "available_days": avail, "rate": ratio(lost, avail),
        "days_per_employee": ratio(lost, avg_hc),
        "days_per_employee_annualised": ratio(lost, avg_hc) * 12 / months if avg_hc else NAN,
        "spells": len(started), "frequency": ratio(len(started), avg_hc),
        "frequency_annualised": ratio(len(started), avg_hc) * 12 / months if avg_hc else NAN,
        "long_term_days": long_days, "long_term_share": ratio(long_days, lost), "short_term_share": ratio(lost - long_days, lost),
        "threshold": st["long_term_days"], "people_absent": len({r["employee_id"] for r in un if r["in_p"] > 0}),
        "coverage": [min_s, max_e] if a else None,
    }
    gt = group_by(a, lambda r: r["absence_type"])
    R["by_type"] = stable_sort([{"type": t, "unplanned": bool(gt[t][0]["unplanned"]), "days": total(r["in_p"] for r in gt[t]),
                                 "records": cnt(gt[t], lambda r: r["in_p"] > 0)} for t in sorted_keys(gt) if t is not None],
                               lambda x, y: y["days"] - x["days"])
    segd = m.segment_daily("department")
    un_idx = [r for r in un if r["in_p"] > 0]
    depts = m.values_at("department", [r["spell"] for r in un_idx], [r["start_date"] for r in un_idx]) if un_idx else []
    dsum: dict = {}
    for d, r in zip(depts, un_idx):
        dsum[d] = dsum.get(d, 0) + r["in_p"]
    sp_dept = Counter(m.values_at("department", [s["rows"][0]["spell"]], [s["start"]])[0] for s in started)
    rows = []
    for d, arr in segd.items():
        av = m.avg(arr, ps, pe)
        if av <= 0:
            continue
        dd = dsum.get(d, 0)
        rows.append({"department": d, "avg_hc": av, "days": dd, "rate": ratio(dd, av * wdays), "days_per_employee": ratio(dd, av),
                     "spells": sp_dept.get(d, 0), "suppressed": suppress(av, st["min_group"])})
    R["by_department"] = stable_sort(rows, _desc_finite("rate"))
    wk = [0] * 7
    for s in started:
        wk[D.weekday(int(s["start"]))] += 1
    R["weekday"] = [{"day": D.WEEKDAYS[i], "spells": n, "share": ratio(n, len(started))} for i, n in enumerate(wk)]
    L = st["long_term_days"]
    keys = ["1 day", "2–3 days", "4–5 days", "6–10 days", f"11–{L} days", f"Over {L} days"]
    lens = {k: 0 for k in keys}
    for s in started:
        t = s["total"]
        k = keys[0] if t <= 1 else keys[1] if t <= 3 else keys[2] if t <= 5 else keys[3] if t <= 10 else keys[4] if t <= L else keys[5]
        lens[k] += 1
    R["spell_lengths"] = [{"band": k, "spells": v} for k, v in lens.items()]
    trend, mi1 = [], D.month_index(pe)
    first = min_s if a else pe
    for mi in range(mi1 - 23, mi1 + 1):
        x0, x1 = D.month_start(mi), D.month_end(mi)
        if x1 < first or x0 - 1 < m.lo:
            continue
        dm = total(_days_in(un, wd, x0, x1))
        av = m.avg(hc_arr, x0, x1)
        trend.append({"month": mi, "days": dm, "rate": ratio(dm, av * wd.count(x0, x1))})
    R["trend"] = trend
    return R


def time_attendance(m: Model, ps, pe):
    if not m.has("timesheets"):
        return None
    st, full = m.st, m.t("timesheets")
    t = [r for r in full if r["employee_id"] is not None and finite(r["date"]) and ps <= r["date"] <= pe]
    dts = [r["date"] for r in full if finite(r["date"])]
    cov = [min(dts), max(dts)] if full and dts else None
    if not t:
        return {"rows": 0, "coverage": cov}
    by = _spell_lookup(m)
    rows = []
    for r in t:
        i, sc = _find_spell(by, r["employee_id"], r["date"])
        if sc:
            rows.append({**r, "spell": i, "sc": sc})
    t = rows
    for r in t:
        r["worked"] = r["worked_hours"] if finite(r["worked_hours"]) else (
            (r["clock_out"] - r["clock_in"]) / 60 if finite(r["clock_out"]) and finite(r["clock_in"]) else NAN)
        r["sched_h"] = r["scheduled_hours"] if finite(r["scheduled_hours"]) else (
            (r["scheduled_end"] - r["scheduled_start"]) / 60 if finite(r["scheduled_end"]) and finite(r["scheduled_start"]) else NAN)
        r["ot"] = r["overtime_hours"] if finite(r["overtime_hours"]) else (
            max(0, r["worked"] - r["sched_h"]) if finite(r["worked"]) and finite(r["sched_h"]) else 0)
        r["week"] = math.floor((r["date"] + 3) / 7)
        r["fte"] = m.sp[r["spell"]]["fte_v"]
    for r, d in zip(t, m.values_at("department", [r["spell"] for r in t], [r["date"] for r in t])):
        r["dept"] = d

    def block(g):
        wk, pw_f = {}, {}
        for r in g:
            wk.setdefault(r["week"], set()).add(r["employee_id"])
            pw_f.setdefault((r["week"], r["employee_id"]), r["fte"])
        pw = sum(len(s) for s in wk.values())
        hours = total(r["worked"] for r in g)
        fte_weeks = total(pw_f.values())
        sched = total(r["sched_h"] for r in g)
        tard = [r for r in g if finite(r["scheduled_start"]) and finite(r["clock_in"])]
        late = cnt(tard, lambda r: r["clock_in"] > r["scheduled_start"] + st["grace_minutes"])
        sm = inl = 0
        for r in g:
            if finite(r["scheduled_start"]) and finite(r["scheduled_end"]) and finite(r["clock_in"]) and finite(r["clock_out"]):
                sm += max(0, r["scheduled_end"] - r["scheduled_start"])
                inl += max(0, min(r["clock_out"], r["scheduled_end"]) - max(r["clock_in"], r["scheduled_start"]))
        ot = total(r["ot"] for r in g)
        return {"shifts": len(g), "people": len({r["employee_id"] for r in g}), "hours": hours,
                "avg_weekly_hours": ratio(hours, pw), "hours_per_fte_week": ratio(hours, fte_weeks),
                "full_time_week": st["hours_per_day"] * len(st["workdays"]), "scheduled_hours": sched,
                "vs_schedule": ratio(hours - sched, sched), "overtime_hours": ot, "overtime_share": ratio(ot, hours),
                "scheduled_shifts": len(tard), "late": late, "tardiness": ratio(late, len(tard)), "adherence": ratio(inl, sm)}
    R = block(t)
    R.update(rows=len(t), grace_minutes=st["grace_minutes"], coverage=cov)
    gd = group_by(t, lambda r: r["dept"])
    R["by_department"] = stable_sort([{"department": d, **block(gd[d])} for d in sorted_keys(gd)], lambda a, b: b["shifts"] - a["shifts"])
    return R


# ================================================================ productivity & HR operations
HR_AUTO = re.compile(r"(^|\b)(hr|people|human resources|talent|people operations|people team)(\b|$)", re.I)


def finance(m: Model, ps, pe, avg_hc, avg_fte, ts_hours):
    if not m.has("finance"):
        return None
    st = m.st
    f = [r for r in m.t("finance") if finite(r["month"])]
    mi0, mi1 = D.month_index(ps), D.month_index(pe)
    p = [r for r in f if mi0 <= r["month"] <= mi1]
    if not p:
        return {"months": 0}

    def tot(c, fr=None):
        fr = p if fr is None else fr
        return total(r[c] for r in fr) if any(finite(r[c]) for r in fr) else NAN
    months = len({r["month"] for r in p})
    k = 12 / months
    rev, opex, prof = tot("revenue"), tot("operating_expenses"), tot("operating_profit")
    if not finite(prof) and finite(rev) and finite(opex):
        prof = rev - opex
    wfc, con = tot("workforce_cost"), tot("contractor_cost")
    wfc_all = wfc + (con if finite(con) else 0) if st["include_contractor_cost"] and finite(wfc) else wfc
    units, lcost, lhours = tot("units_produced"), tot("labour_cost"), tot("labour_hours")
    if not finite(lhours) and ts_hours:
        lhours = ts_hours
    va = rev - (opex - wfc_all) if finite(rev) and finite(opex) and finite(wfc_all) else NAN
    R = {"months": months, "annualise_factor": k, "revenue": rev, "operating_profit": prof, "operating_expenses": opex,
         "workforce_cost": wfc_all, "contractor_cost": con, "include_contractors": st["include_contractor_cost"], "avg_fte": avg_fte,
         "revenue_per_fte": ratio(rev, avg_fte) * k if finite(rev) else NAN,
         "profit_per_fte": ratio(prof, avg_fte) * k if finite(prof) else NAN,
         "hcroi": ratio(va, wfc_all) if finite(va) else NAN, "hcva": ratio(va, avg_fte) * k if finite(va) else NAN,
         "workforce_cost_ratio": ratio(wfc_all, opex) if finite(wfc_all) and finite(opex) else NAN,
         "labour_cost_per_unit": ratio(lcost, units) if finite(lcost) and finite(units) else NAN,
         "output_per_hour": ratio(units, lhours) if finite(units) and finite(lhours) else NAN, "hr_cost": tot("hr_cost")}
    R["hr_cost_per_employee"] = ratio(R["hr_cost"], avg_hc) * k if finite(R["hr_cost"]) else NAN
    R["hr_cost_ratio"] = ratio(R["hr_cost"], opex) if finite(R["hr_cost"]) and finite(opex) else NAN
    t12 = [r for r in f if mi1 - 12 < r["month"] <= mi1]
    R["t12_months"] = len({r["month"] for r in t12})
    idx = [i for i, r in enumerate(m.sp) if r["in_scope"]]
    fte_arr = m.daily(idx, [m.sp[i]["fte_v"] for i in idx])
    inc = st["include_contractor_cost"]
    if R["t12_months"] == 12:
        f12 = m.avg(fte_arr, D.month_start(mi1 - 11), D.month_end(mi1))
        r12, o12, w12, c12 = tot("revenue", t12), tot("operating_expenses", t12), tot("workforce_cost", t12), tot("contractor_cost", t12)
        w12a = w12 + (c12 if finite(c12) and inc else 0) if finite(w12) else NAN
        p12 = tot("operating_profit", t12)
        va12 = r12 - (o12 - w12a) if finite(r12) and finite(o12) and finite(w12a) else NAN
        R["t12"] = {"revenue_per_fte": ratio(r12, f12), "profit_per_fte": ratio(p12, f12), "hcroi": ratio(va12, w12a), "avg_fte": f12}
    trend = []
    for r in sorted(f, key=lambda r: r["month"]):
        if not (mi1 - 23 <= r["month"] <= mi1):
            continue
        mi = int(r["month"])
        af = m.avg(fte_arr, D.month_start(mi), D.month_end(mi))
        w = r["workforce_cost"] + (r["contractor_cost"] if finite(r["contractor_cost"]) and inc else 0) if finite(r["workforce_cost"]) else NAN
        v = r["revenue"] - (r["operating_expenses"] - w) if finite(r["revenue"]) and finite(r["operating_expenses"]) and finite(w) else NAN
        trend.append({"month": mi, "revenue": r["revenue"] if finite(r["revenue"]) else NAN,
                      "revenue_per_fte": ratio(r["revenue"], af) * 12 if finite(r["revenue"]) else NAN,
                      "hcroi": ratio(v, w) if finite(v) else NAN,
                      "workforce_cost_ratio": ratio(w, r["operating_expenses"]) if finite(w) else NAN})
    R["trend"] = trend
    return R


def hr_departments(m: Model, day):
    if m.st["hr_departments"] is not None:
        return list(m.st["hr_departments"])
    idx = m.active_idx(day, False)
    return sorted({d for d in m.values_at("department", idx, [day] * len(idx)) if HR_AUTO.search(str(d))}, key=str)


def hr_ops(m: Model, ps, pe, avg_hc, fin):
    st, R = m.st, {}
    idx = m.active_idx(pe, False)
    depts = m.values_at("department", idx, [pe] * len(idx))
    hr = hr_departments(m, pe)
    hr_f = tot_f = 0.0
    for i, d in zip(idx, depts):
        f = m.sp[i]["fte_v"]
        tot_f += f
        if d in hr:
            hr_f += f
    R["hr_ratio"] = {"departments": hr, "hr_fte": hr_f, "total_fte": tot_f, "per_100": ratio(hr_f, tot_f) * 100 if tot_f else NAN,
                     "employees_per_hr_fte": ratio(tot_f, hr_f)}
    if fin and finite(fin.get("hr_cost")):
        R["hr_cost_per_employee"] = fin["hr_cost_per_employee"]
        R["hr_cost_ratio"] = fin["hr_cost_ratio"]
    R["cases"] = None
    if m.has("hr_cases"):
        c = [{**r, "closed_day": math.floor(r["closed_at"] / 1440) if finite(r["closed_at"]) else NAN}
             for r in m.t("hr_cases") if finite(r["opened_at"])]
        closed = [r for r in c if finite(r["closed_at"]) and ps <= r["closed_day"] <= pe]
        for r in closed:
            r["hours"] = max(0, (r["closed_at"] - r["opened_at"]) / 60 - (r["waiting_hours"] if finite(r["waiting_hours"]) else 0))
        known = [r for r in closed if r["escalated"] is not None]
        not_esc = cnt(known, lambda r: r["escalated"] is not True)
        backlog = [r for r in c if math.floor(r["opened_at"] / 1440) <= pe and (not finite(r["closed_at"]) or r["closed_day"] > pe)]
        hours = [r["hours"] for r in closed]
        gc = group_by(closed, lambda r: "Uncategorised" if r["category"] is None else r["category"])
        R["cases"] = {"closed": len(closed), "opened": cnt(c, lambda r: ps <= math.floor(r["opened_at"] / 1440) <= pe),
                      "median_hours": median(hours), "median_days": median(hours) / 24 if hours else NAN,
                      "fcr": ratio(not_esc, len(known)) if known else NAN, "backlog": len(backlog),
                      "waiting_excluded": any(finite(r["waiting_hours"]) for r in closed),
                      "by_category": stable_sort([{"category": k or "Uncategorised", "closed": len(gc[k]),
                                                   "median_hours": median([r["hours"] for r in gc[k]]),
                                                   "escalated": cnt(gc[k], lambda r: r["escalated"] is True)} for k in sorted_keys(gc)],
                                                 lambda a, b: b["closed"] - a["closed"])}
    R["onboarding"] = None
    if m.has("onboarding"):
        o = [r for r in m.t("onboarding") if r["employee_id"] is not None]
        starts: dict = {}
        for r in m.sp:
            starts.setdefault(r["employee_id"], []).append(r["hire_date"])
        rows, go = [], group_by(o, lambda r: r["employee_id"])
        for e in sorted_keys(go):
            g, hs = go[e], starts.get(e)
            if not hs:
                continue
            dues = [r["due_date"] for r in g if finite(r["due_date"])]
            first_due = min(dues) if dues else None
            ref = first_due + 30 if first_due is not None else max(hs)
            cand = [h for h in hs if h <= ref + 1]
            h = max(cand) if cand else min(hs)
            due = [r["due_date"] if finite(r["due_date"]) else h + st["onboarding_days"] for r in g]
            comp = [r["completed_date"] for r in g]
            rows.append({"eid": e, "hire": h, "last_due": max(due), "tasks": len(g),
                         "on_time": sum(1 for c_, d_ in zip(comp, due) if finite(c_) and c_ <= d_),
                         "task_rows": [(r["task"], d_, c_) for r, d_, c_ in zip(g, due, comp)]})
        cohort = [r for r in rows if ps <= r["hire"] <= pe]
        mature = [r for r in cohort if r["last_due"] <= pe]
        done = [r for r in mature if r["on_time"] == r["tasks"]]
        tasks: dict = {}
        for r in mature:
            for t, d_, c_ in r["task_rows"]:
                k = t or "Task"
                x = tasks.setdefault(k, {"task": k, "due": 0, "on_time": 0})
                x["due"] += 1
                x["on_time"] += 1 if finite(c_) and c_ <= d_ else 0
        months = []
        for mi in range(D.month_index(ps), D.month_index(pe) + 1):
            g = [r for r in mature if D.month_start(mi) <= r["hire"] <= D.month_end(mi)]
            months.append({"month": mi, "hires": len(g), "rate": ratio(cnt(g, lambda r: r["on_time"] == r["tasks"]), len(g))})
        R["onboarding"] = {"hires": len(cohort), "mature": len(mature), "complete": len(done), "rate": ratio(len(done), len(mature)),
                           "tasks": [{**v, "rate": ratio(v["on_time"], v["due"])} for v in tasks.values()], "months": months}
    return R


# ================================================================ learning, performance, mobility, succession
def learning(m: Model, ps, pe, avg_hc):
    if not m.has("learning"):
        return None
    st = m.st
    L = [r for r in m.t("learning") if r["employee_id"] is not None and r["course_id"] is not None]
    months = D.months_between(ps, pe)
    done = [r for r in L if finite(r["completion_date"]) and ps <= r["completion_date"] <= pe]
    if not st["include_mandatory_hours"]:
        done = [r for r in done if not r["mandatory"]]
    hours = total(r["hours"] for r in done)
    R = {"hours": hours, "hours_per_employee": ratio(hours, avg_hc),
         "hours_per_employee_annualised": ratio(hours, avg_hc) * 12 / months if avg_hc else NAN,
         "completions": len(done), "include_mandatory": st["include_mandatory_hours"]}
    en = [r for r in L if finite(r["enrolment_date"]) and ps <= r["enrolment_date"] <= pe]
    allowed = [r["due_date"] if finite(r["due_date"]) else r["enrolment_date"] + st["completion_window_days"] for r in en]
    completed = [finite(r["completion_date"]) and r["completion_date"] <= pe for r in en]
    still_open = [not c and a > pe for c, a in zip(completed, allowed)]
    n_open = sum(still_open)
    eligible = len(en) - n_open
    n_done = sum(1 for c, s in zip(completed, still_open) if c and not s)
    on_time = sum(1 for c, r, a in zip(completed, en, allowed) if c and r["completion_date"] <= a)
    R["completion"] = {"enrolments": len(en), "still_open": n_open, "eligible": eligible, "completed": n_done,
                       "rate": ratio(n_done, eligible), "on_time_rate": ratio(on_time, eligible)}
    mand = [r for r in L if r["mandatory"] is True]
    idx = m.active_idx(pe)
    active_ids = {m.sp[i]["employee_id"] for i in idx}
    dept_of = dict(zip((m.sp[i]["employee_id"] for i in idx), m.values_at("department", idx, [pe] * len(idx))))
    req: dict = {}
    for r in mand:
        if r["employee_id"] not in active_ids or (finite(r["enrolment_date"]) and r["enrolment_date"] > pe):
            continue
        ok = finite(r["completion_date"]) and r["completion_date"] <= pe and (not finite(r["expiry_date"]) or r["expiry_date"] >= pe)
        key = (r["employee_id"], r["course_id"])
        req[key] = req.get(key, False) or ok
    people: dict = {}
    for (e, _), ok in req.items():
        people[e] = people.get(e, True) and ok
    names = {r["course_id"]: r["course_name"] for r in L}
    courses: dict = {}
    for (_, c), ok in req.items():
        x = courses.setdefault(c, {"course": names.get(c) or c, "required": 0, "valid": 0})
        x["required"] += 1
        x["valid"] += 1 if ok else 0
    by_dept: dict = {}
    for e, ok in people.items():
        d = dept_of.get(e) or "Unknown"
        x = by_dept.setdefault(d, {"department": d, "required": 0, "compliant": 0})
        x["required"] += 1
        x["compliant"] += 1 if ok else 0
    comp = sum(1 for v in people.values() if v)
    R["compliance"] = {"required": len(people), "compliant": comp, "rate": ratio(comp, len(people)),
                       "courses": stable_sort([{**v, "rate": ratio(v["valid"], v["required"])} for v in courses.values()],
                                              lambda a, b: a["rate"] - b["rate"]),
                       "by_department": stable_sort([{**v, "rate": ratio(v["compliant"], v["required"]),
                                                      "suppressed": suppress(v["required"], st["min_group"])} for v in by_dept.values()],
                                                    lambda a, b: a["rate"] - b["rate"])}
    in_en = en
    cost = total(r["cost"] for r in in_en)
    R["cost"] = cost
    R["cost_per_employee"] = ratio(cost, avg_hc) * 12 / months if avg_hc else NAN
    sc = [r["score"] for r in done if finite(r["score"])]
    R["avg_score"] = mean(sc) if sc else NAN
    gc = group_by(in_en, lambda r: r["course_id"])
    R["by_course"] = stable_sort([{"course": names.get(c) or c, "mandatory": any(r["mandatory"] is True for r in gc[c]),
                                   "enrolments": len(gc[c]),
                                   "completed": cnt(gc[c], lambda r: finite(r["completion_date"]) and r["completion_date"] <= pe),
                                   "hours": total(r["hours"] for r in gc[c] if finite(r["completion_date"]) and ps <= r["completion_date"] <= pe)}
                                  for c in sorted_keys(gc)], lambda a, b: b["enrolments"] - a["enrolments"])
    return R


RATING_WORDS = [(5, r"outstanding|exceptional|far exceed|significantly exceed|role model|top"), (4, r"exceed|strong|above"),
                (1, r"unsatisf|poor|does not meet|not meet|below expect|underperform"),
                (2, r"partial|some|development needed|needs improvement|inconsistent|below"),
                (3, r"meet|solid|achiev|good|successful|fully")]


def rating_value(v) -> float:
    if v is None:
        return NAN
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    s = str(v).strip()
    mm = re.match(r"^\s*(\d+(?:\.\d+)?)", s)
    if mm:
        return float(mm.group(1))
    low = s.lower()
    for val, rx in RATING_WORDS:
        if re.search(rx, low):
            return val
    return NAN


def potential_band(v):
    if v is None:
        return None
    s = str(v).strip().lower()
    if re.match(r"^\d", s):
        x = float(re.match(r"^(\d+(?:\.\d+)?)", s).group(1))
        return "Low" if x <= 1 else "Medium" if x <= 2 else "High"
    if re.search(r"high|strong|ready", s):
        return "High"
    if re.search(r"med|moderate|growth|some", s):
        return "Medium"
    if re.search(r"low|limited|well placed|placed", s):
        return "Low"
    return None


def cycles(m: Model):
    if not m.has("performance"):
        return []
    cs = {r["review_cycle"] for r in m.t("performance") if r["review_cycle"] is not None}
    return sorted(cs, key=lambda c: (re.sub(r"\D", "", str(c)) or "0", str(c)))


def pip_outcome(o) -> str:
    s = (o or "").lower()
    if re.search(r"unsuccess|fail|not success|exit|terminat|dismiss|left", s):
        return "Unsuccessful"
    if re.search(r"success|pass|complete|improved|met", s):
        return "Successful"
    if "extend" in s:
        return "Extended"
    return "Ongoing"


def performance(m: Model, ps, pe, avg_hc, cycle):
    if not m.has("performance"):
        return None
    st, allc = m.st, cycles(m)
    if not allc:
        return None
    cycle = cycle if cycle in allc else allc[-1]
    P = [{**r, "r": rating_value(r["final_rating"]), "p": rating_value(r["proposed_rating"])}
         for r in m.t("performance") if r["review_cycle"] == cycle]
    rated = [r for r in P if finite(r["r"])]
    scale = sorted({r["r"] for r in rated})
    top = scale[-1] if scale else NAN
    if st["high_rating"] is not None:
        hi = st["high_rating"]
    elif finite(top) and top >= 5:
        hi = scale[-2] if len(scale) >= 2 else top
    else:
        hi = top
    R = {"cycle": cycle, "cycles": allc, "rated": len(rated), "scale_max": top, "high_threshold": hi}
    R["distribution"] = [{"rating": x, "count": cnt(rated, lambda r, x=x: r["r"] == x),
                          "share": ratio(cnt(rated, lambda r, x=x: r["r"] == x), len(rated))} for x in scale]
    R["mean_rating"] = mean([r["r"] for r in rated])
    hp = cnt(rated, lambda r: r["r"] >= hi) if finite(hi) else 0
    R["high_performers"] = {"count": hp, "rate": ratio(hp, len(rated))}
    due = [r for r in P if finite(r["review_due_date"])]
    on_time = cnt(due, lambda r: finite(r["review_completed_date"]) and r["review_completed_date"] <= r["review_due_date"])
    late = cnt(due, lambda r: finite(r["review_completed_date"]) and r["review_completed_date"] > r["review_due_date"])
    R["completion"] = {"due": len(due), "on_time": on_time, "late": late, "missing": len(due) - on_time - late, "rate": ratio(on_time, len(due))}
    g = [r for r in P if finite(r["goals_set"]) and finite(r["goals_met"]) and r["goals_set"] > 0]
    gs, gm = total(r["goals_set"] for r in g), total(r["goals_met"] for r in g)
    R["goals"] = {"set": gs, "met": gm, "rate": ratio(gm, gs), "reviews": len(g)}
    lowcut, highcut = (top * 0.4, top * 0.8) if finite(top) and top >= 3 else (1, 2)

    def pband(x):
        return "Low" if x <= lowcut else ("High" if x >= highcut else "Medium")
    nb = [{"pb": pband(r["r"]), "pot": potential_band(r["potential"])} for r in rated]
    nb = [x for x in nb if x["pot"] is not None]
    grid = []
    for pot in ("High", "Medium", "Low"):
        for pb in ("Low", "Medium", "High"):
            n = cnt(nb, lambda r: r["pot"] == pot and r["pb"] == pb)
            grid.append({"potential": pot, "performance": pb, "count": n, "share": ratio(n, len(nb))})
    R["ninebox"] = {"assessed": len(nb), "grid": grid} if nb else None
    cal = [r for r in P if finite(r["r"]) and finite(r["p"])]
    if cal:
        diff = [r["r"] - r["p"] for r in cal]
        ch = cnt(diff, lambda d: d != 0)
        R["calibration"] = {"reviews": len(cal), "changed": ch, "rate": ratio(ch, len(cal)), "up": cnt(diff, lambda d: d > 0),
                            "down": cnt(diff, lambda d: d < 0), "net_shift": mean(diff)}
    else:
        R["calibration"] = None
    rows = []
    if any(r["manager_id"] is not None for r in P):
        org = R["mean_rating"]
        gm2 = group_by(rated, lambda r: "Unknown" if r["manager_id"] is None else r["manager_id"])
        for k in sorted_keys(gm2):
            if k == "Unknown":
                continue
            gg = gm2[k]
            n, mu = len(gg), mean([r["r"] for r in gg])
            dev = mu - org
            rows.append({"manager": k, "ratings": n, "mean": mu, "deviation": dev, "enough": n >= st["min_group"],
                         "flag": n >= st["min_group"] and abs(dev) >= 0.5})
        rows = stable_sort(rows, lambda a, b: (-abs(a["deviation"]) if a["enough"] else 0) - (-abs(b["deviation"]) if b["enough"] else 0))
    R["managers"] = {"rows": rows, "flagged": cnt(rows, lambda r: r["flag"]), "min_ratings": st["min_group"]}
    dues = [r["review_due_date"] for r in P if finite(r["review_due_date"])]
    due_day = max(dues) if dues else pe
    lookup: dict = {}
    for i, r in enumerate(m.sp):
        lookup.setdefault(r["employee_id"], []).append((r["hire_date"], r["e"], i))
    sp_idx = []
    for r in rated:
        c = lookup.get(r["employee_id"], [])
        pick = None
        for h, _, ix in c:
            if h <= due_day:
                pick = ix
        sp_idx.append(pick if pick is not None else (c[-1][2] if c else None))
    known = [k for k, s in enumerate(sp_idx) if s is not None]
    vals = m.values_at("department", [sp_idx[k] for k in known], [due_day] * len(known))
    depts = ["Unknown"] * len(rated)
    for k, v in zip(known, vals):
        depts[k] = v
    gdp = group_by([{"r": r["r"], "dept": d} for r, d in zip(rated, depts)], lambda x: x["dept"])
    R["by_department"] = stable_sort([{"department": k, "rated": len(gdp[k]), "mean": mean([x["r"] for x in gdp[k]]),
                                       "high_share": ratio(cnt(gdp[k], lambda x: x["r"] >= hi), len(gdp[k])),
                                       "suppressed": suppress(len(gdp[k]), st["min_group"])} for k in sorted_keys(gdp)],
                                     lambda a, b: b["rated"] - a["rated"])
    R["pips"] = None
    if m.has("pips"):
        pp = [{**r, "o": pip_outcome(r["outcome"])} for r in m.t("pips")]
        started = [r for r in pp if finite(r["start_date"]) and ps <= r["start_date"] <= pe]
        closed = [r for r in pp if finite(r["end_date"]) and ps <= r["end_date"] <= pe and r["o"] in ("Successful", "Unsuccessful")]
        succ = cnt(closed, lambda r: r["o"] == "Successful")
        R["pips"] = {"started": len(started), "rate": ratio(len(started), avg_hc), "closed": len(closed), "successful": succ,
                     "success_rate": ratio(succ, len(closed)),
                     "open": cnt(pp, lambda r: finite(r["start_date"]) and r["start_date"] <= pe)
                     - cnt(pp, lambda r: finite(r["end_date"]) and r["end_date"] <= pe)}
    return R


ADMIN = re.compile(r"reorg|restructur|admin|system|data|correction|recod|renam|realign|mass|migration", re.I)


def mobility(m: Model, ps, pe, avg_hc, internal_fill):
    if not m.has("job_history"):
        return {"internal_fill": internal_fill, "events": None} if internal_fill else None
    st, sp, H, events = m.st, m.sp, m.hist, []
    for i, r in enumerate(sp):
        if not r["in_scope"]:
            continue
        g = H.get(r["employee_id"])
        if not g:
            continue
        h0, e = r["hire_date"], r["e"]
        prev, level_start = None, h0
        for k in range(g["n"]):
            day = g["effective_from"][k]
            if not (h0 <= day <= e):
                continue
            x = {c: g[c][k] for c in ("job_level", "job_code", "job_title", "department", "change_reason")}
            if not prev:
                prev = x
                continue
            lv0, lv1 = level_rank(prev["job_level"]), level_rank(x["job_level"])
            reason = x["change_reason"] or ""
            up = finite(lv0) and finite(lv1) and lv1 > lv0
            down = finite(lv0) and finite(lv1) and lv1 < lv0
            role_change = any(x[c] is not None and (x[c] or "") != (prev[c] or "") for c in ("job_code", "job_title", "department"))
            if ADMIN.search(reason):
                kind = "Administrative"
            elif ((st["promotion_rule"] in ("reason", "either") and re.search(r"promot", reason, re.I) and not re.search(r"demot", reason, re.I))
                  or (st["promotion_rule"] in ("level", "either") and up)):
                kind = "Promotion"
            elif down or re.search(r"demot", reason, re.I):
                kind = "Demotion"
            elif role_change or re.search(r"lateral|transfer|move|secondment", reason, re.I):
                kind = "Lateral"
            else:
                kind = None
            yil = (day - level_start) / D.YEAR if kind == "Promotion" else NAN
            if (x["job_level"] or "") != (prev["job_level"] or ""):
                level_start = day
            if kind and ps <= day <= pe:
                dept = x["department"] or prev["department"] or "Unknown"
                events.append({"eid": r["employee_id"], "spell": i, "day": day, "kind": kind, "from_level": prev["job_level"],
                               "to_level": x["job_level"], "department": dept, "dept_change": dept != (prev["department"] or "Unknown"),
                               "years_in_level": yil})
            prev = {**prev, **{c: v for c, v in x.items() if v is not None}}
    real = [e for e in events if e["kind"] != "Administrative"]
    promos = [e for e in real if e["kind"] == "Promotion"]
    lat = [e for e in real if e["kind"] == "Lateral"]
    movers, ppl = {e["eid"] for e in real}, {e["eid"] for e in promos}
    R = {"events": len(real), "administrative": cnt(events, lambda e: e["kind"] == "Administrative"), "promotions": len(promos),
         "people_promoted": len(ppl), "promotion_rate": ratio(len(promos), avg_hc), "promotion_people_rate": ratio(len(ppl), avg_hc),
         "lateral": len(lat), "lateral_rate": ratio(len(lat), avg_hc), "transfers": cnt(lat, lambda e: e["dept_change"]),
         "demotions": cnt(real, lambda e: e["kind"] == "Demotion"), "movers": len(movers), "mobility_rate": ratio(len(movers), avg_hc),
         "time_to_promotion": {"median": median([e["years_in_level"] for e in promos]), "mean": mean([e["years_in_level"] for e in promos]),
                               "n": cnt(promos, lambda e: finite(e["years_in_level"]))},
         "promotion_rule": st["promotion_rule"], "internal_fill": internal_fill}
    trans: dict = {}
    for e in promos:
        k = f"{e['from_level']} → {e['to_level']}".replace("None", "null")
        x = trans.setdefault(k, {"move": k, "promotions": 0, "years": []})
        x["promotions"] += 1
        x["years"].append(e["years_in_level"])
    R["by_level"] = sorted([{"move": v["move"], "promotions": v["promotions"], "median_years": median(v["years"])} for v in trans.values()],
                           key=lambda x: x["move"])
    by = []
    for d, arr in m.segment_daily("department").items():
        av = m.avg(arr, ps, pe)
        if av <= 0:
            continue
        p = cnt(promos, lambda e: e["department"] == d)
        by.append({"department": d, "avg_hc": av, "promotions": p, "rate": ratio(p, av),
                   "moves": cnt(real, lambda e: e["department"] == d), "suppressed": suppress(av, st["min_group"])})
    R["by_department"] = stable_sort(by, lambda a, b: b["avg_hc"] - a["avg_hc"])
    return R


def succession(m: Model, pe):
    if not m.has("succession"):
        return None
    s = [r for r in m.t("succession") if r["role_id"] is not None]
    has_flag = any(r["critical"] is not None for r in s)
    crit = [r for r in s if r["critical"] is True] if has_flag else s
    active = {m.sp[i]["employee_id"] for i in m.active_idx(pe, False)}

    def band(v):
        t = (v or "").lower()
        if not t:
            return None
        if re.search(r"now|immediate|ready$|^0", t):
            return "Ready now"
        if re.search(r"3|4|5|long|\+|later", t):
            return "3+ years"
        return "1–2 years"
    rank = {"Ready now": 0, "1–2 years": 1, "3+ years": 2}
    roles, left = {}, 0
    for r in crit:
        x = roles.setdefault(r["role_id"], {"role": r["role_name"] or r["role_id"], "best": None, "successors": 0})
        b = band(r["readiness"])
        if r["successor_id"] and b:
            if r["successor_id"] not in active:
                left += 1
                continue
            x["successors"] += 1
            if x["best"] is None or rank[b] < rank[x["best"]]:
                x["best"] = b
    n, vals = len(roles), list(roles.values())
    dist = [(k, cnt(vals, lambda v, k=k: v["best"] == k)) for k in ("Ready now", "1–2 years", "3+ years")]
    dist.append(("No successor", cnt(vals, lambda v: v["best"] is None)))
    return {"critical_roles": n, "coverage": ratio(dist[0][1], n), "any_successor": ratio(n - dist[3][1], n),
            "distribution": [{"band": k, "roles": v, "share": ratio(v, n)} for k, v in dist], "successors_left": left,
            "roles": sorted(vals, key=lambda v: (9 if v["best"] is None else rank[v["best"]], str(v["role"]))), "all_critical": not has_flag}


# ================================================================ report
def period(m: Model, ps, pe, cycle):
    W = workforce(m, ps, pe)
    hc = W.pop("_hc")
    avg_hc = W["avg_hc"]
    T = turnover(m, ps, pe, avg_hc, hc)
    Rc = recruiting(m, ps, pe)
    A = absence(m, ps, pe, avg_hc, hc)
    TA = time_attendance(m, ps, pe)
    F = finance(m, ps, pe, avg_hc, W["avg_fte"], TA["hours"] if TA and TA["rows"] else None)
    H = hr_ops(m, ps, pe, avg_hc, F)
    L = learning(m, ps, pe, avg_hc)
    P = performance(m, ps, pe, avg_hc, cycle)
    Mo = mobility(m, ps, pe, avg_hc, Rc["internal_fill"] if Rc else None)
    S = succession(m, pe)
    return {"workforce": W, "turnover": T, "recruiting": Rc, "absence": A, "time": TA, "finance": F, "hrops": H,
            "learning": L, "performance": P, "mobility": Mo, "succession": S}


def definitions(st):
    mgr = {"flag": "People flagged as managers", "reports": "Anyone with at least one direct report",
           "flag_or_reports": "Flagged as a manager or has direct reports",
           "levels": "Job levels " + ", ".join(st["manager_levels"] or [])}[st["manager_rule"]]
    if st["force_managers"]:
        mgr += f"; {len(st['force_managers'])} forced to manager"
    if st["force_ics"]:
        mgr += f"; {len(st['force_ics'])} forced to individual contributor"
    return [
        ("Population", f"{', '.join(st['scope_types'])} employees. Contractors are excluded from rates and shown as the contingent ratio."),
        ("Employed on termination date", "Yes: the last working day counts as employed." if st["term_date_employed"]
         else "No: people leave headcount on their termination date."),
        ("Average headcount", AVG_HC_METHODS[st["avg_hc_method"]]),
        ("Annualisation", "Simple: period rate × 12 ÷ months" if st["annualisation"] == "simple"
         else "Compounded: 1 − (1 − period rate)^(12 ÷ months)"),
        ("Exit types excluded", ", ".join(st["excluded_exit_types"]) or "Nothing excluded"),
        ("Time to fill", f"{TTF_STARTS[st['ttf_start']]} → {TTF_ENDS[st['ttf_end']]}; hold time "
         f"{'subtracted' if st['hold_handling'] == 'subtract' else 'flagged, not subtracted'}; {st['stat']}."),
        ("Time to hire", "Applied → offer accepted" + ("; sourced date used when there is no applied date." if st["tth_use_sourced"]
                                                       else "; candidates without an applied date are left out.")),
        ("Managers", mgr),
        ("Part-time", "FTE below 1.0" if st["part_time_rule"] == "fte" else "Contract hours field says part-time"),
        ("Tenure", "From original or adjusted service date (rehires keep their service)" if st["tenure_from"] == "original"
         else "From latest hire date (tenure restarts on rehire)"),
        ("Early turnover", f"Left within {st['early_days']} days of starting; fixed-term hires excluded; only mature cohorts reported."),
        ("Absence", f"Unplanned types only; spells over {st['long_term_days']} working days are long-term; working days "
         + ", ".join(D.WEEKDAYS[d] for d in st["workdays"]) + "."),
        ("Punctuality", f"Late if clocked in more than {st['grace_minutes']} minutes after scheduled start."),
        ("Privacy", f"Groups smaller than {st['min_group']} people are suppressed."),
    ]


def run(ds: Dataset, settings: dict | None = None, cycle=None) -> dict:
    from .insights import insights
    st = {**default_settings(), **(settings or {})}
    if not ds.has("employees"):
        raise ValueError("An employees table is required. Upload a file with at least employee ID and hire date.")
    m = Model(ds, st)
    cur = period(m, m.ps, m.pe, cycle)
    prior = period(m, m.pps, m.ppe, None) if m.pps - 1 >= m.lo else None
    quality = list(m.issues)
    org = cur["workforce"]["org"]
    if org["orphans"]:
        quality.append({"area": "employees", "level": "warn", "text": f"{org['orphans']} people report to a manager ID that is not an active employee (e.g. {', '.join(org['orphan_ids'][:3])})."})
    if org["in_cycle"]:
        quality.append({"area": "employees", "level": "warn", "text": f"{org['in_cycle']} people sit in a reporting loop (manager chain points back to itself), e.g. {', '.join(org['cycle_ids'][:3])}."})
    mv = cur["workforce"]["movement"]
    if not mv["balanced"]:
        quality.append({"area": "employees", "level": "warn", "text": f"Headcount movement does not balance by {'+' if mv['difference'] > 0 else ''}{round(mv['difference'])}: check for duplicate records or wrong effective dates."})
    unb = [r["department"] for r in cur["workforce"]["movement_by_department"] if not r["balanced"]]
    if unb:
        quality.append({"area": "job_history", "level": "warn", "text": f"Department movement does not balance for {', '.join(unb[:4])}."})
    if ds.has("candidates") and ds.has("requisitions"):
        known = {r["requisition_id"] for r in ds.tables["requisitions"]}
        miss = cnt(ds.tables["candidates"], lambda r: r["requisition_id"] and r["requisition_id"] not in known)
        if miss:
            quality.append({"area": "candidates", "level": "info", "text": f"{miss} candidates reference a requisition that is not in the requisitions table."})
    if ds.has("stage_history"):
        bad = cnt(ds.tables["stage_history"], lambda r: r["exited_date"] < r["entered_date"])
        if bad:
            quality.append({"area": "stage_history", "level": "warn", "text": f"{bad} stage rows exit before they were entered; they are ignored."})
    if ds.has("timesheets"):
        bad = cnt(ds.tables["timesheets"], lambda r: r["clock_out"] < r["clock_in"])
        if bad:
            quality.append({"area": "timesheets", "level": "warn", "text": f"{bad} timesheet rows clock out before clocking in."})
    meta = {"ps": m.ps, "pe": m.pe, "pps": m.pps, "ppe": m.ppe, "months": m.months, "data_end": m.data_end,
            "period_label": D.range_label(m.ps, m.pe), "prior_label": D.range_label(m.pps, m.ppe),
            "tables": {k: len(v) for k, v in ds.tables.items()}, "label": ds.label, "definitions": definitions(st)}
    out = {"meta": meta, **cur, "prior": prior, "quality": quality}
    out["insights"] = insights(out, st)
    return out
