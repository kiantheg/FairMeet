"""Find public NYC food and coffee destinations from live sources."""

import csv
import gzip
import io
import json
import os
import re
import unicodedata
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from functools import cache, lru_cache
from http.client import HTTPException
from itertools import groupby
from time import monotonic
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from city_walks import Point, _km


NEARBY_RADIUS_KM = 1
CITY = "https://data.cityofnewyork.us/resource/"
FSQ_SEARCH = "https://places-api.foursquare.com/places/search"
# Parent category IDs from https://docs.foursquare.com/data-products/docs/categories
FSQ_RESTAURANTS = "4d4b7105d754a06374d81259"
FSQ_CAFES = "63be6904847c3692a84b9bb6"
YELP_SEARCH = "https://api.yelp.com/v3/businesses/search"
BOROUGHS = {"Bronx", "Brooklyn", "Manhattan", "Queens", "Staten Island"}
CATEGORIES = {"All": "restaurants,coffee,cafes", "Food": "restaurants", "Coffee": "coffee,cafes"}
# These entries occur in the city's food-service inspection dataset but are
# typically restricted to patrons of an institution, ticketed event or airport.
RESTRICTED = re.compile(r"\b(?:cafeteria|commissary|catering|employee|faculty|school|"
                        r"hospital|stadium|concessions?|theatres?|theaters?|music hall|airport|jfk terminal|laguardia terminal)\b", re.I)


@dataclass(frozen=True, slots=True)
class Venue:
    id: str
    name: str
    point: Point
    kind: str
    address: str
    borough: str
    rating: float | None = None
    review_count: int | None = None
    source: str = "NYC Health"
    url: str = ""
    open_at_meetup: bool | None = None
    foursquare_rating: float | None = None
    foursquare_count: int | None = None
    foursquare_url: str = ""

    @property
    def ranking_rating(self) -> float:
        return self.rating if self.rating is not None else (self.foursquare_rating or 0) / 2

    @property
    def ranking_count(self) -> int:
        return (self.review_count if self.rating is not None else self.foursquare_count) or 0


@dataclass(frozen=True)
class VenueSearch:
    venues: tuple[Venue, ...]
    source: str
    notice: str = ""


def _fetch(url, params, *, bearer=None):
    headers = {"User-Agent": "FairMeet/1.0", "Accept-Encoding": "gzip"}
    if url == FSQ_SEARCH:
        headers["X-Places-Api-Version"] = "2025-06-17"
    if bearer:
        headers["Authorization"] = f"Bearer {bearer}"
    request = Request(url + "?" + urlencode(params), headers=headers)
    with urlopen(request, timeout=30 if url.startswith(CITY) else 10) as response:
        body = response.read()
        return gzip.decompress(body) if response.headers.get("Content-Encoding") == "gzip" else body


def _city_rows():
    fields = "camis,dba,boro,building,street,zipcode,cuisine_description,latitude,longitude,action"
    params = {"$select": fields + ",max(inspection_date) as inspected",
              "$where": "inspection_date > '1900-01-01' AND latitude > 40 AND longitude < -73",
              "$group": fields, "$order": fields, "$limit": 50000}
    offset = 0
    while True:
        raw = _fetch(CITY + "43nn-pn8j.csv", {**params, "$offset": offset})
        page = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")))
        if not set((fields + ",inspected").split(",")).issubset(page.fieldnames or ()):
            raise ValueError("Unexpected NYC restaurant data.")
        count = 0
        for count, row in enumerate(page, start=1):
            if None not in row and None not in row.values():
                yield row
        if count < params["$limit"]:
            return
        offset += count


def _city_venues(rows):
    # Socrata groups violations per inspection action and orders by CAMIS. A
    # restaurant under a closure order is eligible again after a later reopening.
    for camis, history in groupby(rows, key=lambda row: row["camis"]):
        records = list(history)
        row = max(records, key=lambda r: r["inspected"])
        closed = max((r["inspected"] for r in records if "closed" in r["action"].lower()), default="")
        opened = max((r["inspected"] for r in records if "re-opened" in r["action"].lower()), default="")
        name = row["dba"].strip()
        cuisine = row["cuisine_description"]
        street = " ".join(row["street"].split()).title()
        number = row["building"].strip()
        if (not camis.isdigit() or row["boro"] not in BOROUGHS or not name or name in {"N/A", "TBD"}
                or not number or not street or RESTRICTED.search(f"{name} {street}")
                or not cuisine or cuisine in {"Other", "Not Listed/Not Applicable"}
                or (closed and opened <= closed)):
            continue
        try:
            lat, lon = float(row["latitude"]), float(row["longitude"])
        except (TypeError, ValueError):
            continue
        if not (40.48 < lat < 40.93 and -74.27 < lon < -73.69):
            continue
        kind = "Coffee" if cuisine == "Coffee/Tea" else "Food"
        address = f"{number} {street}, {row['boro']} {row['zipcode']}".strip()
        yield Venue("nyc:" + camis, name, (lat, lon), kind, address, row["boro"],
                    url="https://a816-health.nyc.gov/ABCEatsRestaurants/#!/Search/" + camis)


