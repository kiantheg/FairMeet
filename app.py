"""FairMeet's address-to-meetup form. Run with streamlit run app.py."""

from datetime import datetime, timedelta
from heapq import nsmallest
from html import escape
from itertools import groupby
from pathlib import Path
from urllib.parse import urlencode, urlsplit
from zipfile import BadZipFile
from zoneinfo import ZoneInfo

import streamlit as st

from address_input import address_field
from city_walks import _km
from citywide_meetup import address_meetup
from citywide_transit import load_subway_network
from route_map import show_city_map, show_route_map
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


def venue_info(venue):
    """Attribute venue data at the point of display, including missing ratings."""
    def link(url, label):
        if not url or urlsplit(url).scheme not in ("https", "http"):
            return label
        return f'<a href="{escape(url, quote=True)}" target="_blank" rel="noopener noreferrer">{label}</a>'

    lines = []
    if venue.source == "Yelp":
        logo = link(venue.url, '<img src="app/static/yelp/logo.png" height="24" alt="Yelp">')
        rating = "Customer rating unavailable"
        if venue.rating is not None:
            steps = min(10, max(0, int(venue.rating * 2 + .5)))
            rating = link(venue.url, f'<img src="app/static/yelp/rating-{steps}.png" height="16" alt="">'
                                     f'<b>{venue.rating:g}/5</b>')
        count = f'{venue.review_count:,} reviews' if venue.review_count is not None else 'Read reviews'
        lines.append(f'{logo} {rating} · {link(venue.url, count)}')
    if venue.source == "NYC Health":
        query = urlencode({"api": 1, "query": f"{venue.name}, {venue.address}, New York"})
        google = link(f"https://www.google.com/maps/search/?{query}", "Check Google Maps reviews")
        lines.append(f'Customer rating unavailable · {link(venue.url, "NYC Health")} · {google}')
    if venue.source == "Foursquare" or venue.foursquare_url:
        rating = ("Customer rating unavailable" if venue.foursquare_rating is None else
                  f"{venue.foursquare_rating:g}/10")
        count = f" · {venue.foursquare_count:,} ratings" if venue.foursquare_count is not None else ""
        lines.append(f'{link(venue.foursquare_url or venue.url, "Foursquare")} · {rating}{count}')
    credit = "".join(f'<div class="fm-rating">{line}</div>' for line in lines)
    address = venue.address
    if venue.borough and venue.borough.casefold() not in address.casefold():
        address = f"{address} · {venue.borough}" if address else venue.borough
    address = escape(address)
    return f'<h3>{escape(venue.name)}</h3><p class="fm-address">{address}</p>{credit}'


def select_venue(venue_id):
    st.session_state.selected_venue = venue_id
    st.session_state.pop("private_view", None)


def new_meetup():
    for key in ("saved_meetup", "selected_venue", "private_view"):
        st.session_state.pop(key, None)


def show_trips(result, first_pick, network, deadline, updated_runs):
    start = service_day_start(deadline.date())

    def clock(minutes):
        instant = datetime.fromtimestamp(start + int(minutes * 60), NYC)
        stamp = instant.strftime("%I:%M:%S %p" if instant.second else "%I:%M %p").lstrip("0")
        return f"{instant:%b %d}, {stamp}" if instant.date() != deadline.date() else stamp

    st.subheader("Each friend’s trip", anchor=False)
    if len(result.trips) > 1:
        longest = ", ".join(t.name for t in result.trips if t.commitment_minutes == result.longest_commitment)
        if result.gap_minutes:
            st.write(f"Longest commitment · {longest}, **{duration(result.longest_commitment)}**. "
                     f"That’s **{duration(result.gap_minutes)}** longer than the shortest.")
        else:
            st.write(f"Everyone commits **{duration(result.longest_commitment)}**.")
        if not result.meets_target:
            st.caption(f"This exceeds the group’s {result.target_gap_minutes}-minute target gap.")
    rows = []
    for trip, baseline in zip(result.trips, first_pick.trips):
        journey = trip.journey
        modes = [train_name(network, train) for train, _ in groupby(journey.legs, key=lambda leg: leg.trip_id)]
        row = {"Friend": trip.name, "Route": " → ".join(modes) or "Walk", "Leave": clock(journey.leave_at),
               "Arrive": clock(journey.arrive_at), "Travel": duration(trip.travel_minutes),
               "Early": duration(trip.early_minutes), "Commitment": duration(trip.commitment_minutes)}
        if first_pick is not result:
            delta = trip.commitment_minutes - baseline.commitment_minutes
            row["vs. first pick"] = ("+" if delta > 0 else "−" if delta < 0 else "") + duration(abs(delta))
        rows.append(row)
    st.dataframe(rows, hide_index=True)
    st.caption("Commitment includes traveling and arriving early. All times are local to New York.")
    for trip in result.trips:
        show_directions(trip, result.area, network, clock, updated_runs)


