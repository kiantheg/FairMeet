"""Shortest walks through a small map of public pedestrian links."""

from collections.abc import Iterable
from dataclasses import dataclass
from heapq import heappop, heappush

from service_time import Minutes


@dataclass(frozen=True)
class StreetWalk:
    minutes: Minutes
    nodes: tuple[str, ...]


class StreetMap:
    """Each segment can be walked in either direction for its estimated time."""

    def __init__(self, edges: Iterable[tuple[str, str, int]]) -> None:
        self._neighbors: dict[str, list[tuple[str, int]]] = {}
        for start, end, minutes in edges:
            if type(minutes) is not int or minutes < 0:
                raise ValueError("Street walking times must be nonnegative whole minutes.")
            self._neighbors.setdefault(start, []).append((end, minutes))
            self._neighbors.setdefault(end, []).append((start, minutes))

    def walks_from(self, origin: str) -> dict[str, StreetWalk]:
        """Find the shortest walk from a mapped origin to every reachable node."""
        if origin not in self._neighbors:
            return {}
        walks = {origin: StreetWalk(0, (origin,))}
        queue = [(0, origin)]
        while queue:
            elapsed, node = heappop(queue)
            walk = walks[node]
            if elapsed != walk.minutes:
                continue
            for neighbor, minutes in self._neighbors[node]:
                arrival = elapsed + minutes
                previous = walks.get(neighbor)
                if previous is None or arrival < previous.minutes:
                    walks[neighbor] = StreetWalk(arrival, walk.nodes + (neighbor,))
                    heappush(queue, (arrival, neighbor))
        return walks
