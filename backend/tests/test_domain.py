from datetime import date, time

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.database import Base
from app.models import (
    Brand,
    BrandProcess,
    CalendarException,
    CoverageRequirement,
    Employee,
    EmployeeAssignment,
    EmployeeAvailability,
    Organization,
    Pod,
    Process,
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
from app.services.scheduler import generate_month
from app.services.time_utils import shift_minutes
from app.services.validation import validate_version


def test_replacing_validation_preserves_roster_generation_scope():
    version = RosterVersion(roster_id="roster-id", version_number=1, solver_status="FEASIBLE")
    version.scope = {"brand_ids": ["brand-id"], "pod_ids": ["pod-id"]}

    version.set_validation({"valid": True, "conflicts": []})

    assert version.validation == {
        "valid": True,
        "conflicts": [],
        "_meta": {"scope": {"brand_ids": ["brand-id"], "pod_ids": ["pod-id"]}},
    }
    assert version.scope == {"brand_ids": ["brand-id"], "pod_ids": ["pod-id"]}


@pytest.fixture
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    Base.metadata.drop_all(engine)


def test_shift_duration_supports_overnight_work():
    night = Shift(code="NIGHT", name="Night", start_time=time(22), end_time=time(6), break_minutes=30)
    assert shift_minutes(night) == 450


def test_approved_date_exception_overrides_weekly_and_holiday_rules():
    _ = Organization(name="Demo")
    brand = Brand(organization_id="00000000-0000-0000-0000-000000000001", code="X", name="Example", calendar_days=[0, 1, 2, 3, 4], holiday_policy="closed")
    relation = BrandProcess(brand_id="00000000-0000-0000-0000-000000000002", process_id="00000000-0000-0000-0000-000000000003", calendar_days=None, holiday_policy=None)
    holiday = PublicHoliday(organization_id="00000000-0000-0000-0000-000000000001", name="Demo day", date=date(2026, 12, 5), region="Fictional", applies_to=["organization"])
    exception = CalendarException(brand_process_id="00000000-0000-0000-0000-000000000002", date=date(2026, 12, 5), is_open=True, min_staff=1, approved=True)
    assert not calendar_open(date(2026, 12, 5), brand, relation, [holiday])
    assert calendar_open(date(2026, 12, 5), brand, relation, [holiday], exception)


def test_holiday_closes_only_its_matching_calendar_date():
    brand = Brand(organization_id="00000000-0000-0000-0000-000000000001", code="X", name="Example", calendar_days=list(range(7)), holiday_policy="closed")
    relation = BrandProcess(brand_id="00000000-0000-0000-0000-000000000002", process_id="00000000-0000-0000-0000-000000000003")
    holiday = PublicHoliday(organization_id="00000000-0000-0000-0000-000000000001", name="Demo day", date=date(2026, 12, 25), region="Fictional", applies_to=["organization"])

    assert calendar_open(date(2026, 12, 1), brand, relation, [holiday])
    assert not calendar_open(date(2026, 12, 25), brand, relation, [holiday])


def test_reduced_holiday_coverage_halves_staffing_and_approved_exception_overrides_it():
    day = date(2026, 12, 25)
    brand = Brand(organization_id="00000000-0000-0000-0000-000000000001", code="X", name="Example", calendar_days=list(range(7)), holiday_policy="reduced")
    relation = BrandProcess(brand_id="00000000-0000-0000-0000-000000000002", process_id="00000000-0000-0000-0000-000000000003")
    holiday = PublicHoliday(organization_id=brand.organization_id, name="Demo day", date=day, region="Fictional", applies_to=["organization"])
    requirements = [CoverageRequirement(brand_process_id=relation.id, weekday=day.weekday(), min_staff=4, max_staff=6)]

    reduced, reduced_max, _ = coverage_for_date(
        day,
        relation,
        requirements,
        None,
        reduced=reduced_coverage_applies(day, brand, relation, [holiday]),
    )
    exception = CalendarException(brand_process_id=relation.id, date=day, is_open=True, min_staff=3, approved=True)
    overridden, overridden_max, _ = coverage_for_date(
        day,
        relation,
        requirements,
        exception,
        reduced=reduced_coverage_applies(day, brand, relation, [holiday]),
    )

    assert reduced == 2
    assert reduced_max == 6
    assert overridden == 3
    assert overridden_max is None

    brand.holiday_policy = "optional"
    optional, optional_max, _ = coverage_for_date(
        day,
        relation,
        requirements,
        None,
        optional=optional_coverage_applies(day, brand, relation, [holiday]),
    )
    assert optional == 0
    assert optional_max == 6


def test_independent_validator_reports_gap_and_skilled_backup(db):
    org = Organization(name="Test organization")
    db.add(org)
    db.flush()
    employee = Employee(organization_id=org.id, employee_code="E-1", full_name="Primary worker", email="primary@example.test", skills=["cs"], weekly_off_days=[], preferred_off_days=[], preferred_shift_ids=[])
    backup = Employee(organization_id=org.id, employee_code="E-2", full_name="Backup worker", email="backup@example.test", skills=["cs"], weekly_off_days=[], preferred_off_days=[], preferred_shift_ids=[])
    brand = Brand(organization_id=org.id, code="BR", name="Example brand", calendar_days=list(range(7)), holiday_policy="open")
    process = Process(organization_id=org.id, code="CS", name="Customer support", required_skills=["cs"])
    shift = Shift(organization_id=org.id, code="DAY", name="Day", start_time=time(9), end_time=time(17), break_minutes=60)
    db.add_all([employee, backup, brand, process, shift])
    db.flush()
    relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id, active=True)
    db.add(relation)
    db.flush()
    db.add(EmployeeAssignment(employee_id=employee.id, brand_process_id=relation.id, effective_start=date(2020, 1, 1), allocation_percent=100, active=True))
    db.add(EmployeeAvailability(employee_id=employee.id, date=date(2024, 2, 2), status="unavailable", mandatory=True))
    db.add(CoverageRequirement(brand_process_id=relation.id, min_staff=1, max_staff=1, shift_id=shift.id))
    roster = Roster(organization_id=org.id, name="February test", year=2024, month=2, status="draft")
    db.add(roster)
    db.flush()
    version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE")
    db.add(version)
    db.flush()
    db.add(RosterAssignment(roster_version_id=version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2024, 2, 1), shift_id=shift.id))
    db.add(RosterAssignment(roster_version_id=version.id, employee_id=backup.id, brand_process_id=relation.id, date=date(2024, 2, 1), shift_id=shift.id))
    db.flush()

    result = validate_version(db, version.id)

    assert result["valid"] is False
    assert result["critical_count"] == 30
    gap = next(item for item in result["conflicts"] if item["type"] == "coverage_gap")
    assert gap["required"] == 1 and gap["actual"] == 0
    assert gap["recommendations"][0]["employee_name"] == "Backup worker"
    assert gap["recommendations"][0]["requires_assignment"] is True
    excess = next(item for item in result["conflicts"] if item["type"] == "coverage_excess")
    assert excess["maximum"] == 1 and excess["actual"] == 2


