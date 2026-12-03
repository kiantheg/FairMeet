"""Resolve an NYC starting address without retaining it or exposing it in errors."""

import json
import re
import unicodedata
from http.client import HTTPException
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from places import PLACES


GEOSEARCH = "https://geosearch.planninglabs.nyc/v2/search"
BOROUGHS = {"Manhattan", "Bronx", "Brooklyn", "Queens", "Staten Island"}
# Queens mailing cities can differ from GeoSearch neighborhoods. For example,
# NYSCI uses Corona, while its address point falls inside Flushing Meadows.
# NYS Address Points, distinct ZipCode/ZipName pairs for Queens County:
# https://nysgeohub.ny.gov/arcgis/rest/services/Address/NYS_Address_Points/MapServer/0
QUEENS_POSTAL_CITY = {zipcode: city for city, codes in {
    "Floral Park": "11001",
    "Glen Oaks": "11004",
    "New Hyde Park": "11040",
    "Long Island City": "11101 11109",
    "Astoria": "11102 11103 11105 11106",
    "Sunnyside": "11104",
    "Flushing": "11354 11355 11358 11367",
    "College Point": "11356",
    "Whitestone": "11357",
    "Bayside": "11359 11360 11361",
    "Little Neck": "11362 11363",
    "Oakland Gardens": "11364",
    "Fresh Meadows": "11365 11366",
    "Corona": "11368",
    "East Elmhurst": "11369 11370",
    "Jackson Heights": "11372",
    "Elmhurst": "11373",
    "Rego Park": "11374",
    "Forest Hills": "11375",
    "Woodside": "11377",
    "Maspeth": "11378",
    "Middle Village": "11379",
    "Ridgewood": "11385",
    "Cambria Heights": "11411",
    "Saint Albans": "11412",
    "Springfield Gardens": "11413",
    "Howard Beach": "11414",
    "Kew Gardens": "11415",
    "Ozone Park": "11416 11417",
    "Richmond Hill": "11418",
    "South Richmond Hill": "11419",
    "South Ozone Park": "11420",
    "Woodhaven": "11421",
    "Rosedale": "11422",
    "Hollis": "11423",
    "Jamaica": "11424 11430 11432 11433 11434 11435 11436",
    "Bellerose": "11426",
    "Queens Village": "11427 11428 11429",
    "Far Rockaway": "11691 11693",
    "Arverne": "11692",
    "Rockaway Park": "11694",
    "Breezy Point": "11697",
}.items() for zipcode in codes.split()}

WORDS = {"st": "street", "ave": "avenue", "av": "avenue", "blvd": "boulevard",
         "pl": "place", "sq": "square", "rd": "road", "dr": "drive", "ln": "lane",
         "ct": "court", "pkwy": "parkway", "hwy": "highway", "ter": "terrace",
         "w": "west", "e": "east", "n": "north", "s": "south"}
WORDS.update({word: str(i) for i, word in enumerate(
    "first second third fourth fifth sixth seventh eighth ninth tenth eleventh twelfth".split(), start=1)})


def _normalize(value: str) -> str:
    value = unicodedata.normalize("NFKD", value.casefold()).encode("ascii", "ignore").decode()
    value = re.sub(r"(?<=\d)(?:st|nd|rd|th)\b", "", value)
    words = re.findall(r"[a-z0-9]+", value.replace("&", " and ").replace("'", ""))
    return " ".join(WORDS.get(word, word) for word in words)


def _matches(query: str, name: str, borough: str, *details: str) -> bool:
    """A candidate must agree with the street number, name, and supplied qualifiers."""
    place = _normalize(name)
    if query == place:
        return True
    if not place or not query.startswith(place + " "):
        return False
    qualifiers = [borough, "New York City", "New York", "NYC", "NY", "USA", "United States", *details]
    if borough == "Bronx":
        qualifiers.append("the Bronx")
    suffix = "|".join(re.escape(_normalize(q)) for q in qualifiers if isinstance(q, str) and q.strip())
    return re.fullmatch(rf"(?: (?:{suffix}))+", query[len(place):]) is not None


def resolve_origin(query: str) -> tuple[float, float]:
    # Apartment and suite numbers do not change which street entrance to start from.
    street = re.sub(r"(?:,?\s+(?:(?:apt|apartment|suite|ste|unit)\b\.?\s*#?\s*|#\s*)"
                    r"[\w-]+)(?=\s*(?:,|$))", "", query.strip(), flags=re.I)
    text = _normalize(re.sub(r"\b(\d{5})-\d{4}\b", r"\1", street))
    if not text:
        raise ValueError("Enter an NYC street address.")
    for place in PLACES:
        if _matches(text, place.landmark, place.borough):
            return place.point

    request = Request(GEOSEARCH + "?" + urlencode({"text": street, "size": 25, "private": "true"}),
                      headers={"User-Agent": "FairMeet/0.2", "Accept": "application/json"})
    points = set()
    try:
        with urlopen(request, timeout=10) as response:
            features = json.load(response)["features"]
        if not isinstance(features, list):
            raise ValueError
        for feature in features:
            if not isinstance(feature, dict):
                continue
            props, geometry = feature.get("properties"), feature.get("geometry")
            if not isinstance(props, dict) or not isinstance(geometry, dict) or geometry.get("type") != "Point":
                continue
            name, borough = props.get("name"), props.get("borough")
            if not isinstance(name, str) or not isinstance(borough, str) or borough not in BOROUGHS:
                continue
            # Queens addresses can appear on mail with or without a house-number hyphen.
            names = [name]
            zipcode = props.get("postalcode")
            qualifiers = [props.get("neighbourhood"), zipcode]
            if borough == "Queens":
                if isinstance(zipcode, str):
                    qualifiers.append(QUEENS_POSTAL_CITY.get(zipcode))
                names.append(re.sub(r"^(\d+)-(\d+)\b", r"\1\2", name))
            if not any(_matches(text, n, borough, *qualifiers) for n in names):
                continue
            coords = geometry.get("coordinates")
            if isinstance(coords, list) and len(coords) == 2 and all(isinstance(v, (float, int)) for v in coords):
                lon, lat = coords
                if 40.47 <= lat <= 40.93 and -74.27 <= lon <= -73.69:
                    points.add((lat, lon))
    except (OSError, HTTPException, ValueError, TypeError, KeyError):
        raise ValueError("NYC address lookup is unavailable. Try again shortly.") from None
    if not points:
        raise ValueError("No exact NYC match. Try the street address with its borough or ZIP code.")
    if len(points) > 1:
        raise ValueError("Several NYC locations match. Add the borough or ZIP code.")
    return points.pop()
