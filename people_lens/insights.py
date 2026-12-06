"""Number formatting and the ranked, plain-English insights shown on every page."""
from __future__ import annotations

import re

from . import dates as D
from .dates import is_num as ok

TONES = {"good": "Positive", "warn": "Watch", "bad": "Risk", "info": "Note"}


# ------------------------------------------------------------------ formatting
def fixed(x, dp) -> str:
    return f"{x:.{dp}f}"


def commas(s: str) -> str:
    neg = s.startswith("-")
    if neg:
        s = s[1:]
    i, _, f = s.partition(".")
    w = re.sub(r"\B(?=(\d{3})+(?!\d))", ",", i)
    return ("-" if neg else "") + w + ("." + f if f else "")


def num(v, dp=0) -> str:
    if not ok(v):
        return "—"
    if abs(v) >= 1e6:
        return fixed(v / 1e6, 2) + "M"
    if abs(v) >= 1e4 and dp == 0:
        return fixed(v / 1e3, 1) + "K"
    return commas(fixed(v, dp)).replace("-", "−")


def pct(v, dp=1, signed=False) -> str:
    if not ok(v):
        return "—"
    s = fixed(abs(v) * 100, dp) + "%"
    if signed:
        return ("+" if v > 0 else "−" if v < 0 else "±") + s
    return ("−" if v < 0 else "") + s


def pp(v, dp=1) -> str:
    if not ok(v):
        return "—"
    x = v * 100
    return f"{'+' if x > 0 else '−' if x < 0 else '±'}{fixed(abs(x), dp)} pts"


def money(v, sym="£", full=False) -> str:
    if not ok(v):
        return "—"
    a = abs(v)
    if full:
        s = commas(fixed(a, 0))
    elif a >= 1e9:
        s = fixed(a / 1e9, 2) + "B"
    elif a >= 1e6:
        s = fixed(a / 1e6, 2) + "M"
    elif a >= 1e4:
        s = fixed(a / 1e3, 1) + "K"
    else:
        s = commas(fixed(a, 0))
    return ("−" if v < 0 else "") + sym + s


def days(v, dp=0) -> str:
    if not ok(v):
        return "—"
    s = fixed(v, dp or 0)
    return f"{s} day" + ("" if s == "1" else "s")


def years(v) -> str:
    return f"{fixed(v, 1)} yrs" if ok(v) else "—"


def g(d, *path):
    for k in path:
        if d is None:
            return None
        d = d.get(k) if isinstance(d, dict) else None
    return d


def _max_by(arr, f):
    b = None
    for x in arr:
        if b is None or f(x) > f(b):
            b = x
    return b


def _min_by(arr, f):
    b = None
    for x in arr:
        if b is None or f(x) < f(b):
            b = x
    return b


