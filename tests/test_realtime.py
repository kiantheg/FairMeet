import io
import unittest
from datetime import date, datetime
from fractions import Fraction
from unittest.mock import patch
from urllib.error import URLError
from zoneinfo import ZoneInfo

from realtime import Snapshot, StopChange, TripChange, collect_updates, feed_url, fetch_feed, service_minutes

try:
    from google.transit import gtfs_realtime_pb2 as pb
except ImportError:
    pb = None


class FeedSelectionTest(unittest.TestCase):
    def test_fetch_once_per_active_family_including_shuttles_and_express(self):
        for variant, group in (("6X", "1"), ("7X", "7"), ("FX", "F"), ("FS", "B"), ("H", "A")):
            self.assertEqual(feed_url(variant), feed_url(group))
        self.assertEqual(fetch_feed("unknown").status, "unsupported")
        routes = {"a": "1", "b": "6X", "c": "F", "d": "FS"}
        with patch("realtime.fetch_feed", return_value=Snapshot("unavailable")) as fetch:
            batch = collect_updates(routes, date(2026, 12, 3))
        self.assertEqual(fetch.call_count, 2)
        self.assertEqual(set(batch.feeds), {feed_url("1"), feed_url("F")})
        self.assertEqual(batch.changes, {})

    def test_service_seconds_handle_midnight_and_both_dst_transitions(self):
        nyc = ZoneInfo("America/New_York")
        for day, instant, minutes in (
            (date(2026, 12, 3), datetime(2026, 12, 4, 0, 1, 30, tzinfo=nyc), Fraction(2883, 2)),
            (date(2026, 11, 1), datetime(2026, 11, 1, 1, 30, fold=0, tzinfo=nyc), 30),
            (date(2026, 11, 1), datetime(2026, 11, 1, 1, 30, fold=1, tzinfo=nyc), 90),
            (date(2026, 3, 8), datetime(2026, 3, 8, 3, 0, tzinfo=nyc), 180),
        ):
            with self.subTest(instant=instant):
                self.assertEqual(service_minutes(instant.timestamp(), day), minutes)


@unittest.skipUnless(pb, "Install gtfs-realtime-bindings to test decoding.")
class RealtimeTest(unittest.TestCase):
    now = 1796285940
    day = date(2026, 12, 3)
    static = "AFA26-Weekday-00_020550_1..N15R"
    short = "020550_1..N15R"

    def setUp(self):
        clock = patch("realtime.time", return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.feed = pb.FeedMessage()
        self.feed.header.gtfs_realtime_version = "1.0"
        self.feed.header.timestamp = self.now
        self.run = self.feed.entity.add(id="train").trip_update
        self.run.trip.trip_id = self.short
        self.run.trip.route_id = "1"
        self.run.trip.start_date = "20261203"
        self.stop = self.run.stop_time_update.add(stop_id="123N")
        self.stop.arrival.time = self.now + 60
        self.stop.departure.time = self.now + 90

    def snapshot(self):
        with patch("realtime.urlopen", return_value=io.BytesIO(self.feed.SerializeToString())):
            return fetch_feed("1")

    def changes(self, routes=None, day=None, snapshot=None):
        return collect_updates(routes or {self.static: "1"}, day or self.day,
                               snapshots={feed_url("1"): snapshot or self.snapshot()}).changes

    def test_unique_full_identity_and_stop_times(self):
        stop = self.changes()[self.static].stops["123N"]
        self.assertEqual(stop.arrival, service_minutes(self.now + 60, self.day))
        self.assertEqual(stop.departure, service_minutes(self.now + 90, self.day))
        for routes in ({self.static: "2"}, {"other_020550_1..N99R": "1"},
                       {self.static: "1", "OtherPrefix_" + self.short: "1"}):
            with self.subTest(routes=routes):
                self.assertFalse(self.changes(routes))
        self.assertFalse(self.changes(day=date(2026, 12, 2)))
        self.run.trip.trip_id = self.static
        self.assertIn(self.static, self.changes({self.static: "1", "Other_" + self.short: "1"}))

    def test_missing_stale_or_unrelated_updates_keep_schedule(self):
        snap = self.snapshot()
        self.clock.return_value = self.now + 61
        self.assertEqual(snap.status, "stale")
        self.assertFalse(self.changes(snapshot=snap))
        self.clock.return_value = self.now
        self.run.timestamp = self.now - 61
        self.assertFalse(self.changes())
        self.run.ClearField("timestamp")
        self.run.trip.schedule_relationship = pb.TripDescriptor.UNSCHEDULED
        self.assertFalse(self.changes())

    def test_decode_relative_delays_skips_and_no_data(self):
        self.run.delay = -15
        self.stop.arrival.delay = 900  # The absolute event wins.
        self.stop.ClearField("departure")
        self.stop.departure.delay = 30
        self.run.stop_time_update.add(stop_id="124N", schedule_relationship=self.stop.SKIPPED)
        self.run.stop_time_update.add(stop_id="125N", schedule_relationship=self.stop.NO_DATA)
        self.assertEqual(self.changes()[self.static], TripChange(delay=Fraction(-1, 4), stops={
            "123N": StopChange(arrival=service_minutes(self.now + 60, self.day), departure_delay=Fraction(1, 2)),
            "124N": StopChange(skipped=True), "125N": StopChange(no_data=True),
        }))

    def test_cancelled_and_deleted_trips_need_no_stop_updates(self):
        self.run.ClearField("stop_time_update")
        for relation in (pb.TripDescriptor.CANCELED, pb.TripDescriptor.DELETED):
            self.run.trip.schedule_relationship = relation
            self.assertEqual(self.changes()[self.static], TripChange(cancelled=True))

    def test_adjacent_service_dates_share_one_feed_and_keep_distinct_run_ids(self):
        prior = date(2026, 12, 2)
        previous_run = "20261202|" + self.static
        for identifier in (self.short, self.static):
            with self.subTest(identifier=identifier):
                self.run.trip.start_date = "20261202"
                self.run.trip.trip_id = identifier
                snapshot = self.snapshot()
                with patch("realtime.fetch_feed", return_value=snapshot) as fetch:
                    batch = collect_updates({self.static: "1", previous_run: "1"}, self.day,
                                            trip_dates={self.static: self.day, previous_run: prior})
                fetch.assert_called_once()
                self.assertEqual(set(batch.changes), {previous_run})
                self.assertEqual(batch.changes[previous_run].stops["123N"].arrival,
                                 service_minutes(self.now + 60, self.day))

    def test_duplicate_live_runs_and_repeated_stops_are_ambiguous(self):
        self.feed.entity.add(id="duplicate").trip_update.CopyFrom(self.run)
        self.assertFalse(self.changes())
        del self.feed.entity[1]
        self.run.stop_time_update.add(stop_id="123N").arrival.delay = 60
        self.assertFalse(self.changes())

    def test_unreadable_or_unsupported_payload_falls_back(self):
        self.feed.header.incrementality = pb.FeedHeader.DIFFERENTIAL
        self.assertEqual(self.snapshot().status, "unavailable")
        for failure in (URLError("service unavailable"), None):
            with patch("realtime.urlopen", return_value=io.BytesIO(b"invalid"), side_effect=failure):
                self.assertEqual(fetch_feed("1").status, "unavailable")
