import io
import socket
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

import typed_meetup
from gtfs import CORRIDOR_SAMPLE
from mta_group_demo import main
from mta_landmarks import (
    CLOCK, JO_START, LUIS_START, MAYA_START, PARK, PASSAGE_MINUTES, SAMPLE_DATE, STAIRS_33_UPTOWN,
    TERMINAL, TERMINAL_ENTRANCE, load_group_timetable,
)
from planner import plan_meetup
from street_walking import StreetWalk
from valhalla_walks import load_group_walks


class TypedMeetupTest(unittest.TestCase):
    deadline = 18 * 60 + 30
    starting_texts = ("425 Lafayette Street", "The Morgan Library", "St. Bart's")
    alternate = "Madison Square Park north entrance"

    @classmethod
    def setUpClass(cls):
        cls.timetable = load_group_timetable(CORRIDOR_SAMPLE, SAMPLE_DATE)
        cls.paths = load_group_walks()

    def setUp(self):
        # Simulate only the remote services. The station paths, train selection and
        # group rankings all run through the application's normal implementation.
        points = ((40.72908, -73.99195), (40.74933, -73.98170),
                  (40.75750, -73.97348), (40.74310, -73.98695))
        self.places = dict(zip((*self.starting_texts, self.alternate), points))
        walks = {points[0]: self.paths[MAYA_START], points[1]: self.paths[LUIS_START],
                 points[2]: self.paths[JO_START]}
        # Hypothetical pedestrian responses for the acceptance test.
        walks[points[3]] = {
            destination: StreetWalk(minutes, (self.alternate, destination))
            for destination, minutes in ((STAIRS_33_UPTOWN, 9), (PARK.meeting_point, 3),
                                         (TERMINAL_ENTRANCE, 25 - PASSAGE_MINUTES), (CLOCK, 25))
        }
        offline = patch.object(socket, "socket", side_effect=AssertionError("Offline test opened a socket"))
        offline.start()
        self.addCleanup(offline.stop)
        walking = patch.object(typed_meetup, "build_origin_walks", side_effect=walks.__getitem__)
        self.walking = walking.start()
        self.addCleanup(walking.stop)
        lookup = patch.object(typed_meetup, "resolve_origin", side_effect=self.places.__getitem__)
        self.lookup = lookup.start()
        self.addCleanup(lookup.stop)

    def plan(self, origins):
        riders, areas, _ = typed_meetup.group_from_origins(origins)
        return plan_meetup(self.timetable, riders, areas, meet_by=self.deadline)

    def test_replacing_only_the_second_origin_changes_the_trip_and_ranked_result(self):
        old_park, old_terminal = self.plan(self.starting_texts)
        self.assertEqual((old_park.area.name, old_terminal.area.name), (PARK.name, TERMINAL.name))
        self.assertFalse(old_terminal.trips[1].journey.legs)

        new_terminal, new_park = self.plan((self.starting_texts[0], self.alternate, self.starting_texts[2]))
        self.assertEqual((new_terminal.area.name, new_park.area.name), (TERMINAL.name, PARK.name))
        journey = new_terminal.trips[1].journey
        self.assertEqual((journey.entrance.door, journey.legs[0].from_stop), (STAIRS_33_UPTOWN, "632N"))
        self.assertEqual((journey.leave_at, journey.arrive_at), (18 * 60 + 9, 18 * 60 + 28))
        self.assertEqual(new_park.trips[1].commitment_minutes, 3)
        for i in (0, 2):
            self.assertEqual(new_terminal.trips[i], old_terminal.trips[i])
            self.assertEqual(new_park.trips[i], old_park.trips[i])

    def test_shared_cli_output_includes_meeting_points_without_origins(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["mta_group_demo.py", "--origins"]), \
                patch("builtins.input", side_effect=(*self.starting_texts, "18:30")), \
                redirect_stdout(output), redirect_stderr(output):
            main()
        for label in ("Friend 1", "Friend 2", "Friend 3"):
            self.assertIn(label, output.getvalue())
        for area in (PARK, TERMINAL):
            self.assertIn(area.meeting_point, output.getvalue())
        for query in self.starting_texts:
            self.assertNotIn(query, output.getvalue())
            for coord in self.places[query]:
                self.assertNotIn(str(coord), output.getvalue())

    def test_all_three_nonempty_inputs_are_required_before_lookup(self):
        for origins in (self.starting_texts[:2], (*self.starting_texts, self.alternate),
                        (*self.starting_texts[:2], "   ")):
            with self.subTest(origins=origins), self.assertRaises(ValueError):
                self.plan(origins)
        self.lookup.assert_not_called()

    def test_friends_can_share_an_origin_and_a_new_request_repeats_the_lookup(self):
        origins = (self.starting_texts[0],) * 3
        first = self.plan(origins)
        self.assertEqual(len(first[0].trips), 3)
        self.assertEqual((self.lookup.call_count, self.walking.call_count), (1, 1))
        self.plan(origins)
        self.assertEqual((self.lookup.call_count, self.walking.call_count), (2, 2))

    def test_prompted_bad_time_fails_before_sending_the_group_for_lookup(self):
        output = io.StringIO()
        with patch.object(sys, "argv", ["mta_group_demo.py", "--origins"]), \
                patch("builtins.input", side_effect=(*self.starting_texts, "25:80")), \
                redirect_stdout(output), redirect_stderr(output), self.assertRaises(SystemExit) as error:
            main()
        self.assertNotEqual(error.exception.code, 0)
        self.lookup.assert_not_called()
        for query in self.starting_texts:
            self.assertNotIn(query, output.getvalue())

    def test_geocoding_failure_keeps_typed_text_private(self):
        self.lookup.side_effect = [self.places[self.starting_texts[0]], ValueError("Could not find a matching place.")]
        output = io.StringIO()
        with patch.object(sys, "argv", ["mta_group_demo.py", "--origins", "--meet-by", "18:30"]), \
                patch("builtins.input", side_effect=self.starting_texts), \
                redirect_stdout(output), redirect_stderr(output), self.assertRaises(SystemExit) as error:
            main()
        self.assertNotEqual(error.exception.code, 0)
        self.assertIn("Friend 2: Could not find a matching place.", output.getvalue())
        self.walking.assert_not_called()
        for query in self.starting_texts:
            self.assertNotIn(query, output.getvalue())
