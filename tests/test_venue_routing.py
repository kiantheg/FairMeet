import unittest
from types import SimpleNamespace

from citywide_meetup import ROUTE_LIMIT, _candidates
from routing import Connection, Timetable
from venues import Venue


class VenueRoutingTest(unittest.TestCase):
    def test_fast_train_puts_distant_venue_ahead_of_a_dense_cluster(self):
        start, end = (40.72, -74.0), (40.81, -73.95)
        network = SimpleNamespace(platforms={"A": ("AN",), "B": ("BN",)},
                                  stop_points={"A": start, "B": end},
                                  timetable=Timetable([Connection("express", "AN", "BN", 95, 98)]))
        food_hall = [Venue(str(i), "Food hall stall", (40.75, -74.02), "Food", "1 Broadway", "Manhattan")
                     for i in range(ROUTE_LIMIT + 5)]
        cafe = Venue("cafe", "Cafe at the express stop", end, "Coffee", "2 Broadway", "Manhattan")
        picks = _candidates([*food_hall, cafe], [start, start], network, 0, 100)
        self.assertEqual(len(picks), ROUTE_LIMIT)
        self.assertEqual(picks[0], cafe)
        self.assertEqual(len({p.id for p in picks}), len(picks))
