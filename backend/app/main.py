import asyncio
import csv
import io
import logging
import os
import uuid
from calendar import monthrange
from contextlib import asynccontextmanager
from datetime import date, datetime, time, timedelta, timezone

import bcrypt
from fastapi import Depends, FastAPI, HTTPException, Query, Response
from fastapi.encoders import jsonable_encoder
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import SessionLocal, get_db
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
    SchedulingJob,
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
    RosterReoptimizeInput,
    ShiftInput,
    UserProfileInput,
)
from app.services.scheduler import generate_month
from app.services.calendars import (
    calendar_open,
    coverage_for_date,
    optional_coverage_applies,
    reduced_coverage_applies,
)
from app.services.validation import validate_version

logger = logging.getLogger(__name__)


def _session_factory():
    return getattr(app.state, "test_session_factory", SessionLocal)


def _mark_interrupted_jobs_failed():
    """Make work interrupted by an API restart visible instead of leaving it running forever."""
    with _session_factory()() as db:
        jobs = list(db.scalars(select(SchedulingJob).where(SchedulingJob.status == "running")))
        for job in jobs:
            job.status = "failed"
            job.stage = "failed"
            job.error = "The scheduling worker restarted while this solve was running. Review roster versions before starting another solve."
            job.finished_at = datetime.now(timezone.utc)
        if jobs:
            db.commit()


def _claim_scheduling_job() -> str | None:
    with _session_factory()() as db:
        job = db.scalar(
            select(SchedulingJob)
            .where(SchedulingJob.status == "queued")
            .order_by(SchedulingJob.created_at, SchedulingJob.id)
            .with_for_update(skip_locked=True)
            .limit(1)
        )
        if not job:
            return None
        job.status = "running"
        job.stage = "preparing"
        job.started_at = datetime.now(timezone.utc)
        db.commit()
        return job.id


def _set_scheduling_job_stage(job_id: str, stage: str):
    with _session_factory()() as db:
        job = db.get(SchedulingJob, job_id)
        if job and job.status == "running":
            job.stage = stage
            db.commit()


def _finish_scheduling_job(job_id: str, *, result: dict | None = None, error: str | None = None):
    with _session_factory()() as db:
        job = db.get(SchedulingJob, job_id)
        if not job:
            return
        job.status = "failed" if error else "succeeded"
        job.stage = "failed" if error else "complete"
        job.result = jsonable_encoder(result) if result is not None else None
        job.error = error
        job.finished_at = datetime.now(timezone.utc)
        db.commit()


def _execute_scheduling_job(job_id: str):
    with _session_factory()() as lookup:
        job = lookup.get(SchedulingJob, job_id)
        if not job or job.status != "running":
            return
        kind = job.kind
        organization_id = job.organization_id
        actor_id = job.requested_by
        payload = dict(job.payload or {})

    try:
        request = RosterGenerateInput.model_validate(payload["request"])
        with _session_factory()() as db:
            def update_stage(stage: str):
                if db.get_bind().dialect.name == "sqlite":
                    tracked = db.get(SchedulingJob, job_id)
                    if tracked and tracked.status == "running":
                        tracked.stage = stage
                else:
                    _set_scheduling_job_stage(job_id, stage)

            result = generate_month(
                db,
                organization_id,
                request,
                actor_id,
                baseline_version_id=payload.get("baseline_version_id"),
                affected_start=date.fromisoformat(payload["affected_start"]) if payload.get("affected_start") else None,
                affected_end=date.fromisoformat(payload["affected_end"]) if payload.get("affected_end") else None,
                progress_callback=update_stage,
            )
            if kind == "reoptimize":
                result["reoptimization"] = {
                    "base_version_id": payload["baseline_version_id"],
                    "affected_start": payload["affected_start"],
                    "affected_end": payload["affected_end"],
                    "preserved_assignment_count": result.get("preserved_assignment_count", 0),
                }
                result["full_month_fallback_available"] = (
                    result["solver_status"] not in {"OPTIMAL", "FEASIBLE"}
                    or not result.get("validation", {}).get("valid", False)
                )
        _finish_scheduling_job(job_id, result=result)
    except ValueError as exc:
        _finish_scheduling_job(job_id, error=str(exc))
    except Exception:
        logger.exception("Scheduling job %s failed", job_id)
        _finish_scheduling_job(job_id, error="Scheduling failed because of an internal error. Check the API logs before retrying.")


async def _scheduling_worker():
    recovered = False
    while True:
        try:
            if not recovered:
                await asyncio.to_thread(_mark_interrupted_jobs_failed)
                recovered = True
            job_id = await asyncio.to_thread(_claim_scheduling_job)
            if job_id:
                await asyncio.to_thread(_execute_scheduling_job, job_id)
                continue
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("Scheduling queue worker could not process the queue")
        await asyncio.sleep(1)


@asynccontextmanager
async def lifespan(_app):
    if getattr(_app.state, "disable_scheduling_worker", False):
        yield
        return
    worker = asyncio.create_task(_scheduling_worker())
    try:
        yield
    finally:
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


