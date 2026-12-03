# FairMeet

Enter up to three NYC starting addresses, choose a meetup time and pick food or coffee. FairMeet searches for businesses, calculates each friend’s door-to-door trip to the venue, and recommends up to three places. Use the map to compare the routes and explore other places nearby.

## Run the app

Use Python 3.10 or newer.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Start typing a street address in any friend’s field. After three characters, NYC GeoSearch suggests matches with their borough and ZIP. Click or tap a match, use the arrow keys and Enter, or type the full address yourself. Choose a time today or tomorrow and leave unused fields blank. The first meetup search downloads the MTA subway timetable.

For a cross-harbor example, try **35 Hyatt St, Staten Island** and **33 E 17th St, Manhattan** with two hours to meet.

## Live venues and ratings

The app runs without an API key. It downloads the NYC Health restaurant directory for all five boroughs, reconciles inspections and closures, and refreshes its public copy in memory hourly. These records include business locations and cuisine. Opening hours and customer ratings are unknown for this source. [NYC Health restaurant data](https://data.cityofnewyork.us/d/43nn-pn8j)

To see ratings inside the app, set either or both environment variables in the shell that launches Streamlit, then restart the app. Keys stay on the server.

| Environment variable | Adds |
| --- | --- |
| `YELP_API_KEY` | Yelp stars out of five, review counts, business links, and a search for places open at the meetup time. [Yelp Places Search](https://docs.developer.yelp.com/reference/v3_business_search) |
| `FOURSQUARE_API_KEY` | Foursquare scores out of ten and rating counts. These fields require Places Premium access. [Foursquare Places response fields](https://docs.foursquare.com/fsq-developers-places/reference/response-fields) |

Configured providers search coarse geographic cells around the group. Matching businesses can show both sources with their original scales. If a provider is unavailable, the results identify the source that supplied the listings.

## How a place wins

For large searches, FairMeet estimates trips across the venue list using scheduled trains, nearby stops and approximate street walks. It picks up to 48 individual businesses for detailed routing, allowing several blocks to compete when many listings share an address. The selected venues get pedestrian-network walking times and a fresh MTA check. The limit is a routing budget, so results can miss a better venue outside the sample.

For a group, the smallest longest commitment among the fully routed choices sets the benchmark. Venues within five minutes of that benchmark compete on the gap between friends. In the same two-minute gap band, the higher venue rating wins, then the larger count from that source. For this comparison FairMeet uses Yelp when available, otherwise half the Foursquare score. Both originals remain visible when a venue has ratings from both services. Solo trips use two-minute bands relative to the shortest trip. Unrated choices are ordered by their actual times. Commitment includes both travel and the time between arriving early and meeting up.

When fewer than three options make the shortlist, the app can show a longer alternative with a gap of at most 15 minutes. It labels the additional commitment and shows what each friend gains or loses. If every reachable place exceeds the target gap, it shows the best available choice.

## Reading the map

The group map shows the meeting venue, nearby businesses and the public portion of each trip. Choose **Nearby** to zoom to the businesses or select a friend’s **private route** to include their walk from their start. Subway and ferry lines follow the trip’s published shape when available. Walking lines follow Valhalla’s pedestrian network. The map labels schematic connections when a shape is missing. [MTA developer data](https://www.mta.info/developers) · [NYC Open Data](https://opendata.cityofnewyork.us/) · [OpenStreetMap](https://www.openstreetmap.org/copyright)

## How trips are calculated

- **Addresses and walking.** NYC Planning geocodes the address. Valhalla estimates walking times along the pedestrian network. Each address and meeting point is matched to doors of four nearby stations, expanding to twelve if none is reachable on foot. The planner also checks direct walks for places within 10 km straight-line distance. NYC GeoSearch receives the address, and Valhalla receives the walking endpoints. FairMeet retains exact origins only for the active meetup in memory. Shared walking caches contain public station exits and venues. [NYC GeoSearch](https://geosearch.planninglabs.nyc/docs/) · [Valhalla walking matrices](https://valhalla.github.io/valhalla/api/matrix/) · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- **Rail and station access.** Routes use the full MTA subway and Staten Island Railway timetable, including overnight service. Train changes use the schedule's directed transfer links. The MTA entrance inventory identifies station and entry/exit permissions. Interior walking times and platform access at doors without published directional detail are estimates. [MTA schedules and developer data](https://www.mta.info/developers) · [MTA station entrances and exits](https://data.ny.gov/d/i9wp-a4ja)
- **Live trains.** Each submission checks the MTA feeds once for the whole group after walking times are ready. Matched changes can alter a boarding, transfer, or recommendation. Fresh feeds, applied updates, and scheduled fallback are labeled. Coverage includes explicit cancellations and skipped stops. Added trains without a scheduled match and implicit cancellations from replacement periods remain outside the live model. [MTA real-time feeds](https://api.mta.info/) · [MTA subway GTFS Realtime reference](https://www.mta.info/document/134521)
- **Crossing the harbor.** The Staten Island Ferry connects St. George and Whitehall using NYC DOT's published service calendar. Boarding and transfer allowances are estimates. Ferry disruptions and bus routes are outside current coverage. [NYC DOT ferry schedule](https://www.nyc.gov/html/dot/html/ferrybus/siferryschedule.shtml) · [Ferry timetable download](https://data.cityofnewyork.us/download/b57i-ri22/application/x-zip-compressed)

## Maintenance

The app refreshes the subway schedule hourly on demand and can reuse the last complete copy during a download outage. The bundled ferry feed includes its own service calendar. Replace `data/staten-island-ferry.zip` with the NYC DOT download to update it. Set `FAIRMEET_VALHALLA_URL` to use your own Valhalla instance.

Run the offline regression suite with `.venv/bin/python -m unittest discover -s tests -v`.
