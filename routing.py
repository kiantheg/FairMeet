"""One rider and one junction. Times are whole minutes after 6:00 p.m."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Leg:
    trip_id: str
    departs: int
    arrives: int


@dataclass(frozen=True)
class Arrival:
    final_trip_id: str
    at_meeting_point: int


def can_continue(incoming: Leg, next_leg: Leg, transfer_minutes: int) -> bool:
    """Can the rider take next_leg after reaching Junction on incoming?"""
    ready_to_board = incoming.arrives
    if incoming.trip_id != next_leg.trip_id:
        ready_to_board += transfer_minutes
    return ready_to_board <= next_leg.departs


def route_via_junction(
    *,
    leave_origin: int,
    walk_to_platform: int,
    incoming: Leg,
    onward: list[Leg],
    transfer_minutes: int,
    walk_to_meeting_point: int,
) -> Arrival:
    """Return the earliest arrival using the given incoming leg and common exit."""
    if leave_origin + walk_to_platform > incoming.departs:
        raise ValueError("The rider cannot reach the incoming train in time.")

    feasible = [leg for leg in onward if can_continue(incoming, leg, transfer_minutes)]
    if not feasible:
        raise ValueError("No onward train is reachable.")

    best = min(feasible, key=lambda leg: leg.arrives)
    return Arrival(best.trip_id, best.arrives + walk_to_meeting_point)
