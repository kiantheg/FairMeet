"""Compare door-to-door trips to food and coffee venues from a live search."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from functools import cache
from heapq import nsmallest
from math import floor

from city_walks import _km, prepare_walks
from citywide_transit import SubwayNetwork
from live_planning import apply_updates
from origin_lookup import resolve_origin
from planner import AreaResult, plan_meetup
from realtime import collect_updates, service_minutes
from venues import Venue, discover_venues


ROUTE_LIMIT = 48


@dataclass(frozen=True)
class Meetup:
    results: list[AreaResult]
    checked: datetime
    fresh_feeds: int
    total_feeds: int
    updated_runs: frozenset[str]
    venues: dict[str, Venue]
    source: str
    notice: str
    routed_count: int
    origins: dict[str, tuple[float, float]] = field(repr=False)


def _candidates(venues, origins, network, now, meet_by):
    """Estimate transit and direct walks citywide, then spend street-routing calls on real venues."""
    if len(venues) <= ROUTE_LIMIT:
        return venues
    stations = {s: network.stop_points[s] for s in network.platforms if s in network.stop_points}
    destinations = {s: dict.fromkeys(network.platforms[s], 0) for s in stations}
    timetable = network.timetable.with_updates({}, not_before=now)
    estimates = {}
    for origin in dict.fromkeys(origins):
        nearby = nsmallest(4, stations, key=lambda s: _km(origin, stations[s]))
        access = {p: round(3 + 15 * _km(origin, stations[s])) for s in nearby for p in network.platforms[s]}
        trips = timetable.journeys_to(meet_by, access, destinations, {})
        estimates[origin] = {s: float(meet_by - trip.leave_at) for s, trip in trips.items()}

    @cache
    def nearest(cell):
        center = ((cell[0] + 0.5) / 300, (cell[1] + 0.5) / 300)
        return nsmallest(4, stations, key=lambda s: _km(center, stations[s]))

    by_cell = defaultdict(list)
    for venue in venues:
        point = venue.point
        cell = (floor(point[0] * 300), floor(point[1] * 300))
        exits = [(s, 3 + 15 * _km(point, stations[s])) for s in nearest(cell)]
        times = []
        for origin, train in estimates.items():
            walk = 15 * _km(origin, point)
            times.append(min([walk] + [train[s] + final for s, final in exits if s in train]))
        longest, gap = max(times), max(times) - min(times)
        score = (int(longest // 3), int(gap // 3), -venue.ranking_rating,
                 -venue.ranking_count, longest, venue.id)
        by_cell[cell].append((score, venue))
    # Sample across nearby blocks so dozens of listings at one address can't fill the search.
    choices = []
    for group in by_cell.values():
        for index, (score, venue) in enumerate(sorted(group, key=lambda row: row[0])[:ROUTE_LIMIT]):
            choices.append((score[0] + index // 2, score, venue))
    return [v for _, _, v in nsmallest(ROUTE_LIMIT, choices, key=lambda row: row[:2])]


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

    search = discover_venues(tuple(origins.values()), deadline, kind=kind)
    venues = {v.id: v for v in search.venues}
    candidates = _candidates(tuple(venues.values()), tuple(origins.values()), network, now, meet_by)
    riders, areas = prepare_walks(network, tuple(origins.values()), candidates)
    riders = [replace(rider, name=name) for rider, name in zip(riders, origins)]

    # Read predictions after the street walks so the final routes use the newest snapshot.
    updates = collect_updates(network.trip_routes, service_date, trip_dates=network.trip_dates)
    checked = datetime.now(deadline.tzinfo)
    if deadline.timestamp() < checked.timestamp():
        raise ValueError("The meetup time has passed. Choose a later time.")
    fresh = sum(feed.status == "fresh" for feed in updates.feeds.values())
    live = apply_updates(network, updates.changes, not_before=service_minutes(checked.timestamp(), service_date))
    ratings = {v.id: (v.ranking_rating, v.ranking_count) for v in candidates
               if v.rating is not None or v.foursquare_rating is not None}
    results = plan_meetup(live.network.timetable, riders, areas, meet_by=meet_by, ratings=ratings)
    return Meetup(results, checked, fresh, len(updates.feeds), frozenset(live.applied),
                  venues, search.source, search.notice, len(candidates), origins)
