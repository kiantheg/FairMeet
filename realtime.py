"""Read public MTA predictions for individual stops on a scheduled subway run."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date
from http.client import HTTPException
from time import time
from urllib.request import urlopen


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


def feed_url(route_id: str) -> str | None:
    return _FEEDS.get(route_id)


def unique_live_ids(trip_routes: Mapping[str, str]) -> dict[str, str]:
    """Map static runs active on one service date to unambiguous MTA realtime IDs."""
    owners = {}
    for trip_id, route in trip_routes.items():
        # MTA often omits the schedule prefix and keeps the full start time and shape.
        suffix = re.search(r"(?:^|_)([0-9]{6}_[^_]+)$", trip_id)
        if suffix:
            key = route, suffix[1]
            owners[key] = None if key in owners else trip_id
    return {trip: suffix for (_, suffix), trip in owners.items() if trip is not None}


def _fresh(timestamp: int | None) -> bool:
    # MTA identifies a lag of more than one minute as potentially out of date.
    return timestamp is not None and -30 <= time() - timestamp <= 60


@dataclass(frozen=True)
class StopUpdate:
    status: str
    time: int | None = None  # Predicted Unix seconds.


@dataclass
class Snapshot:
    _state: str
    timestamp: int | None = None
    # Store wire messages so public snapshots can be cached across UI reruns.
    _updates: dict[tuple[str, str, str], bytes | None] = field(default_factory=dict, repr=False)

    @property
    def status(self) -> str:
        if self._state == "fresh" and not _fresh(self.timestamp):
            return "stale"
        return self._state

    def stop_update(self, route_id: str, trip_id: str, service_date: date, platform_id: str,
                    *, live_trip_id: str | None = None, departure: bool = False) -> StopUpdate:
        state = self.status
        if state != "fresh":
            return StopUpdate(state)

        day = service_date.strftime("%Y%m%d")
        key = (route_id, trip_id, day)
        if key not in self._updates and live_trip_id:
            key = (route_id, live_trip_id, day)
        raw = self._updates.get(key)
        if raw is None:
            return StopUpdate("unmatched")

        from google.transit import gtfs_realtime_pb2 as pb

        update = pb.TripUpdate.FromString(raw)
        if update.HasField("timestamp") and not _fresh(update.timestamp):
            return StopUpdate("stale")
        relation = update.trip.schedule_relationship
        if relation in (pb.TripDescriptor.CANCELED, pb.TripDescriptor.DELETED):
            return StopUpdate("cancelled")
        if relation != pb.TripDescriptor.SCHEDULED:
            return StopUpdate("unmatched")
        calls = [stop for stop in update.stop_time_update if stop.stop_id == platform_id]
        if len(calls) != 1:
            return StopUpdate("unmatched")
        stop = calls[0]
        if stop.schedule_relationship == stop.SKIPPED:
            return StopUpdate("skipped")
        event = stop.departure if departure else stop.arrival
        if stop.schedule_relationship != stop.SCHEDULED or not event.HasField("time"):
            return StopUpdate("unmatched")
        return StopUpdate("predicted", event.time)


def fetch_feed(route_id: str) -> Snapshot:
    """Fetch a route family's public full dataset. Missing evidence leaves times scheduled."""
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
    snapshot = Snapshot("fresh", header.timestamp)
    for entity in message.entity:
        if entity.is_deleted or not entity.HasField("trip_update"):
            continue
        update = entity.trip_update
        trip = update.trip
        key = (trip.route_id, trip.trip_id, trip.start_date)
        # Multiple live messages claiming the same identity are ambiguous.
        snapshot._updates[key] = None if key in snapshot._updates else update.SerializeToString()
    return snapshot
