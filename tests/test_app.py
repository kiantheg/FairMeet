import unittest
from contextlib import ExitStack
from dataclasses import replace
from datetime import datetime, time
from pathlib import Path
from unittest.mock import patch
from zoneinfo import ZoneInfo

from streamlit.testing.v1 import AppTest
from trip_guide import show_trips

from area_catalog import Area
from city_walks import WalkRoute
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
        places += tuple(Venue(id=f"deli:{n}", name=f"Deli {n}", point=(40.711 + n * .0003, -73.99),
                              kind="Food", address=f"{n} Market St", borough="Manhattan") for n in range(1, 9))
        places = (*places[:-1], replace(places[-1], source="Yelp", url="https://www.yelp.com/biz/fixture-deli",
                                       rating=4.9, review_count=32))
        self.places = places
        self.areas = (
            Area(id="market", name="Lower East Side", meeting_point="Market Street plaza", point=places[0].point,
                 borough="Manhattan"),
            Area(id="park", name="Union Square", meeting_point="Union Square north entrance", point=places[1].point,
                 borough="Manhattan"),
        )
        train = Connection("train", "start", "exit", 18 * 60 + 20, 18 * 60 + 24)
        network = SubwayNetwork(platforms={}, stop_names={"start": "Origin station", "exit": "Market station"},
                                route_names={"R": "R"}, trip_routes={"train": "R"},
                                trip_headsigns={}, trip_dates={"train": NOW.date()}, timetable=Timetable([train]))

        def walks(network, points, catalog, *, report):
            self.assertEqual(tuple(catalog), self.areas)
            areas = [MeetingArea(a.id, a.meeting_point, {"exit": 1} if a == self.areas[0] else {}) for a in catalog]
            riders = [Rider(f"Friend {i}", {"start": 2}, {self.areas[1].id: 14}) for i in range(1, len(points) + 1)]
            return riders, areas

        stack.enter_context(patch("app.datetime", Clock))
        stack.enter_context(patch("citywide_meetup.datetime", Clock))
        stack.enter_context(patch("app.SUBWAY_FEED", Path(__file__)))
        stack.enter_context(patch("app.ensure_schedule", return_value=True))
        stack.enter_context(patch("app.city_schedule", return_value=network))
        self.locate = stack.enter_context(patch("citywide_meetup.resolve_origin", return_value=(40.7, -74.0)))
        stack.enter_context(patch("citywide_meetup.meeting_areas", return_value=self.areas))
        self.search = stack.enter_context(patch("citywide_meetup.discover_venues",
                                               return_value=VenueSearch(venues=places, source="Yelp + Foursquare", notice="")))
        self.walks = stack.enter_context(patch("citywide_meetup.prepare_walks", side_effect=walks))
        stack.enter_context(patch("app.show_city_map"))
        self.map = stack.enter_context(patch("app.show_route_map"))
        self.venue_walk = stack.enter_context(patch("app.public_venue_walk"))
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

    def trip_cards(self):
        return [h.proto.body for h in self.app.get("html") if h.proto.body.startswith('<details class="fm-trip"')]

    def test_one_address_gets_areas_nearby_listings_and_a_schedule_fallback(self):
        self.submit(["Private home address"])
        self.assertEqual(self.search.call_args.args[0], tuple(a.point for a in self.areas))
        self.assertEqual([b.key for b in self.app.button if b.key and b.key.startswith("pick-")],
                         [f"pick-{a.id}" for a in self.areas])
        self.assertIsNone(self.map.call_args.kwargs["origins"])
        card, = self.trip_cards()
        self.assertIn('class="fm-trip-line">R</span>', card)
        self.assertIn("5m early", card)
        self.assertIn("Live predictions unavailable", " ".join(self.app.caption.values))
        self.assertIn("Powered by Foursquare", " ".join(self.app.caption.values))
        self.assertFalse(self.app.get("bidi_component"))
        cards = " ".join(h.proto.body for h in self.app.get("html"))
        self.assertNotIn("Private home address", " ".join(self.app.markdown.values))
        self.assertNotIn("Private home address", cards)
        self.assertIn("Lower East Side", cards)
        self.assertIn("Market Street plaza", cards)
        self.assertIn("Union Square", cards)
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
        first, third = self.trip_cards()
        self.assertIn('data-rider="Friend 1"', first)
        self.assertIn('data-rider="Friend 3"', third)
        self.locate.assert_called_once_with("Shared apartment")
        self.fetch.assert_called_once()

    def test_directions_render_before_venue_lookup_and_an_empty_result_is_reused(self):
        with patch("app.show_trips", wraps=show_trips) as directions:
            def empty_listings(*args, **kwargs):
                directions.assert_called_once()
                return VenueSearch((), "", "The NYC venue directory is unavailable.")
            self.search.side_effect = empty_listings
            self.submit(["First", "Second"])
        self.assertEqual(len(self.trip_cards()), 2)
        self.assertIn("The NYC venue directory is unavailable.", self.app.caption.values)
        self.app.button(key="pick-park").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(len(self.trip_cards()), 2)
        self.search.assert_called_once()
        self.fetch.assert_called_once()

    def test_switching_maps_reuses_the_snapshot_and_only_reveals_the_chosen_coordinate(self):
        first, second = (40.7, -74.0), (40.72, -73.98)
        self.locate.side_effect = [first, second]
        self.submit(["Address one", "Address two"])
        self.assertIsNone(self.map.call_args.kwargs["origins"])
        self.app.selectbox(key="private_view").set_value("Friend 2").run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.map.call_args.kwargs["origins"], {"Friend 2": second})
        self.app.button(key=f"pick-{self.areas[1].id}").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.map.call_args.args[2].name, self.areas[1].name)
        self.assertIsNone(self.map.call_args.kwargs["origins"])
        self.assertEqual(sum("+2m vs. first pick" in card for card in self.trip_cards()), 2)
        self.search.assert_called_once()
        self.walks.assert_called_once()
        self.fetch.assert_called_once()

    def test_browse_pages_filters_and_sort_update_only_the_nearby_pins(self):
        self.submit(["Address one"])
        def pins():
            return [v.name for v in self.map.call_args.args[3]]
        self.assertEqual(pins(), ["Market Café", *(f"Deli {n}" for n in range(1, 6))])
        self.app.button(key="nearby_next").click().run()
        self.assertEqual(pins(), ["Deli 6", "Deli 7", "Deli 8"])
        self.app.selectbox(key="nearby_order").set_value("Highest rated").run()
        self.assertEqual(pins()[:2], ["Deli 8", "Market Café"])
        self.app.radio(key="nearby_kind").set_value("Coffee").run()
        self.assertEqual(pins(), ["Market Café"])
        self.app.text_input(key="nearby_query").set_value("unavailable listing").run()
        self.assertEqual(pins(), [])
        self.assertIn("No places match", self.app.info[0].value)
        self.app.button(key="pick-park").click().run()
        self.assertFalse(self.app.exception)
        self.assertEqual(self.map.call_args.args[2].id, "park")
        self.assertEqual(self.app.text_input(key="nearby_query").value, "")
        self.app.radio(key="nearby_kind").set_value("All").run()
        self.assertEqual(pins(), ["Park Kitchen"])
        self.search.assert_called_once()
        self.walks.assert_called_once()
        self.fetch.assert_called_once()

    def test_cancelled_train_changes_the_recommendation_for_all_three(self):
        self.fetch.return_value = LiveUpdates({"train": TripChange(cancelled=True)}, {"r": Snapshot("fresh", int(NOW.timestamp()))})
        self.submit(["Address one", "Address two", "Address three"])
        self.assertEqual([b.key for b in self.app.button if b.key and b.key.startswith("pick-")],
                         [f"pick-{self.areas[1].id}"])
        self.assertEqual(sum("Walk directly to" in card for card in self.trip_cards()), 3)
        self.assertIn("1 updated run", " ".join(self.app.caption.values))
        self.fetch.assert_called_once()

    def test_comparing_venue_walks_preserves_the_meetup_and_uses_only_public_endpoints(self):
        self.submit(["Private start"])
        original_card = self.trip_cards()
        self.venue_walk.assert_not_called()
        self.app.selectbox(key="private_view").set_value("Friend 1").run()
        places = self.places[2:5]
        route = WalkRoute(475, 590, (self.areas[0].point, places[0].point), ("Walk toward A & B.",))
        self.venue_walk.side_effect = [replace(route, points=(self.areas[0].point, v.point)) for v in places]
        for venue in places[:2]:
            self.app.button(key=f"walk-{venue.id}").click().run()
            self.assertFalse(self.app.exception)
            self.venue_walk.assert_called_with(self.areas[0].point, venue.point)
            options = self.map.call_args.kwargs
            self.assertIsNone(options["origins"])
            self.assertEqual(options["venue"], venue)
            self.assertEqual(options["venue_walk"].points[-1], venue.point)
        html = " ".join(h.proto.body for h in self.app.get("html"))
        for expected in ("8 min walk", "590 m", "6:38 PM", "Walk toward A &amp; B."):
            self.assertIn(expected, html)
        self.app.radio(key="nearby_kind").set_value("Coffee").run()
        self.assertEqual(self.map.call_args.kwargs["venue"], places[1])
        self.app.button(key=f"compare-{places[0].id}").click().run()
        self.assertEqual(self.map.call_args.kwargs["venue"], places[0])
        self.app.radio(key="nearby_kind").set_value("All").run()
        self.app.button(key=f"walk-{places[2].id}").click().run()
        self.assertEqual(list(self.app.session_state["venue_walks"]), [places[0].id, places[2].id])
        self.assertEqual(self.trip_cards(), original_card)
        self.app.button(key="pick-park").click().run()
        self.assertIsNone(self.map.call_args.kwargs["venue"])
        self.assertNotIn("venue_walks", self.app.session_state)
        self.assertEqual(self.venue_walk.call_count, 3)
        self.walks.assert_called_once()
        self.fetch.assert_called_once()

    def test_an_unavailable_venue_walk_can_be_retried_and_cleared(self):
        self.submit(["Private start"])
        venue = self.places[0]
        self.venue_walk.side_effect = [ValueError("Walking directions unavailable."), WalkRoute(0, 0, (venue.point,))]
        self.app.button(key=f"walk-{venue.id}").click().run()
        self.assertIn("Walking directions unavailable.", self.app.warning[0].value)
        self.assertIsNone(self.map.call_args.kwargs["venue_walk"])
        self.app.run()
        self.venue_walk.assert_called_once()
        self.app.button(key=f"retry-{venue.id}").click().run()
        self.assertIn("At the meeting point", " ".join(h.proto.body for h in self.app.get("html")))
        next(b for b in self.app.button if b.label == "Clear walks").click().run()
        self.assertIsNone(self.map.call_args.kwargs["venue"])
        self.assertFalse(self.app.warning)

    def test_empty_form_and_unmatched_addresses_keep_form_available(self):
        self.submit([])
        self.assertTrue(self.app.error)
        self.locate.assert_not_called()
        self.locate.side_effect = ValueError("Several NYC locations match.")
        self.submit(["", "Ambiguous"])
        self.assertIn("Address 2", self.app.error[0].value)
        self.fetch.assert_not_called()
