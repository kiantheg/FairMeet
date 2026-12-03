"""Prepare a three-friend meetup from typed NYC locations, in memory for one request."""

from collections.abc import Sequence
from functools import cache

from mta_landmarks import AREAS, mapped_areas, mapped_rider
from origin_lookup import resolve_origin
from origin_walks import ENTRANCE_PINS, build_origin_walks
from planner import MeetingArea, Rider
from street_walking import StreetWalk
from valhalla_walks import GROUP_ENDPOINTS, load_group_walks


def group_from_origins(
    origins: Sequence[str],
) -> tuple[tuple[Rider, ...], tuple[MeetingArea, ...], dict[str, dict[str, StreetWalk]]]:
    if isinstance(origins, str) or len(origins) != 3 or any(not q.strip() for q in origins):
        raise ValueError("Enter three starting locations, one per friend.")

    # These caches live only for this call. Friends can share a starting point.
    locate = cache(resolve_origin)
    walk = cache(build_origin_walks)
    points = []
    for number, query in enumerate(origins, 1):
        try:
            points.append(locate(query.strip()))
        except ValueError as error:
            raise ValueError(f"Friend {number}: {error}") from None
    exits = {door for area in AREAS for door in area.exit_walks if door in GROUP_ENDPOINTS}
    paths = load_group_walks(origins=exits)
    areas = mapped_areas(paths)
    riders = []
    for number, point in enumerate(points, 1):
        name = f"Friend {number}"
        try:
            paths[name] = walk(point)
        except ValueError as error:
            raise ValueError(f"{name}: {error}") from None
        riders.append(mapped_rider(name, paths[name], ENTRANCE_PINS))
    return tuple(riders), areas, paths
