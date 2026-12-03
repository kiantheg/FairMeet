import json
import os
import unittest
from datetime import datetime
from unittest.mock import patch
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

import venues


WHEN = datetime(2026, 12, 3, 18, 30, tzinfo=ZoneInfo("America/New_York"))
PUBLIC_POINTS = ((40.72, -73.98), (40.724, -73.984))


def inspection(camis, name, *, action="Violations cited", day="2026-11-15", **fields):
    return {"camis": camis, "dba": name, "boro": "Brooklyn", "building": "88", "street": "Dean  Street",
            "zipcode": "11217", "cuisine_description": "Italian", "latitude": "40.69",
            "longitude": "-73.99", "inspected": day, "action": action, **fields}


# Department of City Planning uses GeoJSON [longitude, latitude] rings.
BLOCK = [(-74.01, 40.70), (-73.95, 40.70), (-73.95, 40.78), (-74.01, 40.78), (-74.01, 40.70)]
BUSINESS = {"id": "example", "name": "Linden Cafe", "is_closed": False,
            "coordinates": {"latitude": 40.72, "longitude": -73.98},
            "categories": [{"alias": "cafes"}], "rating": 4.6, "review_count": 38,
            "location": {"display_address": ["24 Spring St", "New York, NY"]},
            "url": "https://www.yelp.com/biz/linden-cafe?utm_source=example"}


