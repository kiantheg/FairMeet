import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from citywide_transit import load_subway_network
from station_access import DoorLink


def to_park(network, deadline):
    return network.timetable.arrive_by(meet_by=deadline, access_walks={"AN": 0}, exit_walks={"BN": 0, "BS": 0})


class CitywideTransitTest(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / "subway.zip"

    def feed(self, transfers, *, unserved=()):
        stations = {"A": "Home", "J": "Junction", "K": "Market", "B": "Park"}
        stations.update((code, code) for code in unserved)
        rows = []
        for code, name in stations.items():
            rows.append(f"{code},{name},1,")
            rows.extend(f"{code}{d},{name},0,{code}" for d in "NS")
        tables = {
            "calendar_dates.txt": "service_id,date,exception_type\nid,20261203,1",
            "stops.txt": "stop_id,stop_name,location_type,parent_station\n" + "\n".join(rows),
            "routes.txt": "route_id,route_short_name,route_type,route_color\nA,A,1,0039A6\nM,M,1,invalid\nM1,M1,3,ABCDEF",
            "trips.txt": ("route_id,service_id,trip_id,trip_headsign\n"
                          "A,id,in,Junction\nM,id,early,Market\nM,id,right,Market\n"
                          "M1,id,bus,Market\nM,id,same,Market\nM,id,back,Market"),
            "stop_times.txt": (
                "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n"
                "in,AN,1,18:00:00,18:00:00\nin,JN,2,18:08:00,18:08:00\n"
                "early,KN,1,18:10:00,18:10:00\nearly,BN,2,18:18:00,18:18:00\n"
                "right,KN,1,18:11:00,18:11:00\nright,BN,2,18:19:00,18:19:00\n"
                "same,JN,1,18:09:00,18:09:00\nsame,BN,2,18:14:00,18:14:00\n"
                "back,JS,1,18:08:00,18:08:00\nback,BS,2,18:12:00,18:12:00\n"
                "bus,AN,1,18:10:00,18:10:00\nbus,BN,2,18:16:00,18:16:00\n"),
            "transfers.txt": "from_stop_id,to_stop_id,transfer_type,min_transfer_time\n" + transfers,
        }
        with ZipFile(self.path, "w") as archive:
            for name, contents in tables.items():
                archive.writestr(name, contents)
        return load_subway_network(self.path, date(2026, 12, 3), door_links=())

    def test_two_lines_require_the_published_directed_three_minute_walk(self):
        network = self.feed("J,K,2,180\nJ,J,2,180")
        journey = to_park(network, 18 * 60 + 20)
        self.assertEqual([c.trip_id for c in journey.legs], ["in", "right"])
        self.assertEqual(network.route_names[network.trip_routes["right"]], "M")
        self.assertEqual(network.route_colors, {"A": "0039A6"})
        self.assertEqual((journey.leave_at, journey.arrive_at), (1080, 1099))
        self.assertNotIn("bus", network.trip_routes)
        self.assertEqual(network.stop_names["K"], "Market")
        self.assertIsNone(to_park(self.feed("K,J,2,180\nJ,J,2,180"), 1100))

    def test_zero_station_minimum_does_not_allow_an_instant_direction_change(self):
        network = self.feed("J,J,2,0")
        self.assertIsNone(to_park(network, 18 * 60 + 12))
        self.assertEqual(to_park(network, 18 * 60 + 14).legs[-1].trip_id, "same")

    def test_more_specific_forbidden_platform_transfer_overrides_station_pair(self):
        network = self.feed("J,K,2,180\nJN,KN,3,\nJ,J,3,")
        self.assertIsNone(to_park(network, 1100))

    def test_arriving_train_can_walk_to_another_station_group_and_its_public_exit(self):
        self.feed("J,K,2,180")
        network = load_subway_network(self.path, date(2026, 12, 3),
                                      door_links=[DoorLink("Market door", "KN", exit_minutes=1),
                                                  DoorLink("Junction entrance", "JS", entry_minutes=2)])
        public = network.timetable.arrive_by(meet_by=1100, access_walks={"AN": 0},
                                             exit_walks={"Market door": 2})
        self.assertEqual((public.exit.platform, public.exit.station_minutes, public.arrive_at), ("JN", 4, 1094))

        rail = network.timetable.arrive_by(meet_by=1100, access_walks={"Junction entrance": 1},
                                           exit_walks={"BN": 0})
        self.assertEqual((rail.entrance.platform, rail.entrance.station_minutes, rail.leave_at), ("KN", 5, 1085))

    def test_ferry_walkups_still_work_when_connecting_subway_stations_are_unserved(self):
        self.feed("", unserved=("S31", "142"))
        network = load_subway_network(self.path, date(2026, 12, 3))
        self.assertNotIn("S31", network.platforms)
        self.assertNotIn("142", network.platforms)
        trip = network.timetable.arrive_by(
            meet_by=18 * 60 + 33, access_walks={"St. George Ferry Terminal": 2},
            exit_walks={"Whitehall Ferry Terminal": 3},
        )
        self.assertEqual([network.trip_routes[leg.trip_id] for leg in trip.legs], ["SIF"])
        self.assertEqual((trip.leave_at, trip.arrive_at), (18 * 60 - 7, 18 * 60 + 33))

    def test_earlier_service_is_available_outside_the_quick_search_window(self):
        network = self.feed("J,K,2,180\nJ,J,2,180")
        self.assertEqual(to_park(network, 23 * 60).leave_at, 1080)

    def test_date_without_service_is_identified(self):
        self.feed("")
        for previous_evening in (False, True):
            with self.subTest(previous_evening=previous_evening), self.assertRaisesRegex(ValueError, "service"):
                load_subway_network(self.path, date(2026, 12, 4), include_previous_evening=previous_evening)
