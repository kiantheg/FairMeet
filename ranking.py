"""Compare each friend's commitment to a venue, with customer ratings for close trips."""

from service_time import Minutes


def rank_areas(
    commitments_by_area: dict[str, tuple[Minutes, ...]],
    *,
    window_minutes: int = 5,
    target_gap_minutes: int = 15,
    ratings: dict[str, tuple[float, int]] | None = None,
) -> list[str]:
    if not commitments_by_area:
        return []
    longest = {name: max(times) for name, times in commitments_by_area.items()}
    gaps = {name: longest[name] - min(times) for name, times in commitments_by_area.items()}
    solo = all(len(times) == 1 for times in commitments_by_area.values())
    benchmark = min(longest.values())
    eligible = [name for name in longest if solo or longest[name] <= benchmark + window_minutes]
    if not solo and all(gaps[name] > target_gap_minutes for name in eligible):
        return [min(eligible, key=lambda name: (gaps[name], longest[name]))]

    def order(name):
        minutes = longest[name] - benchmark if solo else gaps[name]
        # In the same two-minute band, use published stars, then review count.
        stars, count = (ratings or {}).get(name, (0, 0))
        return (not solo and minutes > target_gap_minutes, minutes // 2, -stars, -count,
                minutes, longest[name])

    return sorted(eligible, key=order)[:3]
