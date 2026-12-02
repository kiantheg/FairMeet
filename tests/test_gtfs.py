import tempfile
import unittest
from datetime import date
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

from gtfs import load_connections, load_route_connections
from routing import Connection, Timetable


class SubwayFeedTest(unittest.TestCase):
    wednesday = date(2026, 12, 2)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "subway.zip"
        self.tables = {
            "calendar.txt": (
                "service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date\n"
                "weekday,1,1,1,1,1,0,0,20261201,20261202\n"
                "canceled,1,1,1,1,1,0,0,20261201,20261231\n"
                "expired,1,1,1,1,1,0,0,20261101,20261201\n"
                "saturday,0,0,0,0,0,1,0,20261201,20261231\n"
            ),
            "calendar_dates.txt": (
                "service_id,date,exception_type\n"
                "canceled,20261202,2\n"
                "extra,20261202,1\n"
            ),
            "trips.txt": (
                "route_id,service_id,trip_id,direction_id\n"
                "6,weekday,regular,1\n6,extra,extra-run,1\n6,canceled,canceled-run,1\n"
                "6,expired,old,1\n6,saturday,weekend,1\n"
                "6,weekday,wrong-way,0\n6X,weekday,express,1\n"
            ),
            "stop_times.txt": (
                "trip_id,stop_id,arrival_time,departure_time,stop_sequence,pickup_type,drop_off_type\n"
                "regular,C,24:02:00,24:02:00,12,,\n"
                "regular,B,24:00:25,24:00:40,10,1,1\n"
                "regular,A,23:59:20,23:59:30,2,,\n"
                "extra-run,A,19:00:00,19:00:00,1,,\nextra-run,B,19:02:00,19:02:00,2,,\n"
            ),
        }
        for trip in ["canceled-run", "old", "weekend", "wrong-way", "express"]:
            self.tables["stop_times.txt"] += (
                f"{trip},A,18:00:00,18:00:00,1,,\n{trip},B,18:05:00,18:05:00,2,,\n"
            )

    def write_feed(self):
        with ZipFile(self.path, "w") as feed:
            for name, data in self.tables.items():
                feed.writestr(name, data)

    def load(self):
        self.write_feed()
        return load_connections(self.path, service_date=self.wednesday, route_id="6", direction_id=1)

    def test_multiple_routes_and_directions_keep_only_active_scheduled_runs(self):
        self.tables["trips.txt"] += "6X,extra,express-up,0\n7,weekday,flushing,1\n"
        for trip in ["express-up", "flushing"]:
            self.tables["stop_times.txt"] += (
                f"{trip},B,20:00:00,20:00:00,1,,\n{trip},A,20:04:00,20:04:00,2,,\n"
            )
        self.write_feed()
        legs = load_route_connections(self.path, service_date=self.wednesday, route_ids=("6", "6X"))
        self.assertCountEqual([leg.trip_id for leg in legs],
                              ["regular", "regular", "extra-run", "wrong-way", "express", "express-up"])
        self.assertIn(Connection("express-up", "B", "A", 1200, 1204), legs)
        self.assertEqual(legs, load_route_connections(
            self.path, service_date=self.wednesday, route_ids=("6X", "6", "6X")))
        south = load_route_connections(self.path, service_date=self.wednesday,
                                      route_ids=("6", "6X"), direction_id=1)
        self.assertCountEqual([leg.trip_id for leg in south], ["regular", "regular", "extra-run", "express"])

    def test_single_direction_api_still_requires_a_valid_direction(self):
        self.write_feed()
        for direction in (None, 2):
            with self.subTest(direction=direction), self.assertRaisesRegex(ValueError, "direction_id"):
                load_connections(self.path, service_date=self.wednesday, route_id="6",
                                 direction_id=direction)

    def test_service_selection_numeric_stop_order_dwell_and_midnight(self):
        legs = self.load()
        self.assertCountEqual(legs, [
            Connection("regular", "A", "B", Fraction(2879, 2), 1440 + Fraction(25, 60),
                       can_alight=False),
            Connection("regular", "B", "C", 1440 + Fraction(40, 60), 1442,
                       can_board=False),
            Connection("extra-run", "A", "B", 1140, 1142),
        ])

    def test_restricted_stop_still_allows_staying_on_the_train(self):
        schedule = Timetable(leg for leg in self.load() if leg.trip_id == "regular")

        def route(origin, destination):
            return schedule.arrive_by(meet_by=1442, access_walks={origin: 0},
                                      exit_walks={destination: 0})

        self.assertIsNone(route("B", "C"))
        self.assertIsNone(route("A", "B"))
        answer = route("A", "C")
        self.assertEqual([leg.to_stop for leg in answer.legs], ["B", "C"])
        self.assertEqual(answer.leave_at, Fraction(2879, 2))

    def test_a_date_can_be_defined_entirely_by_exceptions(self):
        del self.tables["calendar.txt"]
        self.assertEqual([c.trip_id for c in self.load()], ["extra-run"])

    def test_thirty_seconds_late_misses_a_deadline(self):
        self.tables["stop_times.txt"] = self.tables["stop_times.txt"].replace(
            "extra-run,B,19:02:00,19:02:00", "extra-run,B,19:02:30,19:02:30"
        )
        schedule = Timetable(leg for leg in self.load() if leg.trip_id == "extra-run")
        endpoints = {"access_walks": {"A": 0}, "exit_walks": {"B": 0}}
        self.assertIsNone(schedule.arrive_by(meet_by=19 * 60 + 2, **endpoints))
        self.assertIsNotNone(schedule.arrive_by(meet_by=19 * 60 + Fraction(5, 2), **endpoints))

    def test_selected_frequency_template_cannot_be_used_as_a_scheduled_train(self):
        self.tables["frequencies.txt"] = (
            "trip_id,start_time,end_time,headway_secs\nregular,05:00:00,09:00:00,300\n"
        )
        with self.assertRaisesRegex(ValueError, "frequenc"):
            self.load()
