import unittest
from types import SimpleNamespace

from citywide_meetup import ROUTE_LIMIT, _candidates
from routing import Connection, Timetable
from area_catalog import Area


class AreaRoutingTest(unittest.TestCase):
    def test_fast_train_makes_a_more_distant_area_worth_routing(self):
        start, end = (40.72, -74.0), (40.81, -73.95)
        network = SimpleNamespace(platforms={"A": ("AN",), "B": ("BN",)},
                                  stop_points={"A": start, "B": end},
                                  timetable=Timetable([Connection("express", "AN", "BN", 95, 98)]))
        other_areas = [Area(str(i), f"Area {i}", (40.75, -74.02 - i * .0001), "Public plaza", "Manhattan")
                       for i in range(ROUTE_LIMIT + 5)]
        express_stop = Area("express", "Uptown", end, "Station entrance on Broadway", "Manhattan")
        picks = _candidates([*other_areas, express_stop], [start, start], network, 0, 100)
        self.assertEqual(len(picks), ROUTE_LIMIT)
        self.assertEqual(picks[0], express_stop)
        self.assertEqual(len({p.id for p in picks}), len(picks))
