import unittest
from datetime import timedelta
from fractions import Fraction

from mta_demo import ENTRY, EXIT, SAMPLE_DATE, SAMPLE_FEED, compare_routes
from service_time import clock_time


class MtaCorridorTest(unittest.TestCase):
    def test_published_train_and_estimated_door_walks(self):
        train, best = compare_routes(SAMPLE_FEED, SAMPLE_DATE, 18 * 60 + 30, 10)
        self.assertEqual(best, train)
        leg, = best.legs
        self.assertEqual((leg.trip_id, leg.from_stop, leg.to_stop),
                         ("L0S9-6-1092-S01_105100_6..S01R", "633S", "634S"))
        self.assertEqual((clock_time(leg.departs), clock_time(leg.arrives)), ("6:23 PM", "6:24 PM"))
        self.assertEqual((clock_time(best.leave_at), clock_time(best.arrive_at)), ("6:21 PM", "6:29 PM"))
        self.assertEqual((best.entrance.door, best.exit.door), (ENTRY, EXIT))

    def test_deadline_one_second_before_the_next_train_reaches_the_monument(self):
        deadline = 18 * 60 + 32 + Fraction(30, 60)
        early, _ = compare_routes(SAMPLE_FEED, SAMPLE_DATE, deadline - Fraction(1, 60), 10)
        on_time, _ = compare_routes(SAMPLE_FEED, SAMPLE_DATE, deadline, 10)
        self.assertEqual(clock_time(early.legs[0].departs), "6:23 PM")
        self.assertEqual(clock_time(on_time.legs[0].departs), "6:26:30 PM")
        self.assertEqual(on_time.arrive_at, deadline)

    def test_direct_walk_can_win(self):
        train, best = compare_routes(SAMPLE_FEED, SAMPLE_DATE, 18 * 60 + 30, 8)
        self.assertTrue(train.legs)
        self.assertEqual(best.legs, ())
        self.assertEqual(clock_time(best.leave_at), "6:22 PM")

    def test_dated_sample_is_only_valid_on_its_service_day(self):
        with self.assertRaisesRegex(ValueError, "no downtown 6 schedule"):
            compare_routes(SAMPLE_FEED, SAMPLE_DATE + timedelta(days=1), 18 * 60 + 30, 10)
