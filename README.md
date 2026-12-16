# People Lens: HR Analytics Dashboard

[![Live App](https://img.shields.io/badge/Live%20App-Open%20in%20Streamlit-FF4B4B?logo=streamlit&logoColor=white)](https://hr-analytics-dashboard-x3rvukmkfu3yupyhu3ye5e.streamlit.app/)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![Streamlit](https://img.shields.io/badge/Streamlit-App-FF4B4B?logo=streamlit&logoColor=white)
![Plotly](https://img.shields.io/badge/Plotly-Charts-3F4F75?logo=plotly&logoColor=white)
![License](https://img.shields.io/badge/License-BSL--1.0-blue)

A Streamlit dashboard that turns raw HR exports into 64 defined workforce metrics across recruitment, headcount, turnover, absence, performance, learning and productivity, with ranked plain-English insights and an editable PowerPoint briefing.

![Turnover by department](images/turnover_by_department.png)

> ### The bottom line
> Load anything from a single employees file up to 15 linked HR tables, and the app works out which table each file is, maps the columns and calculates every metric for the period you choose, compared with the period before. On the sample company it finds that **Customer Service loses 43% of its people a year, 1.6× the company rate**, mostly citing workload, and that **only 54% of its hires are still there after 12 months**, so the biggest retention gain is in that team's first year.
>
> **[Try the live app](https://hr-analytics-dashboard-x3rvukmkfu3yupyhu3ye5e.streamlit.app/)**: explore the sample company or load your own HR exports.

---

## Why I built this

My HR work at US-Bangla Airlines and ACI PLC gave me the questions behind this project. At ACI I looked after HR operations for more than 900 employees and presented an HR dashboard at the monthly business unit reviews; at US-Bangla I kept flight crew records, schedules and performance reviews. Studying business analytics at Macquarie is what inspired me to build the tool properly: People Lens takes the separate HR exports, works out every metric from a written definition, and turns the result into a briefing a manager can act on.

## Business problem

HR teams hold the data to answer their biggest questions, but it sits in separate exports from the HR system, the applicant tracker, the time clock and the learning platform, and every report defines "turnover" or "time to fill" a little differently. A people leader needs clear, consistent answers to five questions:

1. **Are we keeping our people?** Turnover, retention and where leavers come from.
2. **Can we hire fast enough?** Time to fill, the slowest hiring stages and offer acceptance.
3. **Is the workforce healthy?** Absence, punctuality, training compliance and onboarding.
4. **Are we developing talent fairly?** Ratings, promotions, manager consistency and succession.
5. **What is the workforce worth?** Revenue per FTE and the return on workforce cost.

## What's inside

| Stage | What was done |
|---|---|
| **Loading** | Reads CSV, TSV, Excel (one sheet per table), JSON, public links and Google Sheets. Each file is matched to one of 15 tables by its name, then by its columns |
| **Column mapping** | Over 500 column-name aliases (e.g. `Emp No`, `Date Joined`, `Leaving Date`), day-first or month-first date detection, numbers with currency symbols or commas. Every mapping can be overridden on the Data tab |
| **Workforce model** | Merges overlapping records per person, builds daily headcount, and tracks each person's department, level and manager over time from job history so leavers are counted in the team they left from |
| **Metrics** | 64 metrics with written formulas: headcount, five average-headcount methods, turnover (simple or compounded annualisation), retention, stability, early turnover, Kaplan–Meier survival, time to fill/hire/offer/start, hiring funnel, absence spells, tardiness, compliance, 9-box, calibration, promotions, succession, HCROI and more |
| **Definitions** | Every start and end point is a setting: population in scope, exit types to exclude, who counts as a manager, time-to-fill start and end, unplanned absence types, working days, high-performer threshold, currency and others |
| **Privacy** | Groups under 5 people (configurable) are suppressed in every breakdown |
| **Insights** | Ranked findings (27 on the sample), each with the evidence and a next step, compared with the prior period |
| **Exports** | Editable PowerPoint briefing with native charts, an Excel workbook of every table, a text briefing, and upload templates |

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

## Key insights (sample data, Oct 2025 – Sep 2026)

![Headcount trend](images/headcount_trend.png)

- **Headcount grew 6.8% to 486**, but **annualised turnover rose to 27.8%** (up 1.3 points on the year before). 132 people left; 31% of voluntary leavers were people the company wanted to keep.
- **Turnover is concentrated.** Customer Service (43%) and Operations (34%) are far above the company rate, while Finance, Product and Marketing are under 9%.
- **The first year is where people are lost.** 13% of new hires leave within 90 days, and across the company 69% of hires reach 12 months.

![Survival curves](images/survival_curves.png)

- **Hiring is slow in technical teams.** Roles take a median **31 days** to fill, but **Engineering takes 68 days (2.2×)** and is 11 people (16%) below its workforce plan. **Hiring manager review** is the slowest stage.
- **Only 4% of roles are filled internally**, and only 35% of critical roles have a ready-now successor.

![Recruitment](images/recruitment.png)

- **Compliance is the biggest operational risk.** Only **77%** of employees have every mandatory course valid; Health and safety at work is lowest at **70%**.
- Absence is **3.0%** (7.9 days per employee a year), 29% of it long-term, and **7.5% of shifts start late**.

![Absence and compliance](images/absence_and_compliance.png)

## Recommendations (sample data)

| Finding | Action |
|---|---|
| Customer Service turnover 43%, mostly workload | Stay interviews, workload review and a pay check against the local market |
| 54% of Customer Service hires reach a year | Strengthen induction, training time and early manager contact |
| Engineering takes 68 days to fill and is 16% below plan | Service level for hiring-manager feedback; pre-book interview panels |
| 77% mandatory compliance | Send managers their overdue lists with a deadline before the next audit |
| 35% succession coverage, 4% internal fill | Name successors for every critical role and advertise roles internally first |
| 9 managers rate half a point away from average | Calibrate ratings with evidence before they drive pay |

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