def test_validator_still_checks_nonholiday_dates_in_a_month_with_a_holiday(db):
    org = Organization(name="Holiday validation organization")
    db.add(org)
    db.flush()
    brand = Brand(organization_id=org.id, code="HOL-B", name="Holiday brand", calendar_days=[0, 1, 2, 3, 4], holiday_policy="closed")
    process = Process(organization_id=org.id, code="HOL-P", name="Holiday process", required_skills=[])
    shift = Shift(organization_id=org.id, code="HOL-S", name="Holiday day", start_time=time(9), end_time=time(17), break_minutes=60)
    db.add_all([brand, process, shift])
    db.flush()
    relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id, active=True)
    holiday = PublicHoliday(organization_id=org.id, name="Demo holiday", date=date(2026, 12, 25), region="Fictional", applies_to=["organization"])
    roster = Roster(organization_id=org.id, name="December holiday check", year=2026, month=12, status="draft")
    db.add_all([relation, holiday, roster])
    db.flush()
    db.add(CoverageRequirement(brand_process_id=relation.id, min_staff=1, shift_id=shift.id))
    version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE")
    db.add(version)
    db.flush()

    result = validate_version(db, version.id)

    assert result["valid"] is False
    assert any(item["type"] == "coverage_gap" and item["date"] == "2026-12-01" for item in result["conflicts"])


