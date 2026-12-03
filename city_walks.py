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
from tempfile import TemporaryDirectory
from threading import Lock
from time import monotonic, sleep
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from ferry import TERMINALS
from planner import MeetingArea, Rider
from station_access import DoorLink


Point = tuple[float, float]
INVENTORY = Path(__file__).with_name("data") / "subway-entrances.csv"
PUBLIC_WALKS = INVENTORY.with_name("meeting-point-walks.csv")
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


def _matrix(anchor, points, *, entering, url):
    """One-to-many from an address; many-to-one for the final walk to a venue."""
    def pin(p):
        # Bound the snap to prevent moving points across water or inaccessible land.
        return {"lat": p[0], "lon": p[1], "search_cutoff": 100, "search_filter": {"exclude_ferry": True}}

    sources, targets = [pin(anchor)], [pin(p) for p in points]
    if not entering:
        sources, targets = targets, sources
    payload = {"sources": sources, "targets": targets, "costing": "pedestrian", "verbose": False,
               "costing_options": {"pedestrian": {"use_ferry": 0, "ferry_cost": FERRY_COST}}}
    request = Request(url, data=json.dumps(payload).encode(), headers={
        "Content-Type": "application/json", "User-Agent": "FairMeet/0.1 (+https://github.com/kiantheg/FairMeet)",
        "X-Client-Id": "FairMeet-NYC-walking-routes",
    })
    if url == PUBLIC_MATRIX:
        _public_slot()
    try:
        with urlopen(request, timeout=15) as response:
            rows = json.load(response)["sources_to_targets"]["durations"]
        if len(rows) != len(sources) or any(len(row) != len(targets) for row in rows):
            raise ValueError
        times = rows[0] if entering else [row[0] for row in rows]
        walks = {}
        for p, seconds in zip(points, times):
            if seconds is None:
                continue
            if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
                raise ValueError
            if seconds < FERRY_COST and (seconds or _km(anchor, p) <= 0.015):
                walks[p] = Fraction(math.ceil(seconds), 60)
        return walks
    except HTTPError as error:
        with error:
            try:
                code = json.load(error).get("error_code")
            except (ValueError, AttributeError, OSError, HTTPException):
                code = None
        if code in (154, 170, 171, 441, 442):
            # A distant or unsnappable pin can invalidate a whole matrix. Keep the other walks.
            if len(points) == 1:
                return {}
            mid = len(points) // 2
            return {**_matrix(anchor, points[:mid], entering=entering, url=url),
                    **_matrix(anchor, points[mid:], entering=entering, url=url)}
    except (OSError, HTTPException, ValueError, KeyError, TypeError, IndexError):
        pass
    raise ValueError("The walking service could not calculate the routes. Please try again.") from None


def _walks(anchor, points, *, entering, url):
    remaining = tuple(dict.fromkeys(p for p in points if p != anchor))
    times = {anchor: 0}
    for start in range(0, len(remaining), 32):
        times.update(_matrix(anchor, remaining[start:start + 32], entering=entering, url=url))
    return times


@cache
def _saved_exits():
    walks = defaultdict(dict)
    if PUBLIC_WALKS.is_file():
        with PUBLIC_WALKS.open(encoding="utf-8", newline="") as source:
            for row in csv.DictReader(source):
                point = float(row["meeting_lat"]), float(row["meeting_lon"])
                door = float(row["exit_lat"]), float(row["exit_lon"])
                walks[point][door] = Fraction(int(row["seconds"]), 60) if row["seconds"] else None
    return walks


@lru_cache(maxsize=256)
def _public_exit_walks(point, exits, url):
    saved = _saved_exits().get(point, {}) if url == PUBLIC_MATRIX else {}
    missing = [door.point for door in exits if door.point not in saved]
    times = {**saved, **_walks(point, missing, entering=False, url=url)}
    return {door.name: times[door.point] for door in exits if times.get(door.point) is not None}


def prepare_walks(network, origins, places):
    """Private walks live for one submission. Only public exit-to-place walks are cached."""
    url = _matrix_url()
    areas = []
    for place in places:
        exits = _nearby(place.point, network.platforms, entering=False)
        walks = _public_exit_walks(place.point, exits, url)
        if not walks and exits:
            exits = _nearby(place.point, network.platforms, entering=False, station_limit=12)
            walks = _public_exit_walks(place.point, exits, url)
        areas.append(MeetingArea(place.area, place.name, walks))

    @cache
    def from_origin(origin):
        entrances = _nearby(origin, network.platforms, entering=True)
        local = [p for p in places if _km(origin, p.point) <= DIRECT_RADIUS_KM]
        points = [door.point for door in entrances] + [place.point for place in local]
        times = _walks(origin, points, entering=True, url=url)
        if entrances and not any(door.point in times for door in entrances):
            # Around water, all four geographically closest stations can be inaccessible.
            entrances = _nearby(origin, network.platforms, entering=True, station_limit=12)
            extra = [d.point for d in entrances if d.point not in points]
            times.update(_walks(origin, extra, entering=True, url=url))
        access = {door.name: times[door.point] for door in entrances if door.point in times}
        direct = {place.area: times[place.point] for place in local if place.point in times}
        return access, direct

    riders = [Rider(f"Friend {n}", *from_origin(origin)) for n, origin in enumerate(origins, 1)]
    return riders, areas


if __name__ == "__main__":
    # Refresh fixed public walks. A failed fetch leaves the previous snapshot intact.
    from places import PLACES

    platforms = {s: (s + "N", s + "S") for door in doors() for s in door.stations}
    platforms.update({s: (s,) for s in TERMINALS})
    with TemporaryDirectory(dir=PUBLIC_WALKS.parent) as directory:
        temporary = Path(directory) / PUBLIC_WALKS.name
        with temporary.open("w", encoding="utf-8", newline="") as output:
            writer = csv.writer(output, lineterminator="\n")
            writer.writerow(("meeting_lat", "meeting_lon", "exit_lat", "exit_lon", "seconds"))
            for place in PLACES:
                exits = _nearby(place.point, platforms, entering=False, station_limit=8)
                points = tuple(dict.fromkeys(door.point for door in exits))
                times = _walks(place.point, points, entering=False, url=PUBLIC_MATRIX)
                for point in points:
                    seconds = int(times[point] * 60) if point in times else None
                    writer.writerow((*place.point, *point, seconds))
        temporary.replace(PUBLIC_WALKS)
