import tempfile
import unittest
from datetime import date
from fractions import Fraction
from pathlib import Path
from zipfile import ZipFile

from citywide_transit import load_subway_network
from routing import Connection, Timetable


class SubwayFeedTest(unittest.TestCase):
    wednesday = date(2026, 12, 2)

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "subway.zip"
        self.tables = {
            "stops.txt": "stop_id,stop_name\nA,A\nB,B\nC,C\n",
            "routes.txt": "route_id,route_short_name,route_type\n6,6,1\n6X,6X,1\n",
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
            ),
            "stop_times.txt": (
                "trip_id,stop_id,arrival_time,departure_time,stop_sequence,pickup_type,drop_off_type\n"
                "regular,C,24:02:00,24:02:00,12,,\n"
                "regular,B,24:00:25,24:00:40,10,1,1\n"
                "regular,A,23:59:20,23:59:30,2,,\n"
                "extra-run,A,19:00:00,19:00:00,1,,\nextra-run,B,19:02:00,19:02:00,2,,\n"
            ),
        }
        for trip in ["canceled-run", "old", "weekend"]:
            self.tables["stop_times.txt"] += (
                f"{trip},A,18:00:00,18:00:00,1,,\n{trip},B,18:05:00,18:05:00,2,,\n"
            )

    def write_feed(self):
        with ZipFile(self.path, "w") as feed:
            for name, data in self.tables.items():
                feed.writestr(name, data)

    def load(self):
        self.write_feed()
        timetable = load_subway_network(self.path, self.wednesday, door_links=()).timetable
        return [leg for run in timetable.runs.values() for leg in run if "|" not in leg.trip_id]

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

    def test_filtered_stop_times_respect_column_order_and_quoted_fields(self):
        self.tables["stop_times.txt"] = (
            "stop_id,stop_sequence,arrival_time,departure_time,note,trip_id\n"
            'A,1,19:00:00,19:00:00,"two, parts",extra-run\n\n'
            "B,2,19:02:00,19:02:00,,extra-run\n"
            "A,1,unused,unused,,old\n"
        )
        self.assertEqual(self.load(), [Connection("extra-run", "A", "B", 1140, 1142)])

    def test_cross_midnight_transfer_uses_runs_from_two_service_dates(self):
        # Yesterday's train reaches B at 00:02. Today's first train leaves at
        # 00:04. Both service days reuse the same static GTFS run IDs.
        self.tables["calendar_dates.txt"] = "service_id,date,exception_type\novernight,20261201,1\novernight,20261202,1"
        self.tables["trips.txt"] = "route_id,service_id,trip_id\n6,overnight,late\n6,overnight,early"
        self.tables["stop_times.txt"] = (
            "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n"
            "late,A,1,23:57:00,23:57:00\nlate,B,2,24:02:00,24:02:00\n"
            "early,B,1,00:04:00,00:04:00\nearly,C,2,00:08:00,00:08:00"
        )
        self.write_feed()
        network = load_subway_network(self.path, self.wednesday, door_links=())
        trip = network.timetable.arrive_by(meet_by=10, access_walks={"A": 0}, exit_walks={"C": 1})
        self.assertEqual((trip.leave_at, trip.arrive_at), (-3, 9))
        self.assertEqual([leg.trip_id for leg in trip.legs], ["20261201|late", "early"])
        self.assertNotIn("20261201|early", network.trip_dates)
        next_day = load_subway_network(self.path, self.wednesday, include_previous_evening=True, door_links=())
        self.assertIn("20261201|early", next_day.trip_dates)

    def test_selected_frequency_template_cannot_be_used_as_a_scheduled_train(self):
        self.tables["frequencies.txt"] = (
            "trip_id,start_time,end_time,headway_secs\nregular,05:00:00,09:00:00,300\n"
        )
        with self.assertRaisesRegex(ValueError, "frequenc"):
            self.load()
