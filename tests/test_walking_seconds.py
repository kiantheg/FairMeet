import unittest
from fractions import Fraction

from planner import MeetingArea, Rider, plan_meetup
from routing import Connection, Timetable
from station_access import DoorLink


class WalkingSecondsTest(unittest.TestCase):
    def test_one_second_changes_the_choice_between_walking_and_a_train(self):
        second = Fraction(1, 60)
        ride = Connection("Train", "A", "B", 10, 15)
        timetable = Timetable([ride], door_links=[
            DoorLink("Stairs", "A", entry_minutes=1), DoorLink("Exit", "B", exit_minutes=1),
        ])
        area = MeetingArea("Square", "Clock", {"Exit": 1 + second})

        def choose(direct_minutes):
            rider = Rider("Friend 1", {"Stairs": 2 + second}, {"Square": direct_minutes})
            result, = plan_meetup(timetable, [rider], [area], meet_by=20)
            return result.trips[0].journey

        train = choose(13 + second)
        self.assertEqual(train.legs, (ride,))
        self.assertEqual(train.leave_at, 7 - second)
        self.assertEqual(train.arrive_at, 17 + second)
        walk = choose(13)
        self.assertFalse(walk.legs)
        self.assertEqual(walk.leave_at, 7)
