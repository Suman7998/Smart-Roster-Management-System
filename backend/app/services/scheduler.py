from collections.abc import Callable
from collections import defaultdict
from datetime import date, timedelta
from time import monotonic

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Brand,
    BrandProcess,
    CalendarException,
    CoverageRequirement,
    Employee,
    EmployeeAssignment,
    EmployeeAvailability,
    LeaveRequest,
    Pod,
    PublicHoliday,
    Roster,
    RosterAssignment,
    RosterVersion,
    Shift,
)
from app.schemas import RosterGenerateInput
from app.services.calendars import (
    calendar_open,
    coverage_for_date,
    optional_coverage_applies,
    reduced_coverage_applies,
)
from app.services.time_utils import absolute_span, shift_minutes
from app.services.validation import validate_version


def _month_bounds(year: int, month: int) -> tuple[date, date]:
    first = date(year, month, 1)
    next_month = date(year + (month == 12), (month % 12) + 1, 1)
    return first, next_month


def _is_unavailable(employee_id, day, avail_rows, leaves) -> bool:
    if any(a.employee_id == employee_id and a.date == day and a.mandatory and a.status in {"unavailable", "leave", "comp_off"} for a in avail_rows):
        return True
    return any(l.employee_id == employee_id and l.start_date <= day <= l.end_date for l in leaves)


