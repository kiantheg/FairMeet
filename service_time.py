"""Transit and walking durations preserve whole seconds."""

from fractions import Fraction


Minutes = int | Fraction


def duration(minutes: Minutes) -> str:
    whole, seconds = divmod(int(minutes * 60), 60)
    return f"{whole}m {seconds}s" if seconds else f"{whole}m"
