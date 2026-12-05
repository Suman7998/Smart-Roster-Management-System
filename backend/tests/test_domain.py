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
    Process,
    PublicHoliday,
    Roster,
    RosterAssignment,
    RosterVersion,
    Shift,
)
from app.services.calendars import calendar_open
from app.services.time_utils import shift_minutes
from app.services.validation import validate_version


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
    db.add(CoverageRequirement(brand_process_id=relation.id, min_staff=1, shift_id=shift.id))
    roster = Roster(organization_id=org.id, name="February test", year=2024, month=2, status="draft")
    db.add(roster)
    db.flush()
    version = RosterVersion(roster_id=roster.id, version_number=1, solver_status="FEASIBLE")
    db.add(version)
    db.flush()
    db.add(RosterAssignment(roster_version_id=version.id, employee_id=employee.id, brand_process_id=relation.id, date=date(2024, 2, 1), shift_id=shift.id))
    db.flush()

    result = validate_version(db, version.id)

    assert result["valid"] is False
    assert result["critical_count"] == 28
    gap = next(item for item in result["conflicts"] if item["type"] == "coverage_gap")
    assert gap["required"] == 1 and gap["actual"] == 0
    assert gap["recommendations"][0]["employee_name"] == "Backup worker"
    assert gap["recommendations"][0]["requires_assignment"] is True
