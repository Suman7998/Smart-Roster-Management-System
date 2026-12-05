from datetime import date

import scripts.seed as seed_module
from app.models import Brand, BrandProcess, Employee, EmployeeAssignment, Organization, Pod, Process, UserProfile
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import Base


def test_demo_seed_is_idempotent_and_has_required_scale(monkeypatch):
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session_factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    monkeypatch.setattr(seed_module, "SessionLocal", session_factory)

    seed_module.seed()
    seed_module.seed()

    with Session(engine) as db:
        org = db.scalar(select(Organization).where(Organization.name == "DataStraw Demo Operations"))
        assert org is not None
        assert db.scalar(select(func.count()).select_from(Employee).where(Employee.organization_id == org.id)) == 36
        assert db.scalar(select(func.count()).select_from(Brand).where(Brand.organization_id == org.id)) == 15
        assert db.scalar(select(func.count()).select_from(Pod).where(Pod.organization_id == org.id)) == 4
        assert db.scalar(select(func.count()).select_from(Process).where(Process.organization_id == org.id)) == 8
        assert db.scalar(select(func.count()).select_from(UserProfile).where(UserProfile.organization_id == org.id)) == 4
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

    Base.metadata.drop_all(engine)
    engine.dispose()