class VenueTests(unittest.TestCase):
    def test_city_directory_closures_reopenings_and_ratings(self):
        rows = [
            inspection("1", "Dean Cafe", action="Establishment Closed by DOHMH."),
            inspection("1", "Dean Cafe", day="2026-11-19", action="Establishment re-opened by DOHMH.",
                       cuisine_description="Coffee/Tea", grade="A", score="9"),
            inspection("2", "Closed Cafe", action="Establishment re-closed by DOHMH."),
            inspection("2", "Closed Cafe", day="2026-11-20"),
            inspection("3", "Duplicate Kitchen"), inspection("4", "Duplicate Kitchen"),
            inspection("5", "Missing point", latitude=""), inspection("6", "Staff Cafeteria"),
        ]
        with patch.dict(os.environ, {"YELP_API_KEY": "", "FOURSQUARE_API_KEY": ""}), patch.object(venues, "_city_rows", return_value=rows):
            venues._directory.cache_clear()
            self.addCleanup(venues._directory.cache_clear)
            all_food = venues.discover_venues([(40.69, -73.99)], WHEN)
            coffee = venues.discover_venues([(40.69, -73.99)], WHEN, "Coffee")
        self.assertEqual({v.name for v in all_food.venues}, {"Dean Cafe", "Duplicate Kitchen"})
        cafe, = coffee.venues
        self.assertEqual((cafe.id, cafe.kind, cafe.address), ("nyc:1", "Coffee", "88 Dean Street, Brooklyn 11217"))
        self.assertEqual((cafe.rating, cafe.review_count, cafe.open_at_meetup), (None, None, None))
        self.assertEqual(coffee.source, "NYC Health")
        self.assertIn("opening hours", coffee.notice)

    def test_yelp_search_uses_the_recommended_public_points_and_real_review_data(self):
        outside = {**BUSINESS, "id": "new-jersey", "coordinates": {"latitude": 40.72, "longitude": -74.06}}
        body = json.dumps({"businesses": [BUSINESS, outside, {**BUSINESS, "id": "closed", "is_closed": True}]}).encode()
        shapes = [("Manhattan", (-74.01, 40.70, -73.95, 40.78), [BLOCK])]
        with (patch.dict(os.environ, {"YELP_API_KEY": "test-key", "FOURSQUARE_API_KEY": ""}),
              patch.object(venues, "_borough_shapes", return_value=shapes),
              patch.object(venues, "_fetch", return_value=body) as fetch):
            result = venues.discover_venues(PUBLIC_POINTS, WHEN, "Coffee")
        self.assertEqual(result.source, "Yelp")
        cafe, = result.venues
        self.assertEqual((cafe.rating, cafe.review_count, cafe.open_at_meetup, cafe.url), (4.6, 38, True, BUSINESS["url"]))
        self.assertGreater(fetch.call_count, 1)
        for call in fetch.call_args_list:
            endpoint, params = call.args
            self.assertEqual(endpoint, venues.YELP_SEARCH)
            self.assertEqual(params["categories"], "coffee,cafes")
            self.assertEqual(params["open_at"], int(WHEN.timestamp()))
            self.assertEqual(params["limit"], 50)
            self.assertIn((params["latitude"], params["longitude"]), PUBLIC_POINTS)
            self.assertEqual(params["radius"], 1000)

    def test_two_services_and_a_different_branch_of_the_same_cafe(self):
        fsq_place = {"fsq_place_id": "match", "name": "Linden Café", "latitude": 40.7201, "longitude": -73.98,
                     "categories": [{"name": "Coffee Shop"}], "location": {"address": "24 Spring Street"},
                     "rating": 8.7, "stats": {"total_ratings": 57},
                     "placemaker_url": "https://www.foursquare.com/placemakers/review-place/match?ref=places"}
        second = {**fsq_place, "fsq_place_id": "another", "location": {"address": "26 Spring Street"},
                  "rating": 0.0, "stats": {"total_ratings": 0}, "placemaker_url": "https://foursquare.com.example.org/"}
        shapes = [("Manhattan", (-74.01, 40.70, -73.95, 40.78), [BLOCK])]

        def fetch(endpoint, params, **kwargs):
            if endpoint == venues.YELP_SEARCH:
                return json.dumps({"businesses": [BUSINESS]}).encode()
            self.assertEqual((endpoint, params["open_at"], params["fsq_category_ids"]),
                             (venues.FSQ_SEARCH, "4T1830", venues.FSQ_CAFES))
            self.assertTrue({"rating", "stats", "placemaker_url"}.issubset(params["fields"].split(",")))
            return json.dumps({"results": [fsq_place, second, {**fsq_place, "fsq_place_id": "private", "unresolved_flags": ["privatevenue"]}]}).encode()

        with (patch.dict(os.environ, {"YELP_API_KEY": "test", "FOURSQUARE_API_KEY": "test"}),
              patch.object(venues, "_borough_shapes", return_value=shapes),
              patch.object(venues, "_fetch", side_effect=fetch)):
            result = venues.discover_venues(PUBLIC_POINTS, WHEN.astimezone(ZoneInfo("UTC")), "Coffee")
        self.assertEqual(result.source, "Yelp and Foursquare")
        linked, other = result.venues
        self.assertEqual((linked.rating, linked.review_count, linked.ranking_rating, linked.ranking_count),
                         (4.6, 38, 4.6, 38))
        self.assertEqual((linked.foursquare_rating, linked.foursquare_count), (8.7, 57))
        self.assertEqual(linked.foursquare_url, fsq_place["placemaker_url"])
        self.assertEqual(other.foursquare_url, "https://foursquare.com/placemakers/review-place/another")
        self.assertEqual((other.id, other.foursquare_rating, other.ranking_rating), ("fsq:another", None, 0))
        rated = venues._foursquare_venue(fsq_place, shapes, "All")
        self.assertEqual((rated.ranking_rating, rated.ranking_count, rated.kind), (4.35, 57, "Coffee"))
        zero = venues._foursquare_venue({**fsq_place, "rating": 0.0}, shapes, "All")
        self.assertEqual((zero.foursquare_rating, zero.foursquare_count), (0.0, 57))
        self.assertIsNone(venues._foursquare_venue({**fsq_place, "location": []}, shapes, "All"))

    def test_empty_or_unavailable_listings_do_not_discard_other_areas(self):
        south, north = PUBLIC_POINTS[0], (40.85, -73.91)
        cafe = venues.Venue("yelp:1", "Cafe", south, "Coffee", "1 Park St", "Manhattan", source="Yelp")
        diner = venues.Venue("nyc:2", "Diner", north, "Food", "2 Park St", "Bronx")
        far = venues.Venue("nyc:3", "Farther away", (40.61, -73.99), "Food", "3 Park St", "Brooklyn")
        with (patch.dict(os.environ, {"YELP_API_KEY": "test", "FOURSQUARE_API_KEY": ""}),
              patch.object(venues, "_rated_search", return_value=((cafe,), False)),
              patch.object(venues, "_directory", return_value=(diner, far)) as directory):
            result = venues.discover_venues((south, north), WHEN)
            self.assertEqual(result.venues, (cafe, diner))
            directory.side_effect = OSError("Unavailable")
            partial = venues.discover_venues((south, north), WHEN)
            self.assertEqual(partial.venues, (cafe,))
            self.assertIn("unavailable", partial.notice)

    def test_quota_error_stops_calls_and_uses_public_source(self):
        with (patch.dict(os.environ, {"YELP_API_KEY": "test-key", "FOURSQUARE_API_KEY": ""}),
              patch.object(venues, "_borough_shapes", return_value=[]),
              patch.object(venues, "_fetch", side_effect=HTTPError("private-url", 429, "", {}, None)) as fetch,
              patch.object(venues, "_directory", return_value=())):
            result = venues.discover_venues(PUBLIC_POINTS, WHEN)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(result.source, "NYC Health")
        self.assertIn("Yelp search is unavailable", result.notice)
        self.assertNotIn("private-url", result.notice)


if __name__ == "__main__":
    unittest.main()
