"""FairMeet's address-to-meetup form. Run with streamlit run app.py."""

from datetime import datetime, timedelta
from itertools import groupby
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

import streamlit as st

from address_input import address_field
from citywide_meetup import address_meetup
from citywide_transit import load_subway_network
from places import PLACES
from realtime import service_day_start
from service_time import duration
from subway_feed import SUBWAY_FEED, ensure_schedule


NYC = ZoneInfo("America/New_York")


@st.cache_resource(max_entries=1, show_spinner=False)
def city_schedule(day, include_previous_evening, modified_ns):
    return load_subway_network(SUBWAY_FEED, day, include_previous_evening=include_previous_evening)


def train_name(network, run):
    return network.route_names[network.trip_routes[run]]


def show_directions(trip, area, network, clock, updated_runs):
    journey = trip.journey
    with st.expander(f"{trip.name} · directions"):
        if not journey.legs:
            st.write(f"Walk {duration(trip.travel_minutes)} to {area.meeting_point}.")
            return
        if journey.entrance:
            entry = journey.entrance
            st.write(f"Walk {duration(entry.street_minutes)} to {entry.door}. "
                     f"Allow {duration(entry.station_minutes)} to reach the boarding area.")
        previous = None
        for train, legs in groupby(journey.legs, key=lambda leg: leg.trip_id):
            run = list(legs)
            first, last = run[0], run[-1]
            board = network.stop_names[first.from_stop]
            alight = network.stop_names[last.to_stop]
            if previous and previous.to_stop != first.from_stop:
                st.write(f"Transfer from {network.stop_names[previous.to_stop]} to {board}. "
                         f"Allow {duration(network.timetable.transfer_time(previous.to_stop, first.from_stop))}.")
            headsign = network.trip_headsigns.get(train)
            label = train_name(network, train) + (f" toward {headsign}" if headsign else "")
            st.write(f"Board {label} at {board} at {clock(first.departs)}. Get off at {alight} at {clock(last.arrives)}.")
            if network.trip_routes[train] == "SIF":
                st.caption("NYC DOT ferry schedule")
            else:
                st.caption("MTA update applied to this train" if train in updated_runs else "Published MTA schedule")
            previous = last
        if journey.exit:
            exit_walk = journey.exit
            st.write(f"Allow {duration(exit_walk.station_minutes)} to reach {exit_walk.door}, "
                     f"then walk {duration(exit_walk.street_minutes)} to {area.meeting_point}.")


def show_results(meetup, network, deadline):
    places = {place.area: place for place in PLACES}
    start = service_day_start(deadline.date())

    def clock(minutes):
        instant = datetime.fromtimestamp(start + int(minutes * 60), NYC)
        stamp = instant.strftime("%I:%M:%S %p" if instant.second else "%I:%M %p").lstrip("0")
        return f"{instant:%b %d}, {stamp}" if instant.date() != deadline.date() else stamp

    if not meetup.results:
        st.info("No meeting place is reachable by everyone in time. Try a later meetup.")
    for index, result in enumerate(meetup.results):
        place = places[result.area.name]
        if result.extra_over_benchmark and not meetup.results[index - 1].extra_over_benchmark:
            st.markdown("### More places within reach")
            st.caption("These options keep the gap between friends within the target and take longer for the group.")
        with st.container(border=True):
            st.subheader(place.area)
            st.write(f"**{'First pick' if index == 0 else 'Alternative'}** · {place.borough} · Meet at **{place.name}**.")
            lat, lon = place.point
            st.markdown(f"{place.nearby} · [Meeting point on the map](https://www.openstreetmap.org/?mlat={lat}&mlon={lon}#map=18/{lat}/{lon})")
            if len(result.trips) > 1:
                longest = ", ".join(t.name for t in result.trips if t.commitment_minutes == result.longest_commitment)
                st.write(f"Longest commitment · {longest}, **{duration(result.longest_commitment)}**. "
                         f"Gap between friends · **{duration(result.gap_minutes)}**.")
                if result.extra_over_benchmark:
                    st.caption(f"Compared with the quickest group option, the longest commitment here "
                               f"increases by {duration(result.extra_over_benchmark)}.")
                if not result.meets_target:
                    st.caption(f"This gap exceeds the {result.target_gap_minutes}-minute target.")
            rows = []
            for trip, baseline in zip(result.trips, meetup.results[0].trips):
                journey = trip.journey
                modes = [train_name(network, train) for train, _ in groupby(journey.legs, key=lambda leg: leg.trip_id)]
                row = {"Friend": trip.name, "Route": " → ".join(modes) or "Walk", "Leave": clock(journey.leave_at),
                       "Arrive": clock(journey.arrive_at), "Travel": duration(trip.travel_minutes),
                       "Early": duration(trip.early_minutes), "Commitment": duration(trip.commitment_minutes)}
                if index:
                    delta = trip.commitment_minutes - baseline.commitment_minutes
                    row["vs. first pick"] = ("+" if delta > 0 else "−" if delta < 0 else "") + duration(abs(delta))
                rows.append(row)
            st.dataframe(rows, hide_index=True)
            for trip in result.trips:
                show_directions(trip, result.area, network, clock, meetup.updated_runs)


