"""Request a pedestrian route from Valhalla; the caller controls response lifetime."""

import json
from urllib.request import Request, urlopen

from corridor_places import Point, coordinates


SERVICE = "https://valhalla1.openstreetmap.de/route"


def fetch_pedestrian_route(
    route_id: str, start: Point, end: Point, *, via: Point | None = None, service: str = SERVICE,
) -> dict:
    locations = [dict(coordinates(start), type="break")]
    if via is not None:
        locations.append(dict(coordinates(via), type="through"))
    locations.append(dict(coordinates(end), type="break"))
    params = {
        "id": route_id,
        "locations": locations,
        "costing": "pedestrian",
        "language": "en-US",
        "units": "kilometers",
        "shape_format": "polyline6",
    }
    request = Request(service, data=json.dumps(params).encode("utf-8"), headers={
        "Content-Type": "application/json",
        "User-Agent": "FairMeet/0.1 (NYC walking routes; github.com/kiantheg/FairMeet)",
        "X-Client-Id": "FairMeet-NYC-walking-routes",
    })
    with urlopen(request, timeout=30) as response:
        return json.load(response)
