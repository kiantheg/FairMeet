"""Public landmarks and paths from station doors to platforms on the Manhattan 6 corridor."""

from collections.abc import Iterable
from dataclasses import replace
from datetime import date
from pathlib import Path

from gtfs import corridor_stops, load_route_connections
from planner import MeetingArea, Rider
from routing import Timetable
from station_access import DoorLink
from street_walking import StreetWalk


SAMPLE_DATE = date(2026, 12, 2)
MAYA_START = "The Public Theater, Lafayette St entrance"
LUIS_START = "The Morgan Library & Museum, Madison Ave entrance"
JO_START = "St. Bart's, Park Avenue steps"
RIDER_STARTS = {"Maya": MAYA_START, "Luis": LUIS_START, "Jo": JO_START}

ASTOR_UPTOWN = "Astor Pl uptown kiosk on the traffic island at E 8th St"
STAIRS_33_DOWNTOWN = "NW corner stairs, E 33rd St and Park Ave"
STAIRS_33_UPTOWN = "NE corner stairs, E 33rd St and Park Ave"
LEX_DOWNTOWN = "NW corner stairs, E 51st St and Lexington Ave"
LEX_ELEVATOR = "NE corner elevator, E 52nd St and Lexington Ave"
PARK_DOWNTOWN = "NW corner elevator, E 23rd St and Park Ave South"
PARK_UPTOWN = "NE corner elevator, E 23rd St and Park Ave South"
TERMINAL_EXIT = "E 42nd St subway elevator by Grand Central's main entrance"
TERMINAL_ENTRANCE = "Grand Central Terminal, E 42nd St entrance"
CLOCK = "Information booth clock, Main Concourse"
PASSAGE_MINUTES = 2

PARK = MeetingArea("Madison Square Park", "Roscoe Conkling monument", {})
TERMINAL = MeetingArea("Grand Central", CLOCK, {TERMINAL_EXIT: PASSAGE_MINUTES})
AREAS = (TERMINAL, PARK)
# Each street exit can have a saved walk to one or more public meeting points.
PUBLIC_EXIT_WALKS = {
    PARK_DOWNTOWN: (PARK.meeting_point,),
    PARK_UPTOWN: (PARK.meeting_point,),
}
NEARBY = {
    PARK.name: "Shake Shack in the park or La Pizza & La Pasta at Eataly Flatiron",
    TERMINAL.name: "Veselka for pierogi or Grand Central Oyster Bar in the terminal",
}


def mapped_rider(name: str, walks: dict[str, StreetWalk], doors: Iterable[str]) -> Rider:
    access = {door: walks[door].minutes for door in doors if door in walks}
    direct = {area.name: walks[area.meeting_point].minutes for area in AREAS if area.meeting_point in walks}
    return Rider(name, access, direct)


def mapped_areas(paths: dict[str, dict[str, StreetWalk]]) -> tuple[MeetingArea, ...]:
    """Add each area's saved outdoor walks to its known indoor exits."""
    areas = []
    for area in AREAS:
        walks = {door: paths[door][area.meeting_point].minutes for door, points in PUBLIC_EXIT_WALKS.items()
                 if area.meeting_point in points}
        areas.append(replace(area, exit_walks={**area.exit_walks, **walks}))
    return tuple(areas)


def mapped_group(
    paths: dict[str, dict[str, StreetWalk]],
) -> tuple[tuple[Rider, ...], tuple[MeetingArea, ...]]:
    doors = tuple(link.door for link in DOOR_LINKS if link.entry_minutes is not None)
    riders = tuple(mapped_rider(name, paths[start], doors) for name, start in RIDER_STARTS.items())
    return riders, mapped_areas(paths)


# Each link is directional. Station time is separate from the walk to the door.
DOOR_LINKS = (
    DoorLink(ASTOR_UPTOWN, "636N", entry_minutes=2),
    DoorLink(STAIRS_33_DOWNTOWN, "632S", entry_minutes=2),
    DoorLink(STAIRS_33_UPTOWN, "632N", entry_minutes=2),
    DoorLink(LEX_DOWNTOWN, "630S", entry_minutes=2),
    DoorLink(LEX_ELEVATOR, "630S", entry_minutes=4),
    DoorLink(PARK_DOWNTOWN, "634S", exit_minutes=2),
    DoorLink(PARK_UPTOWN, "634N", exit_minutes=2),
    DoorLink(TERMINAL_EXIT, "631N", exit_minutes=4),
    DoorLink(TERMINAL_EXIT, "631S", exit_minutes=4),
)


def load_group_timetable(
    feed: Path, service_date: date, *, door_links: Iterable[DoorLink] = DOOR_LINKS,
) -> Timetable:
    connections = load_route_connections(feed, service_date=service_date, route_ids=("6", "6X"))
    if not connections:
        raise ValueError(f"The feed has no scheduled 6 or 6X trips on {service_date}.")
    return Timetable(connections, door_links=door_links)


def _platform_names() -> dict[str, str]:
    names = {}
    for stop in corridor_stops():
        if stop["parent_station"]:
            platform = stop["stop_id"]
            direction = "uptown" if platform.endswith("N") else "downtown"
            names[platform] = f"{stop['stop_name']} {direction} ({platform})"
    return names


PLATFORM_NAMES = _platform_names()
