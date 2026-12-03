"""Replay the group's public pedestrian routes without contacting the mapping service."""

import json
import math
from collections.abc import Iterable
from fractions import Fraction
from pathlib import Path

from midtown_walks import (
    CLOCK, JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, PASSAGE_MINUTES, TERMINAL_ENTRANCE,
)
from mta_landmarks import (
    AREAS, ASTOR_UPTOWN, LUIS_START, MAYA_START, PARK, PARK_DOWNTOWN, PARK_UPTOWN,
    STAIRS_33_DOWNTOWN, STAIRS_33_UPTOWN,
)
from street_walking import StreetWalk


SAMPLE = Path(__file__).parent / "samples" / "jo-valhalla-walks.json"
GROUP_SAMPLE = SAMPLE.with_name("group-valhalla-walks.json")
GROUP_ENDPOINTS = {
    MAYA_START: (ASTOR_UPTOWN, PARK.meeting_point, TERMINAL_ENTRANCE),
    LUIS_START: (STAIRS_33_DOWNTOWN, STAIRS_33_UPTOWN, PARK.meeting_point, TERMINAL_ENTRANCE),
    JO_START: (PARK.meeting_point,),
    PARK_DOWNTOWN: (PARK.meeting_point,),
    PARK_UPTOWN: (PARK.meeting_point,),
}


def parse_walk(
    response: dict, origin: str, endpoint: str, *, expected_id: str, allow_zero: bool = False,
) -> StreetWalk:
    """Validate the returned trip and round its street time up to a whole second."""
    try:
        trip = response["trip"]
        leg, = trip["legs"]
        seconds = trip["summary"]["time"]
        maneuvers = leg["maneuvers"]
        if response["id"] != expected_id or trip["status"] != 0:
            raise ValueError
        if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds < 0:
            raise ValueError
        if seconds == 0 and not allow_zero:
            raise ValueError
        if (not maneuvers and seconds != 0) or any(m["travel_mode"] != "pedestrian" for m in maneuvers):
            raise ValueError
        # The final maneuver is an arrival announcement. Use the named endpoint there.
        directions = tuple(m["instruction"] for m in maneuvers[:-1])
        if any(not isinstance(step, str) or not step.strip() for step in directions):
            raise ValueError
    except (KeyError, TypeError, ValueError) as error:
        raise ValueError(f"Invalid Valhalla walking route from {origin} to {endpoint}.") from error

    return StreetWalk(Fraction(math.ceil(seconds), 60), (origin, *directions, endpoint))


def walk_to_clock(outside: StreetWalk) -> StreetWalk:
    return StreetWalk(outside.minutes + PASSAGE_MINUTES, (*outside.nodes, CLOCK))


def jo_walks_from_responses(routes: dict) -> dict[str, StreetWalk]:
    walks = {end: parse_walk(routes.get(end), JO_START, end, expected_id=end)
             for end in (LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE)}
    walks[CLOCK] = walk_to_clock(walks[TERMINAL_ENTRANCE])
    return walks


def _read_routes(path: Path) -> dict:
    with path.open(encoding="utf-8") as file:
        sample = json.load(file)
    if not isinstance(sample, dict) or not isinstance(sample.get("routes"), dict):
        raise ValueError(f"Missing Valhalla routes in {path.name}.")
    return sample["routes"]


def load_jo_walks(path: Path = SAMPLE) -> dict[str, StreetWalk]:
    return jo_walks_from_responses(_read_routes(path))


def load_exit_walks() -> dict[str, dict[str, StreetWalk]]:
    exits = {door for area in AREAS for door in area.exit_walks if door in GROUP_ENDPOINTS}
    return load_group_walks(origins=exits)


def load_group_walks(
    path: Path = GROUP_SAMPLE, jo_path: Path = SAMPLE, *, origins: Iterable[str] = GROUP_ENDPOINTS,
) -> dict[str, dict[str, StreetWalk]]:
    """Index each mapped walk by its starting landmark or exit, then its destination."""
    routes = _read_routes(path)
    walks_by_origin = {}
    for origin in origins:
        endpoints = GROUP_ENDPOINTS[origin]
        responses = routes.get(origin)
        if not isinstance(responses, dict):
            raise ValueError(f"Missing Valhalla routes from {origin}.")
        paths = load_jo_walks(jo_path) if origin == JO_START else {}
        for endpoint in endpoints:
            paths[endpoint] = parse_walk(responses.get(endpoint), origin, endpoint,
                                         expected_id=f"{origin} -> {endpoint}")
        if TERMINAL_ENTRANCE in endpoints:
            paths[CLOCK] = walk_to_clock(paths[TERMINAL_ENTRANCE])
        walks_by_origin[origin] = paths
    return walks_by_origin