@lru_cache(maxsize=1)
def _directory(hour):
    # Only the public, whole-city snapshot enters this cache.
    locations = {(v.name.casefold(), v.address): v for v in _city_venues(_city_rows())}
    return tuple(locations.values())


@cache
def _borough_shapes():
    params = {"$select": "boroname,simplify_preserve_topology(the_geom,0.0001) as boundary"}
    shapes = []
    for row in json.loads(_fetch(CITY + "gthc-hcne.json", params)):
        for rings in row["boundary"]["coordinates"]:
            xs, ys = zip(*rings[0])
            shapes.append((row["boroname"], (min(xs), min(ys), max(xs), max(ys)), rings))
    if {borough for borough, _, _ in shapes} != BOROUGHS:
        raise ValueError("Incomplete NYC borough boundaries.")
    return shapes


def _borough(point, shapes):
    # Mailing-city names and border ZIP codes extend into Nassau and Westchester.
    lat, lon = point
    for borough, (west, south, east, north), rings in shapes:
        if west <= lon <= east and south <= lat <= north:
            inside = False
            for ring in rings:
                for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                    if (y1 > lat) != (y2 > lat) and lon < x1 + (x2 - x1) * (lat - y1) / (y2 - y1):
                        inside = not inside
            if inside:
                return borough
    return None


def _yelp_venue(business, shapes, kind):
    if not isinstance(business, dict) or business.get("is_closed"):
        return None
    try:
        coords = business["coordinates"]
        point = float(coords["latitude"]), float(coords["longitude"])
        borough = _borough(point, shapes)
        name, ident, url = (business[field].strip() for field in ("name", "id", "url"))
        url_parts = urlsplit(url)
        lines = business["location"]["display_address"]
        if not isinstance(lines, list):
            return None
        address = ", ".join(line.strip() for line in lines if line.strip())
        if (not borough or not name or not ident or not address or url_parts.scheme != "https"
                or url_parts.hostname not in {"www.yelp.com", "yelp.com"}):
            return None
        categories = {category["alias"] for category in business["categories"]}
        # Businesses can be both restaurants and cafes and match either search.
        label = "Coffee" if kind == "Coffee" or (kind == "All" and categories & {"coffee", "cafes"}) else "Food"
        count = business.get("review_count")
        rating = business.get("rating")
        if not (type(count) is int and count > 0 and type(rating) in {float, int} and 1 <= rating <= 5):
            count = rating = None
        return Venue("yelp:" + ident, name, point, label, address, borough, rating, count, "Yelp", url, True)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _foursquare_venue(place, shapes, kind):
    try:
        if place.get("date_closed") or place.get("unresolved_flags"):
            return None
        point = float(place["latitude"]), float(place["longitude"])
        borough = _borough(point, shapes)
        ident, name = place["fsq_place_id"].strip(), place["name"].strip()
        location = place["location"]
        street = location["address"].strip()
        if not (borough and name and street and re.fullmatch("[a-zA-Z0-9_-]+", ident)):
            return None
        address = location.get("formatted_address")
        if not isinstance(address, str) or not address.strip():
            address = f"{street}, {borough}"
        categories = " ".join(category["name"].casefold() for category in place["categories"])
        coffee = any(term in categories for term in ("café", "cafe", "coffee", "tea room", "tea shop"))
        label = "Coffee" if kind == "Coffee" or (kind == "All" and coffee) else "Food"
        score = place.get("rating")
        stats = place.get("stats")
        count = stats.get("total_ratings") if isinstance(stats, dict) else None
        if type(count) is not int or count < 0:
            count = None
        if type(score) not in {int, float} or not 0 <= score <= 10 or (score == 0 and not count):
            score = count = None
        url = place.get("placemaker_url")
        if not isinstance(url, str) or not re.fullmatch(r"https://(?:[a-z0-9-]+\.)*foursquare\.com/[^\s\\]+", url, re.I):
            url = f"https://foursquare.com/placemakers/review-place/{ident}"
        return Venue("fsq:" + ident, name, point, label, address, borough, source="Foursquare",
                     url=url, open_at_meetup=True, foursquare_rating=score, foursquare_count=count, foursquare_url=url)
    except (AttributeError, KeyError, TypeError, ValueError):
        return None