def test_validator_limits_coverage_gaps_to_saved_roster_brand_scope(db):
    org = Organization(name="Scoped validation organization")
    db.add(org)
    db.flush()
    selected_brand = Brand(organization_id=org.id, code="SCOPE-A", name="Selected brand", calendar_days=[0])
    other_brand = Brand(organization_id=org.id, code="SCOPE-B", name="Other brand", calendar_days=[0])
    process = Process(organization_id=org.id, code="SCOPE-P", name="Support", required_skills=[])
    db.add_all([selected_brand, other_brand, process])
    db.flush()
    selected_relation = BrandProcess(brand_id=selected_brand.id, process_id=process.id)
    other_relation = BrandProcess(brand_id=other_brand.id, process_id=process.id)
    db.add_all([selected_relation, other_relation])
    db.flush()
    db.add_all([
        CoverageRequirement(brand_process_id=selected_relation.id, min_staff=1),
        CoverageRequirement(brand_process_id=other_relation.id, min_staff=1),
    ])
    roster = Roster(organization_id=org.id, name="Selected brand only", year=2027, month=1)
    db.add(roster)
    db.flush()
    version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="INFEASIBLE")
    version.scope = {"brand_ids": [selected_brand.id], "pod_ids": []}
    db.add(version)
    db.flush()

    result = validate_version(db, version.id)

    gaps = [item for item in result["conflicts"] if item["type"] == "coverage_gap"]
    assert gaps
    assert {item["brand_id"] for item in gaps} == {selected_brand.id}


