import io
import socket
import sys
import unittest
from contextlib import redirect_stdout
from datetime import timedelta
from unittest.mock import patch

from gtfs import CORRIDOR_SAMPLE
from mta_group_demo import main
from mta_landmarks import (
    LEX_DOWNTOWN, LEX_ELEVATOR, PARK, PARK_DOWNTOWN, PARK_UPTOWN, RIDER_STARTS,
    SAMPLE_DATE, load_group_timetable, mapped_group,
)
from planner import plan_meetup
from service_time import clock_time, duration
from valhalla_walks import load_group_walks


def replay(*options):
    args = ["mta_group_demo.py", *options]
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
        timetable = load_group_timetable(CORRIDOR_SAMPLE, SAMPLE_DATE)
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

        # Jo's last leg is the original single-rider 28 St → 23 St schedule check.
        park = next(result for result in self.results if result.area.name == PARK.name)
        last = next(trip for trip in park.trips if trip.name == "Jo").journey.legs[-1]
        self.assertEqual((last.trip_id, last.from_stop, last.to_stop, clock_time(last.departs), clock_time(last.arrives)),
                         ("L0S9-6-1092-S01_105100_6..S01R", "633S", "634S", "6:23 PM", "6:24 PM"))

    def test_public_view_keeps_personal_paths_private(self):
        output = replay()
        self.assertEqual(output, replay("--valhalla"))
        self.assertIn("© OpenStreetMap contributors", output)
        for private_place in (*RIDER_STARTS.values(), LEX_ELEVATOR, LEX_DOWNTOWN):
            self.assertNotIn(private_place, output)
        for result in self.results:
            self.assertIn(result.area.meeting_point, output)

    def test_private_park_directions_follow_the_selected_side_of_the_station(self):
        park = next(result for result in self.results if result.area.name == PARK.name)
        for name, platform, door in (("Maya", "634N", PARK_UPTOWN), ("Jo", "634S", PARK_DOWNTOWN)):
            with self.subTest(rider=name):
                trip = next(trip for trip in park.trips if trip.name == name)
                entry, exit_walk = trip.journey.entrance, trip.journey.exit
                self.assertEqual((exit_walk.platform, exit_walk.door), (platform, door))
                approach = self.paths[RIDER_STARTS[name]][entry.door]
                final_walk = self.paths[door][park.area.meeting_point]
                self.assertEqual((entry.street_minutes, exit_walk.street_minutes),
                                 (approach.minutes, final_walk.minutes))
                output = replay("--rider", name)
                self.assertIn(" → ".join(approach.nodes), output)
                self.assertIn(" → ".join(final_walk.nodes), output)

    def test_jo_leaves_seventeen_seconds_later_by_subway_than_by_walking(self):
        result = replay("--meet-by", "18:31", "--rider", "Jo").split("| Grand Central |", 1)[1]
        self.assertIn(f"{LEX_DOWNTOWN} | 1m 36s on foot", result)
        self.assertIn(f"{LEX_ELEVATOR} | 3m 10s on foot", result)
        self.assertIn("11m 53s to the E 42nd St entrance + 2m inside to the clock. "
                      "Leave 6:17:07 PM, arrive 6:31 PM.", result)
        self.assertIn(f"Enter at the {LEX_DOWNTOWN}. Leave 6:17:24 PM, arrive 6:29 PM.", result)
        self.assertRegex(result, r"Jo\s+6:17:24 PM\s+6:29 PM\s+11m 36s\s+2m\s+13m 36s\s+Downtown 6")

    def test_sample_rejects_uncovered_date(self):
        with self.assertRaisesRegex(ValueError, "no scheduled"):
            load_group_timetable(CORRIDOR_SAMPLE, SAMPLE_DATE + timedelta(days=1))
