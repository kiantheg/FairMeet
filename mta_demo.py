"""Check a scheduled downtown 6 journey and a direct walk to Madison Square Park."""

import argparse
from datetime import date, time
from fractions import Fraction
from pathlib import Path
from zipfile import BadZipFile

from gtfs import load_connections
from planner import MeetingArea, Rider, plan_meetup
from routing import Journey, Timetable
from service_time import Minutes, clock_time
from station_access import DoorLink


SAMPLE_DATE = date(2026, 12, 2)
SAMPLE_FEED = Path(__file__).parent / "samples" / "mta-6-downtown-2026-12-02.zip"
ENTRY = "SW corner elevator, E 28th St and Park Ave South"
EXIT = "NW corner elevator, E 23rd St and Park Ave South"
PARK = MeetingArea("Madison Square Park", "Roscoe Conkling monument", {EXIT: 3})
INDOOR_MINUTES = 2


def compare_routes(
    feed: Path, service_date: date, meet_by: Minutes, direct_walk_minutes: int,
) -> tuple[Journey | None, Journey]:
    connections = load_connections(feed, service_date=service_date, route_id="6", direction_id=1)
    if not connections:
        raise ValueError(f"The feed has no downtown 6 schedule for {service_date}. "
                         "Choose a service date covered by the supplied ZIP.")
    schedule = Timetable(connections, door_links=[
        DoorLink(ENTRY, "633S", entry_minutes=INDOOR_MINUTES),
        DoorLink(EXIT, "634S", exit_minutes=INDOOR_MINUTES),
    ])
    rider = Rider("Rider", {ENTRY: 0}, {PARK.name: direct_walk_minutes})
    train = schedule.arrive_by(meet_by=meet_by, access_walks=rider.access_walks,
                               exit_walks=PARK.exit_walks)
    # The normal planner also considers direct walking. This example has a
    # supplied walk to the park, so it always yields a result.
    result, = plan_meetup(schedule, [rider], [PARK], meet_by=meet_by)
    return train, result.trips[0].journey


def local_clock(value: str) -> Minutes:
    try:
        parsed = time.fromisoformat(value)
        if parsed.tzinfo is not None or parsed.microsecond:
            raise ValueError
    except ValueError:
        raise argparse.ArgumentTypeError("Use a New York time such as 18:30 or 18:32:30.") from None
    return parsed.hour * 60 + parsed.minute + Fraction(parsed.second, 60)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--feed", type=Path, default=SAMPLE_FEED, help="local MTA subway GTFS ZIP")
    parser.add_argument("--date", type=date.fromisoformat, default=SAMPLE_DATE, help="NYC service date")
    parser.add_argument("--meet-by", type=local_clock, default=18 * 60 + 30, help="NYC clock time")
    parser.add_argument("--direct-walk", type=int, default=10, metavar="MINUTES",
                        help="estimated street walk from the 28 St elevator to the monument")
    args = parser.parse_args()
    if args.direct_walk < 0:
        parser.error("Direct walking time must be nonnegative.")
    try:
        train, best = compare_routes(args.feed, args.date, args.meet_by, args.direct_walk)
    except (OSError, BadZipFile, KeyError, ValueError) as error:
        parser.exit(2, f"Could not run this schedule: {error}\n")

    print(f"{args.date} | New York | Meet by {clock_time(args.meet_by)} at {PARK.meeting_point}, "
          f"{PARK.name}")
    print("MTA scheduled service. Walking and elevator times are estimates. "
          "Live elevator availability is unknown.")
    print(f"Start on the sidewalk at the {ENTRY}.")
    if train is None:
        print("No train in this schedule gets the rider to the monument by the deadline.")
    else:
        first, last = train.legs[0], train.legs[-1]
        print(f"Enter the station at {clock_time(train.leave_at)} and allow "
              f"{INDOOR_MINUTES} min to reach the platform.")
        print(f"  Downtown 6: 28 St ({first.from_stop}) {clock_time(first.departs)}"
              f" → 23 St ({last.to_stop}) {clock_time(last.arrives)}.")
        print(f"  Use the {EXIT}. Allow {INDOOR_MINUTES} min up to the street "
              f"and {PARK.exit_walks[EXIT]} min west to the monument. Arrive {clock_time(train.arrive_at)}.")
        print(f"  Published train run: {first.trip_id}")
    print(f"Walk all the way: leave {clock_time(args.meet_by - args.direct_walk)} "
          f"for the estimated {args.direct_walk}-minute walk.")
    mode = "Downtown 6" if best.legs else "Walk all the way"
    print(f"Planner choice: {mode}. Leave {clock_time(best.leave_at)}, arrive {clock_time(best.arrive_at)}.")


if __name__ == "__main__":
    main()
