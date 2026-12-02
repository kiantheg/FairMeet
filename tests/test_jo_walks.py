import subprocess
import sys
import unittest
from pathlib import Path

from midtown_walks import CLOCK, JO_START, LEX_DOWNTOWN, LEX_ELEVATOR, midtown_streets


DEMO = Path(__file__).resolve().parents[1] / "mta_group_demo.py"


def run_demo(*options):
    command = [sys.executable, str(DEMO), "--meet-by", "18:31", *options]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


class JoWalkingDemoTest(unittest.TestCase):
    def test_detour_adds_two_minutes_only_to_the_walk_to_the_clock(self):
        open_paths = midtown_streets(crossing_closed=False).walks_from(JO_START)
        closed_paths = midtown_streets(crossing_closed=True).walks_from(JO_START)
        self.assertEqual((open_paths[CLOCK].minutes, closed_paths[CLOCK].minutes), (14, 16))
        self.assertNotEqual(open_paths[CLOCK].nodes, closed_paths[CLOCK].nodes)
        for entrance, minutes in ((LEX_DOWNTOWN, 3), (LEX_ELEVATOR, 5)):
            self.assertEqual(open_paths[entrance].minutes, minutes)
            self.assertEqual(closed_paths[entrance], open_paths[entrance])

    def test_direct_walk_shows_the_crossing_used_to_reach_the_clock(self):
        output = run_demo("--rider", "Jo")
        terminal = output.split("| Grand Central |")[1]
        self.assertRegex(terminal, r"Jo\s+6:17 PM\s+6:31 PM\s+14m\s+0m\s+14m\s+Walk")
        self.assertIn("E 48th", terminal)

    def test_closing_the_crossing_selects_the_downtown_platform(self):
        output = run_demo("--rider", "Jo", "--close-crossing")
        terminal = output.split("| Grand Central |")[1]
        self.assertRegex(terminal, r"Jo\s+6:16 PM\s+6:29 PM\s+13m\s+2m\s+15m\s+Downtown 6")
        self.assertIn("E 51st St and Lexington Ave", terminal)
        self.assertIn("630S", terminal)

    def test_group_view_keeps_jo_origin_out_of_the_shared_result(self):
        output = run_demo("--close-crossing")
        self.assertIn("| Grand Central |", output)
        self.assertNotRegex(output, r"(?i)st\.?\s+bart")
