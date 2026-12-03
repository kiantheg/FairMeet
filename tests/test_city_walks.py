import io
import json
import unittest
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from city_walks import (
    Door, FERRY_COST, _matrix, _nearby, _public_exit_walks, doors, prepare_walks, station_door_links,
)
from places import PLACES
from station_access import StationAccess


class AddressWalkingTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(_public_exit_walks.cache_clear)
        _public_exit_walks.cache_clear()

    def test_real_door_permissions_sides_and_staten_island_terminal(self):
        platforms = {"636": ("636N", "636S"), "S31": ("S31N",), "stgeorge": ("stgeorge",)}
        links = list(station_door_links(platforms))
        astor = [link for link in links if link.platform.startswith("636")]
        self.assertEqual(len(astor), 2)
        self.assertEqual({link.platform for link in astor}, {"636N", "636S"})
        self.assertNotEqual(astor[0].door, astor[1].door)
        self.assertTrue(any(link.platform == "S31N" for link in links))
        self.assertTrue(any(link.platform == "stgeorge" and link.entry_minutes == 5 for link in links))
        stairs = [Door("exit only", (40.75, -74.0), ("636",), False, True)]
        with patch("city_walks.doors", return_value=stairs):
            self.assertFalse(_nearby(stairs[0].point, platforms, entering=True))
            self.assertEqual(_nearby(stairs[0].point, platforms, entering=False), tuple(stairs))

    def test_all_public_catalog_approaches_are_available_offline(self):
        stations = {s for door in doors() for s in door.stations}
        network = SimpleNamespace(platforms={s: (s + "N", s + "S") for s in stations})
        with patch.dict("os.environ", {"FAIRMEET_VALHALLA_URL": "https://valhalla1.openstreetmap.de"}), \
                patch("city_walks._matrix", side_effect=AssertionError("Missing bundled public walk")):
            _, areas = prepare_walks(network, [], PLACES)
        self.assertTrue(all(area.exit_walks for area in areas))

    def test_provider_receives_reversed_matrix_for_final_walk_and_omits_unroutable_cells(self):
        anchor = (40.70, -74.01)
        exits = [(40.71, -74.00), (40.72, -74.00), (40.73, -74.00)]
        def reply(request, timeout):
            payload = json.loads(request.data)
            self.assertEqual(len(payload["sources"]), 3)
            self.assertEqual(payload["targets"][0]["lat"], anchor[0])
            self.assertTrue(payload["targets"][0]["search_filter"]["exclude_ferry"])
            self.assertEqual(payload["costing_options"]["pedestrian"]["ferry_cost"], FERRY_COST)
            return io.BytesIO(b'{"sources_to_targets":{"durations":[[121],[null],[43300]]}}')
        with patch("city_walks.urlopen", side_effect=reply):
            self.assertEqual(_matrix(anchor, exits, entering=False, url="https://example.org/matrix"),
                             {exits[0]: Fraction(121, 60)})
        with patch("city_walks.urlopen", side_effect=URLError("private coordinates")):
            with self.assertRaisesRegex(ValueError, "walking service") as error:
                _matrix(anchor, exits, entering=False, url="https://example.org/matrix")
            self.assertNotIn("private", str(error.exception))

    def test_a_distant_pin_cannot_discard_other_targets(self):
        origin = (40.70, -74.01)
        local, distant = (40.71, -74.0), (40.90, -73.70)
        def reply(request, timeout):
            targets = json.loads(request.data)["targets"]
            if any(p["lat"] == distant[0] for p in targets):
                raise HTTPError(request.full_url, 400, "Outside matrix bounds", {},
                                io.BytesIO(b'{"error_code":154}'))
            return io.BytesIO(b'{"sources_to_targets":{"durations":[[60]]}}')
        with patch("city_walks.urlopen", side_effect=reply):
            self.assertEqual(_matrix(origin, [local, distant], entering=True, url="https://example.org/matrix"),
                             {local: 1})

    def test_door_walks_and_direct_walk_compete_without_caching_private_coordinates(self):
        place = SimpleNamespace(area="Market", name="Market steps", point=(40.7, -74.0))
        origin = (40.72, -74.0)
        door = Door("Broadway stairs", (40.701, -74.0), ("A",), True, True, "N", 2)
        network = SimpleNamespace(platforms={"A": ("AN",)})
        def matrix(anchor, points, *, entering, url):
            if entering:
                self.assertEqual(anchor, origin)
                return {p: 8 if p == place.point else 2 for p in points}
            self.assertEqual(anchor, place.point)
            return {p: 3 for p in points}
        with patch("city_walks.doors", return_value=(door,)), patch("city_walks._matrix", side_effect=matrix) as fetch:
            with patch.dict("os.environ", {"FAIRMEET_VALHALLA_URL": "https://example.org/matrix"}):
                for _ in range(2):
                    riders, areas = prepare_walks(network, [origin], [place])
            access = StationAccess(station_door_links(network.platforms), {"AN"})
        self.assertEqual(fetch.call_count, 3)  # One public exit fetch, then a fresh private request each time.
        self.assertEqual(riders[0].direct_walks, {"Market": 8})
        self.assertEqual(access.entrances(riders[0].access_walks)[0], {"AN": 4})
        self.assertEqual(access.exits(areas[0].exit_walks)[0], {"AN": 5})

    def test_sparse_neighborhood_keeps_direct_walking_without_a_nearby_station(self):
        origin = (40.60, -73.75)
        place = SimpleNamespace(area="Local", name="Coffee shop", point=origin)
        remote = SimpleNamespace(area="Distant", name="Market", point=(40.88, -74.0))
        with patch("city_walks._matrix") as request:
            riders, _ = prepare_walks(SimpleNamespace(platforms={}), [origin], [place, remote])
        request.assert_not_called()
        self.assertEqual(riders[0].direct_walks, {"Local": 0})
        self.assertFalse(riders[0].access_walks)
