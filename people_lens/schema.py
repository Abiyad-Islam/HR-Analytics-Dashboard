"""The 15 HR tables People Lens understands, with column names, kinds and aliases.

Each uploaded file or sheet is matched to one of these tables by its name, then by its columns.
"""
from __future__ import annotations

from dataclasses import dataclass, field

@dataclass(frozen=True)
class Column:
    name: str
    kind: str  # id | text | bool | number | date | month | datetime
    aliases: tuple = ()
    required: bool = False

@dataclass(frozen=True)
class Table:
    key: str
    label: str
    names: tuple
    unlocks: str
    columns: tuple


TABLES: dict[str, Table] = {}

TABLES['employees'] = Table(
    'employees', 'Employees',
    ('employee', 'employees', 'staff', 'people', 'headcount', 'workforce', 'hris'),
    'Headcount, composition, turnover, retention, tenure, span of control',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'employee number', 'employee no', 'person id', 'staff id', 'worker id', 'emp no', 'emp number', 'staff number', 'staff no', 'personnel number', 'payroll number', 'payroll id', 'associate id', 'id'), True),
        Column('hire_date', 'date', ('hire date', 'start date', 'date of hire', 'joining date', 'date joined', 'join date', 'hired'), True),
        Column('original_hire_date', 'date', ('original hire date', 'adjusted service date', 'service date', 'continuous service date', 'seniority date')),
        Column('termination_date', 'date', ('termination date', 'leaving date', 'leave date', 'exit date', 'end date', 'last working day', 'separation date', 'date left')),
        Column('termination_type', 'text', ('termination type', 'exit type', 'leaver type', 'separation type', 'voluntary involuntary')),
        Column('termination_reason', 'text', ('termination reason', 'exit reason', 'leaving reason', 'reason for leaving', 'separation reason')),
        Column('regretted', 'bool', ('regretted', 'regretted flag', 'regrettable', 'regretted loss')),
        Column('employment_type', 'text', ('employment type', 'contract type', 'worker category', 'employee type', 'employment status')),
        Column('worker_type', 'text', ('worker type', 'employee or contractor', 'worker class')),
        Column('fte', 'number', ('fte', 'full time equivalent', 'fte ratio')),
        Column('contract_hours', 'text', ('full time part time', 'ft pt', 'work schedule', 'time type', 'hours type')),
        Column('department', 'text', ('department', 'dept', 'team', 'function', 'division', 'business unit', 'org unit')),
        Column('location', 'text', ('location', 'site', 'office', 'country', 'region')),
        Column('job_code', 'text', ('job code', 'job id', 'position code', 'role code')),
        Column('job_title', 'text', ('job title', 'title', 'position', 'role', 'job name')),
        Column('job_level', 'text', ('job level', 'level', 'grade', 'band', 'pay grade')),
        Column('manager_id', 'id', ('manager id', 'manager', 'line manager', 'reports to', 'supervisor id', 'manager employee id')),
        Column('is_manager', 'bool', ('is manager', 'people manager', 'manager flag', 'is people manager')),
        Column('gender', 'text', ('gender', 'sex')),
        Column('birth_date', 'date', ('birth date', 'date of birth', 'dob')),
        Column('productive_date', 'date', ('productive date', 'ramp complete date', 'fully productive date', 'target reached date', 'time to productivity date')),
    ))

TABLES['job_history'] = Table(
    'job_history', 'Job history',
    ('job history', 'job_history', 'history', 'movements', 'job changes', 'position history', 'career history'),
    'Department at exit, transfers, promotions, internal mobility, time in role',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'employee number', 'person id', 'id'), True),
        Column('effective_from', 'date', ('effective from', 'effective date', 'start date', 'from', 'valid from', 'date'), True),
        Column('effective_to', 'date', ('effective to', 'end date', 'to', 'valid to')),
        Column('department', 'text', ('department', 'dept', 'team', 'function', 'division')),
        Column('location', 'text', ('location', 'site', 'office')),
        Column('job_code', 'text', ('job code', 'job id', 'position code')),
        Column('job_title', 'text', ('job title', 'title', 'position', 'role')),
        Column('job_level', 'text', ('job level', 'level', 'grade', 'band')),
        Column('manager_id', 'id', ('manager id', 'manager', 'line manager', 'reports to')),
        Column('change_reason', 'text', ('change reason', 'reason', 'action', 'event', 'movement type', 'action reason')),
    ))

