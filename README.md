# People Lens: HR Analytics Dashboard

[![Live App](https://img.shields.io/badge/Live%20App-Open%20in%20Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://hr-analytics-dashboard-x3rvukmkfu3yupyhu3ye5e.streamlit.app/)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-Charts-3F4F75?logo=plotly&logoColor=white)
![License](https://img.shields.io/badge/License-BSL--1.0-blue)

People Lens turns raw HR exports into a finished workforce report. Load the files your HR systems already produce, and the app links them, calculates 64 defined metrics, ranks what needs attention and exports an editable PowerPoint briefing.

![People Lens overview tab, showing sample data](images/app_overview.png)

> ### Why it's useful
> - **It automates the HR report.** Joining files, calculating metrics, comparing periods and building the slides are done for you.
> - **It settles the definitions.** Every metric has a written formula, and the rules can be changed to match your company.
> - **It costs very little to run.** It uses free, open-source Python libraries, needs no database or system integration and can be hosted for free.
>
> **[Try the live app](https://hr-analytics-dashboard-x3rvukmkfu3yupyhu3ye5e.streamlit.app/)** with the sample company or your own HR exports.

> **The demo uses sample data.** It is synthetic and comes from a made-up company called Marlow & Finch. Every number and chart in this repository shows what the app produces. None of it describes a real company or real employees.

---

## Why I built this

My HR work at US-Bangla Airlines and ACI PLC gave me the questions behind this project. At ACI I looked after HR operations for more than 900 employees and presented an HR dashboard at the monthly business unit reviews; at US-Bangla I kept flight crew records, schedules and performance reviews. Studying business analytics at Macquarie is what inspired me to build the tool properly: People Lens takes the separate HR exports, works out every metric from a written definition, and turns the result into a briefing a manager can act on.

## The problem it solves

HR data usually sits in separate exports from the HR system, the applicant tracker, the time clock and the learning platform, and every report defines "turnover" or "time to fill" a little differently. The same manual steps are repeated for every report:

| By hand | With People Lens |
|---|---|
| Match and join the exports | Recognises 15 HR tables by file name and columns, and links them |
| Agree on the formulas | 64 metrics with written definitions, and settings you can change |
| Compare with the last period | Calculated automatically for the period you choose |
| Find what needs attention | Ranked findings, each with the evidence and a next step |
| Check the data | Data-quality issues are listed on the Data tab |
| Build the slides | Exports an editable PowerPoint briefing, an Excel workbook and a text summary |

## What it costs to run

| Need | What it takes |
|---|---|
| **Software** | Open-source Python libraries, with no licence fees |
| **Hosting** | Free on Streamlit Community Cloud, or run it on your own computer |
| **Integration** | None. It reads the exports your HR systems already produce |
| **Setup** | Use the live link, or install and start it with two commands |
| **First file** | Only an employees file is required. Each extra file unlocks more metrics |

For real employee data, run it on your own computer instead of the public link, and limit who has access.

## How it works

| Stage | What was done |
|---|---|
| **Loading** | Reads CSV, TSV, Excel (one sheet per table), JSON, public links and Google Sheets. Each file is matched to one of 15 tables by its name, then by its columns |
| **Column mapping** | Over 500 column-name aliases (e.g. `Emp No`, `Date Joined`, `Leaving Date`), day-first or month-first date detection, numbers with currency symbols or commas. Every mapping can be overridden on the Data tab |
| **Workforce model** | Merges overlapping records per person, builds daily headcount, and tracks each person's department, level and manager over time from job history so leavers are counted in the team they left from |
| **Metrics** | 64 metrics with written formulas: headcount, five average-headcount methods, turnover (simple or compounded annualisation), retention, stability, early turnover, Kaplan–Meier survival, time to fill/hire/offer/start, hiring funnel, absence spells, tardiness, compliance, 9-box, calibration, promotions, succession, HCROI and more |
| **Definitions** | Every start and end point is a setting: population in scope, exit types to exclude, who counts as a manager, time-to-fill start and end, unplanned absence types, working days, high-performer threshold, currency and others |
| **Privacy** | Groups under 5 people (configurable) are suppressed in every breakdown |
| **Insights** | Ranked findings, each with the evidence and a next step, compared with the prior period |
| **Exports** | Editable PowerPoint briefing with native charts, an Excel workbook of every table, a text briefing, and upload templates |

![File matching on the sample data](images/app_file_matching.png)

*The app matching the sample files to HR tables. Any match can be changed on the Data tab.*

![Definitions tab](images/app_definitions.png)

*Every definition is a setting, and changes apply straight away.*

## Interactive app

**[Open the live app](https://hr-analytics-dashboard-x3rvukmkfu3yupyhu3ye5e.streamlit.app/)**

The Streamlit app (`app.py`) has ten tabs:

- **Overview:** the top finding, key numbers against the prior period, headcount and hires vs exits, and every insight, filterable by risk, positive and note.
- **Recruitment:** time to fill, hire, offer, start and productivity; funnel; time in stage with the bottleneck; source of hire; longest-open roles.
- **Workforce:** headcount, FTE, part-time and contingent share, movement reconciliation, composition by eight dimensions, span of control and layers, tenure, age, plan vs actual, vacancies.
- **Turnover & retention:** annualised and voluntary turnover, regretted leavers, retention, stability index, rolling 12-month trend, turnover by eight segments, survival curves, early turnover by cohort, tenure of leavers.
- **Absence & time:** absence rate, frequency, long-term share, weekday and spell-length patterns, hours, overtime, late starts and schedule adherence.
- **Performance & talent:** rating distribution, 9-box, manager rating variance, calibration, PIPs, promotions, internal mobility and succession.
- **Learning:** training hours, course completion, mandatory compliance by course and department, learning cost.
- **Productivity & HR:** revenue and profit per FTE, HCROI, HCVA, workforce cost ratio, HR staff ratio and cost, HR case resolution, onboarding completion.
- **Definitions:** every metric setting, applied straight away.
- **Data:** which file became which table, column mapping overrides, templates, data-quality checks and the metric dictionary.

The sidebar holds the data source (sample, upload or links), the period (last 12 months, year to date, last quarter, last month, previous calendar year or a custom range) and the exports.

## Exports

| File | Contents |
|---|---|
| PowerPoint briefing (`.pptx`) | Title, key numbers, top insights, and native, editable charts with a takeaway on each, plus the definitions used |
| All tables (`.xlsx`) | Summary, insights, every breakdown on its own sheet, definitions, data-quality checks and the metric dictionary |
| Briefing (`.txt`) | The ranked insights as plain text, ready to paste |
| Templates (`.xlsx`) | A blank workbook with one sheet per table, or the full sample data |

![Slides exported by the app, using sample data](images/app_powerpoint_export.png)

*Four of the slides People Lens exported from the sample data.*

## Example output (sample data)

These charts come from the synthetic sample company. They show the kind of output the app gives you, and your own files would produce their own version of each one.

| Output | What it tells you |
|---|---|
| ![Turnover by department, sample data](images/turnover_by_department.png) | **Turnover:** which teams lose the most people, and the most common reason given |
| ![Survival curves, sample data](images/survival_curves.png) | **Retention:** how long new hires stay, and when they tend to leave |
| ![Recruitment, sample data](images/recruitment.png) | **Hiring:** how long roles take to fill and which stage slows things down |
| ![Absence and compliance, sample data](images/absence_and_compliance.png) | **Absence and training:** how absence is changing and which mandatory courses are behind |
| ![Headcount trend, sample data](images/headcount_trend.png) | **Headcount:** how the workforce is growing, with hires and exits by month |

## Data

| Table | Key columns | Unlocks |
|---|---|---|
| **Employees** (required) | ID, hire and termination dates, exit type and reason, department, level, manager, FTE | Headcount, turnover, retention, tenure, span of control |
| Job history | Effective date, department, level, manager, change reason | Department at exit, transfers, promotions, mobility |
| Requisitions, Candidates, Stage history | Approved, filled and offer dates, source, stages | Time to fill and hire, funnel, bottlenecks, cost per hire |
| Absence, Timesheets | Absence type and dates, scheduled and clocked times | Absence rate, spells, tardiness, schedule adherence |
| Learning, Performance, PIPs, Succession | Courses, ratings, potential, readiness | Compliance, 9-box, calibration, succession coverage |
| Finance, Workforce plan, HR cases, Onboarding | Monthly revenue and costs, planned headcount, cases, tasks | Revenue per FTE, HCROI, headcount vs plan, HR service |

The repo ships with a **synthetic sample company**, Marlow & Finch (a made-up homewares maker with about 500 staff): 15 tables and about 59,000 rows in [`data/sample`](data/sample). See [`data/README.md`](data/README.md) for every table.

## How to run

```bash
git clone https://github.com/Abiyad-Islam/HR-Analytics-Dashboard.git
cd HR-Analytics-Dashboard
pip install -r requirements.txt

streamlit run app.py
```

Or use the engine directly in Python:

```python
import people_lens as pl

report = pl.run(pl.load_sample())          # or pl.build_dataset(pl.read_folder("my_exports"))
print(report["turnover"]["annualised"])     # 0.278
for i in report["insights"][:3]:
    print(i["title"])
```

To rebuild the README charts: `pip install matplotlib && python scripts/make_readme_charts.py`.

## Honest limitations

- The sample company is **synthetic**. Its figures show what the app does, not real benchmarks.
- Results are only as good as the exports: missing termination dates, missing job history or reused IDs will distort turnover and segment rates. The Data tab lists every quality issue it finds.
- Metrics describe what happened; they do not explain why. Turnover by segment and survival curves show where to look, not the cause.
- Financial metrics (HCROI, revenue per FTE) depend on how finance allocates workforce cost and need agreeing with the finance team.
- Demographic and performance breakdowns are sensitive. Small groups are suppressed, but access to the app should still be restricted.

## Repository structure

```
HR-Analytics-Dashboard/
├── app.py                        # Streamlit app (10 tabs)
├── people_lens/                  # analytics engine
│   ├── schema.py                 #   the 15 tables, columns and aliases
│   ├── loader.py                 #   reading files, matching tables and columns, parsing
│   ├── model.py                  #   settings, employment spells, daily headcount, job history
│   ├── metrics.py                #   every metric section and the period comparison
│   ├── insights.py               #   ranked insights and number formatting
│   ├── dictionary.py             #   how each metric is calculated
│   ├── export.py                 #   PowerPoint, Excel and templates
│   ├── charts.py, ui.py, theme.py
├── data/sample/                  # synthetic sample company (15 CSV files)
├── images/                       # README charts
├── scripts/make_readme_charts.py
├── assets/logo.png
├── requirements.txt
├── LICENSE
└── README.md
```

## Author

**Abiyad Islam**, Master of Business Analytics student at Macquarie University, Sydney, with a background in sales (Oppo Bangladesh) and HR (US-Bangla Airlines, ACI PLC).  
[Portfolio](https://abiyad-islam.github.io/) · [LinkedIn](https://www.linkedin.com/in/abiyadislam) · [GitHub](https://github.com/Abiyad-Islam)

More of my work:
- [Revenue Lens: Sales Analytics Dashboard](https://github.com/Abiyad-Islam/Sales-Analytics): KPIs, a forecast and customer segments from a raw sales export
- [Telco Customer Churn: Prediction & Retention Strategy](https://github.com/Abiyad-Islam/Telco-Customer-Churn-Prediction-Retention-Strategy): a churn model and the business case for a retention campaign

## License

Code released under the [Boost Software License 1.0](LICENSE). The sample data is synthetic and free to reuse.
