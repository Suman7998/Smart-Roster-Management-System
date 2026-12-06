from datetime import date

from sqlalchemy.orm import Session

from app.models import Brand, BrandProcess, CalendarException, CoverageRequirement, PublicHoliday


def holiday_applies(holiday: PublicHoliday, brand: Brand, process_id: str) -> bool:
    targets = set(holiday.applies_to or ["organization"])
    return bool(
        "organization" in targets
        or brand.id in targets
        or process_id in targets
        or f"brand:{brand.id}" in targets
        or f"process:{process_id}" in targets
    )


def calendar_open(
    day: date,
    brand: Brand,
    relation: BrandProcess,
    holidays: list[PublicHoliday],
    exception: CalendarException | None = None,
) -> bool:
    # Precedence: approved date exception, process calendar, brand calendar, org default.
    if exception and exception.approved:
        return exception.is_open
    days = relation.calendar_days if relation.calendar_days is not None else brand.calendar_days
    if day.weekday() not in (days if days is not None else range(7)):
        return False
    policy = relation.holiday_policy or brand.holiday_policy
    if policy == "closed" and any(h.date == day and holiday_applies(h, brand, relation.process_id) for h in holidays):
        return False
    return True


def coverage_for_date(
    day: date,
    relation: BrandProcess,
    requirements: list[CoverageRequirement],
    exception: CalendarException | None,
) -> tuple[int, str | None]:
    if exception and exception.approved:
        return (exception.min_staff if exception.is_open else 0, exception.shift_id)
    specific = [r for r in requirements if r.date == day]
    if specific:
        rule = specific[-1]
        return rule.min_staff, rule.shift_id
    weekday = [r for r in requirements if r.date is None and r.weekday == day.weekday()]
    if weekday:
        rule = weekday[-1]
        return rule.min_staff, rule.shift_id
    return 1, relation.default_shift_id
