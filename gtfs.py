"""Read one direction of one route from an MTA scheduled subway GTFS ZIP."""

import csv
from collections.abc import Iterator
from datetime import date
from fractions import Fraction
from io import TextIOWrapper
from itertools import pairwise
from pathlib import Path
from zipfile import ZipFile

from routing import Connection


def _rows(feed: ZipFile, name: str) -> Iterator[dict[str, str]]:
    with feed.open(name) as raw, TextIOWrapper(raw, encoding="utf-8-sig", newline="") as text:
        yield from csv.DictReader(text)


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
    """Return fixed-schedule legs, in exact minutes from the NYC service-day origin.

    Feed stop IDs identify boarding platforms. A train may continue after midnight
    as part of this date's service. This loader requires published arrival and
    departure times for each movement and rejects selected frequency-based trips.
    """
    if direction_id not in (0, 1):
        raise ValueError("GTFS direction_id must be 0 or 1.")
    with ZipFile(path) as feed:
        active = _active_services(feed, service_date)
        calls_by_trip = {
            trip["trip_id"]: []
            for trip in _rows(feed, "trips.txt")
            if trip["service_id"] in active and trip["route_id"] == route_id
            and trip["direction_id"] == str(direction_id)
        }
        if not calls_by_trip:
            return []
        if "frequencies.txt" in feed.namelist():
            for row in _rows(feed, "frequencies.txt"):
                if row["trip_id"] in calls_by_trip:
                    raise ValueError(
                        f"Cannot load a frequency-based trip as a fixed schedule: {row['trip_id']}"
                    )

        for row in _rows(feed, "stop_times.txt"):
            calls = calls_by_trip.get(row["trip_id"])
            if calls is not None:
                calls.append(row)

    connections = []
    for trip_id, calls in calls_by_trip.items():
        calls.sort(key=lambda call: int(call["stop_sequence"]))
        for previous, current in pairwise(calls):
            if int(previous["stop_sequence"]) == int(current["stop_sequence"]):
                raise ValueError(f"Duplicate stop sequence for trip {trip_id!r}.")
            connections.append(Connection(
                trip_id, previous["stop_id"], current["stop_id"],
                _service_minutes(previous["departure_time"]),
                _service_minutes(current["arrival_time"]),
                can_board=previous.get("pickup_type", "") in ("", "0"),
                can_alight=current.get("drop_off_type", "") in ("", "0"),
            ))
    return connections
