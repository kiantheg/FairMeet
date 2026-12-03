"""Apply one batch of MTA predictions to an immutable service-day schedule."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby

from citywide_transit import SubwayNetwork
from realtime import StopChange, TripChange
from routing import Connection, Journey
from service_time import Minutes, clock_time, duration


_NO_CHANGE = StopChange()


def _offset(scheduled: Minutes, absolute: Minutes | None, relative: Minutes | None, inherited: Minutes) -> Minutes:
    if absolute is not None:
        return absolute - scheduled
    return inherited if relative is None else relative


def revise_run(run: Sequence[Connection], change: TripChange) -> tuple[Connection, ...] | None:
    """Rebuild one run in stop order; None marks inconsistent timestamps."""
    if change.cancelled or not run:
        return ()
    # A directional stop ID alone cannot identify which visit to a loop stop changed.
    visits = Counter([run[0].from_stop, *(leg.to_stop for leg in run)])
    stops = {s: update for s, update in change.stops.items() if visits[s] == 1}
    delay = change.delay or 0
    revised = []
    for leg in run:
        start = stops.get(leg.from_stop, _NO_CHANGE)
        end = stops.get(leg.to_stop, _NO_CHANGE)
        if start.no_data:
            delay = 0
        elif not start.skipped:
            delay = _offset(leg.departs, start.departure, start.departure_delay, delay)
        departs = leg.departs + delay
        if end.no_data:
            delay = 0
        elif not end.skipped:
            delay = _offset(leg.arrives, end.arrival, end.arrival_delay, delay)
        arrives = leg.arrives + delay
        if arrives <= departs or (revised and revised[-1].arrives > departs):
            return None
        revised.append(replace(leg, departs=departs, arrives=arrives,
                               can_board=leg.can_board and not start.skipped,
                               can_alight=leg.can_alight and not end.skipped))
    return tuple(revised)


def scheduled_from(network: SubwayNetwork, not_before: Minutes | None) -> SubwayNetwork:
    """Compare scheduled and live trips with the same earliest possible departure."""
    return replace(network, timetable=network.timetable.with_updates({}, not_before=not_before))


def _finished_at(run: Sequence[Connection], change: TripChange, now: Minutes | None) -> Minutes | None:
    """GTFS-RT permits reporting only an early train's actual terminal arrival."""
    last = run[-1]
    final = change.stops.get(last.to_stop)
    if now is None or final is None or change.cancelled:
        return None
    arrival = final.arrival
    if arrival is None and final.arrival_delay is not None:
        arrival = last.arrives + final.arrival_delay
    if arrival is None or arrival > now or any(c.from_stop == last.to_stop for c in run):
        return None
    if len(change.stops) > 1:
        # Check other observations against the early finish, allowing earlier
        # unreported stops to have run early too. Never expose those estimated times.
        early = replace(change, delay=arrival - last.arrives)
        if revise_run(run, early) is None:
            return None
    return arrival


@dataclass
class LivePlan:
    scheduled: SubwayNetwork
    network: SubwayNetwork
    applied: dict[str, tuple[Connection, ...]]
    ignored_timing: set[str]
    finished_at: dict[str, Minutes]

    def _versions(self, leg: Connection) -> tuple[Connection, Connection | None]:
        if leg.trip_id not in self.applied:
            return leg, leg
        for old, new in zip(self.scheduled.timetable.runs[leg.trip_id], self.applied[leg.trip_id]):
            if leg == old or leg == new:
                return old, new
        return leg, None

    def describe(self, journey: Journey | None, *, clock=clock_time) -> tuple[str, ...]:
        """Explain the boarding, transfer and alighting changes relevant to this journey."""
        if journey is None:
            return ()
        reasons = []
        stops = self.network.stop_names
        previous = None
        for train, legs in groupby(journey.legs, key=lambda c: c.trip_id):
            run = list(legs)
            old_start, start = self._versions(run[0])
            old_end, end = self._versions(run[-1])
            line = self.network.route_names[self.network.trip_routes[train]]
            if start is None:
                if train in self.finished_at:
                    reasons.append(f"The {line} already reached its final stop at {clock(self.finished_at[train])}.")
                else:
                    reasons.append(f"The {line} train scheduled at {clock(old_start.departs)} was cancelled.")
                previous = None
                continue
            board = stops.get(start.from_stop, start.from_stop)
            exit_stop = stops.get(end.to_stop, end.to_stop)
            if old_start.can_board and not start.can_board:
                reasons.append(f"The {line} skips the boarding stop at {board}.")
            elif start.departs != old_start.departs:
                reasons.append(f"The {line} leaves {board} at {clock(start.departs)} "
                               f"(scheduled {clock(old_start.departs)}).")
            if previous and previous.can_alight and start.can_board:
                minutes = self.network.timetable.transfer_time(previous.to_stop, start.from_stop)
                if minutes is not None and previous.arrives + minutes > start.departs:
                    reasons.append(f"The {duration(minutes)} transfer reaches the platform at "
                                   f"{clock(previous.arrives + minutes)}, after the {line} leaves at "
                                   f"{clock(start.departs)}.")
            if old_end.can_alight and not end.can_alight:
                reasons.append(f"The {line} skips the alighting stop at {exit_stop}.")
            elif end.arrives != old_end.arrives:
                reasons.append(f"The {line} reaches {exit_stop} at {clock(end.arrives)} "
                               f"(scheduled {clock(old_end.arrives)}).")
            previous = end
        return tuple(reasons)


def apply_updates(
    network: SubwayNetwork, changes: Mapping[str, TripChange], *, not_before: Minutes | None = None,
) -> LivePlan:
    """Build a request-local timetable; untouched trains retain their scheduled events."""
    applied = {}
    ignored_timing = set()
    finished_at = {}
    for train, change in changes.items():
        run = network.timetable.runs.get(train)
        if not run:
            continue
        finished = _finished_at(run, change, not_before)
        if finished is not None:
            finished_at[train] = finished
            applied[train] = ()
            continue
        revised = revise_run(run, change)
        if revised is None:
            # Discard impossible timing, but honor independently reported skipped calls.
            ignored_timing.add(train)
            skips = {s: StopChange(skipped=True) for s, u in change.stops.items() if u.skipped}
            if not skips:
                continue
            revised = revise_run(run, TripChange(stops=skips))
        if revised is not None and revised != run:
            applied[train] = revised
    adjusted = network.timetable.with_updates(applied, not_before=not_before)
    return LivePlan(network, replace(network, timetable=adjusted), applied, ignored_timing, finished_at)