# ------------------------------------------------------------------ insights
def insights(R: dict, st: dict) -> list[dict]:
    out = []
    P, per, prior_label = R["prior"], R["meta"]["period_label"], R["meta"]["prior_label"]

    def add(tone, area, score, metric, title, body, action, tab):
        out.append({"tone": tone, "area": area, "score": float(score), "metric": metric, "title": title, "body": body,
                    "action": action, "tab": tab})
    W, T = R["workforce"], R["turnover"]
    # turnover
    rate, prev = T["annualised"], g(P, "turnover", "annualised")
    if ok(rate):
        d = rate - prev if ok(prev) else None
        tone = "bad" if d is not None and d >= 0.02 else "good" if d is not None and d <= -0.02 else "info"
        if d is not None:
            trend = (f"up {pp(d)[1:]} on {prior_label}" if d > 0 else f"down {pp(d)[1:]} on {prior_label}" if d < 0
                     else "level with the prior period")
        else:
            trend = ""
        add(tone, "Turnover", 96 if tone != "info" else 84, pct(rate), f"Annualised turnover is {pct(rate)}" + (f", {trend}" if trend else ""),
            f"{T['exits']} people left in {per} against an average headcount of {num(T['avg_hc'])}. {T['voluntary']} were voluntary "
            f"({pct(T['voluntary_annualised'])} annualised)" + (f", and {pct(T['regretted_share'], 0)} of voluntary leavers were regretted."
                                                               if ok(T["regretted_share"]) else "."),
            "Start with the teams and tenure bands with the highest rates below; most turnover is concentrated." if tone != "good"
            else "Keep doing what changed; check the hotspots below have improved too.", "turnover")
    seg = g(T, "segments", "department", "rows") or []
    hot = [r for r in seg if not r["suppressed"] and r["avg_hc"] >= 20 and ok(r["vs_company"]) and r["vs_company"] >= 1.4]
    hot = sorted(hot, key=lambda r: -r["vs_company"])
    for r in hot[:2]:
        why = f" The most common reason given was '{r['top_reason']}' ({r['top_reason_n']} leavers)." if r["top_reason"] else ""
        add("bad", "Turnover hotspot", 90 + min(8, (r["vs_company"] - 1.4) * 10), pct(r["annualised"]),
            f"{r['value']} turnover is {pct(r['annualised'], 0)}, {fixed(r['vs_company'], 1)}× the company rate",
            f"{r['exits']} leavers from an average of {num(r['avg_hc'])} people in {per}.{why}",
            "Run stay interviews in this team, check workload and manager feedback, and compare pay with the local market.", "turnover")
    early = T["early"]
    if early["hires"] >= 10 and ok(early["rate"]):
        worst = _max_by([c for c in early["cohorts"] if c["mature"] and c["hires"] >= 10], lambda c: c["rate"])
        tone = "warn" if early["rate"] >= 0.12 else "info"
        add(tone, "Early turnover", 74 if tone == "warn" else 46, pct(early["rate"]),
            f"{pct(early['rate'], 0)} of new hires leave within {early['days']} days",
            f"{early['left']} of {early['hires']} people hired in {D.quarter_label(early['quarters'][0])}–{D.quarter_label(early['quarters'][-1])} "
            f"left within {early['days']} days." + (f" The worst cohort was {D.quarter_label(worst['quarter'])} at {pct(worst['rate'], 0)}." if worst else ""),
            "Review onboarding for these starters, ask leavers what didn't match the job they were sold, and check the 30-day check-ins happen.", "turnover")
    surv = T["survival"]
    groups = [x for x in surv["by_department"] if ok(x["s12"])]
    if groups and ok(surv["s12"]):
        low = _min_by(groups, lambda x: x["s12"])
        if surv["s12"] - low["s12"] >= 0.08:
            add("warn", "Retention", 72, pct(low["s12"], 0), f"Only {pct(low['s12'], 0)} of {low['value']} hires are still here after a year",
                f"Across the company {pct(surv['s12'], 0)} of hires reach 12 months (Kaplan–Meier estimate over {surv['hires']} hires, "
                "counting people still employed as censored).",
                f"Look at the first-year experience in {low['value']}: induction, training time and early manager contact.", "turnover")
    if T["voluntary"] >= 10 and ok(T["regretted_share"]) and T["regretted_share"] >= 0.3:
        add("warn", "Regretted leavers", 62, str(T["regretted"]), f"{T['regretted']} regretted leavers in {per}",
            f"That is {pct(T['regretted_share'], 0)} of voluntary exits, or {pct(T['regretted_rate'])} of average headcount.",
            "Flag high performers who share a manager or team with recent regretted leavers and talk to them now.", "turnover")
    # workforce
    mv = W["movement"]
    add("good" if W["growth"] > 0.02 else "info", "Headcount", 58, num(W["headcount"]),
        f"Headcount {'grew' if W['growth'] > 0 else 'fell'} {pct(abs(W['growth']))} to {num(W['headcount'])}",
        f"{num(mv['opening'])} at the start of the period, then {mv['hires']} hires and {mv['exits']} exits. Average headcount was {num(W['avg_hc'])}.",
        "Check growth against the workforce plan and the vacancy pipeline.", "workforce")
    plan = W["plan"]
    if plan and plan["by_department"]:
        worst = _min_by(plan["by_department"], lambda r: r["variance_pct"] if ok(r["variance_pct"]) else 0)
        if ok(worst["variance_pct"]) and worst["variance_pct"] <= -0.08:
            add("warn", "Headcount vs plan", 80, num(worst["variance"]),
                f"{worst['department']} is {num(-worst['variance'])} {plan['unit']} ({pct(-worst['variance_pct'], 0)}) below plan",
                f"Plan for {D.month_label(plan['latest_month'])} was {num(worst['planned'])}; actual is {num(worst['actual'])}.",
                f"Check open requisitions and time to fill for {worst['department']}, and whether the plan is still right.", "workforce")
    vac = W["vacancy"]
    if vac and vac["open"]:
        top = vac["by_department"][0] if vac["by_department"] else None
        add("info", "Vacancies", 48, pct(vac["rate"]), f"{vac['open']} positions are open ({pct(vac['rate'])} vacancy rate)",
            (f"{top['department']} has the most ({top['open']})." if top else "") + (f" {vac['on_hold']} more are on hold." if vac["on_hold"] else ""),
            "Prioritise the roles that block revenue or service, and close requisitions that are no longer needed.", "workforce")
    org = W["org"]
    if org["managers_with_reports"] >= 5 and org["narrow"] / org["managers_with_reports"] >= 0.2:
        add("info", "Span of control", 44, fixed(org["span_median"], 0), f"{org['narrow']} managers have only 1–2 direct reports",
            f"Median span is {fixed(org['span_median'], 0)} direct reports across {org['managers_with_reports']} people managers, "
            f"with {org['layers']} layers from the top.",
            "Review whether narrow teams can be combined, or whether these are really team-lead roles.", "workforce")
    if org["unflagged_with_reports"]:
        add("info", "Managers", 30, str(org["unflagged_with_reports"]),
            f"{org['unflagged_with_reports']} people have direct reports but are not flagged as managers",
            "They may be acting or interim managers. Your manager rule decides whether they count.",
            "Confirm these lines in the HR system, or adjust the manager rule in Definitions.", "workforce")
    # recruitment
    Rc = R["recruiting"]
    if Rc and Rc["ttf"]["n"]:
        v, pv = Rc["ttf"]["value"], g(P, "recruiting", "ttf", "value")
        depts = [x for x in Rc["ttf"]["by_department"] if x["fills"] >= 3]
        slow = _max_by(depts, lambda x: x["value"]) if depts else None
        change = (v - pv) / pv if ok(pv) and pv else None
        tone = "bad" if change is not None and change >= 0.15 else "good" if change is not None and change <= -0.15 else "info"
        add(tone, "Time to fill", 82, days(v), f"Roles take {days(v)} to fill ({st['stat']})" + (
            f", {pct(abs(change), 0)} {'slower' if change > 0 else 'faster'} than {prior_label}" if change is not None and abs(change) >= 0.05 else ""),
            f"Across {Rc['ttf']['n']} openings filled in {per}." + (f" {slow['department']} is slowest at {days(slow['value'])}." if slow and slow["value"] >= 1.3 * v else ""),
            "Agree a hiring-manager service level for feedback and interview slots, starting with the slowest department.", "recruitment")
        if slow and slow["value"] >= 1.5 * v:
            add("warn", "Time to fill", 86, days(slow["value"]), f"{slow['department']} roles take {days(slow['value'])} to fill, {fixed(slow['value'] / v, 1)}× the company",
                f"{slow['fills']} openings filled in {per}.",
                "Look at the stage times for these roles and pre-book interview panels when the requisition is approved.", "recruitment")
    if Rc and Rc["stages"] and Rc["stages"]["bottleneck"]:
        b = next(r for r in Rc["stages"]["rows"] if r["stage"] == Rc["stages"]["bottleneck"])
        add("warn", "Hiring bottleneck", 76, days(b["value"]), f"{b['stage']} is the slowest hiring stage",
            f"Candidates spend a {st['stat']} of {days(b['value'])} there (mean {days(b['mean'], 1)}) across {b['n']} candidates. {b['in_progress']} are waiting now.",
            "Set a 48-hour response target for this stage and send reminders to owners of waiting candidates.", "recruitment")
    if Rc and Rc["acceptance"] and (Rc["acceptance"]["accepted"] + Rc["acceptance"]["declined"]) >= 10:
        a = Rc["acceptance"]
        tone = "warn" if a["rate"] < 0.8 else "info"
        add(tone, "Offers", 56 if tone == "warn" else 34, pct(a["rate"], 0), f"{pct(a['rate'], 0)} of offers are accepted",
            f"{a['accepted']} accepted and {a['declined']} declined in {per}.",
            "Ask candidates who decline why; check salary bands against recent offers." if tone == "warn"
            else "Keep tracking decline reasons to catch pay or speed problems early.", "recruitment")
    if Rc and Rc["internal_fill"]["fills"] >= 10:
        f = Rc["internal_fill"]
        if f["rate"] < 0.15:
            add("info", "Internal fill", 42, pct(f["rate"], 0), f"Only {pct(f['rate'], 0)} of roles were filled internally",
                f"{f['internal']} of {f['fills']} openings in {per} went to existing employees.",
                "Advertise roles internally first and give recruiters the succession and talent-review lists.", "talent")
    if Rc and Rc["productivity"] and Rc["productivity"]["n"] >= 5:
        pr = Rc["productivity"]
        bd = [x for x in pr["by_department"] if x["n"] >= 3]
        slow = _max_by(bd, lambda x: x["value"]) if bd else None
        add("info", "Time to productivity", 40, days(pr["value"]), f"New hires take {days(pr['value'])} to reach full productivity",
            f"Based on {pr['n']} people who reached their target in {per}." + (f" {slow['department']} takes longest at {days(slow['value'])}." if slow else ""),
            "Pair new hires with a buddy and track ramp milestones so delays show early.", "recruitment")
    # absence
    A = R["absence"]
    if A and ok(A["rate"]):
        pv = g(P, "absence", "rate")
        d = A["rate"] - pv if ok(pv) else None
        tone = "bad" if d is not None and d >= 0.005 else "good" if d is not None and d <= -0.005 else "info"
        ws = [r for r in A["by_department"] if not r["suppressed"] and r["avg_hc"] >= 10]
        worst = ws[0] if ws else None
        add(tone, "Absence", 70 if tone == "bad" else 52, pct(A["rate"]),
            f"Absence rate is {pct(A['rate'])}" + (f", {pp(d)} on {prior_label}" if d is not None and abs(d) >= 0.002 else ""),
            f"{commas(fixed(A['days_lost'], 0))} working days lost to unplanned absence, {fixed(A['days_per_employee_annualised'], 1)} days per employee a year."
            + (f" {worst['department']} is highest at {pct(worst['rate'])}." if worst else ""),
            "Make sure return-to-work conversations happen after every absence, starting in the highest-rate teams.", "absence")
        if ok(A["long_term_share"]) and A["long_term_share"] >= 0.25:
            add("info", "Long-term absence", 54, pct(A["long_term_share"], 0), f"Long-term absence is {pct(A['long_term_share'], 0)} of days lost",
                f"Spells longer than {A['threshold']} working days account for {num(A['long_term_days'])} days.",
                "Review each long-term case for occupational health referral and a return-to-work plan.", "absence")
        wk = A["weekday"]
        mf = (wk[0]["share"] if ok(wk[0]["share"]) else 0) + (wk[4]["share"] if ok(wk[4]["share"]) else 0)
        if A["spells"] >= 50 and mf >= 0.46:
            add("info", "Absence pattern", 38, pct(mf, 0), f"{pct(mf, 0)} of absence spells start on a Monday or Friday",
                f"An even spread would be about 40%. {wk[0]['spells']} spells started on Mondays.",
                "Look at patterns by person (repeated short spells) rather than treating this as a team issue.", "absence")
    TA = R["time"]
    if TA and TA["rows"] and ok(TA["tardiness"]) and TA["tardiness"] >= 0.05:
        worst = _max_by(TA["by_department"], lambda x: x["tardiness"] if ok(x["tardiness"]) else 0)
        add("warn", "Punctuality", 50, pct(TA["tardiness"]), f"{pct(TA['tardiness'])} of shifts start late",
            f"Clock-in more than {TA['grace_minutes']} minutes after the scheduled start on {commas(str(TA['late']))} of "
            f"{commas(str(TA['scheduled_shifts']))} shifts. {worst['department']}: {pct(worst['tardiness'])}.",
            "Check rota start times and transport issues with team leaders before treating it as conduct.", "absence")
    # learning and talent
    L = R["learning"]
    if L and L["compliance"]["required"] and L["compliance"]["rate"] < 0.9:
        c = L["compliance"]
        worst = c["courses"][0] if c["courses"] else None
        add("bad" if c["rate"] < 0.8 else "warn", "Compliance", 88 if c["rate"] < 0.8 else 68, pct(c["rate"], 0),
            f"Only {pct(c['rate'], 0)} of employees are fully compliant on mandatory training",
            f"{c['required'] - c['compliant']} people have a mandatory course missing or expired." + (f" {worst['course']} is lowest at {pct(worst['rate'], 0)}." if worst else ""),
            "Send managers a list of their overdue people and set a completion deadline before the next audit.", "learning")
    Pf = R["performance"]
    if Pf:
        if Pf["managers"]["flagged"]:
            top = [r for r in Pf["managers"]["rows"] if r["flag"]][:2]
            add("warn", "Rating consistency", 60, str(Pf["managers"]["flagged"]),
                f"{Pf['managers']['flagged']} managers rate at least half a point away from the average",
                f"In the {Pf['cycle']} cycle the average rating was {fixed(Pf['mean_rating'], 2)}. "
                + ", ".join(f"{r['manager']} averages {fixed(r['mean'], 1)} over {r['ratings']} reviews" for r in top) + ".",
                "Bring these managers' ratings into calibration with evidence, before ratings drive pay.", "talent")
        if Pf["completion"]["due"] and Pf["completion"]["rate"] < 0.9:
            c = Pf["completion"]
            add("info", "Reviews", 46, pct(c["rate"], 0), f"{pct(c['rate'], 0)} of {Pf['cycle']} reviews were completed on time",
                f"{c['late']} were late and {c['missing']} are still missing.",
                "Chase missing reviews with the managers concerned and move the deadline earlier next cycle.", "talent")
        if Pf["pips"] and Pf["pips"]["closed"] >= 5:
            q = Pf["pips"]
            add("info", "PIPs", 32, pct(q["success_rate"], 0), f"{pct(q['success_rate'], 0)} of improvement plans closed successfully",
                f"{q['started']} plans started and {q['closed']} closed in {per}.",
                "Check plans have clear goals and regular check-ins; restrict access to this data.", "talent")
    S = R["succession"]
    if S and S["critical_roles"] and S["coverage"] < 0.5:
        none = next((d["roles"] for d in S["distribution"] if d["band"] == "No successor"), 0)
        add("warn", "Succession", 75, pct(S["coverage"], 0), f"Only {pct(S['coverage'], 0)} of critical roles have a ready-now successor",
            f"{S['critical_roles']} critical roles; {none} have no successor named at all.",
            "Name at least one successor for every critical role and agree development plans for the 1–2 year group.", "talent")
    Mo = R["mobility"]
    if Mo and Mo.get("events") is not None and Mo["promotions"] >= 3:
        add("info", "Promotions", 36, pct(Mo["promotion_rate"]), f"{pct(Mo['promotion_rate'])} of employees were promoted",
            f"{Mo['promotions']} promotions in {per}; people waited a median {fixed(Mo['time_to_promotion']['median'], 1)} years in their previous level."
            + (f" {Mo['administrative']} reorganisation changes were excluded." if Mo["administrative"] else ""),
            "Compare promotion rates by department and gender to check opportunities are fair.", "talent")
    # productivity and HR operations
    Fi = R["finance"]
    if Fi and Fi.get("months") and ok(Fi["hcroi"]):
        pv = g(P, "finance", "hcroi")
        d = Fi["hcroi"] - pv if ok(pv) else None
        sym = st["currency"]
        add("good" if d and d > 0.05 else "warn" if d and d < -0.05 else "info", "Human capital ROI", 44, fixed(Fi["hcroi"], 2),
            f"Each {sym}1 of workforce cost returns {sym}{fixed(Fi['hcroi'], 2)}" + (
                f" ({'+' if d > 0 else '−'}{fixed(abs(d), 2)} on {prior_label})" if d is not None else ""),
            f"Revenue per FTE is {money(Fi['revenue_per_fte'], sym)} a year; workforce cost is {pct(Fi['workforce_cost_ratio'], 0)} of operating expenses.",
            "Track this alongside headcount growth: hiring ahead of revenue lowers it for a while.", "productivity")
    H = R["hrops"] or {}
    ob = H.get("onboarding")
    if ob and ob["mature"] >= 10 and ob["rate"] < 0.85:
        worst = _min_by(ob["tasks"], lambda t: t["rate"]) if ob["tasks"] else None
        add("warn", "Onboarding", 55, pct(ob["rate"], 0), f"Only {pct(ob['rate'], 0)} of new hires finished onboarding on time",
            f"{ob['complete']} of {ob['mature']} hires completed every task by its due date." + (f" '{worst['task']}' is missed most ({pct(worst['rate'], 0)} on time)." if worst else ""),
            "Give each task an owner and a reminder, and link this to early-turnover follow-up.", "productivity")
    cs = H.get("cases")
    if cs and cs["closed"] >= 20:
        slow = _max_by([c for c in cs["by_category"] if c["closed"] >= 5], lambda c: c["median_hours"])
        add("info", "HR service", 30, pct(cs["fcr"], 0), f"{pct(cs['fcr'], 0)} of HR cases are resolved without escalation",
            f"Median resolution time is {fixed(cs['median_hours'], 0)} hours" + (" (time waiting on the employee excluded)" if cs["waiting_excluded"] else "")
            + (f". {slow['category']} cases take longest at {fixed(slow['median_hours'], 0)} hours." if slow else "."),
            "Publish answers to the most common questions to cut repeat cases.", "productivity")
    return sorted(out, key=lambda x: -x["score"])


def briefing_text(R: dict) -> str:
    lines = [f"People Lens briefing — {R['meta']['period_label']}", ""]
    for k, i in enumerate(R["insights"], 1):
        lines.append(f"{k}. [{TONES[i['tone']]}] {i['title']}\n   {i['body']}\n   Next step: {i['action']}\n")
    return "\n".join(lines)
