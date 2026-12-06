"""Exports: an editable PowerPoint briefing, an Excel workbook of every table, and upload templates.

Charts in the PowerPoint are native PowerPoint charts (not pictures), so they can be restyled
and their data edited in PowerPoint, and no browser or image renderer is needed on the server.
"""
from __future__ import annotations

import io
from datetime import date

from . import dates as D
from .dates import is_num as ok
from .dictionary import METRICS
from .insights import TONES, days, money, num, pct
from .loader import SAMPLE_DIR, parse_delimited
from .schema import TABLE_ORDER, TABLES

# palette (light)
OXBLOOD, BAND, PEACH, PEACH_SOFT = "A13646", "5A1521", "E0895B", "FBE4D4"
INK, INK2, INK3, LINE, SURFACE = "2C1810", "634539", "8E6E60", "EDD7C8", "FFFBF8"
TONE_COL = {"good": "1D6E37", "warn": "865300", "bad": "A8202F", "info": "634539"}


def _g(d, *path):
    for k in path:
        if d is None:
            return None
        d = d.get(k) if isinstance(d, dict) else None
    return d


def headline_kpis(R: dict, st: dict) -> list[dict]:
    """The key numbers shown on the Overview, as label/value/current/prior/kind/inverse dicts."""
    P, W, T, Rc, A = R["prior"], R["workforce"], R["turnover"], R["recruiting"], R["absence"]
    tiles = [
        {"label": "Headcount", "value": num(W["headcount"]), "cur": W["headcount"], "prev": _g(P, "workforce", "headcount"), "kind": "pct"},
        {"label": "Annualised turnover", "value": pct(T["annualised"]), "cur": T["annualised"], "prev": _g(P, "turnover", "annualised"), "kind": "pp", "inverse": True},
        {"label": "Retention", "value": pct(T["retention"]["rate"]), "cur": T["retention"]["rate"], "prev": _g(P, "turnover", "retention", "rate"), "kind": "pp"},
    ]
    if Rc:
        tiles.append({"label": f"Time to fill ({st['stat']})", "value": days(Rc["ttf"]["value"]), "cur": Rc["ttf"]["value"],
                      "prev": _g(P, "recruiting", "ttf", "value"), "kind": "days", "inverse": True})
        tiles.append({"label": f"Time to hire ({st['stat']})", "value": days(Rc["tth"]["value"]), "cur": Rc["tth"]["value"],
                      "prev": _g(P, "recruiting", "tth", "value"), "kind": "days", "inverse": True})
    if A:
        tiles.append({"label": "Absence rate", "value": pct(A["rate"]), "cur": A["rate"], "prev": _g(P, "absence", "rate"), "kind": "pp", "inverse": True})
    if W["vacancy"]:
        tiles.append({"label": "Vacancy rate", "value": pct(W["vacancy"]["rate"]), "cur": W["vacancy"]["rate"],
                      "prev": _g(P, "workforce", "vacancy", "rate"), "kind": "pp", "inverse": True})
    return tiles[:7]


def _change_text(t) -> str:
    cur, prev, kind = t.get("cur"), t.get("prev"), t.get("kind")
    if not (ok(cur) and ok(prev)):
        return ""
    if kind == "pp":
        d = (cur - prev) * 100
        return f"{'+' if d >= 0 else '−'}{abs(d):.1f} pts"
    if kind == "days":
        d = cur - prev
        return f"{'+' if d >= 0 else '−'}{abs(d):.0f} days"
    if not prev:
        return ""
    d = (cur - prev) / abs(prev) * 100
    return f"{'+' if d >= 0 else '−'}{abs(d):.1f}%"


