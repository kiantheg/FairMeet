"""Render a planned journey as personal transit and walking directions."""

from collections.abc import Iterator
from itertools import groupby

from planner import MeetingArea, RiderTiming
from service_time import clock_time, duration
from street_walking import StreetWalk


def direction_steps(
    trip: RiderTiming, area: MeetingArea, platform_names: dict[str, str] | None = None,
    walking_path: StreetWalk | None = None,
    exit_path: StreetWalk | None = None,
    *, train_names: dict[str, str] | None = None, clock=clock_time,
) -> Iterator[str]:
    journey = trip.journey
    names = platform_names or {}
    if walking_path:
        yield f"Walk {duration(walking_path.minutes, compact=False)} | {' → '.join(walking_path.nodes)}"
    if not journey.legs:
        if walking_path is None:
            yield f"Walk directly to the meeting point ({duration(trip.travel_minutes, compact=False)})."
        return
    if journey.entrance:
        entry = journey.entrance
        if walking_path is None:
            yield f"Walk {duration(entry.street_minutes, compact=False)} to {entry.door}."
        yield (f"Allow {duration(entry.station_minutes, compact=False)} inside to "
               f"{names.get(entry.platform, entry.platform)}.")
    elif journey.legs[0].departs > journey.leave_at:
        platform = journey.legs[0].from_stop
        yield (f"Allow {duration(journey.legs[0].departs - journey.leave_at)} to reach "
               f"{names.get(platform, platform)} before boarding.")
    previous = None
    for train, legs in groupby(journey.legs, key=lambda leg: leg.trip_id):
        run = list(legs)
        first, last = run[0], run[-1]
        if previous and previous.to_stop != first.from_stop:
            yield (f"Transfer from {names.get(previous.to_stop, previous.to_stop)} to "
                   f"{names.get(first.from_stop, first.from_stop)}. There are "
                   f"{duration(first.departs - previous.arrives)} between trains.")
        train_label = train_names.get(train, train) if train_names else train
        yield (f"Board {train_label} at {names.get(first.from_stop, first.from_stop)} "
               f"at {clock(first.departs)}. Get off at {names.get(last.to_stop, last.to_stop)} "
               f"at {clock(last.arrives)}.")
        previous = last
    if journey.exit:
        exit_walk = journey.exit
        yield (f"From {names.get(exit_walk.platform, exit_walk.platform)}, "
               f"walk {duration(exit_walk.station_minutes, compact=False)} inside to {exit_walk.door}, "
               f"then {duration(exit_walk.street_minutes, compact=False)} to {area.meeting_point}.")
        if exit_path:
            yield f"Exit walk | {' → '.join(exit_path.nodes)}"


def print_directions(
    trip: RiderTiming, area: MeetingArea, platform_names: dict[str, str] | None = None,
    walking_path: StreetWalk | None = None, exit_path: StreetWalk | None = None,
) -> None:
    print(f"\n{trip.name}'s directions to {area.meeting_point}")
    for step in direction_steps(trip, area, platform_names, walking_path, exit_path):
        print(f"  {step}")
