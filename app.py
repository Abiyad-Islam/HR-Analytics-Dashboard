"""People Lens — HR analytics dashboard (Streamlit).

Run locally:   streamlit run app.py
"""
from __future__ import annotations

import hashlib
import json
import urllib.request
from datetime import date
from pathlib import Path

import streamlit as st
from PIL import Image

import people_lens as pl
from people_lens import charts, export, ui
from people_lens import dates as D
from people_lens import theme as th
from people_lens.dates import is_num as ok
from people_lens.dictionary import METRICS
from people_lens.insights import briefing_text, days, fixed, money, num, pct, years
from people_lens.loader import Source, build_dataset, google_sheet_csv_url, read_file, read_folder, SAMPLE_DIR
from people_lens.metrics import HR_AUTO, UNPLANNED_AUTO, rating_value, run
from people_lens.model import (AVG_HC_METHODS, EMPLOYMENT_TYPES, EXIT_TYPES, TTF_ENDS, TTF_STARTS, data_end_of,
                               default_settings)
from people_lens.schema import TABLE_ORDER, TABLES

ROOT = Path(__file__).parent
st.set_page_config(page_title="People Lens", page_icon=Image.open(ROOT / "assets" / "logo.png"), layout="wide",
                   initial_sidebar_state="expanded")

_ST_VERSION = tuple(int(x) for x in st.__version__.split(".")[:2] if x.isdigit())
_NEW_WIDTH_API = _ST_VERSION >= (1, 50)
SS = st.session_state


def H(html: str):
    # '$' is encoded so Streamlit's markdown never reads money like "$1.2M … $3K" as LaTeX
    st.markdown(html.replace("$", "&#36;"), unsafe_allow_html=True)


def show_chart(fig, key: str):
    cfg = {"displaylogo": False, "responsive": True, "modeBarButtonsToKeep": ["toImage"],
           "toImageButtonOptions": {"format": "png", "scale": 2, "filename": f"people_lens_{key}"}}
    if _NEW_WIDTH_API:
        st.plotly_chart(fig, width="stretch", theme=None, config=cfg, key=key)
    else:
        st.plotly_chart(fig, use_container_width=True, theme=None, config=cfg, key=key)


def fresh(key: str, options) -> str:
    """Forget a remembered dropdown choice that no longer exists (e.g. after new data is loaded)."""
    if key in SS and SS[key] not in list(options):
        del SS[key]
    return key


def panel():
    return st.container(border=True)


# The app is locked to one light theme (.streamlit/config.toml) so Streamlit's own widgets and the
# custom HTML blocks and charts always use the same colours, whatever the browser's dark-mode setting.
P = th.LIGHT
H(th.app_css(P))


# ================================================================ data
@st.cache_resource(show_spinner=False)
def sample_sources():
    return read_folder(SAMPLE_DIR)


@st.cache_resource(show_spinner=False, max_entries=8)
def upload_sources(key: str, _files: tuple):
    out, errors = [], []
    for name, data in _files:
        try:
            out.extend(read_file(data, name))
        except Exception as exc:  # unreadable file: report it and keep the rest
            errors.append(f"{name}: {exc}")
    return out, errors


@st.cache_resource(show_spinner="Fetching your links…", max_entries=8, ttl=600)
def link_sources(links: tuple):
    out, errors = [], []
    for i, url in enumerate(links, 1):
        try:
            real = google_sheet_csv_url(url)
            req = urllib.request.Request(real, headers={"User-Agent": "Mozilla/5.0 PeopleLens"})
            with urllib.request.urlopen(req, timeout=25) as r:
                data = r.read()
            name = url.split("?")[0].rstrip("/").split("/")[-1] or f"link {i}"
            if "docs.google.com" in url:
                name = f"Google sheet {i}.csv"
            elif "." not in name:
                name += ".csv"
            out.extend(read_file(data, name))
        except Exception as exc:
            errors.append(f"{url[:60]}…: {exc}")
    return out, errors


@st.cache_resource(show_spinner="Reading your HR data…", max_entries=12)
def dataset(key: str, _sources, table_ovr: str, col_ovr: str, label: str):
    return build_dataset(_sources, json.loads(table_ovr), json.loads(col_ovr), label)


@st.cache_resource(show_spinner="Calculating…", max_entries=24)
def compute(key: str, _ds, settings_json: str, cycle):
    return run(_ds, json.loads(settings_json), cycle)


@st.cache_resource(show_spinner=False, max_entries=8)
def export_bytes(key: str, kind: str, _R, _st, label: str) -> bytes:
    return export.build_pptx(_R, _st, label) if kind == "pptx" else export.build_excel(_R, _st, label)


@st.cache_resource(show_spinner=False)
def template_bytes(sample: bool) -> bytes:
    return export.build_template(sample)


with st.sidebar:
    H(f'<div style="display:flex;align-items:center;gap:10px;margin:4px 0 6px">{th.LOGO_SVG.format(peach=P.peach)}'
      f'<div><div style="font-weight:700;font-size:18px;line-height:1.1">People Lens</div>'
      f'<div style="font-size:12px;color:{P.fg3}">HR analytics from your own exports</div></div></div>')
    st.markdown("### Your data")
    source = st.radio("Data source", ["Sample data", "Upload files", "Links"], key="source", label_visibility="collapsed",
                      help="Sample data is a made-up company. Uploads stay in memory and are never stored.")
    sources, errors, label, is_sample = [], [], "", False
    if source == "Upload files":
        files = st.file_uploader("HR files", type=["csv", "tsv", "txt", "xlsx", "xlsm", "json"], accept_multiple_files=True,
                                 help="One file per table (employees.csv, absence.csv…) or one Excel workbook with a sheet per table. "
                                      "Only employees is required.")
        if files:
            payload = tuple((f.name, f.getvalue()) for f in files)
            fkey = hashlib.md5(b"".join(n.encode() + hashlib.md5(d).digest() for n, d in payload)).hexdigest()
            sources, errors = upload_sources(fkey, payload)
            label = f"{len(files)} file{'s' if len(files) != 1 else ''}"
            data_key = "u" + fkey
    elif source == "Links":
        text = st.text_area("Links, one per line", height=110, placeholder="https://…/employees.csv\nhttps://docs.google.com/spreadsheets/d/…",
                            help="Public CSV, Excel or JSON links, or Google Sheets shared as 'Anyone with the link'.")
        links = tuple(x.strip() for x in (text or "").splitlines() if x.strip().startswith("http"))
        if links:
            sources, errors = link_sources(links)
            label = f"{len(links)} link{'s' if len(links) != 1 else ''}"
            data_key = "l" + hashlib.md5("\n".join(links).encode()).hexdigest()
    if not sources:
        if source != "Sample data":
            st.caption("Showing the sample until your data is loaded.")
        sources, label, is_sample, data_key = sample_sources(), "Marlow & Finch sample", True, "sample"
    for e in errors:
        st.error(e)

# table and column overrides chosen on the Data tab (read before building the dataset)
tbl_ovr = {s.name: SS[f"tbl_{data_key}_{i}"] for i, s in enumerate(sources)
           if SS.get(f"tbl_{data_key}_{i}", "auto") != "auto"}
# column overrides live in their own store, because Streamlit forgets widgets that are not on screen
col_store = SS.setdefault("col_store", {}).setdefault(data_key, {})
col_ovr: dict = {}
for (tkey, cname), v in col_store.items():
    if v != "(auto)":
        col_ovr.setdefault(tkey, {})[cname] = None if v == "(none)" else v
ds = dataset(data_key + json.dumps([tbl_ovr, col_ovr], sort_keys=True), sources, json.dumps(tbl_ovr), json.dumps(col_ovr), label)


# ================================================================ settings (from the Definitions tab widgets)
def dkey(name, data_dependent=False):
    return f"d_{name}_{data_key}" if data_dependent else f"d_{name}"


abs_types = sorted({r["absence_type"] for r in ds.tables.get("absence", []) if r["absence_type"]})
emp_rows = ds.tables.get("employees", [])
job_levels = sorted({r["job_level"] for r in emp_rows if r["job_level"]}, key=lambda a: (len(a), a))
departments = sorted({r["department"] for r in emp_rows if r["department"]})
ratings = sorted({rating_value(r["final_rating"]) for r in ds.tables.get("performance", []) if ok(rating_value(r["final_rating"]))})

settings = default_settings()
for name in ["scope_types", "term_date_employed", "tenure_from", "part_time_rule", "avg_hc_method", "annualisation",
             "excluded_exit_types", "dept_transfers_as_exits", "early_days", "manager_rule", "ttf_start", "ttf_end",
             "hold_handling", "tth_use_sourced", "stat", "vacancy_include_hold", "long_term_days", "workdays", "hours_per_day",
             "grace_minutes", "promotion_rule", "completion_window_days", "include_mandatory_hours", "currency",
             "include_contractor_cost", "onboarding_days", "min_group"]:
    if dkey(name) in SS:
        settings[name] = SS[dkey(name)]
if not settings["scope_types"]:
    settings["scope_types"] = ["Permanent"]
if not settings["workdays"]:
    settings["workdays"] = [0, 1, 2, 3, 4]
settings["workdays"] = sorted(D.WEEKDAYS.index(d) if isinstance(d, str) else d for d in settings["workdays"])
for name in ["force_managers", "force_ics"]:
    settings[name] = [x.strip() for x in str(SS.get(dkey(name), "")).replace("\n", ",").split(",") if x.strip()]
if dkey("manager_levels", True) in SS:
    settings["manager_levels"] = SS[dkey("manager_levels", True)]
if dkey("unplanned_types", True) in SS:
    settings["unplanned_types"] = SS[dkey("unplanned_types", True)]
