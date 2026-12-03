"""Build a citywide timetable on the meetup date’s GTFS clock."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from re import fullmatch
from zoneinfo import ZoneInfo
from zipfile import ZipFile

from gtfs import _active_services, _rows, scheduled_connections
from realtime import dated_trip, service_day_start, service_minutes
from routing import Timetable
from service_time import Minutes
from station_access import DoorLink


@dataclass
class SubwayNetwork:
    platforms: dict[str, tuple[str, ...]]
    stop_names: dict[str, str]
    route_names: dict[str, str]
    trip_routes: dict[str, str]
    trip_headsigns: dict[str, str]
    trip_dates: dict[str, date]
    timetable: Timetable
    stop_points: dict[str, tuple[float, float]] = field(default_factory=dict)
    trip_shapes: dict[str, str] = field(default_factory=dict)
    shapes: dict[str, tuple[tuple[float, float], ...]] = field(default_factory=dict)
    route_colors: dict[str, str] = field(default_factory=dict)


def _shapes(feed: ZipFile, used: set[str]):
    points = defaultdict(list)
    if used and "shapes.txt" in feed.namelist():
        for row in _rows(feed, "shapes.txt"):
            if row["shape_id"] in used:
                points[row["shape_id"]].append((int(row["shape_pt_sequence"]),
                                                 float(row["shape_pt_lat"]), float(row["shape_pt_lon"])))
    return {key: tuple((lat, lon) for _, lat, lon in sorted(rows)) for key, rows in points.items()}


def _stop_points(stops):
    return {row["stop_id"]: (float(row["stop_lat"]), float(row["stop_lon"]))
            for row in stops if row.get("stop_lat") and row.get("stop_lon")}

def _transfers(feed: ZipFile, platforms: dict[str, tuple[str, ...]], served: set[str]):
    """Expand directed MTA transfer rules from station groups to platforms."""
    rules = {}
    if "transfers.txt" in feed.namelist():
        for row in _rows(feed, "transfers.txt"):
            source, target = row["from_stop_id"], row["to_stop_id"]
            from_platforms = platforms.get(source, (source,) if source in served else ())
            to_platforms = platforms.get(target, (target,) if target in served else ())
            if not from_platforms or not to_platforms:
                continue
            if any(row.get(key) for key in ("from_route_id", "to_route_id", "from_trip_id", "to_trip_id")):
                raise ValueError("This feed has route- or trip-specific transfer rules.")
            kind = row.get("transfer_type", "") or "0"
            if kind == "0":
                minutes = 2
            elif kind == "2":
                seconds = int(row["min_transfer_time"])
                if seconds < 0:
                    raise ValueError("A transfer minimum must be nonnegative.")
                minutes = seconds // 60 if seconds % 60 == 0 else Fraction(seconds, 60)
            elif kind == "3":
                minutes = None
            else:
                raise ValueError(f"Unsupported subway transfer type {kind!r}.")
            # More specific platform records override a parent-station rule.
            specificity = int(source in served) + int(target in served)
            for start in from_platforms:
                for end in to_platforms:
                    old = rules.get((start, end))
                    if old is None or specificity > old[0]:
                        rules[start, end] = specificity, minutes
                    elif specificity == old[0] and old[1] != minutes:
                        raise ValueError("The feed has conflicting platform transfer rules.")

    same = {}
    walks = {}
    for (start, end), (specificity, minutes) in rules.items():
        if start == end:
            same[start] = minutes
        elif minutes is not None:
            # A station-level zero permits a cross-platform connection but does
            # not locate the stairs to another platform. Allow two minutes there.
            walks[start, end] = 2 if minutes == 0 and specificity < 2 else minutes
    return same, walks


def _connected_doors(links, walks, parent):
    """A published transfer can also be the last or first part of a station walk."""
    into, out_of = defaultdict(list), defaultdict(list)
    for (start, end), minutes in walks.items():
        if parent[start] != parent[end]:
            out_of[start].append((end, minutes))
            into[end].append((start, minutes))
    for link in links:
        yield link
        if link.entry_minutes is not None:
            for end, minutes in out_of[link.platform]:
                yield DoorLink(link.door, end, entry_minutes=link.entry_minutes + minutes)
        if link.exit_minutes is not None:
            for start, minutes in into[link.platform]:
                yield DoorLink(link.door, start, exit_minutes=link.exit_minutes + minutes)


def load_subway_network(
    path: str | Path, service_date: date, *, include_previous_evening: bool = False,
    door_links: Iterable[DoorLink] | None = None,
) -> SubwayNetwork:
    """Include trains continuing after midnight and transfers across service dates."""
    previous = service_date - timedelta(days=1)
    offset = (service_day_start(previous) - service_day_start(service_date)) // 60
    midnight = datetime.combine(service_date, time(), ZoneInfo("America/New_York"))
    midnight_minutes = service_minutes(midnight.timestamp(), service_date)
    with ZipFile(path) as feed:
        rail = [r for r in _rows(feed, "routes.txt") if r["route_type"] == "1" or r["route_id"] == "SI"]
        routes = {r["route_id"]: r["route_short_name"] or r["route_long_name"] for r in rail}
        route_colors = {r["route_id"]: r["route_color"] for r in rail
                        if fullmatch("[0-9A-Fa-f]{6}", r.get("route_color") or "")}
        active = {day: _active_services(feed, day) for day in (previous, service_date)}
        services = active[previous] | active[service_date]
        trips = {r["trip_id"]: r for r in _rows(feed, "trips.txt")
                 if r["route_id"] in routes and r["service_id"] in services}
        connections, trip_routes, trip_headsigns, trip_dates = [], {}, {}, {}
        trip_shapes = {}
        for train, legs in groupby(scheduled_connections(feed, trips), key=lambda c: c.trip_id):
            run = list(legs)
            trip = trips[train]
            for day, available in active.items():
                if trip["service_id"] not in available:
                    continue
                key = dated_trip(train, day, service_date)
                if day == previous:
                    if not include_previous_evening and run[-1].arrives + offset < midnight_minutes:
                        continue
                    connections.extend(replace(c, trip_id=key, departs=c.departs + offset,
                                               arrives=c.arrives + offset) for c in run)
                else:
                    connections.extend(run)
                trip_routes[key] = trip["route_id"]
                trip_headsigns[key] = trip.get("trip_headsign", "")
                trip_dates[key] = day
                if trip.get("shape_id"):
                    trip_shapes[key] = trip["shape_id"]
        if service_date not in trip_dates.values():
            raise ValueError(f"The downloaded timetable has no scheduled subway service for {service_date}.")
        stops = {row["stop_id"]: row for row in _rows(feed, "stops.txt")}
        stop_points = _stop_points(stops.values())
        shapes = _shapes(feed, set(trip_shapes.values()))
        served = {leg.from_stop for leg in connections if leg.can_board}
        served.update(leg.to_stop for leg in connections if leg.can_alight)
        parent = {stop: stops[stop].get("parent_station") or stop for stop in served}
        children = defaultdict(list)
        for platform, station in parent.items():
            children[station].append(platform)
        platforms = {s: tuple(sorted(ids)) for s, ids in children.items()}
        same, walks = _transfers(feed, platforms, served)
    stop_names = {s: stops[s]["stop_name"] for s in served | platforms.keys()}

    # The ferry keeps its own schedule when trains at either terminal are suspended.
    if "S31" in stops and "142" in stops:
        from ferry import FEED, TERMINALS, sailings, terminal_transfers
        with ZipFile(FEED) as ferry_feed:
            ferry_shapes = {r["trip_id"]: r["shape_id"] for r in _rows(ferry_feed, "trips.txt")}
            shapes.update(_shapes(ferry_feed, set(ferry_shapes.values())))
            stop_points.update(_stop_points(_rows(ferry_feed, "stops.txt")))
        walks.update(terminal_transfers(platforms))
        routes["SIF"] = "Staten Island Ferry"
        for station, (name, _) in TERMINALS.items():
            stop_names[station] = name
            platforms[station] = (station,)
            parent[station] = station
        for day in (previous, service_date):
            shift = offset if day == previous else 0
            for crossing in sailings(day):
                if day == previous and not include_previous_evening and crossing.arrives + shift < midnight_minutes:
                    continue
                key = dated_trip(crossing.trip_id, day, service_date)
                connections.append(replace(crossing, trip_id=key, departs=crossing.departs + shift,
                                           arrives=crossing.arrives + shift))
                trip_routes[key] = "SIF"
                trip_headsigns[key] = stop_names[crossing.to_stop]
                trip_dates[key] = day
                trip_shapes[key] = ferry_shapes[crossing.trip_id]

    if door_links is None:
        from city_walks import station_door_links
        door_links = station_door_links(platforms)
    timetable = Timetable(connections, door_links=_connected_doors(door_links, walks, parent),
                          platform_transfers=walks, same_platform_transfers=same, search_window_minutes=90)
    return SubwayNetwork(platforms, stop_names, routes,
                         trip_routes, trip_headsigns, trip_dates, timetable, stop_points, trip_shapes, shapes, route_colors)
