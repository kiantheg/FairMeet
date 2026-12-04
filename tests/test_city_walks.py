import io
import json
import unittest
from contextlib import ExitStack
from fractions import Fraction
from types import SimpleNamespace
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from city_walks import (
    Door, FERRY_COST, PUBLIC_MATRIX, WalkRoute, _durations, _exit_walks, _nearby, _public_exit_times, _public_walk,
    prepare_walks, public_venue_walk, station_door_links, walking_path,
)
from station_access import StationAccess


class AddressWalkingTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(_public_exit_times.cache_clear)
        _public_exit_times.cache_clear()

    def test_overlapping_shortlists_reuse_public_walks_and_retry_failed_requests(self):
        west, east = (40.71, -74.00), (40.72, -74.00)
        areas = [SimpleNamespace(id=str(i), point=(40.71, -74.0 + .001 * i)) for i in range(8)]
        doors = tuple(Door(label, point, ("A",), True, True) for label, point in (("West", west), ("East", east)))
        def durations(sources, targets, url):
            return {(west, target): 2 for target in targets}  # The east door is unreachable.
        with patch("city_walks._nearby", return_value=doors), patch("city_walks._durations", side_effect=durations) as fetch:
            first = _exit_walks(areas[:6], {}, "provider")
            self.assertEqual(fetch.call_count, 1)
            fetch.side_effect = ValueError("temporarily unavailable")
            with self.assertRaises(ValueError):
                _exit_walks(areas[2:], {}, "provider")
            fetch.side_effect = durations
            second = _exit_walks(areas[2:], {}, "provider")
            self.assertEqual(fetch.call_count, 3)
            self.assertEqual(set(fetch.call_args.args[1]), {a.point for a in areas[6:]})
            self.assertEqual(second, {a.id: {"West": 2} for a in areas[2:]})
            self.assertEqual(second["2"], first["2"])
            _exit_walks(areas, {}, "provider")
            self.assertEqual(fetch.call_count, 3)
            _exit_walks(areas[:6], {}, "another provider")
            self.assertEqual(fetch.call_count, 4)

    def test_citywide_batches_fit_the_public_limit_and_respect_custom_providers(self):
        areas = [SimpleNamespace(id=str(i), point=(40.70 + i * .01, -74.00)) for i in range(6)]

        def nearby(point, *args, **kwargs):
            return [Door(str(i), (point[0], point[1] + i * .0001), ("A",), True, True) for i in range(1, 9)]

        def provider(url, *, sources, targets, verbose):
            cells = len(sources) * len(targets)
            requests.append(cells)
            if cells > limit:
                raise HTTPError(url, 400, "Too many pairs", {}, io.BytesIO(b'{"error_code":150}'))
            return {"sources_to_targets": {"durations": [[60] * len(targets) for _ in sources]}}

        with patch("city_walks._nearby", side_effect=nearby), patch("city_walks._pedestrian_request", side_effect=provider):
            for url, limit in ((PUBLIC_MATRIX, 100), ("custom", 300), ("small custom", 48)):
                with self.subTest(provider=url):
                    requests, progress = [], []
                    result = _exit_walks(areas, {}, url, report=progress.append)
                    expected = {str(i): 1 for i in range(1, 9)}
                    self.assertEqual(result, {a.id: expected for a in areas})
                    self.assertIn("6 of 6", progress[-1])
                    if url == PUBLIC_MATRIX:
                        self.assertEqual(requests, [72, 72])
                    elif limit == 300:
                        self.assertEqual(requests, [288])
                    else:
                        self.assertLessEqual(requests[-1], limit)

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
            self.assertEqual(_durations(exits, [anchor], "https://example.org/matrix"),
                             {(exits[0], anchor): Fraction(121, 60)})
        with patch("city_walks.urlopen", side_effect=URLError("private coordinates")):
            with self.assertRaisesRegex(ValueError, "walking service") as error:
                _durations(exits, [anchor], "https://example.org/matrix")
            self.assertNotIn("private", str(error.exception))

    def test_public_matrix_keeps_the_exit_and_venue_for_each_directed_walk(self):
        west, east = (40.72, -74.0), (40.72, -73.99)
        cafe, market = (40.722, -74.0), (40.723, -73.99)
        body = b'{"sources_to_targets":{"durations":[[120,null],[420,60]]}}'
        with patch("city_walks.urlopen", return_value=io.BytesIO(body)) as fetch:
            walks = _durations((west, east), (cafe, market), "https://example.org/matrix")
        self.assertEqual(walks, {(west, cafe): 2, (east, cafe): 7, (east, market): 1})
        fetch.assert_called_once()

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
            self.assertEqual(_durations([origin], [local, distant], "https://example.org/matrix"),
                             {(origin, local): 1})

    def test_door_walks_and_direct_walk_compete_without_caching_private_coordinates(self):
        place = SimpleNamespace(id="Market", meeting_point="Market steps", point=(40.7, -74.0))
        origin = (40.72, -74.0)
        door = Door("Broadway stairs", (40.701, -74.0), ("A",), True, True, "N", 2)
        network = SimpleNamespace(platforms={"A": ("AN",)})
        def reply(request, timeout):
            payload = json.loads(request.data)
            sources = payload["sources"]
            targets = payload["targets"]
            times = [[(480 if t["lat"] == place.point[0] else 120) if s["lat"] == origin[0] else 180
                      for t in targets] for s in sources]
            return io.BytesIO(json.dumps({"sources_to_targets": {"durations": times}}).encode())

        with patch("city_walks.doors", return_value=(door,)), patch("city_walks.urlopen", side_effect=reply) as fetch:
            with patch.dict("os.environ", {"FAIRMEET_VALHALLA_URL": "https://example.org/matrix"}):
                for _ in range(2):
                    riders, areas = prepare_walks(network, [origin], [place])
            access = StationAccess(station_door_links(network.platforms), {"AN"})
        self.assertEqual(fetch.call_count, 3)  # Only the two public pins can be shared across submissions.
        self.assertEqual(riders[0].direct_walks, {"Market": 8})
        self.assertEqual(access.entrances(riders[0].access_walks)[0], {"AN": 4})
        self.assertEqual(access.exits(areas[0].exit_walks)[0], {"AN": 5})

    def test_sparse_neighborhood_keeps_direct_walking_without_a_nearby_station(self):
        origin = (40.60, -73.75)
        place = SimpleNamespace(id="Local", meeting_point="Coffee shop", point=origin)
        remote = SimpleNamespace(id="Distant", meeting_point="Market", point=(40.88, -74.0))
        with patch("city_walks.urlopen") as request:
            riders, _ = prepare_walks(SimpleNamespace(platforms={}), [origin], [place, remote])
        request.assert_not_called()
        self.assertEqual(riders[0].direct_walks, {"Local": 0})
        self.assertFalse(riders[0].access_walks)