def show_results(meetup, network, deadline, refreshed):
    heading, actions = st.columns((4, 1), vertical_alignment="center")
    with heading:
        st.html(f'<div class="fm-hero"><h1>Your meetup options.</h1>'
                f'<p>Meet by {deadline:%A, %B} {deadline.day} at {deadline.strftime("%I:%M %p %Z").lstrip("0")}.</p></div>')
    actions.button("Plan another meetup", on_click=new_meetup)
    if meetup.fresh_feeds:
        count = len(meetup.updated_runs)
        st.caption(f"MTA checked at {meetup.checked:%I:%M %p %Z} · {meetup.fresh_feeds} of {meetup.total_feeds} feeds fresh · "
                   f"{count} updated {'run' if count == 1 else 'runs'}. Other trips use the published schedule.")
    else:
        st.caption(f"MTA checked at {meetup.checked:%I:%M %p %Z} · Live predictions unavailable. Showing scheduled trips.")
    if not refreshed:
        st.caption("The timetable could not be refreshed. Using the last downloaded copy.")
    if not meetup.results:
        if meetup.routed_count:
            st.info("No meeting place is reachable by everyone in time. Try a later meetup or another type of place.")
        else:
            st.info("The venue search returned no places. Try another type of place or meetup time.")
        if meetup.notice:
            st.caption(meetup.notice)
        st.html('<h2 class="fm-panel-title" id="meetup-map">City map</h2>')
        show_city_map()
        return

    choices, map_panel = st.columns((.9, 1.6), gap="large")
    selected = st.session_state.get("selected_venue", meetup.results[0].area.name)
    recommendations = [meetup.venues[item.area.name] for item in meetup.results]
    with choices:
        st.html('<p class="fm-section">Meeting places</p>')
        for index, (result, venue) in enumerate(zip(meetup.results, recommendations)):
            active = venue.id == selected
            with st.container(key="venue-card-active" if active else f"venue-card-{index}"):
                rank = "First pick" if index == 0 else "Longer alternative" if result.extra_over_benchmark else "Alternative"
                st.html(f'<div class="fm-venue"><span class="fm-kind">{rank} · {escape(venue.kind)}</span>'
                        f'{venue_info(venue)}</div>')
                if venue.open_at_meetup:
                    st.caption("Listed as open at your meetup time")
                if len(result.trips) == 1:
                    st.write(f"**{duration(result.longest_commitment)}** commitment")
                else:
                    st.write(f"**{duration(result.longest_commitment)}** longest trip commitment · "
                             f"**{duration(result.gap_minutes)}** gap")
                if result.extra_over_benchmark:
                    st.caption(f"{duration(result.extra_over_benchmark)} more than the quickest group option.")
                st.button("Showing on map" if active else "View on map", key=f"pick-{venue.id}", disabled=active,
                          on_click=select_venue, args=(venue.id,))
        st.caption(f"{meetup.source} returned {len(meetup.venues):,} "
                   f"{'place' if len(meetup.venues) == 1 else 'places'}. "
                   f"Compared {meetup.routed_count} door to door.")
        if any(v.foursquare_url or v.source == "Foursquare" for v in meetup.venues.values()):
            st.caption("[Powered by Foursquare](https://foursquare.com/)")
        if meetup.notice:
            st.caption(meetup.notice)
        if meetup.source == "NYC Health":
            with st.expander("About customer ratings"):
                st.write("NYC Health lists public restaurant records. You can check Google Maps reviews "
                         "for each listing. FairMeet can also show ratings when launched with "
                         "`YELP_API_KEY` or `FOURSQUARE_API_KEY`.")

    result = next(item for item in meetup.results if item.area.name == selected)
    meeting = meetup.venues[selected]
    local = nsmallest(36, ((distance, venue) for venue in meetup.venues.values()
                           if venue.id != selected and (distance := _km(meeting.point, venue.point)) <= 1),
                      key=lambda item: (item[0], item[1].name))
    nearby = [venue for _, venue in local]
    with map_panel:
        with st.container(key="map-panel"):
            st.html(f'<p class="fm-section">Route map</p><h2 class="fm-panel-title" id="meetup-map">{escape(meeting.name)}</h2>')
            view = st.selectbox("Map view", ["Group map", *(t.name for t in result.trips)], key="private_view",
                                format_func=lambda name: name if name == "Group map" else f"{name} · private route")
            private = view if view != "Group map" else None
            show_route_map(network, result, meeting, nearby, recommendations=recommendations, private_rider=private,
                           origins={private: meetup.origins[private]} if private else None)
            st.caption("Showing this friend’s starting location." if private else
                       "Starting locations are hidden. Select a friend for their private route.")

    details, neighborhood = st.columns((1.6, 1), gap="large")
    with details:
        show_trips(result, meetup.results[0], network, deadline, meetup.updated_runs)
    with neighborhood:
        st.subheader("Around the meeting point", anchor=False)
        if local:
            for distance, venue in local[:4]:
                st.html(f'<div class="fm-venue fm-nearby"><span class="fm-kind">{escape(venue.kind)} · '
                        f'{round(distance * 100) * 10:,} m away</span>{venue_info(venue)}</div>')
            st.caption(f"The map includes the nearest {len(local)} other "
                       f"{'place' if len(local) == 1 else 'places'} within 1 km. Distances are straight-line estimates.")
        else:
            st.caption("The search returned no other venues within 1 km of this spot.")
    st.caption("Station walking times are estimates. Ferries follow the NYC DOT schedule. "
               "Street walks by Valhalla · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)")


