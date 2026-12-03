import io
import unittest
from datetime import date
from unittest.mock import patch
from urllib.error import URLError

from realtime import feed_url, fetch_feed, unique_live_ids

try:
    from google.transit import gtfs_realtime_pb2 as pb
except ImportError:
    pb = None


class FeedSelectionTest(unittest.TestCase):
    def test_express_variants_and_shuttles_use_their_published_group(self):
        for variant, group in (("6X", "1"), ("7X", "7"), ("FX", "F"), ("FS", "B"), ("H", "A")):
            self.assertEqual(feed_url(variant), feed_url(group))
        self.assertIsNone(feed_url("unknown"))
        self.assertEqual(fetch_feed("unknown").status, "unsupported")

    def test_partial_id_must_be_unique_within_the_days_active_route(self):
        trips = {"Weekday_020550_6..N15R": "6", "Detour_020550_6..N15R": "6",
                 "OtherLine_020550_6..N15R": "6X", "Unusual": "1"}
        self.assertEqual(unique_live_ids(trips), {"OtherLine_020550_6..N15R": "020550_6..N15R"})


@unittest.skipUnless(pb, "Install gtfs-realtime-bindings to test decoding.")
class RealtimeTest(unittest.TestCase):
    now = 1796285940
    service_date = date(2026, 12, 3)
    static = "AFA26-Weekday-00_020550_1..N15R"

    def setUp(self):
        clock = patch("realtime.time", return_value=self.now)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.feed = pb.FeedMessage()
        self.feed.header.gtfs_realtime_version = "1.0"
        self.feed.header.timestamp = self.now
        self.run = self.feed.entity.add(id="train").trip_update
        self.run.trip.trip_id = "020550_1..N15R"
        self.run.trip.route_id = "1"
        self.run.trip.start_date = "20261203"
        self.stop = self.run.stop_time_update.add(stop_id="123N")
        self.stop.arrival.time = self.now + 60
        self.stop.departure.time = self.now + 90

    def snapshot(self):
        with patch("realtime.urlopen", return_value=io.BytesIO(self.feed.SerializeToString())):
            return fetch_feed("1")

    def check(self, snapshot, *, route="1", trip=None, day=None, stop="123N", departure=False):
        trip = trip or self.static
        return snapshot.stop_update(route, trip, day or self.service_date, stop,
                                    live_trip_id=unique_live_ids({trip: route}).get(trip), departure=departure)

    def test_identity_includes_full_run_shape_day_route_and_directional_stop(self):
        live = self.snapshot()
        self.assertEqual(live.status, "fresh")
        self.assertEqual(self.check(live).time, self.now + 60)
        self.assertEqual(self.check(live, departure=True).time, self.now + 90)
        self.assertEqual(live.stop_update("1", self.static, self.service_date, "123N").status, "unmatched")
        for change in ({"trip": "other_020550_1..N99R"}, {"day": date(2026, 12, 2)},
                       {"route": "2"}, {"stop": "123S"}):
            self.assertEqual(self.check(live, **change).status, "unmatched")
        self.stop.ClearField("departure")
        self.assertEqual(self.check(self.snapshot(), departure=True).status, "unmatched")

    def test_timestamps_at_feed_and_trip_level_expire(self):
        live = self.snapshot()
        self.clock.return_value = self.now + 61
        self.assertEqual(self.check(live).status, "stale")
        self.assertEqual(live.status, "stale")
        self.clock.return_value = self.now
        self.run.timestamp = self.now - 61
        self.assertEqual(self.check(self.snapshot()).status, "stale")

    def test_cancelled_and_skipped_services_do_not_return_a_prediction(self):
        self.stop.schedule_relationship = pb.TripUpdate.StopTimeUpdate.SKIPPED
        self.assertEqual(self.check(self.snapshot()).status, "skipped")
        self.run.trip.schedule_relationship = pb.TripDescriptor.CANCELED
        self.assertEqual(self.check(self.snapshot()).status, "cancelled")
        self.assertIsNone(self.check(self.snapshot()).time)

    def test_duplicate_live_runs_are_ambiguous_and_fail_closed(self):
        self.feed.entity.add(id="duplicate").trip_update.CopyFrom(self.run)
        self.assertEqual(self.check(self.snapshot()).status, "unmatched")

    def test_unreadable_or_unsupported_payload_falls_back(self):
        self.feed.header.incrementality = pb.FeedHeader.DIFFERENTIAL
        self.assertEqual(self.snapshot().status, "unavailable")
        for failure in (URLError("service unavailable"), None):
            with patch("realtime.urlopen", return_value=io.BytesIO(b"invalid"), side_effect=failure):
                self.assertEqual(self.check(fetch_feed("1")).status, "unavailable")