TABLES['requisitions'] = Table(
    'requisitions', 'Requisitions',
    ('requisition', 'requisitions', 'reqs', 'vacancies', 'vacancy', 'job openings', 'openings', 'positions'),
    'Time to fill, vacancy rate, internal fill rate',
    (
        Column('requisition_id', 'id', ('requisition id', 'req id', 'requisition', 'req', 'vacancy id', 'job opening id'), True),
        Column('department', 'text', ('department', 'dept', 'team', 'function')),
        Column('location', 'text', ('location', 'site', 'office')),
        Column('job_title', 'text', ('job title', 'title', 'position', 'role')),
        Column('requested_date', 'date', ('requested date', 'request date', 'created date', 'raised date', 'created')),
        Column('approved_date', 'date', ('approved date', 'approval date', 'opened date', 'open date', 'date opened')),
        Column('posted_date', 'date', ('posted date', 'posting date', 'published date', 'advertised date')),
        Column('filled_date', 'date', ('filled date', 'date filled', 'offer accepted date', 'fill date')),
        Column('closed_date', 'date', ('closed date', 'close date', 'cancelled date')),
        Column('status', 'text', ('status', 'requisition status', 'req status')),
        Column('openings', 'number', ('openings', 'number of openings', 'positions', 'headcount', 'vacancies')),
        Column('hold_days', 'number', ('hold days', 'days on hold', 'on hold days')),
        Column('fill_source', 'text', ('fill source', 'filled by', 'internal external', 'hire type')),
        Column('recruiting_cost', 'number', ('recruiting cost', 'recruitment cost', 'cost', 'agency fee', 'hiring cost')),
    ))

TABLES['candidates'] = Table(
    'candidates', 'Candidates (tracker)',
    ('candidate', 'candidates', 'applicants', 'applications', 'tracker', 'ats', 'pipeline'),
    'Time to hire, time to offer, time to start, offer acceptance, source of hire',
    (
        Column('candidate_id', 'id', ('candidate id', 'applicant id', 'application id', 'candidate', 'id'), True),
        Column('requisition_id', 'id', ('requisition id', 'req id', 'requisition', 'vacancy id')),
        Column('source', 'text', ('source', 'candidate source', 'channel', 'source of hire')),
        Column('applied_date', 'date', ('applied date', 'application date', 'date applied', 'applied')),
        Column('sourced_date', 'date', ('sourced date', 'date sourced', 'first contact date')),
        Column('offer_date', 'date', ('offer date', 'offer made date', 'offer extended date')),
        Column('offer_status', 'text', ('offer status', 'offer outcome', 'offer result')),
        Column('offer_accepted_date', 'date', ('offer accepted date', 'accepted date', 'acceptance date', 'date accepted')),
        Column('start_date', 'date', ('start date', 'first day', 'joining date')),
        Column('employee_id', 'id', ('employee id', 'emp id', 'hired employee id')),
        Column('is_internal', 'bool', ('is internal', 'internal', 'internal candidate')),
    ))

TABLES['stage_history'] = Table(
    'stage_history', 'Stage history',
    ('stage', 'stages', 'stage history', 'stage_history', 'pipeline history', 'status history'),
    'Time in stage and the hiring funnel',
    (
        Column('candidate_id', 'id', ('candidate id', 'applicant id', 'application id', 'candidate'), True),
        Column('requisition_id', 'id', ('requisition id', 'req id', 'requisition')),
        Column('stage', 'text', ('stage', 'stage name', 'status', 'step'), True),
        Column('entered_date', 'date', ('entered date', 'stage entered date', 'date entered', 'start date', 'entered'), True),
        Column('exited_date', 'date', ('exited date', 'stage exit date', 'date exited', 'end date', 'exited')),
    ))

