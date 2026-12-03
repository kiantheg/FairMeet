"""Interactive NYC transit atlas and private, opt-in rider maps."""

from functools import cache
from math import ceil
from pathlib import Path

import streamlit as st

from .geometry import journey_layers, place_markers


_ASSETS = Path(__file__).parent


@cache
def _component():
    # Leaflet's bundled CommonJS distribution can be scoped to the component module.
    leaflet = (_ASSETS / "vendor/leaflet.js").read_text().split("//# sourceMappingURL=")[0]
    js = ("const L = {}; {const exports = L, module = {exports};\n" + leaflet + "\n}\nL.noConflict();\n"
          + "const atlas = " + (_ASSETS / "atlas.json").read_text() + ";\n" + (_ASSETS / "map.js").read_text())
    css = (_ASSETS / "vendor/leaflet.css").read_text() + "\n" + (_ASSETS / "map.css").read_text()
    return st.components.v2.component("fairmeet_route_map", js=js, css=css,
                                      html='<div class="atlas"><div class="map" role="region"></div></div>')


def show_city_map(*, key="city-map"):
    return _component()(key=key, data={"overview": True})


def show_route_map(network, result, meeting, nearby=(), *, recommendations=(), private_rider=None,
                   origins=None, venue=None, venue_walk=None, key="route-map"):
    # Changing the venue list only updates pins. Private route geometry lives for this session's active view.
    view = (meeting.id, meeting.point, private_rider, (origins or {}).get(private_rider))
    cached = st.session_state.get("route_map_layers")
    if not cached or cached[0] is not result or cached[1] != view:
        layers = journey_layers(network, result, meeting, private_rider=private_rider, origins=origins)
        cached = st.session_state["route_map_layers"] = (result, view, layers)
    trip_markers, paths = cached[2]
    onward = None
    if venue:
        onward = dict(id=venue.id, point=venue.point, title=venue.name)
        if venue_walk is not None:
            onward.update(points=venue_walk.points, detail=f"{ceil(venue_walk.seconds / 60)} min · {venue_walk.meters:,} m")
    data = dict(area=meeting.id, center=meeting.point, private=private_rider, paths=paths, onward=onward,
                markers=place_markers(meeting, recommendations, nearby, venue) + trip_markers)
    return _component()(key=key, data=data)
