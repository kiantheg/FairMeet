"""Run `python3 demo.py` for the three-friend meetup on an invented timetable."""

import argparse
from collections.abc import Iterator
from itertools import groupby

from planner import MeetingArea, Rider, RiderTiming, plan_meetup
from routing import Connection, Timetable
from service_time import clock_time, duration
from station_access import DoorLink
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


def main() -> None:
    six = 18 * 60
    meet_by = six + 30
    # Doors, platforms, links and times are invented for this example.
    timetable = Timetable([
        Connection("A1", "A northbound", "Junction", six + 4, six + 8),
        Connection("B1", "Junction", "Union platform", six + 9, six + 20),
        Connection("B2", "Junction", "Union platform", six + 10, six + 26),
        Connection("A2", "A northbound", "Essex platform", six + 2, six + 25),
        Connection("A3", "A southbound", "Depot", six + 7, six + 17),
        Connection("L1", "L", "Union platform", six + 5, six + 24),
        Connection("L2", "L", "Essex platform", six + 2, six + 26),
        Connection("J1", "J", "Union platform", six + 1, six + 25),
        Connection("J2", "J", "Essex platform", six - 3, six + 19),
    ], door_links=[
        DoorLink("A east stairs", "A southbound", entry_minutes=1),
        DoorLink("A west stairs", "A northbound", entry_minutes=1),
        DoorLink("J stairs", "J", entry_minutes=1),
        DoorLink("L stairs", "L", entry_minutes=1),
        DoorLink("Union north stairs", "Union platform", exit_minutes=7),
        DoorLink("Union south stairs", "Union platform", exit_minutes=2),
        DoorLink("Market stairs", "Essex platform", exit_minutes=1),
    ])
    riders = [
        Rider("Maya", {"A east stairs": 1, "A west stairs": 3}),
        Rider("Luis", {"J stairs": 0, "L stairs": 2}),
        Rider("Jo", {"J stairs": 4}, direct_walks={"Essex Market": 18}),
    ]
    areas = [
        MeetingArea("Essex Market", "Outside 88 Essex Street", {"Market stairs": 2}),
        MeetingArea("Union Square", "George Washington statue",
                    {"Union north stairs": 1, "Union south stairs": 2}),
    ]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rider", choices=[r.name for r in riders],
                        help="also show this rider's personal door and platform directions")
    args = parser.parse_args()
    results = plan_meetup(timetable, riders, areas, meet_by=meet_by)

    print(f"Meet by {clock_time(meet_by)} NYC time | Scheduled estimate")
    print("Demo uses invented trains, station layouts, and walking times.")
    if not results:
        print("No area has an on-time route for everyone.")
        return

    print("Keep areas within five minutes of the shortest worst trip. Rank them by the gap between friends.")
    first = results[0]
    baseline = {trip.name: trip.commitment_minutes for trip in first.trips}
    for index, result in enumerate(results):
        label = "First pick" if index == 0 else "Alternative"
        print(f"\n{label} | {result.area.name} | {result.area.meeting_point}")
        print("Friend  Leave    Arrive   Travel  Early  Commitment   Via")
        for trip in result.trips:
            journey = trip.journey
            via = " → ".join(leg.trip_id for leg in journey.legs) or "Walk"
            print(f"{trip.name:<7} {clock_time(journey.leave_at):<8} "
                  f"{clock_time(journey.arrive_at):<8} {trip.travel_minutes:>3} min "
                  f"{trip.early_minutes:>3} min {trip.commitment_minutes:>6} min   {via}")

        longest = max(result.trips, key=lambda trip: trip.commitment_minutes)
        print(f"{longest.name} has the longest commitment at {result.longest_commitment} min. "
              f"Longest–shortest gap is {result.gap_minutes} min.")
        if not result.meets_target:
            print("This option exceeds the 15-minute target gap.")
        if index:
            changes = ", ".join(
                f"{trip.name} {trip.commitment_minutes - baseline[trip.name]:+d} min"
                for trip in result.trips
            )
            print(f"Change from {first.area.name} | {changes}")
        if args.rider:
            rider_trip = next(trip for trip in result.trips if trip.name == args.rider)
            print_directions(rider_trip, result.area)


if __name__ == "__main__":
    main()
