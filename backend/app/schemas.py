from datetime import date as DateValue, time
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReadModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LoginInput(BaseModel):
    email: str
    password: str = Field(min_length=8, max_length=128)


class UserProfileInput(BaseModel):
    auth_user_id: str = Field(min_length=36, max_length=36)
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=2, max_length=160)
    role: Literal["super_admin", "operations_manager", "pod_lead", "employee", "read_only_viewer"] = "read_only_viewer"
    employee_id: str | None = None


class EmployeeInput(BaseModel):
    employee_code: str = Field(min_length=2, max_length=32)
    full_name: str = Field(min_length=2, max_length=160)
    email: str
    job_title: str = "Operations Associate"
    pod_id: str | None = None
    joining_date: DateValue | None = None
    max_weekly_hours: int = Field(default=40, ge=1, le=168)
    min_rest_hours: int = Field(default=11, ge=0, le=24)
    weekly_off_days: list[int] = Field(default_factory=list)
    preferred_off_days: list[int] = Field(default_factory=list)
    preferred_shift_ids: list[str] = Field(default_factory=list)
    skills: list[str] = Field(default_factory=list)
    status: str = "active"


class PodInput(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=120)
    lead_employee_id: str | None = None
    active: bool = True


class BrandInput(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=160)
    description: str = ""
    timezone: str = "Asia/Kolkata"
    calendar_days: list[int] = Field(default_factory=lambda: list(range(7)))
    holiday_policy: str = "open"
    active: bool = True


class ProcessInput(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str = Field(min_length=2, max_length=120)
    description: str = ""
    required_skills: list[str] = Field(default_factory=list)
    active: bool = True


class ShiftInput(BaseModel):
    code: str = Field(min_length=2, max_length=24)
    name: str
    start_time: time
    end_time: time
    break_minutes: int = Field(default=60, ge=0, le=240)
    active: bool = True


class BrandProcessInput(BaseModel):
    brand_id: str
    process_id: str
    calendar_days: list[int] | None = None
    holiday_policy: str | None = None
    default_shift_id: str | None = None
    active: bool = True


class AssignmentInput(BaseModel):
    employee_id: str
    brand_process_id: str
    role: str = "associate"
    allocation_percent: int = Field(default=100, ge=1, le=100)
    max_weekly_hours: int | None = Field(default=None, ge=1, le=168)
    effective_start: DateValue = Field(default_factory=DateValue.today)
    effective_end: DateValue | None = None
    active: bool = True


class CoverageInput(BaseModel):
    brand_process_id: str
    weekday: int | None = Field(default=None, ge=0, le=6)
    date: DateValue | None = None
    min_staff: int = Field(default=1, ge=0, le=100)
    max_staff: int | None = Field(default=None, ge=1, le=100)
    shift_id: str | None = None


class AvailabilityInput(BaseModel):
    employee_id: str
    date: DateValue
    status: str = "unavailable"
    reason: str = ""
    mandatory: bool = True
    start_time: time | None = None
    end_time: time | None = None


class LeaveInput(BaseModel):
    employee_id: str
    leave_type: str = "planned"
    start_date: DateValue
    end_date: DateValue
    reason: str = ""


class RosterGenerateInput(BaseModel):
    year: int = Field(ge=2020, le=2100)
    month: int = Field(ge=1, le=12)
    name: str | None = None
    brand_ids: list[str] | None = None
    pod_ids: list[str] | None = None
    time_limit_seconds: int = Field(default=20, ge=1, le=120)


class RosterReoptimizeInput(BaseModel):
    base_version_id: str
    start_date: DateValue
    end_date: DateValue
    time_limit_seconds: int = Field(default=20, ge=1, le=120)


class RosterEditInput(BaseModel):
    employee_id: str
    brand_process_id: str
    date: DateValue
    shift_id: str
    action: str = "add"
    assignment_id: str | None = None


class HolidayInput(BaseModel):
    name: str
    date: DateValue
    region: str = "Fictional demo calendar"
    applies_to: list[str] = Field(default_factory=lambda: ["organization"])
    active: bool = True


class GenericUpdate(BaseModel):
    values: dict[str, Any]

