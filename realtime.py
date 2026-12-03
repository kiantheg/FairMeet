"""Match live MTA predictions by route, run and service date on a shared clock."""

import re
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import date, datetime
from fractions import Fraction
from functools import lru_cache
from http.client import HTTPException
from time import time
from typing import TYPE_CHECKING
from urllib.request import urlopen
from zoneinfo import ZoneInfo

from service_time import Minutes

if TYPE_CHECKING:
    from google.transit.gtfs_realtime_pb2 import TripUpdate


# https://api.mta.info/ groups several lines into each GTFS-RT feed.
_BASE = "https://api-endpoint.mta.info/Dataservice/mtagtfsfeeds/nyct%2Fgtfs"
_FEEDS = {
    route: _BASE + suffix
    for suffix, routes in (
        ("", "1 2 3 4 5 6 6X 7 7X GS"), ("-ace", "A C E H"),
        ("-bdfm", "B D F FX M FS"), ("-g", "G"), ("-jz", "J Z"),
        ("-nqrw", "N Q R W"), ("-l", "L"), ("-si", "SI"),
    )
    for route in routes.split()
}
_NYC = ZoneInfo("America/New_York")


def feed_url(route_id: str) -> str | None:
    return _FEEDS.get(route_id)


@lru_cache(maxsize=8)
def service_day_start(day: date) -> int:
    """Return the GTFS origin in Unix seconds, twelve elapsed hours before NYC noon."""
    noon = datetime(day.year, day.month, day.day, 12, tzinfo=_NYC)
    return int(noon.timestamp()) - 12 * 3600


def service_minutes(timestamp: float, service_date: date) -> Minutes:
    return Fraction(int(timestamp) - service_day_start(service_date), 60)


def _fresh(timestamp: int | None) -> bool:
    # MTA identifies a lag of more than one minute as potentially out of date.
    return timestamp is not None and -30 <= time() - timestamp <= 60


@dataclass(frozen=True)
class StopChange:
    """Absolute service times take precedence over offsets from scheduled times."""
    arrival: Minutes | None = None
    departure: Minutes | None = None
    arrival_delay: Minutes | None = None
    departure_delay: Minutes | None = None
    skipped: bool = False
    no_data: bool = False


@dataclass(frozen=True)
class TripChange:
    cancelled: bool = False
    delay: Minutes | None = None
    stops: dict[str, StopChange] = field(default_factory=dict)


@dataclass
class Snapshot:
    _state: str
    timestamp: int | None = None
    trips: tuple["TripUpdate", ...] = field(default=(), repr=False)

    @property
    def status(self) -> str:
        if self._state == "fresh" and not _fresh(self.timestamp):
            return "stale"
        return self._state


@dataclass
class LiveUpdates:
    changes: dict[str, TripChange]
    feeds: dict[str, Snapshot]


def fetch_feed(route_id: str) -> Snapshot:
    """Fetch one route family's full dataset. Transport failures keep the schedule usable."""
    url = feed_url(route_id)
    if url is None:
        return Snapshot("unsupported")
    try:
        from google.protobuf.message import DecodeError
        from google.transit import gtfs_realtime_pb2 as pb
    except ImportError:
        return Snapshot("unavailable")

    try:
        with urlopen(url, timeout=5) as response:
            message = pb.FeedMessage.FromString(response.read())
    except (OSError, HTTPException, DecodeError):
        return Snapshot("unavailable")
    header = message.header
    if (not message.IsInitialized() or not header.HasField("timestamp")
            or header.incrementality != pb.FeedHeader.FULL_DATASET):
        return Snapshot("unavailable")
    if not _fresh(header.timestamp):
        return Snapshot("stale", header.timestamp)
    trips = tuple(entity.trip_update for entity in message.entity
                  if not entity.is_deleted and entity.HasField("trip_update"))
    return Snapshot("fresh", header.timestamp, trips)


def _trip_change(update: "TripUpdate", day: date) -> TripChange | None:
    if update.HasField("timestamp") and not _fresh(update.timestamp):
        return None
    trip = update.trip
    if trip.schedule_relationship in (trip.CANCELED, trip.DELETED):
        return TripChange(cancelled=True)
    if trip.schedule_relationship != trip.SCHEDULED:
        return None

    def event_times(event) -> tuple[Minutes | None, Minutes | None]:
        if event.HasField("time"):
            return service_minutes(event.time, day), None
        return None, Fraction(event.delay, 60) if event.HasField("delay") else None

    stops = {}
    for stop in update.stop_time_update:
        # The subway loader identifies calls by directional stop ID. An unknown or
        # repeated identity cannot locate a change in the timetable unambiguously.
        if not stop.stop_id or stop.stop_id in stops:
            return None
        relation = stop.schedule_relationship
        if relation == stop.SCHEDULED:
            arrival, arr_delay = event_times(stop.arrival)
            departure, dep_delay = event_times(stop.departure)
            stops[stop.stop_id] = StopChange(arrival, departure, arr_delay, dep_delay)
        elif relation == stop.NO_DATA or relation == stop.SKIPPED:
            stops[stop.stop_id] = StopChange(no_data=relation == stop.NO_DATA, skipped=relation == stop.SKIPPED)
        else:
            return None
    delay = Fraction(update.delay, 60) if update.HasField("delay") else None
    if stops or delay is not None:
        return TripChange(delay=delay, stops=stops)
    return None


def dated_trip(trip_id: str, day: date, anchor: date) -> str:
    """Keep adjacent service days' copies of a run distinct on a common timetable."""
    return trip_id if day == anchor else f"{day:%Y%m%d}|{trip_id}"


def collect_updates(trip_routes: Mapping[str, str], service_date: date, *,
                    trip_dates: Mapping[str, date] | None = None,
                    snapshots: Mapping[str, Snapshot] | None = None) -> LiveUpdates:
    """Collect one consistent set of matched changes for all riders and alternatives."""
    if snapshots is None:
        # Several lines share one feed. Parallel requests keep family timestamps close together.
        representatives = {url: route for route in sorted(set(trip_routes.values())) if (url := feed_url(route))}
        with ThreadPoolExecutor(max_workers=8) as pool:
            snapshots = dict(zip(representatives, pool.map(fetch_feed, representatives.values())))

    # MTA often omits the static schedule prefix. The remaining start time and full
    # run shape must identify exactly one active trip on this line and service day.
    aliases = {}
    trip_dates = trip_dates or {}
    for trip_id, route in trip_routes.items():
        suffix = re.search(r"(?:^|[|_])([0-9]{6}_[^_]+)$", trip_id)
        if suffix:
            key = trip_dates.get(trip_id, service_date), route, suffix[1]
            aliases[key] = None if key in aliases else trip_id

    days = {d.strftime("%Y%m%d"): d for d in {service_date, *trip_dates.values()}}
    matched = {}
    seen = set()
    for url, snapshot in snapshots.items():
        if snapshot.status != "fresh":
            continue
        for update in snapshot.trips:
            trip = update.trip
            day = days.get(trip.start_date)
            if day is None or feed_url(trip.route_id) != url:
                continue
            run = dated_trip(trip.trip_id, day, service_date)
            if trip_routes.get(run) != trip.route_id or trip_dates.get(run, service_date) != day:
                run = aliases.get((day, trip.route_id, trip.trip_id))
            if run is None:
                continue
            if run in seen:
                matched.pop(run, None)  # Conflicting live identities also fall back to schedule.
                continue
            seen.add(run)
            change = _trip_change(update, service_date)
            if change is not None:
                matched[run] = change
    return LiveUpdates(matched, dict(snapshots))
