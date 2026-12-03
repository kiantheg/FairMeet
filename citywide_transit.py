"""Scheduled station-to-station routing on one NYC subway service day."""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

from gtfs import _active_services, _rows, scheduled_connections
from origin_walks import TYPED_DOOR_LINKS
from routing import Journey, Timetable
from service_time import Minutes
from station_access import DoorLink


@dataclass
class SubwayNetwork:
    stations: dict[str, str]
    platforms: dict[str, tuple[str, ...]]
    stop_names: dict[str, str]
    station_routes: dict[str, tuple[str, ...]]
    route_names: dict[str, str]
    trip_routes: dict[str, str]
    trip_headsigns: dict[str, str]
    transfer_walks: dict[tuple[str, str], Minutes]
    timetable: Timetable

    def station_walks(self, station_id: str, *, arriving: bool = False) -> dict[str, Minutes]:
        """Include a neighboring platform only via a published transfer in the needed direction."""
        station_platforms = self.platforms[station_id]
        walks = dict.fromkeys(station_platforms, 0)
        for (start, end), minutes in self.transfer_walks.items():
            if arriving:
                start, end = end, start
            if start in station_platforms and (end not in walks or minutes < walks[end]):
                walks[end] = minutes
        return walks

    def arrive_by(self, origin_id: str, destination_id: str, meet_by: Minutes) -> Journey | None:
        """Start and finish at platform level. No street or station-entry time is assumed."""
        if origin_id not in self.stations or destination_id not in self.stations:
            raise ValueError("Choose two stations served on this date.")
        if origin_id == destination_id:
            return Journey(meet_by, meet_by, ())
        access = self.station_walks(origin_id)
        exits = self.station_walks(destination_id, arriving=True)
        direct = min((access[p] + exits[p] for p in access.keys() & exits.keys()), default=None)
        return self.timetable.arrive_by(meet_by=meet_by, access_walks=access, exit_walks=exits,
                                        direct_walk_minutes=direct)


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


def load_subway_network(
    path: str | Path, service_date: date, *, door_links: Iterable[DoorLink] = TYPED_DOOR_LINKS,
) -> SubwayNetwork:
    """Load active MTA subway runs, including Staten Island Railway, for one service date."""
    with ZipFile(path) as feed:
        routes = {r["route_id"]: r["route_short_name"] or r["route_long_name"]
                  for r in _rows(feed, "routes.txt") if r["route_type"] == "1" or r["route_id"] == "SI"}
        active = _active_services(feed, service_date)
        trips = [r for r in _rows(feed, "trips.txt") if r["route_id"] in routes and r["service_id"] in active]
        trip_routes = {r["trip_id"]: r["route_id"] for r in trips}
        connections = scheduled_connections(feed, trip_routes)
        if not connections:
            raise ValueError(f"No scheduled subway service in this feed for {service_date}.")
        stops = {row["stop_id"]: row for row in _rows(feed, "stops.txt")}
        served_routes = defaultdict(set)
        for leg in connections:
            route = trip_routes[leg.trip_id]
            if leg.can_board:
                served_routes[leg.from_stop].add(route)
            if leg.can_alight:
                served_routes[leg.to_stop].add(route)

        children = defaultdict(list)
        station_routes = defaultdict(set)
        for stop_id, lines in served_routes.items():
            parent = stops[stop_id].get("parent_station") or stop_id
            children[parent].append(stop_id)
            station_routes[parent].update(lines)
        platforms = {s: tuple(sorted(ids)) for s, ids in children.items()}
        same, walks = _transfers(feed, platforms, set(served_routes))

    links = list(door_links)
    # For example, riders arriving on the Grand Central shuttle can walk from
    # its platform to the Lexington Av complex's known exit without riding another train.
    for link in tuple(links):
        if link.exit_minutes is None or link.platform not in served_routes:
            continue
        for (start, end), minutes in walks.items():
            if end == link.platform and stops[start].get("parent_station") != stops[end].get("parent_station"):
                links.append(DoorLink(link.door, start, exit_minutes=minutes + link.exit_minutes))

    return SubwayNetwork(
        stations={station: stops[station]["stop_name"] for station in platforms}, platforms=platforms,
        stop_names={s: row["stop_name"] for s, row in stops.items()},
        station_routes={s: tuple(sorted(lines)) for s, lines in station_routes.items()},
        route_names={route: routes[route] for route in set(trip_routes.values())},
        trip_routes=trip_routes, trip_headsigns={r["trip_id"]: r.get("trip_headsign", "") for r in trips},
        transfer_walks=walks,
        timetable=Timetable(connections, door_links=links, platform_transfers=walks,
                            same_platform_transfers=same, search_window_minutes=90),
    )
