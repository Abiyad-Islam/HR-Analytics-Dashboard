# Data

`sample/` holds a **synthetic** HR dataset for *Marlow & Finch*, a made-up homewares maker with about 500 staff,
covering Oct 2024 – Sep 2026. The app loads it when no files are uploaded.

| File | Table | Rows | What it holds |
|---|---|---|---|
| `employees.csv` | Employees (required) | 2,018 | One row per employment: hire and termination dates, exit type and reason, regretted flag, employment type, FTE, department, location, job, level, manager, gender, birth date, productive date |
| `job_history.csv` | Job history | 2,347 | Department, job, level and manager changes with the reason |
| `requisitions.csv` | Requisitions | 342 | Requested, approved, posted, filled and closed dates, status, openings, hold days, cost |
| `candidates.csv` | Candidates | 7,164 | Source, applied, offer and start dates, offer outcome, internal flag |
| `stage_history.csv` | Stage history | 15,783 | Each candidate's hiring stages with entry and exit dates |
| `absence.csv` | Absence | 6,711 | Absence type, start and end dates, days and hours |
| `timesheets.csv` | Timesheets | 16,266 | Scheduled and clocked times, worked and overtime hours |
| `learning.csv` | Learning | 4,512 | Course enrolments and completions, mandatory flag, expiry, hours, cost, score |
| `performance.csv` | Performance reviews | 825 | Proposed and final rating, potential, due and completed dates, goals |
| `pips.csv` | Improvement plans | 42 | Start and end dates and outcome |
| `succession.csv` | Succession plans | 25 | Critical roles, named successors and readiness |
| `finance.csv` | Finance | 24 | Monthly revenue, profit, operating expenses, workforce, contractor and HR cost, units, labour hours |
| `workforce_plan.csv` | Workforce plan | 108 | Planned headcount by department and month |
| `hr_cases.csv` | HR cases | 1,351 | Opened and closed times, category, escalation, waiting hours |
| `onboarding.csv` | Onboarding tasks | 1,570 | New-starter tasks with due and completed dates |

## Using your own data

Upload one file per table (named like the files above), or one Excel workbook with a sheet per table.
Only **employees** is required, with at least an employee ID and hire date; every other table unlocks more analysis.
Column names do not have to match exactly: common alternatives such as `Emp No`, `Date Joined` or `Leaving Date`
are recognised, and any mapping can be changed on the app's Data tab. Download a blank template from the sidebar.
