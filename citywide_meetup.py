"""Rank the existing public meeting points for friends starting at subway platforms."""

from collections.abc import Sequence

from citywide_transit import SubwayNetwork
from mta_landmarks import DOOR_LINKS, mapped_areas
from planner import AreaResult, Rider, rank_results, reachable_areas
from service_time import Minutes
from valhalla_walks import load_exit_walks


def station_meetup_options(network: SubwayNetwork, station_ids: Sequence[str], meet_by: Minutes) -> dict[str, AreaResult]:
    if isinstance(station_ids, str) or len(station_ids) != 3:
        raise ValueError("Choose one starting station for each of three friends.")
    areas = mapped_areas(load_exit_walks())
    riders = []
    for number, station in enumerate(station_ids, 1):
        if station not in network.platforms:
            raise ValueError(f"Friend {number} needs a station served on the selected date.")
        access = network.station_walks(station)
        # Someone already on a destination platform can walk straight out.
        direct = {}
        for area in areas:
            times = [access[link.platform] + link.exit_minutes + area.exit_walks[link.door] for link in DOOR_LINKS
                     if link.platform in access and link.door in area.exit_walks and link.exit_minutes is not None]
            if times:
                direct[area.name] = min(times)
        riders.append(Rider(f"Friend {number}", access, direct))
    return reachable_areas(network.timetable, riders, areas, meet_by=meet_by)


def plan_station_meetup(network: SubwayNetwork, station_ids: Sequence[str], meet_by: Minutes) -> list[AreaResult]:
    return rank_results(station_meetup_options(network, station_ids, meet_by))
