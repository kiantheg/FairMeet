"""A rider's clock times and directions, read directly from the chosen journey."""

import re
from datetime import datetime
from html import escape
from itertools import groupby
from pathlib import Path
from zoneinfo import ZoneInfo

import streamlit as st

from realtime import service_day_start
from routing import ride_stop_count
from service_time import duration


NYC = ZoneInfo("America/New_York")
STYLE = Path(__file__).with_name("static") / "trip_guide.css"


def _clock(minutes, deadline):
    day = deadline.astimezone(NYC).date()
    instant = datetime.fromtimestamp(service_day_start(day) + int(minutes * 60), NYC)
    stamp = instant.strftime("%I:%M:%S %p" if instant.second else "%I:%M %p").lstrip("0")
    if instant.fold or instant.utcoffset() != deadline.astimezone(NYC).utcoffset():
        stamp += " " + instant.tzname()
    return f"{instant:%b %d}, {stamp}" if instant.date() != day else stamp


def _line(network, train):
    route = network.trip_routes[train]
    if route == "SIF":
        return '<span class="fm-trip-mode">Ferry</span>'
    color = network.route_colors.get(route, "")
    style = ""
    if re.fullmatch(r"[0-9a-fA-F]{6}", color):
        rgb = [int(color[n:n + 2], 16) / 255 for n in (0, 2, 4)]
        linear = [v / 12.92 if v <= .04045 else ((v + .055) / 1.055) ** 2.4 for v in rgb]
        luminance = sum(v * weight for v, weight in zip(linear, (.2126, .7152, .0722)))
        ink = "#000" if luminance > .179 else "#fff"
        style = f' style="background-color:#{color};color:{ink}"'
    return f'<span class="fm-trip-line"{style}>{escape(network.route_names[route])}</span>'


def _door(name):
    """Inventory IDs for similar doors end with the public pin's coordinates."""
    match = re.fullmatch(r"(.+) \((-?\d+\.\d+), (-?\d+\.\d+)\)", name)
    if not match:
        return escape(name)
    label, lat, lon = match.groups()
    url = f"https://www.openstreetmap.org/?mlat={lat}&amp;mlon={lon}#map=19/{lat}/{lon}"
    return f'<a href="{url}" target="_blank" rel="noopener noreferrer">{escape(label)}</a>'


def _transfer(previous, first, network):
    start, end = previous.to_stop, first.from_stop
    station, onward = escape(network.stop_names[start]), escape(network.stop_names[end])
    ferry = "SIF" in (network.trip_routes[previous.trip_id], network.trip_routes[first.trip_id])
    same_platform = start == end
    if same_platform:
        movement = "change on the same platform"
    elif station == onward:
        movement = "change platforms"
    else:
        movement = f"walk to {onward}"
    available = first.departs - previous.arrives
    needed = network.timetable.transfer_time(start, end)
    details = f'{duration(available)} between {"services" if ferry else "trains"}.'
    if needed is not None:
        slack = available - needed
        margin = f"{duration(slack)} to spare" if slack > 0 else "No time to spare"
        details += f' Allow {duration(needed)} to {movement} (estimated). {margin}.'
    return f"Transfer at {station}", details, station if needed == available else None


def _boarding(legs, network, updated_runs):
    first, last = legs[0], legs[-1]
    train = first.trip_id
    station = escape(network.stop_names[first.from_stop])
    headsign = network.trip_headsigns.get(train)
    if not headsign and (run := network.timetable.runs.get(train)):
        headsign = network.stop_names.get(run[-1].to_stop)
    direction = f"Toward {escape(headsign)} · " if headsign else ""
    ride = duration(last.arrives - first.departs)
    if network.trip_routes[train] == "SIF":
        return f"Board the Staten Island Ferry at {station}", f"{direction}{ride} crossing · NYC DOT schedule"
    stops = ride_stop_count(legs)
    source = "MTA update" if train in updated_runs else "MTA schedule"
    return (f"Board {_line(network, train)} at {station}",
            f'{direction}{stops} {"stop" if stops == 1 else "stops"} · {ride} ride · {source}')