class VenueWalkingTest(unittest.TestCase):
    start = (40.7180398, -73.9856711)
    end = (40.717682, -73.988553)
    middle = (40.7180, -73.9870)

    def setUp(self):
        _public_walk.cache_clear()
        self.addCleanup(_public_walk.cache_clear)
        self.route = {"duration": 253.155, "distance": 336.237,
                      "geometry": {"type": "LineString", "coordinates":
                                   [[lon, lat] for lat, lon in (self.start, self.middle, self.end)]},
                      "legs": [{"steps": [{"mode": "walking", "maneuver": {"instruction": "Turn left."}}]}]}
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.request = stack.enter_context(patch("city_walks._pedestrian_request",
                                                 return_value={"code": "Ok", "routes": [self.route]}))
        stack.enter_context(patch.dict("os.environ", {"FAIRMEET_VALHALLA_URL": "https://example.org/test"}))

    def test_public_walk_caches_one_request_for_directions_length_time_and_geometry(self):
        found = public_venue_walk(self.start, self.end)
        self.assertEqual(found, WalkRoute(254, 336, (self.start, self.middle, self.end), ("Turn left.",)))
        self.assertIs(public_venue_walk(self.start, self.end), found)
        self.request.assert_called_once()
        self.assertEqual(self.request.call_args.args[0], "https://example.org/test/route")
        for pin in self.request.call_args.kwargs["locations"]:
            self.assertTrue(pin["search_filter"]["exclude_ferry"])
        for _ in range(2):
            self.assertEqual(tuple(walking_path(self.start, self.end, "https://example.org/test")),
                             found.points)
        self.assertEqual(self.request.call_count, 3)

    def test_same_point_is_a_zero_walk_without_contacting_the_provider(self):
        self.assertEqual(public_venue_walk(self.start, self.start), WalkRoute(0, 0, (self.start,)))
        self.request.assert_not_called()

    def test_invalid_unwalkable_and_failed_responses_never_become_cached_estimates(self):
        for changes in (
            {"duration": -1}, {"duration": float("nan")}, {"duration": FERRY_COST},
            {"distance": None}, {"distance": -2}, {"distance": 0, "duration": 0},
            {"legs": [{"steps": [{"mode": "ferry"}]}]},
            {"geometry": {"type": "LineString", "coordinates": []}},
            {"geometry": {"type": "LineString", "coordinates": [[-74, 40.7], [-74, 401]]}},
        ):
            self.request.return_value = {"routes": [{**self.route, **changes}]}
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                public_venue_walk(self.start, self.end)
        self.request.return_value = {"code": "NoRoute", "routes": []}
        with self.assertRaisesRegex(ValueError, "pedestrian route"):
            public_venue_walk(self.start, self.end)
        self.request.side_effect = TimeoutError("secret coordinates")
        with self.assertRaisesRegex(ValueError, "walking service") as failure:
            public_venue_walk(self.start, self.end)
        self.assertNotIn("secret", str(failure.exception))
        self.request.side_effect = None
        self.request.return_value = {"routes": [self.route]}
        self.assertEqual(public_venue_walk(self.start, self.end).meters, 336)
