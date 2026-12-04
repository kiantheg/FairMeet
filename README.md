# FairMeet

Enter up to three NYC starting addresses and a meetup time. FairMeet recommends up to three neighborhoods based on how long it takes each friend to reach the same public meeting point. Select an area to see everyone’s route and browse food and coffee nearby.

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

The area comparison and rider directions appear as soon as ranking finishes. Nearby listings load automatically around each recommended public meeting point and include businesses within 1 km straight-line distance. Matching businesses can show scores from both services on their original scales. Areas without rated results use nearby NYC Health listings when available. A venue service outage leaves the routes available.

## How an area wins

The included catalog covers 287 named areas across the five boroughs. Each has a street-level meeting point, either a WalkNYC wayfinding sign or an addressed public bench near a NYC Planning neighborhood label. A preliminary estimate uses scheduled trains and approximate walks to shortlist up to 48 areas. For these it calculates pedestrian-network walking times and checks current MTA predictions. The shortlist limits the time spent on detailed routes, so a better area outside it is possible.

During a search the form shows which step is running and how many meeting points have had their station exits checked. FairMeet groups public exit walks within the public walking service’s 100-pair request limit. Overlapping searches reuse those walks while the app is running. Each submission calculates the private starting walks and checks the MTA feeds again.

For a group, the smallest longest commitment among the fully routed areas sets the benchmark. Among areas within five minutes of it, the smallest gap between friends wins. Equal gaps favor the shorter longest commitment. For a solo rider, the three shortest trips win. Commitment includes travel and the time between arriving early and meeting up. Restaurant ratings appear in the venue browser and do not affect the group’s travel times.

When fewer than three options make the shortlist, the app can show a longer alternative with a gap of at most 15 minutes. It labels the additional commitment and shows what each friend gains or loses. If every reachable place exceeds the target gap, it shows the best available choice.

## Following a trip

Open a friend’s **Directions** card to see when to leave, which station entrance to use, which train to board and where to get off. The card flags transfers with no time to spare. Expand it to see the time between services and the allowance for changing platforms. Train legs indicate whether they use an MTA update or the published schedule. The card shows travel time, early arrival and the full commitment separately.

The group map shows the public meeting point, nearby businesses and the public portion of each trip. Tap a numbered boarding or transfer marker to see the rider, line and direction. Choose **Nearby** to zoom to the businesses or select a friend’s **private route** to include their walk from their start. Subway and ferry lines follow the trip’s published shape when available. Walking lines follow Valhalla’s pedestrian network. The map labels schematic connections when a shape is missing. [MTA developer data](https://www.mta.info/developers) · [NYC Open Data](https://opendata.cityofnewyork.us/) · [OpenStreetMap](https://www.openstreetmap.org/copyright)

Choose **Check walk** under a restaurant or café to see the walking route from the public meeting point, turn-by-turn directions when available and an estimated arrival if everyone leaves together at the meetup time. Check a second place to compare the walks. **Show this route** switches the map between them. The browser keeps the two most recently checked places for the selected area.

## How trips are calculated

- **Addresses and walking.** NYC Planning geocodes the address. Valhalla estimates walking times along the pedestrian network. Each address and meeting point is matched to doors of four nearby stations, expanding to twelve if none is reachable on foot. The planner also checks direct walks for places within 10 km straight-line distance. NYC GeoSearch receives the address, and Valhalla receives the walking endpoints. FairMeet retains exact origins only for the active meetup in memory. Shared walking caches contain only public station exits, meeting points and venues. [NYC GeoSearch](https://geosearch.planninglabs.nyc/docs/) · [Valhalla walking matrices](https://valhalla.github.io/valhalla/api/matrix/) · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- **Rail and station access.** Routes use the full MTA subway and Staten Island Railway timetable, including overnight service. Train changes use the schedule's directed transfer links. The MTA entrance inventory identifies station and entry/exit permissions. Interior walking times and platform access at doors without published directional detail are estimates. [MTA schedules and developer data](https://www.mta.info/developers) · [MTA station entrances and exits](https://data.ny.gov/d/i9wp-a4ja)
- **Live trains.** Each submission checks the MTA feeds once for the whole group after walking times are ready. Matched changes can alter a boarding, transfer, or recommendation. Fresh feeds, applied updates, and scheduled fallback are labeled. Coverage includes explicit cancellations and skipped stops. Added trains without a scheduled match and implicit cancellations from replacement periods remain outside the live model. [MTA real-time feeds](https://api.mta.info/) · [MTA subway GTFS Realtime reference](https://www.mta.info/document/134521)
- **Crossing the harbor.** The Staten Island Ferry connects St. George and Whitehall using NYC DOT's published service calendar. Boarding and transfer allowances are estimates. Ferry disruptions and bus routes are outside current coverage. [NYC DOT ferry schedule](https://www.nyc.gov/html/dot/html/ferrybus/siferryschedule.shtml) · [Ferry timetable download](https://data.cityofnewyork.us/download/b57i-ri22/application/x-zip-compressed)

## Maintenance

Run `python3 scripts/build_meeting_areas.py` to rebuild the public meeting-point catalog from the NYC Planning labels and DOT site inventories. [Neighborhood labels](https://services5.arcgis.com/GfwWNkhOj9bNBqoJ/ArcGIS/rest/services/NBPlaceNames_Combined_Centroids/FeatureServer/0) · [WalkNYC signs](https://data.cityofnewyork.us/d/ns8x-qshd) · [DOT seating](https://data.cityofnewyork.us/d/esmy-s8q5)

The app refreshes the subway schedule hourly on demand and can reuse the last complete copy during a download outage. The bundled ferry feed includes its own service calendar. Replace `data/staten-island-ferry.zip` with the NYC DOT download to update it. Set `FAIRMEET_VALHALLA_URL` to use your own Valhalla instance.

Run the offline regression suite with `.venv/bin/python -m unittest discover -s tests -v`.
