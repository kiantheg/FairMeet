"""Public example landmarks and estimated walk times for the Manhattan 6 corridor."""

from planner import MeetingArea, Rider
from station_access import DoorLink


ASTOR_UPTOWN = "Astor Pl uptown kiosk on the traffic island at E 8th St"
STAIRS_33_DOWNTOWN = "NW corner stairs, E 33rd St and Park Ave"
STAIRS_33_UPTOWN = "NE corner stairs, E 33rd St and Park Ave"
LEX_DOWNTOWN = "NW corner stairs, E 51st St and Lexington Ave"
LEX_ELEVATOR = "NE corner elevator, E 52nd St and Lexington Ave"
PARK_DOWNTOWN = "NW corner elevator, E 23rd St and Park Ave South"
PARK_UPTOWN = "NE corner elevator, E 23rd St and Park Ave South"
TERMINAL_EXIT = "E 42nd St subway elevator by Grand Central's main entrance"

PARK = MeetingArea("Madison Square Park", "Roscoe Conkling monument",
                   {PARK_DOWNTOWN: 3, PARK_UPTOWN: 4})
TERMINAL = MeetingArea("Grand Central", "Information booth clock, Main Concourse",
                       {TERMINAL_EXIT: 2})
AREAS = (TERMINAL, PARK)
NEARBY = {
    PARK.name: "Shake Shack in the park or La Pizza & La Pasta at Eataly Flatiron",
    TERMINAL.name: "Veselka for pierogi or Grand Central Oyster Bar in the terminal",
}

# Each entry starts on the sidewalk at a public landmark. Walks are minutes.
RIDERS = (
    # The Public Theater, Lafayette Street entrance
    Rider("Maya", {ASTOR_UPTOWN: 3}, {PARK.name: 21, TERMINAL.name: 46}),
    # The Morgan Library & Museum, Madison Avenue entrance
    Rider("Luis", {STAIRS_33_DOWNTOWN: 6, STAIRS_33_UPTOWN: 7}, {PARK.name: 18, TERMINAL.name: 11}),
    # St. Bartholomew's Church, Park Avenue steps
    Rider("Jo", {LEX_DOWNTOWN: 3, LEX_ELEVATOR: 5}, {PARK.name: 35, TERMINAL.name: 14}),
)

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
