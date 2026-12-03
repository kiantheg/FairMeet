"""Autocomplete an address in the browser while Streamlit collects the meetup form."""

from pathlib import Path

import streamlit as st

from origin_lookup import BOROUGHS


_assets = Path(__file__).parent
_field = st.components.v2.component(
    "address_suggestion",
    html="""
        <label for="address"></label>
        <input id="address" type="text" role="combobox" aria-autocomplete="list"
               aria-expanded="false" aria-controls="matches" autocomplete="off" maxlength="250">
        <div popover="manual">
            <ul id="matches" role="listbox" aria-label="NYC address suggestions"></ul>
            <small role="status"></small>
        </div>
    """,
    css=(_assets / "field.css").read_text(),
    js=(_assets / "field.js").read_text(),
)


def address_field(label: str, key: str) -> str:
    previous = st.session_state.get(key, {})
    result = _field(key=key, data={"label": label, "initial": previous.get("value", ""),
                                    "boroughs": sorted(BOROUGHS)})
    return result.get("value", "")