def main():
    st.set_page_config(page_title="FairMeet", page_icon="🚇")
    st.title("FairMeet")
    now = datetime.now(NYC)
    suggested = datetime.fromtimestamp(now.timestamp() + 90 * 60, NYC)
    inputs = st.empty()
    with inputs.container():
        st.write("Find a place to meet in New York City from up to three starting addresses.")
        completed = st.session_state.get("completed", 0)
        with st.form(f"meetup-{completed}"):
            addresses = [
                address_field(label, key=f"address-{completed}-{number}")
                for number, label in enumerate(("Friend 1 address", "Friend 2 address (optional)",
                                                "Friend 3 address (optional)"), 1)
            ]
            date_col, time_col = st.columns(2)
            day = date_col.date_input("Meetup date", suggested.date(), min_value=now.date(),
                                      max_value=now.date() + timedelta(days=1))
            by = time_col.time_input("Meet by (New York time)", suggested.time().replace(second=0, microsecond=0))
            submit = st.form_submit_button("Find meeting places", type="primary")
        st.caption("NYC GeoSearch suggests addresses as you type. The walking service receives coordinates when you submit. "
                   "FairMeet keeps starting locations only for this request.")
    if not submit:
        return
    if not any(address.strip() for address in addresses):
        st.error("Enter at least one starting address.")
        return
    deadline = datetime.combine(day, by, NYC)
    if datetime.fromtimestamp(deadline.timestamp(), NYC) != deadline:
        st.error("Choose a time that exists on this date in New York.")
        return
    if deadline.timestamp() <= now.timestamp():
        st.error("Choose a meetup time later than now.")
        return
    try:
        with st.spinner("Checking walking routes, train times, and meeting places…"):
            refreshed = ensure_schedule(SUBWAY_FEED)
            network = city_schedule(day, day > now.date() or now.hour < 4, SUBWAY_FEED.stat().st_mtime_ns)
            meetup = address_meetup(addresses, deadline, network)
    except (OSError, BadZipFile, ValueError) as error:
        st.error(str(error))
        return

    inputs.empty()
    st.session_state.completed = st.session_state.get("completed", 0) + 1
    st.write(f"**Meet by {deadline:%a, %b %d at %I:%M %p %Z}**")
    if meetup.fresh_feeds:
        count = len(meetup.updated_runs)
        st.caption(f"MTA checked at {meetup.checked:%I:%M %p %Z} · {meetup.fresh_feeds} of {meetup.total_feeds} feeds fresh · "
                   f"{count} updated {'run' if count == 1 else 'runs'}. Other trips use the published schedule.")
    else:
        st.caption(f"MTA checked at {meetup.checked:%I:%M %p %Z} · Live predictions unavailable. Showing scheduled trips.")
    if not refreshed:
        st.caption("The scheduled timetable could not be refreshed. Using the last downloaded copy.")
    show_results(meetup, network, deadline)
    st.caption("Commitment includes travel and time spent waiting at the meeting point. "
               "Station walking times are estimates. Ferries follow the NYC DOT schedule. "
               "Street walks by Valhalla · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)")
    st.button("Plan another meetup")


if __name__ == "__main__":
    main()
