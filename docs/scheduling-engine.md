# Scheduling engine

## Decision variables

For each active coverage requirement, date, shift, and eligible employee, CP-SAT creates a Boolean decision variable `x[e,b,p,d,s]`. A value of one means employee `e` covers process `p` for brand `b` on date `d` during shift `s`.

## Candidate filtering and hard constraints

Candidate construction removes inactive employees, missing skills, assignments outside their effective dates, mandatory unavailability, approved leave, fixed weekly offs, and shifts intersecting a mandatory partial unavailability. The model then enforces minimum coverage, any configured maximum staffing, weekly work-hour limits across brands, shift overlap prevention, and the employee's minimum rest interval between shifts (including overnight windows).

The model treats a process calendar override as the first recurring schedule source, then falls back to its brand's days. Holiday closure uses a process override or the brand holiday policy. An approved date-specific exception wins over recurring weekly schedules. Pending leave remains a warning and does not remove the employee from candidates.

## Objective

The weighted objective minimizes avoidable extra coverage, preferred-off violations, and non-preferred shifts, with pairwise workload difference penalties across employees. Hard constraints are not relaxed to improve preference scores.

## Solver outcomes

`OPTIMAL` means CP-SAT proved the best objective. `FEASIBLE` means a valid solution was found before proving optimality. `INFEASIBLE` means no assignment satisfies the modeled hard constraints. `MODEL_INVALID` and `UNKNOWN` are kept distinct. A time-limited run can return `FEASIBLE` or `UNKNOWN`; the API persists that status.

## Date-window reoptimization

Managers can reoptimize an inclusive date range from an existing roster version. The API creates a new version, copies assignments outside that range unchanged, and only creates solver variables inside it. Preserved assignments still count toward employee weekly-hour limits and block overlapping or too-close shifts. Candidate changes carry a switching penalty so valid prior assignments in the affected window are preferred when constraints allow.

The new version is independently validated and can be compared with its source version. If CP-SAT cannot find a solution or the resulting version still has critical validation findings, the UI offers a full-month solve for the same roster. Existing out-of-window coverage gaps are reported and left for the full-month fallback rather than silently changing preserved dates.

## Independent validation

`validate_version` queries persisted assignments and independently checks employee status, assignment eligibility/effective dates, required skills, leave, date availability, weekly offs, partial-day restrictions, time overlap, minimum rest across shifts (including overnight windows), weekly-hour limits, and process coverage by date. Coverage gaps include required/actual counts and backup candidates. Publication and submission call this validator again.

## Known model limits

- Work is represented at date/shift granularity; it does not model intra-shift process capacity or demand curves.
- The cross-day rest and weekly-hour validator paths are implemented but need dedicated regression tests before production release.
- Backup suggestions can name an otherwise qualified employee; the manager must create the effective assignment before adding them to a draft.
- The objective's load balancing currently counts assignment variables rather than shift minutes, so unequal shift lengths can skew fairness.
- The current resolver uses brand/process fields and date exceptions; full organization-calendar association and holiday target edit flows remain incomplete.
