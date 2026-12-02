"""Rebuild the group demo sample with python3 -m samples.extract_manhattan SOURCE.zip."""

import argparse
import csv
from datetime import date
from hashlib import sha256
from io import StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from gtfs import _active_services, _rows


SERVICE_DATE = date(2026, 12, 2)
SOURCE_SHA256 = "6eea75a67bcb6016820068e3c0ee5f729fcbc60602f95048fa285b69632d08cd"
SAMPLE = Path(__file__).with_name("mta-6-manhattan-2026-12-02.zip")
ROUTES = {"6", "6X"}
# The ten consecutive station IDs from 68 St-Hunter College to Bleecker St.
STATIONS = {str(station) for station in range(628, 638)}


def write_table(archive, filename, rows):
    text = StringIO(newline="")
    table = csv.DictWriter(text, fieldnames=rows[0].keys(), lineterminator="\n")
    table.writeheader()
    table.writerows(rows)
    entry = ZipInfo(filename, (2026, 12, 2, 0, 0, 0))
    archive.writestr(entry, text.getvalue(), compress_type=ZIP_DEFLATED)


def corridor_calls(feed, trips, stop_ids):
    calls_by_trip = {trip_id: [] for trip_id in trips}
    for call in _rows(feed, "stop_times.txt"):
        if call["trip_id"] in trips:
            calls_by_trip[call["trip_id"]].append(call)
    for calls in calls_by_trip.values():
        calls.sort(key=lambda call: int(call["stop_sequence"]))
        inside = [i for i, call in enumerate(calls) if call["stop_id"] in stop_ids]
        if len(inside) < 2:
            continue
        if inside[-1] - inside[0] + 1 != len(inside):
            raise ValueError(f"Trip leaves and re-enters corridor: {calls[0]['trip_id']}")
        yield from calls[inside[0]:inside[-1] + 1]


def extract(source):
    if sha256(source.read_bytes()).hexdigest() != SOURCE_SHA256:
        raise ValueError("Rebuilding this snapshot requires the original December 2 MTA archive.")

    with ZipFile(source) as feed:
        active = _active_services(feed, SERVICE_DATE)
        trips = {
            row["trip_id"]: row for row in _rows(feed, "trips.txt")
            if row["route_id"] in ROUTES and row["service_id"] in active
        }
        stops = [
            row for row in _rows(feed, "stops.txt")
            if row["stop_id"] in STATIONS or row["parent_station"] in STATIONS
        ]
        stop_ids = {row["stop_id"] for row in stops}
        calls = list(corridor_calls(feed, trips, stop_ids))
        kept_ids = {row["trip_id"] for row in calls}
        kept_trips = [trip for trip_id, trip in trips.items() if trip_id in kept_ids]
        for trip in kept_trips:
            del trip["shape_id"]  # The routing sample omits the optional track geometry.
        services = sorted({row["service_id"] for row in kept_trips})
        day = SERVICE_DATE.strftime("%Y%m%d")
        with ZipFile(SAMPLE, "w") as sample:
            write_table(sample, "agency.txt", list(_rows(feed, "agency.txt")))
            routes = [row for row in _rows(feed, "routes.txt") if row["route_id"] in ROUTES]
            write_table(sample, "routes.txt", routes)
            write_table(sample, "stops.txt", stops)
            write_table(sample, "calendar_dates.txt", [
                {"service_id": service, "date": day, "exception_type": "1"} for service in services
            ])
            write_table(sample, "trips.txt", kept_trips)
            write_table(sample, "stop_times.txt", calls)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Original supplemented subway GTFS ZIP")
    extract(parser.parse_args().source)
