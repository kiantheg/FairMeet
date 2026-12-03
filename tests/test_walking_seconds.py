import unittest
from contextlib import redirect_stdout
from fractions import Fraction
from io import StringIO

from directions import print_directions
from planner import MeetingArea, Rider, plan_meetup
from routing import Connection, Timetable
from station_access import DoorLink
from street_walking import StreetWalk


class WalkingSecondsTest(unittest.TestCase):
    def test_one_second_changes_the_choice_between_walking_and_a_train(self):
        second = Fraction(1, 60)
        ride = Connection("Train", "A", "B", 10, 15)
        timetable = Timetable([ride], door_links=[
            DoorLink("Stairs", "A", entry_minutes=1), DoorLink("Exit", "B", exit_minutes=1),
        ])
        area = MeetingArea("Square", "Clock", {"Exit": 1 + second})
        approach = StreetWalk(2 + second, ("Library", "Stairs"))

        def choose(direct_minutes):
            rider = Rider("Jo", {"Stairs": approach.minutes}, {"Square": direct_minutes})
            result, = plan_meetup(timetable, [rider], [area], meet_by=20)
            trip, = result.trips
            return trip

        # When both options leave at 00:06:59, the train gets there earlier.
        train = choose(13 + second)
        self.assertEqual(train.journey.legs, (ride,))
        self.assertEqual(train.journey.leave_at, 7 - second)
        self.assertEqual(train.journey.arrive_at, 17 + second)
        output = StringIO()
        with redirect_stdout(output):
            print_directions(train, area, walking_path=approach)
        self.assertIn("Walk 2 min 1 sec", output.getvalue())
        self.assertIn("then 1 min 1 sec to Clock", output.getvalue())

        # A 13-minute walk lets Jo leave one second later.
        walk = choose(13)
        self.assertFalse(walk.journey.legs)
        self.assertEqual(walk.journey.leave_at, 7)
