"""Local FairMeet testing screen. Run with streamlit run app.py."""

from datetime import datetime, time, timedelta
from itertools import groupby
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

import streamlit as st

from citywide_meetup import plan_station_meetup
from citywide_transit import load_subway_network
from demo import direction_steps
from mta_group_demo import SAMPLE_DATE, SAMPLE_FEED, load_group_timetable
from mta_landmarks import NEARBY, PLATFORM_NAMES
from origin_walks import TYPED_DOOR_LINKS
from planner import plan_meetup
from realtime import feed_url, fetch_feed, unique_live_ids
from service_time import clock_time, duration
from subway_feed import SUBWAY_FEED
from typed_meetup import group_from_origins


NYC = ZoneInfo("America/New_York")
CITY_GROUP, CORRIDOR, CITY_TRIP = "Citywide meetup", "Door-to-door meetup", "Station trip"
FRIENDS = ("Friend 1", "Friend 2", "Friend 3")


@st.cache_resource(max_entries=1, show_spinner="Reading the MTA subway schedule…")
def city_schedule(path, service_date, modified_ns):
    # Replacing the downloaded ZIP invalidates the timetable for the same date.
    return load_subway_network(path, service_date)


@st.cache_resource(show_spinner=False)
def corridor_schedule():
    return load_group_timetable(SAMPLE_FEED, SAMPLE_DATE, door_links=TYPED_DOOR_LINKS)


def train_name(network, trip_id):
    line = network.route_names[network.trip_routes[trip_id]]
    towards = network.trip_headsigns.get(trip_id)
    return f"{line} toward {towards}" if towards else line


def show_areas(results, private_rider, paths, network):
    if not results:
        st.info("No meeting point has an on-time route for everyone.")
        return
    st.caption("Areas within five minutes of the best longest commitment are ranked by the gap between friends.")
    for index, result in enumerate(results):
        area = result.area
        with st.container(border=True):
            st.subheader(area.name)
            st.write(f"**{'First pick' if index == 0 else 'Alternative'}** · Meet at {area.meeting_point}.")
            st.write(NEARBY[area.name] + ".")
            longest = ", ".join(t.name for t in result.trips if t.commitment_minutes == result.longest_commitment)
            st.write(f"Longest commitment · **{duration(result.longest_commitment)}** ({longest}). "
                     f"Gap between friends · **{duration(result.gap_minutes)}**.")
            if not result.meets_target:
                st.caption(f"This exceeds the group’s {duration(result.target_gap_minutes)} target gap.")
            rows = []
            for trip, first in zip(result.trips, results[0].trips):
                row = {"Friend": trip.name, "Leave": clock_time(trip.journey.leave_at),
                       "Arrive": clock_time(trip.journey.arrive_at), "Travel": duration(trip.travel_minutes),
                       "Early": duration(trip.early_minutes), "Commitment": duration(trip.commitment_minutes),
                       "Route": "Subway" if trip.journey.legs else "Walk"}
                if index:
                    change = trip.commitment_minutes - first.commitment_minutes
                    row["Vs. first pick"] = ("+" if change > 0 else "−" if change < 0 else "") + duration(abs(change))
                rows.append(row)
            st.dataframe(rows, hide_index=True)
            if private_rider in FRIENDS:
                trip = next(t for t in result.trips if t.name == private_rider)
                journey = trip.journey
                endpoint = journey.entrance.door if journey.entrance else area.meeting_point
                exit_walk = paths.get(journey.exit.door, {}).get(area.meeting_point) if journey.exit else None
                labels = {leg.trip_id: train_name(network, leg.trip_id) for leg in journey.legs} if network else {}
                platforms = {s: f"{network.stop_names[s]} ({s})" for leg in journey.legs
                             for s in (leg.from_stop, leg.to_stop)} if network else PLATFORM_NAMES
                with st.expander(f"Personal directions for {trip.name}"):
                    for step in direction_steps(trip, area, platforms, paths.get(trip.name, {}).get(endpoint),
                                                exit_walk, train_names=labels):
                        st.text(step)


def live_clock(epoch_seconds):
    return datetime.fromtimestamp(epoch_seconds, NYC).strftime("%b %d, %H:%M:%S %Z")


def show_station_trip(network, journey, service_date, origins, live):
    if journey is None:
        st.info("No scheduled subway trip reaches that station by the selected time.")
        return
    if not journey.legs:
        if origins[0] == origins[1]:
            st.info("You are already at the destination station.")
        else:
            st.info(f"Walk {duration(journey.arrive_at - journey.leave_at)} along the transfer connection "
                    f"from {network.stations[origins[0]]} to {network.stations[origins[1]]}.")
        return
    st.subheader("Scheduled itinerary")
    st.write(f"Leave the platform at **{clock_time(journey.leave_at)}** and arrive at "
             f"**{clock_time(journey.arrive_at)}**.")
    if live:
        st.caption("MTA updates are checked on submission. The itinerary and transfers use scheduled times.")
    live_ids = unique_live_ids(network.trip_routes) if live else {}
    feeds = {}
    before = journey.legs[0].departs - journey.leave_at
    if before:
        st.write(f"Allow {duration(before)} to reach the boarding platform from {network.stations[origins[0]]}.")
    previous = None
    for trip_id, legs in groupby(journey.legs, key=lambda leg: leg.trip_id):
        run = list(legs)
        first, last = run[0], run[-1]
        if previous:
            st.caption(f"Transfer · {duration(first.departs - previous.arrives)} between scheduled trains.")
        with st.container(border=True):
            st.write(f"**{train_name(network, trip_id)}**")
            st.write(f"Board at {network.stop_names[first.from_stop]} ({first.from_stop}) · {clock_time(first.departs)}")
            st.write(f"Get off at {network.stop_names[last.to_stop]} ({last.to_stop}) · {clock_time(last.arrives)}")
            if live:
                route = network.trip_routes[trip_id]
                url = feed_url(route)
                if url not in feeds:
                    feeds[url] = fetch_feed(route)
                feed = feeds[url]
                if feed.timestamp:
                    st.caption("MTA feed timestamp · " + live_clock(feed.timestamp))
                for label, platform, departure in (("departure", first.from_stop, True), ("arrival", last.to_stop, False)):
                    update = feed.stop_update(route, trip_id, service_date, platform, departure=departure,
                                              live_trip_id=live_ids.get(trip_id))
                    value = live_clock(update.time) if update.status == "predicted" else {
                        "cancelled": "train cancelled", "skipped": "stop skipped", "unmatched": "no matching prediction",
                        "stale": "feed is stale", "unavailable": "feed unavailable", "unsupported": "no feed for this line",
                    }[update.status]
                    st.write(f"MTA {label} · {value}")
        previous = last
    after = journey.arrive_at - journey.legs[-1].arrives
    if after:
        st.write(f"Walk {duration(after)} to the destination platform at {network.stations[origins[1]]}.")