TABLES['absence'] = Table(
    'absence', 'Absence',
    ('absence', 'absences', 'leave', 'sickness', 'time off', 'attendance absence'),
    'Absence rate, days per employee, frequency, long-term share',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'employee number', 'id'), True),
        Column('absence_type', 'text', ('absence type', 'leave type', 'type', 'reason', 'category'), True),
        Column('start_date', 'date', ('start date', 'from', 'first day', 'date'), True),
        Column('end_date', 'date', ('end date', 'to', 'last day', 'until')),
        Column('days', 'number', ('days', 'duration days', 'working days', 'days lost')),
        Column('hours', 'number', ('hours', 'duration hours', 'hours lost')),
    ))

TABLES['timesheets'] = Table(
    'timesheets', 'Timesheets',
    ('timesheet', 'timesheets', 'time and attendance', 'clock', 'clockings', 'shifts', 'rota'),
    'Hours worked, tardiness, schedule adherence',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'employee number', 'id'), True),
        Column('date', 'date', ('date', 'shift date', 'work date', 'day'), True),
        Column('scheduled_start', 'datetime', ('scheduled start', 'shift start', 'rostered start', 'planned start')),
        Column('scheduled_end', 'datetime', ('scheduled end', 'shift end', 'rostered end', 'planned end')),
        Column('clock_in', 'datetime', ('clock in', 'actual start', 'punch in', 'time in')),
        Column('clock_out', 'datetime', ('clock out', 'actual end', 'punch out', 'time out')),
        Column('scheduled_hours', 'number', ('scheduled hours', 'rostered hours', 'planned hours')),
        Column('worked_hours', 'number', ('worked hours', 'hours worked', 'actual hours', 'hours')),
        Column('overtime_hours', 'number', ('overtime hours', 'overtime', 'ot hours')),
    ))

TABLES['learning'] = Table(
    'learning', 'Learning',
    ('learning', 'training', 'courses', 'lms', 'enrolments', 'enrollments'),
    'Training hours, completion rate, mandatory compliance',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'learner id', 'id'), True),
        Column('course_id', 'id', ('course id', 'course code', 'course', 'module id'), True),
        Column('course_name', 'text', ('course name', 'course title', 'title', 'module')),
        Column('mandatory', 'bool', ('mandatory', 'mandatory flag', 'required', 'compulsory', 'compliance')),
        Column('enrolment_date', 'date', ('enrolment date', 'enrollment date', 'assigned date', 'enrolled', 'assigned')),
        Column('due_date', 'date', ('due date', 'deadline', 'complete by')),
        Column('completion_date', 'date', ('completion date', 'completed date', 'date completed', 'completed')),
        Column('expiry_date', 'date', ('expiry date', 'expiration date', 'valid until', 'expires')),
        Column('hours', 'number', ('hours', 'training hours', 'duration hours', 'learning hours')),
        Column('cost', 'number', ('cost', 'training cost', 'course cost')),
        Column('score', 'number', ('score', 'assessment score', 'result')),
    ))

TABLES['performance'] = Table(
    'performance', 'Performance reviews',
    ('performance', 'reviews', 'ratings', 'appraisals', 'talent review'),
    'Rating distribution, review completion, goals, 9-box, calibration, manager variance',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'id'), True),
        Column('review_cycle', 'text', ('review cycle', 'cycle', 'review period', 'year', 'period'), True),
        Column('manager_id', 'id', ('manager id', 'reviewer id', 'manager', 'reviewer')),
        Column('proposed_rating', 'text', ('proposed rating', 'manager rating', 'pre calibration rating', 'initial rating')),
        Column('final_rating', 'text', ('final rating', 'rating', 'calibrated rating', 'performance rating', 'overall rating')),
        Column('potential', 'text', ('potential', 'potential rating')),
        Column('review_due_date', 'date', ('review due date', 'due date', 'deadline')),
        Column('review_completed_date', 'date', ('review completed date', 'completed date', 'completion date', 'submitted date')),
        Column('goals_set', 'number', ('goals set', 'number of goals', 'goals')),
        Column('goals_met', 'number', ('goals met', 'goals achieved', 'goals completed')),
    ))

TABLES['pips'] = Table(
    'pips', 'Performance improvement plans',
    ('pip', 'pips', 'improvement plans', 'performance improvement'),
    'PIP rate and success rate',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'id'), True),
        Column('start_date', 'date', ('start date', 'pip start', 'date started'), True),
        Column('end_date', 'date', ('end date', 'pip end', 'closed date')),
        Column('outcome', 'text', ('outcome', 'result', 'status')),
    ))

