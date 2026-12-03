import io
import json
import unittest
from unittest.mock import patch
from urllib.error import URLError

from mta_landmarks import PLATFORM_NAMES
from origin_lookup import resolve_origin


def feature(name, borough, lon=-73.985656, lat=40.748441, postcode="10118"):
    return {"geometry": {"type": "Point", "coordinates": [lon, lat]},
            "properties": {"name": name, "borough": borough, "postalcode": postcode}}


def response(*features):
    return io.BytesIO(json.dumps({"features": features}).encode())


class OriginLookupTest(unittest.TestCase):
    def test_personal_directions_label_platforms_at_both_ends_of_the_corridor(self):
        self.assertEqual(PLATFORM_NAMES["637S"], "Bleecker St downtown (637S)")
        self.assertEqual(PLATFORM_NAMES["628N"], "68 St-Hunter College uptown (628N)")

    @patch("origin_lookup.urlopen", side_effect=AssertionError("Unexpected geocoder request"))
    def test_corridor_station_and_curated_landmark_names_resolve_locally(self, _):
        self.assertEqual(resolve_origin("33rd Street Station (6)"), resolve_origin("33 St"))
        self.assertEqual(resolve_origin("The Public Theater"), (40.7290839, -73.9919536))

    @patch("origin_lookup.urlopen")
    def test_match_address_and_qualifiers_before_accepting_coordinates(self, fetch):
        bk = feature("350 FIFTH AVENUE", "Brooklyn", -73.98, 40.67, "11215")
        ny = feature("350 FIFTH AVENUE", "Manhattan")
        fetch.return_value = response(feature(None, "Manhattan"), bk, ny)
        self.assertEqual(resolve_origin("350 5th Ave, Manhattan, NY 10118"), (40.748441, -73.985656))
        fetch.return_value = response(bk, ny)
        with self.assertRaisesRegex(ValueError, "borough|ZIP"):
            resolve_origin("350 Fifth Avenue")

    @patch("origin_lookup.urlopen")
    def test_exact_venue_matches_and_fuzzy_or_wrong_city_results_do_not(self, fetch):
        fetch.return_value = response(feature("EMPIRE STATE BUILDING", "Manhattan"))
        self.assertEqual(resolve_origin("Empire State Building"), (40.748441, -73.985656))
        for query in ("350 Fifth Avenue, Albany", "9999 Fifth Avenue"):
            fetch.return_value = response(feature("350 FIFTH AVENUE", "Manhattan"))
            with self.subTest(query=query), self.assertRaises(ValueError):
                resolve_origin(query)

    @patch("origin_lookup.urlopen", side_effect=URLError("private query in URL"))
    def test_service_error_omits_submitted_text(self, _):
        with self.assertRaises(ValueError) as caught:
            resolve_origin("private query")
        self.assertNotIn("private query", str(caught.exception))
