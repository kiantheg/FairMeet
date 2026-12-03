"""Read scheduled subway journeys for selected routes from an MTA GTFS ZIP."""

import csv
from collections.abc import Iterable, Iterator
from datetime import date
from fractions import Fraction
from functools import cache
from io import TextIOWrapper
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

from routing import Connection


CORRIDOR_SAMPLE = Path(__file__).parent / "samples" / "mta-6-manhattan-2026-12-02.zip"


def _rows(feed: ZipFile, name: str) -> Iterator[dict[str, str]]:
    with feed.open(name) as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
        yield from csv.DictReader(text)


@cache
def corridor_stops() -> tuple[dict[str, str], ...]:
    """The station and platform rows in the bundled Manhattan 6 corridor."""
    with ZipFile(CORRIDOR_SAMPLE) as feed:
        return tuple(_rows(feed, "stops.txt"))


def _active_services(feed: ZipFile, service_date: date) -> set[str]:
    day = service_date.strftime("%Y%m%d")
    weekdays = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
    weekday = weekdays[service_date.weekday()]
    files = feed.namelist()
    if "calendar.txt" not in files and "calendar_dates.txt" not in files:
        raise ValueError("A GTFS feed needs a service calendar or dated service exceptions.")
    services = set()
    if "calendar.txt" in files:
        for row in _rows(feed, "calendar.txt"):
            if row["start_date"] <= day <= row["end_date"] and row[weekday] == "1":
                services.add(row["service_id"])
    if "calendar_dates.txt" in files:
        for row in _rows(feed, "calendar_dates.txt"):
            if row["date"] != day:
                continue
            if row["exception_type"] == "1":
                services.add(row["service_id"])
            elif row["exception_type"] == "2":
                services.discard(row["service_id"])
            else:
                raise ValueError(f"Unknown GTFS calendar exception: {row['exception_type']!r}")
    return services


def _service_minutes(text: str) -> int | Fraction:
    """Keep service-day hours past 24 and all published seconds."""
    parts = text.split(":")
    if len(parts) != 3 or not all(part.isdecimal() for part in parts):
        raise ValueError(f"Expected a scheduled GTFS time in HH:MM:SS form, got {text!r}.")
    hours, minutes, seconds = map(int, parts)
    if minutes >= 60 or seconds >= 60:
        raise ValueError(f"Invalid GTFS time: {text!r}")
    whole_minutes = hours * 60 + minutes
    if seconds:
        return whole_minutes + Fraction(seconds, 60)
    return whole_minutes


def load_connections(
    path: str | Path, *, service_date: date, route_id: str, direction_id: int,
) -> list[Connection]:
    """Read one route in a single direction."""
    if direction_id is None:
        raise ValueError("GTFS direction_id must be 0 or 1.")
    return load_route_connections(path, service_date=service_date, route_ids=(route_id,),
                                 direction_id=direction_id)


def load_route_connections(
    path: str | Path, *, service_date: date, route_ids: Iterable[str], direction_id: int | None = None,
) -> list[Connection]:
    """Return fixed-schedule legs for the routes, in both directions by default.

    Times use exact minutes from the NYC service-day origin and can pass midnight.
    Feed stop IDs identify boarding platforms. Frequency-based trips lack the
    published times needed by this router.
    """
    if direction_id not in (None, 0, 1):
        raise ValueError("GTFS direction_id must be 0 or 1.")
    routes = {route_ids} if isinstance(route_ids, str) else set(route_ids)
    with ZipFile(path) as feed:
        active = _active_services(feed, service_date)
        trip_ids = [
            trip["trip_id"] for trip in _rows(feed, "trips.txt")
            if trip["service_id"] in active and trip["route_id"] in routes
            and (direction_id is None or trip["direction_id"] == str(direction_id))
        ]
        return scheduled_connections(feed, trip_ids)


def scheduled_connections(feed: ZipFile, trip_ids: Iterable[str]) -> list[Connection]:
    """Build one movement per consecutive pair of stops of each selected run."""
    calls_by_trip = {trip_id: [] for trip_id in trip_ids}
    if not calls_by_trip:
        return []
    if "frequencies.txt" in feed.namelist():
        for row in _rows(feed, "frequencies.txt"):
            if row["trip_id"] in calls_by_trip:
                raise ValueError(f"Cannot load a frequency-based trip as a fixed schedule: {row['trip_id']}")

    parse_time = cache(_service_minutes)
    # Store only the fields needed after sorting, even when the source contains
    # several hundred thousand stop times in arbitrary row order.
    for row in _rows(feed, "stop_times.txt"):
        calls = calls_by_trip.get(row["trip_id"])
        if calls is not None:
            calls.append((int(row["stop_sequence"]), row["stop_id"],
                          row["arrival_time"], row["departure_time"],
                          row.get("pickup_type", "") in ("", "0"), row.get("drop_off_type", "") in ("", "0")))

    connections = []
    for trip_id, calls in calls_by_trip.items():
        calls.sort()
        for previous, current in pairwise(calls):
            sequence, start, _, departs, can_board, _ = previous
            next_sequence, end, arrives, _, _, can_alight = current
            if sequence == next_sequence:
                raise ValueError(f"Duplicate stop sequence for trip {trip_id!r}.")
            connections.append(Connection(trip_id, start, end, parse_time(departs), parse_time(arrives),
                                          can_board, can_alight))
        calls.clear()
    return connections
