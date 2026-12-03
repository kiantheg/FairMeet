"""Connect NYC addresses and public meeting points to MTA station entrances."""

import csv
import json
import math
import os
from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from functools import cache, lru_cache
from http.client import HTTPException
from pathlib import Path
from threading import Lock
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ferry import TERMINALS
from planner import MeetingArea, Rider
from station_access import DoorLink


Point = tuple[float, float]
INVENTORY = Path(__file__).with_name("data") / "subway-entrances.csv"
PUBLIC_MATRIX = "https://valhalla1.openstreetmap.de/sources_to_targets"
DIRECT_RADIUS_KM = 10
FERRY_COST = 43_200  # Valhalla adds this to elapsed time when boarding a ferry.
_request_lock = Lock()
_last_public_request = 0.0

# Verified platform-side doors from the MTA accessibility guide and NYC station maps.
# At these stations use only the listed sides, avoiding an entrance across the tracks.
# https://www.mta.info/accessibility/stations · https://www.mta.info/document/2696
_SIDES = {
    "636": {(40.7301227, -73.990823): "N", (40.7300186, -73.9914524): "S"},
    "634": {(40.7401896, -73.9860916): "N", (40.7403755, -73.986545): "S"},
    "632": {(40.7465891, -73.9815176): "N", (40.7466574, -73.9818752): "S"},
    "629": {(40.7620725, -73.9680276): "N", (40.7624269, -73.9683854): "S"},
}
# Individually known one-way platform connections at stations with other doors.
_PLATFORM = {
    (40.7573205, -73.9721689): "S",  # 51 St, NW corner stairs
    (40.7433326, -73.9843798): "S",  # 28 St, southbound elevator
}


@dataclass(frozen=True)
class Door:
    name: str
    point: Point
    stations: tuple[str, ...]
    entry: bool
    exit: bool
    side: str = ""
    indoor_minutes: int = 3


@cache
def doors() -> tuple[Door, ...]:
    # MTA's 2024 entrance inventory. Some rows serve two constituent stations.
    # https://data.ny.gov/d/i9wp-a4ja
    inventory = []
    with INVENTORY.open(encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            stations = tuple(s.strip() for s in row["gtfs_stop_id"].split(";"))
            point = float(row["entrance_latitude"]), float(row["entrance_longitude"])
            side = _PLATFORM.get(point, "")
            if len(stations) == 1 and stations[0] in _SIDES:
                side = _SIDES[stations[0]].get(point)
                if side is None:
                    continue
            name = f'{row["stop_name"]} {row["entrance_type"].lower()} ({point[0]:.6f}, {point[1]:.6f})'
            inventory.append(Door(name, point, stations, row["entry_allowed"] == "YES",
                                  row["exit_allowed"] == "YES", side, 2 if side else 3))
    # These street elevators reach the mezzanine of the listed line; some are
    # inventoried under another constituent of the same transfer complex.
    inventory.extend((
        Door("E Houston St elevator at Lafayette St", (40.7253157, -73.9954983), ("637",), True, True, indoor_minutes=5),
        Door("E 42nd St and Lexington Ave elevator", (40.7517214, -73.9760012), ("631",), True, True, indoor_minutes=4),
        Door("E 52nd St and Lexington Ave elevator", (40.7577676, -73.9711456), ("630",), True, True, indoor_minutes=4),
        Door("E 68th St and Lexington Ave elevator", (40.767822, -73.96379), ("628",), True, True, indoor_minutes=4),
    ))
    inventory.extend(Door(name, point, (station,), True, True, indoor_minutes=5)
                     for station, (name, point) in TERMINALS.items())
    return tuple(inventory)


def station_door_links(platforms):
    for door in doors():
        for station in door.stations:
            for platform in platforms.get(station, ()):
                if not door.side or platform.endswith(door.side):
                    yield DoorLink(door.name, platform, door.indoor_minutes if door.entry else None,
                                   door.indoor_minutes if door.exit else None)


def _km(first: Point, second: Point) -> float:
    east = (first[1] - second[1]) * math.cos(math.radians((first[0] + second[0]) / 2))
    return 111.195 * math.hypot(first[0] - second[0], east)


def _nearby(point, platforms, *, entering, station_limit=4):
    """Try distinct stations, retaining alternative street doors and verified platform sides."""
    choices = defaultdict(list)
    for door in doors():
        if not (door.entry if entering else door.exit):
            continue
        distance = _km(point, door.point)
        for station in door.stations:
            if any(not door.side or pid.endswith(door.side) for pid in platforms.get(station, ())):
                choices[station].append((distance, door))
    stations = sorted(choices, key=lambda s: min(d for d, _ in choices[s]))[:station_limit]
    nearby = {}
    for station in stations:
        sides = defaultdict(int)
        for _, door in sorted(choices[station], key=lambda pair: (pair[0], pair[1].name)):
            if sides[door.side] < 2:
                nearby[door.name] = door
                sides[door.side] += 1
    return tuple(nearby.values())


def _matrix_url() -> str:
    url = os.environ.get("FAIRMEET_VALHALLA_URL", PUBLIC_MATRIX).rstrip("/")
    if url.endswith("/sources_to_targets"):
        return url
    return url.removesuffix("/route") + "/sources_to_targets"


def _public_slot() -> None:
    global _last_public_request
    with _request_lock:
        sleep(max(0, _last_public_request + 1.05 - monotonic()))
        _last_public_request = monotonic()


def _pin(point):
    return {"lat": point[0], "lon": point[1], "search_cutoff": 100, "search_filter": {"exclude_ferry": True}}


def _pedestrian_request(url, *, timeout=15, **params):
    payload = {**params, "costing": "pedestrian",
               "costing_options": {"pedestrian": {"use_ferry": 0, "ferry_cost": FERRY_COST}}}
    request = Request(url, data=json.dumps(payload).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "FairMeet/0.2 (+https://github.com/kiantheg/FairMeet)",
        "X-Client-Id": "FairMeet-NYC-walking-routes",
    })
    if url in (PUBLIC_MATRIX, PUBLIC_MATRIX.removesuffix("/sources_to_targets") + "/route"):
        _public_slot()
    with urlopen(request, timeout=timeout) as response:
        return json.load(response)


