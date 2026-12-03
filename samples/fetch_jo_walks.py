"""Refresh the three public-landmark routes with python3 -m samples.fetch_jo_walks."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep

from corridor_places import LEXINGTON_AT_42ND, PUBLIC_PINS, coordinates
from midtown_walks import JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE
from valhalla_client import SERVICE, fetch_pedestrian_route
from valhalla_walks import SAMPLE, jo_walks_from_responses


def fetch_route(endpoint: str) -> dict:
    via = LEXINGTON_AT_42ND if endpoint == TERMINAL_ENTRANCE else None
    return fetch_pedestrian_route(endpoint, PUBLIC_PINS[JO_START], PUBLIC_PINS[endpoint], via=via)


def write_sample(path: Path, sample: dict) -> None:
    output = NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            json.dump(sample, output, ensure_ascii=False, indent=2)
            output.write("\n")
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def refresh() -> None:
    routes = {}
    for endpoint in (LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE):
        if routes:
            sleep(1.1)
        routes[endpoint] = fetch_route(endpoint)
    jo_walks_from_responses(routes)
    sample = {
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "service": SERVICE,
        "costing": "pedestrian",
        "attribution": "© OpenStreetMap contributors, https://www.openstreetmap.org/copyright",
        "public_origin": JO_START,
        "public_pins": {name: coordinates(PUBLIC_PINS[name]) for name in (JO_START, *routes)},
        "terminal_approach": {"name": "NW sidewalk, Lexington Ave and E 42nd St", **coordinates(LEXINGTON_AT_42ND)},
        "routes": routes,
    }
    write_sample(SAMPLE, sample)


if __name__ == "__main__":
    refresh()
