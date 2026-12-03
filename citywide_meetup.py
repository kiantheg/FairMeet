"""Plan one to three address-to-meeting-point journeys using a single MTA snapshot."""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cache

from city_walks import prepare_walks
from citywide_transit import SubwayNetwork
from live_planning import apply_updates
from origin_lookup import resolve_origin
from places import PLACES
from planner import AreaResult, plan_meetup
from realtime import collect_updates, service_minutes


@dataclass(frozen=True)
class Meetup:
    results: list[AreaResult]
    checked: datetime
    fresh_feeds: int
    total_feeds: int
    updated_runs: frozenset[str]


def address_meetup(addresses: Sequence[str], deadline: datetime, network: SubwayNetwork) -> Meetup:
    if isinstance(addresses, str) or len(addresses) > 3 or not any(query.strip() for query in addresses):
        raise ValueError("Enter a starting address for one, two, or three friends.")
    if deadline.tzinfo is None:
        raise ValueError("Choose a New York meetup time.")

    # Geocoding is shared only within this submission, including for roommates.
    locate = cache(resolve_origin)
    origins = []
    friend_numbers = []
    for number, query in enumerate(addresses, 1):
        if not query.strip():
            continue
        friend_numbers.append(number)
        try:
            origins.append(locate(query.strip()))
        except ValueError as error:
            raise ValueError(f"Address {number}: {error}") from None
    riders, areas = prepare_walks(network, origins, PLACES)
    riders = [replace(rider, name=f"Friend {number}") for rider, number in zip(riders, friend_numbers)]

    # Street routing can take longer than a feed refresh. Read predictions last.
    service_date = deadline.date()
    updates = collect_updates(network.trip_routes, service_date, trip_dates=network.trip_dates)
    checked = datetime.now(deadline.tzinfo)
    fresh = sum(feed.status == "fresh" for feed in updates.feeds.values())
    if deadline.timestamp() < checked.timestamp():
        raise ValueError("The meetup time has passed. Choose a later time.")
    live = apply_updates(network, updates.changes, not_before=service_minutes(checked.timestamp(), service_date))
    results = plan_meetup(live.network.timetable, riders, areas, meet_by=service_minutes(deadline.timestamp(), service_date))
    return Meetup(results, checked, fresh, len(updates.feeds), frozenset(live.applied))
