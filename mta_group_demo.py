"""Compare three friends' trips to Madison Square Park and Grand Central."""

import argparse
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from demo import print_directions
from gtfs import load_route_connections
from midtown_walks import JO_START, PASSAGE_MINUTES, TERMINAL_ENTRANCE, midtown_streets
from mta_landmarks import (
    AREAS, DOOR_LINKS, NEARBY, PLATFORM_NAMES, RIDERS, RIDER_STARTS, TERMINAL,
    group_riders, mapped_group,
)
from planner import AreaResult, MeetingArea, Rider, plan_meetup
from routing import Timetable
from service_time import Minutes, clock_time, duration, local_clock
from street_walking import StreetWalk
from valhalla_walks import load_group_walks


SAMPLE_DATE = date(2026, 12, 2)
SAMPLE_FEED = Path(__file__).parent / "samples" / "mta-6-manhattan-2026-12-02.zip"


def load_group_timetable(feed: Path, service_date: date) -> Timetable:
    connections = load_route_connections(feed, service_date=service_date, route_ids=("6", "6X"))
    if not connections:
        raise ValueError(f"The feed has no scheduled 6 or 6X trips on {service_date}.")
    return Timetable(connections, door_links=DOOR_LINKS)


def print_area(result: AreaResult, first: AreaResult) -> None:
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


def print_options(
    timetable: Timetable, rider: Rider, area: MeetingArea, paths: dict[str, StreetWalk], meet_by: Minutes,
) -> None:
    print(f"\n{rider.name}’s comparison at {area.name}")
    for door, minutes in rider.access_walks.items():
        print(f"  To the {door} | {duration(minutes)} on foot")
    direct = paths[area.meeting_point].minutes
    walk_detail = f"{duration(direct)} to the monument"
    if area == TERMINAL:
        walk_detail = (f"{duration(paths[TERMINAL_ENTRANCE].minutes)} to the E 42nd St entrance "
                       f"+ {duration(PASSAGE_MINUTES)} inside to the clock")
    print(f"  Direct walk | {walk_detail}. Leave {clock_time(meet_by - direct)}, arrive {clock_time(meet_by)}.")
    train = timetable.arrive_by(meet_by=meet_by, access_walks=rider.access_walks, exit_walks=area.exit_walks)
    if train is None:
        print("  No scheduled subway trip reaches the meeting point by this deadline.")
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
                       help="use saved Valhalla routes for all three friends’ outdoor walks")
    parser.add_argument("--feed", type=Path, default=SAMPLE_FEED, help="local MTA subway GTFS ZIP")
    parser.add_argument("--date", type=date.fromisoformat, default=SAMPLE_DATE, help="NYC service date")
    args = parser.parse_args()

    try:
        timetable = load_group_timetable(args.feed, args.date)
        if args.valhalla:
            walks_by_start = load_group_walks()
            riders, areas = mapped_group(walks_by_start)
        else:
            jo_paths = midtown_streets(crossing_closed=args.close_crossing).walks_from(JO_START)
            walks_by_start = {JO_START: jo_paths}
            riders, areas = group_riders(jo_paths), AREAS
        results = plan_meetup(timetable, riders, areas, meet_by=args.meet_by)
    except (OSError, BadZipFile, KeyError, ValueError) as error:
        parser.exit(2, f"Could not run this comparison: {error}\n")

    print(f"{args.date} | New York | Meet by {clock_time(args.meet_by)}")
    print("Scheduled 6 and 6X trips and direct walks. Walking times are estimates. Doors are assumed open.")
    if args.valhalla:
        print("All three friends’ outdoor walks use saved Valhalla routes. Map data © OpenStreetMap contributors "
              "(https://www.openstreetmap.org/copyright).")
    if args.close_crossing:
        print("Simulated closure of the west-side crossing at Lexington Ave and E 48th St.")
    print("Compare each area's longest commitment. Keep those within 5m of the best, then favor the smaller gap.")
    if len(results) == 2:
        first, second = results
        print(f"Both areas qualify. The gap is {duration(first.gap_minutes)} at {first.area.name} "
              f"and {duration(second.gap_minutes)} at {second.area.name}.")
    selected = next((rider for rider in riders if rider.name == args.rider), None)
    for result in results:
        print_area(result, results[0])
        if selected:
            trip = next(trip for trip in result.trips if trip.name == selected.name)
            paths = walks_by_start.get(RIDER_STARTS[selected.name], {})
            entrance, exit_walk = trip.journey.entrance, trip.journey.exit
            endpoint = entrance.door if entrance else result.area.meeting_point
            exit_paths = walks_by_start.get(exit_walk.door, {}) if exit_walk else {}
            print_directions(trip, result.area, PLATFORM_NAMES, paths.get(endpoint),
                             exit_paths.get(result.area.meeting_point))
            if args.valhalla:
                print_options(timetable, selected, result.area, paths, args.meet_by)
    if not results:
        print("No area has an on-time route for everyone.")


if __name__ == "__main__":
    main()