def walking_path(start, end, matrix_url):
    """Retrieve a pedestrian polyline with the same profile used to estimate its duration."""
    url = matrix_url.removesuffix("/sources_to_targets") + "/route"
    response = _pedestrian_request(url, timeout=4, locations=[_pin(start), _pin(end)],
                                   format="osrm", shape_format="geojson")
    route = response["routes"][0]
    coords = route["geometry"]["coordinates"]
    if route["duration"] >= FERRY_COST or route["geometry"]["type"] != "LineString" or len(coords) < 2:
        raise ValueError("Pedestrian shape unavailable")
    points = [(float(lat), float(lon)) for lon, lat in coords]
    if not all(math.isfinite(lat) and math.isfinite(lon) for lat, lon in points):
        raise ValueError("Invalid pedestrian shape")
    return points


def _durations(sources, targets, url):
    """Directed walking minutes keyed by (source, target). Missing cells are unreachable."""
    try:
        response = _pedestrian_request(url, sources=list(map(_pin, sources)), targets=list(map(_pin, targets)),
                                       verbose=False)
        rows = response["sources_to_targets"]["durations"]
        if len(rows) != len(sources) or any(len(row) != len(targets) for row in rows):
            raise ValueError
        walks = {}
        for source, row in zip(sources, rows):
            for target, seconds in zip(targets, row):
                if source == target:
                    walks[source, target] = 0
                elif seconds is not None:
                    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
                        raise ValueError
                    if seconds < FERRY_COST and (seconds or _km(source, target) <= 0.015):
                        walks[source, target] = Fraction(math.ceil(seconds), 60)
        return walks
    except HTTPError as error:
        with error:
            try:
                code = json.load(error).get("error_code")
            except (ValueError, AttributeError, OSError, HTTPException):
                code = None
        if code in (150, 154, 170, 171, 441, 442):
            # A bad snap or matrix distance limit must not discard the other pairs.
            if len(sources) >= len(targets) and len(sources) > 1:
                mid = len(sources) // 2
                return {**_durations(sources[:mid], targets, url), **_durations(sources[mid:], targets, url)}
            if len(targets) > 1:
                mid = len(targets) // 2
                return {**_durations(sources, targets[:mid], url), **_durations(sources, targets[mid:], url)}
            return {(sources[0], targets[0]): 0} if sources[0] == targets[0] else {}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, IndexError):
        pass
    raise ValueError("The walking service could not calculate the routes. Please try again.") from None


def _walks_from(origin, points, url):
    remaining = tuple(dict.fromkeys(point for point in points if point != origin))
    times = {origin: 0}
    for start in range(0, len(remaining), 32):
        pairs = _durations((origin,), remaining[start:start + 32], url)
        times.update({target: minutes for (_, target), minutes in pairs.items()})
    return times


# Only public station exits and businesses use the shared cache.
_public_durations = lru_cache(maxsize=128)(_durations)


def _venue_walks(places, platforms, url, station_limit=4):
    walks = {}
    # Nearby venues often share exits. Route several exits to several venues at once.
    ordered = sorted(places, key=lambda p: (round(p.point[0], 2), p.point[1], p.id))
    for start in range(0, len(ordered), 6):
        batch = ordered[start:start + 6]
        doors_by_id = {p.id: _nearby(p.point, platforms, entering=False, station_limit=station_limit)
                       for p in batch}
        sources = tuple(sorted({door.point for exits in doors_by_id.values() for door in exits}))
        targets = tuple(sorted({p.point for p in batch}))
        pairs = _public_durations(sources, targets, url) if sources else {}
        for place in batch:
            walks[place.id] = {door.name: pairs[door.point, place.point] for door in doors_by_id[place.id]
                               if (door.point, place.point) in pairs}
    return walks


def prepare_walks(network, origins, places):
    """Private walks live for one submission. Only public exit-to-place walks are cached."""
    if not places:
        return [Rider(f"Friend {n}", {}) for n in range(1, len(origins) + 1)], []
    url = _matrix_url()
    walks = _venue_walks(places, network.platforms, url)
    missing = [p for p in places if not walks[p.id]]
    if missing and network.platforms:
        walks.update(_venue_walks(missing, network.platforms, url, station_limit=12))
    areas = [MeetingArea(p.id, p.name, walks[p.id]) for p in places]

    @cache
    def from_origin(origin):
        entrances = _nearby(origin, network.platforms, entering=True)
        local = [p for p in places if _km(origin, p.point) <= DIRECT_RADIUS_KM]
        points = [door.point for door in entrances] + [place.point for place in local]
        times = _walks_from(origin, points, url)
        if entrances and not any(door.point in times for door in entrances):
            # Around water, all four geographically closest stations can be inaccessible.
            entrances = _nearby(origin, network.platforms, entering=True, station_limit=12)
            extra = [d.point for d in entrances if d.point not in points]
            times.update(_walks_from(origin, extra, url))
        access = {door.name: times[door.point] for door in entrances if door.point in times}
        direct = {place.id: times[place.point] for place in local if place.point in times}
        return access, direct

    riders = [Rider(f"Friend {n}", *from_origin(origin)) for n, origin in enumerate(origins, 1)]
    return riders, areas
