"""Local FairMeet testing screen. Run with streamlit run app.py."""

from collections import Counter
from datetime import datetime, time, timedelta
from functools import partial
from itertools import groupby
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

import streamlit as st

from citywide_meetup import station_meetup_options
from citywide_transit import load_subway_network
from directions import direction_steps
from gtfs import CORRIDOR_SAMPLE
from live_planning import apply_updates, scheduled_from
from mta_landmarks import NEARBY, PLATFORM_NAMES, SAMPLE_DATE, load_group_timetable
from origin_walks import TYPED_DOOR_LINKS
from planner import plan_meetup, rank_results
from realtime import collect_updates, service_day_start, service_minutes
from service_time import duration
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
    return load_group_timetable(CORRIDOR_SAMPLE, SAMPLE_DATE, door_links=TYPED_DOOR_LINKS)


def train_name(network, trip_id):
    line = network.route_names[network.trip_routes[trip_id]]
    towards = network.trip_headsigns.get(trip_id)
    return f"{line} toward {towards}" if towards else line


def signed_duration(change):
    return ("+" if change > 0 else "−" if change < 0 else "") + duration(abs(change))


def show_areas(results, private_rider, paths, network, clock, scheduled=None):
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
            old = scheduled.get(area.name) if scheduled is not None else None
            if scheduled is not None and old is None:
                st.write("The timetable alone had no on-time route here for all three friends.")
            rows = []
            for i, (trip, first) in enumerate(zip(result.trips, results[0].trips)):
                row = {"Friend": trip.name, "Leave": clock(trip.journey.leave_at),
                       "Arrive": clock(trip.journey.arrive_at), "Travel": duration(trip.travel_minutes),
                       "Early": duration(trip.early_minutes), "Commitment": duration(trip.commitment_minutes),
                       "Route": "Subway" if trip.journey.legs else "Walk"}
                if index:
                    row["Vs. first pick"] = signed_duration(trip.commitment_minutes - first.commitment_minutes)
                if old:
                    row["Commitment vs. schedule"] = signed_duration(trip.commitment_minutes - old.trips[i].commitment_minutes)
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
                                                exit_walk, train_names=labels, clock=clock):
                        st.text(step)


def local_service_clock(service_date, minutes):
    local = datetime.fromtimestamp(service_day_start(service_date) + int(minutes * 60), NYC)
    label = local.strftime("%I:%M:%S %p %Z" if local.second else "%I:%M %p %Z").lstrip("0")
    return label if local.date() == service_date else f"{local:%b %d} {label}"


def show_feed_status(batch, overlay, checked):
    counts = Counter(feed.status for feed in batch.feeds.values())
    coverage = ", ".join(f"{n} {status}" for status, n in sorted(counts.items()))
    stamps = [feed.timestamp for feed in batch.feeds.values() if feed.timestamp]
    st.caption(f"MTA feeds · {coverage or 'none available'} · checked {checked:%H:%M:%S %Z}.")
    if stamps:
        newest = datetime.fromtimestamp(max(stamps), NYC)
        age = max(0, int(checked.timestamp() - newest.timestamp()))
        st.caption(f"Latest MTA feed timestamp · {newest:%b %d, %H:%M:%S %Z} ({age}s before checking).")
    if overlay.ignored_timing:
        st.caption(f"{len(overlay.ignored_timing)} runs kept scheduled times because predictions were out of sequence.")
    if overlay.applied:
        st.caption(f"Updated {len(overlay.applied)} train runs across the network. Other trains use the timetable.")
    elif counts.get("fresh"):
        st.write("Using scheduled times. The fresh feeds supplied no applicable timetable changes for this service date.")
    else:
        st.write("Using scheduled times. No fresh MTA feed was available.")


def station_comparison(network, scheduled, updated, view, clock):
    if scheduled == updated:
        if updated:
            st.write("The scheduled itinerary still reaches the station by the deadline.")
        return
    if scheduled is None:
        st.write("The updates make an on-time trip possible.")
    else:
        lines = [network.route_names[network.trip_routes[run]] for run, _ in groupby(scheduled.legs, key=lambda c: c.trip_id)]
        st.write(f"The timetable recommended **{' → '.join(lines) or 'Walk'}**, leaving at {clock(scheduled.leave_at)} "
                 f"and arriving at {clock(scheduled.arrive_at)}.")
    explanations = dict.fromkeys(note for journey in (scheduled, updated) if journey for note in view.describe(journey, clock=clock))
    for note in explanations:
        st.write(note)


def group_comparison(scheduled, reachable, picks):
    previous = rank_results(scheduled)
    if not previous:
        if picks:
            st.write("The updates make an on-time meetup possible.")
        return
    first = previous[0]
    name = first.area.name
    if picks and picks[0].area.name == name:
        st.write(f"**{name}** remains the first pick. Its scheduled gap was {duration(first.gap_minutes)}.")
    else:
        st.write(f"The scheduled first pick was **{name}**, with a {duration(first.gap_minutes)} gap.")
        if name in reachable:
            revised = reachable[name]
            st.write(f"Its updated longest commitment is {duration(revised.longest_commitment)}, "
                     f"with a {duration(revised.gap_minutes)} gap.")
        else:
            st.write(f"At least one friend can no longer reach {name} by the deadline.")


