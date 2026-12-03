import io
import json
import unittest
from urllib.error import URLError
from urllib.parse import parse_qs, urlsplit
from unittest.mock import patch

from origin_lookup import resolve_origin
from places import PLACES


def response(*candidates):
    return io.BytesIO(json.dumps({"features": candidates}).encode())


def candidate(name, borough, postcode, point, neighborhood=None):
    return {"geometry": {"type": "Point", "coordinates": list(reversed(point))},
            "properties": {"name": name, "borough": borough, "postalcode": postcode,
                           "neighbourhood": neighborhood}}


class OriginLookupTest(unittest.TestCase):
    @patch("origin_lookup.urlopen")
    def test_public_address_responses_in_all_five_boroughs(self, fetch):
        # Public storefronts resolved with NYC Planning GeoSearch. In Queens, PAD
        # returns a hyphenated house number and a separate neighbourhood field.
        cases = [
            ("33 East 17th St, Manhattan", "33 EAST 17 STREET", "Manhattan", "10003", "Gramercy", (40.737144, -73.989364)),
            ("19 Old Fulton St, Brooklyn, NY 11201", "19 OLD FULTON STREET", "Brooklyn", "11201", "DUMBO", (40.702751, -73.993435)),
            ("136-20 Roosevelt Ave, Flushing, NY 11354", "136-20 ROOSEVELT AVENUE", "Queens", "11354", "Flushing", (40.759358, -73.829205)),
            ("2344 Arthur Ave, the Bronx 10458", "2344 ARTHUR AVENUE", "Bronx", "10458", "Belmont", (40.854158, -73.888097)),
            ("35 Hyatt St, Staten Island, NY", "35 HYATT STREET", "Staten Island", "10301", "St. George", (40.642059, -74.077327)),
        ]
        for query, name, borough, zipcode, neighborhood, point in cases:
            with self.subTest(borough=borough):
                fetch.return_value = response(candidate(name, borough, zipcode, point, neighborhood))
                self.assertEqual(resolve_origin(query), point)

    @patch("origin_lookup.urlopen")
    def test_queens_postal_city_can_differ_from_park_neighborhood(self, fetch):
        # The New York Hall of Science lists Corona as its mailing city.
        museum = candidate("47-01 111 STREET", "Queens", "11368", (40.747359, -73.851695), "Flushing Meadows")
        fetch.return_value = response(museum)
        self.assertEqual(resolve_origin("47-01 111th St, Corona NY 11368"), (40.747359, -73.851695))
        fetch.return_value = response(museum)
        with self.assertRaisesRegex(ValueError, "No exact"):
            resolve_origin("47-01 111th St, Astoria NY 11368")

    @patch("origin_lookup.urlopen")
    def test_queens_house_number_and_apartment(self, fetch):
        point = (40.759358, -73.829205)
        fetch.return_value = response(candidate("136-20 ROOSEVELT AVENUE", "Queens", "11354", point, "Flushing"))
        self.assertEqual(resolve_origin("13620 Roosevelt Ave, Apt 7B, Flushing NY 11354-1234"), point)
        params = parse_qs(urlsplit(fetch.call_args.args[0].full_url).query)
        self.assertNotIn("7B", params["text"][0])
        self.assertEqual(params["private"], ["true"])

    @patch("origin_lookup.urlopen")
    def test_duplicate_street_requires_a_matching_borough_or_zip(self, fetch):
        ny = candidate("328 MALCOLM X BOULEVARD", "Manhattan", "10027", (40.808596, -73.944429))
        bk = candidate("328 MALCOLM X BOULEVARD", "Brooklyn", "11233", (40.681613, -73.929012))
        fetch.return_value = response(bk, ny)
        with self.assertRaisesRegex(ValueError, "Several"):
            resolve_origin("328 Malcolm X Blvd")
        fetch.return_value = response(bk, None, {"properties": None}, ny)
        self.assertEqual(resolve_origin("328 Malcolm X Blvd, 10027"), (40.808596, -73.944429))
        for text in ("328 Malcolm X Blvd, Albany", "329 Malcolm X Blvd", "328 Malcolm X Blvd, Brooklyn NY 10027"):
            fetch.return_value = response(ny, bk)
            with self.subTest(query=text), self.assertRaisesRegex(ValueError, "No exact"):
                resolve_origin(text)

    @patch("origin_lookup.urlopen", side_effect=AssertionError("Unexpected network request"))
    def test_exact_curated_landmark_is_available_locally(self, _):
        essex = next(place for place in PLACES if place.landmark == "Essex Market")
        self.assertEqual(resolve_origin("Essex Market, Manhattan"), essex.point)

    @patch("origin_lookup.urlopen", side_effect=URLError("private query in URL"))
    def test_service_error_omits_submitted_text(self, _):
        with self.assertRaises(ValueError) as caught:
            resolve_origin("private query")
        self.assertNotIn("private query", str(caught.exception))
