import unittest

from routing import Connection, Timetable
from station_access import DoorLink, DoorWalk


class StationRoutingTest(unittest.TestCase):
    def test_choose_doors_reaching_the_scheduled_platforms_and_meeting_point(self):
        train = Connection("U1", "A uptown", "B uptown", 10, 20)
        schedule = Timetable([train], door_links=[
            DoorLink("Near stairs", "A downtown", 1),
            DoorLink("West stairs", "A uptown", 1),
            DoorLink("Exit only", "A uptown", exit_minutes=1),
            DoorLink("Far corner", "B uptown", exit_minutes=2),
            DoorLink("Park corner", "B uptown", exit_minutes=1),
        ])
        walks = dict(
            access_walks={"Near stairs": 1, "West stairs": 3, "Exit only": 0},
            exit_walks={"Far corner": 8, "Park corner": 2},
        )
        answer = schedule.arrive_by(meet_by=23, **walks)
        self.assertEqual((answer.leave_at, answer.arrive_at, answer.legs), (6, 23, (train,)))
        self.assertEqual(answer.entrance, DoorWalk("West stairs", "A uptown", 3, 1))
        self.assertEqual(answer.exit, DoorWalk("Park corner", "B uptown", 2, 1))
        self.assertIsNone(schedule.arrive_by(meet_by=22, **walks))

    def test_cross_platform_transfer_requires_a_directed_walk_and_enough_time(self):
        inbound = Connection("A", "Home", "J1", 4, 8)
        too_early = Connection("B1", "J2", "End", 10, 20)
        exactly = Connection("B2", "J2", "End", 11, 25)
        walks = dict(meet_by=25, access_walks={"Home": 1}, exit_walks={"End": 0})
        for transfers, expected in [
            ({}, None),
            ({("J2", "J1"): 3}, None),
            ({("J1", "J2"): 3}, (inbound, exactly)),
            ({("J1", "J2"): 4}, None),
        ]:
            with self.subTest(transfers=transfers):
                schedule = Timetable([exactly, too_early, inbound], platform_transfers=transfers)
                answer = schedule.arrive_by(**walks)
                self.assertEqual(answer.legs if answer else None, expected)

    def test_equal_leave_and_arrival_choose_less_walking_including_transfers(self):
        long = Connection("Long", "A", "West", 5, 10)
        short = Connection("Short", "B", "East", 6, 13)
        last = Connection("Last", "Center", "End", 17, 20)
        schedule = Timetable([long, short, last], platform_transfers={
            ("West", "Center"): 5, ("East", "Center"): 3,
        })
        # Both leave at 4 and catch Last. Total walking via East is 2+3, via West is 1+5.
        answer = schedule.arrive_by(meet_by=20, access_walks={"A": 1, "B": 2},
                                    exit_walks={"End": 0})
        self.assertEqual(answer.legs, (short, last))

    def test_walk_only_winner_has_no_subway_doors(self):
        schedule = Timetable([Connection("A", "Start", "End", 10, 20)], door_links=[
            DoorLink("In", "Start", 1), DoorLink("Out", "End", exit_minutes=2),
        ])
        answer = schedule.arrive_by(meet_by=30, access_walks={"In": 1},
                                    exit_walks={"Out": 1}, direct_walk_minutes=10)
        self.assertEqual((answer.leave_at, answer.arrive_at), (20, 30))
        self.assertEqual((answer.legs, answer.entrance, answer.exit), ((), None, None))
