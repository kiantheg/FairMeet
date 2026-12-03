"""Connect the subway and Staten Island Railway using NYC DOT's published sailings."""

from datetime import date
from pathlib import Path
from zipfile import ZipFile

from gtfs import _active_services, _rows, scheduled_connections
from routing import Connection


FEED = Path(__file__).with_name("data") / "staten-island-ferry.zip"
# Sidewalk approaches to the passenger buildings. The GTFS points locate the slips.
TERMINALS = {
    "stgeorge": ("St. George Ferry Terminal", (40.64356, -74.07463)),
    "whitehall": ("Whitehall Ferry Terminal", (40.70173, -74.01292)),
}


def sailings(service_date: date) -> list[Connection]:
    with ZipFile(FEED) as feed:
        active = _active_services(feed, service_date)
        return scheduled_connections(feed, (
            row["trip_id"] for row in _rows(feed, "trips.txt") if row["service_id"] in active
        ))


def terminal_transfers(platforms: dict[str, tuple[str, ...]]) -> dict[tuple[str, str], int]:
    # Estimated platform-to-terminal time includes walking to the boarding area.
    walks = {}
    for terminal, station, minutes in (("stgeorge", "S31", 8), ("whitehall", "142", 8), ("whitehall", "R27", 10)):
        for platform in platforms.get(station, ()):
            walks[platform, terminal] = walks[terminal, platform] = minutes
    return walks
