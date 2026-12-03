import unittest
from datetime import datetime
from fractions import Fraction
from types import SimpleNamespace
from zoneinfo import ZoneInfo

from planner import RiderTiming
from routing import Connection, Journey, Timetable
from station_access import DoorWalk
from trip_guide import rider_card


class TripGuideTest(unittest.TestCase):
    day = datetime(2026, 12, 3, 18, 30, tzinfo=ZoneInfo("America/New_York"))
    due = 18 * 60 + 30

    def setUp(self):
        self.network = SimpleNamespace(
            stop_names={"A": "Uptown", "B": "Junction", "C": "Junction", "D": "Museum", "X": "Skipped"},
            trip_routes={"1st": "4", "2nd": "F", "ferry": "SIF"}, route_names={"4": "4", "F": "F", "SIF": "Staten Island Ferry"},
            trip_headsigns={"1st": "Woodlawn", "2nd": "Coney Island", "ferry": "St. George"},
            route_colors={"4": "009952", "F": "EB6800"},
            timetable=Timetable([], platform_transfers={("B", "C"): 2}),
        )

    def test_transfer_explains_both_the_connection_time_and_its_spare_seconds(self):
        legs = (Connection("1st", "A", "X", 1084, 1086, can_alight=False),
                Connection("1st", "X", "B", 1086, 1088, can_board=False),
                Connection("2nd", "C", "D", 1090 + Fraction(1, 2), 1103))
        journey = Journey(1080, 1109, legs,
                          DoorWalk("Uptown stair (40.750000, -73.990000)", "A", 3, 1),
                          DoorWalk("Museum elevator", "D", 4, 2))
        trip = RiderTiming("Friend 3", journey, self.due)
        html = rider_card(trip, 'WalkNYC map <east>', self.network, self.day, {"1st"}, delta=Fraction(1, 2))
        for phrase in ("Friend 3", "6:10:30 PM", "2m 30s between trains", "2m to change platforms", "30s to spare",
                       "1 stop", "Woodlawn", "Coney Island", "MTA update", "MTA schedule", "Museum elevator",
                       "+0m 30s vs. first pick", "29m travel", "1m early", "30m commitment",
                       "mlat=40.750000", "WalkNYC map &lt;east&gt;"):
            self.assertIn(phrase, html)
        self.assertNotIn("2 stops", html)
        self.assertNotIn("fm-trip-caution", html)
        self.assertNotIn("Uptown stair (40", html)
        self.assertNotIn("<east>", html)

    def test_same_train_continues_without_a_transfer_and_a_tight_change_is_explicit(self):
        legs = (Connection("1st", "A", "B", 1084, 1088),
                Connection("1st", "B", "D", 1089, 1100))
        def guide(legs):
            return rider_card(RiderTiming("Friend 1", Journey(1084, 1100, legs), self.due),
                              "Park entrance", self.network, self.day, set())
        on_board = guide(legs)
        self.assertIn("2 stops", on_board)
        self.assertNotIn("between trains", on_board)
        self.assertNotIn("fm-trip-caution", on_board)
        change = guide((legs[0], Connection("2nd", "B", "D", 1090, 1100)))
        self.assertIn("2m between trains", change)
        self.assertIn("same platform", change)
        summary, timeline = change.split("</summary>")
        self.assertIn("Tight transfer at Junction · no time to spare", summary)
        self.assertIn("No time to spare", timeline)
        self.network.timetable = Timetable([], same_platform_transfers={"B": 0})
        zero = guide((legs[0], Connection("2nd", "B", "D", 1088, 1100)))
        self.assertIn("Tight transfer at Junction", zero.split("</summary>")[0])
        self.assertIn("0m between trains", zero)

    def test_pickup_only_call_counts_and_missing_headsign_uses_the_full_run(self):
        legs = (Connection("1st", "A", "C", 1084, 1086, can_alight=False),
                Connection("1st", "C", "B", 1086, 1088),
                Connection("1st", "B", "D", 1089, 1100))
        self.network.timetable = Timetable(legs)
        self.network.trip_headsigns.clear()
        trip = RiderTiming("Friend 1", Journey(1084, 1088, legs[:2]), self.due)
        html = rider_card(trip, "Junction plaza", self.network, self.day, set())
        self.assertIn("Toward Museum · 2 stops", html)
        self.assertIn("Get off at Junction", html)

    def test_walking_and_overnight_ferry_have_distinct_steps(self):
        deadline = self.day.replace(day=4, hour=0, minute=10)
        walk = rider_card(RiderTiming("Friend 2", Journey(-1, 8, ()), 10), "Park", self.network, deadline, set())
        self.assertIn("Dec 03, 11:59 PM", walk)
        self.assertIn("Walk directly to Park", walk)
        ferry = Connection("ferry", "B", "D", 0, 5)
        guide = rider_card(RiderTiming("Friend 2", Journey(0, 10, (ferry,)), 10),
                           "WalkNYC map", self.network, deadline, set())
        self.assertIn("Staten Island Ferry", guide)
        self.assertIn("NYC DOT schedule", guide)
        self.assertNotIn("1 stop", guide)
