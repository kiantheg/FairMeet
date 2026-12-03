"""Compare curated meetup areas using each friend's minutes from leaving to dinner."""

from service_time import Minutes


def rank_areas(
    commitments_by_area: dict[str, tuple[Minutes, ...]],
    *,
    window_minutes: int = 5,
    target_gap_minutes: int = 15,
) -> list[str]:
    """Shortlist by the longest commitment, then rank by the gap between friends."""
    if not commitments_by_area:
        return []

    longest_by_area = {}
    for area, times in commitments_by_area.items():
        longest_by_area[area] = max(times)

    # A solo search has no between-friends gap. Offer the three shortest trips.
    if all(len(times) == 1 for times in commitments_by_area.values()):
        return sorted(longest_by_area, key=longest_by_area.get)[:3]

    benchmark = min(longest_by_area.values())
    cutoff = benchmark + window_minutes
    shortlist = [area for area, longest in longest_by_area.items() if longest <= cutoff]

    def commitment_gap(area: str) -> Minutes:
        times = commitments_by_area[area]
        return max(times) - min(times)

    ranked = sorted(shortlist, key=lambda area: (commitment_gap(area), longest_by_area[area]))
    if ranked and commitment_gap(ranked[0]) > target_gap_minutes:
        return ranked[:1]
    return ranked[:3]
