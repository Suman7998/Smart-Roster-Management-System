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


def reduced_coverage_applies(
    day: date,
    brand: Brand,
    relation: BrandProcess,
    holidays: list[PublicHoliday],
) -> bool:
    policy = relation.holiday_policy or brand.holiday_policy
    return policy == "reduced" and any(
        holiday.date == day and holiday_applies(holiday, brand, relation.process_id)
        for holiday in holidays
    )


def optional_coverage_applies(
    day: date,
    brand: Brand,
    relation: BrandProcess,
    holidays: list[PublicHoliday],
) -> bool:
    policy = relation.holiday_policy or brand.holiday_policy
    return policy == "optional" and any(
        holiday.date == day and holiday_applies(holiday, brand, relation.process_id)
        for holiday in holidays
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
    *,
    reduced: bool = False,
    optional: bool = False,
) -> tuple[int, int | None, str | None]:
    if exception and exception.approved:
        return (exception.min_staff if exception.is_open else 0, None, exception.shift_id)
    specific = [r for r in requirements if r.date == day]
    if specific:
        rule = specific[-1]
    else:
        weekday = [r for r in requirements if r.date is None and r.weekday == day.weekday()]
        defaults = [r for r in requirements if r.date is None and r.weekday is None]
        rule = weekday[-1] if weekday else defaults[-1] if defaults else None
    required = rule.min_staff if rule else 1
    maximum = rule.max_staff if rule else None
    shift_id = rule.shift_id if rule else relation.default_shift_id
    if optional and required > 0:
        maximum = maximum if maximum is not None else required
        required = 0
    elif reduced and required > 0:
        required = max(1, (required + 1) // 2)
    return required, maximum, shift_id
