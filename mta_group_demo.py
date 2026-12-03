"""Compare three friends' trips to Madison Square Park and Grand Central."""

import argparse
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from demo import print_directions
from gtfs import load_route_connections
from midtown_walks import CLOCK, JO_START, PASSAGE_MINUTES, TERMINAL_ENTRANCE, midtown_streets
from mta_landmarks import AREAS, DOOR_LINKS, NEARBY, PLATFORM_NAMES, RIDERS, TERMINAL, group_riders
from planner import AreaResult, Rider, plan_meetup
from routing import Timetable
from service_time import Minutes, clock_time, duration, local_clock
from street_walking import StreetWalk
from valhalla_walks import load_jo_walks


SAMPLE_DATE = date(2026, 12, 2)
SAMPLE_FEED = Path(__file__).parent / "samples" / "mta-6-manhattan-2026-12-02.zip"


def load_group_timetable(feed: Path, service_date: date) -> Timetable:
    connections = load_route_connections(feed, service_date=service_date, route_ids=("6", "6X"))
    if not connections:
        raise ValueError(f"The feed has no scheduled 6 or 6X trips on {service_date}.")
    return Timetable(connections, door_links=DOOR_LINKS)


def print_area(
    result: AreaResult, first: AreaResult, rider: str | None, jo_paths: dict[str, StreetWalk] | None = None,
) -> None:
    area = result.area
    first_pick = result.area == first.area
    label = "First pick" if first_pick else "Alternative"
    print(f"\n{label} | {area.name} | {area.meeting_point}")
    print(f"Dinner nearby | {NEARBY[area.name]}.")
    print("Friend  Leave        Arrive       Travel    Early     Commitment  Route")
    for trip in result.trips:
        journey = trip.journey
        via = "Walk"
        if journey.legs:
            via = "Uptown 6" if journey.legs[0].from_stop.endswith("N") else "Downtown 6"
        print(f"{trip.name:<7} {clock_time(journey.leave_at):<12} {clock_time(journey.arrive_at):<12} "
              f"{duration(trip.travel_minutes):<9} {duration(trip.early_minutes):<9} "
              f"{duration(trip.commitment_minutes):<11} {via}")
    longest = ", ".join(trip.name for trip in result.trips
                        if trip.commitment_minutes == result.longest_commitment)
    print(f"Longest commitment is {duration(result.longest_commitment)} ({longest}). "
          f"The gap between friends is {duration(result.gap_minutes)}.")
    if not result.meets_target:
        print(f"This exceeds the {duration(result.target_gap_minutes)} target gap.")
    if not first_pick:
        baseline = {trip.name: trip.commitment_minutes for trip in first.trips}
        for trip in result.trips:
            difference = trip.commitment_minutes - baseline[trip.name]
            if difference:
                change = "saves" if difference < 0 else "adds"
                print(f"{trip.name} {change} {duration(abs(difference))} compared with {first.area.name}.")
    if rider:
        trip = next(trip for trip in result.trips if trip.name == rider)
        entrance = trip.journey.entrance
        endpoint = entrance.door if entrance else area.meeting_point
        path = jo_paths.get(endpoint) if rider == "Jo" and jo_paths else None
        print_directions(trip, area, PLATFORM_NAMES, path)


def print_jo_options(
    timetable: Timetable, jo: Rider, paths: dict[str, StreetWalk], meet_by: Minutes,
) -> None:
    print("\nJo’s comparison at Grand Central")
    for door, minutes in jo.access_walks.items():
        print(f"  To the {door} | {duration(minutes)} on foot")
    print(f"  Direct walk via Lexington Ave | {duration(paths[TERMINAL_ENTRANCE].minutes)} to the E 42nd St entrance "
          f"+ {duration(PASSAGE_MINUTES)} inside to the clock. "
          f"Leave {clock_time(meet_by - paths[CLOCK].minutes)}, arrive {clock_time(meet_by)}.")
    train = timetable.arrive_by(meet_by=meet_by, access_walks=jo.access_walks, exit_walks=TERMINAL.exit_walks)
    if train is None:
        print("  No scheduled subway trip reaches the clock by this deadline.")
    else:
        print(f"  Best subway trip | Enter at the {train.entrance.door}. "
              f"Leave {clock_time(train.leave_at)}, arrive {clock_time(train.arrive_at)}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meet-by", type=local_clock, default=18 * 60 + 30, help="NYC clock time")
    parser.add_argument("--rider", choices=[r.name for r in RIDERS], help="show this friend's directions")
    walks = parser.add_mutually_exclusive_group()
    walks.add_argument("--close-crossing", action="store_true",
                       help="simulate closing the west-side crossing at Lexington Ave and E 48th St")
    walks.add_argument("--valhalla", action="store_true",
                       help="use the saved Valhalla pedestrian routes for Jo’s Midtown walks")
    parser.add_argument("--feed", type=Path, default=SAMPLE_FEED, help="local MTA subway GTFS ZIP")
    parser.add_argument("--date", type=date.fromisoformat, default=SAMPLE_DATE, help="NYC service date")
    args = parser.parse_args()

    try:
        timetable = load_group_timetable(args.feed, args.date)
        if args.valhalla:
            jo_paths = load_jo_walks()
        else:
            jo_paths = midtown_streets(crossing_closed=args.close_crossing).walks_from(JO_START)
        riders = group_riders(jo_paths)
        results = plan_meetup(timetable, riders, AREAS, meet_by=args.meet_by)
    except (OSError, BadZipFile, KeyError, ValueError) as error:
        parser.exit(2, f"Could not run this comparison: {error}\n")

    print(f"{args.date} | New York | Meet by {clock_time(args.meet_by)}")
    print("Scheduled 6 and 6X trips and direct walks. Walking times are estimates. Doors are assumed open.")
    if args.valhalla:
        print("Jo’s Midtown street times use saved Valhalla routes. Map data © OpenStreetMap contributors "
              "(https://www.openstreetmap.org/copyright).")
    if args.close_crossing:
        print("Simulated closure of the west-side crossing at Lexington Ave and E 48th St.")
    print("Compare each area's longest commitment. Keep those within 5m of the best, then favor the smaller gap.")
    for result in results:
        print_area(result, results[0], args.rider, jo_paths)
        if args.valhalla and args.rider == "Jo" and result.area == TERMINAL:
            jo = next(rider for rider in riders if rider.name == "Jo")
            print_jo_options(timetable, jo, jo_paths, args.meet_by)
    if not results:
        print("No area has an on-time route for everyone.")


if __name__ == "__main__":
    main()
