import unittest

from planner import MeetingArea, Rider, plan_meetup
from routing import Connection, Timetable
from station_access import DoorLink


class MeetupTimingTest(unittest.TestCase):
    meet_by = 18 * 60 + 30

    def test_farther_balanced_choices_remain_visible_below_the_shortlist(self):
        times = {"Square": (10, 10), "Market": (20, 17), "Park": (25, 19), "Cafe": (31, 6)}
        riders = [Rider(f"Friend {i + 1}", {}, {name: pair[i] for name, pair in times.items()})
                  for i in range(2)]
        areas = [MeetingArea(name, name, {}) for name in times]
        results = plan_meetup(Timetable([]), riders, areas, meet_by=100)
        self.assertEqual([(r.area.name, r.extra_over_benchmark) for r in results],
                         [("Square", 0), ("Market", 10), ("Park", 15)])

    def setUp(self):
        self.riders = [
            Rider("Maya", {"M": 2}, {"Market": 32}),
            Rider("Luis", {}, {"Park": 28, "Market": 31}),
            Rider("Jo", {}, {"Park": 34, "Market": 18}),
        ]
        self.areas = [
            MeetingArea("Park", "Park gate", {"P": 2}),
            MeetingArea("Market", "Market entrance", {}),
        ]

    def plan(self, minutes_late=0):
        timetable = Timetable([
            Connection("early", "M", "P", 17 * 60 + 50, 18 * 60 + 18),
            Connection("usual", "M", "P", 18 * 60 + 2, 18 * 60 + 26 + minutes_late),
        ])
        return plan_meetup(timetable, self.riders, self.areas, meet_by=self.meet_by)

    def test_compares_full_commitments_to_the_same_meeting_point(self):
        park, market = self.plan()
        self.assertEqual([park.area.name, market.area.name], ["Park", "Market"])
        maya, luis, jo = park.trips
        self.assertEqual([trip.name for trip in park.trips], ["Maya", "Luis", "Jo"])
        self.assertEqual((maya.journey.leave_at, maya.journey.arrive_at), (1080, 1108))
        self.assertEqual((maya.travel_minutes, maya.early_minutes, maya.commitment_minutes),
                         (28, 2, 30))
        self.assertEqual((luis.commitment_minutes, jo.commitment_minutes), (28, 34))
        self.assertEqual((park.longest_commitment, park.gap_minutes, park.meets_target),
                         (34, 6, True))
        self.assertEqual((market.longest_commitment, market.gap_minutes), (32, 14))

    def test_three_minutes_later_at_the_platform_changes_the_recommendation(self):
        # Usual train now reaches P at 6:29; the two-minute final walk misses dinner.
        result = self.plan(minutes_late=3)
        self.assertEqual([(r.area.name, r.extra_over_benchmark) for r in result], [("Market", 0), ("Park", 10)])

    def test_early_wait_counts_even_if_every_park_journey_takes_25_minutes(self):
        # Maya leaves at 5:50 and reaches the gate at 6:15. Dinner is at 6:30.
        timetable = Timetable([Connection("early", "M", "P", 17 * 60 + 50, 18 * 60 + 13)])
        riders = [
            Rider("Maya", {"M": 0}, {"Market": 30}),
            Rider("Luis", {}, {"Park": 25, "Market": 30}),
            Rider("Jo", {}, {"Park": 25, "Market": 32}),
        ]
        result = plan_meetup(timetable, riders, self.areas, meet_by=self.meet_by)
        # Park's longest commitment is 40. Market sets the cutoff at 32 + 5.
        self.assertEqual([(r.area.name, r.extra_over_benchmark) for r in result], [("Market", 0), ("Park", 8)])

    def test_a_door_to_the_correct_platform_can_change_the_recommendation(self):
        six = 18 * 60
        trains = [
            Connection("north train", "North platform", "P", six + 7, six + 25),
            Connection("south train", "South platform", "Elsewhere", six + 7, six + 20),
        ]
        doors = [
            DoorLink("East stairs", "South platform", entry_minutes=2),
            DoorLink("West stairs", "North platform", entry_minutes=2),
        ]
        self.riders[0] = Rider("Maya", {"East stairs": 1, "West stairs": 14}, {"Market": 32})

        # The train for Park boards on the north platform. Via West, Maya must
        # leave at 5:51, a 39-minute commitment outside the 37-minute cutoff.
        options = plan_meetup(Timetable(trains, door_links=doors), self.riders,
                              self.areas, meet_by=self.meet_by)
        self.assertEqual([(r.area.name, r.extra_over_benchmark) for r in options], [("Market", 0), ("Park", 7)])

        # Add a real passage in this fixture. The same train is now reachable
        # via East at 6:04, for 26 minutes of commitment.
        doors.append(DoorLink("East stairs", "North platform", entry_minutes=2))
        options = plan_meetup(Timetable(trains, door_links=doors), self.riders,
                              self.areas, meet_by=self.meet_by)
        self.assertEqual([r.area.name for r in options], ["Park", "Market"])
        maya = options[0].trips[0]
        self.assertEqual((maya.journey.entrance.door, maya.commitment_minutes),
                         ("East stairs", 26))

    def test_exclude_an_area_if_one_person_cannot_reach_it(self):
        self.riders[2] = Rider("Jo", {}, {"Market": 18})
        self.assertEqual([r.area.name for r in self.plan()], ["Market"])
        self.riders[2] = Rider("Jo", {})
        self.assertEqual(self.plan(), [])

    def test_fallback_reports_who_has_the_longest_commitment(self):
        self.riders[2] = Rider("Jo", {}, {"Park": 48, "Market": 54})
        (park,) = self.plan()
        self.assertFalse(park.meets_target)
        self.assertEqual((park.area.name, park.longest_commitment, park.gap_minutes),
                         ("Park", 48, 20))
        self.assertEqual([t.name for t in park.trips
                          if t.commitment_minutes == park.longest_commitment], ["Jo"])