def show_station_trip(network, journey, origins, clock, overlay=None, batch=None):
    if journey is None:
        st.info("No subway trip reaches that station by the selected time.")
        return
    if not journey.legs:
        if origins[0] == origins[1]:
            st.info("You are already at the destination station.")
        else:
            st.info(f"Walk {duration(journey.arrive_at - journey.leave_at)} along the transfer connection "
                    f"from {network.stations[origins[0]]} to {network.stations[origins[1]]}.")
        return
    st.subheader("Updated itinerary" if overlay and overlay.applied else "Scheduled itinerary")
    st.write(f"Leave the platform at **{clock(journey.leave_at)}** and arrive at **{clock(journey.arrive_at)}**.")
    before = journey.legs[0].departs - journey.leave_at
    if before:
        st.write(f"Allow {duration(before)} to reach the boarding platform from {network.stations[origins[0]]}.")
    previous = None
    for trip_id, legs in groupby(journey.legs, key=lambda leg: leg.trip_id):
        run = list(legs)
        first, last = run[0], run[-1]
        if previous:
            st.caption(f"Transfer · {duration(first.departs - previous.arrives)} between trains.")
        with st.container(border=True):
            st.write(f"**{train_name(network, trip_id)}**")
            change = batch.changes.get(trip_id) if batch else None
            if change and trip_id in overlay.ignored_timing:
                change = None
            for action, platform, when, event in (("Board", first.from_stop, first.departs, "departure"),
                                                  ("Get off", last.to_stop, last.arrives, "arrival")):
                source = ""
                if change:
                    stop = change.stops.get(platform)
                    scheduled = network.timetable.runs[trip_id]
                    visits = (scheduled[0].from_stop == platform) + sum(c.to_stop == platform for c in scheduled)
                    if visits == 1 and stop and (getattr(stop, event) is not None
                                                 or getattr(stop, event + "_delay") is not None):
                        source = " · MTA prediction"
                st.write(f"{action} at {network.stop_names[platform]} ({platform}) · {clock(when)}{source}")
            if overlay and overlay.applied:
                st.caption("MTA update applied to this train." if trip_id in overlay.applied else "Uses scheduled times.")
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
            live = False
            if mode != CORRIDOR:
                next_day = st.checkbox("Arrive on the following calendar day", value=bool(near_now and near_now.date() > today))
                available = service_date in (today, today - timedelta(days=1))
                live = st.checkbox("Replan with live MTA predictions", disabled=not available) and available
                if not available:
                    st.caption("Live predictions are available for current service only.")
            if mode != CITY_TRIP:
                private_rider = st.selectbox("Directions to include", ("Shared results only", *FRIENDS))
            submitted = st.form_submit_button("Find trip" if mode == CITY_TRIP else "Compare meeting areas", type="primary")
    if not submitted:
        return
    local_deadline = datetime.combine(service_date + timedelta(days=int(next_day)), meet_time, NYC)
    if datetime.fromtimestamp(local_deadline.timestamp(), NYC) != local_deadline:
        st.error("That local time does not occur when New York clocks move forward. Choose another time.")
        return
    deadline = service_minutes(local_deadline.timestamp(), service_date)
    clock = partial(local_service_clock, service_date)
    if live and local_deadline.timestamp() < now.timestamp():
        st.info("The selected deadline has passed. Choose a future deadline for a live trip.")
        return
    paths = {}
    batch = overlay = view = None
    scheduled_areas = None
    with st.spinner("Checking MTA updates and finding trips…" if live else "Finding scheduled trips…"):
        try:
            if live:
                batch = collect_updates(network.trip_routes, service_date)
                checked = datetime.now(NYC)
                earliest = service_minutes(checked.timestamp(), service_date)
                overlay = apply_updates(network, batch.changes, not_before=earliest)
                network = scheduled_from(network, earliest)
                view = overlay if overlay.applied else None
            if mode == CORRIDOR:
                riders, areas, paths = group_from_origins(origins)
                results = plan_meetup(corridor_schedule(), riders, areas, meet_by=deadline)
            elif mode == CITY_GROUP:
                reachable = station_meetup_options(network, origins, deadline)
                if view:
                    scheduled_areas = reachable
                    reachable = station_meetup_options(view.network, origins, deadline)
                results = rank_results(reachable)
            else:
                journey = network.arrive_by(*origins, deadline)
                if view:
                    scheduled_trip = journey
                    journey = view.network.arrive_by(*origins, deadline)
        except (OSError, ValueError, BadZipFile) as error:
            st.error(str(error))
            return
    form_area.empty()
    st.caption(f"{service_date:%b %d, %Y} service · Arrive by {clock(deadline)}")
    if batch is not None:
        show_feed_status(batch, overlay, checked)
    if mode == CITY_TRIP:
        if view:
            station_comparison(network, scheduled_trip, journey, view, clock)
        show_station_trip(network, journey, origins, clock, overlay, batch)
    else:
        if view:
            group_comparison(scheduled_areas, reachable, results)
        show_areas(results, private_rider, paths, network, clock, scheduled_areas)
        st.caption("Outdoor walking estimates by Valhalla · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)")
    st.button("Plan another trip")


if __name__ == "__main__":
    main()
