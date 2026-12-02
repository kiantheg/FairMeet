"""One NYC service-day clock. Timetable seconds are exact fractions of a minute."""

from fractions import Fraction


Minutes = int | Fraction


def clock_time(service_minute: Minutes) -> str:
    day, seconds_of_day = divmod(int(service_minute * 60), 24 * 3600)
    hour, remainder = divmod(seconds_of_day, 3600)
    minute, second = divmod(remainder, 60)
    seconds = f":{second:02d}" if second else ""
    day_offset = f" (day {day:+d})" if day else ""
    return f"{hour % 12 or 12}:{minute:02d}{seconds} {'PM' if hour >= 12 else 'AM'}{day_offset}"
