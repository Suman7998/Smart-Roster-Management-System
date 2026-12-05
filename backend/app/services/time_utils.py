from datetime import date

from app.models import Shift


def shift_minutes(shift: Shift) -> int:
    start = shift.start_time.hour * 60 + shift.start_time.minute
    end = shift.end_time.hour * 60 + shift.end_time.minute
    if end <= start:
        end += 24 * 60
    return end - start - shift.break_minutes


def absolute_span(day: date, shift: Shift) -> tuple[int, int]:
    start = day.toordinal() * 1440 + shift.start_time.hour * 60 + shift.start_time.minute
    end = day.toordinal() * 1440 + shift.end_time.hour * 60 + shift.end_time.minute
    if end <= start:
        end += 1440
    return start, end
