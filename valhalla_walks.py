"""Replay three public pedestrian routes for Jo without contacting the mapping service."""

import json
import math
from fractions import Fraction
from pathlib import Path

from midtown_walks import (
    CLOCK, JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, PASSAGE_MINUTES, TERMINAL_ENTRANCE,
)
from street_walking import StreetWalk


SAMPLE = Path(__file__).parent / "samples" / "jo-valhalla-walks.json"


def jo_walks_from_responses(routes: dict) -> dict[str, StreetWalk]:
    walks = {}
    for endpoint in (LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE):
        try:
            response = routes[endpoint]
            trip = response["trip"]
            leg, = trip["legs"]
            seconds = trip["summary"]["time"]
            maneuvers = leg["maneuvers"]
            if response["id"] != endpoint or trip["status"] != 0:
                raise ValueError
            if type(seconds) not in (float, int) or not math.isfinite(seconds) or seconds <= 0:
                raise ValueError
            if not maneuvers or any(m["travel_mode"] != "pedestrian" for m in maneuvers):
                raise ValueError
            # The final maneuver is an arrival announcement. Use the named public door there.
            directions = tuple(m["instruction"] for m in maneuvers[:-1])
            if any(not isinstance(step, str) or not step.strip() for step in directions):
                raise ValueError
        except (KeyError, TypeError, ValueError) as error:
            raise ValueError(f"Invalid Valhalla walking route to {endpoint}.") from error

        minutes = Fraction(math.ceil(seconds), 60)
        walks[endpoint] = StreetWalk(minutes, (JO_START, *directions, endpoint))

    outside = walks[TERMINAL_ENTRANCE]
    walks[CLOCK] = StreetWalk(outside.minutes + PASSAGE_MINUTES, (*outside.nodes, CLOCK))
    return walks


def load_jo_walks(path: Path = SAMPLE) -> dict[str, StreetWalk]:
    with path.open(encoding="utf-8") as file:
        sample = json.load(file)
    return jo_walks_from_responses(sample["routes"])
