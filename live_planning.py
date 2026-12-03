"""Apply one batch of MTA predictions to an immutable service-day schedule."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

from citywide_transit import SubwayNetwork
from realtime import StopChange, TripChange
from routing import Connection
from service_time import Minutes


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


def _finished(run: Sequence[Connection], change: TripChange, now: Minutes | None) -> bool:
    """GTFS-RT permits reporting only an early train's actual terminal arrival."""
    last = run[-1]
    final = change.stops.get(last.to_stop)
    if now is None or final is None or change.cancelled:
        return False
    arrival = final.arrival
    if arrival is None and final.arrival_delay is not None:
        arrival = last.arrives + final.arrival_delay
    if arrival is None or arrival > now or any(c.from_stop == last.to_stop for c in run):
        return False
    if len(change.stops) > 1:
        # Check other observations against the early finish, allowing earlier
        # unreported stops to have run early too. Never expose those estimated times.
        early = replace(change, delay=arrival - last.arrives)
        if revise_run(run, early) is None:
            return False
    return True


@dataclass
class LivePlan:
    network: SubwayNetwork
    applied: dict[str, tuple[Connection, ...]]

def apply_updates(
    network: SubwayNetwork, changes: Mapping[str, TripChange], *, not_before: Minutes | None = None,
) -> LivePlan:
    """Build a request-local timetable; untouched trains retain their scheduled events."""
    applied = {}
    for train, change in changes.items():
        run = network.timetable.runs.get(train)
        if not run:
            continue
        if _finished(run, change, not_before):
            applied[train] = ()
            continue
        revised = revise_run(run, change)
        if revised is None:
            # Discard impossible timing, but honor independently reported skipped calls.
            skips = {s: StopChange(skipped=True) for s, u in change.stops.items() if u.skipped}
            if not skips:
                continue
            revised = revise_run(run, TripChange(stops=skips))
        if revised is not None and revised != run:
            applied[train] = revised
    adjusted = network.timetable.with_updates(applied, not_before=not_before)
    return LivePlan(replace(network, timetable=adjusted), applied)
