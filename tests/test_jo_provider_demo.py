import io
import socket
import sys
import unittest
from contextlib import redirect_stdout
from unittest.mock import patch

from midtown_walks import JO_START, LEX_DOWNTOWN, LEX_ELEVATOR
from mta_group_demo import main


def replay(*options):
    argv = ["mta_group_demo.py", "--valhalla", "--meet-by", "18:31", *options]
    output = io.StringIO()
    with patch.object(sys, "argv", argv), redirect_stdout(output):
        with patch.object(socket, "socket", side_effect=AssertionError("Offline replay opened a socket")):
            main()
    return output.getvalue()


class JoProviderDemoTest(unittest.TestCase):
    def test_saved_routes_explain_which_trip_lets_jo_leave_later(self):
        result = replay("--rider", "Jo").split("| Grand Central |", 1)[1]
        self.assertRegex(result, r"Jo\s+6:17:24 PM\s+6:29 PM\s+11m 36s\s+2m\s+13m 36s\s+Downtown 6")
        self.assertIn(f"{LEX_DOWNTOWN} | 1m 36s on foot", result)
        self.assertIn(f"{LEX_ELEVATOR} | 3m 10s on foot", result)
        self.assertIn("11m 53s to the E 42nd St entrance + 2m inside to the clock. "
                      "Leave 6:17:07 PM, arrive 6:31 PM.", result)
        self.assertIn(f"Enter at the {LEX_DOWNTOWN}. Leave 6:17:24 PM, arrive 6:29 PM.", result)

    def test_shared_comparison_omits_jo_start_and_personal_directions(self):
        result = replay()
        self.assertIn("| Grand Central |", result)
        self.assertIn("© OpenStreetMap contributors", result)
        self.assertNotIn(JO_START, result)
        self.assertNotIn(LEX_DOWNTOWN, result)
        self.assertNotIn(LEX_ELEVATOR, result)
