"""Combine street walks with known paths between station doors and platforms."""

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class DoorLink:
    """Minutes from door to platform on entry and from platform to door on exit."""

    door: str
    platform: str
    entry_minutes: int | None = None
    exit_minutes: int | None = None

    def __post_init__(self) -> None:
        for minutes in (self.entry_minutes, self.exit_minutes):
            if minutes is not None and minutes < 0:
                raise ValueError("Station walking times must be nonnegative.")


@dataclass(frozen=True)
class DoorWalk:
    door: str
    platform: str
    street_minutes: int
    station_minutes: int

    @property
    def minutes(self) -> int:
        return self.street_minutes + self.station_minutes


class StationAccess:
    """Index the doors connected to each scheduled train platform."""

    def __init__(self, links: Iterable[DoorLink], platforms: set[str]) -> None:
        self._platforms = frozenset(platforms)
        self._by_door: dict[str, list[DoorLink]] = {}
        links = tuple(links)
        platform_ids = self._platforms.union(link.platform for link in links)
        for link in links:
            if link.door in platform_ids:
                raise ValueError(f"{link.door!r} identifies both a door and a platform.")
            if link.platform in self._platforms:
                self._by_door.setdefault(link.door, []).append(link)

    def entrances(self, walks: dict[str, int]) -> tuple[dict[str, int], dict[str, DoorWalk]]:
        """Find the quickest walk from an origin to each boarding platform."""
        return self._resolve(walks, entering=True)

    def exits(self, walks: dict[str, int]) -> tuple[dict[str, int], dict[str, DoorWalk]]:
        """Find the quickest walk from each alighting platform to one meeting point."""
        return self._resolve(walks, entering=False)

    def _resolve(
        self, walks: dict[str, int], *, entering: bool,
    ) -> tuple[dict[str, int], dict[str, DoorWalk]]:
        times: dict[str, int] = {}
        best_doors: dict[str, DoorWalk] = {}
        for node, minutes in walks.items():
            if minutes < 0:
                raise ValueError("Walking times must be nonnegative.")
            if node in self._platforms:
                # A platform key already includes the complete endpoint walk.
                times[node] = minutes
                continue

            for link in self._by_door.get(node, ()):
                indoor = link.entry_minutes if entering else link.exit_minutes
                if indoor is None:
                    continue
                candidate = DoorWalk(node, link.platform, minutes, indoor)
                best = best_doors.get(link.platform)
                if best is None or (candidate.minutes, node) < (best.minutes, best.door):
                    best_doors[link.platform] = candidate

        via_door = {}
        for platform, walk in best_doors.items():
            if platform not in times or walk.minutes <= times[platform]:
                times[platform] = walk.minutes
                via_door[platform] = walk
        return times, via_door