if dkey("hr_departments", True) in SS:
    settings["hr_departments"] = SS[dkey("hr_departments", True)]
hr_sel = SS.get(dkey("high_rating", True))
settings["high_rating"] = hr_sel if ok(hr_sel) else None
ST = settings
SYM = ST["currency"]
MG = ST["min_group"]

# ================================================================ period
de = data_end_of(ds) if ds.has("employees") else D.today()
last = de if de == D.month_end(D.month_index(de)) else D.month_end(D.month_index(de) - 1)
lm = D.month_index(last)
q = D.quarter_index(last) - (0 if last == D.quarter_end(D.quarter_index(last)) else 1)
yy = lm // 12
PRESETS = {"Last 12 months": (D.month_start(lm - 11), last), "Year to date": (D.ymd(yy, 1, 1), last),
           "Last quarter": (D.quarter_start(q), D.quarter_end(q)), "Last month": (D.month_start(lm), last),
           "Previous calendar year": (D.ymd(yy - 1, 1, 1), D.ymd(yy - 1, 12, 31))}
with st.sidebar:
    st.markdown("### Period")
    preset = st.selectbox("Period", list(PRESETS) + ["Custom range"], key="preset", label_visibility="collapsed")
    if preset == "Custom range":
        a0, b0 = PRESETS["Last 12 months"]
        rng = st.date_input("From – to", value=(D.to_date(a0), D.to_date(b0)), key="custom_range")
        if isinstance(rng, (list, tuple)) and len(rng) == 2 and rng[1] >= rng[0]:
            ps, pe = D.from_date(rng[0]), D.from_date(rng[1])
        else:
            ps, pe = a0, b0
    else:
        ps, pe = PRESETS[preset]
    st.caption(f"Data runs to {D.label(de)}. Changes are compared with the period of the same length before.")

ST["period_start"], ST["period_end"] = ps, pe
R, err = None, None
if not ds.has("employees"):
    info = ds.info.get("employees")
    err = (f"The employees table ({info['source']}) has no column for: {', '.join(info['missing_required'])}. Pick the matching column on the Data tab."
           if info and info["missing_required"] else
           'No employees table found. Load a file named like "employees.csv" with at least an employee ID and hire date, '
           "or assign one of your files to the Employees table on the Data tab.")
else:
    try:
        if SS.get("cycle") is not None and SS["cycle"] not in {r["review_cycle"] for r in ds.tables.get("performance", [])}:
            del SS["cycle"]
        run_key = data_key + json.dumps([tbl_ovr, col_ovr, ST, SS.get("cycle")], sort_keys=True, default=str)
        R = compute(run_key, ds, json.dumps(ST, sort_keys=True), SS.get("cycle"))
    except Exception as exc:  # keep the app usable and point to the Data tab
        err = f"Something in the data stopped the calculation: {exc}. Check the Data tab for column mapping."

