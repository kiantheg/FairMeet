"""Build a map payload from the journeys the timetable actually chose."""

from functools import cache, lru_cache
from http.client import HTTPException
from itertools import groupby

from city_walks import _km, _matrix_url, doors, walking_path
from routing import ride_stop_count
from service_time import duration


@cache
def _door_points():
    return {d.name: d.point for d in doors()}


# Exact origins never reach this cache. Transient errors are retried on the next view.
_public_walk_shape = lru_cache(maxsize=128)(walking_path)


def _ride_shape(network, train, stop_ids):
    stops = [network.stop_points[s] for s in stop_ids if s in network.stop_points]
    shape = network.shapes.get(network.trip_shapes.get(train))
    if not shape or len(stops) != len(stop_ids):
        return stops, False
    # Match every call in travel order to handle bends, branches and loop tracks.
    indices = []
    for stop in stops:
        start = indices[-1] + 1 if indices else 0
        if start >= len(shape):
            return stops, False
        closest = min(range(start, len(shape)), key=lambda i: _km(shape[i], stop))
        if _km(shape[closest], stop) > 0.25:
            return stops, False
        indices.append(closest)
    return shape[indices[0]:indices[-1] + 1], True


def place_markers(meeting, alternatives, nearby, venue=None):
    areas = {area.id: area for area in (meeting, *alternatives)}
    markers = [dict(point=a.point, kind="meeting" if a.id == meeting.id else "alternative",
                    title=a.name, detail=f"Meet at {a.meeting_point} · {a.borough}")
               for a in areas.values()]
    places = {v.id: v for v in nearby}
    if venue:
        places[venue.id] = venue
    markers.extend(dict(point=v.point, kind="venue" if venue and v.id == venue.id else "nearby", title=v.name,
                        detail=" · ".join(filter(None, (v.kind, v.address))),
                        source=v.source, url=v.url, foursquare=v.foursquare_url) for v in places.values())
    return markers


def journey_layers(network, result, meeting, *, private_rider=None, origins=None):
    """Public routes start at boarding stations. Opting in adds only that friend's first walk."""
    markers, paths = [], []

    def pin(point, kind, title, detail, **service):
        if point is not None:
            markers.append(dict(point=point, kind=kind, title=title, detail=detail, rider=trip.name, **service))

    def line(points, kind, title):
        if len(points) >= 2:
            paths.append(dict(points=points, kind=kind, title=title, rider=trip.name))

    def walk(start, end, title, public):
        if start is None or end is None or start == end:
            return
        try:
            lookup = _public_walk_shape if public else walking_path
            points = lookup(start, end, _matrix_url())
        except (OSError, HTTPException, KeyError, IndexError, ValueError, TypeError):
            line([start, end], "link", title + " · walking path unavailable")
        else:
            line(points, "walk", title)

    for trip in result.trips:
        if private_rider and private_rider != trip.name:
            continue
        journey = trip.journey
        origin = (origins or {}).get(trip.name) if private_rider == trip.name else None
        who = trip.name + " · "
        pin(origin, "origin", trip.name, "Private starting point")
        if not journey.legs:
            walk(origin, meeting.point, who + "Walk to " + meeting.meeting_point, False)
            continue
        entry = _door_points().get(journey.entrance.door) if journey.entrance else None
        first = network.stop_points.get(journey.legs[0].from_stop)
        if origin is not None:
            if entry is not None:
                pin(entry, "door", journey.entrance.door, who + "Enter here · allow "
                    + duration(journey.entrance.station_minutes) + " to reach the boarding area")
                walk(origin, entry, who + "Walk to entrance", False)
                if first is not None and entry != first:
                    line([entry, first], "link", who + "Station entrance to boarding platform · schematic")
            elif first is not None:
                line([origin, first], "link", who + "Boarding station · entrance path unavailable")
        previous = None
        for train, group in groupby(journey.legs, key=lambda leg: leg.trip_id):
            legs = list(group)
            board, alight = legs[0].from_stop, legs[-1].to_stop
            board_point, alight_point = network.stop_points.get(board), network.stop_points.get(alight)
            route = network.trip_routes[train]
            route_name = network.route_names[route]
            label = route_name + ("" if route == "SIF" else " train")
            board_name, alight_name = network.stop_names[board], network.stop_names[alight]
            if previous and previous != board and board_point is not None:
                old_point = network.stop_points.get(previous)
                if old_point is not None and old_point != board_point:
                    line([old_point, board_point], "link", who + "Transfer to " + board_name + " · schematic")
            headsign = network.trip_headsigns.get(train)
            direction = " toward " + headsign if headsign else ""
            stop_count = ride_stop_count(legs)
            ride = duration(legs[-1].arrives - legs[0].departs)
            service = {"service": route, "bullet": "Ferry" if route == "SIF" else route_name,
                       "color": network.route_colors.get(route)}
            pin(board_point, "transfer" if previous else "boarding", board_name,
                who + ("Transfer to " if previous else "Board ") + label + direction
                + f" · {stop_count} {'stop' if stop_count == 1 else 'stops'} to {alight_name} · {ride}", **service)
            pin(alight_point, "station", alight_name, who + "Get off the " + label, **service)
            points, traced = _ride_shape(network, train, [board, *(leg.to_stop for leg in legs)])
            kind = "ferry" if route == "SIF" else "train"
            title = f"{who}{label} · {board_name} to {alight_name}"
            line(points, kind if traced else "link", title if traced else title + " · stop sequence only")
            previous = alight
        last = network.stop_points.get(journey.legs[-1].to_stop)
        if journey.exit and (exit_point := _door_points().get(journey.exit.door)) is not None:
            pin(exit_point, "door", journey.exit.door,
                who + f"Exit here · walk {duration(journey.exit.street_minutes)} to {meeting.meeting_point}")
            if last is not None and last != exit_point:
                line([last, exit_point], "link", who + "Platform to street exit · schematic")
            walk(exit_point, meeting.point,
                 who + f"Walk {duration(journey.exit.street_minutes)} to " + meeting.meeting_point, True)
        elif last is not None and last != meeting.point:
            line([last, meeting.point], "link", who + "Final walk · exit path unavailable")
    return markers, paths
