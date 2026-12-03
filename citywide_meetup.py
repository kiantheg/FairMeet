"""Find fair meetup areas, then look up businesses near their public meeting points."""

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import cache
from heapq import nsmallest

from area_catalog import Area, meeting_areas
from city_walks import _km, prepare_walks
from citywide_transit import SubwayNetwork
from live_planning import apply_updates
from origin_lookup import resolve_origin
from planner import AreaResult, plan_meetup
from realtime import collect_updates, service_minutes
from venues import NEARBY_RADIUS_KM, Venue, VenueSearch, discover_venues


ROUTE_LIMIT = 48


@dataclass(frozen=True)
class Meetup:
    results: list[AreaResult]
    checked: datetime
    fresh_feeds: int
    total_feeds: int
    updated_runs: frozenset[str]
    areas: dict[str, Area]
    venues: dict[str, Venue]
    nearby: dict[str, tuple[str, ...]]
    source: str
    notice: str
    routed_count: int
    origins: dict[str, tuple[float, float]] = field(repr=False)


def _candidates(areas, origins, network, now, meet_by):
    """Screen public meeting points with scheduled trains and approximate walks."""
    if len(areas) <= ROUTE_LIMIT:
        return areas
    stations = {s: network.stop_points[s] for s in network.platforms if s in network.stop_points}
    destinations = {s: dict.fromkeys(network.platforms[s], 0) for s in stations}
    timetable = network.timetable.with_updates({}, not_before=now)
    estimates = {}
    for origin in dict.fromkeys(origins):
        nearby = nsmallest(4, stations, key=lambda s: _km(origin, stations[s]))
        access = {p: round(3 + 15 * _km(origin, stations[s])) for s in nearby for p in network.platforms[s]}
        trips = timetable.journeys_to(meet_by, access, destinations, {})
        estimates[origin] = {s: float(meet_by - trip.leave_at) for s, trip in trips.items()}

    def estimate(area):
        nearest = nsmallest(4, stations, key=lambda s: _km(area.point, stations[s]))
        exits = [(s, 3 + 15 * _km(area.point, stations[s])) for s in nearest]
        times = []
        for origin, train in estimates.items():
            direct = 15 * _km(origin, area.point)
            times.append(min([direct] + [train[s] + walk for s, walk in exits if s in train]))
        longest = max(times)
        return int(longest // 3), longest - min(times), longest, area.id

    return nsmallest(ROUTE_LIMIT, areas, key=estimate)


def address_meetup(addresses: Sequence[str], deadline: datetime, network: SubwayNetwork, *, kind="All") -> Meetup:
    if isinstance(addresses, str) or len(addresses) > 3 or not any(query.strip() for query in addresses):
        raise ValueError("Enter a starting address for one, two, or three friends.")
    if deadline.tzinfo is None:
        raise ValueError("Choose a New York meetup time.")
    service_date = deadline.date()
    meet_by = service_minutes(deadline.timestamp(), service_date)
    now = service_minutes(datetime.now(deadline.tzinfo).timestamp(), service_date)
    if meet_by < now:
        raise ValueError("The meetup time has passed. Choose a later time.")

    locate = cache(resolve_origin)
    origins = {}
    for number, query in enumerate(addresses, 1):
        if query.strip():
            try:
                origins[f"Friend {number}"] = locate(query.strip())
            except ValueError as error:
                raise ValueError(f"Address {number}: {error}") from None

    candidates = _candidates(meeting_areas(), tuple(origins.values()), network, now, meet_by)
    riders, destinations = prepare_walks(network, tuple(origins.values()), candidates)
    riders = [replace(rider, name=name) for rider, name in zip(riders, origins)]

    # Read predictions after the street walks so the final routes use the newest snapshot.
    updates = collect_updates(network.trip_routes, service_date, trip_dates=network.trip_dates)
    checked = datetime.now(deadline.tzinfo)
    if deadline.timestamp() < checked.timestamp():
        raise ValueError("The meetup time has passed. Choose a later time.")
    fresh = sum(feed.status == "fresh" for feed in updates.feeds.values())
    live = apply_updates(network, updates.changes, not_before=service_minutes(checked.timestamp(), service_date))
    results = plan_meetup(live.network.timetable, riders, destinations, meet_by=meet_by)
    catalog = {area.id: area for area in candidates}
    areas = {r.area.name: catalog[r.area.name] for r in results}
    search = (discover_venues(tuple(a.point for a in areas.values()), deadline, kind=kind)
              if areas else VenueSearch((), ""))
    venues = {v.id: v for v in search.venues}
    nearby = {}
    for area in areas.values():
        distances = sorted((km, v.id) for v in venues.values() if (km := _km(area.point, v.point)) <= NEARBY_RADIUS_KM)
        nearby[area.id] = tuple(venue_id for _, venue_id in distances)
    return Meetup(results, checked, fresh, len(updates.feeds), frozenset(live.applied),
                  areas, venues, nearby, search.source, search.notice, len(candidates), origins)
