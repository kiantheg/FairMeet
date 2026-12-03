import unittest
from dataclasses import replace
from datetime import time
from pathlib import Path
from unittest.mock import patch

from citywide_transit import load_subway_network
from mta_group_demo import SAMPLE_DATE, SAMPLE_FEED
from mta_landmarks import mapped_group
from realtime import Snapshot
from valhalla_walks import load_group_walks

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None


@unittest.skipUnless(AppTest, "Install the optional web requirements to exercise Streamlit.")
class WebFormTest(unittest.TestCase):
    app_path = Path(__file__).resolve().parents[1] / "app.py"

    def test_shared_corridor_result_removes_the_input_form_and_personal_paths(self):
        paths = load_group_walks()
        riders, areas = mapped_group(paths)
        riders = [replace(rider, name=f"Friend {i}") for i, rider in enumerate(riders, 1)]
        with patch("subway_feed.SUBWAY_FEED", Path("missing-subway-fixture.zip")), \
                patch("typed_meetup.group_from_origins", return_value=(riders, areas, paths)) as lookup:
            app = AppTest.from_file(str(self.app_path)).run()
            app.radio[0].set_value("Door-to-door meetup").run()
            app.text_input[0].set_value("Private test location")
            app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(lookup.call_args.args[0][0], "Private test location")
        self.assertEqual(app.subheader.values, ["Madison Square Park", "Grand Central"])
        self.assertFalse(app.text_input)
        self.assertFalse(app.expander)
        self.assertNotIn("Private test location", " ".join(app.markdown.values))

    def test_station_form_keeps_schedule_when_the_live_feed_is_unavailable(self):
        network = load_subway_network(SAMPLE_FEED, SAMPLE_DATE)
        with patch("subway_feed.SUBWAY_FEED", SAMPLE_FEED), \
                patch("citywide_transit.load_subway_network", return_value=network), \
                patch("realtime.fetch_feed", return_value=Snapshot("unavailable")) as fetch:
            app = AppTest.from_file(str(self.app_path)).run()
            app.radio[0].set_value("Station trip").run()
            app.selectbox[0].select("632")
            app.selectbox[1].select("631")
            app.time_input[0].set_value(time(18, 30))
            next(box for box in app.checkbox if "predictions" in box.label).check()
            app.button[0].click().run()
        self.assertFalse(app.exception)
        self.assertEqual(app.subheader.values, ["Scheduled itinerary"])
        text = " ".join(app.markdown.values)
        self.assertIn("Grand Central", text)
        self.assertIn("MTA arrival · feed unavailable", text)
        fetch.assert_called_once()
