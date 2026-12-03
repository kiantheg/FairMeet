"""Compare scheduled door-to-meeting-point journeys for one group."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace

from ranking import rank_areas
from routing import Journey, Timetable
from service_time import Minutes


@dataclass(frozen=True)
class Rider:
    """Access walks reach street doors or go all the way to a named platform."""

    name: str
    access_walks: Mapping[str, Minutes]
    direct_walks: Mapping[str, Minutes] = field(default_factory=dict)  # Area -> minutes.


@dataclass(frozen=True)
class MeetingArea:
    """Walks from street exits or named platforms all end at this public meeting point."""

    name: str
    meeting_point: str
    exit_walks: Mapping[str, Minutes]


@dataclass(frozen=True)
class RiderTiming:
    name: str
    journey: Journey
    meet_by: Minutes

    @property
    def travel_minutes(self) -> Minutes:
        return self.journey.arrive_at - self.journey.leave_at

    @property
    def early_minutes(self) -> Minutes:
        return self.meet_by - self.journey.arrive_at

    @property
    def commitment_minutes(self) -> Minutes:
        return self.meet_by - self.journey.leave_at


@dataclass(frozen=True)
class AreaResult:
    area: MeetingArea
    trips: tuple[RiderTiming, ...]
    target_gap_minutes: int
    extra_over_benchmark: Minutes = 0  # Set only on alternatives outside the group's shortlist.

    @property
    def commitments(self) -> tuple[Minutes, ...]:
        return tuple(trip.commitment_minutes for trip in self.trips)

    @property
    def longest_commitment(self) -> Minutes:
        return max(self.commitments)

    @property
    def gap_minutes(self) -> Minutes:
        times = self.commitments
        return max(times) - min(times)

    @property
    def meets_target(self) -> bool:
        return self.gap_minutes <= self.target_gap_minutes


def plan_meetup(
    timetable: Timetable,
    riders: Sequence[Rider],
    areas: Sequence[MeetingArea],
    *,
    meet_by: Minutes,
    target_gap_minutes: int = 15,
    window_minutes: int = 5,
    ratings: dict[str, tuple[float, int]] | None = None,
) -> list[AreaResult]:
    """Rank the meeting places every friend can reach by the deadline."""
    if not riders:
        raise ValueError("A meetup needs at least one rider.")
    if len({area.name for area in areas}) != len(areas):
        raise ValueError("Each destination must have a unique ID.")

    trips = {area.name: [] for area in areas}
    destinations = {area.name: area.exit_walks for area in areas}
    for rider in riders:
        journeys = timetable.journeys_to(meet_by, rider.access_walks, destinations, rider.direct_walks)
        for name, journey in journeys.items():
            trips[name].append(RiderTiming(rider.name, journey, meet_by))
        # Every remaining friend must reach each surviving area.
        destinations = {name: destinations[name] for name in journeys}
        if not destinations:
            return []
    reachable = {area.name: AreaResult(area, tuple(trips[area.name]), target_gap_minutes)
                 for area in areas if area.name in destinations}
    ranked = rank_areas({name: result.commitments for name, result in reachable.items()},
                        window_minutes=window_minutes, target_gap_minutes=target_gap_minutes, ratings=ratings)
    picks = [reachable[name] for name in ranked]
    if len(riders) == 1 or len(picks) == 3 or not picks:
        return picks

    benchmark = min(result.longest_commitment for result in reachable.values())
    farther = sorted((result for result in reachable.values()
                      if result.longest_commitment > benchmark + window_minutes and result.meets_target),
                     key=lambda result: (result.longest_commitment, result.gap_minutes))
    return picks + [replace(result, extra_over_benchmark=result.longest_commitment - benchmark)
                    for result in farther[:3 - len(picks)]]