def main():
    st.set_page_config(page_title="FairMeet | NYC meetup planner", page_icon=":material/commute:", layout="wide")
    st.html(Path(__file__).with_name("static") / "fairmeet.css")
    st.html('<header class="fm-masthead"><div class="fm-brand"><span class="fm-mark" aria-hidden="true"></span>'
            'FairMeet</div><nav><a href="#meetup-map">View map ↓</a><span class="fm-region">New York City</span></nav></header>')
    if "saved_meetup" in st.session_state:
        show_results(*st.session_state.saved_meetup)
        return

    st.html('<div class="fm-hero"><h1>Where should we meet?</h1>'
            '<p>Find food or coffee that everyone can reach, from up to three starting addresses.</p></div>')
    now = datetime.now(NYC)
    suggested = datetime.fromtimestamp(now.timestamp() + 90 * 60, NYC)
    form_panel, map_panel = st.columns((.9, 1.6), gap="large")
    with form_panel:
        completed = st.session_state.get("completed", 0)
        with st.form(f"meetup-{completed}"):
            st.html('<h2 class="fm-panel-title">Plan a meetup</h2>')
            addresses = [
                address_field(label, key=f"address-{completed}-{number}")
                for number, label in enumerate(("Friend 1 address", "Friend 2 address (optional)",
                                                "Friend 3 address (optional)"), 1)
            ]
            date_col, time_col = st.columns(2)
            day = date_col.date_input("Meetup date", suggested.date(), min_value=now.date(),
                                      max_value=now.date() + timedelta(days=1))
            by = time_col.time_input("Meet by (NY time)", suggested.time().replace(second=0, microsecond=0),
                                     format="12h")
            kind = st.segmented_control("Look for", ("All", "Coffee", "Food"), default="All",
                                        format_func=lambda k: "Food & coffee" if k == "All" else k,
                                        selection_mode="single")
            submit = st.form_submit_button("Find meeting places", type="primary", width="stretch")
        st.caption("NYC GeoSearch suggests addresses as you type. Walking routes use your coordinates. "
                   "Starting locations stay private in your meetup results.")
    with map_panel, st.container(key="map-panel"):
        st.html('<h2 class="fm-panel-title" id="meetup-map">City map</h2>')
        show_city_map()
        st.html('<p class="fm-note fm-key">Explore the city. Your routes and nearby venues will appear here.</p>')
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
        with st.spinner("Finding venues and checking walking routes and MTA predictions…"):
            refreshed = ensure_schedule(SUBWAY_FEED)
            network = city_schedule(day, day > now.date() or now.hour < 4, SUBWAY_FEED.stat().st_mtime_ns)
            meetup = address_meetup(addresses, deadline, network, kind=kind or "All")
    except (OSError, BadZipFile, ValueError) as error:
        st.error(str(error))
        return
    # Keep the submission only in this browser session as the map selection changes.
    st.session_state.saved_meetup = (meetup, network, deadline, refreshed)
    st.session_state.completed = completed + 1
    st.rerun()


if __name__ == "__main__":
    main()
