"""A timestamped MTA update changes which area the full group can reach."""

import io
import unittest
from datetime import date, datetime
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile
from zoneinfo import ZoneInfo

from planner import MeetingArea, Rider, plan_meetup
from citywide_transit import load_subway_network
from live_planning import apply_updates
from realtime import collect_updates

try:
    from google.transit import gtfs_realtime_pb2 as pb
except ImportError:
    pb = None


def replay_network():
    # One group starts at A, B and C. Only A's L train changes in the replay.
    # Each record is (line, train, boarding station/time, alighting station/time).
    trips = [
        ("L", "inbound", "A", "18:13:00", "J", "18:19:00"),
        ("5", "fast", "K", "18:22:30", "631", "18:24:00"),
        ("4", "following", "K", "18:24:00", "631", "18:28:00"),
        ("7", "earlier", "A", "18:07:00", "631", "18:23:00"),
        ("6", "b-to-clock", "B", "18:12:00", "631", "18:22:00"),
        ("6", "c-to-clock", "C", "18:11:00", "631", "18:23:00"),
        ("6", "a-to-park", "A", "18:11:00", "634", "18:21:00"),
        ("6", "b-to-park", "B", "18:09:00", "634", "18:21:00"),
        ("6", "c-to-park", "C", "18:08:00", "634", "18:21:00"),
    ]
    with TemporaryDirectory() as directory:
        path = Path(directory) / "network.zip"
        with ZipFile(path, "w") as feed:
            feed.writestr("calendar_dates.txt", "service_id,date,exception_type\ns,20261203,1")
            feed.writestr("routes.txt", "route_id,route_short_name,route_type\n" +
                          "\n".join(f"{r},{r},1" for r in ("L", "4", "5", "6", "7")))
            feed.writestr("trips.txt", "route_id,service_id,trip_id\n" +
                          "\n".join(f"{r},s,{trip}" for r, trip, *_ in trips))
            feed.writestr("stops.txt", "stop_id,stop_name,location_type,parent_station\n" +
                          "\n".join(f"{s},{s},1,\n{s}N,{s},0,{s}" for s in ("A", "B", "C", "J", "K", "631", "634")))
            feed.writestr("stop_times.txt", "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n" +
                          "\n".join(f"{trip},{start}N,1,{dep},{dep}\n{trip},{end}N,2,{arr},{arr}"
                                    for _, trip, start, dep, end, arr in trips))
            feed.writestr("transfers.txt", "from_stop_id,to_stop_id,transfer_type,min_transfer_time\nJ,K,2,180")
        return load_subway_network(path, date(2026, 12, 3), door_links=())


@unittest.skipUnless(pb, "Install gtfs-realtime-bindings to replay the MTA update.")
class LiveMeetupTest(unittest.TestCase):
    hour = 18 * 60
    deadline = hour + 30
    now = datetime(2026, 12, 3, 18, tzinfo=ZoneInfo("America/New_York"))

    @classmethod
    def setUpClass(cls):
        cls.scheduled = replay_network()

    def replay(self, arrival_minute, seconds=0, *, not_before=hour):
        def feed_for(url, **kwargs):
            feed = pb.FeedMessage()
            feed.header.gtfs_realtime_version = "2.0"
            feed.header.timestamp = int(self.now.timestamp())
            if url.endswith("-l"):
                update = feed.entity.add(id="l-feed").trip_update
                update.trip.trip_id = "inbound"
                update.trip.route_id = "L"
                update.trip.start_date = "20261203"
                update.stop_time_update.add(stop_id="JN").arrival.time = (
                    int(self.now.timestamp()) + arrival_minute * 60 + seconds
                )
            return io.BytesIO(feed.SerializeToString())

        with patch("realtime.time", return_value=self.now.timestamp()), patch("realtime.urlopen", side_effect=feed_for):
            batch = collect_updates(self.scheduled.trip_routes, self.now.date())
            return apply_updates(self.scheduled, batch.changes, not_before=not_before).network

    def test_exactly_three_minutes_catches_the_five_but_ninety_seconds_does_not(self):
        for minute, second, train in ((19, 30, "fast"), (21, 0, "following")):
            with self.subTest(minute=minute, second=second):
                live = self.replay(minute, second)
                ride = live.timetable.arrive_by(meet_by=self.deadline, access_walks={"AN": 0}, exit_walks={"631N": 0})
                self.assertEqual([leg.trip_id for leg in ride.legs], ["inbound", train])
                self.assertEqual(ride.legs[0].arrives, self.hour + minute + Fraction(second, 60))
                self.assertLessEqual(ride.arrive_at, self.deadline)

    def test_missed_transfer_with_no_remaining_on_time_departure(self):
        trip = dict(meet_by=self.hour + 27, access_walks={"AN": 0}, exit_walks={"631N": 0})
        self.assertIsNotNone(self.scheduled.timetable.arrive_by(**trip))
        live = self.replay(21, not_before=self.hour + 11)
        # The 7 left at 6:07, and the next connection reaches the platform at 6:28.
        self.assertIsNone(live.timetable.arrive_by(**trip))

    def test_missed_transfer_changes_group_winner_after_the_exit_walk(self):
        riders = [Rider(s, {s + "N": 0}) for s in ("A", "B", "C")]
        areas = [MeetingArea("Grand Central", "Clock", {"631N": 6}),
                 MeetingArea("Madison Square Park", "Park entrance", {"634N": 5})]
        scheduled = plan_meetup(self.scheduled.timetable, riders, areas, meet_by=self.deadline)
        live = plan_meetup(self.replay(21).timetable, riders, areas, meet_by=self.deadline)
        self.assertEqual([r.area.name for r in scheduled], ["Grand Central", "Madison Square Park"])
        self.assertEqual([r.area.name for r in live], ["Madison Square Park", "Grand Central"])
        self.assertEqual(scheduled[0].commitments, (17, 18, 19))
        self.assertEqual(live[1].commitments, (23, 18, 19))
        self.assertEqual(live[0].commitments, (19, 21, 22))
        self.assertEqual([leg.trip_id for leg in live[1].trips[0].journey.legs], ["earlier"])
        self.assertEqual(live[1].trips[0].journey.arrive_at, self.hour + 29)
        self.assertEqual(plan_meetup(self.scheduled.timetable, riders, areas, meet_by=self.deadline), scheduled)