def rider_card(trip, meeting_point, network, deadline, updated_runs, *, delta=None, expanded=False):
    """Render one selected itinerary. All dynamic labels are escaped at the HTML boundary."""
    journey = trip.journey
    runs = [tuple(group) for _, group in groupby(journey.legs, key=lambda leg: leg.trip_id)]
    target = escape(meeting_point)
    steps = []
    tight_transfers = []

    def step(at, title, detail=""):
        note = f'<span class="fm-trip-note">{detail}</span>' if detail else ""
        steps.append(f'<li><time>{_clock(at, deadline)}</time><div><strong>{title}</strong>{note}</div></li>')

    if not runs:
        if trip.travel_minutes:
            step(journey.leave_at, f"Walk directly to {target}", f"{duration(trip.travel_minutes)} on foot")
    else:
        first = runs[0][0]
        station = escape(network.stop_names[first.from_stop])
        if journey.entrance:
            entry = journey.entrance
            if entry.street_minutes:
                step(journey.leave_at, "Leave for the station", f"Walk {duration(entry.street_minutes)} to {_door(entry.door)}.")
            step(journey.leave_at + entry.street_minutes, f"Enter at {_door(entry.door)}",
                 f"Allow {duration(entry.station_minutes)} to reach the boarding area at {station}.")
        elif first.departs > journey.leave_at:
            step(journey.leave_at, f"Walk to {station}", f"{duration(first.departs - journey.leave_at)} to the boarding area")

        previous = None
        for legs in runs:
            first = legs[0]
            if previous is not None:
                title, detail, tight_station = _transfer(previous, first, network)
                step(previous.arrives, title, detail)
                if tight_station:
                    tight_transfers.append(tight_station)
            step(first.departs, *_boarding(legs, network, updated_runs))
            previous = legs[-1]

        alight = escape(network.stop_names[previous.to_stop])
        exit_walk = journey.exit
        if exit_walk:
            step(previous.arrives, f"Get off at {alight}",
                 f"Allow {duration(exit_walk.station_minutes)} to reach {_door(exit_walk.door)}.")
            if exit_walk.street_minutes:
                step(previous.arrives + exit_walk.station_minutes, "Walk to the meeting point",
                     f"{duration(exit_walk.street_minutes)} from {_door(exit_walk.door)}.")
        else:
            walk = journey.arrive_at - previous.arrives
            step(previous.arrives, f"Get off at {alight}", f"Walk {duration(walk)} to the meeting point." if walk else "")

    early = f'{duration(trip.early_minutes)} before the {_clock(trip.meet_by, deadline)} meetup' if trip.early_minutes else ""
    step(journey.arrive_at, f"Arrive at {target}", early)
    routes = ' <span aria-hidden="true">→</span> '.join(_line(network, run[0].trip_id) for run in runs)
    modes = routes or '<span class="fm-trip-mode">Walk</span>'
    name = escape(trip.name)
    comparison = ""
    if delta is not None:
        sign = "+" if delta > 0 else "−" if delta < 0 else ""
        comparison = f'<span title="Difference in commitment">{sign}{duration(abs(delta))} vs. first pick</span>'
    caution = ""
    if tight_transfers:
        changes = "transfer" if len(tight_transfers) == 1 else "transfers"
        caution = f'<span class="fm-trip-caution">Tight {changes} at {", ".join(tight_transfers)} · no time to spare</span>'
    return (f'<details class="fm-trip" data-rider="{name}"{" open" if expanded else ""}><summary>'
            f'<span class="fm-trip-top"><strong class="fm-trip-name">{name}</strong>'
            f'<span class="fm-trip-modes">{modes}</span><span class="fm-trip-toggle">Directions</span></span>'
            f'<span class="fm-trip-times"><span>Leave <b>{_clock(journey.leave_at, deadline)}</b></span>'
            f'<span>Arrive <b>{_clock(journey.arrive_at, deadline)}</b></span></span>'
            f'<span class="fm-trip-metrics"><span>{duration(trip.travel_minutes)} travel</span>'
            f'<span>{duration(trip.early_minutes)} early</span>'
            f'<span>{duration(trip.commitment_minutes)} commitment</span>{comparison}</span>{caution}'
            f'</summary><ol class="fm-trip-timeline">{"".join(steps)}</ol></details>')


def show_trips(result, first_pick, network, deadline, updated_runs):
    st.html(STYLE)
    st.subheader("Each friend’s trip", anchor=False)
    if len(result.trips) > 1:
        names = ", ".join(t.name for t in result.trips if t.commitment_minutes == result.longest_commitment)
        if result.gap_minutes:
            st.write(f"Longest commitment · {names}, **{duration(result.longest_commitment)}**. "
                     f"That's **{duration(result.gap_minutes)}** longer than the shortest.")
        else:
            st.write(f"Everyone commits **{duration(result.longest_commitment)}**.")
        if not result.meets_target:
            st.caption(f"This exceeds the group’s {result.target_gap_minutes}-minute target.")
    for trip, baseline in zip(result.trips, first_pick.trips):
        delta = trip.commitment_minutes - baseline.commitment_minutes if first_pick is not result else None
        st.html(rider_card(trip, result.area.meeting_point, network, deadline, updated_runs,
                           delta=delta, expanded=len(result.trips) == 1))
    st.caption("Commitment includes travel and arriving early. Times are local to New York.")
