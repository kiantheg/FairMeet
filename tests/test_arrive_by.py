import unittest

from routing import Connection, Journey, Timetable


class ArriveByTest(unittest.TestCase):
    def test_one_minute_dwell_or_two_minute_transfer(self):
        incoming = Connection("A1", "Home", "Junction", 4, 8)
        later = Connection("B2", "Junction", "Exit", 10, 26)
        for run, expected_arrival in [("B1", 30), ("A1", 24)]:
            with self.subTest(run=run):
                early = Connection(run, "Junction", "Exit", 9, 20)
                answer = Timetable([later, incoming, early]).arrive_by(
                    meet_by=30, access_walks={"Home": 4}, exit_walks={"Exit": 4}
                )
                expected_leg = early if run == "A1" else later
                self.assertEqual(answer, Journey(0, expected_arrival, (incoming, expected_leg)))

    def test_further_platform_can_let_you_leave_home_later(self):
        local = Connection("L", "Near", "Exit", 9, 18)
        express = Connection("E", "Far", "Exit", 20, 29)
        too_late = Connection("E2", "Far", "Exit", 22, 31)
        answer = Timetable([local, express, too_late]).arrive_by(
            meet_by=32, access_walks={"Near": 1, "Far": 7}, exit_walks={"Exit": 3}
        )
        self.assertEqual(answer, Journey(13, 32, (express,)))

    def test_multistop_with_tight_transfer_and_early_arrival(self):
        first = Connection("A", "West", "Middle", 10, 14)
        through = Connection("A", "Middle", "Junction", 15, 19)
        miss = Connection("Other", "Junction", "End", 20, 22)
        transfer = Connection("B", "Junction", "End", 21, 28)
        answer = Timetable([transfer, miss, through, first]).arrive_by(
            meet_by=35, access_walks={"West": 2}, exit_walks={"End": 4}
        )
        self.assertEqual(answer, Journey(8, 32, (first, through, transfer)))

    def test_earlier_departure_cannot_hide_later_feasible_feeder(self):
        early = Connection("A", "Start", "Junction", 5, 10)
        late = Connection("B", "Start", "Junction", 10, 14)
        onward = Connection("C", "Junction", "End", 16, 22)
        answer = Timetable([early, late, onward]).arrive_by(
            meet_by=25, access_walks={"Start": 0}, exit_walks={"End": 1}
        )
        self.assertEqual(answer, Journey(10, 23, (late, onward)))

    def test_walking_competes_with_transit_on_latest_departure(self):
        train = Connection("A", "Start", "End", 10, 18)
        schedule = Timetable([train])
        walks = {"access_walks": {"Start": 2}, "exit_walks": {"End": 2}}
        self.assertEqual(
            schedule.arrive_by(meet_by=22, direct_walk_minutes=12, **walks),
            Journey(10, 22, ()),
        )
        self.assertEqual(
            schedule.arrive_by(meet_by=22, direct_walk_minutes=20, **walks),
            Journey(8, 20, (train,)),
        )

    def test_arrival_deadline_includes_final_walk_and_handles_unreachable_stop(self):
        train = Connection("A", "Origin", "Exit", 20, 29)
        schedule = Timetable([train])
        for walks in ({"Exit": 2}, {"Unserved exit": 0}):
            with self.subTest(walks=walks):
                self.assertIsNone(schedule.arrive_by(
                    meet_by=30, access_walks={"Origin": 1}, exit_walks=walks
                ))

    def test_walking_without_any_trains(self):
        self.assertEqual(
            Timetable([]).arrive_by(meet_by=30, access_walks={}, exit_walks={},
                                    direct_walk_minutes=0),
            Journey(30, 30, ()),
        )

    def test_shared_platform_has_a_different_latest_train_for_each_meeting_place(self):
        early = Connection("Early", "Home", "Market", 50, 60)
        late = Connection("Late", "Home", "Market", 90, 98)
        schedule = Timetable([early, late], search_window_minutes=15)
        choices = schedule.journeys_to(100, {"Home": 1}, {"Gate": {"Market": 2}, "Cafe": {"Market": 5}},
                                       {"Cafe": 55})
        self.assertEqual(choices["Gate"], Journey(89, 100, (late,)))
        self.assertEqual(choices["Cafe"], Journey(49, 65, (early,)))
