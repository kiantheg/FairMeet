import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from midtown_walks import CLOCK, JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE
from valhalla_walks import GROUP_ENDPOINTS, jo_walks_from_responses, load_group_walks
from mta_landmarks import (
    ASTOR_UPTOWN, LUIS_START, MAYA_START, PARK, PARK_DOWNTOWN, PARK_UPTOWN,
    STAIRS_33_DOWNTOWN, STAIRS_33_UPTOWN,
)


def route(destination, seconds):
    return {
        "id": destination,
        "trip": {
            "status": 0, "summary": {"time": seconds},
            "legs": [{"maneuvers": [
                {"instruction": "Walk south.", "travel_mode": "pedestrian"},
                {"instruction": "You have arrived.", "travel_mode": "pedestrian"},
            ]}],
        },
    }


class ValhallaWalkingTest(unittest.TestCase):
    def test_door_stops_at_sidewalk_and_direct_walk_continues_to_clock(self):
        routes = {door: route(door, 60.25)
                  for door in (LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE)}
        paths = jo_walks_from_responses(routes)
        self.assertEqual(paths[LEX_DOWNTOWN].minutes, Fraction(61, 60))
        self.assertEqual(paths[CLOCK].minutes, Fraction(61, 60) + 2)
        self.assertEqual(paths[CLOCK].nodes,
                         (JO_START, "Walk south.", TERMINAL_ENTRANCE, CLOCK))

    def test_rejected_or_mislabelled_route_cannot_be_used_as_a_walk(self):
        for bad in ({"error": "No route found"}, route(LEX_ELEVATOR, 70),
                    route(LEX_DOWNTOWN, -1)):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                routes = {door: route(door, 60)
                          for door in (LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE)}
                routes[LEX_DOWNTOWN] = bad
                jo_walks_from_responses(routes)


class GroupWalkReplayTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "group.json"
        self.routes = {origin: {end: route(f"{origin} -> {end}", 60.25) for end in ends}
                       for origin, ends in GROUP_ENDPOINTS.items()}

    def load(self):
        self.path.write_text(json.dumps({"routes": self.routes}), encoding="utf-8")
        return load_group_walks(self.path)

    def test_pedestrian_routes_start_at_each_landmark_or_exit(self):
        paths = self.load()
        park = PARK.meeting_point
        expected = {
            MAYA_START: {ASTOR_UPTOWN, park, TERMINAL_ENTRANCE, CLOCK},
            LUIS_START: {STAIRS_33_DOWNTOWN, STAIRS_33_UPTOWN, park, TERMINAL_ENTRANCE, CLOCK},
            JO_START: {LEX_DOWNTOWN, LEX_ELEVATOR, park, TERMINAL_ENTRANCE, CLOCK},
            PARK_UPTOWN: {park}, PARK_DOWNTOWN: {park},
        }
        self.assertEqual({start: set(walks) for start, walks in paths.items()}, expected)
        for start, ends in expected.items():
            for end in ends:
                self.assertEqual(paths[start][end].nodes[0], start)
                self.assertEqual(paths[start][end].nodes[-1], end)
        for origin in (MAYA_START, LUIS_START, JO_START):
            outside = paths[origin][TERMINAL_ENTRANCE]
            self.assertEqual(paths[origin][CLOCK].nodes, (*outside.nodes, CLOCK))
            self.assertEqual(paths[origin][CLOCK].minutes, outside.minutes + 2)
        self.assertEqual(paths[PARK_UPTOWN][park].minutes, Fraction(61, 60))

    def test_missing_park_exit_path_is_reported(self):
        del self.routes[PARK_UPTOWN][PARK.meeting_point]
        with self.assertRaisesRegex(ValueError, "23rd St"):
            self.load()

    def test_same_endpoint_for_another_origin_cannot_be_substituted(self):
        self.routes[LUIS_START][TERMINAL_ENTRANCE] = self.routes[MAYA_START][TERMINAL_ENTRANCE]
        with self.assertRaisesRegex(ValueError, "Grand Central"):
            self.load()
