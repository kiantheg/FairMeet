import unittest
from datetime import timedelta
from fractions import Fraction

from mta_group_demo import AREAS, RIDERS, SAMPLE_DATE, SAMPLE_FEED, load_group_timetable
from planner import plan_meetup


class ManhattanMeetupTest(unittest.TestCase):
    meet_by = 18 * 60 + 30

    @classmethod
    def setUpClass(cls):
        cls.timetable = load_group_timetable(SAMPLE_FEED, SAMPLE_DATE)

    def compare(self, deadline):
        return plan_meetup(self.timetable, RIDERS, AREAS, meet_by=deadline)

    def test_six_journeys_determine_the_two_area_scores(self):
        park, terminal = self.compare(self.meet_by)
        self.assertEqual([park.area.name, terminal.area.name], ["Madison Square Park", "Grand Central"])
        for area in (park, terminal):
            self.assertEqual([trip.name for trip in area.trips], ["Maya", "Luis", "Jo"])
        self.assertEqual(park.commitments, (17, 16, Fraction(35, 2)))
        self.assertEqual(terminal.commitments, (21, 11, 14))
        self.assertEqual((park.gap_minutes, terminal.gap_minutes), (Fraction(3, 2), 10))
        luis = terminal.trips[1]
        self.assertFalse(luis.journey.legs)
        self.assertEqual((luis.travel_minutes, luis.early_minutes), (11, 0))

    def test_opposite_directions_reach_the_same_monument(self):
        park, _ = self.compare(self.meet_by)
        self.assertIn("Roscoe Conkling", park.area.meeting_point)
        maya, _, jo = park.trips
        for trip, board, alight in [(maya, "636N", "634N"), (jo, "630S", "634S")]:
            with self.subTest(rider=trip.name):
                journey = trip.journey
                self.assertEqual((journey.legs[0].from_stop, journey.legs[-1].to_stop), (board, alight))
                self.assertEqual((journey.entrance.platform, journey.exit.platform), (board, alight))
                self.assertIn(journey.exit.door, park.area.exit_walks)
        self.assertNotEqual(maya.journey.exit.door, jo.journey.exit.door)
        # The Dec 2 stop_times rows for Jo's downtown run include a half-minute departure.
        self.assertEqual({leg.trip_id for leg in jo.journey.legs}, {"L0S9-6-1092-S01_105100_6..S01R"})
        self.assertEqual((jo.journey.legs[0].departs, jo.journey.legs[-1].arrives),
                         (18 * 60 + Fraction(35, 2), 18 * 60 + 24))

    def test_one_minute_later_jo_can_leave_later_by_walking_to_grand_central(self):
        _, terminal = self.compare(self.meet_by)
        later = next(result for result in self.compare(self.meet_by + 1) if result.area == terminal.area)
        jo = terminal.trips[2]
        walking_jo = later.trips[2]
        self.assertTrue(jo.journey.legs)
        self.assertEqual((jo.travel_minutes, jo.early_minutes, jo.commitment_minutes), (13, 1, 14))
        self.assertFalse(walking_jo.journey.legs)
        self.assertEqual(walking_jo.journey.leave_at, jo.journey.leave_at + 1)
        self.assertEqual((walking_jo.travel_minutes, walking_jo.early_minutes), (14, 0))

    def test_sample_rejects_uncovered_date(self):
        with self.assertRaises(ValueError):
            load_group_timetable(SAMPLE_FEED, SAMPLE_DATE + timedelta(days=1))