def generate_month(
    db: Session,
    organization_id: str,
    request: RosterGenerateInput,
    actor_id: str | None = None,
    *,
    baseline_version_id: str | None = None,
    affected_start: date | None = None,
    affected_end: date | None = None,
    progress_callback: Callable[[str], None] | None = None,
) -> dict:
    from ortools.sat.python import cp_model

    started = monotonic()
    first, end = _month_bounds(request.year, request.month)
    brand_filter = set(request.brand_ids or [])
    pod_filter = set(request.pod_ids or [])

    roster_name = request.name or f"Monthly roster {request.year}-{request.month:02d}"
    roster = db.scalar(select(Roster).where(
        Roster.organization_id == organization_id,
        Roster.year == request.year,
        Roster.month == request.month,
        Roster.name == roster_name,
    ))
    if roster is None:
        roster = Roster(organization_id=organization_id, name=roster_name, year=request.year, month=request.month, created_by=actor_id)
        db.add(roster)
        db.flush()

    version_number = (db.scalar(select(RosterVersion.version_number).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1)) or 0) + 1
    version = RosterVersion(roster_id=roster.id, version_number=version_number, solver_status="PENDING")
    version.scope = {"brand_ids": sorted(brand_filter), "pod_ids": sorted(pod_filter)}
    db.add(version)
    db.flush()

    reoptimizing = baseline_version_id is not None
    baseline_rows = []
    fixed_rows = []
    baseline_keys = set()
    if reoptimizing:
        if affected_start is None or affected_end is None or affected_start > affected_end:
            raise ValueError("An ordered affected date range is required for reoptimization")
        if affected_start < first or affected_end >= end:
            raise ValueError("The affected date range must remain inside the roster month")
        baseline_rows = list(db.scalars(select(RosterAssignment).where(
            RosterAssignment.roster_version_id == baseline_version_id,
        )))
        baseline_keys = {(row.employee_id, row.brand_process_id, row.date, row.shift_id) for row in baseline_rows}
        fixed_rows = [row for row in baseline_rows if row.date < affected_start or row.date > affected_end]
        for row in fixed_rows:
            db.add(RosterAssignment(
                roster_version_id=version.id,
                employee_id=row.employee_id,
                brand_process_id=row.brand_process_id,
                date=row.date,
                shift_id=row.shift_id,
                source=row.source,
            ))

    employees = list(db.scalars(select(Employee).where(Employee.organization_id == organization_id, Employee.active.is_(True), Employee.status == "active")))
    if pod_filter:
        known_pod_ids = set(db.scalars(select(Pod.id).where(Pod.organization_id == organization_id)))
        if not pod_filter.issubset(known_pod_ids):
            raise ValueError("The requested pod scope contains an unknown pod")
        employees = [e for e in employees if e.pod_id in pod_filter]
    employee_by_id = {e.id: e for e in employees}
    relations = list(db.scalars(select(BrandProcess).join(Brand, Brand.id == BrandProcess.brand_id).where(
        Brand.organization_id == organization_id,
        Brand.active.is_(True),
        BrandProcess.active.is_(True),
    )))
    if brand_filter:
        relations = [bp for bp in relations if bp.brand_id in brand_filter]
    relation_by_id = {bp.id: bp for bp in relations}
    brands = {b.id: b for b in db.scalars(select(Brand).where(Brand.organization_id == organization_id))}
    if brand_filter and not brand_filter.issubset(brands):
        raise ValueError("The requested brand scope contains an unknown brand")
    shifts = {s.id: s for s in db.scalars(select(Shift).where(Shift.organization_id == organization_id, Shift.active.is_(True)))}
    assignments = list(db.scalars(select(EmployeeAssignment).where(
        EmployeeAssignment.active.is_(True),
        EmployeeAssignment.effective_start < end,
    )))
    assignments = [a for a in assignments if a.employee_id in employee_by_id and a.brand_process_id in relation_by_id and (a.effective_end is None or a.effective_end >= first)]
    eligible_by_relation: dict[str, list[EmployeeAssignment]] = defaultdict(list)
    for assignment in assignments:
        eligible_by_relation[assignment.brand_process_id].append(assignment)
    fixed_by_employee: dict[str, list[tuple[RosterAssignment, Shift]]] = defaultdict(list)
    fixed_by_task_day: dict[tuple[str, date], int] = defaultdict(int)
    fixed_weekly_minutes: dict[tuple[str, int, int], int] = defaultdict(int)
    fixed_weekly_caps: dict[tuple[str, int, int], list[int]] = defaultdict(list)
    fixed_workload_minutes: dict[str, int] = defaultdict(int)
    for row in fixed_rows:
        fixed_by_task_day[(row.brand_process_id, row.date)] += 1
        fixed_shift = db.get(Shift, row.shift_id)
        if fixed_shift:
            fixed_by_employee[row.employee_id].append((row, fixed_shift))
            fixed_workload_minutes[row.employee_id] += shift_minutes(fixed_shift)
            iso = row.date.isocalendar()
            fixed_weekly_minutes[(row.employee_id, iso.year, iso.week)] += shift_minutes(fixed_shift)
            for assignment in eligible_by_relation.get(row.brand_process_id, []):
                if assignment.employee_id == row.employee_id and assignment.max_weekly_hours:
                    fixed_weekly_caps[(row.employee_id, iso.year, iso.week)].append(assignment.max_weekly_hours * 60)
    availability = list(db.scalars(select(EmployeeAvailability).where(EmployeeAvailability.date >= first, EmployeeAvailability.date < end)))
    leaves = list(db.scalars(select(LeaveRequest).where(LeaveRequest.status == "approved", LeaveRequest.start_date < end, LeaveRequest.end_date >= first)))
    pending_leaves = list(db.scalars(select(LeaveRequest).where(LeaveRequest.status == "pending", LeaveRequest.start_date < end, LeaveRequest.end_date >= first)))
    holidays = list(db.scalars(select(PublicHoliday).where(PublicHoliday.organization_id == organization_id, PublicHoliday.active.is_(True), PublicHoliday.date >= first, PublicHoliday.date < end)))

    model = cp_model.CpModel()
    variable_info = []
    task_vars = defaultdict(list)
    diagnostics = []
    day = first
    task_index = 0
    for relation in relations:
        brand = brands[relation.brand_id]
        process_requirements = list(db.scalars(select(CoverageRequirement).where(CoverageRequirement.brand_process_id == relation.id)))
        exceptions = {ex.date: ex for ex in db.scalars(select(CalendarException).where(
            CalendarException.brand_process_id == relation.id,
            CalendarException.date >= first,
            CalendarException.date < end,
            CalendarException.approved.is_(True),
        ))}
        day = first
        while day < end:
            exception = exceptions.get(day)
            if calendar_open(day, brand, relation, holidays, exception):
                optional_holiday = optional_coverage_applies(day, brand, relation, holidays)
                required, max_staff, rule_shift_id = coverage_for_date(
                    day,
                    relation,
                    process_requirements,
                    exception,
                    reduced=reduced_coverage_applies(day, brand, relation, holidays),
                    optional=optional_holiday,
                )
                if required > 0 or optional_holiday:
                    shift_id = rule_shift_id or relation.default_shift_id
                    if not shift_id and shifts:
                        shift_id = next(iter(shifts))
                    shift = shifts.get(shift_id)
                    task_key = (relation.id, day, shift_id)
                    task_index += 1
                    if not shift:
                        diagnostics.append({"type": "missing_shift", "date": day.isoformat(), "brand_process_id": relation.id, "message": "No active shift is configured for an operating process."})
                    elif not reoptimizing or affected_start <= day <= affected_end:
                        eligible_assignments = eligible_by_relation[relation.id]
                        for assignment in eligible_assignments:
                            employee = employee_by_id.get(assignment.employee_id)
                            if not employee or day < assignment.effective_start or (assignment.effective_end and day > assignment.effective_end):
                                continue
                            process = db.get(__import__("app.models", fromlist=["Process"]).Process, relation.process_id)
                            if process and not set(process.required_skills or []).issubset(set(employee.skills or [])):
                                continue
                            if day.weekday() in (employee.weekly_off_days or []):
                                continue
                            if _is_unavailable(employee.id, day, availability, leaves):
                                continue
                            partial = [a for a in availability if a.employee_id == employee.id and a.date == day and a.mandatory and a.status == "partial" and a.start_time and a.end_time]
                            if any(_times_overlap(shift.start_time, shift.end_time, a.start_time, a.end_time) for a in partial):
                                continue
                            candidate_start, candidate_end = absolute_span(day, shift)
                            blocked_by_fixed = False
                            for fixed_row, fixed_shift in fixed_by_employee.get(employee.id, []):
                                fixed_start, fixed_end = absolute_span(fixed_row.date, fixed_shift)
                                gap = max(candidate_start - fixed_end, fixed_start - candidate_end)
                                if candidate_start < fixed_end and fixed_start < candidate_end or gap < employee.min_rest_hours * 60:
                                    blocked_by_fixed = True
                                    break
                            if blocked_by_fixed:
                                continue
                            variable = model.NewBoolVar(f"x_{task_index}_{employee.id.replace('-', '')[:6]}")
                            task_vars[task_key].append(variable)
                            variable_info.append({"var": variable, "employee": employee, "relation": relation, "date": day, "shift": shift, "assignment": assignment, "task": task_key, "optional_holiday": optional_holiday})
                    else:
                        fixed_count = fixed_by_task_day[(relation.id, day)]
                        if fixed_count < required:
                            diagnostics.append({"type": "coverage_gap_outside_window", "date": day.isoformat(), "brand_process_id": relation.id, "missing": required - fixed_count, "message": "Coverage is already short outside the reoptimization window; expand the window or run a full-month reoptimization."})
                    if not reoptimizing or affected_start <= day <= affected_end:
                        vars_for_task = task_vars[task_key]
                        model.Add(sum(vars_for_task) >= required)
                        if max_staff is not None:
                            model.Add(sum(vars_for_task) <= max_staff)
            day += timedelta(days=1)

    # Prevent simultaneous work and enforce minimum rest across dates and overnight shifts.
    by_employee = defaultdict(list)
    for info in variable_info:
        by_employee[info["employee"].id].append(info)
    for employee_id, infos in by_employee.items():
        employee = employee_by_id[employee_id]
        for i, left in enumerate(infos):
            left_start, left_end = absolute_span(left["date"], left["shift"])
            for right in infos[i + 1:]:
                right_start, right_end = absolute_span(right["date"], right["shift"])
                gap = max(right_start - left_end, left_start - right_end)
                overlaps = left_start < right_end and right_start < left_end
                if overlaps or gap < employee.min_rest_hours * 60:
                    model.Add(left["var"] + right["var"] <= 1)

    # Weekly contract hours are a hard limit, shared across all brands and processes.
    by_employee_week = defaultdict(list)
    for info in variable_info:
        iso = info["date"].isocalendar()
        by_employee_week[(info["employee"].id, iso.year, iso.week)].append(info)
    for (employee_id, _, _), infos in by_employee_week.items():
        employee = employee_by_id[employee_id]
        limits = [employee.max_weekly_hours * 60]
        limits.extend(a.max_weekly_hours * 60 for a in (i["assignment"] for i in infos) if a.max_weekly_hours)
        iso = infos[0]["date"].isocalendar()
        limits.extend(fixed_weekly_caps[(employee_id, iso.year, iso.week)])
        limit = min(limits)
        fixed_minutes = fixed_weekly_minutes[(employee_id, iso.year, iso.week)]
        model.Add(fixed_minutes + sum(i["var"] * shift_minutes(i["shift"]) for i in infos) <= limit)

    # Minimize avoidable staffing first, then balance actual scheduled minutes and honor
    # employee preferences. The dynamic staffing weight dominates every lower-priority
    # term, so fairness can never cause excess coverage.
    penalties = []
    for info in variable_info:
        employee = info["employee"]
        if info["date"].weekday() in (employee.preferred_off_days or []):
            penalties.append(info["var"] * 7)
        if employee.preferred_shift_ids and info["shift"].id not in employee.preferred_shift_ids:
            penalties.append(info["var"] * 3)
        if reoptimizing and (employee.id, info["relation"].id, info["date"], info["shift"].id) not in baseline_keys:
            penalties.append(info["var"] * 40)
    # Minimize the difference between the most and least scheduled eligible employees.
    # Unlike pairwise penalties this does not grow quadratically with organization size.
    employee_variables = defaultdict(list)
    for info in variable_info:
        employee_variables[info["employee"].id].append(info)
    loads = {}
    monthly_workload_bound = (end - first).days * 24 * 60
    max_fixed_workload = max(fixed_workload_minutes.values(), default=0)
    max_workload = max_fixed_workload + monthly_workload_bound
    for employee_id in set(employee_variables) | set(fixed_workload_minutes):
        infos = employee_variables[employee_id]
        load = model.NewIntVar(0, max_workload, f"load_{employee_id.replace('-', '')[:8]}")
        model.Add(load == fixed_workload_minutes[employee_id] + sum(
            info["var"] * shift_minutes(info["shift"])
            for info in infos
        ))
        loads[employee_id] = load
    if len(loads) > 1:
        lowest = model.NewIntVar(0, max_workload, "lowest_workload")
        highest = model.NewIntVar(0, max_workload, "highest_workload")
        spread = model.NewIntVar(0, max_workload, "workload_spread")
        model.AddMinEquality(lowest, list(loads.values()))
        model.AddMaxEquality(highest, list(loads.values()))
        model.Add(spread == highest - lowest)
        penalties.append(spread)
    if variable_info:
        # Each assignment variable can add at most one preference and one continuity
        # penalty. Add the full spread bound so one fewer assignment always wins.
        staffing_weight = len(variable_info) * 50 + max_workload + 1
        penalties.extend(
            info["var"] * staffing_weight
            for info in variable_info
            if not info["optional_holiday"]
        )
    model.Minimize(sum(penalties))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = request.time_limit_seconds
    solver.parameters.num_search_workers = 8
    if progress_callback:
        progress_callback("optimizing")
    status_code = solver.Solve(model)
    status_names = {
        cp_model.OPTIMAL: "OPTIMAL",
        cp_model.FEASIBLE: "FEASIBLE",
        cp_model.INFEASIBLE: "INFEASIBLE",
        cp_model.MODEL_INVALID: "MODEL_INVALID",
        cp_model.UNKNOWN: "UNKNOWN",
    }
    solver_status = status_names.get(status_code, "UNKNOWN")
    if status_code == cp_model.UNKNOWN and solver.WallTime() >= request.time_limit_seconds * 0.98:
        solver_status = "TIMEOUT"
    assignment_count = len(fixed_rows)
    if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        for info in variable_info:
            if solver.BooleanValue(info["var"]):
                assignment_count += 1
                db.add(RosterAssignment(
                    roster_version_id=version.id,
                    employee_id=info["employee"].id,
                    brand_process_id=info["relation"].id,
                    date=info["date"],
                    shift_id=info["shift"].id,
                    source="solver",
                ))
    version.solver_status = solver_status
    version.objective_value = int(solver.ObjectiveValue()) if status_code in (cp_model.OPTIMAL, cp_model.FEASIBLE) else None
    version.generation_seconds = round(monotonic() - started, 3)
    db.flush()
    if progress_callback:
        progress_callback("validating")
    validation = validate_version(db, version.id)
    version.set_validation(validation)
    version.scope = {"brand_ids": sorted(brand_filter), "pod_ids": sorted(pod_filter)}
    db.commit()

    pending_warnings = [
        {"type": "pending_leave", "severity": "warning", "employee_id": l.employee_id, "start_date": l.start_date.isoformat(), "end_date": l.end_date.isoformat(), "message": "A pending leave request overlaps this roster period; it was not treated as approved leave."}
        for l in pending_leaves
    ]
    return {
        "roster_id": roster.id,
        "version_id": version.id,
        "version_number": version_number,
        "solver_status": solver_status,
        "objective_value": version.objective_value,
        "generation_seconds": version.generation_seconds,
        "assignment_count": assignment_count,
        "preserved_assignment_count": len(fixed_rows),
        "diagnostics": diagnostics,
        "pending_leave_warnings": pending_warnings,
        "validation": validation,
    }


def _times_overlap(start_a, end_a, start_b, end_b) -> bool:
    a0 = start_a.hour * 60 + start_a.minute
    a1 = end_a.hour * 60 + end_a.minute
    b0 = start_b.hour * 60 + start_b.minute
    b1 = end_b.hour * 60 + end_b.minute
    if a1 <= a0:
        a1 += 1440
    if b1 <= b0:
        b1 += 1440
    return a0 < b1 and b0 < a1


