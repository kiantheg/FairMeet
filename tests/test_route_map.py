import io
import json
import unittest
from contextlib import ExitStack
from dataclasses import replace
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from zipfile import ZipFile

from citywide_transit import load_subway_network
from planner import AreaResult, MeetingArea, RiderTiming
from city_walks import WalkRoute, walking_path
from area_catalog import Area
from route_map import show_route_map
from routing import Journey
from station_access import DoorWalk
from venues import Venue


class RouteMapTest(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch("route_map.st.session_state", {}))
        stack.enter_context(patch("route_map._component", return_value=lambda *, key, data: data))
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name, "feed.zip")
        tables = {
            "stops": "stop_id,stop_name,stop_lat,stop_lon\nA,First,40.7,-74\nB,Second,40.71,-74\nC,Last,40.72,-74",
            "trips": "route_id,service_id,trip_id,shape_id,trip_headsign\nR,id,t,bend,Last Station",
            "routes": "route_id,route_short_name,route_type,route_color\nR,R,1,F6BC26",
            "calendar_dates": "service_id,date,exception_type\nid,20261203,1",
            "stop_times": "trip_id,stop_id,stop_sequence,arrival_time,departure_time\n"
                          "t,A,1,18:00:00,18:00:00\nt,B,2,18:05:00,18:05:00\nt,C,3,18:10:00,18:10:00",
            "shapes": "shape_id,shape_pt_sequence,shape_pt_lat,shape_pt_lon\n"
                      "bend,5,40.73,-74\nbend,4,40.72,-74\nbend,1,40.7,-74\nbend,3,40.714,-73.99\nbend,2,40.71,-74",
        }
        with ZipFile(path, "w") as z:
            for name, table in tables.items():
                z.writestr(name + ".txt", table)
        self.network = load_subway_network(path, date(2026, 12, 3), door_links=())
        self.meeting = Area(id="a1", name="Bridge District", point=(40.73, -74.01),
                            meeting_point="Main Street plaza entrance", borough="Queens")
        self.area = MeetingArea(self.meeting.id, self.meeting.meeting_point, {})
        self.nearby = Venue("v2", "Market", (40.731, -74.01), "Food", "12 Main St", "Queens")
        leg = self.network.timetable.runs["t"][-1]
        self.result = AreaResult(self.area, (
            RiderTiming("Friend 1", Journey(1080, 1100, (leg,), exit=DoorWalk("Exit", "C", 8, 2)), 1100),
            RiderTiming("Friend 2", Journey(1080, 1100, ()), 1100)), 15)

    def test_group_rides_follow_only_the_boarded_piece_of_the_shape_and_public_walk(self):
        door, midpoint = (40.721, -74.001), (40.727, -74.003)
        with patch("route_map.geometry._door_points", return_value={"Exit": door}), \
             patch("route_map.geometry._public_walk_shape", return_value=[door, midpoint, self.meeting.point]) as public, \
             patch("route_map.geometry.walking_path") as private:
            payload = show_route_map(self.network, self.result, self.meeting, [self.nearby],
                                    recommendations=[self.meeting], origins={"Friend 2": (40.712345, -73.98)})
        paths = {p["kind"]: p for p in payload["paths"]}
        self.assertEqual(paths["train"]["points"], ((40.71, -74), (40.714, -73.99), (40.72, -74)))
        self.assertIn(midpoint, paths["walk"]["points"])
        self.assertIn("schematic", paths["link"]["title"])
        self.assertEqual([m["kind"] for m in payload["markers"][:2]], ["meeting", "nearby"])
        self.assertEqual(payload["markers"][0]["title"], self.meeting.name)
        self.assertIn(self.meeting.meeting_point, payload["markers"][0]["detail"])
        self.assertIn(self.meeting.meeting_point, paths["walk"]["title"])
        self.assertNotIn("40.712345", json.dumps(payload))
        private.assert_not_called()
        self.assertEqual(public.call_args.args[:2], (door, self.meeting.point))

    def test_shared_boarding_identifies_each_rider_without_origin_markers(self):
        ride = self.result.trips[0].journey
        two = AreaResult(self.area, tuple(RiderTiming(name, ride, 1100) for name in ("Friend 1", "Friend 3")), 15)
        payload = show_route_map(self.network, two, self.meeting)
        boardings = [(p["rider"], p["point"]) for p in payload["markers"] if p["kind"] == "boarding"]
        self.assertEqual(boardings, [("Friend 1", (40.71, -74)), ("Friend 3", (40.71, -74))])
        self.assertEqual({p["rider"] for p in payload["paths"]}, {"Friend 1", "Friend 3"})
        self.assertFalse(any(p["kind"] == "origin" for p in payload["markers"]))

    def test_private_direct_walker_only_gets_their_own_route_and_an_honest_fallback(self):
        origins = {"Friend 1": (40.76661, -74.01), "Friend 2": (40.75552, -74.01)}
        with patch("route_map.geometry.walking_path", side_effect=TimeoutError) as private:
            payload = show_route_map(self.network, self.result, self.meeting, private_rider="Friend 2", origins=origins)
        self.assertEqual(private.call_args.args[:2], (origins["Friend 2"], self.meeting.point))
        self.assertNotIn("40.76661", json.dumps(payload))
        self.assertEqual(payload["paths"][0]["kind"], "link")
        self.assertIn("walking path unavailable", payload["paths"][0]["title"])
        self.assertEqual({m["kind"] for m in payload["markers"]}, {"meeting", "origin"})

    def test_boarding_and_transfer_markers_identify_service_direction_and_ride_length(self):
        first, last = self.network.timetable.runs["t"]
        self.network.trip_routes["other"] = "L"
        self.network.route_names["L"] = "L"
        self.network.trip_headsigns["other"] = "Canarsie"
        journey = Journey(1080, 1100, (first, replace(last, trip_id="other")))
        result = AreaResult(self.area, (RiderTiming("Maya", journey, 1100),), 15)
        markers = show_route_map(self.network, result, self.meeting)["markers"]
        board, change = [m for m in markers if m["kind"] in ("boarding", "transfer")]
        self.assertEqual((board["bullet"], board["color"], board["title"]), ("R", "F6BC26", "First"))
        self.assertIn("Board R train toward Last Station · 1 stop to Second · 5m", board["detail"])
        self.assertEqual((change["kind"], change["service"], change["point"]), ("transfer", "L", (40.71, -74)))
        self.assertIn("Transfer to L train toward Canarsie · 1 stop to Last · 5m", change["detail"])

    def test_selected_public_venue_uses_supplied_walk_without_touching_rider_routes(self):
        midpoint = (40.7305, -74.0107)
        walk = WalkRoute(181, 230, (self.meeting.point, midpoint, self.nearby.point))
        with patch("route_map.geometry.walking_path") as private, patch("route_map.geometry._public_walk_shape") as public:
            group = show_route_map(self.network, self.result, self.meeting)
            selected = show_route_map(self.network, self.result, self.meeting, [self.nearby],
                                      venue=self.nearby, venue_walk=walk)
            off_page = show_route_map(self.network, self.result, self.meeting, venue=self.nearby)
        self.assertEqual(selected["onward"], dict(id="v2", title="Market", point=self.nearby.point,
                                                  points=walk.points, detail="4 min · 230 m"))
        self.assertEqual(off_page["onward"], dict(id="v2", title="Market", point=self.nearby.point))
        for payload in (selected, off_page):
            self.assertEqual(payload["paths"], group["paths"])
            self.assertEqual([p["kind"] for p in payload["markers"] if p["title"] == "Market"], ["venue"])
        self.assertIsNone(group["onward"])
        private.assert_not_called()
        public.assert_not_called()

    def test_browsing_new_places_keeps_the_timed_route_to_the_same_meeting_point(self):
        origin = (40.75552, -74.01)
        view = {"private_rider": "Friend 2", "origins": {"Friend 2": origin}}
        with patch("route_map.geometry.walking_path", return_value=[origin, self.meeting.point]) as walk:
            original = show_route_map(self.network, self.result, self.meeting, **view)
            browsed = show_route_map(self.network, self.result, self.meeting, [self.nearby], **view)
            public = show_route_map(self.network, self.result, self.meeting, [self.nearby])
        walk.assert_called_once()
        self.assertEqual(original["paths"], browsed["paths"])
        self.assertEqual(browsed["paths"][0]["points"][-1], self.meeting.point)
        self.assertEqual([p["title"] for p in browsed["markers"] if p["kind"] == "nearby"], ["Market"])
        self.assertNotIn("40.75552", json.dumps(public))

    def test_walking_shape_uses_the_configured_pedestrian_service_and_converts_geojson(self):
        response = {"routes": [{"duration": 900, "geometry": {"type": "LineString", "coordinates":
                    [[-74, 40.7], [-73.9992, 40.705], [-74, 40.71]]}}]}
        with patch("city_walks.urlopen", return_value=io.BytesIO(json.dumps(response).encode())) as fetch:
            points = walking_path((40.7, -74), (40.71, -74), "https://example.test/valhalla/sources_to_targets")
        request = fetch.call_args.args[0]
        self.assertEqual(request.full_url, "https://example.test/valhalla/route")
        self.assertEqual(json.loads(request.data)["costing"], "pedestrian")
        self.assertEqual(points[1], (40.705, -73.9992))
