"""Scheduled routing. All times in a query use the same integer-minute clock."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Leg:
    trip_id: str
    departs: int
    arrives: int


@dataclass(frozen=True)
class Connection:
    """One scheduled stop-to-stop movement of a specific train run."""

    trip_id: str
    from_stop: str
    to_stop: str
    departs: int
    arrives: int

    def __post_init__(self) -> None:
        if self.arrives <= self.departs:
            raise ValueError("A connection must arrive after it departs.")


@dataclass(frozen=True)
class Arrival:
    final_trip_id: str
    at_meeting_point: int


def can_continue(
    incoming: Leg | Connection, next_leg: Leg | Connection, transfer_minutes: int
) -> bool:
    """For legs meeting at one stop, is there enough time between the trains?"""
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


@dataclass(frozen=True)
class Journey:
    """Door-to-meeting-point journey. An empty tuple of legs means walk all the way."""

    leave_at: int
    arrive_at: int
    legs: tuple[Connection, ...]


@dataclass(frozen=True)
class _Ride:
    """Link to the preceding ride so we only reconstruct the winning journey."""

    connection: Connection
    leave_at: int
    previous: "_Ride | None"


class Timetable:
    """One service day's train runs, with a fixed platform transfer time."""

    def __init__(self, connections: Iterable[Connection], *, transfer_minutes: int = 2) -> None:
        if transfer_minutes < 0:
            raise ValueError("Transfer time must be nonnegative.")
        self._transfer_minutes = transfer_minutes
        events = []
        for connection in connections:
            events.append((connection.departs, True, connection))
            events.append((connection.arrives + transfer_minutes, False, connection))
        # A completed transfer at 6:10 is usable by a train departing at 6:10.
        self._events = sorted(events, key=lambda event: (event[0], event[1]))

    def arrive_by(
        self,
        *,
        meet_by: int,
        access_walks: dict[str, int],
        exit_walks: dict[str, int],
        direct_walk_minutes: int | None = None,
    ) -> Journey | None:
        """Maximize departure time, then minimize actual arrival at the meeting point.

        Access walks reach boarding platforms. Exit walks reach the same public
        meeting point from alighting platforms. Omit an unavailable walk.
        """
        walks = [*access_walks.values(), *exit_walks.values()]
        best_score = None
        best_ride = None
        if direct_walk_minutes is not None:
            walks.append(direct_walk_minutes)
            best_score = (meet_by - direct_walk_minutes, -meet_by)
        if any(minutes < 0 for minutes in walks):
            raise ValueError("Walking times must be nonnegative.")

        pending: dict[Connection, _Ride] = {}
        ready_at_stop: dict[str, _Ride] = {}
        onboard: dict[str, _Ride | None] = {}
        for time, is_departure, connection in self._events:
            if time > meet_by:
                break
            if not is_departure:
                ride = pending.pop(connection, None)
                current = ready_at_stop.get(connection.to_stop)
                if ride and (current is None or ride.leave_at > current.leave_at):
                    ready_at_stop[connection.to_stop] = ride
                continue

            # All boarding choices take this exact train. The one that lets
            # the rider leave home latest can reach every subsequent connection.
            options = []
            access = access_walks.get(connection.from_stop)
            if access is not None:
                options.append(_Ride(connection, time - access, None))
            through = onboard.get(connection.trip_id)
            if (
                through
                and through.connection.to_stop == connection.from_stop
                and can_continue(through.connection, connection, self._transfer_minutes)
            ):
                options.append(_Ride(connection, through.leave_at, through))
            transfer = ready_at_stop.get(connection.from_stop)
            if transfer:
                options.append(_Ride(connection, transfer.leave_at, transfer))
            ride = max(options, key=lambda option: option.leave_at, default=None)
            onboard[connection.trip_id] = ride
            if ride is None:
                continue
            pending[connection] = ride

            final_walk = exit_walks.get(connection.to_stop)
            if final_walk is not None:
                arrival = connection.arrives + final_walk
                score = (ride.leave_at, -arrival)
                if arrival <= meet_by and (best_score is None or score > best_score):
                    best_score, best_ride = score, ride

        if best_score is None:
            return None
        legs = []
        while best_ride is not None:
            legs.append(best_ride.connection)
            best_ride = best_ride.previous
        leave_at, negative_arrival = best_score
        return Journey(leave_at, -negative_arrival, tuple(reversed(legs)))
