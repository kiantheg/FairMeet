"""Public meeting points for NYC neighborhoods. Refresh with scripts/build_meeting_areas.py."""

import csv
from dataclasses import dataclass
from functools import cache
from pathlib import Path


@dataclass(frozen=True, slots=True)
class Area:
    id: str
    name: str
    point: tuple[float, float]
    meeting_point: str
    borough: str


@cache
def meeting_areas() -> tuple[Area, ...]:
    path = Path(__file__).with_name("data") / "meeting-areas.csv"
    with path.open(encoding="utf-8", newline="") as source:
        return tuple(Area(row["id"], row["name"], (float(row["latitude"]), float(row["longitude"])),
                          row["meeting_point"], row["borough"]) for row in csv.DictReader(source))
