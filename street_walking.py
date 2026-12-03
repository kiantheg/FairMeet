"""A timed walk with ordered directions between its endpoints."""

from dataclasses import dataclass

from service_time import Minutes


@dataclass(frozen=True)
class StreetWalk:
    minutes: Minutes
    nodes: tuple[str, ...]
