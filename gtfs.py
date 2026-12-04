"""Read scheduled subway journeys for selected routes from an MTA GTFS ZIP."""

import csv
from collections.abc import Collection, Iterable, Iterator
from datetime import date
from fractions import Fraction
from functools import cache
from io import TextIOWrapper
from itertools import pairwise, zip_longest
from zipfile import ZipFile

from routing import Connection


def _rows(feed: ZipFile, name: str, *, trip_ids: Collection[str] | None = None) -> Iterator[dict[str, str]]:
    with feed.open(name) as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
        if trip_ids is None:
            yield from csv.DictReader(text)
            return
        # Most stop times in the citywide feed belong to other service dates.
        # Only allocate a row dictionary for trips needed by this timetable.
        rows = csv.reader(text)
        columns = next(rows, ())
        if columns:
            trip = columns.index("trip_id")
            for row in rows:
                if len(row) > trip and row[trip] in trip_ids:
                    yield dict(zip_longest(columns, row))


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
    for row in _rows(feed, "stop_times.txt", trip_ids=calls_by_trip):
        calls_by_trip[row["trip_id"]].append((
            int(row["stop_sequence"]), row["stop_id"], row["arrival_time"], row["departure_time"],
            row.get("pickup_type", "") in ("", "0"), row.get("drop_off_type", "") in ("", "0"),
        ))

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
