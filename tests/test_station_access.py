import unittest

from station_access import DoorLink, DoorWalk, StationAccess


class StationAccessTest(unittest.TestCase):
    def test_entrance_and_exit_need_a_link_to_the_correct_platform(self):
        station = StationAccess([
            DoorLink("West stairs", "Uptown", entry_minutes=1, exit_minutes=2),
            DoorLink("East stairs", "Downtown", entry_minutes=3),
            DoorLink("Turnstile", "Downtown", exit_minutes=1),
        ], {"Uptown", "Downtown"})
        streets = {"West stairs": 1, "East stairs": 4, "Turnstile": 0}
        entry_times, entrances = station.entrances(streets)
        exit_times, exits = station.exits(streets)
        self.assertEqual(entry_times, {"Uptown": 2, "Downtown": 7})
        self.assertEqual(entrances["Downtown"], DoorWalk("East stairs", "Downtown", 4, 3))
        self.assertEqual(exit_times, {"Uptown": 3, "Downtown": 1})
        self.assertEqual(exits["Downtown"], DoorWalk("Turnstile", "Downtown", 0, 1))
        self.assertEqual(station.entrances({"Turnstile": 0}), ({}, {}))

    def test_farther_door_has_shorter_combined_walk(self):
        station = StationAccess([
            DoorLink("Across street", "P", entry_minutes=1, exit_minutes=6),
            DoorLink("Nearest", "P", entry_minutes=5, exit_minutes=1),
        ], {"P"})
        streets = {"Nearest": 1, "Across street": 3}
        self.assertEqual(station.entrances(streets),
                         ({"P": 4}, {"P": DoorWalk("Across street", "P", 3, 1)}))
        self.assertEqual(station.exits(streets),
                         ({"P": 2}, {"P": DoorWalk("Nearest", "P", 1, 1)}))

    def test_known_platform_estimates_compete_with_door_walks(self):
        station = StationAccess([
            DoorLink("B door", "P", entry_minutes=2),
            DoorLink("A door", "P", entry_minutes=2),
        ], {"P"})
        streets = {"B door": 1, "A door": 1, "P": 3, "unknown": 0}
        self.assertEqual(station.entrances(streets),
                         ({"P": 3}, {"P": DoorWalk("A door", "P", 1, 2)}))
        streets["P"] = 1
        self.assertEqual(station.entrances(streets), ({"P": 1}, {}))

    def test_invalid_durations_and_ambiguous_stop_names(self):
        with self.assertRaises(ValueError):
            DoorLink("Door", "P", exit_minutes=-1)
        with self.assertRaises(ValueError):
            StationAccess([DoorLink("P", "Other", entry_minutes=2)], {"P", "Other"})
        with self.assertRaises(ValueError):
            StationAccess([], {"P"}).entrances({"unknown": -1})