# ================================================================ PowerPoint
def build_pptx(R: dict, st: dict, label: str) -> bytes:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Inches, Pt

    rgb = RGBColor.from_string
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    blank = prs.slide_layouts[6]
    per = R["meta"]["period_label"]

    def box(slide, x, y, w, h, text="", size=14, bold=False, color=INK, align=None, font="Calibri"):
        tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        lines = text if isinstance(text, list) else [text]
        for i, ln in enumerate(lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            if isinstance(ln, tuple):
                ln, size_i, bold_i, color_i = ln
            else:
                size_i, bold_i, color_i = size, bold, color
            run = para.add_run()
            run.text = ln
            run.font.size, run.font.bold, run.font.name = Pt(size_i), bold_i, font
            run.font.color.rgb = rgb(color_i)
            if align:
                para.alignment = align
        return tb

    def rect(slide, x, y, w, h, fill, line=None):
        from pptx.enum.shapes import MSO_SHAPE
        s = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        s.fill.solid()
        s.fill.fore_color.rgb = rgb(fill)
        if line:
            s.line.color.rgb = rgb(line)
        else:
            s.line.fill.background()
        s.shadow.inherit = False
        return s

    def header(slide, title, sub=None):
        rect(slide, 0, 0, 13.333, 0.12, OXBLOOD)
        box(slide, 0.6, 0.35, 12, 0.6, title, 26, True, BAND)
        if sub:
            box(slide, 0.6, 0.95, 12, 0.4, sub, 13, False, INK3)
        box(slide, 0.6, 7.0, 12.1, 0.3, f"People Lens · {label} · {per}", 9, False, INK3)

    def chart_slide(title, sub, ctype, cats, series, takeaway=None, number_format="#,##0", colors=(OXBLOOD, PEACH)):
        s = prs.slides.add_slide(blank)
        header(s, title, sub)
        cd = CategoryChartData()
        cd.categories = list(cats)
        for name, vals in series:
            cd.add_series(name, [v if ok(v) else None for v in vals])
        w = 8.6 if takeaway else 12.1
        gf = s.shapes.add_chart(ctype, Inches(0.6), Inches(1.5), Inches(w), Inches(5.3), cd)
        ch = gf.chart
        ch.font.size, ch.font.name = Pt(11), "Calibri"
        ch.has_title = False
        ch.has_legend = len(series) > 1
        if ch.has_legend:
            ch.legend.position, ch.legend.include_in_layout = XL_LEGEND_POSITION.BOTTOM, False
        va = ch.value_axis
        va.has_major_gridlines = True
        va.major_gridlines.format.line.color.rgb = rgb(LINE)
        va.tick_labels.number_format, va.tick_labels.number_format_is_linked = number_format, False
        va.format.line.fill.background()
        ch.category_axis.format.line.color.rgb = rgb("D8B8A4")
        for i, ser in enumerate(ch.series):
            col = rgb(colors[i % len(colors)])
            if ctype in (XL_CHART_TYPE.LINE, XL_CHART_TYPE.LINE_MARKERS):
                ser.format.line.color.rgb = col
                ser.format.line.width = Pt(2.5)
                ser.smooth = False
            else:
                ser.format.fill.solid()
                ser.format.fill.fore_color.rgb = col
        if takeaway:
            rect(s, 9.5, 1.5, 3.25, 5.3, PEACH_SOFT)
            box(s, 9.7, 1.65, 2.9, 5.0, [("What it shows", 11, True, OXBLOOD), (takeaway, 13, False, INK)])
        return s

    # 1. title
    s = prs.slides.add_slide(blank)
    rect(s, 0, 0, 13.333, 7.5, BAND)
    box(s, 0.8, 1.6, 11.5, 1.0, "People Lens", 44, True, "FDEBDF")
    box(s, 0.8, 2.55, 11.5, 0.6, "HR analytics briefing", 22, False, "EDB59A")
    box(s, 0.8, 3.25, 11.5, 0.5, f"{label} · {per} · compared with {R['meta']['prior_label']}", 14, False, "FDEBDF")
    tiles = headline_kpis(R, st)
    for k, t in enumerate(tiles[:4]):
        x = 0.8 + k * 3.0
        rect(s, x, 4.6, 2.75, 1.55, "6E1C2A")
        box(s, x + 0.2, 4.7, 2.4, 0.4, t["label"], 11, False, "EDB59A")
        box(s, x + 0.2, 5.05, 2.4, 0.6, t["value"], 26, True, "FDEBDF")
        ch = _change_text(t)
        if ch:
            box(s, x + 0.2, 5.65, 2.4, 0.35, f"{ch} vs prior", 10, False, "EDB59A")
    box(s, 0.8, 6.7, 11.5, 0.4, f"Generated {date.today():%d %b %Y}", 10, False, "EDB59A")

    # 2. key numbers
    s = prs.slides.add_slide(blank)
    header(s, "Key numbers", f"{per} · change vs {R['meta']['prior_label']}")
    for k, t in enumerate(tiles):
        col, row = k % 4, k // 4
        x, y = 0.6 + col * 3.05, 1.6 + row * 2.3
        rect(s, x, y, 2.85, 2.0, SURFACE, LINE)
        box(s, x + 0.2, y + 0.15, 2.5, 0.4, t["label"], 12, False, INK2)
        box(s, x + 0.2, y + 0.55, 2.5, 0.7, t["value"], 30, True, INK)
        ch = _change_text(t)
        if ch:
            box(s, x + 0.2, y + 1.35, 2.5, 0.4, f"{ch} vs prior", 11, False, INK3)

    # 3. insights (top 8 over two slides)
    ins = R["insights"]
    for part in range(0, min(len(ins), 8), 4):
        s = prs.slides.add_slide(blank)
        header(s, "What the data says" + (" (continued)" if part else ""), "Ranked by impact, each with a next step")
        for k, i in enumerate(ins[part:part + 4]):
            y = 1.55 + k * 1.33
            rect(s, 0.6, y, 0.08, 1.15, TONE_COL[i["tone"]])
            box(s, 0.85, y - 0.05, 9.8, 1.3, [
                (f"{TONES[i['tone']].upper()} · {i['area'].upper()}", 10, True, TONE_COL[i["tone"]]),
                (i["title"], 15, True, INK), (i["body"], 11, False, INK2), ("Next step: " + i["action"], 11, False, OXBLOOD)])
            box(s, 10.8, y + 0.15, 1.95, 0.6, i["metric"], 22, True, INK, PP_ALIGN.RIGHT)

    def take(*areas):
        x = next((i for a in areas for i in ins if i["area"] == a), None)
        return f"{x['title']}. {x['action']}" if x else None

    W, T, Rc, A, L, Fi = R["workforce"], R["turnover"], R["recruiting"], R["absence"], R["learning"], R["finance"]
    ms = lambda rows: [D.month_short(r["month"]) for r in rows]  # noqa: E731
    chart_slide("Headcount by month", "Month-end headcount, employees in scope", XL_CHART_TYPE.LINE,
                ms(W["trend"]), [("Headcount", [r["headcount"] for r in W["trend"]])], take("Headcount", "Headcount vs plan"))
    chart_slide("Hires and exits by month", "People joining and leaving each month", XL_CHART_TYPE.COLUMN_CLUSTERED,
                ms(W["trend"]), [("Hires", [r["hires"] for r in W["trend"]]), ("Exits", [r["exits"] for r in W["trend"]])],
                colors=(PEACH, OXBLOOD))
    chart_slide("Turnover by month", "Monthly rate and rolling 12-month rate", XL_CHART_TYPE.LINE, ms(T["trend"]),
                [("Rolling 12 months", [r["rolling_12m"] for r in T["trend"]]), ("Monthly rate", [r["rate"] for r in T["trend"]])],
                take("Turnover", "Turnover hotspot"), "0%")
    seg = [r for r in T["segments"]["department"]["rows"] if not r["suppressed"]]
    if seg:
        seg = sorted(seg, key=lambda r: -(r["annualised"] if ok(r["annualised"]) else 0))
        chart_slide("Annualised turnover by department", f"Exits ÷ the department's average headcount; company {pct(T['annualised'])}",
                    XL_CHART_TYPE.BAR_CLUSTERED, [r["value"] for r in seg][::-1], [("Annualised turnover", [r["annualised"] for r in seg][::-1])],
                    None, "0%")
    if Rc and Rc["ttf"]["by_department"]:
        bd = Rc["ttf"]["by_department"]
        chart_slide("Time to fill by department", f"{st['stat'].title()} calendar days, openings filled in the period",
                    XL_CHART_TYPE.BAR_CLUSTERED, [r["department"] for r in bd][::-1], [("Days", [r["value"] for r in bd][::-1])],
                    take("Time to fill"), "0")
    if A and A["trend"]:
        chart_slide("Absence rate by month", "Unplanned absence days ÷ available working days", XL_CHART_TYPE.LINE, ms(A["trend"]),
                    [("Absence rate", [r["rate"] for r in A["trend"]])], take("Absence", "Long-term absence"), "0.0%")
    if L and L["compliance"]["courses"]:
        cs = L["compliance"]["courses"]
        chart_slide("Mandatory training compliance by course", "Employees with a valid completion ÷ employees required",
                    XL_CHART_TYPE.BAR_CLUSTERED, [r["course"] for r in cs][::-1], [("Compliance", [r["rate"] for r in cs][::-1])],
                    take("Compliance"), "0%")
    if Fi and Fi.get("months") and Fi["trend"]:
        chart_slide("Revenue per FTE by month", "Annualised (month × 12)", XL_CHART_TYPE.LINE, ms(Fi["trend"]),
                    [("Revenue per FTE", [r["revenue_per_fte"] for r in Fi["trend"]])], take("Human capital ROI"), "#,##0")

    # definitions
    s = prs.slides.add_slide(blank)
    header(s, "Definitions used", "Every number in this briefing follows these settings")
    rows = R["meta"]["definitions"]
    tbl = s.shapes.add_table(len(rows), 2, Inches(0.6), Inches(1.5), Inches(12.1), Inches(5.2)).table
    tbl.columns[0].width, tbl.columns[1].width = Inches(3.2), Inches(8.9)
    for r, (k, v) in enumerate(rows):
        for c, text in enumerate((k, v)):
            cell = tbl.cell(r, c)
            cell.text = text
            p0 = cell.text_frame.paragraphs[0]
            p0.runs[0].font.size, p0.runs[0].font.bold = Pt(10.5), c == 0
            p0.runs[0].font.color.rgb = rgb(INK)
            cell.fill.solid()
            cell.fill.fore_color.rgb = rgb(SURFACE if r % 2 else PEACH_SOFT)
            cell.margin_top = cell.margin_bottom = Emu(30000)
    out = io.BytesIO()
    prs.save(out)
    return out.getvalue()


# ================================================================ Excel
def _sheet(wb, title, cols, rows, note=None):
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    ws = wb.create_sheet(title[:31])
    r0 = 1
    if note:
        ws.cell(1, 1, note).font = Font(italic=True, color=INK3)
        r0 = 3
    for j, (key, label, fmt) in enumerate(cols, 1):
        c = ws.cell(r0, j, label)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor=OXBLOOD)
        c.alignment = Alignment(vertical="center")
    for i, row in enumerate(rows, r0 + 1):
        for j, (key, label, fmt) in enumerate(cols, 1):
            v = row.get(key) if isinstance(row, dict) else row[j - 1]
            if isinstance(v, float) and not ok(v):
                v = None
            if fmt == "month" and ok(v):
                v = D.month_label(int(v))
            elif fmt == "quarter" and ok(v):
                v = D.quarter_label(int(v))
            elif fmt == "date" and ok(v):
                v = D.to_date(int(v))
            elif isinstance(v, (list, tuple, set)):
                v = ", ".join(map(str, v))
            c = ws.cell(i, j, v)
            if fmt == "pct":
                c.number_format = "0.0%"
            elif fmt == "num1":
                c.number_format = "#,##0.0"
            elif fmt == "num":
                c.number_format = "#,##0"
            elif fmt == "money":
                c.number_format = "#,##0"
            elif fmt == "date":
                c.number_format = "yyyy-mm-dd"
    for j, (key, label, fmt) in enumerate(cols, 1):
        width = max([len(str(label))] + [len(str(ws.cell(i, j).value or "")) for i in range(r0 + 1, min(ws.max_row, r0 + 200) + 1)])
        ws.column_dimensions[get_column_letter(j)].width = min(60, max(10, width + 2))
    ws.freeze_panes = ws.cell(r0 + 1, 1)
    return ws


