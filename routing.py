"""Scheduled routing. All times in a query use minutes on the same service-day clock."""

from bisect import bisect_left
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from copy import copy
from dataclasses import dataclass
from heapq import merge

from service_time import Minutes
from station_access import DoorLink, DoorWalk, StationAccess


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
    departs: Minutes
    arrives: Minutes
    can_board: bool = True
    can_alight: bool = True

    def __post_init__(self) -> None:
        if self.arrives <= self.departs:
            raise ValueError("A connection must arrive after it departs.")


@dataclass(frozen=True)
class Arrival:
    final_trip_id: str
    at_meeting_point: int


def can_continue(
    incoming: Leg | Connection, next_leg: Leg | Connection, transfer_minutes: Minutes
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

    leave_at: Minutes
    arrive_at: Minutes
    legs: tuple[Connection, ...]
    entrance: DoorWalk | None = None
    exit: DoorWalk | None = None


@dataclass(frozen=True)
class _Boarding:
    """The journey so far, at the platform where the rider can board."""
    leave_at: Minutes
    walked: Minutes
    previous: "_Ride | None"

    @property
    def priority(self) -> tuple[Minutes, Minutes]:
        return self.leave_at, -self.walked


@dataclass(frozen=True)
class _Ride:
    connection: Connection
    boarding: _Boarding


class Timetable:
    """One service day's trains, station doors, and directed platform transfers."""

    def __init__(
        self,
        connections: Iterable[Connection],
        *,
        transfer_minutes: Minutes = 2,
        door_links: Iterable[DoorLink] = (),
        platform_transfers: Mapping[tuple[str, str], Minutes] | None = None,
        same_platform_transfers: Mapping[str, Minutes | None] | None = None,
        search_window_minutes: Minutes | None = None,
    ) -> None:
        if transfer_minutes < 0:
            raise ValueError("Transfer time must be nonnegative.")
        self._transfer_minutes = transfer_minutes
        self._search_window = search_window_minutes
        self.not_before: Minutes | None = None
        self._same_transfers = dict(same_platform_transfers or {})
        if any(value is not None and value < 0 for value in self._same_transfers.values()):
            raise ValueError("Transfer time must be nonnegative.")
        self._transfers: dict[str, dict[str, Minutes]] = {}
        for (source, target), minutes in (platform_transfers or {}).items():
            if minutes < 0 or source == target:
                raise ValueError("An inter-platform walk needs two distinct platforms and nonnegative minutes.")
            self._transfers.setdefault(source, {})[target] = minutes

        events = []
        runs = defaultdict(list)
        platforms = set()
        for connection in connections:
            runs[connection.trip_id].append(connection)
            events.extend(self._ride_events(connection))
            platforms.update((connection.from_stop, connection.to_stop))
        self.runs = {tid: tuple(sorted(legs, key=lambda c: c.departs)) for tid, legs in runs.items()}
        events.sort(key=self._event_order)
        self._events = events
        self._station_access = StationAccess(door_links, platforms)

    @staticmethod
    def _event_order(event):
        # A completed transfer at 6:10 is usable by a train departing at 6:10.
        return event[0], event[2] is None

    def transfer_time(self, source: str, target: str) -> Minutes | None:
        if source == target:
            return self._same_transfers.get(source, self._transfer_minutes)
        return self._transfers.get(source, {}).get(target)

    def _ride_events(self, connection: Connection):
        yield connection.departs, connection, None
        if connection.can_alight:
            stop = connection.to_stop
            same = self.transfer_time(stop, stop)
            if same is not None:
                yield connection.arrives + same, connection, stop
            for platform, minutes in self._transfers.get(stop, {}).items():
                yield connection.arrives + minutes, connection, platform

    def with_updates(
        self, replacements: Mapping[str, Sequence[Connection]], *, not_before: Minutes | None,
    ) -> "Timetable":
        """Share station access and unchanged events with the service-day timetable."""
        result = copy(self)
        result.not_before = not_before
        if replacements:
            result.runs = {**self.runs, **replacements}
            unchanged = (event for event in self._events if event[1].trip_id not in replacements)
            changed = [event for run in replacements.values() for c in run for event in self._ride_events(c)]
            changed.sort(key=self._event_order)
            result._events = list(merge(unchanged, changed, key=self._event_order))
        return result

    def arrive_by(
        self,
        *,
        meet_by: Minutes,
        access_walks: Mapping[str, Minutes],
        exit_walks: Mapping[str, Minutes],
        direct_walk_minutes: Minutes | None = None,
    ) -> Journey | None:
        """Prefer latest departure, then earliest actual arrival, then least walking.

        At a named door, the supplied walking time covers the street portion.
        A platform key supplies the full endpoint walk directly. Inter-platform
        transfer times cover the whole walk; the same-platform buffer is waiting.
        """
        start = 0
        if self.not_before is not None:
            if meet_by < self.not_before:
                return None
            start = bisect_left(self._events, (self.not_before,))
        if self._search_window:
            cutoff = meet_by - self._search_window
            start_index = bisect_left(self._events, (cutoff,))
            if start_index > start:
                result = self._scan(meet_by, access_walks, exit_walks, direct_walk_minutes, start_index)
                # A ride boarded before the cutoff cannot depart home later.
                if result is not None and result.leave_at >= cutoff:
                    return result
        return self._scan(meet_by, access_walks, exit_walks, direct_walk_minutes, start)

    def _scan(
        self, meet_by: Minutes, access_walks: Mapping[str, Minutes], exit_walks: Mapping[str, Minutes],
        direct_walk_minutes: Minutes | None, start_index: int,
    ) -> Journey | None:
        access_times, entrances = self._station_access.entrances(access_walks)
        exit_times, exits = self._station_access.exits(exit_walks)
        best_score = None
        best_ride = None
        if direct_walk_minutes is not None:
            if direct_walk_minutes < 0:
                raise ValueError("Walking times must be nonnegative.")
            best_score = (meet_by - direct_walk_minutes, -meet_by, -direct_walk_minutes)

        reached: dict[Connection, _Ride] = {}
        ready_at_stop: dict[str, _Boarding] = {}
        onboard: dict[str, _Ride | None] = {}
        for index in range(start_index, len(self._events)):
            time, connection, transfer_platform = self._events[index]
            if time > meet_by:
                break
            if transfer_platform is not None:
                ride = reached.get(connection)
                if ride is None:
                    continue
                walk = 0 if transfer_platform == connection.to_stop else time - connection.arrives
                ready = _Boarding(ride.boarding.leave_at, ride.boarding.walked + walk, ride)
                current = ready_at_stop.get(transfer_platform)
                if current is None or ready.priority > current.priority:
                    ready_at_stop[transfer_platform] = ready
                continue

            # All boarding choices take this exact train. The one that lets
            # the rider leave home latest can reach every subsequent connection.
            options = []
            access = access_times.get(connection.from_stop)
            if connection.can_board and access is not None:
                options.append(_Boarding(time - access, access, None))
            through = onboard.get(connection.trip_id)
            if (
                through
                and through.connection.to_stop == connection.from_stop
                and can_continue(through.connection, connection, self._transfer_minutes)
            ):
                options.append(_Boarding(through.boarding.leave_at, through.boarding.walked, through))
            transfer = ready_at_stop.get(connection.from_stop)
            if connection.can_board and transfer:
                options.append(transfer)
            boarding = max(options, key=lambda option: option.priority, default=None)
            if boarding is None:
                onboard[connection.trip_id] = None
                continue
            ride = _Ride(connection, boarding)
            reached[connection] = onboard[connection.trip_id] = ride

            final_walk = exit_times.get(connection.to_stop)
            if connection.can_alight and final_walk is not None:
                arrival = connection.arrives + final_walk
                score = (boarding.leave_at, -arrival, -(boarding.walked + final_walk))
                if arrival <= meet_by and (best_score is None or score > best_score):
                    best_score, best_ride = score, ride

        # If even the latest departure is too early, every other candidate is too early.
        if best_score is None or (self.not_before is not None and best_score[0] < self.not_before):
            return None
        legs = []
        while best_ride is not None:
            legs.append(best_ride.connection)
            best_ride = best_ride.boarding.previous
        legs.reverse()
        leave_at, negative_arrival, _ = best_score
        entrance = entrances.get(legs[0].from_stop) if legs else None
        exit_walk = exits.get(legs[-1].to_stop) if legs else None
        return Journey(leave_at, -negative_arrival, tuple(legs), entrance, exit_walk)
