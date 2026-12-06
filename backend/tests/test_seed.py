from datetime import date

import scripts.seed as seed_module
from app.models import (
    Brand,
    BrandProcess,
    CoverageRequirement,
    Employee,
    EmployeeAssignment,
    LeaveRequest,
    Organization,
    Pod,
    Process,
    Shift,
    UserProfile,
)
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base
from app.schemas import RosterGenerateInput
from app.services.scheduler import generate_month


def test_demo_seed_is_idempotent_and_has_required_scale(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)

    seed_module.seed()

    # Simulate the old production seed: Lumen NDR's default was changed, but its
    # existing base coverage rule still referenced the eight-hour DAY shift.
    with Session(engine) as db:
        org = db.scalar(select(Organization).where(Organization.name == "DataStraw Demo Operations"))
        lumen = db.scalar(select(Brand).where(Brand.organization_id == org.id, Brand.code == "LUMEN"))
        ndr = db.scalar(select(Process).where(Process.organization_id == org.id, Process.code == "NDR"))
        relation = db.scalar(select(BrandProcess).where(BrandProcess.brand_id == lumen.id, BrandProcess.process_id == ndr.id))
        coverage = db.scalar(select(CoverageRequirement).where(
            CoverageRequirement.brand_process_id == relation.id,
            CoverageRequirement.date.is_(None),
            CoverageRequirement.weekday.is_(None),
        ))
        day_shift = db.scalar(select(Shift).where(Shift.organization_id == org.id, Shift.code == "DAY"))
        coverage.shift_id = day_shift.id
        legacy_leave = db.scalar(select(LeaveRequest).where(LeaveRequest.reason == "Sample planned leave request"))
        legacy_leave.reason = "Sample approved leave scenario"
        legacy_leave.status = "approved"
        for code in ("DS-003", "DS-004", "DS-006"):
            legacy_employee = db.scalar(select(Employee).where(Employee.organization_id == org.id, Employee.employee_code == code))
            legacy_employee.weekly_off_days = [5, 6]
        db.commit()

    seed_module.seed()

    with Session(engine) as db:
        org = db.scalar(select(Organization).where(Organization.name == "DataStraw Demo Operations"))
        assert org is not None
        assert db.scalar(select(func.count()).select_from(Employee).where(Employee.organization_id == org.id)) == 36
        assert db.scalar(select(func.count()).select_from(Brand).where(Brand.organization_id == org.id)) == 15
        assert db.scalar(select(func.count()).select_from(Pod).where(Pod.organization_id == org.id)) == 4
        assert db.scalar(select(func.count()).select_from(Process).where(Process.organization_id == org.id)) == 8
        assert db.scalar(select(func.count()).select_from(UserProfile).where(UserProfile.organization_id == org.id)) == 4
        assert {
            code: db.scalar(select(Employee.weekly_off_days).where(Employee.organization_id == org.id, Employee.employee_code == code))
            for code in ("DS-003", "DS-004", "DS-006")
        } == {"DS-003": [0, 1], "DS-004": [2, 3], "DS-006": [0, 1]}
        allocations = list(db.scalars(select(EmployeeAssignment).where(EmployeeAssignment.active.is_(True))))
        totals = {}
        for row in allocations:
            totals[row.employee_id] = totals.get(row.employee_id, 0) + row.allocation_percent
        assert all(total <= 100 for total in totals.values())

        urbanwear = db.scalar(select(Brand).where(Brand.organization_id == org.id, Brand.code == "URB"))
        urbanwear_people = list(db.scalars(select(Employee.id).join(EmployeeAssignment).join(BrandProcess).where(BrandProcess.brand_id == urbanwear.id).distinct()))
        assert len(urbanwear_people) == 1
        cedar = db.scalar(select(Brand).where(Brand.organization_id == org.id, Brand.code == "CEDAR"))
        overrides = list(db.scalars(select(BrandProcess).where(BrandProcess.brand_id == cedar.id)))
        assert {tuple(row.calendar_days) for row in overrides} == {(0, 1, 2, 3, 4), (0, 1, 2, 3, 4, 5)}

        sample_leave = db.scalar(select(LeaveRequest).where(LeaveRequest.reason == "Sample planned leave request"))
        assert sample_leave is not None
        assert sample_leave.status == "pending"

        lumen = db.scalar(select(Brand).where(Brand.organization_id == org.id, Brand.code == "LUMEN"))
        ndr = db.scalar(select(Process).where(Process.organization_id == org.id, Process.code == "NDR"))
        lumen_ndr = db.scalar(select(BrandProcess).where(BrandProcess.brand_id == lumen.id, BrandProcess.process_id == ndr.id))
        coverage = db.scalar(select(CoverageRequirement).where(
            CoverageRequirement.brand_process_id == lumen_ndr.id,
            CoverageRequirement.date.is_(None),
            CoverageRequirement.weekday.is_(None),
        ))
        ndr_lite = db.scalar(select(Shift).where(Shift.organization_id == org.id, Shift.code == "NDR-LITE"))
        assert lumen_ndr.default_shift_id == ndr_lite.id
        assert coverage.shift_id == ndr_lite.id

        generated = generate_month(
            db,
            org.id,
            RosterGenerateInput(year=sample_leave.start_date.year, month=sample_leave.start_date.month),
        )
        assert generated["solver_status"] in {"OPTIMAL", "FEASIBLE"}
        assert generated["validation"]["valid"] is True
        assert generated["validation"]["critical_count"] == 0
        assert len(generated["pending_leave_warnings"]) == 1

    Base.metadata.drop_all(engine)
    engine.dispose()