def build_excel(R: dict, st: dict, label: str) -> bytes:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = "People Lens — HR analytics"
    ws["A1"].font = Font(bold=True, size=16, color=BAND)
    ws["A2"] = f"{label} · {R['meta']['period_label']} · compared with {R['meta']['prior_label']}"
    ws["A2"].font = Font(color=INK3)
    ws.append([])
    ws.append(["Metric", "This period", "Prior period", "Change"])
    for c in ws[4]:
        c.font = Font(bold=True)
    for t in headline_kpis(R, st):
        ws.append([t["label"], t["value"], "" if t.get("prev") is None else _fmt_prev(t), _change_text(t)])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 30, 16
    ws.column_dimensions["C"].width = ws.column_dimensions["D"].width = 16
    _sheet(wb, "Insights", [("rank", "#", None), ("tone", "Type", None), ("area", "Area", None), ("metric", "Metric", None),
                            ("title", "Insight", None), ("body", "Detail", None), ("action", "Next step", None)],
           [{**i, "rank": k + 1, "tone": TONES[i["tone"]]} for k, i in enumerate(R["insights"])])
    W, T, Rc, A, TA = R["workforce"], R["turnover"], R["recruiting"], R["absence"], R["time"]
    _sheet(wb, "Headcount trend", [("month", "Month", "month"), ("headcount", "Headcount", "num"), ("hires", "Hires", "num"),
                                   ("exits", "Exits", "num")], W["trend"])
    comp_rows = [{"dim": v["label"], **r} for v in W["composition"].values() for r in v["rows"]]
    _sheet(wb, "Composition", [("dim", "Breakdown", None), ("value", "Group", None), ("count", "People", "num"), ("share", "Share", "pct"),
                               ("suppressed", f"Under {st['min_group']} (suppress)", None)], comp_rows)
    _sheet(wb, "Turnover trend", [("month", "Month", "month"), ("exits", "Exits", "num"), ("avg_hc", "Avg headcount", "num1"),
                                  ("rate", "Monthly rate", "pct"), ("rolling_12m", "Rolling 12 months", "pct")], T["trend"])
    seg_rows = [{"dim": v["label"], **r} for v in T["segments"].values() for r in v["rows"] if not r["suppressed"]]
    _sheet(wb, "Turnover by segment", [("dim", "Segment", None), ("value", "Group", None), ("avg_hc", "Avg headcount", "num1"),
                                       ("exits", "Exits", "num"), ("annualised", "Annualised rate", "pct"), ("vs_company", "vs company (×)", "num1"),
                                       ("top_reason", "Top reason", None)], seg_rows, f"Groups under {st['min_group']} people are left out.")
    _sheet(wb, "Exit reasons", [("reason", "Reason", None), ("exits", "Exits", "num"), ("voluntary", "Voluntary", "num")], T["reasons"])
    _sheet(wb, "Early turnover", [("quarter", "Hire quarter", "quarter"), ("hires", "Hires", "num"), ("left", "Left early", "num"),
                                  ("rate", "Rate", "pct"), ("mature", "Mature", None)], T["early"]["cohorts"])
    if Rc:
        _sheet(wb, "Time to fill", [("department", "Department", None), ("value", f"Days ({st['stat']})", "num1"), ("fills", "Openings", "num")],
               Rc["ttf"]["by_department"])
        _sheet(wb, "Source of hire", [("source", "Source", None), ("hires", "Hires", "num"), ("share", "Share", "pct"),
                                      ("tth", "Time to hire (days)", "num1")], Rc["sources"])
        if Rc["stages"]:
            _sheet(wb, "Time in stage", [("stage", "Stage", None), ("median", "Median days", "num1"), ("mean", "Mean days", "num1"),
                                         ("n", "Candidates", "num"), ("in_progress", "Waiting now", "num")], Rc["stages"]["rows"])
        if Rc["funnel"]:
            _sheet(wb, "Hiring funnel", [("stage", "Stage", None), ("candidates", "Candidates", "num"), ("conversion", "From previous", "pct")],
                   Rc["funnel"]["rows"])
    if A:
        _sheet(wb, "Absence by department", [("department", "Department", None), ("rate", "Absence rate", "pct"),
                                             ("days_per_employee", "Days per employee", "num1"), ("spells", "Spells", "num")],
               [r for r in A["by_department"] if not r["suppressed"]])
        _sheet(wb, "Absence by type", [("type", "Type", None), ("unplanned", "Unplanned", None), ("days", "Days", "num1")], A["by_type"])
    if TA and TA.get("rows"):
        _sheet(wb, "Time and attendance", [("department", "Department", None), ("people", "People", "num"), ("avg_weekly_hours", "Avg weekly hours", "num1"),
                                           ("overtime_share", "Overtime", "pct"), ("tardiness", "Late starts", "pct"), ("adherence", "Adherence", "pct")],
               TA["by_department"])
    if R["learning"]:
        L = R["learning"]
        _sheet(wb, "Compliance by course", [("course", "Course", None), ("required", "Required", "num"), ("valid", "Valid", "num"),
                                            ("rate", "Compliance", "pct")], L["compliance"]["courses"])
        _sheet(wb, "Courses", [("course", "Course", None), ("mandatory", "Mandatory", None), ("enrolments", "Enrolled", "num"),
                               ("completed", "Completed", "num"), ("hours", "Hours", "num")], L["by_course"])
    if R["performance"]:
        Pf = R["performance"]
        _sheet(wb, "Ratings by department", [("department", "Department", None), ("rated", "Rated", "num"), ("mean", "Mean rating", "num1"),
                                             ("high_share", "High performers", "pct")], [r for r in Pf["by_department"] if not r["suppressed"]],
               f"Review cycle {Pf['cycle']}")
    if R["mobility"] and R["mobility"].get("events") is not None:
        _sheet(wb, "Promotions", [("department", "Department", None), ("promotions", "Promotions", "num"), ("rate", "Rate", "pct"),
                                  ("moves", "All moves", "num")], [r for r in R["mobility"]["by_department"] if not r["suppressed"]])
    if R["succession"]:
        _sheet(wb, "Succession", [("role", "Critical role", None), ("best", "Best readiness", None), ("successors", "Successors", "num")],
               [{**r, "best": r["best"] or "No successor"} for r in R["succession"]["roles"]])
    _sheet(wb, "Definitions", [(0, "Setting", None), (1, "In use", None)], [list(x) for x in R["meta"]["definitions"]])
    _sheet(wb, "Data quality", [("area", "Area", None), ("level", "Level", None), ("text", "Check", None)], R["quality"])
    _sheet(wb, "Metric dictionary", [(0, "Area", None), (1, "Metric", None), (2, "Formula", None), (3, "Notes", None)], [list(m) for m in METRICS])
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _fmt_prev(t) -> str:
    v, kind = t["prev"], t.get("kind")
    if kind == "pp":
        return pct(v)
    if kind == "days":
        return days(v)
    return num(v)


