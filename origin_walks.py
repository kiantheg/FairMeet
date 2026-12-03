"""Live pedestrian routes from one in-memory starting point to FairMeet's corridor."""

import json
import math
from http.client import HTTPException
from os import environ
from time import sleep
from urllib.error import HTTPError

from corridor_places import (
    HOUSTON_LIFT, HUNTER_LIFT, LEX_42_LIFT, LEX_59_EAST, LEX_59_WEST,
    LEXINGTON_AT_42ND, PARK_28_LIFT, PUBLIC_PINS, UNION_15_STAIRS, Point,
)
from midtown_walks import CLOCK, LEX_ELEVATOR, TERMINAL_ENTRANCE
from mta_landmarks import AREAS, DOOR_LINKS, PARK_DOWNTOWN, PARK_UPTOWN
from station_access import DoorLink
from street_walking import StreetWalk
from valhalla_client import SERVICE, fetch_pedestrian_route
from valhalla_walks import parse_walk, walk_to_clock


# The MTA station guide identifies the street corners and directions. Additional
# interior allowances below are estimates. EL203X, EL296 and EL286 connect to
# mezzanines serving both 6 directions; EL279X serves only the downtown side.
# https://www.mta.info/accessibility/stations
# https://data.ny.gov/d/94fv-bak7
TYPED_DOOR_LINKS = (
    *DOOR_LINKS,
    DoorLink(HOUSTON_LIFT, "637N", entry_minutes=5),
    DoorLink(HOUSTON_LIFT, "637S", entry_minutes=3),
    # E 15th St enters above the uptown platform, with a passage over the tracks.
    # https://www.nyc.gov/assets/planning/download/pdf/about/cpc/850001.pdf#page=4
    DoorLink(UNION_15_STAIRS, "635N", entry_minutes=3),
    DoorLink(UNION_15_STAIRS, "635S", entry_minutes=4),
    DoorLink(PARK_DOWNTOWN, "634S", entry_minutes=2),
    DoorLink(PARK_UPTOWN, "634N", entry_minutes=2),
    DoorLink(PARK_28_LIFT, "633S", entry_minutes=2),
    DoorLink(LEX_42_LIFT, "631S", entry_minutes=4),
    DoorLink(LEX_42_LIFT, "631N", entry_minutes=4),
    DoorLink(LEX_ELEVATOR, "630N", entry_minutes=4),
    # At E 59th St, east fare control opens onto the uptown local, west onto downtown.
    # https://www.bers.nyc.gov/assets/planning/download/pdf/applicants/env-review/gem/12_feis.pdf#page=163
    DoorLink(LEX_59_WEST, "629S", entry_minutes=2),
    DoorLink(LEX_59_EAST, "629N", entry_minutes=2),
    DoorLink(HUNTER_LIFT, "628N", entry_minutes=4),
    DoorLink(HUNTER_LIFT, "628S", entry_minutes=4),
)

ENTRANCE_PINS = {link.door: PUBLIC_PINS[link.door] for link in TYPED_DOOR_LINKS
                 if link.entry_minutes is not None}
_START = "Your starting point"


def _meters(a: Point, b: Point) -> float:
    """Local straight-line distance for screening Manhattan entrances."""
    east = math.radians(a[1] - b[1]) * math.cos(math.radians((a[0] + b[0]) / 2))
    return 6_371_000 * math.hypot(math.radians(a[0] - b[0]), east)


def candidate_doors(point: Point) -> list[str]:
    """Use up to two nearby doors in each direction. Transit timing chooses among them."""
    distances = {door: _meters(point, pin) for door, pin in ENTRANCE_PINS.items()}
    nearby = set()
    for direction in ("N", "S"):
        doors = {link.door for link in TYPED_DOOR_LINKS
                 if link.entry_minutes is not None and link.platform.endswith(direction)
                 and distances[link.door] <= 1500}
        nearby.update(sorted(doors, key=lambda door: (distances[door], door))[:2])
    if not nearby:
        raise ValueError("Choose a start within 1.5 km of a modeled entrance on the Manhattan 6 corridor.")
    return sorted(nearby, key=lambda door: (distances[door], door))


def _fetch_walk(point: Point, endpoint: str, *, via: Point | None = None) -> dict | None:
    """Only explicit no-path responses may remove an individual option."""
    try:
        return fetch_pedestrian_route(
            endpoint, point, PUBLIC_PINS[endpoint],
            via=via, service=environ.get("FAIRMEET_VALHALLA_URL", SERVICE),
        )
    except HTTPError as error:
        with error:
            if error.code in (400, 404):
                try:
                    details = json.load(error)
                except (ValueError, OSError, HTTPException):
                    details = {}
                if isinstance(details, dict) and details.get("error_code") in (170, 171, 441, 442):
                    return None
    except (OSError, HTTPException, ValueError):
        pass
    raise ValueError("The walking service could not complete the route lookup. Please try again.") from None


def _enters_building(route: dict) -> bool:
    # A terminal shortcut can exit the building at the street pin after passing
    # the clock. We want the outdoor approach plus the indoor allowance once.
    leg = route["trip"]["legs"][0]
    for maneuver in leg["maneuvers"][:-1]:
        instruction = maneuver["instruction"].casefold()
        # Valhalla types 42–44 mean building entrance, building exit and level change.
        if maneuver.get("type") in (42, 43, 44) or "passage" in instruction or "to level" in instruction:
            return True
    return False


def build_origin_walks(point: Point) -> dict[str, StreetWalk]:
    """Look up this start's walk options without saving a response or the start."""
    walks = {}
    direct = [TERMINAL_ENTRANCE if area.meeting_point == CLOCK else area.meeting_point
              for area in AREAS]
    for endpoint in dict.fromkeys([*candidate_doors(point), *direct]):
        if point == PUBLIC_PINS[endpoint]:
            walks[endpoint] = StreetWalk(0, (_START, endpoint))
            continue
        # The shared public service requests at most one request per second.
        sleep(1)
        route = _fetch_walk(point, endpoint)
        if route is None:
            continue
        # Nearby points can snap to the same sidewalk node. When Valhalla reports
        # zero seconds for that route, keep its answer; station time is added later.
        walk = parse_walk(route, _START, endpoint, expected_id=endpoint,
                          allow_zero=_meters(point, PUBLIC_PINS[endpoint]) <= 10)
        if endpoint == TERMINAL_ENTRANCE and _enters_building(route):
            sleep(1)
            route = _fetch_walk(point, endpoint, via=LEXINGTON_AT_42ND)
            if route is None:
                continue
            walk = parse_walk(route, _START, endpoint, expected_id=endpoint)
            if _enters_building(route):
                continue
        walks[endpoint] = walk

    if TERMINAL_ENTRANCE in walks:
        walks[CLOCK] = walk_to_clock(walks[TERMINAL_ENTRANCE])
    return walks
