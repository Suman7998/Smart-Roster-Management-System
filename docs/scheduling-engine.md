# Scheduling engine

## Decision variables

For each active coverage requirement, date, shift, and eligible employee, CP-SAT creates a Boolean decision variable `x[e,b,p,d,s]`. A value of one means employee `e` covers process `p` for brand `b` on date `d` during shift `s`.

## Candidate filtering and hard constraints

Candidate construction removes inactive employees, missing skills, assignments outside their effective dates, mandatory unavailability, approved leave, fixed weekly offs, and shifts intersecting a mandatory partial unavailability. The model then enforces minimum coverage, any configured maximum staffing, weekly work-hour limits across brands, shift overlap prevention, and the employee's minimum rest interval between shifts (including overnight windows).

The model treats a process calendar override as the first recurring schedule source, then falls back to its brand's days. Holiday closure uses a process override or the brand holiday policy. An approved date-specific exception wins over recurring weekly schedules. Pending leave remains a warning and does not remove the employee from candidates.

## Objective

The lexicographic-style weighted objective first minimizes assignments beyond required coverage, then balances total scheduled paid minutes across eligible employees, then accounts for preferred-off days, non-preferred shifts, and assignment continuity during reoptimization. The staffing weight exceeds the maximum possible sum of lower-priority penalties, so workload balance cannot induce overstaffing. Hard constraints are not relaxed to improve preference scores.

Holiday policies are `closed`, `open`, `reduced`, and `optional`. A closed policy suppresses a matching holiday requirement; open uses configured coverage; reduced uses half the configured minimum rounded up (at least one); optional sets no mandatory minimum and caps assignments at the configured maximum or the normal minimum when no maximum is configured. General, weekday, and date-specific coverage rules are resolved in that precedence order, with date-specific rules taking precedence over weekday rules. An approved date exception overrides the holiday policy and can set its own coverage and shift. The coverage report and independent validator use the same holiday rule as the solver.

## Solver outcomes

`OPTIMAL` means CP-SAT proved the best objective. `FEASIBLE` means a valid solution was found before proving optimality. `INFEASIBLE` means no assignment satisfies the modeled hard constraints. `MODEL_INVALID` and `UNKNOWN` are kept distinct. A time-limited run can return `FEASIBLE` or `UNKNOWN`; the API persists that status.

## Date-window reoptimization

Managers can reoptimize an inclusive date range from an existing roster version. The API creates a new version, copies assignments outside that range unchanged, and only creates solver variables inside it. Preserved assignments still count toward employee weekly-hour limits and block overlapping or too-close shifts. Candidate changes carry a switching penalty so valid prior assignments in the affected window are preferred when constraints allow.

The new version is independently validated and can be compared with its source version. If CP-SAT cannot find a solution or the resulting version still has critical validation findings, the UI offers a full-month solve for the same roster. Existing out-of-window coverage gaps are reported and left for the full-month fallback rather than silently changing preserved dates.

## Independent validation

`validate_version` queries persisted assignments and independently checks employee status, assignment eligibility/effective dates, required skills, leave, date availability, weekly offs, partial-day restrictions, time overlap, minimum rest across shifts (including overnight windows), weekly-hour limits, and process coverage by date. Coverage gaps include required/actual counts and backup candidates. Publication and submission call this validator again.

## Known model limits

- Work is represented at date/shift granularity; it does not model intra-shift process capacity or demand curves.
- The cross-day rest and weekly-hour validator paths are implemented; further edge-case coverage is still appropriate for production hardening.
- Backup suggestions can name an otherwise qualified employee; the manager must create the effective assignment before adding them to a draft.
- OperatingCalendar/CalendarRule records are not yet the authoritative resolver; active calendars are still configured through brand/process weekday fields and date exceptions.
- Holiday records can be created, edited, deactivated, reactivated, and targeted by organization/brand/process. Separate employee opt-in consent for optional holiday shifts is not modeled.
