"""One NYC service-day clock. Timetable seconds are exact fractions of a minute."""

import argparse
from datetime import time
from fractions import Fraction


Minutes = int | Fraction


def local_clock(value: str) -> Minutes:
    """Parse an NYC wall-clock time for a single service day."""
    try:
        parsed = time.fromisoformat(value)
        if parsed.tzinfo is not None or parsed.microsecond:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("Use a New York time such as 18:30 or 18:32:30.") from None
    return parsed.hour * 60 + parsed.minute + Fraction(parsed.second, 60)


def duration(minutes: Minutes, *, compact: bool = True) -> str:
    whole, seconds = divmod(int(minutes * 60), 60)
    minute_unit, second_unit = ("m", "s") if compact else (" min", " sec")
    rendered = f"{whole}{minute_unit}"
    return f"{rendered} {seconds}{second_unit}" if seconds else rendered


def clock_time(service_minute: Minutes) -> str:
    day, seconds_of_day = divmod(int(service_minute * 60), 24 * 3600)
    hour, remainder = divmod(seconds_of_day, 3600)
    minute, second = divmod(remainder, 60)
    seconds = f":{second:02d}" if second else ""
    day_offset = f" (day {day:+d})" if day else ""
    return f"{hour % 12 or 12}:{minute:02d}{seconds} {'PM' if hour >= 12 else 'AM'}{day_offset}"