app = FastAPI(title=settings.app_name, version="1.0.0", description="Constraint-optimized workforce scheduling API", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

MANAGERS = ("super_admin", "operations_manager")
READ_ALL_ROLES = {*MANAGERS, "read_only_viewer"}


def _dict(obj):
    return {k: v for k, v in vars(obj).items() if not k.startswith("_")}


def _audit(db: Session, user: UserProfile, action: str, entity_type: str, entity_id: str, details=None):
    db.add(AuditLog(organization_id=user.organization_id, actor_id=user.id, action=action, entity_type=entity_type, entity_id=entity_id, details=details or {}))


def _scope_employee(db: Session, user: UserProfile, employee_id: str) -> Employee:
    if user.role == "read_only_viewer":
        raise HTTPException(404, "Employee was not found")
    entity = db.get(Employee, employee_id)
    if not entity or entity.organization_id != user.organization_id:
        raise HTTPException(404, "Employee was not found")
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None and entity.id not in visible_ids:
        raise HTTPException(404, "Employee was not found")
    return entity


def _visible_employee_ids(db: Session, user: UserProfile) -> list[str] | None:
    """Return employee scope for non-manager roles; None means organization-wide access."""
    if user.role in READ_ALL_ROLES:
        return None
    if user.role == "employee":
        if not user.employee_id:
            return []
        employee = db.get(Employee, user.employee_id)
        return [employee.id] if employee and employee.organization_id == user.organization_id else []
    if user.role == "pod_lead":
        if not user.employee_id:
            return []
        return list(db.scalars(
            select(Employee.id)
            .join(Pod, Pod.id == Employee.pod_id)
            .where(Pod.organization_id == user.organization_id, Pod.lead_employee_id == user.employee_id)
        ))
    return []


def _roster_accessible(db: Session, user: UserProfile, roster: Roster, version_id: str | None = None) -> bool:
    if roster.organization_id != user.organization_id:
        return False
    if user.role in MANAGERS:
        return True
    if user.role == "read_only_viewer":
        return roster.status == "published"
    if user.role == "employee" and roster.status != "published":
        return False
    if user.role == "pod_lead" and roster.status not in {"pending_approval", "approved", "published"}:
        return False
    employee_ids = _visible_employee_ids(db, user) or []
    if not employee_ids:
        return False
    query = select(RosterAssignment.id).join(RosterVersion, RosterVersion.id == RosterAssignment.roster_version_id).where(
        RosterVersion.roster_id == roster.id,
        RosterAssignment.employee_id.in_(employee_ids),
    )
    if version_id:
        query = query.where(RosterVersion.id == version_id)
    return db.scalar(query.limit(1)) is not None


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


def _apply_updates(entity, values: dict, allowed: set[str]):
    rejected = set(values) - allowed
    if rejected:
        raise HTTPException(422, f"Fields cannot be updated: {', '.join(sorted(rejected))}")
    if not values:
        raise HTTPException(422, "Provide at least one field to update")
    for key, value in values.items():
        setattr(entity, key, value)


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
        version.set_validation(validate_version(db, version.id))
        affected.append(version.id)
    if affected:
        db.add(Notification(organization_id=organization_id, kind="roster.revalidation", title="Roster validation refreshed", message=f"{reason} changed validation for {len(affected)} saved draft version(s)."))
    return affected


@app.get("/health")
def health(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    revision = os.getenv("RENDER_GIT_COMMIT")
    return {
        "status": "ok",
        "database": "connected",
        "environment": settings.app_env,
        "revision": revision[:12] if revision else None,
    }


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


def _safe_profile_dict(profile: UserProfile) -> dict:
    return {key: value for key, value in _dict(profile).items() if key != "password_hash"}


@app.get("/api/users")
def list_users(db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    profiles = db.scalars(select(UserProfile).where(UserProfile.organization_id == user.organization_id).order_by(UserProfile.full_name))
    return [_safe_profile_dict(profile) for profile in profiles]


@app.post("/api/users")
def create_user_profile(payload: UserProfileInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    try:
        import uuid
        auth_user_id = str(uuid.UUID(payload.auth_user_id))
    except ValueError as exc:
        raise HTTPException(422, "Auth user ID must be a UUID") from exc
    if payload.role == "super_admin" and user.role != "super_admin":
        raise HTTPException(403, "Only a super admin can grant the super admin role")
    identity = db.execute(text("SELECT id FROM auth.users WHERE id = :user_id AND lower(email) = lower(:email) AND deleted_at IS NULL"), {"user_id": auth_user_id, "email": payload.email.strip()}).scalar_one_or_none()
    if not identity:
        raise HTTPException(404, "Create and confirm this account in Supabase Auth before linking its profile")
    if db.get(UserProfile, auth_user_id):
        raise HTTPException(409, "This Auth account already has a profile")
    if payload.employee_id:
        _scope_employee(db, user, payload.employee_id)
        if db.scalar(select(UserProfile.id).where(UserProfile.employee_id == payload.employee_id, UserProfile.active.is_(True)).limit(1)):
            raise HTTPException(409, "This employee already has an active user profile")
    profile = UserProfile(id=auth_user_id, organization_id=user.organization_id, email=payload.email.strip().lower(), full_name=payload.full_name.strip(), role=payload.role, employee_id=payload.employee_id, active=True)
    db.add(profile)
    db.flush()
    _audit(db, user, "user_profile.created", "user_profile", profile.id, {"email": profile.email, "role": profile.role})
    db.commit()
    db.refresh(profile)
    return _safe_profile_dict(profile)


@app.patch("/api/users/{profile_id}")
def update_user_profile(profile_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    profile = db.get(UserProfile, profile_id)
    if not profile or profile.organization_id != user.organization_id:
        raise HTTPException(404, "User profile was not found")
    values = dict(payload.values)
    if values.get("role") not in {None, "super_admin", "operations_manager", "pod_lead", "employee", "read_only_viewer"}:
        raise HTTPException(422, "Role is not supported")
    if values.get("role") == "super_admin" and user.role != "super_admin":
        raise HTTPException(403, "Only a super admin can grant the super admin role")
    if profile.role == "super_admin" and user.role != "super_admin":
        raise HTTPException(403, "Only a super admin can edit a super admin profile")
    if profile.id == user.id and (values.get("active") is False or values.get("role") not in {None, user.role}):
        raise HTTPException(409, "You cannot deactivate or change your own role")
    if values.get("employee_id"):
        _scope_employee(db, user, values["employee_id"])
        duplicate = db.scalar(select(UserProfile.id).where(UserProfile.employee_id == values["employee_id"], UserProfile.active.is_(True), UserProfile.id != profile.id).limit(1))
        if duplicate:
            raise HTTPException(409, "This employee already has an active user profile")
    _apply_updates(profile, values, {"full_name", "role", "employee_id", "active"})
    _audit(db, user, "user_profile.updated", "user_profile", profile.id, {key: value for key, value in values.items() if key != "password_hash"})
    db.commit()
    db.refresh(profile)
    return _safe_profile_dict(profile)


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
    if user.role == "read_only_viewer":
        query = query.where(False)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.where(Employee.id.in_(visible_ids)) if visible_ids else query.where(False)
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
    values = {key: value for key, value in payload.values.items() if key != "employee_code"}
    if values.get("pod_id"):
        pod = db.get(Pod, values["pod_id"])
        if not pod or pod.organization_id != user.organization_id or not pod.active:
            raise HTTPException(400, "Pod must be active and belong to this organization")
    if "status" in values and values["status"] not in {"active", "inactive"}:
        raise HTTPException(422, "Employee status must be active or inactive")
    for field in ("weekly_off_days", "preferred_off_days"):
        if field in values and any(day not in range(7) for day in values[field]):
            raise HTTPException(422, "Weekday values must use values 0 through 6")
    _apply_updates(employee, values, allowed - {"employee_code"})
    if "status" in values:
        employee.active = values["status"] == "active"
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
    query = select(Pod).where(Pod.organization_id == user.organization_id)
    if user.role == "pod_lead":
        query = query.where(Pod.lead_employee_id == user.employee_id)
    elif user.role == "employee":
        query = query.where(Pod.id == select(Employee.pod_id).where(Employee.id == user.employee_id, Employee.organization_id == user.organization_id).scalar_subquery())
    pods = list(db.scalars(query.order_by(Pod.name)))
    return [{**_dict(p), "employee_count": db.scalar(select(func.count()).select_from(Employee).where(Employee.pod_id == p.id, Employee.active.is_(True))) or 0} for p in pods]


@app.post("/api/pods")
def create_pod(payload: PodInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    code = payload.code.strip()
    name = payload.name.strip()
    if not code or not name:
        raise HTTPException(422, "Pod code and name are required")
    duplicate = db.scalar(select(Pod.id).where(Pod.organization_id == user.organization_id, func.lower(Pod.code) == code.lower()).limit(1))
    if duplicate:
        raise HTTPException(409, "A pod with this code already exists in your organization")
    lead_employee_id = payload.lead_employee_id
    if payload.lead_employee_id:
        try:
            lead_employee_id = str(uuid.UUID(payload.lead_employee_id))
        except (ValueError, TypeError, AttributeError) as exc:
            raise HTTPException(422, "Choose the pod lead from the employee list") from exc
        lead = _scope_employee(db, user, lead_employee_id)
        if not lead.active or lead.status != "active":
            raise HTTPException(422, "The pod lead must be an active employee")
    entity = Pod(organization_id=user.organization_id, code=code, name=name, lead_employee_id=lead_employee_id, active=payload.active)
    db.add(entity)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "A pod with this code already exists in your organization") from exc
    _audit(db, user, "pod.created", "pod", entity.id)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/pods/{pod_id}")
def update_pod(pod_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    pod = db.get(Pod, pod_id)
    if not pod or pod.organization_id != user.organization_id:
        raise HTTPException(404, "Pod was not found")
    updates = dict(payload.values)
    if "lead_employee_id" in updates:
        raw_lead_id = updates["lead_employee_id"]
        if raw_lead_id in (None, ""):
            updates["lead_employee_id"] = None
        else:
            try:
                lead_employee_id = str(uuid.UUID(str(raw_lead_id)))
            except (ValueError, TypeError, AttributeError) as exc:
                raise HTTPException(422, "Choose the pod lead from the employee list") from exc
            lead = _scope_employee(db, user, lead_employee_id)
            if not lead.active or lead.status != "active":
                raise HTTPException(422, "The pod lead must be an active employee")
            updates["lead_employee_id"] = lead_employee_id
    _apply_updates(pod, updates, {"name", "lead_employee_id", "active"})
    _audit(db, user, "pod.updated", "pod", pod.id, updates)
    db.commit()
    db.refresh(pod)
    return _dict(pod)


@app.post("/api/pods/{pod_id}/deactivate")
def deactivate_pod(pod_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    pod = db.get(Pod, pod_id)
    if not pod or pod.organization_id != user.organization_id:
        raise HTTPException(404, "Pod was not found")
    active_members = db.scalar(select(func.count()).select_from(Employee).where(Employee.pod_id == pod.id, Employee.active.is_(True))) or 0
    if active_members:
        raise HTTPException(409, "Move or deactivate the pod's active employees before deactivating it")
    pod.active = False
    _audit(db, user, "pod.deactivated", "pod", pod.id)
    db.commit()
    return {"id": pod.id, "active": False}


@app.get("/api/brands")
def list_brands(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(Brand).where(Brand.organization_id == user.organization_id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.join(BrandProcess, BrandProcess.brand_id == Brand.id).join(EmployeeAssignment, EmployeeAssignment.brand_process_id == BrandProcess.id).where(EmployeeAssignment.employee_id.in_(visible_ids)).distinct() if visible_ids else query.where(False)
    return [_dict(x) for x in db.scalars(query.order_by(Brand.name))]


@app.post("/api/brands")
def create_brand(payload: BrandInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    if any(day not in range(7) for day in payload.calendar_days):
        raise HTTPException(422, "Calendar weekdays must use values 0 through 6")
    entity = Brand(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/brands/{brand_id}")
def update_brand(brand_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    brand = db.get(Brand, brand_id)
    if not brand or brand.organization_id != user.organization_id:
        raise HTTPException(404, "Brand was not found")
    days = payload.values.get("calendar_days")
    if days is not None and any(day not in range(7) for day in days):
        raise HTTPException(422, "Calendar weekdays must use values 0 through 6")
    _apply_updates(brand, payload.values, {"name", "description", "timezone", "calendar_days", "holiday_policy", "active"})
    _audit(db, user, "brand.updated", "brand", brand.id, payload.values)
    db.commit()
    db.refresh(brand)
    return _dict(brand)


@app.post("/api/brands/{brand_id}/deactivate")
def deactivate_brand(brand_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    brand = db.get(Brand, brand_id)
    if not brand or brand.organization_id != user.organization_id:
        raise HTTPException(404, "Brand was not found")
    brand.active = False
    _audit(db, user, "brand.deactivated", "brand", brand.id)
    db.commit()
    return {"id": brand.id, "active": False}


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
    query = select(Process).where(Process.organization_id == user.organization_id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.join(BrandProcess, BrandProcess.process_id == Process.id).join(EmployeeAssignment, EmployeeAssignment.brand_process_id == BrandProcess.id).where(EmployeeAssignment.employee_id.in_(visible_ids)).distinct() if visible_ids else query.where(False)
    return [_dict(x) for x in db.scalars(query.order_by(Process.name))]


@app.post("/api/processes")
def create_process(payload: ProcessInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = Process(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/processes/{process_id}")
def update_process(process_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    process = db.get(Process, process_id)
    if not process or process.organization_id != user.organization_id:
        raise HTTPException(404, "Process was not found")
    _apply_updates(process, payload.values, {"name", "description", "required_skills", "active"})
    _audit(db, user, "process.updated", "process", process.id, payload.values)
    db.commit()
    db.refresh(process)
    return _dict(process)


@app.post("/api/processes/{process_id}/deactivate")
def deactivate_process(process_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    process = db.get(Process, process_id)
    if not process or process.organization_id != user.organization_id:
        raise HTTPException(404, "Process was not found")
    process.active = False
    _audit(db, user, "process.deactivated", "process", process.id)
    db.commit()
    return {"id": process.id, "active": False}


@app.get("/api/brand-processes")
def list_brand_processes(brand_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(BrandProcess).join(Brand).where(Brand.organization_id == user.organization_id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.join(EmployeeAssignment, EmployeeAssignment.brand_process_id == BrandProcess.id).where(EmployeeAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
    if brand_id:
        query = query.where(BrandProcess.brand_id == brand_id)
    query = query.distinct()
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
    if payload.calendar_days is not None and any(day not in range(7) for day in payload.calendar_days):
        raise HTTPException(422, "Calendar weekdays must use values 0 through 6")
    if payload.default_shift_id:
        shift = db.get(Shift, payload.default_shift_id)
        if not shift or shift.organization_id != user.organization_id or not shift.active:
            raise HTTPException(400, "Default shift must be active and belong to this organization")
    entity = BrandProcess(**payload.model_dump())
    db.add(entity)
    db.flush()
    _audit(db, user, "brand_process.created", "brand_process", entity.id)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/brand-processes/{relation_id}")
def update_brand_process(relation_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    relation = _scope_brand_process(db, user, relation_id)
    days = payload.values.get("calendar_days")
    if days is not None and any(day not in range(7) for day in days):
        raise HTTPException(422, "Calendar weekdays must use values 0 through 6")
    shift_id = payload.values.get("default_shift_id")
    if shift_id:
        shift = db.get(Shift, shift_id)
        if not shift or shift.organization_id != user.organization_id or not shift.active:
            raise HTTPException(400, "Default shift must be active and belong to this organization")
    _apply_updates(relation, payload.values, {"calendar_days", "holiday_policy", "default_shift_id", "active"})
    _audit(db, user, "brand_process.updated", "brand_process", relation.id, payload.values)
    db.commit()
    db.refresh(relation)
    return _dict(relation)


@app.post("/api/brand-processes/{relation_id}/deactivate")
def deactivate_brand_process(relation_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    relation = _scope_brand_process(db, user, relation_id)
    relation.active = False
    _audit(db, user, "brand_process.deactivated", "brand_process", relation.id)
    db.commit()
    return {"id": relation.id, "active": False}


@app.get("/api/shifts")
def list_shifts(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    return [{**_dict(s), "duration_hours": s.duration_hours} for s in db.scalars(select(Shift).where(Shift.organization_id == user.organization_id).order_by(Shift.start_time))]


@app.post("/api/shifts")
def create_shift(payload: ShiftInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    start = payload.start_time.hour * 60 + payload.start_time.minute
    end = payload.end_time.hour * 60 + payload.end_time.minute
    if end <= start:
        end += 24 * 60
    if end - start <= payload.break_minutes:
        raise HTTPException(422, "Shift length must be longer than its break")
    entity = Shift(organization_id=user.organization_id, **payload.model_dump())
    db.add(entity)
    db.flush()
    _audit(db, user, "shift.created", "shift", entity.id)
    db.commit()
    db.refresh(entity)
    return {**_dict(entity), "duration_hours": entity.duration_hours}


@app.patch("/api/shifts/{shift_id}")
def update_shift(shift_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    shift = db.get(Shift, shift_id)
    if not shift or shift.organization_id != user.organization_id:
        raise HTTPException(404, "Shift was not found")
    values = dict(payload.values)
    for key in ("start_time", "end_time"):
        if key in values and isinstance(values[key], str):
            values[key] = time.fromisoformat(values[key])
    start = values.get("start_time", shift.start_time)
    end = values.get("end_time", shift.end_time)
    pause = values.get("break_minutes", shift.break_minutes)
    start_minutes = start.hour * 60 + start.minute
    end_minutes = end.hour * 60 + end.minute
    if end_minutes <= start_minutes:
        end_minutes += 24 * 60
    if end_minutes - start_minutes <= pause:
        raise HTTPException(422, "Shift length must be longer than its break")
    _apply_updates(shift, values, {"name", "start_time", "end_time", "break_minutes", "active"})
    _audit(db, user, "shift.updated", "shift", shift.id, payload.values)
    db.commit()
    db.refresh(shift)
    return {**_dict(shift), "duration_hours": shift.duration_hours}


@app.post("/api/shifts/{shift_id}/deactivate")
def deactivate_shift(shift_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    shift = db.get(Shift, shift_id)
    if not shift or shift.organization_id != user.organization_id:
        raise HTTPException(404, "Shift was not found")
    shift.active = False
    _audit(db, user, "shift.deactivated", "shift", shift.id)
    db.commit()
    return {"id": shift.id, "active": False}


@app.get("/api/assignments")
def list_assignments(employee_id: str | None = None, brand_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(EmployeeAssignment).join(Employee, Employee.id == EmployeeAssignment.employee_id).join(BrandProcess, BrandProcess.id == EmployeeAssignment.brand_process_id).join(Brand, Brand.id == BrandProcess.brand_id).where(Employee.organization_id == user.organization_id)
    if employee_id:
        query = query.where(EmployeeAssignment.employee_id == employee_id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.where(EmployeeAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
    if brand_id:
        query = query.where(BrandProcess.brand_id == brand_id)
    rows = []
    for a in db.scalars(query):
        relation = db.get(BrandProcess, a.brand_process_id)
        rows.append({**_dict(a), "employee": _dict(db.get(Employee, a.employee_id)), "brand": _dict(db.get(Brand, relation.brand_id)), "process": _dict(db.get(Process, relation.process_id))})
    return rows


@app.post("/api/assignments")
def create_assignment(payload: AssignmentInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    if payload.effective_end and payload.effective_end < payload.effective_start:
        raise HTTPException(422, "Assignment end date must be on or after its start date")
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


@app.patch("/api/assignments/{assignment_id}")
def update_assignment(assignment_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    assignment = db.get(EmployeeAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404, "Assignment was not found")
    employee = _scope_employee(db, user, assignment.employee_id)
    _scope_brand_process(db, user, assignment.brand_process_id)
    values = dict(payload.values)
    if set(values) - {"role", "allocation_percent", "max_weekly_hours", "effective_start", "effective_end", "active"}:
        raise HTTPException(422, "Employee and brand-process links cannot be changed; deactivate and create a replacement")
    for field in ("effective_start", "effective_end"):
        if field in values and isinstance(values[field], str):
            values[field] = date.fromisoformat(values[field]) if values[field] else None
    start = values.get("effective_start", assignment.effective_start)
    end = values.get("effective_end", assignment.effective_end)
    if end and end < start:
        raise HTTPException(422, "Assignment end date must be on or after its start date")
    allocation = values.get("allocation_percent", assignment.allocation_percent)
    if not 1 <= allocation <= 100:
        raise HTTPException(422, "Allocation percent must be between 1 and 100")
    if values.get("active", assignment.active):
        existing = list(db.scalars(select(EmployeeAssignment).where(EmployeeAssignment.employee_id == employee.id, EmployeeAssignment.active.is_(True), EmployeeAssignment.id != assignment.id)))
        overlap = sum(a.allocation_percent for a in existing if not (end and a.effective_start > end) and not (a.effective_end and a.effective_end < start))
        if overlap + allocation > 100:
            raise HTTPException(409, f"This assignment would allocate {overlap + allocation}% of {employee.full_name}'s capacity")
    _apply_updates(assignment, values, {"role", "allocation_percent", "max_weekly_hours", "effective_start", "effective_end", "active"})
    _audit(db, user, "assignment.updated", "employee_assignment", assignment.id, payload.values)
    db.commit()
    db.refresh(assignment)
    return _dict(assignment)


@app.post("/api/assignments/{assignment_id}/deactivate")
def deactivate_assignment(assignment_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    assignment = db.get(EmployeeAssignment, assignment_id)
    if not assignment:
        raise HTTPException(404, "Assignment was not found")
    _scope_employee(db, user, assignment.employee_id)
    _scope_brand_process(db, user, assignment.brand_process_id)
    assignment.active = False
    _audit(db, user, "assignment.deactivated", "employee_assignment", assignment.id)
    db.commit()
    return {"id": assignment.id, "active": False}


@app.get("/api/coverage-requirements")
def list_coverage(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(CoverageRequirement).join(BrandProcess).join(Brand).where(Brand.organization_id == user.organization_id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.join(EmployeeAssignment, EmployeeAssignment.brand_process_id == BrandProcess.id).where(EmployeeAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
    return [_dict(x) for x in db.scalars(query.distinct())]


@app.post("/api/coverage-requirements")
def create_coverage(payload: CoverageInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    _scope_brand_process(db, user, payload.brand_process_id)
    if payload.max_staff is not None and payload.max_staff < payload.min_staff:
        raise HTTPException(422, "Maximum staffing cannot be below minimum staffing")
    if payload.shift_id:
        shift = db.get(Shift, payload.shift_id)
        if not shift or shift.organization_id != user.organization_id or not shift.active:
            raise HTTPException(400, "Shift must be active and belong to this organization")
    entity = CoverageRequirement(**payload.model_dump())
    db.add(entity)
    db.flush()
    _audit(db, user, "coverage.created", "coverage_requirement", entity.id)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/coverage-requirements/{requirement_id}")
def update_coverage(requirement_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    requirement = db.get(CoverageRequirement, requirement_id)
    if not requirement:
        raise HTTPException(404, "Coverage requirement was not found")
    _scope_brand_process(db, user, requirement.brand_process_id)
    values = dict(payload.values)
    if "date" in values and isinstance(values["date"], str):
        values["date"] = date.fromisoformat(values["date"]) if values["date"] else None
    minimum = values.get("min_staff", requirement.min_staff)
    maximum = values.get("max_staff", requirement.max_staff)
    if maximum is not None and maximum < minimum:
        raise HTTPException(422, "Maximum staffing cannot be below minimum staffing")
    if values.get("shift_id"):
        shift = db.get(Shift, values["shift_id"])
        if not shift or shift.organization_id != user.organization_id or not shift.active:
            raise HTTPException(400, "Shift must be active and belong to this organization")
    _apply_updates(requirement, values, {"weekday", "date", "min_staff", "max_staff", "shift_id"})
    _audit(db, user, "coverage.updated", "coverage_requirement", requirement.id, payload.values)
    db.commit()
    db.refresh(requirement)
    return _dict(requirement)


@app.delete("/api/coverage-requirements/{requirement_id}")
def delete_coverage(requirement_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    requirement = db.get(CoverageRequirement, requirement_id)
    if not requirement:
        raise HTTPException(404, "Coverage requirement was not found")
    _scope_brand_process(db, user, requirement.brand_process_id)
    _audit(db, user, "coverage.deleted", "coverage_requirement", requirement.id)
    db.delete(requirement)
    db.commit()
    return {"id": requirement_id, "deleted": True}


@app.get("/api/calendar-exceptions")
def list_calendar_exceptions(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(CalendarException).join(BrandProcess).join(Brand).where(Brand.organization_id == user.organization_id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.join(EmployeeAssignment, EmployeeAssignment.brand_process_id == BrandProcess.id).where(EmployeeAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
    return [_dict(row) for row in db.scalars(query.distinct().order_by(CalendarException.date))]


@app.post("/api/calendar-exceptions")
def create_calendar_exception(payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    values = dict(payload.values)
    relation_id = values.get("brand_process_id")
    if not relation_id:
        raise HTTPException(422, "A brand-process is required")
    _scope_brand_process(db, user, relation_id)
    try:
        day = date.fromisoformat(values.get("date", "")) if isinstance(values.get("date"), str) else values.get("date")
    except ValueError as exc:
        raise HTTPException(422, "Calendar exception date is invalid") from exc
    if day is None:
        raise HTTPException(422, "A calendar exception date is required")
    shift_id = values.get("shift_id")
    if shift_id:
        shift = db.get(Shift, shift_id)
        if not shift or shift.organization_id != user.organization_id or not shift.active:
            raise HTTPException(400, "Shift must be active and belong to this organization")
    entity = CalendarException(
        brand_process_id=relation_id,
        date=day,
        is_open=bool(values.get("is_open", True)),
        min_staff=int(values.get("min_staff", 1)),
        shift_id=shift_id,
        approved=bool(values.get("approved", True)),
    )
    if entity.min_staff < 0:
        raise HTTPException(422, "Minimum staffing cannot be negative")
    db.add(entity)
    db.flush()
    _audit(db, user, "calendar_exception.created", "calendar_exception", entity.id, values)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/calendar-exceptions/{exception_id}")
def update_calendar_exception(exception_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = db.get(CalendarException, exception_id)
    if not entity:
        raise HTTPException(404, "Calendar exception was not found")
    _scope_brand_process(db, user, entity.brand_process_id)
    values = dict(payload.values)
    if "date" in values and isinstance(values["date"], str):
        values["date"] = date.fromisoformat(values["date"])
    if "min_staff" in values and values["min_staff"] < 0:
        raise HTTPException(422, "Minimum staffing cannot be negative")
    if values.get("shift_id"):
        shift = db.get(Shift, values["shift_id"])
        if not shift or shift.organization_id != user.organization_id or not shift.active:
            raise HTTPException(400, "Shift must be active and belong to this organization")
    _apply_updates(entity, values, {"date", "is_open", "min_staff", "shift_id", "approved"})
    _audit(db, user, "calendar_exception.updated", "calendar_exception", entity.id, payload.values)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.delete("/api/calendar-exceptions/{exception_id}")
def delete_calendar_exception(exception_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    entity = db.get(CalendarException, exception_id)
    if not entity:
        raise HTTPException(404, "Calendar exception was not found")
    _scope_brand_process(db, user, entity.brand_process_id)
    _audit(db, user, "calendar_exception.deleted", "calendar_exception", entity.id)
    db.delete(entity)
    db.commit()
    return {"id": exception_id, "deleted": True}


@app.get("/api/availability")
def list_availability(employee_id: str | None = None, start: date | None = None, end: date | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    query = select(EmployeeAvailability).join(Employee).where(Employee.organization_id == user.organization_id)
    if user.role == "read_only_viewer":
        query = query.where(False)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.where(EmployeeAvailability.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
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
    if user.role == "read_only_viewer":
        query = query.where(False)
    if status:
        query = query.where(LeaveRequest.status == status)
    if employee_id:
        query = query.where(LeaveRequest.employee_id == employee_id)
    if user.role == "employee":
        query = query.where(LeaveRequest.employee_id == user.employee_id)
    elif user.role == "pod_lead":
        visible_ids = _visible_employee_ids(db, user) or []
        query = query.where(LeaveRequest.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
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
    if user.role == "read_only_viewer":
        query = query.where(False)
    if user.role == "employee":
        query = query.where(CompOffRequest.employee_id == user.employee_id)
    elif user.role == "pod_lead":
        visible_ids = _visible_employee_ids(db, user) or []
        query = query.where(CompOffRequest.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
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
    db.flush()
    _audit(db, user, "holiday.created", "public_holiday", entity.id)
    db.commit()
    db.refresh(entity)
    return _dict(entity)


@app.patch("/api/holidays/{holiday_id}")
def update_holiday(holiday_id: str, payload: GenericUpdate, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    holiday = db.get(PublicHoliday, holiday_id)
    if not holiday or holiday.organization_id != user.organization_id:
        raise HTTPException(404, "Public holiday was not found")
    values = dict(payload.values)
    if "date" in values and isinstance(values["date"], str):
        values["date"] = date.fromisoformat(values["date"])
    _apply_updates(holiday, values, {"name", "date", "region", "applies_to", "active"})
    _audit(db, user, "holiday.updated", "public_holiday", holiday.id, payload.values)
    db.commit()
    db.refresh(holiday)
    return _dict(holiday)


@app.post("/api/holidays/{holiday_id}/deactivate")
def deactivate_holiday(holiday_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    holiday = db.get(PublicHoliday, holiday_id)
    if not holiday or holiday.organization_id != user.organization_id:
        raise HTTPException(404, "Public holiday was not found")
    holiday.active = False
    _audit(db, user, "holiday.deactivated", "public_holiday", holiday.id)
    db.commit()
    return {"id": holiday.id, "active": False}


@app.get("/api/rosters")
def list_rosters(db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    rosters = list(db.scalars(select(Roster).where(Roster.organization_id == user.organization_id).order_by(Roster.created_at.desc())))
    visible = []
    for roster in rosters:
        version = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
        if _roster_accessible(db, user, roster, version.id if version else None):
            visible.append({**_dict(roster), "latest_version": _dict(version) if version else None})
    return visible


@app.post("/api/rosters/generate", status_code=202)
def roster_generate(payload: RosterGenerateInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    return _queue_scheduling_job(
        db,
        user,
        "generate",
        {"request": payload.model_dump(mode="json")},
    )


def _scheduling_job_dict(job: SchedulingJob):
    return {
        "job_id": job.id,
        "kind": job.kind,
        "status": job.status,
        "stage": job.stage,
        "result": job.result,
        "error": job.error,
        "created_at": job.created_at,
        "started_at": job.started_at,
        "finished_at": job.finished_at,
    }


def _queue_scheduling_job(db: Session, user: UserProfile, kind: str, payload: dict):
    job = SchedulingJob(
        organization_id=user.organization_id,
        requested_by=user.id,
        kind=kind,
        status="queued",
        stage="queued",
        payload=payload,
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return _scheduling_job_dict(job)


@app.get("/api/scheduling-jobs")
def list_scheduling_jobs(limit: int = Query(default=10, ge=1, le=50), db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    jobs = db.scalars(
        select(SchedulingJob)
        .where(SchedulingJob.organization_id == user.organization_id, SchedulingJob.requested_by == user.id)
        .order_by(SchedulingJob.created_at.desc())
        .limit(limit)
    )
    return [_scheduling_job_dict(job) for job in jobs]


@app.get("/api/scheduling-jobs/{job_id}")
def get_scheduling_job(job_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    job = db.get(SchedulingJob, job_id)
    if not job or job.organization_id != user.organization_id or job.requested_by != user.id:
        raise HTTPException(404, "Scheduling job was not found")
    return _scheduling_job_dict(job)


@app.post("/api/rosters/{roster_id}/reoptimize", status_code=202)
def roster_reoptimize(roster_id: str, payload: RosterReoptimizeInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    roster = db.get(Roster, roster_id)
    base_version = db.get(RosterVersion, payload.base_version_id)
    if not roster or roster.organization_id != user.organization_id or not base_version or base_version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    first = date(roster.year, roster.month, 1)
    next_month = date(roster.year + (roster.month == 12), roster.month % 12 + 1, 1)
    last = date.fromordinal(next_month.toordinal() - 1)
    if payload.start_date < first or payload.end_date > last or payload.start_date > payload.end_date:
        raise HTTPException(422, "Reoptimization dates must be an ordered range within the roster month")
    request = RosterGenerateInput(
        year=roster.year,
        month=roster.month,
        name=roster.name,
        brand_ids=(base_version.scope or {}).get("brand_ids") or None,
        pod_ids=(base_version.scope or {}).get("pod_ids") or None,
        time_limit_seconds=payload.time_limit_seconds,
    )
    return _queue_scheduling_job(
        db,
        user,
        "reoptimize",
        {
            "request": request.model_dump(mode="json"),
            "baseline_version_id": base_version.id,
            "affected_start": payload.start_date.isoformat(),
            "affected_end": payload.end_date.isoformat(),
        },
    )


@app.get("/api/rosters/{roster_id}")
def roster_detail(roster_id: str, version_id: str | None = None, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.get(Roster, roster_id)
    if not roster or not _roster_accessible(db, user, roster, version_id):
        raise HTTPException(404, "Roster was not found")
    version = db.get(RosterVersion, version_id) if version_id else db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    if not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    rows = []
    query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id).order_by(RosterAssignment.date)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.where(RosterAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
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
    pending_approval = db.scalar(select(RosterApproval).where(RosterApproval.roster_version_id == version.id, RosterApproval.status == "pending").order_by(RosterApproval.created_at.desc()).limit(1))
    return {**_dict(roster), "version": _dict(version), "assignments": rows, "pending_approval_stage": pending_approval.stage if pending_approval else None}


@app.get("/api/rosters/{roster_id}/versions")
def roster_versions(roster_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    roster = db.get(Roster, roster_id)
    if not roster or not _roster_accessible(db, user, roster):
        raise HTTPException(404, "Roster was not found")
    versions = db.scalars(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()))
    return [_dict(version) for version in versions if _roster_accessible(db, user, roster, version.id)]


@app.get("/api/rosters/{roster_id}/compare")
def compare_roster_versions(
    roster_id: str,
    left_version_id: str,
    right_version_id: str,
    db: Session = Depends(get_db),
    user: UserProfile = Depends(current_user),
):
    roster = db.get(Roster, roster_id)
    if not roster or not _roster_accessible(db, user, roster, left_version_id) or not _roster_accessible(db, user, roster, right_version_id):
        raise HTTPException(404, "Roster or version was not found")
    left = db.get(RosterVersion, left_version_id)
    right = db.get(RosterVersion, right_version_id)
    if not left or not right or left.roster_id != roster.id or right.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")

    def assignments(version_id: str):
        result = {}
        query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version_id)
        visible_ids = _visible_employee_ids(db, user)
        if visible_ids is not None:
            query = query.where(RosterAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
        for assignment in db.scalars(query):
            result[(assignment.employee_id, assignment.brand_process_id, assignment.date)] = assignment
        return result

    def describe(assignment: RosterAssignment):
        employee = db.get(Employee, assignment.employee_id)
        relation = db.get(BrandProcess, assignment.brand_process_id)
        brand = db.get(Brand, relation.brand_id) if relation else None
        process = db.get(Process, relation.process_id) if relation else None
        shift = db.get(Shift, assignment.shift_id)
        return {
            "employee_id": assignment.employee_id,
            "employee": employee.full_name if employee else None,
            "brand_process_id": assignment.brand_process_id,
            "brand": brand.name if brand else None,
            "process": process.name if process else None,
            "date": assignment.date.isoformat(),
            "shift_id": assignment.shift_id,
            "shift": shift.name if shift else None,
        }

    old, new = assignments(left.id), assignments(right.id)
    added, removed, modified = [], [], []
    for key in old.keys() | new.keys():
        before, after = old.get(key), new.get(key)
        if before is None and after is not None:
            added.append(describe(after))
        elif after is None and before is not None:
            removed.append(describe(before))
        elif before and after and before.shift_id != after.shift_id:
            modified.append({"before": describe(before), "after": describe(after)})
    added.sort(key=lambda row: (row["date"], row["employee"] or "", row["brand"] or "", row["process"] or ""))
    removed.sort(key=lambda row: (row["date"], row["employee"] or "", row["brand"] or "", row["process"] or ""))
    modified.sort(key=lambda row: (row["after"]["date"], row["after"]["employee"] or ""))
    return {
        "left_version": _dict(left),
        "right_version": _dict(right),
        "summary": {"added": len(added), "removed": len(removed), "modified": len(modified)},
        "added": added,
        "removed": removed,
        "modified": modified,
    }


@app.post("/api/rosters/{roster_id}/versions/{version_id}/validate")
def roster_validate(roster_id: str, version_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    if user.role not in MANAGERS:
        raise HTTPException(403, "Only operations managers can revalidate a roster")
    roster = db.get(Roster, roster_id)
    version = db.get(RosterVersion, version_id)
    if not roster or roster.organization_id != user.organization_id or not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    result = validate_version(db, version.id)
    version.set_validation(result)
    db.commit()
    return result


@app.post("/api/rosters/{roster_id}/edit")
def edit_roster(roster_id: str, payload: RosterEditInput, db: Session = Depends(get_db), user: UserProfile = Depends(require_roles(*MANAGERS))):
    roster = db.get(Roster, roster_id)
    if not roster or roster.organization_id != user.organization_id:
        raise HTTPException(404, "Roster was not found")
    if roster.status == "published":
        raise HTTPException(409, "Published rosters are immutable; create a new roster for changes")
    month_start = date(roster.year, roster.month, 1)
    month_end = date(roster.year + (roster.month == 12), (roster.month % 12) + 1, 1)
    if not month_start <= payload.date < month_end:
        raise HTTPException(422, "Manual roster edits must stay within the roster month")
    previous = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    if not previous:
        raise HTTPException(404, "Roster has no version to edit")
    relation = _scope_brand_process(db, user, payload.brand_process_id)
    employee = _scope_employee(db, user, payload.employee_id)
    previous_scope = previous.scope or {}
    scoped_brands = set(previous_scope.get("brand_ids") or [])
    scoped_pods = set(previous_scope.get("pod_ids") or [])
    if scoped_brands and relation.brand_id not in scoped_brands:
        raise HTTPException(422, "The selected brand is outside this roster version's saved scope")
    if scoped_pods and employee.pod_id not in scoped_pods:
        raise HTTPException(422, "The selected employee is outside this roster version's saved scope")
    shift = db.get(Shift, payload.shift_id)
    if not shift or shift.organization_id != user.organization_id:
        raise HTTPException(400, "Shift is not part of this organization")
    if payload.action != "remove":
        if not shift.active or not relation.active or not employee.active or employee.status != "active":
            raise HTTPException(422, "The selected shift, brand-process link, and employee must be active")
        eligible_link = db.scalar(select(EmployeeAssignment).where(
            EmployeeAssignment.employee_id == employee.id,
            EmployeeAssignment.brand_process_id == relation.id,
            EmployeeAssignment.active.is_(True),
            EmployeeAssignment.effective_start <= payload.date,
            (EmployeeAssignment.effective_end.is_(None) | (EmployeeAssignment.effective_end >= payload.date)),
        ).limit(1))
        process = db.get(Process, relation.process_id)
        if not eligible_link:
            raise HTTPException(422, "Employee is not assigned to the selected brand process on this date")
        if process and not set(process.required_skills or []).issubset(set(employee.skills or [])):
            raise HTTPException(422, "Employee lacks one or more skills required by this process")
    number = previous.version_number + 1
    version = RosterVersion(roster_id=roster.id, version_number=number, solver_status="MANUAL")
    version.scope = previous_scope
    db.add(version)
    db.flush()
    for old in db.scalars(select(RosterAssignment).where(RosterAssignment.roster_version_id == previous.id)):
        db.add(RosterAssignment(roster_version_id=version.id, employee_id=old.employee_id, brand_process_id=old.brand_process_id, date=old.date, shift_id=old.shift_id, source="copied"))
    db.flush()
    if payload.action == "remove":
        old = db.get(RosterAssignment, payload.assignment_id) if payload.assignment_id else None
        if not old or old.roster_version_id != version.id:
            # Select the matching assignment from the copied version for this employee/process/date.
            old = db.scalar(select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id, RosterAssignment.employee_id == employee.id, RosterAssignment.brand_process_id == relation.id, RosterAssignment.date == payload.date, RosterAssignment.shift_id == payload.shift_id).limit(1))
        if old:
            db.delete(old)
    elif payload.action == "add":
        db.add(RosterAssignment(roster_version_id=version.id, employee_id=employee.id, brand_process_id=relation.id, date=payload.date, shift_id=shift.id, source="manual"))
    elif payload.action == "update":
        source = db.get(RosterAssignment, payload.assignment_id) if payload.assignment_id else None
        if not source or source.roster_version_id != previous.id:
            raise HTTPException(404, "Assignment to update was not found in the latest roster version")
        target = db.scalar(select(RosterAssignment).where(
            RosterAssignment.roster_version_id == version.id,
            RosterAssignment.employee_id == source.employee_id,
            RosterAssignment.brand_process_id == source.brand_process_id,
            RosterAssignment.date == source.date,
            RosterAssignment.shift_id == source.shift_id,
        ).limit(1))
        if not target:
            raise HTTPException(409, "The assignment could not be copied into the revised version")
        duplicate = db.scalar(select(RosterAssignment.id).where(
            RosterAssignment.roster_version_id == version.id,
            RosterAssignment.employee_id == employee.id,
            RosterAssignment.brand_process_id == relation.id,
            RosterAssignment.date == payload.date,
            RosterAssignment.shift_id == shift.id,
            RosterAssignment.id != target.id,
        ).limit(1))
        if duplicate:
            raise HTTPException(409, "This employee already has that process and shift on the selected date")
        target.employee_id = employee.id
        target.brand_process_id = relation.id
        target.date = payload.date
        target.shift_id = shift.id
        target.source = "manual"
    else:
        raise HTTPException(422, "Action must be add, remove, or update")
    db.flush()
    version.set_validation(validate_version(db, version.id))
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
    version.set_validation(result)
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
    if approval.stage == "pod_lead" and user.role == "pod_lead":
        visible_ids = _visible_employee_ids(db, user) or []
        assigned = db.scalar(select(RosterAssignment.id).where(
            RosterAssignment.roster_version_id == approval.roster_version_id,
            RosterAssignment.employee_id.in_(visible_ids),
        ).limit(1)) if visible_ids else None
        if not assigned:
            raise HTTPException(403, "You can only review rosters that include your pod")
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
    version.set_validation(result)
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
    return [_dict(n) for n in db.scalars(select(Notification).where(
        Notification.organization_id == user.organization_id,
        (Notification.user_id.is_(None) | (Notification.user_id == user.id)),
    ).order_by(Notification.created_at.desc()).limit(100))]


@app.post("/api/notifications/{notification_id}/read")
def mark_notification_read(notification_id: str, db: Session = Depends(get_db), user: UserProfile = Depends(current_user)):
    notification = db.get(Notification, notification_id)
    if not notification or notification.organization_id != user.organization_id or (notification.user_id is not None and notification.user_id != user.id):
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
    if not roster or not _roster_accessible(db, user, roster, version_id) or not version or version.roster_id != roster.id:
        raise HTTPException(404, "Roster version was not found")
    rows = [["Date", "Employee", "Employee ID", "Brand", "Process", "Shift", "Status"]]
    query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id).order_by(RosterAssignment.date)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.where(RosterAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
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
    roster_query = select(Roster).where(Roster.organization_id == user.organization_id, Roster.year == year, Roster.month == month)
    if user.role == "read_only_viewer":
        roster_query = roster_query.where(Roster.status == "published")
    roster = db.scalar(roster_query.order_by(Roster.created_at.desc()).limit(1))
    if not roster:
        return []
    version = db.scalar(select(RosterVersion).where(RosterVersion.roster_id == roster.id).order_by(RosterVersion.version_number.desc()).limit(1))
    totals = {}
    query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id)
    visible_ids = _visible_employee_ids(db, user)
    if visible_ids is not None:
        query = query.where(RosterAssignment.employee_id.in_(visible_ids)) if visible_ids else query.where(False)
    for item in db.scalars(query):
        employee = db.get(Employee, item.employee_id)
        shift = db.get(Shift, item.shift_id)
        row = totals.setdefault(employee.id, {"employee_id": employee.id, "employee": employee.full_name, "assignments": 0, "hours": 0})
        row["assignments"] += 1
        row["hours"] += shift.duration_hours
    return sorted(totals.values(), key=lambda r: r["hours"], reverse=True)


@app.get("/api/reports/coverage")
def coverage_report(
    year: int = Query(ge=2000, le=2200),
    month: int = Query(ge=1, le=12),
    db: Session = Depends(get_db),
    user: UserProfile = Depends(current_user),
):
    """Return daily required and assigned staffing for each visible brand/process."""
    rosters = db.scalars(
        select(Roster)
        .where(Roster.organization_id == user.organization_id, Roster.year == year, Roster.month == month)
        .order_by(Roster.created_at.desc())
    )
    selected = None
    for roster in rosters:
        versions = db.scalars(
            select(RosterVersion)
            .where(RosterVersion.roster_id == roster.id)
            .order_by(RosterVersion.version_number.desc())
        )
        version = next((candidate for candidate in versions if _roster_accessible(db, user, roster, candidate.id)), None)
        if version:
            selected = (roster, version)
            break
    if not selected:
        return None

    roster, version = selected
    scope = version.scope or {}
    scoped_brand_ids = set(scope.get("brand_ids") or [])
    scoped_pod_ids = set(scope.get("pod_ids") or [])
    visible_employee_ids = _visible_employee_ids(db, user)
    scoped_employee_ids = set(visible_employee_ids) if visible_employee_ids is not None else None
    if scoped_pod_ids:
        pod_employee_ids = set(db.scalars(select(Employee.id).where(
            Employee.organization_id == user.organization_id,
            Employee.pod_id.in_(scoped_pod_ids),
        )))
        scoped_employee_ids = pod_employee_ids if scoped_employee_ids is None else scoped_employee_ids & pod_employee_ids

    assignment_query = select(RosterAssignment).where(RosterAssignment.roster_version_id == version.id)
    if scoped_employee_ids is not None:
        assignment_query = assignment_query.where(RosterAssignment.employee_id.in_(scoped_employee_ids)) if scoped_employee_ids else assignment_query.where(False)
    assignments = list(db.scalars(assignment_query))
    counts = {}
    for assignment in assignments:
        key = (assignment.brand_process_id, assignment.date)
        counts[key] = counts.get(key, 0) + 1

    relation_query = select(BrandProcess, Brand, Process).join(Brand, Brand.id == BrandProcess.brand_id).join(Process, Process.id == BrandProcess.process_id).where(
        Brand.organization_id == user.organization_id,
        Brand.active.is_(True),
        BrandProcess.active.is_(True),
        Process.active.is_(True),
    )
    if scoped_brand_ids:
        relation_query = relation_query.where(Brand.id.in_(scoped_brand_ids))
    # Employee and pod-lead views are limited to processes represented by their visible assignments.
    if user.role not in READ_ALL_ROLES:
        visible_relation_ids = {assignment.brand_process_id for assignment in assignments}
        relation_query = relation_query.where(BrandProcess.id.in_(visible_relation_ids)) if visible_relation_ids else relation_query.where(False)
    relation_rows = list(db.execute(relation_query))
    if not relation_rows:
        return {
            "roster": {"id": roster.id, "name": roster.name, "status": roster.status, "version_number": version.version_number, "solver_status": version.solver_status, "validation": version.validation},
            "year": year,
            "month": month,
            "days_in_month": monthrange(year, month)[1],
            "rows": [],
        }

    relation_ids = [relation.id for relation, _, _ in relation_rows]
    requirements_by_relation = {}
    for requirement in db.scalars(select(CoverageRequirement).where(CoverageRequirement.brand_process_id.in_(relation_ids))):
        requirements_by_relation.setdefault(requirement.brand_process_id, []).append(requirement)
    first_day = date(year, month, 1)
    last_day = date(year, month, monthrange(year, month)[1])
    exceptions = {
        (item.brand_process_id, item.date): item
        for item in db.scalars(select(CalendarException).where(
            CalendarException.brand_process_id.in_(relation_ids),
            CalendarException.date >= first_day,
            CalendarException.date <= last_day,
            CalendarException.approved.is_(True),
        ))
    }
    holidays = list(db.scalars(select(PublicHoliday).where(
        PublicHoliday.organization_id == user.organization_id,
        PublicHoliday.active.is_(True),
    )))

    rows = []
    for relation, brand, process in relation_rows:
        cells = []
        day = first_day
        requirements = requirements_by_relation.get(relation.id, [])
        while day <= last_day:
            exception = exceptions.get((relation.id, day))
            assigned = counts.get((relation.id, day), 0)
            if calendar_open(day, brand, relation, holidays, exception):
                required, max_staff, _ = coverage_for_date(
                    day,
                    relation,
                    requirements,
                    exception,
                    reduced=reduced_coverage_applies(day, brand, relation, holidays),
                    optional=optional_coverage_applies(day, brand, relation, holidays),
                )
                status = "covered" if assigned >= required else "gap"
            else:
                required = 0
                max_staff = None
                status = "over" if assigned else "closed"
            cells.append({"day": day.day, "required": required, "maximum": max_staff, "assigned": assigned, "status": status})
            day += timedelta(days=1)
        rows.append({
            "brand_id": brand.id,
            "brand_name": brand.name,
            "process_id": process.id,
            "process_name": process.name,
            "cells": cells,
        })

    rows.sort(key=lambda row: (row["brand_name"].casefold(), row["process_name"].casefold()))
    return {
        "roster": {"id": roster.id, "name": roster.name, "status": roster.status, "version_number": version.version_number, "solver_status": version.solver_status, "validation": version.validation},
        "year": year,
        "month": month,
        "days_in_month": monthrange(year, month)[1],
        "rows": rows,
    }


@app.exception_handler(IntegrityError)
async def integrity_error_handler(_, exc):
    return Response(content='{"detail":"The operation conflicts with existing data or a database constraint."}', status_code=409, media_type="application/json")

