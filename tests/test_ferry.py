import unittest
from datetime import date

from ferry import sailings, terminal_transfers
from routing import Connection, Timetable


class FerryTest(unittest.TestCase):
    def test_staten_island_train_connects_to_manhattan_with_boarding_time(self):
        # The weekday 6:00 PM ferry leaves before this rider can reach its gate.
        # The next sailing at 6:15 gives them time to reach the 7 PM subway.
        legs = [Connection("SIR", "S30N", "S31N", 1070, 1077),
                *sailings(date(2026, 12, 3)), Connection("1", "142N", "uptown", 1140, 1150)]
        timetable = Timetable(legs, platform_transfers=terminal_transfers({"S31": ("S31N",), "142": ("142N",)}))
        journey = timetable.arrive_by(access_walks={"S30N": 3}, exit_walks={"uptown": 2}, meet_by=1155)
        self.assertIsNotNone(journey)
        ferry = journey.legs[1]
        self.assertEqual((ferry.from_stop, ferry.to_stop, ferry.departs, ferry.arrives), ("stgeorge", "whitehall", 1095, 1120))
        self.assertEqual(journey.arrive_at, 1152)
