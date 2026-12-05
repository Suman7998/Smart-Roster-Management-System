import csv
import io
from datetime import date, datetime, timezone

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.core.security import current_user, issue_local_token, require_roles, verify_password
from app.models import (
    AuditLog,
    Brand,
    BrandProcess,
    CalendarException,
    CompOffRequest,
    CoverageRequirement,
    Employee,
    EmployeeAssignment,
    EmployeeAvailability,
    LeaveRequest,
    Notification,
    Organization,
    Pod,
    Process,
    PublicHoliday,
    Roster,
    RosterApproval,
    RosterAssignment,
    RosterVersion,
    Shift,
    UserProfile,
)
from app.schemas import (
    AssignmentInput,
    AvailabilityInput,
    BrandInput,
    BrandProcessInput,
    CoverageInput,
    EmployeeInput,
    GenericUpdate,
    HolidayInput,
    LeaveInput,
    LoginInput,
    PodInput,
    ProcessInput,
    RosterEditInput,
    RosterGenerateInput,
    ShiftInput,
)
from app.services.scheduler import generate_month
from app.services.validation import validate_version

app = FastAPI(title=settings.app_name, version="1.0.0", description="Constraint-optimized workforce scheduling API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

MANAGERS = ("super_admin", "operations_manager")


def _dict(obj):
    return {k: v for k, v in vars(obj).items() if not k.startswith("_")}


def _audit(db: Session, user: UserProfile, action: str, entity_type: str, entity_id: str, details=None):
    db.add(AuditLog(organization_id=user.organization_id, actor_id=user.id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


def _scope_employee(db: Session, user: UserProfile, employee_id: str) -> Employee:
    entity = db.get(Employee, employee_id)
    if not entity or entity.organization_id != user.organization_id:
        raise HTTPException(404, "Employee was not found")
    return entity


def _scope_brand_process(db: Session, user: UserProfile, relation_id: str) -> BrandProcess:
    relation = db.get(BrandProcess, relation_id)
    if not relation:
        raise HTTPException(404, "Brand process was not found")
    brand = db.get(Brand, relation.brand_id)
    if not brand or brand.organization_id != user.organization_id:
        raise HTTPException(404, "Brand process was not found")
    return relation


def _notification(db: Session, user: UserProfile, kind: str, title: str, message: str):
    db.add(Notification(organization_id=user.organization_id, kind=kind, title=title, message=message))


def _revalidate_affected_drafts(db: Session, organization_id: str, employee_id: str, start_date: date, end_date: date, reason: str):
    versions = list(db.scalars(select(RosterVersion).join(Roster).where(Roster.organization_id == organization_id)))
    affected = []
    for version in versions:
        roster = db.get(Roster, version.roster_id)
        month_start = date(roster.year, roster.month, 1)
        month_end = date(roster.year + (roster.month == 12), (roster.month % 12) + 1, 1)
        if not (month_start <= end_date and start_date < month_end):
            continue
        has_work = db.scalar(select(RosterAssignment.id).where(RosterAssignment.roster_version_id == version.id, RosterAssignment.employee_id == employee_id, RosterAssignment.date >= start_date, RosterAssignment.date <= end_date).limit(1))
        if not has_work:
            continue
        if roster.status == "published":
            db.add(Notification(organization_id=organization_id, kind="roster.impact", title="Published roster may be impacted", message=f"{reason} overlaps published roster {roster.name}. Review the next draft before changing the published record."))
            continue
        version.validation = validate_version(db, version.id)
        affected.append(version.id)
    if affected:
        db.add(Notification(organization_id=organization_id, kind="roster.revalidation", title="Roster validation refreshed", message=f"{reason} changed validation for {len(affected)} saved draft version(s)."))
    return affected


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ok", "database": "connected", "environment": settings.app_env}


@app.post("/api/auth/login")
def local_login(payload: LoginInput, db: Session = Depends(get_db)):
    if settings.auth_mode != "local":
        raise HTTPException(404, "Password login is provided by Supabase Auth")
    user = db.scalar(select(UserProfile).where(func.lower(UserProfile.email) == payload.email.lower(), UserProfile.active.is_(True)))
    if not user or not user.password_hash or not verify_password(payload.password, user.password_hash):
        raise HTTPException(401, "Email or password is incorrect")
    return {"access_token": issue_local_token(user), "token_type": "bearer", "user": _dict(user)}


@app.get("/api/auth/me")
def auth_me(user: UserProfile = Depends(current_user)):
    return {**_dict(user), "permissions": _permissions(user.role)}


def _permissions(role: str) -> list[str]:
    if role in MANAGERS:
        return ["operations:read", "operations:write", "rosters:generate", "rosters:approve", "rosters:publish", "users:manage"]
    if role == "pod_lead":
        return ["pod:read", "rosters:review", "rosters:approve"]
    if role == "employee":
        return ["self:read", "leave:request", "availability:update"]
    return ["rosters:read", "coverage:read"]


@app.get("/api/dashboard")
def dashboard(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    org = user.organization_id
    employee_count = db.scalar(select(func.count()).select_from(Employee).where(Employee.organization_id == org, Employee.active.is_(True))) or 0
    brand_count = db.scalar(select(func.count()).select_from(Brand).where(Brand.organization_id == org, Brand.active.is_(True))) or 0
    process_count = db.scalar(select(func.count()).select_from(Process).where(Process.organization_id == org, Process.active.is_(True))) or 0
    pod_count = db.scalar(select(func.count()).select_from(Pod).where(Pod.organization_id == org, Pod.active.is_(True))) or 0
    pending_leaves = db.scalar(select(func.count()).select_from(LeaveRequest).join(Employee).where(Employee.organization_id == org, LeaveRequest.status == "pending")) or 0
    latest = db.scalar(select(RosterVersion).join(Roster).where(Roster.organization_id == org).order_by(RosterVersion.created_at.desc()).limit(1))
    return {
        "employees": employee_count,
        "brands": brand_count,
        "processes": process_count,
        "pods": pod_count,
        "pending_leaves": pending_leaves,
        "latest_roster": {"id": latest.roster_id, "version_id": latest.id, "status": latest.solver_status, "validation": latest.validation} if latest else None,
    }


@app.get("/api/employees")
def list_employees(
    search: str | None = None,
    pod_id: str | None = None,
    status: str | None = None,
    brand_id: str | None = None,
    process_id: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db), user: UserProfile = Depends(current_user),
):
    query = select(Employee).where(Employee.organization_id == user.organization_id)
    if search:
        needle = f"%{search.strip()}%"
        query = query.where(Employee.full_name.ilike(needle) | Employee.employee_code.ilike(needle) | Employee.email.ilike(needle))
    if pod_id:
        query = query.where(Employee.pod_id == pod_id)
    if status:
        query = query.where(Employee.status == status)
    if brand_id or process_id:
        query = query.join(EmployeeAssignment, EmployeeAssignment.employee_id == Employee.id).join(BrandProcess, BrandProcess.id == EmployeeAssignment.brand_process_id)
        if brand_id:
            query = query.where(BrandProcess.brand_id == brand_id)
        if process_id:
            query = query.where(BrandProcess.process_id == process_id)
        query = query.distinct()
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = db.scalars(query.order_by(Employee.full_name).offset(offset).limit(limit)).all()
    return {"items": [_dict(x) for x in rows], "total": total, "limit": limit, "offset": offset}


@app.post("/api/employees")
def create_employee(payload: EmployeeInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    if payload.pod_id:
        pod = db.get(Pod, payload.pod_id)
        if not pod or pod.organization_id != user.organization_id:
            raise HTTPException(400, "Pod is not part of this organization")
    employee = Employee(organization_id=user.organization_id, **payload.model_dump())
    db.add(employee)
    db.flush()
    _audit(db, user, "employee.created", "employee", employee.id)
    db.commit()
    db.refresh(employee)
    return _dict(employee)


@app.get("/api/employees/{employee_id}")
def get_employee(employee_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    employee = _scope_employee(db, user, employee_id)
    assignments = list(db.scalars(select(EmployeeAssignment).where(EmployeeAssignment.employee_id == employee.id, EmployeeAssignment.active.is_(True))))
    return {**_dict(employee), "assignments": [_dict(x) for x in assignments]}


@app.patch("/api/employees/{employee_id}")
def update_employee(employee_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    employee = _scope_employee(db, user, employee_id)
    allowed = set(EmployeeInput.model_fields)
    for key, value in payload.values.items():
        if key in allowed and key != "employee_code":
            setattr(employee, key, value)
    _audit(db, user, "employee.updated", "employee", employee.id, payload.values)
    db.commit()
    db.refresh(employee)
    return _dict(employee)


@app.post("/api/employees/{employee_id}/deactivate")
def deactivate_employee(employee_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    employee = _scope_employee(db, user, employee_id)
    employee.active = False
    employee.status = "inactive"
    _audit(db, user, "employee.deactivated", "employee", employee.id)
    db.commit()
    return {"id": employee.id, "status": employee.status}


@app.post("/api/employees/{employee_id}/reactivate")
def reactivate_employee(employee_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    employee = _scope_employee(db, user, employee_id)
    employee.active = True
    employee.status = "active"
    _audit(db, user, "employee.reactivated", "employee", employee.id)
    db.commit()
    return {"id": employee.id, "status": employee.status}


@app.get("/api/pods")
def list_pods(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    pods = list(db.scalars(select(Pod).where(Pod.organization_id == user.organization_id).order_by(Pod.name)))
    return [{**_dict(p), "employee_count": db.scalar(select(func.count()).select_from(Employee).where(Employee.pod_id == p.id, Employee.active.is_(True))) or 0} for p in pods]


@app.post("/api/pods")
def create_pod(payload: PodInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    if payload.lead_employee_id:
        _scope_employee(db, user, payload.lead_employee_id)
    entity = Pod(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/brands")
def list_brands(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    return [_dict(x) for x in db.scalars(select(Brand).where(Brand.organization_id == user.organization_id).order_by(Brand.name))]


@app.post("/api/brands")
def create_brand(payload: BrandInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    if any(day not in range(7) for day in payload.calendar_days):
        raise HTTPException(422, "Calendar weekdays must use values 0 through 6")
    entity = Brand(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/brands/{brand_id}")
def brand_detail(brand_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    brand = db.get(Brand, brand_id)
    if not brand or brand.organization_id != user.organization_id:
        raise HTTPException(404, "Brand was not found")
    relations = list(db.scalars(select(BrandProcess).where(BrandProcess.brand_id == brand.id)))
    result = []
    for relation in relations:
        process = db.get(Process, relation.process_id)
        result.append({**_dict(relation), "process": _dict(process) if process else None})
    return {**_dict(brand), "processes": result}


@app.get("/api/processes")
def list_processes(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    return [_dict(x) for x in db.scalars(select(Process).where(Process.organization_id == user.organization_id).order_by(Process.name))]


@app.post("/api/processes")
def create_process(payload: ProcessInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = Process(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/brand-processes")
def list_brand_processes(brand_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(BrandProcess).join(Brand).where(Brand.organization_id == user.organization_id)
    if brand_id:
        query = query.where(BrandProcess.brand_id == brand_id)
    result = []
    for item in db.scalars(query):
        result.append({**_dict(item), "brand": _dict(db.get(Brand, item.brand_id)), "process": _dict(db.get(Process, item.process_id))})
    return result


@app.post("/api/brand-processes")
def create_brand_process(payload: BrandProcessInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    brand = db.get(Brand, payload.brand_id)
    process = db.get(Process, payload.process_id)
    if not brand or brand.organization_id != user.organization_id or not process or process.organization_id != user.organization_id:
        raise HTTPException(400, "Brand and process must belong to this organization")
    entity = BrandProcess(**payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/shifts")
def list_shifts(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    return [{**_dict(s), "duration_hours": s.duration_hours} for s in db.scalars(select(Shift).where(Shift.organization_id == user.organization_id).order_by(Shift.start_time))]


@app.post("/api/shifts")
def create_shift(payload: ShiftInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = Shift(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return {**_dict(entity), "duration_hours": entity.duration_hours}


@app.get("/api/assignments")
def list_assignments(employee_id: str | None = None, brand_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(EmployeeAssignment).join(Employee, Employee.id == EmployeeAssignment.employee_id).join(BrandProcess, BrandProcess.id == EmployeeAssignment.brand_process_id).join(Brand, Brand.id == BrandProcess.brand_id).where(Employee.organization_id == user.organization_id)
    if employee_id:
        query = query.where(EmployeeAssignment.employee_id == employee_id)
    if brand_id:
        query = query.where(BrandProcess.brand_id == brand_id)
    rows = []
    for a in db.scalars(query):
        relation = db.get(BrandProcess, a.brand_process_id)
        rows.append({**_dict(a), "employee": _dict(db.get(Employee, a.employee_id)), "brand": _dict(db.get(Brand, relation.brand_id)), "process": _dict(db.get(Process, relation.process_id))})
    return rows


@app.post("/api/assignments")
def create_assignment(payload: AssignmentInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    employee = _scope_employee(db, user, payload.employee_id)
    relation = _scope_brand_process(db, user, payload.brand_process_id)
    process = db.get(Process, relation.process_id)
    if not set(process.required_skills or []).issubset(set(employee.skills or [])):
        raise HTTPException(422, "Employee lacks one or more skills required by this process")
    existing = list(db.scalars(select(EmployeeAssignment).where(EmployeeAssignment.employee_id == employee.id, EmployeeAssignment.active.is_(True))))
    overlap = sum(a.allocation_percent for a in existing if not (payload.effective_end and a.effective_start > payload.effective_end) and not (a.effective_end and a.effective_end < payload.effective_start))
    if overlap + payload.allocation_percent > 100:
        raise HTTPException(409, f"This assignment would allocate {overlap + payload.allocation_percent}% of {employee.full_name}'s capacity")
    entity = EmployeeAssignment(**payload.model_dump())
    db.add(entity)
    db.flush()
    _audit(db, user, "assignment.created", "employee_assignment", entity.id)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/coverage-requirements")
def list_coverage(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(CoverageRequirement).join(BrandProcess).join(Brand).where(Brand.organization_id == user.organization_id)
    return [_dict(x) for x in db.scalars(query)]


@app.post("/api/coverage-requirements")
def create_coverage(payload: CoverageInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    _scope_brand_process(db, user, payload.brand_process_id)
    if payload.date is None and payload.weekday is None:
        raise HTTPException(422, "Set either a specific date or a weekday")
    entity = CoverageRequirement(**payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/availability")
def list_availability(employee_id: str | None = None, start: date | None = None, end: date | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(EmployeeAvailability).join(Employee).where(Employee.organization_id == user.organization_id)
    if employee_id:
        query = query.where(EmployeeAvailability.employee_id == employee_id)
    if start:
        query = query.where(EmployeeAvailability.date >= start)
    if end:
        query = query.where(EmployeeAvailability.date <= end)
    return [_dict(x) for x in db.scalars(query.order_by(EmployeeAvailability.date))]


@app.post("/api/availability")
def create_availability(payload: AvailabilityInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS, "employee"))):
    employee = _scope_employee(db, user, payload.employee_id)
    if user.role == "employee" and user.employee_id != employee.id:
        raise HTTPException(403, "Employees can only update their own availability")
    entity = EmployeeAvailability(**payload.model_dump())
    db.add(entity)
    db.flush()
    affected = _revalidate_affected_drafts(db, user.organization_id, employee.id, payload.date, payload.date, "An availability change")
    _audit(db, user, "availability.created", "availability", entity.id)
    db.commit()
    db.refresh(entity)
    return {**_dict(entity), "affected_roster_versions": affected}


@app.get("/api/leaves")
def list_leaves(status: str | None = None, employee_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(LeaveRequest).join(Employee).where(Employee.organization_id == user.organization_id)
    if status:
        query = query.where(LeaveRequest.status == status)
    if employee_id:
        query = query.where(LeaveRequest.employee_id == employee_id)
    if user.role == "employee":
        query = query.where(LeaveRequest.employee_id == user.employee_id)
    return [_dict(x) for x in db.scalars(query.order_by(LeaveRequest.created_at.desc()))]


@app.post("/api/leaves")
def request_leave(payload: LeaveInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS, "employee"))):
    employee = _scope_employee(db, user, payload.employee_id)
    if user.role == "employee" and user.employee_id != employee.id:
        raise HTTPException(403, "Employees can only request their own leave")
    if payload.end_date < payload.start_date:
        raise HTTPException(422, "Leave end date must be on or after its start date")
    entity = LeaveRequest(**payload.model_dump())
    db.add(entity)
    db.flush()
    _notification(db, user, "leave.requested", "Leave request submitted", f"{employee.full_name} requested leave starting {payload.start_date}.")
    _audit(db, user, "leave.requested", "leave_request", entity.id)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.post("/api/leaves/{leave_id}/decision")
def decide_leave(leave_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = db.get(LeaveRequest, leave_id)
    employee = db.get(Employee, entity.employee_id) if entity else None
    if not entity or not employee or employee.organization_id != user.organization_id:
        raise HTTPException(404, "Leave request was not found")
    decision = payload.values.get("status")
    if entity.status != "pending" or decision not in {"approved", "rejected"}:
        raise HTTPException(409, "Only pending leave can be approved or rejected")
    entity.status = decision
    entity.approver_id = user.id
    entity.decided_at = datetime.now(timezone.utc)
    affected = []
    if decision == "approved":
        db.flush()
        affected = _revalidate_affected_drafts(db, user.organization_id, employee.id, entity.start_date, entity.end_date, "An approved leave")
    _notification(db, user, f"leave.{decision}", f"Leave {decision}", f"Leave request for {employee.full_name} was {decision}.")
    _audit(db, user, f"leave.{decision}", "leave_request", entity.id)
    db.commit()
    return {**_dict(entity), "affected_roster_versions": affected}


@app.get("/api/comp-offs")
def list_comp_offs(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(CompOffRequest).join(Employee).where(Employee.organization_id == user.organization_id)
    if user.role == "employee":
        query = query.where(CompOffRequest.employee_id == user.employee_id)
    return [_dict(x) for x in db.scalars(query.order_by(CompOffRequest.created_at.desc()))]


@app.post("/api/comp-offs")
def create_comp_off(payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS, "employee"))):
    values = payload.values
    employee = _scope_employee(db, user, values.get("employee_id", ""))
    if user.role == "employee" and user.employee_id != employee.id:
        raise HTTPException(403, "Employees can only request their own comp-off")
    entity = CompOffRequest(employee_id=employee.id, earned_date=date.fromisoformat(values["earned_date"]), requested_date=date.fromisoformat(values["requested_date"]), reason=values.get("reason", ""))
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.post("/api/comp-offs/{request_id}/decision")
def decide_comp_off(request_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = db.get(CompOffRequest, request_id)
    employee = db.get(Employee, entity.employee_id) if entity else None
    status = payload.values.get("status")
    if not entity or not employee or employee.organization_id != user.organization_id:
        raise HTTPException(404, "Comp-off request was not found")
    if entity.status != "pending" or status not in {"approved", "rejected"}:
        raise HTTPException(409, "Only pending comp-off can be approved or rejected")
    entity.status = status
    entity.approver_id = user.id
    if status == "approved":
        db.add(EmployeeAvailability(employee_id=employee.id, date=entity.requested_date, status="comp_off", reason="Approved comp-off", mandatory=True))
        db.flush()
        affected = _revalidate_affected_drafts(db, user.organization_id, employee.id, entity.requested_date, entity.requested_date, "An approved comp-off")
    else:
        affected = []
    _notification(db, user, f"comp_off.{status}", f"Comp-off {status}", f"Comp-off request for {employee.full_name} was {status}.")
    _audit(db, user, f"comp_off.{status}", "comp_off_request", entity.id)
    db.commit()
    return {**_dict(entity), "affected_roster_versions": affected}


@app.get("/api/holidays")
def list_holidays(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    return [_dict(x) for x in db.scalars(select(PublicHoliday).where(PublicHoliday.organization_id == user.organization_id).order_by(PublicHoliday.date))]


@app.post("/api/holidays")
def create_holiday(payload: HolidayInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = PublicHoliday(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.get("/api/rosters")
def list_rosters(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    rosters = list(db.scalars(select(Roster).where(Roster.organization_id == user.organization_id).order_by(Roster.created_at.desc())))
    return [{**_dict(r), "latest_version": _dict(db.scalar(select(RosterVersion).where(RosterVersion.roster_id == r.id).order_by(RosterVersion.version_number.desc()).limit(1))) if db.scalar(select(RosterVersion.id).where(RosterVersion.roster_id == r.id).limit(1)) else None} for r in rosters]


@app.post("/api/rosters/generate")
def roster_generate(payload: RosterGenerateInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    try:
        return generate_month(db, user.organization_id, payload, user.id)
    except Exception:
        db.rollback()
        raise


@app.get("/api/rosters/{roster_id}")
def roster_detail(roster_id: str, version_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.get(Roster, roster_id)
    if not roster or roster.organization_id != user.organization_id:
        raise HTTPException(404, "Roster was not found")
    version = db.get(RosterVersion, version_id) if version_id else db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    if not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    rows = []
    query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id).order_by(RosterAssignment.date)
    for assignment in db.scalars(query):
        link = db.get(BrandProcess, assignment.brand_process_id)
        employee = db.get(Employee, assignment.employee_id)
        pod = db.get(Pod, employee.pod_id) if employee and employee.pod_id else None
        rows.append({
            **_dict(assignment),
            "employee": _dict(employee),
            "pod": _dict(pod) if pod else None,
            "brand": _dict(db.get(Brand, link.brand_id)),
            "process": _dict(db.get(Process, link.process_id)),
            "shift": _dict(db.get(Shift, assignment.shift_id)),
        })
    return {**_dict(roster), "version": _dict(version), "assignments": rows}


@app.post("/api/rosters/{roster_id}/versions/{version_id}/validate")
def roster_validate(roster_id: str, version_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.get(Roster, roster_id)
    version = db.get(RosterVersion, version_id)
    if not roster or roster.organization_id != user.organization_id or not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    result = validate_version(db, version.id)
    version.validation = result
    db.commit()
    return result


@app.post("/api/rosters/{roster_id}/edit")
def edit_roster(roster_id: str, payload: RosterEditInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    roster = db.get(Roster, roster_id)
    if not roster or roster.organization_id != user.organization_id:
        raise HTTPException(404, "Roster was not found")
    if roster.status == "published":
        raise HTTPException(409, "Published rosters are immutable; create a new roster for changes")
    previous = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    if not previous:
        raise HTTPException(404, "Roster has no version to edit")
    relation = _scope_brand_process(db, user, payload.brand_process_id)
    employee = _scope_employee(db, user, payload.employee_id)
    shift = db.get(Shift, payload.shift_id)
    if not shift or shift.organization_id != user.organization_id:
        raise HTTPException(400, "Shift is not part of this organization")
    if not any(a.employee_id == employee.id and a.brand_process_id == relation.id and a.active for a in db.scalars(select(EmployeeAssignment))):
        raise HTTPException(422, "Employee is not assigned to the selected brand process")
    number = previous.version_number + 1
    version = RosterVersion(roster_id=roster.id, version_number=number, solver_status="MANUAL")
    db.add(version)
    db.flush()
    for old in db.scalars(select(RosterAssignment).where(RosterAssignment.roster_version_id == previous.id)):
        db.add(RosterAssignment(roster_version_id=version.id, employee_id=old.employee_id, brand_process_id=old.brand_process_id, date=old.date, shift_id=old.shift_id, source="copied"))
    db.flush()
    if payload.action == "remove":
        old = db.get(RosterAssignment, payload.assignment_id) if payload.assignment_id else None
        if not old or old.roster_version_id != version.id:
            # Select the matching assignment from the copied version for this employee/process/date.
            old = db.scalar(select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id, RosterAssignment.employee_id == employee.id, RosterAssignment.brand_process_id == relation.id, RosterAssignment.date == payload.date).limit(1))
        if old:
            db.delete(old)
    elif payload.action == "add":
        db.add(RosterAssignment(roster_version_id=version.id, employee_id=employee.id, brand_process_id=relation.id, date=payload.date, shift_id=shift.id, source="manual"))
    else:
        raise HTTPException(422, "Action must be add or remove")
    db.flush()
    version.validation = validate_version(db, version.id)
    _audit(db, user, "roster.version.edited", "roster_version", version.id, {"source_version": previous.id, "action": payload.action})
    db.commit()
    return {"version_id": version.id, "version_number": number, "validation": version.validation}


@app.post("/api/rosters/{roster_id}/submit")
def submit_roster(roster_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    roster = db.get(Roster, roster_id)
    if not roster or roster.organization_id != user.organization_id:
        raise HTTPException(404, "Roster was not found")
    version = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    result = validate_version(db, version.id)
    version.validation = result
    if not result["valid"]:
        db.commit()
        raise HTTPException(409, "Roster has unresolved mandatory violations and cannot be submitted")
    roster.status = "pending_approval"
    stage = "pod_lead"
    db.add(RosterApproval(roster_version_id=version.id, stage=stage, status="pending", requested_by=user.id))
    _audit(db, user, "roster.submitted", "roster", roster.id, {"version_id": version.id})
    db.commit()
    return {"status": roster.status, "version_id": version.id}


@app.post("/api/rosters/{roster_id}/approval")
def decide_roster(roster_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.get(Roster, roster_id)
    if not roster or roster.organization_id != user.organization_id:
        raise HTTPException(404, "Roster was not found")
    approval = db.scalar(select(RosterApproval).join(RosterVersion).where(RosterVersion.roster_id == roster.id, RosterApproval.status == "pending").order_by(RosterApproval.created_at.desc()).limit(1))
    decision = payload.values.get("status")
    if not approval or decision not in {"approved", "rejected"}:
        raise HTTPException(409, "There is no pending approval decision")
    if approval.stage == "pod_lead" and user.role not in {"pod_lead", *MANAGERS}:
        raise HTTPException(403, "A pod lead or operations manager must decide this stage")
    if approval.stage == "operations_manager" and user.role not in MANAGERS:
        raise HTTPException(403, "An operations manager must decide this stage")
    approval.status = decision
    approval.decided_by = user.id
    approval.comment = payload.values.get("comment", "")
    approval.decided_at = datetime.now(timezone.utc)
    if decision == "approved" and approval.stage == "pod_lead":
        db.add(RosterApproval(roster_version_id=approval.roster_version_id, stage="operations_manager", status="pending", requested_by=user.id))
    elif decision == "rejected":
        roster.status = "draft"
    elif approval.stage == "operations_manager":
        roster.status = "approved"
    db.commit()
    return {"status": roster.status, "decision": decision}


@app.post("/api/rosters/{roster_id}/publish")
def publish_roster(roster_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    roster = db.get(Roster, roster_id)
    if not roster or roster.organization_id != user.organization_id:
        raise HTTPException(404, "Roster was not found")
    version = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    result = validate_version(db, version.id)
    version.validation = result
    if not result["valid"]:
        db.commit()
        raise HTTPException(409, "Roster has unresolved mandatory violations and cannot be published")
    if roster.status != "approved":
        raise HTTPException(409, "Roster must pass pod lead and operations approval before publishing")
    roster.status = "published"
    _audit(db, user, "roster.published", "roster", roster.id, {"version_id": version.id})
    db.commit()
    return {"status": roster.status, "version_id": version.id}


@app.get("/api/notifications")
def list_notifications(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    return [_dict(n) for n in db.scalars(select(Notification).where(Notification.organization_id == user.organization_id).order_by(Notification.created_at.desc()).limit(100))]


@app.post("/api/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    notification = db.get(Notification, notification_id)
    if not notification or notification.organization_id != user.organization_id:
        raise HTTPException(404, "Notification was not found")
    notification.read_at = datetime.now(timezone.utc)
    db.commit()
    return {"id": notification.id, "read": True}


@app.get("/api/rosters/{roster_id}/versions/{version_id}/export.csv")
def export_roster(roster_id: str, version_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.get(Roster, roster_id)
    version = db.get(RosterVersion, version_id)
    if not roster or roster.organization_id != user.organization_id or not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Date", "Employee", "Employee ID", "Brand", "Process", "Shift", "Status"])
    query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id).order_by(RosterAssignment.date)
    for a in db.scalars(query):
        bp = db.get(BrandProcess, a.brand_process_id)
        writer.writerow([a.date.isoformat(), db.get(Employee, a.employee_id).full_name, db.get(Employee, a.employee_id).employee_code, db.get(Brand, bp.brand_id).name, db.get(Process, bp.process_id).name, db.get(Shift, a.shift_id).name, a.status])
    return StreamingResponse(iter([buffer.getvalue()]), media_type="text/csv", headers={"Content-Disposition": f"attachment; filename=roster-{roster.year}-{roster.month:02d}-v{version.version_number}.csv"})


def _roster_export_context(roster_id: str, version_id: str, db: Session, user: UserProfile):
    roster = db.get(Roster, roster_id)
    version = db.get(RosterVersion, version_id)
    if not roster or roster.organization_id != user.organization_id or not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    rows = [["Date", "Employee", "Employee ID", "Brand", "Process", "Shift", "Status"]]
    query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id).order_by(RosterAssignment.date)
    for item in db.scalars(query):
        employee = db.get(Employee, item.employee_id)
        relation = db.get(BrandProcess, item.brand_process_id)
        rows.append([item.date.isoformat(), employee.full_name, employee.employee_code, db.get(Brand, relation.brand_id).name, db.get(Process, relation.process_id).name, db.get(Shift, item.shift_id).name, item.status])
    return roster, version, rows


@app.get("/api/rosters/{roster_id}/versions/{version_id}/export.xlsx")
def export_roster_xlsx(roster_id: str, version_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill

    roster, version, rows = _roster_export_context(roster_id, version_id, db, user)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Roster"
    for row in rows:
        sheet.append(row)
    for cell in sheet[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="5F55C9")
        cell.alignment = Alignment(vertical="center")
    sheet.freeze_panes = "A2"
    sheet.auto_filter.ref = sheet.dimensions
    for column in sheet.columns:
        width = min(34, max(12, max(len(str(cell.value or "")) for cell in column) + 2))
        sheet.column_dimensions[column[0].column_letter].width = width
    output = io.BytesIO()
    workbook.save(output)
    output.seek(0)
    filename = f"roster-{roster.year}-{roster.month:02d}-v{version.version_number}.xlsx"
    return StreamingResponse(output, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.get("/api/rosters/{roster_id}/versions/{version_id}/export.pdf")
def export_roster_pdf(roster_id: str, version_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_CENTER
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    roster, version, rows = _roster_export_context(roster_id, version_id, db, user)
    output = io.BytesIO()
    document = SimpleDocTemplate(output, pagesize=landscape(A4), rightMargin=12 * mm, leftMargin=12 * mm, topMargin=14 * mm, bottomMargin=14 * mm)
    styles = getSampleStyleSheet()
    title = Paragraph(f"{roster.name} · Version {version.version_number}", styles["Title"])
    title.hAlign = TA_CENTER
    table = Table(rows, repeatRows=1, hAlign="LEFT")
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#5F55C9")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, -1), 7),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F6F6FB")]),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#E2E2EC")),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]))
    document.build([title, Spacer(1, 7 * mm), table])
    output.seek(0)
    filename = f"roster-{roster.year}-{roster.month:02d}-v{version.version_number}.pdf"
    return StreamingResponse(output, media_type="application/pdf", headers={"Content-Disposition": f"attachment; filename={filename}"})


@app.get("/api/reports/workload")
def workload_report(year: int, month: int, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.scalar(select(Roster).where(Roster.organization_id == user.organization_id, Roster.year == year, Roster.month == month).order_by(Roster.created_at.desc()).limit(1))
    if not roster:
        return []
    version = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    totals = {}
    for item in db.scalars(select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id)):
        employee = db.get(Employee, item.employee_id)
        shift = db.get(Shift, item.shift_id)
        row = totals.setdefault(employee.id, {"employee_id": employee.id, "employee": employee.full_name, "assignments": 0, "hours": 0})
        row["assignments"] += 1
        row["hours"] += shift.duration_hours
    return sorted(totals.values(), key=lambda r: r["hours"], reverse=True)


@app.exception_handler(IntegrityError)
async def integrity_error_handler(_, exc):
    return Response(content='{"detail":"The operation conflicts with existing data or a database constraint."}', status_code=409, media_type="application/json")

