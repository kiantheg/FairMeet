"""Rebuild data/meeting-areas.csv with Python's standard library.

NYC Planning map labels locate neighborhoods. NYC DOT supplies the exact
street-level coordinates and descriptions of installed signs and sidewalk benches.
The CSV keeps DOT site IDs so individual meeting points can be checked at source.
"""

import csv
import json
import re
from collections import defaultdict
from math import hypot
from pathlib import Path
from urllib.request import urlopen


LABELS = ("https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/ArcGIS/rest/services/"
          "NBPlaceNames_Combined_Centroids/FeatureServer/0/query?where=1%3D1&outFields=Name,Borough,Type&outSR=4326&f=geojson")
SIGNS = "https://data.cityofnewyork.us/resource/ns8x-qshd.json?$limit=50000"
BENCHES = ("https://data.cityofnewyork.us/resource/esmy-s8q5.json?$limit=50000"
           "&$select=boroname,nearest_add,asset_subtype,on_street,siteid,the_geom")
DATA = Path(__file__).resolve().parents[1] / "data" / "meeting-areas.csv"
SQUARES = {"Columbus Circle", "Times Square", "Union Square"}


def public_points(signs, benches):
    for row in signs:
        if row.get("status") != "Installed" or not all(row.get(k) for k in ("street", "xstreet_1", "xstreet_2", "site_id")):
            continue
        street, first, second = row["street"], row["xstreet_1"], row["xstreet_2"]
        side = {"N": "north", "S": "south", "E": "east", "W": "west"}.get(row.get("side"))
        location = f"{side} side of {street}" if side else street
        cross = f"between {first} and {second}" if first != second else f"at {first}"
        yield row["boro_name"], row["the_geom"]["coordinates"], f"WalkNYC map on {location}, {cross}", row["site_id"], 0

    for row in benches:
        address = (row.get("nearest_add") or "").strip()
        if not ((row.get("asset_subtype") or "").startswith(("BACKED", "BACKLESS"))
                and re.match(r"\d.*[A-Za-z]", address) and row.get("boroname") and row.get("siteid")):
            continue
        yield row["boroname"], row["the_geom"]["coordinates"], f"Public bench near {address}", row["siteid"], 1


def build(labels, signs, benches):
    neighborhoods = defaultdict(list)
    for feature in labels["features"]:
        attrs = feature["properties"]
        if attrs["Type"] == "Neighborhood" or attrs["Name"] in SQUARES:
            neighborhoods[attrs["Borough"]].append((attrs["Name"], *feature["geometry"]["coordinates"]))

    best = {}
    for borough, (lon, lat), description, site, priority in public_points(signs, benches):
        # Local WGS84 degree lengths in kilometers. Compare only same-borough labels.
        distance, name = min((hypot((lon - x) * 84.3, (lat - y) * 111.2), name)
                             for name, x, y in neighborhoods[borough])
        if distance > 0.8:
            continue
        # Prefer a recognizable wayfinding sign if it's in the same 200 m distance band.
        score = (int(distance / 0.2), priority, distance, site)
        key = (borough, name)
        if key not in best or score < best[key][0]:
            best[key] = (score, description, site, lat, lon)

    for (borough, name), (_, description, site, lat, lon) in sorted(best.items()):
        slug = re.sub(r"[^a-z0-9]+", "-", f"{borough}-{name}".lower()).strip("-")
        yield (f"area:{slug}", name, borough, description, f"{lat:.7f}", f"{lon:.7f}", site)


def write(rows):
    with DATA.open("w", encoding="utf-8", newline="") as output:
        csv_output = csv.writer(output, lineterminator="\n")
        csv_output.writerow(("id", "name", "borough", "meeting_point", "latitude", "longitude", "dot_site_id"))
        csv_output.writerows(rows)


if __name__ == "__main__":
    def fetch(url):
        with urlopen(url, timeout=45) as response:
            return json.load(response)

    write(list(build(fetch(LABELS), fetch(SIGNS), fetch(BENCHES))))
