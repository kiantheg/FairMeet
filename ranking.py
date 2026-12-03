"""Rank reachable public meeting points by the group’s time commitment."""

from service_time import Minutes


def rank_areas(
    commitments_by_area: dict[str, tuple[Minutes, ...]],
    *,
    window_minutes: int = 5,
    target_gap_minutes: int = 15,
) -> list[str]:
    if not commitments_by_area:
        return []
    longest = {name: max(times) for name, times in commitments_by_area.items()}
    gaps = {name: longest[name] - min(times) for name, times in commitments_by_area.items()}
    if all(len(times) == 1 for times in commitments_by_area.values()):
        return sorted(longest, key=longest.get)[:3]
    cutoff = min(longest.values()) + window_minutes
    eligible = sorted((name for name in longest if longest[name] <= cutoff),
                      key=lambda name: (gaps[name], longest[name]))
    return eligible[:1] if gaps[eligible[0]] > target_gap_minutes else eligible[:3]