def _rated_search(source, meeting_points, deadline, kind, key):
    if source == "Yelp":
        endpoint, rows_field, parse = YELP_SEARCH, "businesses", _yelp_venue
        params = {"categories": CATEGORIES[kind], "open_at": int(deadline.timestamp()), "sort_by": "rating"}
    else:
        endpoint, rows_field, parse = FSQ_SEARCH, "results", _foursquare_venue
        categories = {"Food": FSQ_RESTAURANTS, "Coffee": FSQ_CAFES, "All": f"{FSQ_RESTAURANTS},{FSQ_CAFES}"}
        local = deadline.astimezone(ZoneInfo("America/New_York"))
        params = {"fsq_category_ids": categories[kind], "open_at": f"{local.isoweekday()}T{local:%H%M}",
                  "sort": "RATING", "fields": "fsq_place_id,name,latitude,longitude,location,categories,"
                                             "date_closed,unresolved_flags,rating,stats,placemaker_url"}
    venues = {}
    failed = False
    for lat, lon in meeting_points:
        location = {"latitude": lat, "longitude": lon} if source == "Yelp" else {"ll": f"{lat},{lon}"}
        try:
            shapes = _borough_shapes()
            raw = _fetch(endpoint, {**params, **location, "radius": 1000 * NEARBY_RADIUS_KM, "limit": 50}, bearer=key)
            businesses = json.loads(raw)[rows_field]
            if not isinstance(businesses, list):
                raise ValueError
        except (OSError, EOFError, HTTPException, LookupError, ValueError, TypeError) as error:
            failed = True
            if not isinstance(error, HTTPError) or error.code in {401, 403, 429}:
                break
            continue
        for business in businesses:
            venue = parse(business, shapes, kind)
            if venue and _km((lat, lon), venue.point) <= NEARBY_RADIUS_KM:
                venues[venue.id] = venue
    return tuple(venues.values()), failed


def _name_key(venue):
    return "".join(c for c in unicodedata.normalize("NFKD", venue.name.casefold()) if c.isalnum())


def _same_location(left, right):
    # Demand a close pin and matching street addresses. Where one provider has
    # no street number, accept only a near-identical pin.
    distance = 1000 * _km(left.point, right.point)
    streets = [v.address.partition(",")[0].casefold() for v in (left, right)]
    if not all(re.match(r"\d", street) for street in streets):
        return distance <= 12
    aliases = {"st": "street", "ave": "avenue", "av": "avenue", "rd": "road", "blvd": "boulevard",
               "n": "north", "s": "south", "e": "east", "w": "west"}
    first, second = [tuple(aliases.get(w, w) for w in re.findall(r"\w+", street)) for street in streets]
    return first == second and distance <= 60


def _combine(yelp, foursquare):
    # Merge only unambiguous one-to-one matches. Each service's score and
    # source URL remain intact. Different branches of a chain are separate.
    by_name = defaultdict(list)
    for v in yelp:
        by_name[_name_key(v)].append(v)
    matches = defaultdict(list)
    for v in foursquare:
        nearby = [candidate for candidate in by_name.get(_name_key(v), ()) if _same_location(candidate, v)]
        if len(nearby) == 1:
            matches[nearby[0].id].append(v)
    venues = {v.id: v for v in (*yelp, *foursquare)}
    for ident, candidates in matches.items():
        if len(candidates) == 1:
            other, = candidates
            venues[ident] = replace(venues[ident], foursquare_rating=other.foursquare_rating,
                                    foursquare_count=other.foursquare_count, foursquare_url=other.url)
            del venues[other.id]
    return tuple(venues.values())


def discover_venues(meeting_points: Sequence[Point], deadline: datetime, kind: str = "All") -> VenueSearch:
    """Search around recommended public meeting points, after group routing is complete."""
    if kind not in CATEGORIES or deadline.utcoffset() is None:
        raise ValueError("Choose a venue category and an NYC meetup time.")
    points = tuple(dict.fromkeys(meeting_points))
    if not points:
        return VenueSearch((), "")
    found = {}
    notices = []
    for source, variable in (("Yelp", "YELP_API_KEY"), ("Foursquare", "FOURSQUARE_API_KEY")):
        key = os.environ.get(variable)
        if key:
            places, failed = _rated_search(source, points, deadline, kind, key)
            if places:
                found[source] = places
            if failed:
                notices.append(f"Some {source} searches were unavailable." if places else f"{source} search is unavailable.")
            elif not places:
                notices.append(f"{source} returned no nearby venues open at the meetup time.")

    rated = _combine(found.get("Yelp", ()), found.get("Foursquare", ()))
    uncovered = [p for p in points if not any(_km(p, v.point) <= NEARBY_RADIUS_KM for v in rated)]
    listings = list(rated)
    sources = list(found)
    if uncovered:
        try:
            directory = _directory(int(monotonic() // 3600))
        except (OSError, EOFError, HTTPException, ValueError, csv.Error):
            notices.append("The NYC venue directory is unavailable. Nearby listings may be missing.")
        else:
            by_name = defaultdict(list)
            for v in rated:
                by_name[_name_key(v)].append(v)
            for v in directory:
                if (kind == "All" or v.kind == kind) and any(_km(p, v.point) <= NEARBY_RADIUS_KM for p in uncovered):
                    if not any(_same_location(v, other) for other in by_name.get(_name_key(v), ())):
                        listings.append(v)
            sources.append("NYC Health")
            notices.append("NYC Health listings have no customer ratings or opening hours.")
    return VenueSearch(tuple(listings), " and ".join(sources), " ".join(notices))
