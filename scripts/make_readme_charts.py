"""Rebuild the README charts in images/ from the sample data.

Run from the repo root:  python scripts/make_readme_charts.py   (needs matplotlib)
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mt

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import people_lens as pl  # noqa: E402
from people_lens import dates as D  # noqa: E402
from people_lens.theme import LIGHT as P  # noqa: E402

OUT = ROOT / "images"
OUT.mkdir(exist_ok=True)
plt.rcParams.update({
    "figure.facecolor": P.surface, "axes.facecolor": P.surface, "savefig.facecolor": P.surface,
    "axes.edgecolor": P.line_strong, "axes.labelcolor": P.fg2, "text.color": P.fg,
    "xtick.color": P.fg3, "ytick.color": P.fg3, "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": P.line, "grid.linewidth": 0.8, "axes.axisbelow": True,
    "font.size": 10.5, "axes.titlesize": 13, "axes.titleweight": "bold", "axes.titlelocation": "left",
})
PCT = mt.PercentFormatter(1.0, decimals=0)


def save(fig, name):
    fig.tight_layout()
    fig.savefig(OUT / name, dpi=150)
    plt.close(fig)
    print("wrote", name)


R = pl.run(pl.load_sample())
W, T, Rc, L = R["workforce"], R["turnover"], R["recruiting"], R["learning"]
ms = lambda rows: [D.month_short(r["month"]) for r in rows]  # noqa: E731

# 1. headcount with hires and exits
tr = W["trend"]
fig, (a1, a2) = plt.subplots(2, 1, figsize=(10, 5.2), sharex=True, gridspec_kw={"height_ratios": [3, 2]})
x = range(len(tr))
a1.plot(x, [r["headcount"] for r in tr], color=P.s1, lw=2.4)
a1.fill_between(x, [r["headcount"] for r in tr], min(r["headcount"] for r in tr) - 10, color=P.s1, alpha=0.12)
a1.set_title("Month-end headcount and monthly hires vs exits (last 24 months)")
a2.bar([i - 0.2 for i in x], [r["hires"] for r in tr], 0.4, color=P.s2, label="Hires")
a2.bar([i + 0.2 for i in x], [r["exits"] for r in tr], 0.4, color=P.s1, label="Exits")
a2.legend(frameon=False, ncol=2, loc="upper right")
a2.set_xticks(list(x)[::2], ms(tr)[::2], rotation=45, ha="right")
save(fig, "headcount_trend.png")

# 2. turnover by department vs company
rows = sorted([r for r in T["segments"]["department"]["rows"] if not r["suppressed"]], key=lambda r: r["annualised"])
fig, ax = plt.subplots(figsize=(10, 4.4))
cols = [P.s1 if r["vs_company"] >= 1.4 else P.s1_soft for r in rows]
ax.barh([r["value"] for r in rows], [r["annualised"] for r in rows], color=cols)
ax.axvline(T["annualised"], color=P.fg2, ls="--", lw=1.2)
ax.text(T["annualised"], len(rows) - 0.4, f"  company {T['annualised']:.1%}", color=P.fg2, fontsize=9.5, va="center")
for i, r in enumerate(rows):
    ax.text(r["annualised"], i, f"  {r['annualised']:.0%}" + (f" · {r['top_reason']}" if r["top_reason"] else ""), va="center", fontsize=9, color=P.fg2)
ax.xaxis.set_major_formatter(PCT)
ax.set_xlim(0, max(r["annualised"] for r in rows) * 1.55)
ax.grid(axis="y", visible=False)
ax.set_title("Annualised turnover by department, with the top leaving reason")
save(fig, "turnover_by_department.png")

# 3. survival curves
sv = T["survival"]
fig, ax = plt.subplots(figsize=(10, 4.2))
curves = [("All hires", sv["curve"], P.s1, 2.6, "-")] + [(g["value"], g["curve"], c, 1.8, ls) for g, c, ls in
                                                         zip(sv["by_department"][:2], [P.s2, P.fg3], ["-", "--"])]
for name, c, col, w, ls in curves:
    ax.step([p["month"] for p in c], [p["survival"] for p in c], where="post", color=col, lw=w, ls=ls, label=name)
ax.yaxis.set_major_formatter(PCT)
ax.set_ylim(0, 1.02)
ax.set_xticks(range(0, 37, 6), [f"{m}m" for m in range(0, 37, 6)])
ax.legend(frameon=False, loc="lower left")
ax.set_title("Share of hires still employed N months after starting (Kaplan–Meier)")
save(fig, "survival_curves.png")

# 4. recruitment: time to fill by department and time in stage
bd = sorted(Rc["ttf"]["by_department"], key=lambda r: r["value"])
sg = [r for r in Rc["stages"]["rows"] if r["n"]]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 4.2), gridspec_kw={"width_ratios": [1, 1]})
a1.barh([r["department"] for r in bd], [r["value"] for r in bd], color=[P.s1 if r["value"] >= 1.5 * Rc["ttf"]["value"] else P.s1_soft for r in bd])
a1.axvline(Rc["ttf"]["value"], color=P.fg2, ls="--", lw=1.2)
a1.set_title("Median days to fill, by department")
a1.grid(axis="y", visible=False)
a2.bar([r["stage"].replace(" ", "\n", 1) for r in sg], [r["value"] for r in sg],
       color=[P.s1 if r["stage"] == Rc["stages"]["bottleneck"] else P.s1_soft for r in sg])
a2.set_title("Median days in each hiring stage")
a2.tick_params(axis="x", labelsize=8.5)
save(fig, "recruitment.png")

# 5. absence and compliance
A = R["absence"]
fig, (a1, a2) = plt.subplots(1, 2, figsize=(10, 3.8), gridspec_kw={"width_ratios": [3, 2]})
a1.plot(range(len(A["trend"])), [r["rate"] for r in A["trend"]], color=P.s1, lw=2.2)
a1.fill_between(range(len(A["trend"])), [r["rate"] for r in A["trend"]], color=P.s1, alpha=0.12)
a1.set_xticks(range(0, len(A["trend"]), 3), ms(A["trend"])[::3], rotation=45, ha="right")
a1.yaxis.set_major_formatter(mt.PercentFormatter(1.0, decimals=1))
a1.set_title("Unplanned absence rate by month")
cs = L["compliance"]["courses"]
a2.barh([textwrap.fill(c["course"], 16) for c in cs], [c["rate"] for c in cs], color=[P.s1 if c["rate"] < 0.8 else P.s1_soft for c in cs])
a2.xaxis.set_major_formatter(PCT)
a2.set_xlim(0, 1)
a2.grid(axis="y", visible=False)
a2.set_title("Mandatory training compliance")
a2.tick_params(axis="y", labelsize=8.5)
save(fig, "absence_and_compliance.png")
