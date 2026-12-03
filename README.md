# FairMeet

Enter one to three NYC starting addresses and a New York meetup time. FairMeet compares door-to-door trips to 30 food and coffee areas across all five boroughs. Each suggestion includes a specific meeting point, nearby places to eat or drink, and each friend's latest departure, arrival, and directions.

## Run the app

Use Python 3.10 or newer.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Open the local URL printed by Streamlit. Start typing a street address in any friend’s field. After three characters, NYC GeoSearch suggests matches with their borough and ZIP. Click or tap a match, use the arrow keys and Enter, or type the full address yourself. Choose a time today or tomorrow and leave unused fields blank. The first meetup search downloads the MTA subway timetable.

For a cross-harbor example, try **35 Hyatt St, Staten Island** and **33 E 17th St, Manhattan** with two hours to meet.

## How a place wins

For a solo search, the app shows the three shortest reachable options. For a group, it calculates the longest commitment at each place. Among places within five minutes of the best such time, the smaller gap between friends wins. Commitment includes both travel and waiting for the meetup after arriving early.

When fewer than three options make the shortlist, the app can show a longer alternative with a gap of at most 15 minutes. It labels the additional commitment and shows what each friend gains or loses. If every reachable place exceeds the target gap, it shows the best available choice.

## How trips are calculated

- **Addresses and walking.** NYC Planning geocodes the address. Valhalla estimates walking times along the pedestrian network. Each address and meeting point is matched to doors of four nearby stations, expanding to twelve if none is reachable on foot. The planner also checks direct walks for places within 10 km straight-line distance. FairMeet keeps private inputs and their walking responses in memory. The bundled walking times cover only public exits and public destinations. [NYC GeoSearch](https://geosearch.planninglabs.nyc/docs/) · [Valhalla walking matrices](https://valhalla.github.io/valhalla/api/matrix/) · [© OpenStreetMap contributors](https://www.openstreetmap.org/copyright)
- **Rail and station access.** Routes use the full MTA subway and Staten Island Railway timetable, including overnight service. Train changes use the schedule's directed transfer links. The MTA entrance inventory identifies station and entry/exit permissions. Interior walking times and platform access at doors without published directional detail are estimates. [MTA schedules and developer data](https://www.mta.info/developers) · [MTA station entrances and exits](https://data.ny.gov/d/i9wp-a4ja)
- **Live trains.** Each submission checks the MTA feeds once for the whole group after walking times are ready. Matched changes can alter a boarding, transfer, or recommendation. Fresh feeds, applied updates, and scheduled fallback are labeled. Coverage includes explicit cancellations and skipped stops. Added trains without a scheduled match and implicit cancellations from replacement periods remain outside the live model. [MTA real-time feeds](https://api.mta.info/) · [MTA subway GTFS Realtime reference](https://www.mta.info/document/134521)
- **Crossing the harbor.** The Staten Island Ferry connects St. George and Whitehall using NYC DOT's published service calendar. Boarding and transfer allowances are estimates. Ferry disruptions and bus routes are outside current coverage. [NYC DOT ferry schedule](https://www.nyc.gov/html/dot/html/ferrybus/siferryschedule.shtml) · [Ferry timetable download](https://data.cityofnewyork.us/download/b57i-ri22/application/x-zip-compressed)

## Maintenance

The app refreshes the subway schedule hourly on demand and can reuse the last complete copy during a download outage. The bundled ferry feed includes its own service calendar. Replace `data/staten-island-ferry.zip` with the NYC DOT download to update it. Locations and venue sources live in `places.py`. Run `.venv/bin/python -m city_walks` to refresh the public exit walks after editing the catalog. Set `FAIRMEET_VALHALLA_URL` to use your own Valhalla instance.

Run the offline regression suite with `.venv/bin/python -m unittest discover -s tests -v`.
