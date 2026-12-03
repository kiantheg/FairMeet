import unittest
from contextlib import contextmanager
from dataclasses import replace
from datetime import datetime, time
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from citywide_transit import load_subway_network
from gtfs import CORRIDOR_SAMPLE
from mta_landmarks import SAMPLE_DATE, mapped_group
from realtime import LiveUpdates, Snapshot, StopChange, TripChange
from valhalla_walks import load_group_walks

try:
    from streamlit.testing.v1 import AppTest
except ImportError:
    AppTest = None


CHECKED_AT = datetime(2026, 12, 3, 18, tzinfo=ZoneInfo("America/New_York"))


@contextmanager
def city_screen(network):
    # Freeze only the app's clock. The test runner and widget system keep their own timeouts.
    class Clock(datetime):
        @classmethod
        def now(cls, tz):
            return CHECKED_AT.astimezone(tz)

    with patch("app.datetime", Clock), patch("app.SUBWAY_FEED", CORRIDOR_SAMPLE), \
            patch("app.city_schedule", return_value=network), patch("realtime.time", return_value=CHECKED_AT.timestamp()):
        yield AppTest.from_string("from app import main\nmain()").run()


def submit_live(app):
    app.time_input[0].set_value(time(18, 30))
    next(box for box in app.checkbox if "predictions" in box.label).check()
    app.button[0].click().run()


def l_arrival(minute):
    change = TripChange(stops={"JN": StopChange(arrival=18 * 60 + minute)})
    return LiveUpdates({"inbound": change}, {"L": Snapshot("fresh", int(CHECKED_AT.timestamp()))})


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
        network = load_subway_network(CORRIDOR_SAMPLE, SAMPLE_DATE)
        with city_screen(network) as app, patch("realtime.fetch_feed", return_value=Snapshot("unavailable")) as fetch:
            app.radio[0].set_value("Station trip").run()
            app.selectbox[0].select("632")
            app.selectbox[1].select("631")
            submit_live(app)
        self.assertFalse(app.exception)
        self.assertEqual(app.subheader.values, ["Scheduled itinerary"])
        text = " ".join(app.markdown.values + app.caption.values)
        self.assertIn("Grand Central", text)
        self.assertIn("unavailable", text)
        self.assertIn("Using scheduled times", text)
        fetch.assert_called_once()

    def test_delayed_transfer_reroutes_the_trip_and_changes_the_shared_first_pick(self):
        from tests.test_live_meetup import replay_network

        with city_screen(replay_network()) as app, patch("app.collect_updates", return_value=l_arrival(21)) as fetch:
            app.radio[0].set_value("Station trip").run()
            app.selectbox[0].select("A")
            app.selectbox[1].select("631")
            submit_live(app)
            self.assertFalse(app.exception)
            station = " ".join(app.markdown.values)
            self.assertIn("L → 5", station)
            self.assertIn("after the 5 leaves", station)
            self.assertIn("6:28 PM", station)
            self.assertEqual(app.subheader.values, ["Updated itinerary"])

            app.radio[0].set_value("Citywide meetup").run()
            for field, station in zip(app.selectbox, ("A", "B", "C")):
                field.select(station)
            submit_live(app)
            self.assertFalse(app.exception)
            self.assertEqual(fetch.call_count, 2)  # One common update batch per submitted form.
            self.assertEqual(app.subheader.values, ["Madison Square Park", "Grand Central"])
            self.assertIn("scheduled first pick was **Grand Central**", " ".join(app.markdown.values))
            self.assertEqual(list(app.dataframe[1].value["Commitment vs. schedule"]), ["+6m", "0m", "0m"])
            self.assertFalse(app.selectbox)
            self.assertFalse(app.expander)
            self.assertNotIn("transfer reaches the platform", " ".join(app.markdown.values))

    def test_matching_prediction_can_confirm_the_scheduled_arrival(self):
        from tests.test_live_meetup import replay_network

        with city_screen(replay_network()) as app, patch("app.collect_updates", return_value=l_arrival(19)):
            app.radio[0].set_value("Station trip").run()
            app.selectbox[0].select("A")
            app.selectbox[1].select("631")
            submit_live(app)
        self.assertFalse(app.exception)
        self.assertIn("6:19 PM EST · MTA prediction", " ".join(app.markdown.values))
        self.assertEqual(app.subheader.values, ["Scheduled itinerary"])
