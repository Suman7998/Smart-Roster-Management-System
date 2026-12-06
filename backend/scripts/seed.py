"""Idempotent fictional demo dataset for local or Supabase PostgreSQL."""
from datetime import date, time, timedelta

import bcrypt
from sqlalchemy import select

from app.core.database import SessionLocal
from app.models import (
    Brand,
    BrandProcess,
    CompOffRequest,
    CoverageRequirement,
    Employee,
    EmployeeAssignment,
    EmployeeAvailability,
    LeaveRequest,
    Organization,
    Pod,
    Process,
    PublicHoliday,
    Shift,
    UserProfile,
)


def _row(db, model, **keys):
    item = db.scalar(select(model).filter_by(**keys))
    if item is None:
        item = model(**keys)
        db.add(item)
        db.flush()
    return item


def _password(value: str) -> str:
    return bcrypt.hashpw(value.encode(), bcrypt.gensalt()).decode()


def seed() -> None:
    db = SessionLocal()
    try:
        org = _row(db, Organization, name="DataStraw Demo Operations")
        org.timezone = "Asia/Kolkata"
        pods = []
        for index, name in enumerate(["Customer Experience", "Growth Operations", "Retention & Care", "Specialist Services"], start=1):
            pods.append(_row(db, Pod, organization_id=org.id, code=f"POD-{index:02}", name=name))

        process_defs = [
            ("CS", "Customer Support", ["cs"]),
            ("ACC", "Abandoned Cart Conversions", ["acc"]),
            ("RET", "Retention", ["ret"]),
            ("NDR", "Non-Delivery Report Management", ["ndr"]),
            ("QA", "Quality Assurance", ["qa"]),
            ("BKO", "Back Office Operations", ["bko"]),
            ("BIL", "Billing Support", ["bil"]),
            ("SOC", "Social Care", ["soc"]),
        ]
        processes = {code: _row(db, Process, organization_id=org.id, code=code, name=name) for code, name, _ in process_defs}
        for code, _, skills in process_defs:
            processes[code].required_skills = skills

        shift_defs = [
            ("DAY", "Day shift", time(9, 0), time(17, 0), 60),
            ("EVE", "Evening shift", time(13, 0), time(21, 0), 60),
            ("CS-SHORT", "UrbanWear CS window", time(6, 0), time(8, 0), 0),
            ("ACC-SHORT", "UrbanWear ACC window", time(9, 0), time(11, 0), 0),
            ("NDR-SHORT", "UrbanWear NDR window", time(12, 0), time(14, 0), 0),
            ("NDR-LITE", "NDR coverage window", time(12, 0), time(14, 0), 0),
        ]
        shifts = {}
        for code, name, start, end, break_minutes in shift_defs:
            shifts[code] = _row(db, Shift, organization_id=org.id, code=code, name=name, start_time=start, end_time=end)
            shifts[code].break_minutes = break_minutes

        names = [
            "Aarav Mehta", "Aditi Rao", "Kabir Shah", "Mira Nair", "Rohan Iyer", "Ishita Sen",
            "Dev Malhotra", "Anaya Das", "Vivaan Kulkarni", "Sana Kapoor", "Arjun Pillai", "Kiara Bose",
            "Neel Banerjee", "Tara Menon", "Reyansh Gupta", "Myra Joshi", "Ishaan Bhat", "Zoya Khan",
            "Advik Sethi", "Nisha Thomas", "Dhruv Anand", "Riya Chawla", "Atharv Rao", "Meera Krishnan",
            "Arnav Dutta", "Aanya Verma", "Kian Fernandes", "Sia Mukherjee", "Parth Desai", "Navya Reddy",
            "Samir Roy", "Aisha Qureshi", "Ritvik Jain", "Anvi Shetty", "Yash Bansal", "Diya Suresh",
        ]
        skill_codes = [x[0].lower() for x in process_defs]
        employee_skills = []
        for index, name in enumerate(names):
            skills = {skill_codes[index % len(skill_codes)], skill_codes[(index + 3) % len(skill_codes)]}
            if index == 0:
                skills.update(["cs", "acc", "ndr"])
            if index in {1, 2, 3, 4, 5, 6, 7}:
                skills.update(["cs", "ndr", "ret"])
            pod = pods[index % len(pods)]
            employee = _row(
                db, Employee,
                organization_id=org.id,
                employee_code=f"DS-{index + 1:03}",
                full_name=name,
                email=f"employee{index + 1:02}@example.test",
            )
            employee.job_title = "Pod Lead" if index in {0, 9, 18, 27} else "Operations Associate"
            employee.pod_id = pod.id
            employee.status = "active"
            employee.active = True
            employee.joining_date = date(2022 + (index % 4), 1 + (index % 12), 1)
            employee.max_weekly_hours = 45 if index == 0 else 40
            employee.min_rest_hours = 1 if index == 0 else 11
            employee.weekly_off_days = [] if index == 0 else ([6] if index in {6, 8} else ([5, 6] if index in {1, 4, 7} or index >= 9 else [[5, 6], [0, 1], [2, 3]][(index - 1) % 3]))
            employee.preferred_off_days = [5 + (index % 2)]
            employee.skills = sorted(skills)
            employee_skills.append((employee, skills))
        db.flush()
        for index in [0, 9, 18, 27]:
            pods[index // 9].lead_employee_id = db.scalar(select(Employee.id).where(Employee.employee_code == f"DS-{index + 1:03}"))

        user_specs = [
            ("manager@example.test", "Demo Operations Manager", "operations_manager", None),
            ("podlead@example.test", "Demo Pod Lead", "pod_lead", "DS-001"),
            ("employee@example.test", "Demo Employee", "employee", "DS-002"),
            ("viewer@example.test", "Demo Viewer", "read_only_viewer", None),
        ]
        for email, full_name, role, code in user_specs:
            employee = db.scalar(select(Employee).where(Employee.employee_code == code)) if code else None
            user = _row(db, UserProfile, organization_id=org.id, email=email, full_name=full_name)
            user.role = role
            user.employee_id = employee.id if employee else None
            if not user.password_hash:
                user.password_hash = _password("RosterDemo2026!")
            user.active = True

        # Synthetic dates and names make it clear this is a sample calendar, not public guidance.
        for name, holiday_date in [
            ("Demo New Cycle", date(2027, 1, 1)),
            ("Demo Spring Pause", date(2027, 3, 20)),
            ("Demo Midyear Day", date(2027, 7, 15)),
            ("Demo Year End", date(2027, 12, 31)),
        ]:
            holiday = db.scalar(select(PublicHoliday).where(PublicHoliday.organization_id == org.id, PublicHoliday.date == holiday_date, PublicHoliday.name == name))
            if not holiday:
                db.add(PublicHoliday(organization_id=org.id, name=name, date=holiday_date, region="Fictional DataStraw demo calendar", applies_to=["organization"]))

        brand_defs = [
            ("URB", "UrbanWear", list(range(7)), "open"),
            ("NORTH", "Northwind Goods", list(range(7)), "closed"),
            ("LUMEN", "Lumen Home", [0, 1, 2, 3, 4, 5], "closed"),
            ("CEDAR", "Cedar & Salt", [0, 1, 2, 3, 4], "closed"),
            ("MINT", "Mint & Main", [0, 1, 2, 3, 4], "open"),
            ("TERRA", "TerraTrail", [0, 1, 2, 3, 4], "closed"),
            ("BLOOM", "Bloom Pantry", [0, 1, 2, 3, 4], "open"),
            ("MELLOW", "Mellow Living", [0, 1, 2, 3, 4], "open"),
            ("PAPER", "Paper Harbor", [0, 1, 2, 3, 4], "closed"),
            ("CIRRUS", "Cirrus Audio", [0, 1, 2, 3, 4], "open"),
            ("SOLACE", "Solace Care", [0, 1, 2, 3, 4], "closed"),
            ("FABLE", "Fable & Field", [0, 1, 2, 3, 4], "open"),
            ("WILLOW", "Willow Market", [0, 1, 2, 3, 4], "closed"),
            ("NOVA", "Nova Kitchen", [0, 1, 2, 3, 4], "open"),
            ("ORBIT", "Orbit Essentials", [0, 1, 2, 3, 4], "closed"),
        ]
        brands = []
        for code, name, days, holiday_policy in brand_defs:
            brand = _row(db, Brand, organization_id=org.id, code=code, name=name)
            brand.calendar_days = days
            brand.holiday_policy = holiday_policy
            brand.timezone = "Asia/Kolkata"
            brand.description = "Fictional sample brand for roster scenarios."
            brands.append(brand)
        db.flush()

        assignments = []

        def link(brand_idx, process_code, employee_idx, shift_code="DAY", days=None, holiday=None, allocation=100):
            brand = brands[brand_idx]
            process = processes[process_code]
            employee = db.scalar(select(Employee).where(Employee.employee_code == f"DS-{employee_idx + 1:03}"))
            employee.skills = sorted(set(employee.skills or []) | set(process.required_skills or []))
            bp = _row(db, BrandProcess, brand_id=brand.id, process_id=process.id)
            if days is not None:
                bp.calendar_days = days
            if holiday is not None:
                bp.holiday_policy = holiday
            bp.default_shift_id = shifts[shift_code].id
            bp.active = True
            assignment = db.scalar(select(EmployeeAssignment).where(EmployeeAssignment.employee_id == employee.id, EmployeeAssignment.brand_process_id == bp.id, EmployeeAssignment.effective_start == date(2020, 1, 1)))
            if assignment is None:
                assignment = EmployeeAssignment(employee_id=employee.id, brand_process_id=bp.id, role="associate", allocation_percent=allocation, effective_start=date(2020, 1, 1), active=True)
                db.add(assignment)
            else:
                assignment.allocation_percent = allocation
                assignment.active = True
            coverage_rules = list(db.scalars(select(CoverageRequirement).where(
                CoverageRequirement.brand_process_id == bp.id,
                CoverageRequirement.weekday.is_(None),
                CoverageRequirement.date.is_(None),
            )))
            if not coverage_rules:
                db.add(CoverageRequirement(brand_process_id=bp.id, min_staff=1, shift_id=shifts[shift_code].id))
            else:
                for rule in coverage_rules:
                    rule.shift_id = shifts[shift_code].id
            assignments.append((employee, bp, process))
            return bp

        # Single resource, several sequential process windows on a 365-day operating brand.
        urban_cs = link(0, "CS", 0, "CS-SHORT", allocation=40)
        link(0, "ACC", 0, "ACC-SHORT", allocation=30)
        link(0, "NDR", 0, "NDR-SHORT", allocation=30)
        # Shared process with three resources; weekday offs rotate across employees.
        north_cs = link(1, "CS", 1, "DAY", allocation=100)
        link(1, "CS", 2, "DAY", allocation=100)
        link(1, "CS", 3, "DAY", allocation=100)
        # Sunday and fictional public holidays are closed at brand level; CS overrides Sunday.
        link(2, "CS", 4, "DAY", days=list(range(7)), holiday="closed", allocation=100)
        link(2, "CS", 5, "DAY", days=list(range(7)), holiday="closed", allocation=100)
        link(2, "NDR", 6, "NDR-LITE", days=[0, 1, 2, 3, 4, 5], holiday="closed", allocation=100)
        # Same brand, different process calendars: CS weekdays, NDR Monday-Saturday.
        link(3, "CS", 7, "DAY", days=[0, 1, 2, 3, 4], allocation=100)
        link(3, "NDR", 8, "NDR-LITE", days=[0, 1, 2, 3, 4, 5], allocation=100)
        single_processes = ["CS", "ACC", "RET", "NDR", "QA", "BKO", "BIL", "SOC", "CS", "RET", "BIL"]
        for offset, code in enumerate(single_processes, start=4):
            link(offset, code, 9 + offset - 4, "DAY", allocation=100)

        # Set the daily CS rule for UrbanWear to allow one person to cover three non-overlapping windows.
        for requirement in db.scalars(select(CoverageRequirement).where(CoverageRequirement.brand_process_id == urban_cs.id)):
            requirement.min_staff = 1
        # Keep the default company roster feasible while providing a pending leave
        # request that managers can approve to exercise the coverage-gap workflow.
        sample_employee = db.scalar(select(Employee).where(Employee.employee_code == "DS-010"))
        leave_start = date.today() + timedelta(days=4)
        legacy_leave = db.scalar(select(LeaveRequest).where(
            LeaveRequest.employee_id == sample_employee.id,
            LeaveRequest.reason == "Sample approved leave scenario",
        ))
        if legacy_leave:
            legacy_leave.reason = "Sample planned leave request"
            legacy_leave.status = "pending"
            db.flush()
        leave = db.scalar(select(LeaveRequest).where(
            LeaveRequest.employee_id == sample_employee.id,
            LeaveRequest.reason == "Sample planned leave request",
        ))
        if not leave:
            db.add(LeaveRequest(employee_id=sample_employee.id, leave_type="planned", start_date=leave_start, end_date=leave_start, reason="Sample planned leave request", status="pending"))
        if not db.scalar(select(CompOffRequest.id).where(CompOffRequest.employee_id == sample_employee.id, CompOffRequest.requested_date == date.today() + timedelta(days=20))):
            db.add(CompOffRequest(employee_id=sample_employee.id, earned_date=date.today() - timedelta(days=7), requested_date=date.today() + timedelta(days=20), reason="Sample comp-off request", status="pending"))

        # Explicitly unassigned, skilled staff are visible as backup recommendations.
        for employee, skills in employee_skills[20:]:
            employee.skills = sorted(set(employee.skills or []) | {"cs", "acc", "ndr", "ret"})
        db.commit()
        print("Seed completed: 36 employees, 15 brands, 4 pods, 8 processes, fictional holiday data.")
        print("Local demo login: manager@example.test / RosterDemo2026!")
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    seed()
