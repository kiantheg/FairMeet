import unittest

from street_walking import StreetMap, StreetWalk


class StreetMapTest(unittest.TestCase):
    def test_walks_take_the_fastest_connected_path_in_either_direction(self):
        streets = StreetMap([
            ("Steps", "Stairs", 6),
            ("Steps", "Crossing", 2),
            ("Stairs", "Crossing", 1),
            ("Stairs", "Lobby", 0),
            ("Other corner", "Other stop", 1),
        ])
        walks = streets.walks_from("Steps")
        self.assertEqual(walks["Steps"], StreetWalk(0, ("Steps",)))
        self.assertEqual(walks["Stairs"], StreetWalk(3, ("Steps", "Crossing", "Stairs")))
        self.assertEqual(walks["Lobby"], StreetWalk(3, ("Steps", "Crossing", "Stairs", "Lobby")))
        self.assertEqual(streets.walks_from("Stairs")["Steps"].nodes,
                         ("Stairs", "Crossing", "Steps"))
        self.assertNotIn("Other stop", walks)
        self.assertEqual(streets.walks_from("Missing"), {})

    def test_equal_cost_alternatives_are_stable_when_segments_are_reordered(self):
        edges = [("Start", "East", 2), ("East", "End", 2),
                 ("Start", "West", 2), ("West", "End", 2)]
        self.assertEqual(StreetMap(edges).walks_from("Start"),
                         StreetMap(reversed(edges)).walks_from("Start"))

    def test_each_segment_requires_nonnegative_whole_minutes(self):
        for invalid in (-1, 0.5, True):
            with self.subTest(minutes=invalid), self.assertRaises(ValueError):
                StreetMap([("Left", "Right", invalid)])