# ================================================================ sidebar: exports and templates
with st.sidebar:
    st.markdown("### Export")
    if R:
        stem = f"people_lens_{D.iso(ps)}_{D.iso(pe)}"
        st.download_button("PowerPoint briefing (.pptx)", export_bytes(run_key, "pptx", R, ST, label), f"{stem}.pptx",
                           "application/vnd.openxmlformats-officedocument.presentationml.presentation", width="stretch", help="Editable slides: key numbers, insights and native charts.")
        st.download_button("All tables (.xlsx)", export_bytes(run_key, "xlsx", R, ST, label), f"{stem}.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
        st.download_button("Briefing (.txt)", briefing_text(R), f"{stem}_briefing.txt", "text/plain", width="stretch")
    else:
        st.caption("Exports appear once an employees table is loaded.")
    st.markdown("### Templates")
    st.download_button("Blank template (.xlsx)", template_bytes(False), "people_lens_template.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch",
                       help="One sheet per table with the expected columns. Required columns are highlighted.")
    if st.toggle("Prepare the sample workbook", key="want_sample_wb", help="All 15 sample tables in one Excel file (about 2 MB)."):
        st.download_button("Sample data (.xlsx)", template_bytes(True), "people_lens_sample.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    st.divider()
    H('<div class="pl-foot"><b>Abiyad Islam</b><br>Master of Business Analytics<br>Macquarie University<br>'
      '<a href="https://github.com/Abiyad-Islam/HR-Analytics-Dashboard">Source on GitHub</a></div>')

# ================================================================ header
E = ui.E
sub = f"{label} · {D.range_label(ps, pe)}"
H(f'<div class="pl-band">{th.LOGO_SVG.format(peach=P.peach)}<div style="min-width:0"><h1>People Lens</h1><div class="sub">{E(sub)}</div></div></div>'
  + ('<div class="pl-note">You\'re viewing <b>sample data</b> from Marlow &amp; Finch, a made-up homewares maker with about 500 staff. '
     'Load your own HR exports in the sidebar: one file per table, or one Excel workbook with a sheet per table.</div>' if is_sample else ""))
H('<div style="height:10px"></div>')


def g(d, *path):
    for k in path:
        if d is None:
            return None
        d = d.get(k) if isinstance(d, dict) else None
    return d


def months(rows):
    return [D.month_short(r["month"]) for r in rows]


N0 = lambda v: num(v)  # noqa: E731
N1 = lambda v: num(v, 1)  # noqa: E731
P0 = lambda v: pct(v, 0)  # noqa: E731
P1 = lambda v: pct(v, 1)  # noqa: E731
DY = lambda v: days(v)  # noqa: E731


def tab_insights(tab):
    items = [i for i in R["insights"] if i["tab"] == tab]
    if items:
        with st.expander(f"Insights for this area ({len(items)})", expanded=False):
            H(ui.insight_list(items))


def table(cols, rows, **kw):
    H(ui.table(cols, rows, MG, **kw))


# ================================================================ pages
def page_overview():
    P_, W, T, ins = R["prior"], R["workforce"], R["turnover"], R["insights"]
    if ins:
        t = ins[0]
        H(f'<div class="pl-brief"><div><div class="pl-eyebrow">Briefing · {E(R["meta"]["period_label"])}</div><h2>{E(t["title"])}</h2>'
          f'<p>{E(t["body"])} <b>Next step:</b> {E(t["action"])}</p></div><div class="pl-big">{E(t["metric"])}<small>{E(t["area"])}</small></div></div>')
    H(ui.kpis(export.headline_kpis(R, ST), ("Key numbers · " + R["meta"]["period_label"],
                                           "Change vs " + R["meta"]["prior_label"] if P_ else "No prior period in the data")))
    left, right = st.columns([7, 5], gap="medium")
    tr = W["trend"]
    with left:
        with panel():
            H(ui.sec("Headcount by month", "Month-end headcount of employees in scope, last 24 months"))
            show_chart(charts.line(months(tr), [{"name": "Headcount", "values": [r["headcount"] for r in tr], "area": True}], P, "num", 250), "ov_hc")
            H(ui.sec("Hires and exits by month"))
            show_chart(charts.grouped(months(tr), [{"name": "Hires", "values": [r["hires"] for r in tr], "cls": "s2"},
                                                   {"name": "Exits", "values": [r["exits"] for r in tr], "cls": "s1"}], P, 230), "ov_he")
        with panel():
            H(ui.sec("Data loaded", "Each table unlocks a section. Missing tables are listed on the Data tab.")
              + ui.mini([(k.replace("_", " "), f"{v:,} rows") for k, v in R["meta"]["tables"].items()]))
    with right:
        with panel():
            H(ui.sec("What the data says", "Ranked by impact. Each comes with a next step."))
            groups = {"All": ins, "Risks": [i for i in ins if i["tone"] in ("bad", "warn")],
                      "Positive": [i for i in ins if i["tone"] == "good"], "Notes": [i for i in ins if i["tone"] == "info"]}
            pick = st.radio("Show", list(groups), horizontal=True, key="ins_filter", label_visibility="collapsed",
                            format_func=lambda k: f"{k} {len(groups[k])}")
            items = groups[pick]
            if pick == "All":
                items = items[1:]
            show_all = st.toggle(f"Show all {len(items)}", key="ins_all") if len(items) > 7 else True
            H(ui.insight_list(items if show_all else items[:7]))
            st.download_button("Download briefing (.txt)", briefing_text(R), "people_lens_briefing.txt", "text/plain", key="brief_dl")


def page_recruitment():
    P_, Rc = R["prior"], R["recruiting"]
    if not Rc:
        H(ui.empty("Add a requisitions table and/or a candidates (tracker) table to see time to fill, time to hire and the hiring funnel."))
        return
    tab_insights("recruitment")
    s = ST["stat"]
    tiles = [
        {"label": f"Time to fill ({s})", "value": days(Rc["ttf"]["value"]), "cur": Rc["ttf"]["value"], "prev": g(P_, "recruiting", "ttf", "value"),
         "kind": "days", "inverse": True, "cap": f"{Rc['ttf']['n']} openings"},
        {"label": f"Time to hire ({s})", "value": days(Rc["tth"]["value"]), "cur": Rc["tth"]["value"], "prev": g(P_, "recruiting", "tth", "value"),
         "kind": "days", "inverse": True, "cap": f"{Rc['tth']['n']} hires"}]
    if Rc["tto"]:
        tiles.append({"label": "Time to offer", "value": days(Rc["tto"]["value"]), "cur": Rc["tto"]["value"], "prev": g(P_, "recruiting", "tto", "value"),
                      "kind": "days", "inverse": True, "cap": f"{Rc['tto']['n']} offers"})
    if Rc["tts"]:
        tiles.append({"label": "Time to start", "value": days(Rc["tts"]["value"]), "cur": Rc["tts"]["value"], "prev": g(P_, "recruiting", "tts", "value"),
                      "kind": "days", "inverse": True, "cap": f"{Rc['tts']['n']} starts"})
    if Rc["productivity"]:
        tiles.append({"label": "Time to productivity", "value": days(Rc["productivity"]["value"]), "cur": Rc["productivity"]["value"],
                      "prev": g(P_, "recruiting", "productivity", "value"), "kind": "days", "inverse": True, "cap": f"{Rc['productivity']['n']} people"})
    if Rc["acceptance"]:
        tiles.append({"label": "Offer acceptance", "value": pct(Rc["acceptance"]["rate"], 0), "cur": Rc["acceptance"]["rate"],
                      "prev": g(P_, "recruiting", "acceptance", "rate"), "kind": "pp"})
    H(ui.kpis(tiles))
    t = Rc["ttf"]
    hold = (f"{t['with_hold']} openings had hold time ({num(t['hold_days'])} days in total), "
            + ("subtracted." if ST["hold_handling"] == "subtract" else "flagged, not subtracted.")) if t["with_hold"] else "No hold time recorded."
    H(ui.defn(f"Time to fill = {TTF_ENDS[ST['ttf_end']].lower()} − {TTF_STARTS[ST['ttf_start']].lower()}, calendar days, per opening filled in the "
              f"period; {s}. {hold} Time to hire = offer accepted − applied" + (" (sourced date when there is no applied date)." if ST["tth_use_sourced"] else ".")
              + (f" {Rc['tth']['missing_applied']} hires had no start date for time to hire and are left out." if Rc["tth"]["missing_applied"] else "")))
    S = s[0].upper() + s[1:]
    with panel():
        H(ui.sec("Time in stage", "Days candidates spend in each stage (stage exits in the period, drop-outs included)"))
        sg = Rc["stages"]
        if sg:
            rows = [r for r in sg["rows"] if r["n"]]
            hi = next((k for k, r in enumerate(rows) if r["stage"] == sg["bottleneck"]), None)
            ca, cb = st.columns([5, 6], gap="medium")
            with ca:
                show_chart(charts.bars([r["stage"] for r in rows], [r["value"] for r in rows], P, "days", 250,
                                       highlight=hi, text=[fixed(r["value"], 1) for r in rows],
                                       tips=[f"{r['stage']}<br>{s}: {fixed(r['value'], 1)} d · mean {fixed(r['mean'], 1)} d<br>{r['n']} candidates · {r['in_progress']} waiting now" for r in rows]), "rc_stage")
            with cb:
                table([{"key": "stage", "label": "Stage"}, {"key": "median", "label": "Median", "fmt": lambda v: days(v, 1), "num": True},
                       {"key": "mean", "label": "Mean", "fmt": lambda v: days(v, 1), "num": True}, {"key": "n", "label": "Candidates", "fmt": N0, "num": True},
                       {"key": "in_progress", "label": "Waiting now", "fmt": N0, "num": True},
                       {"key": "in_progress_age", "label": "Waiting (median)", "fmt": DY, "num": True}], rows)
        else:
            H(ui.empty("Add a stage history table (candidate, stage, entered date) to see time in stage."))
    c1, c2 = st.columns(2, gap="medium")
    with c1:
        with panel():
            H(ui.sec("Time to fill by department", f"{S} calendar days, openings filled in the period"))
            table([{"key": "department", "label": "Department"}, {"key": "value", "label": "Days", "fmt": lambda v: fixed(v, 0) if ok(v) else "—", "num": True, "bar": True},
                   {"key": "fills", "label": "Openings", "fmt": N0, "num": True}], t["by_department"])
        with panel():
            H(ui.sec("Time to fill by month", f"{S} for openings filled each month"))
            show_chart(charts.line(months(Rc["ttf_trend"]), [{"name": f"Time to fill ({s})", "values": [r["value"] for r in Rc["ttf_trend"]]}], P, "days", 230), "rc_ttf")
        with panel():
            H(ui.sec("Hiring funnel", "Applications received in the period and how far they got"))
            if Rc["funnel"]:
                table([{"key": "stage", "label": "Stage"}, {"key": "candidates", "label": "Candidates", "fmt": N0, "num": True, "bar": True},
                       {"key": "conversion", "label": "From previous", "fmt": P0, "num": True}], Rc["funnel"]["rows"])
            else:
                H(ui.empty("Needs stage history."))
    with c2:
        with panel():
            H(ui.sec("Source of hire", f"Hires accepted in the period, with time to hire ({s})"))
            table([{"key": "source", "label": "Source"}, {"key": "hires", "label": "Hires", "fmt": N0, "num": True, "bar": True},
                   {"key": "share", "label": "Share", "fmt": P0, "num": True}, {"key": "tth", "label": "Time to hire", "fmt": DY, "num": True}], Rc["sources"])
        with panel():
            H(ui.sec("Time to fill distribution"))
            show_chart(charts.bars([b["bucket"] for b in t["buckets"]], [b["fills"] for b in t["buckets"]], P, "num", 210,
                                   text=[str(b["fills"]) for b in t["buckets"]]), "rc_dist")
            H(ui.sec("Longest to fill"))
            table([{"key": "requisition", "label": "Requisition"}, {"key": "department", "label": "Department"},
                   {"key": "days", "label": "Days", "fmt": N0, "num": True},
                   {"key": "hold_days", "label": "Hold days", "fmt": lambda v: num(v) if v else "", "num": True, "muted": True}], t["longest"], max_rows=8)
            if t["flagged_holds"]:
                H(ui.sec("Openings with hold time (flagged)", "Hold time not subtracted. Change this under Definitions."))
                table([{"key": "requisition", "label": "Requisition"}, {"key": "department", "label": "Department"},
                       {"key": "days", "label": "Days incl. hold", "fmt": N0, "num": True}, {"key": "hold_days", "label": "Hold days", "fmt": N0, "num": True}],
                      t["flagged_holds"])
    pr = Rc["productivity"]
    if pr:
        with panel():
            H(ui.sec("Time to productivity by start cohort", f"Days from start date to reaching target performance. Departments with ramp data: {', '.join(pr['departments'])}."))
            table([{"key": "quarter", "label": "Start quarter", "fmt": D.quarter_label}, {"key": "starts", "label": "Starters", "fmt": N0, "num": True},
                   {"key": "reached", "label": "Reached target", "fmt": N0, "num": True}, {"key": "ramping", "label": "Still ramping", "fmt": N0, "num": True},
                   {"key": "left_before", "label": "Left before target", "fmt": N0, "num": True},
                   {"key": "median_days", "label": "Median days", "fmt": DY, "num": True}], pr["cohorts"])
    rq = Rc.get("requisitions")
    if rq:
        H(ui.mini([("requisitions opened", num(rq["opened"])), ("openings filled", num(rq["filled"])), ("cancelled", num(rq["cancelled"])),
                   ("on hold now", num(rq["on_hold_now"])), ("cost per hire", money(rq["cost_per_hire"], SYM))]))


SHORT_METHODS = {"monthly": "Monthly average", "daily": "Daily average", "month_end_13": "13 month-end points",
                 "month_end_12": "Month-end points", "two_point": "Start and end (two-point)"}


def page_workforce():
    P_, W = R["prior"], R["workforce"]
    tab_insights("workforce")
    tiles = [
        {"label": "Headcount", "value": num(W["headcount"]), "cur": W["headcount"], "prev": g(P_, "workforce", "headcount"), "cap": "end of period"},
        {"label": "Average headcount", "value": num(W["avg_hc"], 1), "cur": W["avg_hc"], "prev": g(P_, "workforce", "avg_hc")},
        {"label": "Growth in period", "value": pct(W["growth"], 1), "cap": f"YoY {pct(W['growth_yoy'], 1)}"},
        {"label": "FTE", "value": num(W["fte"], 1), "cur": W["fte"], "prev": g(P_, "workforce", "fte")},
        {"label": "Part-time", "value": pct(W["part_time"]["share"], 0), "cur": W["part_time"]["share"], "prev": g(P_, "workforce", "part_time", "share"), "kind": "pp"},
        {"label": "Contingent workers", "value": pct(W["contingent"]["share"], 1), "cur": W["contingent"]["share"],
         "prev": g(P_, "workforce", "contingent", "share"), "kind": "pp", "cap": f"{num(W['contingent']['count'])} people"}]
    if W["vacancy"]:
        tiles.append({"label": "Vacancy rate", "value": pct(W["vacancy"]["rate"]), "cur": W["vacancy"]["rate"], "prev": g(P_, "workforce", "vacancy", "rate"),
                      "kind": "pp", "inverse": True, "cap": f"{W['vacancy']['open']} open"})
    H(ui.kpis(tiles))
    H(ui.defn(f"Headcount counts distinct people employed on the date ({', '.join(ST['scope_types'])}). Average headcount: {AVG_HC_METHODS[ST['avg_hc_method']]}. "
              f"Part-time: {'FTE below 1.0' if ST['part_time_rule'] == 'fte' else 'contract hours field'}"
              + (f" ({W['part_time']['disagree']} people differ between the FTE and contract definitions)." if W["part_time"]["disagree"] else ".")))
    mv, comp = W["movement"], W["composition"]
    c1, c2 = st.columns([5, 7], gap="medium")
    with c1:
        with panel():
            H(ui.sec("Average headcount, every method", "Mixing methods between reports makes rates inconsistent; the one in use is marked."))
            table([{"key": "label", "label": "Method"}, {"key": "value", "label": "Average", "fmt": N1, "num": True}, {"key": "used", "label": "", "muted": True}],
                  [{**r, "label": SHORT_METHODS[r["method"]], "used": "In use" if r["method"] == ST["avg_hc_method"] else ""} for r in W["avg_methods"]])
        with panel():
            items = [("Opening headcount", mv["opening"]), ("+ Hires (incl. rehires)", mv["hires"]), ("− Exits", mv["exits"])]
            if mv["last_day_leavers"]:
                items.append(("+ Leavers whose last day was the final day (still counted)", mv["last_day_leavers"]))
            items.append(("= Closing headcount", mv["closing"]))
            H(ui.sec("Headcount movement", "Opening + hires − exits = closing. If it doesn't balance, records are missing or dates are wrong."))
            table([{"key": "k", "label": ""}, {"key": "v", "label": "People", "fmt": N0, "num": True}], [{"k": k, "v": v} for k, v in items])
            H(f'<div class="pl-sub" style="margin-top:8px">{ui.chip("good", "Balances") if mv["balanced"] else ui.chip("bad", "Does not balance by " + num(mv["difference"]))} '
              f'{mv["rehires"]} of the hires were rehires (counted as one exit and one hire).</div>')
    with c2:
        with panel():
            H(ui.sec("Workforce composition", f"Share of headcount on {D.label(R['meta']['pe'])}. Groups under {MG} people are suppressed."))
            dim = st.selectbox("Breakdown", list(comp), format_func=lambda k: comp[k]["label"], key=fresh("comp_dim", comp), label_visibility="collapsed")
            table([{"key": "value", "label": comp[dim]["label"]}, {"key": "count", "label": "People", "fmt": N0, "num": True, "bar": True},
                   {"key": "share", "label": "Share", "fmt": P1, "num": True}], comp[dim]["rows"])
    if W["movement_by_department"]:
        with panel():
            H(ui.sec("Movement by department", "Internal transfers move people between departments but are not company exits."))
            table([{"key": "department", "label": "Department"}, {"key": "opening", "label": "Opening", "fmt": N0, "num": True},
                   {"key": "hires", "label": "Hires", "fmt": N0, "num": True}, {"key": "transfers_in", "label": "Transfers in", "fmt": N0, "num": True},
                   {"key": "transfers_out", "label": "Transfers out", "fmt": N0, "num": True}, {"key": "exits", "label": "Exits", "fmt": N0, "num": True},
                   {"key": "closing", "label": "Closing", "fmt": N0, "num": True},
                   {"key": "balanced", "label": "Check", "raw": lambda v, r: ui.chip("good", "OK") if v else ui.chip("bad", "Off"), "sensitive": False}],
                  W["movement_by_department"])
    org = W["org"]
    nts = []
    if org["unflagged_with_reports"]:
        nts.append(f"{org['unflagged_with_reports']} people have direct reports but no manager flag (acting or interim managers?).")
    if org["flagged_without_reports"]:
        nts.append(f"{org['flagged_without_reports']} people are flagged as managers but have no active direct reports.")
    if org["orphans"]:
        nts.append(f"{org['orphans']} people report to a manager ID that is not an active employee: {', '.join(org['orphan_ids'][:5])}.")
    nts.append(f"{org['in_cycle']} people are in a reporting loop." if org["in_cycle"] else "No reporting loops found in the manager data.")
    with panel():
        H(ui.sec("Managers, span of control and layers", "Who counts as a manager is set under Definitions. Spans exclude managers with no direct reports.")
          + ui.mini([("people managers", num(org["managers"])), ("individual contributors", num(org["ics"])),
                     ("manager : IC ratio", f"1 : {fixed(1 / org['manager_ratio'], 1)}" if ok(org["manager_ratio"]) and org["manager_ratio"] else "—"),
                     ("span of control (median)", num(org["span_median"], 1)), ("span (mean)", num(org["span_mean"], 1)),
                     ("ICs per manager (variant)", num(org["span_variant"], 1)), ("layers from the top", num(org["layers"])),
                     ("managers with no reports", num(org["zero_report_managers"]))]))
        a, b = st.columns(2)
        with a:
            show_chart(charts.bars([x["band"] for x in org["span_bands"]], [x["managers"] for x in org["span_bands"]], P, "num", 210, "max",
                                   [str(x["managers"]) for x in org["span_bands"]], [f"{x['managers']} managers with {x['band']} reports" for x in org["span_bands"]]), "wf_span")
            H('<div class="pl-sub" style="text-align:center">Direct reports per manager</div>')
        with b:
            show_chart(charts.bars([f"Layer {x['layer']}" for x in org["layer_counts"]], [x["people"] for x in org["layer_counts"]], P, "num", 210,
                                   text=[str(x["people"]) for x in org["layer_counts"]]), "wf_layers")
            H('<div class="pl-sub" style="text-align:center">People in each layer from the top</div>')
        H(ui.notes([E(n) for n in nts]))
    tn, ag = W["tenure"], W["age"]
    a, b = st.columns(2, gap="medium")
    with a:
        with panel():
            H(ui.sec("Tenure", f"Mean {years(tn['mean'])}, median {years(tn['median'])} (from {'adjusted service date' if ST['tenure_from'] == 'original' else 'latest hire date'})"))
            show_chart(charts.bars([x["band"] for x in tn["bands"]], [x["count"] for x in tn["bands"]], P, "num", 230, "max", [str(x["count"]) for x in tn["bands"]]), "wf_ten")
    with b:
        with panel():
            H(ui.sec("Age profile", f"Mean age {num(ag['mean'], 1)}; {ag['unknown']} unknown. Sensitive data: restrict access." if ag else "No birth dates provided."))
            if ag:
                show_chart(charts.bars([x["band"] for x in ag["bands"]], [0 if x["suppressed"] else x["count"] for x in ag["bands"]], P, "num", 230, "max",
                                       [f"<{MG}" if x["suppressed"] else str(x["count"]) for x in ag["bands"]]), "wf_age")
    pln = W["plan"]
    if pln:
        with panel():
            H(ui.sec("Headcount vs plan", f"Actual vs planned {pln['unit']} at each month-end"))
            show_chart(charts.line(months(pln["months"]), [{"name": "Actual", "values": [r["actual"] for r in pln["months"]]},
                                                           {"name": "Plan", "values": [r["planned"] for r in pln["months"]], "cls": "s2", "dash": True}], P, "num", 240), "wf_plan")
            table([{"key": "department", "label": f"Department ({D.month_label(pln['latest_month'])})"}, {"key": "planned", "label": "Plan", "fmt": N0, "num": True},
                   {"key": "actual", "label": "Actual", "fmt": N0, "num": True},
                   {"key": "variance", "label": "Variance", "fmt": lambda v: num(v) if v <= 0 else "+" + num(v), "num": True},
                   {"key": "variance_pct", "label": "Variance %", "fmt": lambda v: pct(v, 0, True), "num": True}], pln["by_department"])
    if W["vacancy"] and W["vacancy"]["by_department"]:
        with panel():
            H(ui.sec("Open positions by department", "Approved requisitions not yet filled" + ("" if ST["vacancy_include_hold"] else "; on-hold requisitions excluded")))
            table([{"key": "department", "label": "Department"}, {"key": "open", "label": "Open positions", "fmt": N0, "num": True, "bar": True}], W["vacancy"]["by_department"])


def page_turnover():
    P_, T, ann = R["prior"], R["turnover"], ST["annualisation"]
    tab_insights("turnover")
    H(ui.kpis([
        {"label": f"Turnover, annualised ({ann})", "value": pct(T["annualised"]), "cur": T["annualised"], "prev": g(P_, "turnover", "annualised"), "kind": "pp", "inverse": True},
        {"label": "Turnover in period (raw)", "value": pct(T["rate"]), "cap": f"{T['exits']} exits"},
        {"label": "Voluntary, annualised", "value": pct(T["voluntary_annualised"]), "cur": T["voluntary_annualised"],
         "prev": g(P_, "turnover", "voluntary_annualised"), "kind": "pp", "inverse": True},
        {"label": "Regretted leavers", "value": num(T["regretted"]), "cur": T["regretted"], "prev": g(P_, "turnover", "regretted"), "kind": "num", "inverse": True,
         "cap": f"{pct(T['regretted_share'], 0)} of voluntary" if ok(T["regretted_share"]) else ""},
        {"label": "Retention", "value": pct(T["retention"]["rate"]), "cur": T["retention"]["rate"], "prev": g(P_, "turnover", "retention", "rate"), "kind": "pp"},
        {"label": "Stability index", "value": pct(T["stability"]["rate"]), "cur": T["stability"]["rate"], "prev": g(P_, "turnover", "stability", "rate"), "kind": "pp",
         "help": "Retention of people with at least a year's service at the start of the period."},
        {"label": f"Early turnover ({T['early']['days']} days)", "value": pct(T["early"]["rate"]), "cur": T["early"]["rate"], "prev": g(P_, "turnover", "early", "rate"),
         "kind": "pp", "inverse": True}]))
    H(ui.defn(f"Turnover = exits ÷ average headcount for the same population and period ({num(T['avg_hc'], 1)}). Exits counted on termination date"
              + (f"; {', '.join(ST['excluded_exit_types'])} excluded ({T['excluded_exits']} exits)" if ST["excluded_exit_types"] else "")
              + f". Annualised = {'period rate × 12 ÷ months' if ann == 'simple' else '1 − (1 − period rate)^(12 ÷ months)'} over {num(T['months'], 1)} months. "
              "Retention counts people present at the start who are still employed at the end; new hires are excluded, so it is not 1 − turnover."))
    tr, seg = T["trend"], T["segments"]
    a, b = st.columns([7, 5], gap="medium")
    with a:
        with panel():
            H(ui.sec("Turnover by month", "Monthly rate and the rolling 12-month rate"))
            show_chart(charts.line(months(tr), [{"name": "Monthly rate", "values": [r["rate"] for r in tr], "cls": "s2", "width": 1.6},
                                                {"name": "Rolling 12 months", "values": [r["rolling_12m"] for r in tr]}], P, "pct", 270), "to_trend")
    with b:
        with panel():
            H(ui.sec("Exits by type"))
            table([{"key": "type", "label": "Type"}, {"key": "exits", "label": "Exits", "fmt": N0, "num": True, "bar": True},
                   {"key": "rate", "label": "Rate", "fmt": P1, "num": True}], T["by_type"])
            H(ui.sec("Top leaving reasons"))
            table([{"key": "reason", "label": "Reason"}, {"key": "exits", "label": "Exits", "fmt": N0, "num": True},
                   {"key": "voluntary", "label": "Voluntary", "fmt": N0, "num": True}], T["reasons"], max_rows=8)
    with panel():
        H(ui.sec("Turnover by segment", f"Exits use the segment at the time of exit; the denominator is that segment's average headcount. "
                                        f"Groups under {MG} people are suppressed; groups under 20 are volatile."))
        dim = st.selectbox("Segment", list(seg), format_func=lambda k: seg[k]["label"], key=fresh("seg_dim", seg), label_visibility="collapsed")
        table([{"key": "value", "label": seg[dim]["label"]}, {"key": "avg_hc", "label": "Avg headcount", "fmt": N1, "num": True},
               {"key": "exits", "label": "Exits", "fmt": N0, "num": True}, {"key": "annualised", "label": "Annualised rate", "fmt": P1, "num": True, "bar": True},
               {"key": "vs_company", "label": "vs company", "fmt": lambda v: f"{fixed(v, 1)}×" if ok(v) else "—", "num": True},
               {"key": "top_reason", "label": "Top reason", "muted": True, "fmt": lambda v: v or ""}, {"key": "flag", "label": "", "muted": True, "sensitive": False}],
              [{**r, "flag": "Volatile" if r["volatile"] and not r["suppressed"] else ""} for r in seg[dim]["rows"]], max_rows=40)
    sv, e, lt = T["survival"], T["early"], T["leaver_tenure"]
    curves = [{"name": "All hires", "curve": sv["curve"]}] + [{"name": x["value"], "curve": x["curve"]} for x in sv["by_department"][:2]]
    a, b = st.columns(2, gap="medium")
    with a:
        with panel():
            H(ui.sec("Survival after hire (Kaplan–Meier)", f"Probability a hire is still employed N months later. {sv['hires']} hires in the last five years; "
                                                           "people still employed are censored, not dropped."))
            show_chart(charts.survival(curves, P), "to_surv")
            H(ui.mini([("still here at 3 months", pct(sv["s3"], 0)), ("at 12 months", pct(sv["s12"], 0)), ("at 24 months", pct(sv["s24"], 0)),
                       ("median survival", f"{sv['median_months']} months" if sv["median_months"] is not None else "over 36 months")]))
    with b:
        with panel():
            H(ui.sec("Early turnover by hire quarter", f"Left within {e['days']} days of starting. A cohort is reported once everyone has had {e['days']} days."))
            table([{"key": "quarter", "label": "Hire quarter", "fmt": D.quarter_label}, {"key": "hires", "label": "Hires", "fmt": N0, "num": True},
                   {"key": "left", "label": f"Left in {e['days']} days", "fmt": N0, "num": True}, {"key": "rate", "label": "Rate", "fmt": P0, "num": True},
                   {"key": "status", "label": "", "muted": True}], [{**x, "status": "" if x["mature"] else "Not yet mature"} for x in e["cohorts"]])
        with panel():
            H(ui.sec("Tenure of leavers", f"Median {years(lt['median'])}, mean {years(lt['mean'])}. A falling median points to onboarding or early-career problems."))
            show_chart(charts.bars([D.quarter_label(x["quarter"]) for x in lt["trend"]], [x["median_years"] for x in lt["trend"]], P, "num", 200,
                                   text=[fixed(x["median_years"], 1) if ok(x["median_years"]) else "" for x in lt["trend"]]), "to_lt")


def page_absence():
    P_, A, TA = R["prior"], R["absence"], R["time"]
    if not A and not TA:
        H(ui.empty("Add an absence table (employee, type, start, end) and/or timesheets to see absence and time metrics."))
        return
    tab_insights("absence")
    if A:
        tiles = [
            {"label": "Absence rate", "value": pct(A["rate"], 2), "cur": A["rate"], "prev": g(P_, "absence", "rate"), "kind": "pp", "inverse": True},
            {"label": "Days lost per employee", "value": num(A["days_per_employee_annualised"], 1), "cur": A["days_per_employee_annualised"],
             "prev": g(P_, "absence", "days_per_employee_annualised"), "kind": "num", "inverse": True, "cap": "a year"},
            {"label": "Frequency (spells per employee)", "value": num(A["frequency_annualised"], 2), "cur": A["frequency_annualised"],
             "prev": g(P_, "absence", "frequency_annualised"), "kind": "num", "inverse": True, "cap": "a year"},
            {"label": "Long-term share", "value": pct(A["long_term_share"], 0), "cur": A["long_term_share"], "prev": g(P_, "absence", "long_term_share"),
             "kind": "pp", "cap": f"> {A['threshold']} working days"}]
        if TA and TA.get("rows"):
            tiles += [{"label": "Avg weekly hours", "value": num(TA["avg_weekly_hours"], 1), "cap": f"{num(TA['hours_per_fte_week'], 1)} per FTE"},
                      {"label": "Late starts", "value": pct(TA["tardiness"], 1), "cur": TA["tardiness"], "prev": g(P_, "time", "tardiness"), "kind": "pp", "inverse": True},
                      {"label": "Schedule adherence", "value": pct(TA["adherence"], 1), "cur": TA["adherence"], "prev": g(P_, "time", "adherence"), "kind": "pp"}]
        H(ui.kpis(tiles))
        H(ui.defn(f"Absence rate = unplanned absence days ÷ (average headcount × {A['working_days']} working days). Unplanned types: "
                  f"{', '.join(A['unplanned_types']) or 'none found'}. Planned leave ({', '.join(A['planned_types']) or 'none'}) is excluded. "
                  "Consecutive absences with no working day between them count as one spell."))
        wk = [w for w in A["weekday"] if w["day"] not in ("Sat", "Sun") or w["spells"]]
        a, b = st.columns([7, 5], gap="medium")
        with a:
            with panel():
                H(ui.sec("Absence rate by month"))
                show_chart(charts.line(months(A["trend"]), [{"name": "Absence rate", "values": [r["rate"] for r in A["trend"]], "area": True}], P, "pct", 250), "ab_trend")
            with panel():
                H(ui.sec("By department", "Department on the first day of each absence"))
                table([{"key": "department", "label": "Department"}, {"key": "rate", "label": "Absence rate", "fmt": lambda v: pct(v, 2), "num": True, "bar": True},
                       {"key": "days_per_employee", "label": "Days per employee", "fmt": N1, "num": True}, {"key": "spells", "label": "Spells", "fmt": N0, "num": True}],
                      A["by_department"])
        with b:
            with panel():
                H(ui.sec("By absence type", "All types, including planned leave (not in the rate)"))
                table([{"key": "type", "label": "Type"}, {"key": "kind", "label": "", "muted": True},
                       {"key": "days", "label": "Days in period", "fmt": N0, "num": True, "bar": True}],
                      [{**r, "kind": "Unplanned" if r["unplanned"] else "Planned"} for r in A["by_type"]])
            with panel():
                H(ui.sec("Day spells start", "Unplanned spells starting in the period"))
                show_chart(charts.bars([w["day"] for w in wk], [w["share"] for w in wk], P, "pct", 200, "max", [pct(w["share"], 0) for w in wk]), "ab_wd")
                H(ui.sec("Spell length"))
                show_chart(charts.bars([x["band"].replace(" days", "d").replace(" day", "d") for x in A["spell_lengths"]], [x["spells"] for x in A["spell_lengths"]],
                                       P, "num", 200, text=[str(x["spells"]) for x in A["spell_lengths"]],
                                       tips=[f"{x['band']}: {x['spells']} spells" for x in A["spell_lengths"]]), "ab_len")
    if TA and TA.get("rows"):
        with panel():
            H(ui.sec("Time and attendance", f"Timesheets cover {D.label(TA['coverage'][0])} – {D.label(TA['coverage'][1])}. "
                                            f"Late = clock-in more than {TA['grace_minutes']} minutes after scheduled start.")
              + ui.mini([("shifts", f"{TA['shifts']:,}"), ("people", num(TA["people"])), ("hours per FTE-week", num(TA["hours_per_fte_week"], 1)),
                         ("vs scheduled hours", pct(TA["vs_schedule"], 1, True)), ("overtime share", pct(TA["overtime_share"], 1))]))
            table([{"key": "department", "label": "Department"}, {"key": "people", "label": "People", "fmt": N0, "num": True},
                   {"key": "avg_weekly_hours", "label": "Avg weekly hours", "fmt": N1, "num": True}, {"key": "overtime_share", "label": "Overtime", "fmt": P1, "num": True},
                   {"key": "tardiness", "label": "Late starts", "fmt": P1, "num": True}, {"key": "adherence", "label": "Adherence", "fmt": P1, "num": True}],
                  TA["by_department"])
    elif TA:
        H(ui.empty("Timesheets have no rows in this period."))


def page_talent():
    P_, Pf, Mo, Su = R["prior"], R["performance"], R["mobility"], R["succession"]
    if not (Pf or Mo or Su):
        H(ui.empty("Add performance reviews, job history or succession plans to see talent metrics."))
        return
    tab_insights("talent")
    if Pf:
        H('<div class="pl-h">Performance</div>')
        a, _ = st.columns([1, 4])
        with a:
            st.selectbox("Review cycle", list(reversed(Pf["cycles"])), index=list(reversed(Pf["cycles"])).index(Pf["cycle"]), key=fresh("cycle", Pf["cycles"]))
        tiles = [{"label": "Employees rated", "value": num(Pf["rated"])},
                 {"label": "High performers", "value": pct(Pf["high_performers"]["rate"], 0), "cap": f"rating ≥ {num(Pf['high_threshold'], 1)}"},
                 {"label": "Reviews on time", "value": pct(Pf["completion"]["rate"], 0), "cap": f"{Pf['completion']['missing']} missing"},
                 {"label": "Goals met", "value": pct(Pf["goals"]["rate"], 0)}]
        if Pf["calibration"]:
            ns = Pf["calibration"]["net_shift"]
            tiles.append({"label": "Changed in calibration", "value": pct(Pf["calibration"]["rate"], 0), "cap": f"net {'+' if ns >= 0 else ''}{fixed(ns, 2)}"})
        if Pf["pips"]:
            tiles.append({"label": "PIP success", "value": pct(Pf["pips"]["success_rate"], 0), "cap": f"{Pf['pips']['started']} started"})
        H(ui.kpis(tiles))
        dsr, nb, mg = Pf["distribution"], Pf["ninebox"], Pf["managers"]
        a, b = st.columns(2, gap="medium")
        with a:
            with panel():
                H(ui.sec("Rating distribution", f"Mean rating {fixed(Pf['mean_rating'], 2)}"))
                show_chart(charts.bars([num(x["rating"], 0 if float(x["rating"]).is_integer() else 1) for x in dsr], [x["share"] for x in dsr], P, "pct", 220, "max",
                                       [pct(x["share"], 0) for x in dsr]), "tl_dist")
            with panel():
                H(ui.sec("Ratings by department", f"Groups under {MG} are suppressed"))
                table([{"key": "department", "label": "Department"}, {"key": "rated", "label": "Rated", "fmt": N0, "num": True},
                       {"key": "mean", "label": "Mean rating", "fmt": lambda v: num(v, 2), "num": True},
                       {"key": "high_share", "label": "High performers", "fmt": P0, "num": True}], Pf["by_department"])
        with b:
            with panel():
                H(ui.sec("9-box: performance × potential", f"{nb['assessed']} people assessed" if nb else "No potential ratings in the data")
                  + (ui.nine_box(nb, P) if nb else ""))
            with panel():
                H(ui.sec("Manager rating variance", f"Manager's mean rating minus the organisation's ({fixed(Pf['mean_rating'], 2)}). "
                                                    f"Only managers with at least {mg['min_ratings']} ratings are flagged."))
                table([{"key": "manager", "label": "Manager"}, {"key": "ratings", "label": "Ratings", "fmt": N0, "num": True},
                       {"key": "mean", "label": "Mean", "fmt": lambda v: num(v, 2), "num": True},
                       {"key": "deviation", "label": "Deviation", "fmt": lambda v: f"{'+' if v >= 0 else ''}{fixed(v, 2)}", "num": True},
                       {"key": "status", "label": "", "muted": True, "sensitive": False}],
                      [{**r, "status": "Check" if r["flag"] else ""} for r in mg["rows"] if r["enough"]], max_rows=10)
    if Mo and Mo.get("events") is not None:
        H('<div class="pl-h">Internal mobility and promotion</div>')
        tiles = [{"label": "Promotion rate", "value": pct(Mo["promotion_rate"], 1), "cur": Mo["promotion_rate"], "prev": g(P_, "mobility", "promotion_rate"),
                  "kind": "pp", "cap": f"{Mo['promotions']} promotions"},
                 {"label": "Internal mobility", "value": pct(Mo["mobility_rate"], 1), "cur": Mo["mobility_rate"], "prev": g(P_, "mobility", "mobility_rate"),
                  "kind": "pp", "cap": f"{Mo['movers']} people moved"},
                 {"label": "Lateral moves", "value": pct(Mo["lateral_rate"], 1), "cap": f"{Mo['transfers']} changed department"},
                 {"label": "Time to promotion", "value": years(Mo["time_to_promotion"]["median"]), "cap": "median time in previous level"}]
        if Mo["internal_fill"]:
            tiles.append({"label": "Internal fill rate", "value": pct(Mo["internal_fill"]["rate"], 0), "cur": Mo["internal_fill"]["rate"],
                          "prev": g(P_, "mobility", "internal_fill", "rate"), "kind": "pp", "cap": f"{Mo['internal_fill']['internal']} of {Mo['internal_fill']['fills']}"})
        H(ui.kpis(tiles))
        rule = {"reason": "change reason says promotion", "level": "job level went up", "either": "change reason says promotion or job level went up"}[Mo["promotion_rule"]]
        H(ui.defn(f"Promotion = {rule}. Rates divide events by average headcount. {Mo['administrative']} administrative changes (reorganisation, recoding) are excluded from mobility."))
        a, b = st.columns(2, gap="medium")
        with a:
            with panel():
                H(ui.sec("Promotions by level"))
                table([{"key": "move", "label": "Move"}, {"key": "promotions", "label": "Promotions", "fmt": N0, "num": True, "bar": True},
                       {"key": "median_years", "label": "Median years in level", "fmt": N1, "num": True}], Mo["by_level"])
        with b:
            with panel():
                H(ui.sec("Promotions by department", f"Rate = promotions ÷ the department's average headcount; under {MG} suppressed"))
                table([{"key": "department", "label": "Department"}, {"key": "promotions", "label": "Promotions", "fmt": N0, "num": True},
                       {"key": "rate", "label": "Rate", "fmt": P1, "num": True, "bar": True}, {"key": "moves", "label": "All moves", "fmt": N0, "num": True}],
                      Mo["by_department"])
    if Su:
        with panel():
            H(ui.sec("Succession coverage", f"{Su['critical_roles']} critical roles" + (" (no critical flag in the data, so every role counts)" if Su["all_critical"] else ""))
              + ui.mini([("have a ready-now successor", pct(Su["coverage"], 0)), ("have any successor", pct(Su["any_successor"], 0))]
                        + [(d["band"].lower() + " (best)", str(d["roles"])) for d in Su["distribution"]]))
            table([{"key": "role", "label": "Critical role"}, {"key": "best", "label": "Best readiness"},
                   {"key": "successors", "label": "Named successors", "fmt": N0, "num": True}], [{**r, "best": r["best"] or "No successor"} for r in Su["roles"]], max_rows=25)
            if Su["successors_left"]:
                H(f'<div class="pl-sub">{Su["successors_left"]} named successors have left and are not counted.</div>')


def page_learning():
    P_, L = R["prior"], R["learning"]
    if not L:
        H(ui.empty("Add a learning table (employee, course, enrolment, completion, hours) to see training metrics."))
        return
    co, cp = L["compliance"], L["completion"]
    tab_insights("learning")
    H(ui.kpis([
        {"label": "Training hours per employee", "value": num(L["hours_per_employee_annualised"], 1), "cur": L["hours_per_employee_annualised"],
         "prev": g(P_, "learning", "hours_per_employee_annualised"), "kind": "num", "cap": "a year"},
        {"label": "Course completion", "value": pct(cp["rate"], 0), "cur": cp["rate"], "prev": g(P_, "learning", "completion", "rate"), "kind": "pp"},
        {"label": "Completed on time", "value": pct(cp["on_time_rate"], 0), "cur": cp["on_time_rate"], "prev": g(P_, "learning", "completion", "on_time_rate"), "kind": "pp"},
        {"label": "Mandatory compliance", "value": pct(co["rate"], 0), "cur": co["rate"], "prev": g(P_, "learning", "compliance", "rate"), "kind": "pp",
         "cap": f"{co['required'] - co['compliant']} not compliant"},
        {"label": "Learning cost per employee", "value": money(L["cost_per_employee"], SYM), "cap": "a year"},
        {"label": "Average score", "value": num(L["avg_score"], 0)}]))
    H(ui.defn(f"Hours per employee = training hours completed ÷ average headcount{'' if ST['include_mandatory_hours'] else ' (mandatory courses excluded)'}. "
              f"Completion = completed ÷ enrolments in the period, leaving out {cp['still_open']} enrolments still inside their allowed time. "
              f"Compliance counts people whose every mandatory course is completed and not expired on {D.label(R['meta']['pe'])}."))
    a, b = st.columns(2, gap="medium")
    with a:
        with panel():
            H(ui.sec("Compliance by course"))
            table([{"key": "course", "label": "Course"}, {"key": "required", "label": "Required", "fmt": N0, "num": True},
                   {"key": "valid", "label": "Valid", "fmt": N0, "num": True}, {"key": "rate", "label": "Compliance", "fmt": P0, "num": True, "bar": True}],
                  co["courses"], bar_max=1)
        with panel():
            H(ui.sec("Compliance by department", f"Groups under {MG} suppressed"))
            table([{"key": "department", "label": "Department"}, {"key": "required", "label": "People", "fmt": N0, "num": True},
                   {"key": "rate", "label": "Fully compliant", "fmt": P0, "num": True, "bar": True}], co["by_department"], bar_max=1)
    with b:
        with panel():
            H(ui.sec("Courses in the period"))
            table([{"key": "course", "label": "Course"}, {"key": "kind", "label": "", "muted": True}, {"key": "enrolments", "label": "Enrolled", "fmt": N0, "num": True},
                   {"key": "completed", "label": "Completed", "fmt": N0, "num": True}, {"key": "hours", "label": "Hours", "fmt": N0, "num": True, "bar": True}],
                  [{**r, "kind": "Mandatory" if r["mandatory"] else ""} for r in L["by_course"]])


def page_productivity():
    P_, Fi, Hh = R["prior"], R["finance"], R["hrops"] or {}
    tab_insights("productivity")
    if Fi and Fi.get("months"):
        H(f'<div class="pl-h" style="margin-top:0">Productivity and financial impact</div><div class="pl-sub">{Fi["months"]} months of finance data in the period; '
          'per-FTE figures are annualised</div>')
        H(ui.kpis([
            {"label": "Revenue per FTE", "value": money(Fi["revenue_per_fte"], SYM), "cur": Fi["revenue_per_fte"], "prev": g(P_, "finance", "revenue_per_fte")},
            {"label": "Profit per FTE", "value": money(Fi["profit_per_fte"], SYM), "cur": Fi["profit_per_fte"], "prev": g(P_, "finance", "profit_per_fte")},
            {"label": "Human capital ROI", "value": num(Fi["hcroi"], 2), "cur": Fi["hcroi"], "prev": g(P_, "finance", "hcroi"), "kind": "num"},
            {"label": "Human capital value added", "value": money(Fi["hcva"], SYM), "cur": Fi["hcva"], "prev": g(P_, "finance", "hcva"), "cap": "per FTE"},
            {"label": "Workforce cost ratio", "value": pct(Fi["workforce_cost_ratio"], 1), "cur": Fi["workforce_cost_ratio"], "prev": g(P_, "finance", "workforce_cost_ratio"),
             "kind": "pp", "inverse": True, "cap": "of opex"},
            {"label": "Labour cost per unit", "value": f"{SYM}{fixed(Fi['labour_cost_per_unit'], 2)}" if ok(Fi["labour_cost_per_unit"]) else "—",
             "cur": Fi["labour_cost_per_unit"], "prev": g(P_, "finance", "labour_cost_per_unit"), "inverse": True},
            {"label": "Output per labour hour", "value": num(Fi["output_per_hour"], 2), "cur": Fi["output_per_hour"], "prev": g(P_, "finance", "output_per_hour")}]))
        H(ui.defn(f"HCROI = (revenue − (operating expenses − workforce cost)) ÷ workforce cost. Workforce cost {'includes' if ST['include_contractor_cost'] else 'excludes'} "
                  f"contractors. Average FTE {num(Fi['avg_fte'], 1)}." + (f" Trailing 12 months: revenue per FTE {money(Fi['t12']['revenue_per_fte'], SYM)}, "
                                                                           f"HCROI {num(Fi['t12']['hcroi'], 2)}." if Fi.get("t12") else "")))
        tr = Fi["trend"]
        a, b = st.columns(2, gap="medium")
        with a:
            with panel():
                H(ui.sec("Revenue per FTE by month", "Annualised (month × 12)"))
                show_chart(charts.line(months(tr), [{"name": "Revenue per FTE", "values": [r["revenue_per_fte"] for r in tr], "area": True}], P, "money", 240, SYM), "pr_rev")
        with b:
            with panel():
                H(ui.sec("Human capital ROI by month"))
                show_chart(charts.line(months(tr), [{"name": "HCROI", "values": [r["hcroi"] for r in tr], "cls": "s2"}], P, "num", 240), "pr_roi")
    else:
        H(ui.empty("Add a monthly finance table (revenue, operating expenses, workforce cost) to see revenue per FTE, HCROI and related metrics."))
    H('<div class="pl-h">HR cost and efficiency</div>')
    hr, cs, ob = Hh.get("hr_ratio") or {}, Hh.get("cases"), Hh.get("onboarding")
    tiles = [{"label": "HR staff per 100 FTE", "value": num(hr.get("per_100"), 2), "cap": f"1 per {num(hr.get('employees_per_hr_fte'), 0)} FTE"}]
    if ok(Hh.get("hr_cost_per_employee")):
        tiles += [{"label": "HR cost per employee", "value": money(Hh["hr_cost_per_employee"], SYM), "cur": Hh["hr_cost_per_employee"],
                   "prev": g(P_, "hrops", "hr_cost_per_employee"), "inverse": True, "cap": "a year"},
                  {"label": "HR cost % of opex", "value": pct(Hh["hr_cost_ratio"], 2), "cur": Hh["hr_cost_ratio"], "prev": g(P_, "hrops", "hr_cost_ratio"),
                   "kind": "pp", "inverse": True}]
    if cs:
        tiles += [{"label": "Case resolution (median)", "value": f"{num(cs['median_hours'], 0)} hrs", "cur": cs["median_hours"],
                   "prev": g(P_, "hrops", "cases", "median_hours"), "kind": "num", "inverse": True},
                  {"label": "Resolved without escalation", "value": pct(cs["fcr"], 0), "cur": cs["fcr"], "prev": g(P_, "hrops", "cases", "fcr"), "kind": "pp"}]
    if ob:
        tiles.append({"label": "Onboarding on time", "value": pct(ob["rate"], 0), "cur": ob["rate"], "prev": g(P_, "hrops", "onboarding", "rate"),
                      "kind": "pp", "cap": f"{ob['mature']} hires"})
    H(ui.kpis(tiles))
    H(ui.defn(f"HR departments: {', '.join(hr.get('departments') or []) or 'none found (set them under Definitions)'}. "
              + ("Case resolution excludes time waiting on the employee. " if cs and cs["waiting_excluded"] else "")
              + (f"Onboarding counts hires who finished every task by its due date (default {ST['onboarding_days']} days after start)." if ob else "")))
    a, b = st.columns(2, gap="medium")
    with a:
        if cs:
            with panel():
                H(ui.sec("HR cases by category", f"{cs['closed']} closed in the period; {cs['backlog']} open at the end"))
                table([{"key": "category", "label": "Category"}, {"key": "closed", "label": "Closed", "fmt": N0, "num": True},
                       {"key": "median_hours", "label": "Median hours", "fmt": N0, "num": True, "bar": True},
                       {"key": "escalated", "label": "Escalated", "fmt": N0, "num": True}], cs["by_category"])
    with b:
        if ob:
            with panel():
                H(ui.sec("Onboarding tasks", "Share completed by their due date"))
                table([{"key": "task", "label": "Task"}, {"key": "due", "label": "Hires", "fmt": N0, "num": True},
                       {"key": "rate", "label": "On time", "fmt": P0, "num": True, "bar": True}],
                      sorted(ob["tasks"], key=lambda t: t["rate"] if ok(t["rate"]) else 0), bar_max=1)


def page_definitions():
    st.caption("Start and end points vary between companies, so every definition below is a setting. Changes apply straight away "
               "for this session, and every page states the definition it used.")
    if st.button("Reset all definitions"):
        for k in [k for k in SS.keys() if isinstance(k, str) and k.startswith("d_")]:
            del SS[k]
        st.rerun()
    d = default_settings()

    def init(key, value):
        if key not in SS:
            SS[key] = value
        return key
    c1, c2, c3 = st.columns(3, gap="large")
    with c1:
        st.markdown("**Population**")
        st.multiselect("Employment types in scope", EMPLOYMENT_TYPES, key=init(dkey("scope_types"), d["scope_types"]),
                       help="Most rates exclude contractors and interns. Contractors are always reported as the contingent ratio.")
        st.checkbox("Termination date counts as employed (last working day)", key=init(dkey("term_date_employed"), d["term_date_employed"]))
        st.radio("Tenure for rehires", ["original", "latest"], key=init(dkey("tenure_from"), d["tenure_from"]),
                 format_func={"original": "Keep service (adjusted date)", "latest": "Restart at rehire"}.get)
        st.radio("Part-time means", ["fte", "contract"], key=init(dkey("part_time_rule"), d["part_time_rule"]),
                 format_func={"fte": "FTE below 1.0", "contract": "Contract says part-time"}.get)
        st.markdown("**Headcount and turnover**")
        st.selectbox("Average headcount method", list(AVG_HC_METHODS), key=init(dkey("avg_hc_method"), d["avg_hc_method"]), format_func=AVG_HC_METHODS.get)
        st.radio("Annualisation", ["simple", "compounded"], key=init(dkey("annualisation"), d["annualisation"]),
                 format_func={"simple": "Simple (rate × 12 ÷ months)", "compounded": "Compounded"}.get)
        st.multiselect("Exit types to exclude", EXIT_TYPES, key=init(dkey("excluded_exit_types"), d["excluded_exit_types"]))
        st.checkbox("Count transfers out as department exits", key=init(dkey("dept_transfers_as_exits"), d["dept_transfers_as_exits"]),
                    help="Internal transfers are never company exits.")
        st.selectbox("Early turnover window", [90, 180, 365], key=init(dkey("early_days"), d["early_days"]), format_func=lambda v: f"{v} days")
        st.markdown("**Privacy**")
        st.selectbox("Suppress groups smaller than", [5, 10, 3], key=init(dkey("min_group"), d["min_group"]), format_func=lambda v: f"{v} people",
                     help="Metrics split by demographic, pay or performance can identify individuals. Check what applies in your jurisdiction.")
    with c2:
        st.markdown("**Managers and individual contributors**")
        st.radio("Who counts as a people manager?", ["flag_or_reports", "flag", "reports", "levels"], key=init(dkey("manager_rule"), d["manager_rule"]),
                 format_func={"flag_or_reports": "Manager flag or has direct reports", "flag": "Manager flag only",
                              "reports": "Has at least one direct report", "levels": "By job level"}.get)
        if job_levels:
            st.multiselect("Manager job levels (for 'By job level')", job_levels, key=init(dkey("manager_levels", True), []))
        st.text_input("Always treat as managers", key=init(dkey("force_managers"), ""), placeholder="E10023, E10042")
        st.text_input("Always treat as individual contributors", key=init(dkey("force_ics"), ""))
        st.markdown("**Recruitment**")
        st.selectbox("Time to fill starts at", list(TTF_STARTS), key=init(dkey("ttf_start"), d["ttf_start"]), format_func=TTF_STARTS.get)
        st.selectbox("Time to fill ends at", list(TTF_ENDS), key=init(dkey("ttf_end"), d["ttf_end"]), format_func=TTF_ENDS.get)
        st.radio("Requisitions on hold", ["subtract", "flag"], key=init(dkey("hold_handling"), d["hold_handling"]),
                 format_func={"subtract": "Subtract hold time", "flag": "Flag, don't subtract"}.get)
        st.checkbox("Use sourced date when there is no applied date", key=init(dkey("tth_use_sourced"), d["tth_use_sourced"]))
        st.radio("Report time metrics as", ["median", "mean"], key=init(dkey("stat"), d["stat"]), format_func=str.title, horizontal=True)
        st.checkbox("Count on-hold requisitions as vacancies", key=init(dkey("vacancy_include_hold"), d["vacancy_include_hold"]))
    with c3:
        st.markdown("**Absence and time**")
        if abs_types:
            st.multiselect("Unplanned absence types (in the absence rate)", abs_types,
                           key=init(dkey("unplanned_types", True), [t for t in abs_types if UNPLANNED_AUTO.search(t)]))
        st.number_input("Long-term absence is longer than (working days)", 5, 120, key=init(dkey("long_term_days"), d["long_term_days"]))
        st.multiselect("Working days", D.WEEKDAYS, key=init(dkey("workdays"), [D.WEEKDAYS[i] for i in d["workdays"]]))
        st.number_input("Standard hours per day", 1.0, 24.0, step=0.5, key=init(dkey("hours_per_day"), d["hours_per_day"]))
        st.number_input("Late after (grace minutes)", 0, 60, key=init(dkey("grace_minutes"), d["grace_minutes"]))
        st.markdown("**Performance, learning and mobility**")
        st.selectbox("High performer means rating of at least", [None] + ratings, key=init(dkey("high_rating", True), None),
                     format_func=lambda v: "Top two ratings (default)" if v is None else num(v, 1))
        st.radio("A promotion is", ["either", "reason", "level"], key=init(dkey("promotion_rule"), d["promotion_rule"]),
                 format_func={"either": "Reason says promotion, or level goes up", "reason": "Change reason says promotion", "level": "Job level goes up"}.get)
        st.number_input("Allowed days to finish a course with no due date", 7, 365, key=init(dkey("completion_window_days"), d["completion_window_days"]))
        st.checkbox("Training hours include mandatory courses", key=init(dkey("include_mandatory_hours"), d["include_mandatory_hours"]))
        st.markdown("**Finance and HR operations**")
        st.selectbox("Currency", ["£", "$", "€", "₹", "¥", "A$", "C$", "CHF "], key=init(dkey("currency"), d["currency"]), format_func=str.strip)
        st.checkbox("Workforce cost includes contractors", key=init(dkey("include_contractor_cost"), d["include_contractor_cost"]))
        if departments:
            st.multiselect("HR departments (for the HR-to-employee ratio)", departments,
                           key=init(dkey("hr_departments", True), [x for x in departments if HR_AUTO.search(x)]))
        st.number_input("Onboarding tasks due within (days, when no due date)", 1, 180, key=init(dkey("onboarding_days"), d["onboarding_days"]))
    if R:
        with panel():
            H(ui.sec("Definitions in use") + ui.kv_table(R["meta"]["definitions"]))


def page_data():
    with panel():
        H(ui.sec("Tables found", "Each file or sheet is matched to a table by its name, then by its columns. Fix anything that's wrong below."))
        rows = []
        for key in TABLE_ORDER:
            t, info = TABLES[key], ds.info.get(key)
            if info:
                status = ("Missing required: " + ", ".join(info["missing_required"])) if info["missing_required"] else "Loaded"
                rows.append(f'<tr><td><b>{E(t.label)}</b><span class="pl-unl">{E(t.unlocks)}</span></td><td>{E(info["source"])}</td>'
                            f'<td class="n">{info["rows"]:,}</td><td>{ui.chip("bad" if info["missing_required"] else "good", status)}</td></tr>')
            else:
                rows.append(f'<tr><td>{E(t.label)}<span class="pl-unl">{E(t.unlocks)}</span></td><td class="muted">not provided</td><td></td>'
                            f'<td>{ui.chip("info", "Required" if key == "employees" else "Optional")}</td></tr>')
        H('<div class="pl-tw"><table class="pl-t"><thead><tr><th>Table</th><th>Source</th><th class="n">Rows</th><th>Status</th></tr></thead>'
          f'<tbody>{"".join(rows)}</tbody></table></div>'
          + (f'<div class="pl-def" style="margin-top:10px"><b>Not recognised</b> · {E(", ".join(ds.unrecognised))}. Assign them to a table below.</div>'
             if ds.unrecognised else ""))
    a, b = st.columns([7, 5], gap="medium")
    with a:
        with panel():
            H(ui.sec("Assign files and columns"))
            opts = ["auto"] + TABLE_ORDER + ["ignore"]
            for i, src in enumerate(sources):
                cur = next((k for k, v in ds.info.items() if src.name in v["source"].split(" + ")), None)
                st.selectbox(src.name, opts, key=f"tbl_{data_key}_{i}",
                             format_func=lambda k, cur=cur: f"Automatic ({TABLES[cur].label if cur else 'not recognised'})" if k == "auto"
                             else "Ignore this file" if k == "ignore" else TABLES[k].label)
            if ds.info:
                key = st.selectbox("Check the columns of", list(ds.info), key=fresh(f"colpick_{data_key}", list(ds.info)),
                                   format_func=lambda k: f"{TABLES[k].label} · {len(ds.info[k]['mapping'])} of {len(TABLES[k].columns)} columns matched")
                info, t, headers = ds.info[key], TABLES[key], ds.raw[key]["fields"]
                with st.container():
                    for c in t.columns:
                        opts = ["(auto)", "(none)"] + headers
                        wkey = f"col_{data_key}|{key}|{c.name}"
                        saved = col_store.get((key, c.name), "(auto)")
                        if SS.get(wkey) not in opts or SS.get(wkey) != saved:
                            SS[wkey] = saved if saved in opts else "(auto)"
                        st.selectbox(f"{c.name}{' (required)' if c.required else ''}", opts, key=wkey,
                                     on_change=lambda wk=wkey, k=(key, c.name): col_store.__setitem__(k, SS[wk]),
                                     format_func=lambda h, c=c, info=info: f"Automatic: {info['mapping'].get(c.name) or 'not found'}" if h == "(auto)"
                                     else "Not in my data" if h == "(none)" else h)
                    if info["unused"]:
                        st.caption("Columns not used: " + ", ".join(info["unused"]))
        with panel():
            H(ui.sec("Templates", "One file per table. Only employees is required; every other table unlocks more analysis. Columns marked * are required."))
            st.download_button("Download the blank template (.xlsx)", template_bytes(False), "people_lens_template.xlsx", key="tpl_data")
            H("".join(f'<div style="margin:8px 0"><b>{E(TABLES[k].label)}</b> <span class="pl-sub">({k}.csv)</span><div class="pl-sub" style="margin:2px 0 0">'
                      + " · ".join(f"<code>{E(c.name)}{'*' if c.required else ''}</code>" for c in TABLES[k].columns) + "</div></div>" for k in TABLE_ORDER))
    with b:
        if R:
            with panel():
                H(ui.sec("Data quality checks"))
                if R["quality"]:
                    H(ui.notes([f'{ui.chip("warn" if q["level"] == "warn" else "info", q["area"].replace("_", " "))} {E(q["text"])}' for q in R["quality"]]))
                else:
                    H(ui.empty("No problems found."))
    with panel():
        H(ui.sec("Metric dictionary", "How each number is calculated"))
        rows, area = [], None
        for ar, mname, f, n in METRICS:
            if ar != area:
                rows.append(f'<tr><td colspan="2" style="padding-top:12px"><span class="pl-eyebrow">{E(ar)}</span></td></tr>')
                area = ar
            rows.append(f'<tr><td><b>{E(mname)}</b></td><td>{E(f)}' + (f'<div class="pl-sub" style="margin:2px 0 0">{E(n)}</div>' if n else "") + "</td></tr>")
        H(f'<div class="pl-tw" style="max-height:640px;overflow-y:auto"><table class="pl-t"><tbody>{"".join(rows)}</tbody></table></div>')


# ================================================================ shell
TABS = [("Overview", page_overview), ("Recruitment", page_recruitment), ("Workforce", page_workforce), ("Turnover & retention", page_turnover),
        ("Absence & time", page_absence), ("Performance & talent", page_talent), ("Learning", page_learning), ("Productivity & HR", page_productivity),
        ("Definitions", page_definitions), ("Data", page_data)]
for (name, fn), tab in zip(TABS, st.tabs([t[0] for t in TABS])):
    with tab:
        if R is None and name not in ("Definitions", "Data"):
            H(f'<div class="pl-def"><b>Can\'t show this yet</b> · {E(err or "Load your HR files to begin.")}</div>')
        else:
            fn()
