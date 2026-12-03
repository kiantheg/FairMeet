"""Interactive NYC transit atlas and private, opt-in rider maps."""

from functools import cache
from pathlib import Path

import streamlit as st

from .geometry import route_payload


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
                   origins=None, key="route-map"):
    data = route_payload(network, result, meeting, nearby, recommendations=recommendations,
                         private_rider=private_rider, origins=origins)
    return _component()(key=key, data=data)