def main():
    st.set_page_config(page_title="FairMeet", page_icon="🚇")
    st.title("FairMeet")
    mode = st.radio("Plan a trip", [CITY_GROUP, CORRIDOR, CITY_TRIP], horizontal=True, label_visibility="collapsed")
    form_area = st.empty()
    network = None
    now = datetime.now(NYC)
    today = now.date()
    service_date = SAMPLE_DATE
    with form_area.container():
        if mode == CORRIDOR:
            st.caption(f"Manhattan 6 corridor · {SAMPLE_DATE:%B %d, %Y} schedule. Compare walking with the subway. "
                       "Address lookup can send text to NYC GeoSearch. Valhalla receives walking coordinates.")
        else:
            st.caption("Start on station platforms and ride to the meeting points, including the final exit walks."
                       if mode == CITY_GROUP else "Check a platform-to-platform subway itinerary.")
            if not SUBWAY_FEED.is_file():
                st.info("Download the MTA subway timetable once, then reload this page.")
                st.code("python3 -m subway_feed", language="bash")
                return
            service_date = st.date_input("Service date", today)
            try:
                network = city_schedule(SUBWAY_FEED, service_date, SUBWAY_FEED.stat().st_mtime_ns)
            except (OSError, ValueError, BadZipFile) as error:
                st.error(str(error))
                return
            station_labels = {
                sid: f"{name} · {' / '.join(network.route_names[r] for r in network.station_routes[sid])} ({sid})"
                for sid, name in network.stations.items() if network.station_routes.get(sid)
            }
            stations = sorted(station_labels, key=station_labels.get)
            if not stations:
                st.info("The loaded timetable has no subway service on that date.")
                return
        with st.form("trip"):
            if mode == CORRIDOR:
                origins = [st.text_input(friend + " starting place", value, autocomplete="off")
                           for friend, value in zip(FRIENDS, ("The Public Theater", "350 Fifth Avenue, Manhattan", "51 St Station"))]
            else:
                fields = FRIENDS if mode == CITY_GROUP else ("From", "To")
                defaults = ("701", "L08", "120") if mode == CITY_GROUP else ("L08", "631")
                origins = [st.selectbox(label, stations, format_func=station_labels.get,
                                        index=stations.index(sid) if sid in stations else 0)
                           for label, sid in zip(fields, defaults)]
            near_now = now + timedelta(minutes=30) if mode == CITY_TRIP and service_date == today else None
            meet_time = st.time_input("Arrive by (New York)" if mode == CITY_TRIP else "Meet by (New York)",
                                      time(near_now.hour, near_now.minute) if near_now else time(18, 30),
                                      key=f"deadline-{mode}-{service_date}")
            next_day = False
            if mode == CITY_TRIP:
                next_day = st.checkbox("Arrive on the following calendar day", value=bool(near_now and near_now.date() > today))
                available = service_date in (today, today - timedelta(days=1))
                live = st.checkbox("Check MTA predictions for this itinerary", disabled=not available)
                if not available:
                    st.caption("Live predictions are available for current service only.")
            else:
                private_rider = st.selectbox("Directions to include", ("Shared results only", *FRIENDS))
            submitted = st.form_submit_button("Find trip" if mode == CITY_TRIP else "Compare meeting areas", type="primary")
    if not submitted:
        return
    deadline = meet_time.hour * 60 + meet_time.minute + (1440 if next_day else 0)
    paths = {}
    with st.spinner("Finding scheduled trips…"):
        try:
            if mode == CORRIDOR:
                riders, areas, paths = group_from_origins(origins)
                results = plan_meetup(corridor_schedule(), riders, areas, meet_by=deadline)
            elif mode == CITY_GROUP:
                results = plan_station_meetup(network, origins, deadline)
            else:
                journey = network.arrive_by(*origins, deadline)
        except (OSError, ValueError, BadZipFile) as error:
            st.error(str(error))
            return
    form_area.empty()
    st.caption(f"{service_date:%b %d, %Y} · Arrive by {clock_time(deadline)} NYC · Scheduled subway service")
    if mode == CITY_TRIP:
        show_station_trip(network, journey, service_date, origins, live and available)
    else:
        show_areas(results, private_rider, paths, network)
        st.caption("Outdoor walking estimates by Valhalla · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)")
    st.button("Plan another trip")


if __name__ == "__main__":
    main()
