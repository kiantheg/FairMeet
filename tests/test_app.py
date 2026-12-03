import unittest
from contextlib import ExitStack
from datetime import datetime, time
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from streamlit.testing.v1 import AppTest

from citywide_transit import SubwayNetwork
from venues import Venue, VenueSearch
from planner import MeetingArea, Rider
from realtime import LiveUpdates, Snapshot, TripChange
from routing import Connection, Timetable


NOW = datetime(2026, 12, 3, 17, tzinfo=ZoneInfo("America/New_York"))


class Clock(datetime):
    @classmethod
    def now(cls, tz):
        return NOW.astimezone(tz)


class MeetupFormTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        places = (
            Venue(id="cafe:1", name="Market Café", point=(40.71, -73.99), kind="Coffee",
                  address="12 Market St", borough="Manhattan", rating=4.5, review_count=72,
                  source="Yelp", url="https://www.yelp.com/biz/market", open_at_meetup=True,
                  foursquare_rating=8.7, foursquare_count=93, foursquare_url="https://foursquare.com/v/market"),
            Venue(id="food:2", name="Park Kitchen", point=(40.73, -73.995), kind="Food",
                  address="90 Park St", borough="Manhattan", rating=None, review_count=None,
                  source="NYC Health", url="https://data.cityofnewyork.us/resource/43nn-pn8j.json", open_at_meetup=None),
        )
        self.places = places
        train = Connection("train", "start", "exit", 18 * 60 + 20, 18 * 60 + 24)
        network = SubwayNetwork(platforms={}, stop_names={"start": "Origin station", "exit": "Market station"},
                                route_names={"R": "R"}, trip_routes={"train": "R"},
                                trip_headsigns={}, trip_dates={"train": NOW.date()}, timetable=Timetable([train]))

        def walks(network, points, catalog):
            self.assertEqual({p.id for p in catalog}, {p.id for p in places})
            areas = [MeetingArea(p.id, p.name, {"exit": 1} if p == places[0] else {}) for p in places]
            riders = [Rider(f"Friend {i}", {"start": 2}, {places[1].id: 14}) for i in range(1, len(points) + 1)]
            return riders, areas

        stack.enter_context(patch("app.datetime", Clock))
        stack.enter_context(patch("citywide_meetup.datetime", Clock))
        stack.enter_context(patch("app.SUBWAY_FEED", Path(__file__)))
        stack.enter_context(patch("app.ensure_schedule", return_value=True))
        stack.enter_context(patch("app.city_schedule", return_value=network))
        self.locate = stack.enter_context(patch("citywide_meetup.resolve_origin", return_value=(40.7, -74.0)))
        self.search = stack.enter_context(patch("citywide_meetup.discover_venues",
                                               return_value=VenueSearch(venues=places, source="Yelp", notice="")))
        self.walks = stack.enter_context(patch("citywide_meetup.prepare_walks", side_effect=walks))
        stack.enter_context(patch("app.show_city_map"))
        self.map = stack.enter_context(patch("app.show_route_map"))
        self.fetch = stack.enter_context(patch("citywide_meetup.collect_updates", return_value=LiveUpdates({}, {"r": Snapshot("unavailable")})))
        stack.enter_context(patch("realtime.time", return_value=NOW.timestamp()))
        # Streamlit 1.65 gives each AppTest its own component registry.
        self.app = AppTest.from_string(
            "from importlib import reload\nimport address_input\nreload(address_input)\nfrom app import main\nmain()"
        ).run()

    def submit(self, values):
        fields = self.app.get("bidi_component")
        self.assertEqual(len(fields), 3)
        for field, address in zip(fields, values):
            self.app.session_state[field.key] = {"value": address}
        self.app.time_input[0].set_value(time(18, 30))
        self.app.button[0].click().run()
        self.assertFalse(self.app.exception)

    def test_one_address_gets_places_and_a_schedule_fallback(self):
        self.app.get("button_group")[0].set_value("Coffee")
        self.submit(["Private home address"])
        self.assertEqual(self.search.call_args.kwargs["kind"], "Coffee")
        self.assertEqual([b.key for b in self.app.button if b.key and b.key.startswith("pick-")],
                         [f"pick-{p.id}" for p in self.places])
        self.assertIsNone(self.map.call_args.kwargs["origins"])
        self.assertEqual(list(self.app.dataframe[0].value["Route"]), ["R"])
        self.assertEqual(list(self.app.dataframe[0].value["Early"]), ["5m"])
        self.assertIn("Live predictions unavailable", " ".join(self.app.caption.values))
        self.assertIn("Powered by Foursquare", " ".join(self.app.caption.values))
        self.assertFalse(self.app.get("bidi_component"))
        cards = " ".join(h.proto.body for h in self.app.get("html"))
        self.assertNotIn("Private home address", " ".join(self.app.markdown.values))
        self.assertNotIn("Private home address", cards)
        self.assertNotIn("Private home address", str(self.app.session_state["saved_meetup"]))
        self.assertNotIn("address-0-1", self.app.session_state)
        for expected in ("rating-9.png", "4.5/5", "72 reviews", "8.7/10", "93 ratings",
                         "Customer rating unavailable", "Check Google Maps reviews"):
            self.assertIn(expected, cards)
        self.fetch.assert_called_once()
        self.app.button[0].click().run()
        fields = self.app.get("bidi_component")
        self.assertEqual([self.app.session_state[field.key].get("value", "") for field in fields], ["", "", ""])

    def test_two_addresses_with_empty_middle_field_keep_their_labels(self):
        self.submit(["Shared apartment", " ", "Shared apartment"])
        self.assertEqual(list(self.app.dataframe[0].value["Friend"]), ["Friend 1", "Friend 3"])
        self.locate.assert_called_once_with("Shared apartment")
        self.fetch.assert_called_once()

    def test_switching_maps_reuses_the_snapshot_and_only_reveals_the_chosen_coordinate(self):
        first, second = (40.7, -74.0), (40.72, -73.98)
        self.locate.side_effect = [first, second]
        self.submit(["Address one", "Address two"])
        self.assertIsNone(self.map.call_args.kwargs["origins"])
        self.app.selectbox(key="private_view").set_value("Friend 2").run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.map.call_args.kwargs["origins"], {"Friend 2": second})
        self.app.button(key=f"pick-{self.places[1].id}").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.map.call_args.args[2].name, self.places[1].name)
        self.assertIsNone(self.map.call_args.kwargs["origins"])
        self.assertEqual(list(self.app.dataframe[0].value["vs. first pick"]), ["+2m", "+2m"])
        self.search.assert_called_once()
        self.walks.assert_called_once()
        self.fetch.assert_called_once()

    def test_cancelled_train_changes_the_recommendation_for_all_three(self):
        self.fetch.return_value = LiveUpdates({"train": TripChange(cancelled=True)}, {"r": Snapshot("fresh", int(NOW.timestamp()))})
        self.submit(["Address one", "Address two", "Address three"])
        self.assertEqual([b.key for b in self.app.button if b.key and b.key.startswith("pick-")],
                         [f"pick-{self.places[1].id}"])
        self.assertEqual(list(self.app.dataframe[0].value["Route"]), ["Walk"] * 3)
        self.assertIn("1 updated run", " ".join(self.app.caption.values))
        self.fetch.assert_called_once()

    def test_empty_form_and_unmatched_addresses_keep_form_available(self):
        self.submit([])
        self.assertTrue(self.app.error)
        self.locate.assert_not_called()
        self.locate.side_effect = ValueError("Several NYC locations match.")
        self.submit(["", "Ambiguous"])
        self.assertIn("Address 2", self.app.error[0].value)
        self.fetch.assert_not_called()
