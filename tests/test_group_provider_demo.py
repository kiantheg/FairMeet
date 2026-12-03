import io
import socket
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from mta_group_demo import SAMPLE_DATE, SAMPLE_FEED, load_group_timetable, main
from mta_landmarks import PARK, RIDER_STARTS, mapped_group
from planner import plan_meetup
from service_time import clock_time, duration
from valhalla_walks import load_group_walks


def replay(*options):
    args = ["mta_group_demo.py", "--valhalla", "--meet-by", "18:30", *options]
    output = io.StringIO()
    with patch.object(sys, "argv", args), redirect_stdout(output):
        with patch.object(socket, "socket", side_effect=AssertionError("Replay opened a socket")):
            main()
    return output.getvalue()


class GroupProviderDemoTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.paths = load_group_walks()
        riders, areas = mapped_group(cls.paths)
        timetable = load_group_timetable(SAMPLE_FEED, SAMPLE_DATE)
        cls.results = plan_meetup(timetable, riders, areas, meet_by=18 * 60 + 30)

    def test_six_journeys_set_the_group_order(self):
        # Reference journeys checked against the saved pedestrian seconds and the
        # published stop times for each train serving both endpoint platforms.
        scores = [(result.area.name, duration(result.longest_commitment), duration(result.gap_minutes))
                  for result in self.results]
        self.assertEqual(scores, [("Madison Square Park", "16m 6s", "3m 27s"),
                                  ("Grand Central", "20m 1s", "10m 49s")])
        expected = {
            "Madison Square Park": [
                ("Maya", "636N", "6:13:59 PM", "6:26:15 PM"),
                ("Luis", "Walk", "6:17:21 PM", "6:30 PM"),
                ("Jo", "630S", "6:13:54 PM", "6:28:05 PM"),
            ],
            "Grand Central": [
                ("Maya", "636N", "6:09:59 PM", "6:28 PM"),
                ("Luis", "Walk", "6:20:48 PM", "6:30 PM"),
                ("Jo", "630S", "6:17:24 PM", "6:29 PM"),
            ],
        }
        for result in self.results:
            journeys = []
            for trip in result.trips:
                journey = trip.journey
                board = journey.legs[0].from_stop if journey.legs else "Walk"
                journeys.append((trip.name, board, clock_time(journey.leave_at), clock_time(journey.arrive_at)))
            self.assertEqual(journeys, expected[result.area.name])

    def test_public_view_keeps_personal_paths_private(self):
        output = replay()
        for start in RIDER_STARTS.values():
            self.assertNotIn(start, output)
        for result in self.results:
            self.assertIn(result.area.meeting_point, output)

    def test_private_park_directions_follow_the_selected_side_of_the_station(self):
        park = next(result for result in self.results if result.area.name == PARK.name)
        maya = next(trip for trip in park.trips if trip.name == "Maya")
        entry, exit_walk = maya.journey.entrance, maya.journey.exit
        approach = self.paths[RIDER_STARTS["Maya"]][entry.door]
        final_walk = self.paths[exit_walk.door][park.area.meeting_point]
        self.assertEqual((entry.street_minutes, exit_walk.street_minutes),
                         (approach.minutes, final_walk.minutes))
        output = replay("--rider", "Maya")
        self.assertIn(" → ".join(approach.nodes), output)
        self.assertIn(" → ".join(final_walk.nodes), output)
