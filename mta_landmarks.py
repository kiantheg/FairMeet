"""Public example landmarks and estimated walk times for the Manhattan 6 corridor."""

from dataclasses import replace

from midtown_walks import (
    CLOCK, JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, PASSAGE_MINUTES, midtown_streets,
)
from planner import MeetingArea, Rider
from service_time import Minutes
from station_access import DoorLink
from street_walking import StreetWalk


MAYA_START = "The Public Theater, Lafayette St entrance"
LUIS_START = "The Morgan Library & Museum, Madison Ave entrance"
RIDER_STARTS = {"Maya": MAYA_START, "Luis": LUIS_START, "Jo": JO_START}

ASTOR_UPTOWN = "Astor Pl uptown kiosk on the traffic island at E 8th St"
STAIRS_33_DOWNTOWN = "NW corner stairs, E 33rd St and Park Ave"
STAIRS_33_UPTOWN = "NE corner stairs, E 33rd St and Park Ave"
PARK_DOWNTOWN = "NW corner elevator, E 23rd St and Park Ave South"
PARK_UPTOWN = "NE corner elevator, E 23rd St and Park Ave South"
TERMINAL_EXIT = "E 42nd St subway elevator by Grand Central's main entrance"

PARK = MeetingArea("Madison Square Park", "Roscoe Conkling monument",
                   {PARK_DOWNTOWN: 3, PARK_UPTOWN: 4})
TERMINAL = MeetingArea("Grand Central", CLOCK, {TERMINAL_EXIT: PASSAGE_MINUTES})
AREAS = (TERMINAL, PARK)
NEARBY = {
    PARK.name: "Shake Shack in the park or La Pizza & La Pasta at Eataly Flatiron",
    TERMINAL.name: "Veselka for pierogi or Grand Central Oyster Bar in the terminal",
}


def group_riders(jo_paths: dict[str, StreetWalk]) -> tuple[Rider, ...]:
    """Each rider starts on the sidewalk at a public landmark. Walks are minutes."""
    # The Public Theater, Lafayette Street entrance
    maya = Rider("Maya", {ASTOR_UPTOWN: 3}, {PARK.name: 21, TERMINAL.name: 46})
    # The Morgan Library & Museum, Madison Avenue entrance
    luis = Rider("Luis", {STAIRS_33_DOWNTOWN: 6, STAIRS_33_UPTOWN: 7},
                 {PARK.name: 18, TERMINAL.name: 11})
    # Jo's map covers two subway doors and the clock. The park walk is still a separate estimate.
    access = {door: jo_paths[door].minutes for door in (LEX_DOWNTOWN, LEX_ELEVATOR)
              if door in jo_paths}
    direct: dict[str, Minutes] = {PARK.name: 35}
    if CLOCK in jo_paths:
        direct[TERMINAL.name] = jo_paths[CLOCK].minutes
    return maya, luis, Rider("Jo", access, direct)


RIDERS = group_riders(midtown_streets().walks_from(JO_START))


def mapped_group(
    paths: dict[str, dict[str, StreetWalk]],
) -> tuple[tuple[Rider, ...], tuple[MeetingArea, ...]]:
    """Use each public origin's routes to its doors and to both meeting points."""
    riders = []
    for rider in RIDERS:
        walks = paths[RIDER_STARTS[rider.name]]
        access = {door: walks[door].minutes for door in rider.access_walks}
        direct = {area.name: walks[area.meeting_point].minutes for area in AREAS}
        riders.append(Rider(rider.name, access, direct))

    park_exits = {door: paths[door][PARK.meeting_point].minutes for door in PARK.exit_walks}
    return tuple(riders), (TERMINAL, replace(PARK, exit_walks=park_exits))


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

PLATFORM_NAMES = {
    "636N": "Astor Pl uptown (636N)",
    "634N": "23 St uptown (634N)",
    "634S": "23 St downtown (634S)",
    "632N": "33 St uptown (632N)",
    "632S": "33 St downtown (632S)",
    "631N": "Grand Central–42 St uptown (631N)",
    "631S": "Grand Central–42 St downtown (631S)",
    "630S": "51 St downtown (630S)",
}
