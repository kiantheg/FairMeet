"""Refresh the remaining public walks with python3 -m samples.fetch_group_walks."""

from datetime import datetime, timezone
from time import sleep

from corridor_places import PUBLIC_PINS, coordinates
from midtown_walks import JO_START, TERMINAL_ENTRANCE
from mta_landmarks import (
    ASTOR_UPTOWN, LUIS_START, MAYA_START, PARK, PARK_DOWNTOWN, PARK_UPTOWN,
    STAIRS_33_DOWNTOWN, STAIRS_33_UPTOWN,
)
from samples.fetch_jo_walks import write_sample
from valhalla_client import SERVICE, fetch_pedestrian_route
from valhalla_walks import GROUP_ENDPOINTS, GROUP_SAMPLE, parse_walk


PIN_SOURCES = {
    MAYA_START: "https://www.openstreetmap.org/way/610834135",
    LUIS_START: "https://www.openstreetmap.org/way/1111534178",
    JO_START: "https://www.openstreetmap.org/way/1111970561",
    TERMINAL_ENTRANCE: "https://www.openstreetmap.org/node/3842788780",
    PARK.meeting_point: "https://www.openstreetmap.org/node/10179045535",
    ASTOR_UPTOWN: "https://data.ny.gov/resource/i9wp-a4ja.csv?gtfs_stop_id=636",
    STAIRS_33_DOWNTOWN: "https://data.ny.gov/resource/i9wp-a4ja.csv?gtfs_stop_id=632",
    STAIRS_33_UPTOWN: "https://data.ny.gov/resource/i9wp-a4ja.csv?gtfs_stop_id=632",
    PARK_DOWNTOWN: "https://data.ny.gov/resource/i9wp-a4ja.csv?gtfs_stop_id=634",
    PARK_UPTOWN: "https://data.ny.gov/resource/i9wp-a4ja.csv?gtfs_stop_id=634",
}


def refresh() -> None:
    routes = {}
    for origin, endpoints in GROUP_ENDPOINTS.items():
        for endpoint in endpoints:
            if routes:
                sleep(1.1)
            route_id = f"{origin} -> {endpoint}"
            response = fetch_pedestrian_route(route_id, PUBLIC_PINS[origin], PUBLIC_PINS[endpoint])
            parse_walk(response, origin, endpoint, expected_id=route_id)
            routes.setdefault(origin, {})[endpoint] = response
    write_sample(GROUP_SAMPLE, {
        "captured_at_utc": datetime.now(timezone.utc).isoformat(),
        "service": SERVICE,
        "costing": "pedestrian",
        "attribution": "© OpenStreetMap contributors, https://www.openstreetmap.org/copyright",
        "public_pins": {name: coordinates(PUBLIC_PINS[name]) for name in PIN_SOURCES},
        "pin_sources": PIN_SOURCES,
        "routes": routes,
    })


if __name__ == "__main__":
    refresh()
