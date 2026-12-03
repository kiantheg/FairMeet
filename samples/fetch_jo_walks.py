"""Refresh the three public-landmark routes with python3 -m samples.fetch_jo_walks."""

import json
from datetime import datetime, timezone
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import sleep
from urllib.request import Request, urlopen

from midtown_walks import JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE
from valhalla_walks import SAMPLE, jo_walks_from_responses


SERVICE = "https://valhalla1.openstreetmap.de/route"
PUBLIC_PINS = {
    JO_START: {"lat": 40.75750, "lon": -73.97348},
    LEX_DOWNTOWN: {"lat": 40.7573205, "lon": -73.9721689},
    LEX_ELEVATOR: {"lat": 40.7577676, "lon": -73.9711456},
    TERMINAL_ENTRANCE: {"lat": 40.7522481, "lon": -73.9775815},
}
# The outdoor approach follows E 42nd St from Lexington. An unconstrained
# route can enter Northeast Passage and walk through the terminal to this door.
LEXINGTON_AT_42ND = {"lat": 40.7515817, "lon": -73.9760860}


def fetch_pedestrian_route(route_id: str, start: dict, end: dict, *, via: dict | None = None) -> dict:
    locations = [dict(start, type="break")]
    if via is not None:
        locations.append(dict(via, type="through"))
    locations.append(dict(end, type="break"))
    params = {
        "id": route_id,
        "locations": locations,
        "costing": "pedestrian",
        "language": "en-US",
        "units": "kilometers",
        "shape_format": "polyline6",
    }
    request = Request(SERVICE, data=json.dumps(params).encode("utf-8"), headers={
        "Content-Type": "application/json",
        "User-Agent": "FairMeet/0.1 (NYC public landmark demo; github.com/kiantheg/FairMeet)",
        "X-Client-Id": "FairMeet-public-landmark-demo",
    })
    with urlopen(request, timeout=30) as response:
        return json.load(response)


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
        "public_pins": PUBLIC_PINS,
        "terminal_approach": {"name": "NW sidewalk, Lexington Ave and E 42nd St", **LEXINGTON_AT_42ND},
        "routes": routes,
    }
    write_sample(SAMPLE, sample)


if __name__ == "__main__":
    refresh()
