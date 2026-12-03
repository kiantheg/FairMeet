import io
import unittest
from fractions import Fraction
from unittest.mock import patch
from urllib.error import HTTPError, URLError

from midtown_walks import CLOCK, PASSAGE_MINUTES, TERMINAL_ENTRANCE
from mta_landmarks import PARK, PARK_DOWNTOWN, PARK_UPTOWN
from origin_walks import ENTRANCE_PINS, TYPED_DOOR_LINKS, build_origin_walks, candidate_doors


def response_for(endpoint, seconds=80.2, *, indoor=False):
    steps = [{"travel_mode": "pedestrian", "instruction": "Walk along the sidewalk."},
             {"travel_mode": "pedestrian", "instruction": "You have arrived."}]
    if indoor:
        steps[0].update(type=42, instruction="Enter the building.")
    return {"id": endpoint, "trip": {"status": 0, "legs": [{"maneuvers": steps}],
                                     "summary": {"time": seconds}}}


class OriginWalksTest(unittest.TestCase):
    def test_union_square_and_59th_origins_can_board_at_their_own_station(self):
        cases = (("635", (40.7351896, -73.9897744)), ("629", (40.7624269, -73.9683854)))
        for station, pin in cases:
            with self.subTest(station=station):
                doors = candidate_doors(pin)
                self.assertEqual(ENTRANCE_PINS[doors[0]], pin)
                platforms = {link.platform for link in TYPED_DOOR_LINKS if link.door in doors}
                self.assertTrue({station + "N", station + "S"} <= platforms)

    def test_different_origins_get_nearby_doors_with_verified_directions(self):
        doors = candidate_doors(ENTRANCE_PINS[PARK_DOWNTOWN])
        self.assertIn(PARK_DOWNTOWN, doors)
        self.assertIn(PARK_UPTOWN, doors)
        self.assertLessEqual(len(doors), 4)
        for platform in ("634S", "634N"):
            self.assertTrue(any(link.platform == platform and link.door in doors
                                and link.entry_minutes is not None for link in TYPED_DOOR_LINKS))
        with self.assertRaisesRegex(ValueError, "corridor"):
            candidate_doors((40.57, -73.98))

    @patch("origin_walks.sleep")
    @patch("origin_walks.fetch_pedestrian_route")
    def test_zero_at_door_and_direct_street_plus_indoor_once(self, fetch, _sleep):
        fetch.side_effect = lambda endpoint, *args, **kwargs: response_for(endpoint)
        walks = build_origin_walks(ENTRANCE_PINS[PARK_DOWNTOWN])
        self.assertEqual(walks[PARK_DOWNTOWN].minutes, 0)
        self.assertEqual(walks[PARK.meeting_point].minutes, Fraction(81, 60))
        self.assertEqual(walks[CLOCK].minutes, walks[TERMINAL_ENTRANCE].minutes + PASSAGE_MINUTES)
        self.assertEqual(walks[CLOCK].nodes[-2:], (TERMINAL_ENTRANCE, CLOCK))
        self.assertNotIn(PARK_DOWNTOWN, [call.args[0] for call in fetch.call_args_list])

    @patch("origin_walks.sleep")
    @patch("origin_walks.fetch_pedestrian_route")
    def test_missing_path_skipped_but_provider_failure_is_visible(self, fetch, _sleep):
        def route(endpoint, *args, **kwargs):
            if endpoint == PARK_UPTOWN:
                raise HTTPError("url", 400, "", {}, io.BytesIO(b'{"error_code":442}'))
            return response_for(endpoint)
        fetch.side_effect = route
        walks = build_origin_walks(ENTRANCE_PINS[PARK_DOWNTOWN])
        self.assertNotIn(PARK_UPTOWN, walks)
        self.assertIn(PARK.meeting_point, walks)
        fetch.side_effect = URLError("Sensitive location")
        with self.assertRaises(ValueError) as failure:
            build_origin_walks(ENTRANCE_PINS[PARK_DOWNTOWN])
        self.assertNotIn("Sensitive location", str(failure.exception))

    @patch("origin_walks.sleep")
    @patch("origin_walks.fetch_pedestrian_route")
    def test_two_pins_snapped_to_the_same_walkway_accept_zero(self, fetch, _sleep):
        fetch.side_effect = lambda end, *args, **kwargs: response_for(end, 0 if end == PARK_DOWNTOWN else 60)
        lat, lon = ENTRANCE_PINS[PARK_DOWNTOWN]
        self.assertEqual(build_origin_walks((lat + 0.00001, lon))[PARK_DOWNTOWN].minutes, 0)

    @patch("origin_walks.sleep")
    @patch("origin_walks.fetch_pedestrian_route")
    def test_terminal_indoor_shortcut_retried_with_sidewalk_waypoint(self, fetch, _sleep):
        def route(endpoint, *args, via=None, **kwargs):
            return response_for(endpoint, indoor=endpoint == TERMINAL_ENTRANCE and via is None)
        fetch.side_effect = route
        walks = build_origin_walks(ENTRANCE_PINS[PARK_DOWNTOWN])
        self.assertIn(CLOCK, walks)
        terminal_calls = [call for call in fetch.call_args_list if call.args[0] == TERMINAL_ENTRANCE]
        self.assertEqual(len(terminal_calls), 2)
        self.assertIsNotNone(terminal_calls[1].kwargs["via"])