TABLES['finance'] = Table(
    'finance', 'Finance (monthly)',
    ('finance', 'financials', 'p&l', 'pnl', 'revenue', 'financial'),
    'Revenue and profit per FTE, HCROI, HCVA, workforce cost ratio, labour cost per unit, HR cost',
    (
        Column('month', 'month', ('month', 'period', 'date', 'month start'), True),
        Column('revenue', 'number', ('revenue', 'sales', 'turnover', 'income')),
        Column('operating_profit', 'number', ('operating profit', 'ebit', 'profit', 'operating income')),
        Column('operating_expenses', 'number', ('operating expenses', 'opex', 'total costs', 'operating costs')),
        Column('workforce_cost', 'number', ('workforce cost', 'people cost', 'staff cost', 'payroll cost', 'employee cost')),
        Column('contractor_cost', 'number', ('contractor cost', 'contingent cost', 'agency cost', 'contractors')),
        Column('hr_cost', 'number', ('hr cost', 'hr department cost', 'people team cost', 'hr spend')),
        Column('units_produced', 'number', ('units produced', 'units', 'output', 'volume')),
        Column('labour_cost', 'number', ('labour cost', 'labor cost', 'direct labour cost')),
        Column('labour_hours', 'number', ('labour hours', 'labor hours', 'hours worked', 'production hours')),
    ))

TABLES['plan'] = Table(
    'plan', 'Workforce plan',
    ('plan', 'workforce plan', 'budget', 'headcount plan', 'hc plan'),
    'Headcount vs plan',
    (
        Column('month', 'month', ('month', 'period', 'date'), True),
        Column('department', 'text', ('department', 'dept', 'team', 'function')),
        Column('planned_headcount', 'number', ('planned headcount', 'plan headcount', 'budget headcount', 'planned hc', 'headcount')),
        Column('planned_fte', 'number', ('planned fte', 'plan fte', 'budget fte', 'fte')),
    ))

TABLES['succession'] = Table(
    'succession', 'Succession plans',
    ('succession', 'successors', 'succession plan', 'bench'),
    'Succession coverage (bench strength)',
    (
        Column('role_id', 'id', ('role id', 'position id', 'role', 'critical role id'), True),
        Column('role_name', 'text', ('role name', 'position', 'title', 'critical role')),
        Column('critical', 'bool', ('critical', 'critical role', 'is critical', 'key role')),
        Column('successor_id', 'id', ('successor id', 'successor', 'candidate id', 'employee id')),
        Column('readiness', 'text', ('readiness', 'ready', 'readiness band', 'successor readiness')),
    ))

TABLES['hr_cases'] = Table(
    'hr_cases', 'HR cases',
    ('case', 'cases', 'hr cases', 'tickets', 'helpdesk', 'queries', 'service desk'),
    'Case resolution time, first-contact resolution',
    (
        Column('case_id', 'id', ('case id', 'ticket id', 'case number', 'id'), True),
        Column('opened_at', 'datetime', ('opened at', 'opened', 'created at', 'created', 'open date', 'logged'), True),
        Column('closed_at', 'datetime', ('closed at', 'closed', 'resolved at', 'resolved', 'close date')),
        Column('category', 'text', ('category', 'type', 'topic', 'queue')),
        Column('escalated', 'bool', ('escalated', 'escalation', 'tier 2')),
        Column('waiting_hours', 'number', ('waiting hours', 'on hold hours', 'pending employee hours', 'paused hours')),
    ))

TABLES['onboarding'] = Table(
    'onboarding', 'Onboarding tasks',
    ('onboarding', 'induction', 'new starter tasks', 'onboarding tasks'),
    'Onboarding completion',
    (
        Column('employee_id', 'id', ('employee id', 'emp id', 'new hire id', 'id'), True),
        Column('task', 'text', ('task', 'task name', 'item', 'step'), True),
        Column('due_date', 'date', ('due date', 'deadline', 'due')),
        Column('completed_date', 'date', ('completed date', 'completion date', 'done date', 'completed')),
    ))

TABLE_ORDER = list(TABLES)