# ================================================================ templates
def build_template(with_sample: bool = False) -> bytes:
    """An Excel workbook with one sheet per table. Blank (headers only) or filled with the sample data."""
    from openpyxl import Workbook
    from openpyxl.comments import Comment
    from openpyxl.styles import Font, PatternFill
    wb = Workbook()
    ws = wb.active
    ws.title = "Read me"
    ws["A1"] = "People Lens upload template"
    ws["A1"].font = Font(bold=True, size=15, color=BAND)
    lines = ["One sheet per table. Only Employees is required; every other table unlocks more analysis.",
             "Keep the column names (or use your own — they are matched automatically). Columns in red are required.",
             "Dates can be YYYY-MM-DD, DD/MM/YYYY, MM/DD/YYYY or Excel dates. Upload the whole workbook in the app.", ""]
    for i, ln in enumerate(lines, 2):
        ws.cell(i, 1, ln)
    ws.append(["Sheet", "Unlocks"])
    for c in ws[ws.max_row]:
        c.font = Font(bold=True)
    for key in TABLE_ORDER:
        ws.append([TABLES[key].label, TABLES[key].unlocks])
    ws.column_dimensions["A"].width, ws.column_dimensions["B"].width = 28, 90
    sample_files = {"plan": "workforce_plan.csv"}
    for key in TABLE_ORDER:
        t = TABLES[key]
        sh = wb.create_sheet(key[:31])
        for j, c in enumerate(t.columns, 1):
            cell = sh.cell(1, j, c.name)
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor=OXBLOOD if c.required else INK3)
            cell.comment = Comment(f"{c.kind}{' · required' if c.required else ''}. Also matched: {', '.join(c.aliases[:6])}", "People Lens")
            sh.column_dimensions[cell.column_letter].width = max(12, len(c.name) + 3)
        if with_sample:
            f = SAMPLE_DIR / sample_files.get(key, f"{key}.csv")
            if f.exists():
                fields, rows = parse_delimited(f.read_text(encoding="utf-8"))
                names = [c.name for c in t.columns]
                for r in rows:
                    sh.append([_cell(r.get(n, "")) for n in names])
        sh.freeze_panes = "A2"
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def _cell(v: str):
    if v == "":
        return None
    try:
        return float(v) if any(ch in v for ch in ".eE") else int(v)
    except ValueError:
        return v
