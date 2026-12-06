import uuid
from datetime import date as PythonDate, datetime, time, timezone

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
    Time,
    Uuid,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def uid() -> str:
    return str(uuid.uuid4())


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


class Organization(Base):
    __tablename__ = "organizations"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class UserProfile(Base):
    __tablename__ = "user_profiles"
    __table_args__ = (UniqueConstraint("organization_id", "email"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"))
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="operations_manager", nullable=False)
    employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", use_alter=True), index=True)
    password_hash: Mapped[str | None] = mapped_column(String(255))
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Pod(Base):
    __tablename__ = "pods"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    lead_employee_id: Mapped[str | None] = mapped_column(ForeignKey("employees.id", use_alter=True), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Employee(Base):
    __tablename__ = "employees"
    __table_args__ = (
        UniqueConstraint("organization_id", "employee_code"),
        CheckConstraint("max_weekly_hours > 0 AND max_weekly_hours <= 168", name="ck_employee_weekly_hours"),
        Index("ix_employees_org_status", "organization_id", "status"),
    )
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    employee_code: Mapped[str] = mapped_column(String(32), nullable=False)
    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False)
    job_title: Mapped[str] = mapped_column(String(120), default="Operations Associate")
    status: Mapped[str] = mapped_column(String(24), default="active", index=True)
    pod_id: Mapped[str | None] = mapped_column(ForeignKey("pods.id", ondelete="SET NULL"), index=True)
    joining_date: Mapped[PythonDate | None] = mapped_column(Date, nullable=True)
    max_weekly_hours: Mapped[int] = mapped_column(Integer, default=40, nullable=False)
    min_rest_hours: Mapped[int] = mapped_column(Integer, default=11, nullable=False)
    weekly_off_days: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_off_days: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    preferred_shift_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Brand(Base):
    __tablename__ = "brands"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    timezone: Mapped[str] = mapped_column(String(64), default="Asia/Kolkata", nullable=False)
    calendar_days: Mapped[list] = mapped_column(JSON, default=lambda: list(range(7)), nullable=False)
    holiday_policy: Mapped[str] = mapped_column(String(32), default="open", nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Process(Base):
    __tablename__ = "processes"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    required_skills: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class Shift(Base):
    __tablename__ = "shifts"
    __table_args__ = (UniqueConstraint("organization_id", "code"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(24), nullable=False)
    name: Mapped[str] = mapped_column(String(80), nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    break_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    @property
    def duration_hours(self) -> float:
        start = self.start_time.hour * 60 + self.start_time.minute
        end = self.end_time.hour * 60 + self.end_time.minute
        if end <= start:
            end += 24 * 60
        return (end - start - self.break_minutes) / 60


class BrandProcess(Base):
    __tablename__ = "brand_processes"
    __table_args__ = (UniqueConstraint("brand_id", "process_id"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    brand_id: Mapped[str] = mapped_column(ForeignKey("brands.id", ondelete="CASCADE"), index=True)
    process_id: Mapped[str] = mapped_column(ForeignKey("processes.id", ondelete="RESTRICT"), index=True)
    calendar_days: Mapped[list | None] = mapped_column(JSON)
    holiday_policy: Mapped[str | None] = mapped_column(String(32))
    default_shift_id: Mapped[str | None] = mapped_column(ForeignKey("shifts.id", ondelete="SET NULL"), index=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class EmployeeAssignment(Base):
    __tablename__ = "employee_assignments"
    __table_args__ = (UniqueConstraint("employee_id", "brand_process_id", "effective_start"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    brand_process_id: Mapped[str] = mapped_column(ForeignKey("brand_processes.id", ondelete="CASCADE"), index=True)
    role: Mapped[str] = mapped_column(String(80), default="associate", nullable=False)
    allocation_percent: Mapped[int] = mapped_column(Integer, default=100, nullable=False)
    max_weekly_hours: Mapped[int | None] = mapped_column(Integer)
    effective_start: Mapped[PythonDate] = mapped_column(Date, default=PythonDate.today, nullable=False)
    effective_end: Mapped[PythonDate | None] = mapped_column(Date, nullable=True)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class OperatingCalendar(Base):
    __tablename__ = "operating_calendars"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    scope: Mapped[str] = mapped_column(String(24), default="organization", nullable=False)


class CalendarRule(Base):
    __tablename__ = "operating_calendar_rules"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    calendar_id: Mapped[str] = mapped_column(ForeignKey("operating_calendars.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int | None] = mapped_column(Integer)
    date: Mapped[PythonDate | None] = mapped_column(Date, nullable=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_staff: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_staff: Mapped[int | None] = mapped_column(Integer)
    shift_id: Mapped[str | None] = mapped_column(ForeignKey("shifts.id", ondelete="SET NULL"), index=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CoverageRequirement(Base):
    __tablename__ = "coverage_requirements"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    brand_process_id: Mapped[str] = mapped_column(ForeignKey("brand_processes.id", ondelete="CASCADE"), index=True)
    weekday: Mapped[int | None] = mapped_column(Integer)
    date: Mapped[PythonDate | None] = mapped_column(Date, nullable=True)
    min_staff: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    max_staff: Mapped[int | None] = mapped_column(Integer)
    shift_id: Mapped[str | None] = mapped_column(ForeignKey("shifts.id", ondelete="SET NULL"), index=True)


class PublicHoliday(Base):
    __tablename__ = "public_holidays"
    __table_args__ = (UniqueConstraint("organization_id", "date", "region", "name"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    date: Mapped[PythonDate] = mapped_column(Date, nullable=False, index=True)
    region: Mapped[str] = mapped_column(String(80), default="Fictional demo calendar", nullable=False)
    applies_to: Mapped[list] = mapped_column(JSON, default=lambda: ["organization"], nullable=False)
    active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class CalendarException(Base):
    __tablename__ = "coverage_requirement_exceptions"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    brand_process_id: Mapped[str] = mapped_column(ForeignKey("brand_processes.id", ondelete="CASCADE"), index=True)
    date: Mapped[PythonDate] = mapped_column(Date, nullable=False, index=True)
    is_open: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    min_staff: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    shift_id: Mapped[str | None] = mapped_column(ForeignKey("shifts.id", ondelete="SET NULL"), index=True)
    approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class EmployeeAvailability(Base):
    __tablename__ = "employee_availability"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    date: Mapped[PythonDate] = mapped_column(Date, nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(24), default="unavailable", nullable=False)
    start_time: Mapped[time | None] = mapped_column(Time)
    end_time: Mapped[time | None] = mapped_column(Time)
    reason: Mapped[str] = mapped_column(String(240), default="")
    mandatory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class LeaveRequest(Base):
    __tablename__ = "leave_requests"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    leave_type: Mapped[str] = mapped_column(String(32), default="planned", nullable=False)
    start_date: Mapped[PythonDate] = mapped_column(Date, nullable=False)
    end_date: Mapped[PythonDate] = mapped_column(Date, nullable=False)
    reason: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    approver_id: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Roster(Base):
    __tablename__ = "rosters"
    __table_args__ = (UniqueConstraint("organization_id", "year", "month", "name"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    year: Mapped[int] = mapped_column(Integer, nullable=False)
    month: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False)
    created_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class RosterVersion(Base):
    __tablename__ = "roster_versions"
    __table_args__ = (UniqueConstraint("roster_id", "version_number"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    roster_id: Mapped[str] = mapped_column(ForeignKey("rosters.id", ondelete="CASCADE"), index=True)
    version_number: Mapped[int] = mapped_column(Integer, nullable=False)
    solver_status: Mapped[str] = mapped_column(String(24), nullable=False)
    objective_value: Mapped[int | None] = mapped_column(Integer)
    generation_seconds: Mapped[float | None] = mapped_column()
    validation: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)

    @property
    def scope(self) -> dict:
        return (self.validation or {}).get("_meta", {}).get("scope", {})

    @scope.setter
    def scope(self, value: dict) -> None:
        validation = dict(self.validation or {})
        metadata = dict(validation.get("_meta", {}))
        metadata["scope"] = value
        validation["_meta"] = metadata
        self.validation = validation

    def set_validation(self, result: dict) -> None:
        """Replace validation findings without losing persisted generation scope."""
        scope = self.scope
        self.validation = result
        self.scope = scope


class SchedulingJob(Base):
    __tablename__ = "scheduling_jobs"
    __table_args__ = (Index("ix_scheduling_jobs_status_created", "status", "created_at"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    kind: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="queued", nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(32), default="queued", nullable=False)
    payload: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result: Mapped[dict | None] = mapped_column(JSON)
    error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc, nullable=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class RosterAssignment(Base):
    __tablename__ = "roster_assignments"
    __table_args__ = (
        UniqueConstraint("roster_version_id", "employee_id", "brand_process_id", "date", "shift_id"),
        Index("ix_roster_assignments_version_date", "roster_version_id", "date"),
    )
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    roster_version_id: Mapped[str] = mapped_column(ForeignKey("roster_versions.id", ondelete="CASCADE"), index=True)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="RESTRICT"), index=True)
    brand_process_id: Mapped[str] = mapped_column(ForeignKey("brand_processes.id", ondelete="RESTRICT"), index=True)
    date: Mapped[PythonDate] = mapped_column(Date, nullable=False, index=True)
    shift_id: Mapped[str] = mapped_column(ForeignKey("shifts.id", ondelete="RESTRICT"), index=True)
    status: Mapped[str] = mapped_column(String(24), default="working", nullable=False)
    source: Mapped[str] = mapped_column(String(24), default="solver", nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    actor_id: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_type: Mapped[str] = mapped_column(String(80), nullable=False)
    entity_id: Mapped[str] = mapped_column(Uuid(as_uuid=False), nullable=False)
    details: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class RosterApproval(Base):
    __tablename__ = "roster_approvals"
    __table_args__ = (UniqueConstraint("roster_version_id", "stage"),)
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    roster_version_id: Mapped[str] = mapped_column(ForeignKey("roster_versions.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    requested_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    decided_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    comment: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Notification(Base):
    __tablename__ = "notifications"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    organization_id: Mapped[str] = mapped_column(ForeignKey("organizations.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, default="")
    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)


class CompOffRequest(Base):
    __tablename__ = "comp_off_requests"
    id: Mapped[str] = mapped_column(Uuid(as_uuid=False), primary_key=True, default=uid)
    employee_id: Mapped[str] = mapped_column(ForeignKey("employees.id", ondelete="CASCADE"), index=True)
    earned_date: Mapped[PythonDate] = mapped_column(Date, nullable=False)
    requested_date: Mapped[PythonDate] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    valid_until: Mapped[PythonDate | None] = mapped_column(nullable=True)
    approver_id: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id", ondelete="SET NULL"), index=True)
    reason: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now_utc)