def test_cpsat_generation_and_validator_share_the_saved_brand_scope(db):
    org = Organization(name="Scoped solver organization")
    db.add(org)
    db.flush()
    pod = Pod(organization_id=org.id, code="SCOPE-POD", name="Scoped pod")
    selected_brand = Brand(organization_id=org.id, code="SOLVER-A", name="Selected brand", calendar_days=[0, 1, 2, 3, 4])
    other_brand = Brand(organization_id=org.id, code="SOLVER-B", name="Unselected brand", calendar_days=[0, 1, 2, 3, 4])
    process = Process(organization_id=org.id, code="SOLVER-P", name="Support", required_skills=[])
    shift = Shift(organization_id=org.id, code="SOLVER-S", name="Day", start_time=time(9), end_time=time(17), break_minutes=60)
    db.add_all([pod, selected_brand, other_brand, process, shift])
    db.flush()

    employee = Employee(
        organization_id=org.id,
        employee_code="SOLVER-E",
        full_name="Roster Employee",
        email="solver@example.test",
        pod_id=pod.id,
        weekly_off_days=[5, 6],
        preferred_off_days=[],
        preferred_shift_ids=[],
        skills=[],
    )
    selected_relation = BrandProcess(brand_id=selected_brand.id, process_id=process.id, default_shift_id=shift.id)
    other_relation = BrandProcess(brand_id=other_brand.id, process_id=process.id, default_shift_id=shift.id)
    db.add_all([employee, selected_relation, other_relation])
    db.flush()
    db.add_all([
        EmployeeAssignment(employee_id=employee.id, brand_process_id=selected_relation.id, effective_start=date(2020, 1, 1), allocation_percent=100),
        CoverageRequirement(brand_process_id=selected_relation.id, min_staff=1, shift_id=shift.id),
        CoverageRequirement(brand_process_id=other_relation.id, min_staff=1, shift_id=shift.id),
    ])
    db.flush()

    result = generate_month(
        db,
        org.id,
        RosterGenerateInput(year=2027, month=1, brand_ids=[selected_brand.id], time_limit_seconds=5),
    )

    assert result["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    assert result["assignment_count"] > 0
    assert result["validation"]["valid"] is True
    assert not any(
        conflict.get("brand_id") == other_brand.id
        for conflict in result["validation"]["conflicts"]
    )


def test_cpsat_balances_workload_by_shift_minutes(db):
    org = Organization(name="Workload fairness organization")
    db.add(org)
    db.flush()
    brand = Brand(organization_id=org.id, code="FAIR-B", name="Fairness brand", calendar_days=[0, 1, 2, 3, 4])
    process = Process(organization_id=org.id, code="FAIR-P", name="Support")
    short_shift = Shift(organization_id=org.id, code="FAIR-4H15", name="Short", start_time=time(9, 15), end_time=time(13, 30), break_minutes=0)
    long_shift = Shift(organization_id=org.id, code="FAIR-7H45", name="Long", start_time=time(9, 15), end_time=time(17), break_minutes=0)
    db.add_all([brand, process, short_shift, long_shift])
    db.flush()
    relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=short_shift.id)
    workers = [
        Employee(organization_id=org.id, employee_code=f"FAIR-{index}", full_name=f"Fair worker {index}", email=f"fair-{index}@example.test", weekly_off_days=[], preferred_off_days=[], preferred_shift_ids=[], skills=[])
        for index in range(2)
    ]
    db.add_all([relation, *workers])
    db.flush()
    db.add_all([
        EmployeeAssignment(employee_id=worker.id, brand_process_id=relation.id, effective_start=date(2020, 1, 1), allocation_percent=100)
        for worker in workers
    ])
    day = date(2027, 1, 1)
    short_day = True
    while day.month == 1:
        if day.weekday() < 5:
            shift = short_shift if short_day else long_shift
            db.add(CoverageRequirement(brand_process_id=relation.id, date=day, min_staff=1, shift_id=shift.id))
            short_day = not short_day
        day = date.fromordinal(day.toordinal() + 1)
    db.flush()

    result = generate_month(db, org.id, RosterGenerateInput(year=2027, month=1, time_limit_seconds=5))

    assert result["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    version_id = result["version_id"]
    assigned_minutes = {worker.id: 0 for worker in workers}
    for assignment in db.query(RosterAssignment).filter_by(roster_version_id=version_id):
        assigned_minutes[assignment.employee_id] += shift_minutes(db.get(Shift, assignment.shift_id))
    assert all(assigned_minutes.values())
    assert max(assigned_minutes.values()) - min(assigned_minutes.values()) <= 15


def test_cpsat_can_schedule_optional_holiday_coverage_when_it_improves_fairness(db):
    org = Organization(name="Optional holiday organization")
    db.add(org)
    db.flush()
    brand = Brand(organization_id=org.id, code="OPT-B", name="Optional brand", calendar_days=[4, 5], holiday_policy="optional")
    process = Process(organization_id=org.id, code="OPT-P", name="Support")
    shift = Shift(organization_id=org.id, code="OPT-4H", name="Four hours", start_time=time(9), end_time=time(13), break_minutes=0)
    db.add_all([brand, process, shift])
    db.flush()
    relation = BrandProcess(brand_id=brand.id, process_id=process.id, default_shift_id=shift.id)
    workers = [
        Employee(organization_id=org.id, employee_code=f"OPT-{index}", full_name=f"Optional worker {index}", email=f"optional-{index}@example.test", weekly_off_days=[], preferred_off_days=[], preferred_shift_ids=[], skills=[])
        for index in range(2)
    ]
    db.add_all([relation, *workers])
    db.flush()
    db.add_all([
        EmployeeAssignment(employee_id=worker.id, brand_process_id=relation.id, effective_start=date(2020, 1, 1), allocation_percent=100)
        for worker in workers
    ])
    db.add(PublicHoliday(organization_id=org.id, name="Optional day", date=date(2027, 1, 2), region="Fictional", applies_to=["organization"]))
    db.flush()

    result = generate_month(db, org.id, RosterGenerateInput(year=2027, month=1, time_limit_seconds=5))

    assert result["solver_status"] in {"OPTIMAL", "FEASIBLE"}
    holiday_assignments = db.query(RosterAssignment).filter_by(
        roster_version_id=result["version_id"],
        date=date(2027, 1, 2),
    ).all()
    assert len(holiday_assignments) == 1
    assert result["validation"]["valid"] is True
