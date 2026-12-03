"""Compare three friends' trips to Madison Square Park and Grand Central."""

import argparse
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from zipfile import BadZipFile

from demo import print_directions
from gtfs import CORRIDOR_SAMPLE as SAMPLE_FEED, load_route_connections
from midtown_walks import JO_START, PASSAGE_MINUTES, TERMINAL_ENTRANCE, midtown_streets
from mta_landmarks import (
    AREAS, DOOR_LINKS, NEARBY, PLATFORM_NAMES, RIDERS, RIDER_STARTS, TERMINAL,
    group_riders, mapped_group,
)
from origin_walks import TYPED_DOOR_LINKS
from planner import AreaResult, MeetingArea, Rider, plan_meetup
from routing import Timetable
from service_time import Minutes, clock_time, duration, local_clock
from station_access import DoorLink
from street_walking import StreetWalk
from typed_meetup import group_from_origins
from valhalla_walks import load_group_walks


SAMPLE_DATE = date(2026, 12, 2)


def load_group_timetable(
    feed: Path, service_date: date, *, door_links: Iterable[DoorLink] = DOOR_LINKS,
) -> Timetable:
    connections = load_route_connections(feed, service_date=service_date, route_ids=("6", "6X"))
    if not connections:
        raise ValueError(f"The feed has no scheduled 6 or 6X trips on {service_date}.")
    return Timetable(connections, door_links=door_links)


def print_area(result: AreaResult, first: AreaResult) -> None:
    area = result.area
    first_pick = result.area == first.area
    label = "First pick" if first_pick else "Alternative"
    print(f"\n{label} | {area.name} | {area.meeting_point}")
    print(f"Dinner nearby | {NEARBY[area.name]}.")
    print(f"{'Friend':<8} {'Leave':<12} {'Arrive':<12} {'Travel':<9} {'Early':<9} {'Commitment':<11} Route")
    for trip in result.trips:
        journey = trip.journey
        via = "Walk"
        if journey.legs:
            via = "Uptown 6" if journey.legs[0].from_stop.endswith("N") else "Downtown 6"
        print(f"{trip.name:<8} {clock_time(journey.leave_at):<12} {clock_time(journey.arrive_at):<12} "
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
    for door, minutes in sorted(rider.access_walks.items(), key=lambda item: item[1]):
        print(f"  To the {door} | {duration(minutes)} on foot")
    if area.meeting_point in paths:
        direct = paths[area.meeting_point].minutes
        walk_detail = f"{duration(direct)} to {area.meeting_point}"
        if area == TERMINAL:
            walk_detail = (f"{duration(paths[TERMINAL_ENTRANCE].minutes)} to the E 42nd St entrance "
                           f"+ {duration(PASSAGE_MINUTES)} inside to the clock")
        print(f"  Direct walk | {walk_detail}. Leave {clock_time(meet_by - direct)}, arrive {clock_time(meet_by)}.")
    else:
        print("  No direct walking route was found.")
    train = timetable.arrive_by(meet_by=meet_by, access_walks=rider.access_walks, exit_walks=area.exit_walks)
    if train is None:
        print("  No scheduled subway trip reaches the meeting point by this deadline.")
    else:
        print(f"  Best subway trip | Enter at the {train.entrance.door}. "
              f"Leave {clock_time(train.leave_at)}, arrive {clock_time(train.arrive_at)}.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--meet-by", type=local_clock, help="NYC clock time (demo default 18:30)")
    parser.add_argument("--rider", help="show personal directions for Maya, Luis or Jo, or 1–3 with --origins")
    walks = parser.add_mutually_exclusive_group()
    walks.add_argument("--close-crossing", action="store_true",
                       help="simulate closing the west-side crossing at Lexington Ave and E 48th St")
    walks.add_argument("--valhalla", action="store_true",
                       help="use saved Valhalla routes for all three friends’ outdoor walks")
    walks.add_argument("--origins", action="store_true",
                       help="enter three NYC starting locations and request pedestrian routes online")
    parser.add_argument("--feed", type=Path, default=SAMPLE_FEED, help="local MTA subway GTFS ZIP")
    parser.add_argument("--date", type=date.fromisoformat, default=SAMPLE_DATE, help="NYC service date")
    args = parser.parse_args()

    choices = ("1", "2", "3") if args.origins else tuple(r.name for r in RIDERS)
    if args.rider is not None and args.rider not in choices:
        parser.error(f"Choose a rider from {', '.join(choices)}.")
    try:
        links = TYPED_DOOR_LINKS if args.origins else DOOR_LINKS
        timetable = load_group_timetable(args.feed, args.date, door_links=links)
        if args.origins:
            print(f"Manhattan 6 corridor | Scheduled service for {args.date} | New York time")
            print("Enter an address, station, or landmark. Lookup can send the text to NYC GeoSearch "
                  "and walking requests send coordinates to Valhalla. FairMeet keeps entries in memory.")
            queries = [input(f"Friend {n} starting location: ") for n in range(1, 4)]
            if args.meet_by is None:
                args.meet_by = local_clock(input("Meet by (e.g. 18:30): ").strip())
            riders, areas, walks_by_start = group_from_origins(queries)
        elif args.valhalla:
            walks_by_start = load_group_walks()
            riders, areas = mapped_group(walks_by_start)
        else:
            jo_paths = midtown_streets(crossing_closed=args.close_crossing).walks_from(JO_START)
            walks_by_start = {JO_START: jo_paths}
            riders, areas = group_riders(jo_paths), AREAS
        if args.meet_by is None:
            args.meet_by = 18 * 60 + 30
        results = plan_meetup(timetable, riders, areas, meet_by=args.meet_by)
    except EOFError:
        parser.exit(2, "Input ended before the meetup was complete.\n")
    except (OSError, BadZipFile, KeyError, ValueError, argparse.ArgumentTypeError) as error:
        parser.exit(2, f"Could not run this comparison: {error}\n")

    print(f"{args.date} | New York | Meet by {clock_time(args.meet_by)}")
    print("Scheduled 6 and 6X trips and direct walks. Walking times are estimates. Doors are assumed open.")
    if args.valhalla or args.origins:
        print("Outdoor walking estimates from Valhalla. Map data © OpenStreetMap contributors "
              "(https://www.openstreetmap.org/copyright).")
    if args.close_crossing:
        print("Simulated closure of the west-side crossing at Lexington Ave and E 48th St.")
    print("Compare each area's longest commitment. Keep those within 5m of the best, then favor the smaller gap.")
    if len(results) == 2:
        first, second = results
        print(f"Both areas qualify. The gap is {duration(first.gap_minutes)} at {first.area.name} "
              f"and {duration(second.gap_minutes)} at {second.area.name}.")
    selected = riders[choices.index(args.rider)] if args.rider else None
    for result in results:
        print_area(result, results[0])
        if selected:
            trip = next(trip for trip in result.trips if trip.name == selected.name)
            paths = walks_by_start.get(RIDER_STARTS.get(selected.name, selected.name), {})
            entrance, exit_walk = trip.journey.entrance, trip.journey.exit
            endpoint = entrance.door if entrance else result.area.meeting_point
            exit_paths = walks_by_start.get(exit_walk.door, {}) if exit_walk else {}
            print_directions(trip, result.area, PLATFORM_NAMES, paths.get(endpoint),
                             exit_paths.get(result.area.meeting_point))
            if args.valhalla or args.origins:
                print_options(timetable, selected, result.area, paths, args.meet_by)
    if not results:
        print("No area has an on-time route for everyone.")


if __name__ == "__main__":
    main()
