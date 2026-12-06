from collections import defaultdict
from datetime import date, timedelta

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
    Process,
    PublicHoliday,
    Roster,
    RosterAssignment,
    RosterVersion,
    Shift,
)
from app.services.calendars import (
    calendar_open,
    coverage_for_date,
    optional_coverage_applies,
    reduced_coverage_applies,
)


def _conflict(kind: str, severity: str, day: date | None, description: str, **fields) -> dict:
    return {
        "type": kind,
        "severity": severity,
        "date": day.isoformat() if day else None,
        "description": description,
        "resolved": False,
        **fields,
    }


def validate_version(db: Session, version_id: str) -> dict:
    version = db.get(RosterVersion, version_id)
    if not version:
        raise ValueError("Roster version was not found")
    roster = db.get(Roster, version.roster_id)
    if not roster:
        raise ValueError("Parent roster was not found")
    scope = version.scope or {}
    scoped_brand_ids = set(scope.get("brand_ids") or [])
    scoped_pod_ids = set(scope.get("pod_ids") or [])
    assignments = list(db.scalars(select(RosterAssignment).where(RosterAssignment.roster_version_id == version_id)))
    employees = {e.id: e for e in db.scalars(select(Employee).where(Employee.organization_id == roster.organization_id))}
    relations = {bp.id: bp for bp in db.scalars(select(BrandProcess).join(Brand).where(Brand.organization_id == roster.organization_id))}
    brands = {b.id: b for b in db.scalars(select(Brand).where(Brand.organization_id == roster.organization_id))}
    if scoped_brand_ids:
        relations = {key: relation for key, relation in relations.items() if relation.brand_id in scoped_brand_ids}
    if scoped_pod_ids:
        scoped_employee_ids = {employee.id for employee in employees.values() if employee.pod_id in scoped_pod_ids}
    else:
        scoped_employee_ids = set(employees)
    out_of_scope_assignments = [
        assignment
        for assignment in assignments
        if (scoped_brand_ids and assignment.brand_process_id not in relations)
        or (scoped_pod_ids and assignment.employee_id not in scoped_employee_ids)
    ]
    processes = {p.id: p for p in db.scalars(select(Process).where(Process.organization_id == roster.organization_id))}
    shifts = {s.id: s for s in db.scalars(select(Shift).where(Shift.organization_id == roster.organization_id))}
    links = list(db.scalars(select(EmployeeAssignment).where(EmployeeAssignment.active.is_(True))))
    availability = list(db.scalars(select(EmployeeAvailability).join(Employee).where(Employee.organization_id == roster.organization_id)))
    blocked_dates = {
        (a.employee_id, a.date)
        for a in availability
        if a.mandatory and a.status in {"unavailable", "leave", "comp_off"}
    }
    leaves = list(db.scalars(select(LeaveRequest).where(LeaveRequest.status == "approved")))
    leaves = [l for l in leaves if l.employee_id in employees]
    holiday_rows = list(db.scalars(select(PublicHoliday).where(PublicHoliday.organization_id == roster.organization_id, PublicHoliday.active.is_(True))))
    conflicts: list[dict] = []
    for assignment in out_of_scope_assignments:
        conflicts.append(_conflict(
            "out_of_scope_assignment",
            "error",
            assignment.date,
            "An assignment falls outside this roster version's saved brand or pod scope.",
            assignment_id=assignment.id,
            employee_id=assignment.employee_id,
            brand_process_id=assignment.brand_process_id,
        ))
    grouped_day = defaultdict(list)
    employee_spans = defaultdict(list)
    weekly_minutes = defaultdict(int)
    assignment_counts = defaultdict(int)

    start = date(roster.year, roster.month, 1)
    end = date(roster.year + (roster.month == 12), (roster.month % 12) + 1, 1)
    for item in assignments:
        employee = employees.get(item.employee_id)
        relation = relations.get(item.brand_process_id)
        shift = shifts.get(item.shift_id)
        if not employee or not relation or not shift:
            conflicts.append(_conflict("invalid_reference", "critical", item.date, "An assignment references a missing employee, process, brand, or shift."))
            continue
        brand = brands.get(relation.brand_id)
        process = processes.get(relation.process_id)
        assignment_counts[(employee.id, relation.id, item.date)] += 1
        if not start <= item.date < end:
            conflicts.append(_conflict("outside_roster_month", "critical", item.date, "An assignment is outside its roster month.", employee_id=employee.id))
        if not employee.active or employee.status != "active":
            conflicts.append(_conflict("inactive_employee", "critical", item.date, f"{employee.full_name} is inactive but has a roster assignment.", employee_id=employee.id))
        matching_link = next((a for a in links if a.employee_id == employee.id and a.brand_process_id == relation.id and a.effective_start <= item.date and (a.effective_end is None or item.date <= a.effective_end)), None)
        if not matching_link:
            conflicts.append(_conflict("ineligible_assignment", "critical", item.date, f"{employee.full_name} has no active assignment to this brand and process on this date.", employee_id=employee.id, brand_id=brand.id if brand else None, process_id=process.id if process else None))
        if process and not set(process.required_skills or []).issubset(set(employee.skills or [])):
            conflicts.append(_conflict("missing_skill", "critical", item.date, f"{employee.full_name} does not have all skills required for {process.name}.", employee_id=employee.id, process_id=process.id))
        if (employee.id, item.date) in blocked_dates or any(l.employee_id == employee.id and l.start_date <= item.date <= l.end_date for l in leaves):
            conflicts.append(_conflict("unavailable_employee", "critical", item.date, f"{employee.full_name} is unavailable on this date due to a mandatory restriction or approved leave.", employee_id=employee.id))
        if item.date.weekday() in (employee.weekly_off_days or []):
            conflicts.append(_conflict("weekly_off", "critical", item.date, f"{employee.full_name} is rostered on a mandatory weekly off.", employee_id=employee.id))
        if item.date.weekday() in (employee.preferred_off_days or []):
            conflicts.append(_conflict("preferred_off_day", "warning", item.date, f"{employee.full_name} worked on a preferred off day.", employee_id=employee.id))
        partial = [a for a in availability if a.employee_id == employee.id and a.date == item.date and a.mandatory and a.status == "partial" and a.start_time and a.end_time]
        if any(_time_overlap(shift.start_time, shift.end_time, a.start_time, a.end_time) for a in partial):
            conflicts.append(_conflict("partial_unavailability", "critical", item.date, f"{employee.full_name}'s assigned shift overlaps a mandatory partial-day restriction.", employee_id=employee.id))

        start_min = item.date.toordinal() * 1440 + shift.start_time.hour * 60 + shift.start_time.minute
        end_min = item.date.toordinal() * 1440 + shift.end_time.hour * 60 + shift.end_time.minute
        if end_min <= start_min:
            end_min += 1440
        employee_spans[employee.id].append((start_min, end_min, item.date))
        iso = item.date.isocalendar()
        weekly_minutes[(employee.id, iso.year, iso.week)] += _shift_minutes(shift)
        grouped_day[(employee.id, item.date)].append(item)

    for (employee_id, relation_id, day), count in assignment_counts.items():
        if count > 1:
            employee = employees[employee_id]
            conflicts.append(_conflict("duplicate_assignment", "critical", day, f"{employee.full_name} has duplicate assignments to the same process on one date.", employee_id=employee_id, brand_process_id=relation_id))
    for employee_id, spans in employee_spans.items():
        employee = employees[employee_id]
        spans.sort(key=lambda span: span[0])
        previous_end = None
        previous_date = None
        for span_start, span_end, work_date in spans:
            if previous_end is not None:
                gap = span_start - previous_end
                if gap < 0:
                    conflicts.append(_conflict("shift_overlap", "critical", work_date, f"{employee.full_name} has overlapping assignments, including across midnight.", employee_id=employee_id))
                elif gap < employee.min_rest_hours * 60:
                    conflicts.append(_conflict("minimum_rest", "error", work_date, f"{employee.full_name} has less than {employee.min_rest_hours} hours of rest between assignments.", employee_id=employee_id))
            if previous_date != work_date:
                previous_end = span_end
                previous_date = work_date
            else:
                previous_end = max(previous_end or span_end, span_end)
    for (employee_id, year, week), minutes in weekly_minutes.items():
        employee = employees[employee_id]
        if minutes > employee.max_weekly_hours * 60:
            conflicts.append(_conflict("weekly_hours", "critical", None, f"{employee.full_name} is assigned {minutes / 60:.1f} hours in ISO week {year}-W{week:02}, above the {employee.max_weekly_hours}-hour limit.", employee_id=employee_id, year=year, week=week, actual_hours=round(minutes / 60, 1), max_hours=employee.max_weekly_hours))

    for (employee_id, day), items in grouped_day.items():
        if len(items) > 1:
            # Cross-day validation above also sees same-day shifts; retain a daily workload hint.
            employee = employees[employee_id]
            if sum(_shift_minutes(shifts[i.shift_id]) for i in items if i.shift_id in shifts) > employee.max_weekly_hours * 60:
                conflicts.append(_conflict("daily_capacity", "critical", day, f"{employee.full_name} exceeds their weekly capacity on one date.", employee_id=employee_id))

    for relation in relations.values():
        brand = brands[relation.brand_id]
        reqs = list(db.scalars(select(CoverageRequirement).where(CoverageRequirement.brand_process_id == relation.id)))
        exceptions = {
            ex.date: ex
            for ex in db.scalars(select(CalendarException).where(CalendarException.brand_process_id == relation.id, CalendarException.date >= start, CalendarException.date < end, CalendarException.approved.is_(True)))
        }
        day = start
        while day < end:
            exception = exceptions.get(day)
            if calendar_open(day, brand, relation, holiday_rows, exception):
                required, max_staff, _ = coverage_for_date(
                    day,
                    relation,
                    reqs,
                    exception,
                    reduced=reduced_coverage_applies(day, brand, relation, holiday_rows),
                    optional=optional_coverage_applies(day, brand, relation, holiday_rows),
                )
                actual = sum(
                    1
                    for a in assignments
                    if a.brand_process_id == relation.id
                    and a.date == day
                    and a.employee_id in scoped_employee_ids
                )
                if actual < required:
                    missing = required - actual
                    scoped_employees = {key: value for key, value in employees.items() if key in scoped_employee_ids}
                    candidates = _recommendations(db, relation, day, scoped_employees, blocked_dates, leaves, links, assignments, version.id)
                    conflicts.append(_conflict("coverage_gap", "critical", day, f"{brand.name} is short {missing} qualified staff member{'s' if missing != 1 else ''} for this process.", brand_id=brand.id, process_id=relation.process_id, required=required, actual=actual, missing=missing, recommendations=candidates))
                if max_staff is not None and actual > max_staff:
                    conflicts.append(_conflict(
                        "coverage_excess",
                        "critical",
                        day,
                        f"{brand.name} has {actual} assigned staff for this process, above the configured maximum of {max_staff}.",
                        brand_id=brand.id,
                        process_id=relation.process_id,
                        required=required,
                        maximum=max_staff,
                        actual=actual,
                    ))
            day += timedelta(days=1)

    violations = [c for c in conflicts if c["severity"] in {"critical", "error"}]
    return {
        "version_id": version_id,
        "valid": not violations,
        "critical_count": sum(c["severity"] == "critical" for c in conflicts),
        "error_count": sum(c["severity"] == "error" for c in conflicts),
        "warning_count": sum(c["severity"] == "warning" for c in conflicts),
        "conflicts": conflicts,
    }


