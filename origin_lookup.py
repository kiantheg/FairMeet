"""Resolve a typed NYC start to (latitude, longitude), without retaining the query."""

import json
import re
from functools import cache
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from corridor_places import PUBLIC_PINS
from gtfs import corridor_stops
from mta_landmarks import JO_START, LUIS_START, MAYA_START, PARK, TERMINAL_ENTRANCE
from origin_walks import ENTRANCE_PINS, TYPED_DOOR_LINKS


GEOSEARCH = "https://geosearch.planninglabs.nyc/v2/search"
BOROUGHS = {"Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island"}
LANDMARKS = {
    MAYA_START: ("Public Theater", "The Public Theater"),
    LUIS_START: ("The Morgan", "Morgan Library", "The Morgan Library",
                 "Morgan Library and Museum", "The Morgan Library and Museum"),
    JO_START: ("St Bart's", "St Bart's Church", "St Bartholomew's Church", "Saint Bartholomew's Church"),
    TERMINAL_ENTRANCE: ("Grand Central", "Grand Central Terminal"),
    PARK.meeting_point: ("Madison Square Park",),
}
WORDS = {"st": "street", "ave": "avenue", "av": "avenue", "blvd": "boulevard",
         "pl": "place", "sq": "square", "rd": "road", "dr": "drive",
         "w": "west", "e": "east", "n": "north", "s": "south"}
WORDS.update({word: str(i) for i, word in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), start=1)})


def _normalize(value: str) -> str:
    value = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", value.casefold())
    words = re.findall(r"[a-z0-9]+", value.replace("&", " and ").replace("'", "").replace("’", ""))
    return " ".join(WORDS.get(word, word) for word in words)


def _matches(query: str, name: str, borough: str, postcode: str = "", *, station: bool = False) -> bool:
    """Require the whole place name and honor every supplied location qualifier."""
    place = _normalize(name)
    if query == place:
        return True
    if not query.startswith(place + " "):
        return False
    qualifiers = [borough.lower(), "new york city", "new york", "nyc", "ny", "usa", "united states"]
    if borough == "Bronx":
        qualifiers.append("the bronx")
    if postcode:
        qualifiers.append(postcode)
    if station:
        qualifiers.extend(("station", "subway", "6", "6 train", "6 line"))
    suffix = "|".join(re.escape(part) for part in qualifiers)
    return re.fullmatch(rf"(?: (?:{suffix}))+", query[len(place):]) is not None


@cache
def _stations() -> dict[str, tuple[float, float]]:
    """Use a street entrance where verified, otherwise the MTA's station point."""
    doors = {}
    for link in TYPED_DOOR_LINKS:
        if link.entry_minutes is not None:
            doors.setdefault(link.platform[:-1], ENTRANCE_PINS[link.door])
    stations = {}
    for stop in corridor_stops():
        if stop["location_type"] == "1":
            point = doors.get(stop["stop_id"], (float(stop["stop_lat"]), float(stop["stop_lon"])))
            name = stop["stop_name"]
            # A campus named in a station name is also a distinct destination.
            aliases = [name, name.split("-")[0]]
            if name == "14 St-Union Sq":
                aliases.append("Union Square")
            for alias in aliases:
                stations[alias] = point
    return stations


def resolve_origin(query: str) -> tuple[float, float]:
    """Try known public entrances, then exact NYC GeoSearch address or venue matches."""
    text = _normalize(query)
    if not text:
        raise ValueError("Enter an NYC address, station, or landmark.")
    for label, aliases in LANDMARKS.items():
        if any(_matches(text, name, "Manhattan") for name in (label, *aliases)):
            return PUBLIC_PINS[label]
    for name, point in _stations().items():
        if _matches(text, name, "Manhattan", station=True):
            return point

    url = GEOSEARCH + "?" + urlencode({"text": query.strip(), "size": 25})
    request = Request(url, headers={"User-Agent": "FairMeet/0.1", "Accept": "application/json"})
    points = set()
    try:
        with urlopen(request, timeout=10) as response:
            features = json.load(response)["features"]
        for feature in features:
            props, geometry = feature["properties"], feature["geometry"]
            if not isinstance(props, dict) or not isinstance(geometry, dict):
                continue
            name = props.get("name")
            borough = props.get("borough")
            if not isinstance(name, str) or borough not in BOROUGHS or geometry.get("type") != "Point":
                continue
            if _matches(text, name, borough, props.get("postalcode", "")):
                lon, lat = geometry["coordinates"]
                if 40.47 <= lat <= 40.93 and -74.27 <= lon <= -73.69:
                    points.add((lat, lon))
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        # URLs and upstream exceptions can contain the submitted address.
        raise ValueError("NYC address lookup is unavailable. Try again shortly.") from None
    if not points:
        raise ValueError("No exact NYC match. Try a street address with its borough or ZIP code.")
    if len(points) > 1:
        raise ValueError("Several NYC locations match. Add the borough, ZIP code, or street address.")
    return points.pop()
