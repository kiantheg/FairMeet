import unittest
from fractions import Fraction

from midtown_walks import CLOCK, JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, TERMINAL_ENTRANCE
from valhalla_walks import jo_walks_from_responses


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
