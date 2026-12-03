"""Compare scheduled door-to-meeting-point journeys for one group."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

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


def reachable_areas(
    timetable: Timetable,
    riders: Sequence[Rider],
    areas: Sequence[MeetingArea],
    *,
    meet_by: Minutes,
    target_gap_minutes: int = 15,
) -> dict[str, AreaResult]:
    """Keep the timing for every area the entire group can reach by the deadline."""
    if not riders:
        raise ValueError("A meetup needs at least one rider.")
    if len({area.name for area in areas}) != len(areas):
        raise ValueError("Each curated area must have a unique name.")

    reachable = {}
    for area in areas:
        trips = []
        for rider in riders:
            journey = timetable.arrive_by(
                meet_by=meet_by,
                access_walks=rider.access_walks,
                exit_walks=area.exit_walks,
                direct_walk_minutes=rider.direct_walks.get(area.name),
            )
            if journey is None:
                break
            trips.append(RiderTiming(rider.name, journey, meet_by))
        if len(trips) == len(riders):
            reachable[area.name] = AreaResult(area, tuple(trips), target_gap_minutes)

    return reachable


def rank_results(reachable: dict[str, AreaResult], *, window_minutes: int = 5) -> list[AreaResult]:
    if not reachable:
        return []
    ranked = rank_areas(
        {name: result.commitments for name, result in reachable.items()},
        window_minutes=window_minutes,
        target_gap_minutes=next(iter(reachable.values())).target_gap_minutes,
    )
    return [reachable[name] for name in ranked]


def plan_meetup(
    timetable: Timetable, riders: Sequence[Rider], areas: Sequence[MeetingArea], *,
    meet_by: Minutes, window_minutes: int = 5, target_gap_minutes: int = 15,
) -> list[AreaResult]:
    reachable = reachable_areas(timetable, riders, areas, meet_by=meet_by, target_gap_minutes=target_gap_minutes)
    return rank_results(reachable, window_minutes=window_minutes)