def _recommendations(db, relation, day, employees, blocked, leaves, links, assignments, version_id):
    process = db.get(Process, relation.process_id)
    if not process:
        return []
    current_people = {a.employee_id for a in assignments if a.brand_process_id == relation.id and a.date == day}
    candidates = []
    for employee in employees.values():
        if employee.id in current_people or not employee.active or employee.status != "active":
            continue
        if (employee.id, day) in blocked or day.weekday() in (employee.weekly_off_days or []):
            continue
        if not set(process.required_skills or []).issubset(set(employee.skills or [])):
            continue
        if any(l.employee_id == employee.id and l.start_date <= day <= l.end_date for l in leaves):
            continue
        active_links = [a for a in links if a.employee_id == employee.id and a.active and a.effective_start <= day and (a.effective_end is None or day <= a.effective_end)]
        capacity = 100 - sum(a.allocation_percent for a in active_links)
        same_relation = any(a.brand_process_id == relation.id for a in active_links)
        candidates.append({
            "employee_id": employee.id,
            "employee_name": employee.full_name,
            "allocation_capacity_percent": max(0, capacity),
            "already_assigned": same_relation,
            "requires_assignment": not same_relation,
        })
    candidates.sort(key=lambda row: (not row["already_assigned"], -row["allocation_capacity_percent"], row["employee_name"]))
    return candidates[:5]


def _shift_minutes(shift: Shift) -> int:
    start = shift.start_time.hour * 60 + shift.start_time.minute
    end = shift.end_time.hour * 60 + shift.end_time.minute
    if end <= start:
        end += 1440
    return end - start - shift.break_minutes


def _time_overlap(start_a, end_a, start_b, end_b):
    a0 = start_a.hour * 60 + start_a.minute
    a1 = end_a.hour * 60 + end_a.minute
    b0 = start_b.hour * 60 + start_b.minute
    b1 = end_b.hour * 60 + end_b.minute
    if a1 <= a0:
        a1 += 1440
    if b1 <= b0:
        b1 += 1440
    return a0 < b1 and b0 < a1
