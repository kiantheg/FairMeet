import unittest
from types import SimpleNamespace

from mta_landmarks import DOOR_LINKS, TERMINAL
from routing import Connection, Timetable

from citywide_meetup import plan_station_meetup


class CitywideMeetupTest(unittest.TestCase):
    def setUp(self):
        self.network = SimpleNamespace(
            platforms={"outer": ("origin",), "junction": ("B",), "terminal": ("631N",), "island": ("I",)},
            timetable=Timetable([
                Connection("feeder", "origin", "A", 360, 366),
                Connection("local", "B", "631N", 369, 384),
            ], door_links=DOOR_LINKS, platform_transfers={("A", "B"): 3}),
        )
        self.network.station_walks = lambda station: dict.fromkeys(self.network.platforms[station], 0)

    def test_two_trains_one_train_and_a_walk_to_the_same_clock(self):
        result, = plan_station_meetup(self.network, ["outer", "junction", "terminal"], 390)
        self.assertEqual(result.area, TERMINAL)
        self.assertEqual([t.name for t in result.trips], ["Friend 1", "Friend 2", "Friend 3"])
        self.assertEqual([t.commitment_minutes for t in result.trips], [30, 21, 6])
        self.assertEqual([t.journey.arrive_at for t in result.trips], [390] * 3)
        self.assertEqual([leg.trip_id for leg in result.trips[0].journey.legs], ["feeder", "local"])
        self.assertFalse(result.trips[2].journey.legs)

    def test_an_unconnected_station_rules_out_the_meetup(self):
        self.assertEqual(plan_station_meetup(self.network, ["outer", "junction", "island"], 390), [])

    def test_require_three_service_day_station_ids(self):
        for ids in (["outer"], ["outer", "junction", "invalid"]):
            with self.subTest(ids=ids), self.assertRaises(ValueError):
                plan_station_meetup(self.network, ids, 390)
