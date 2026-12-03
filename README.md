# FairMeet

FairMeet compares subway trips and walking times to help three friends choose a meetup area. The citywide planner can use current MTA train updates. Run the examples with Python 3.10 or newer.

## Try the citywide planner in a browser

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m subway_feed
.venv/bin/python -m streamlit run app.py --server.address 127.0.0.1
```

Open the local link printed by Streamlit. The download command refreshes the full MTA supplemented subway schedule in `data/subway.zip`. Run it again to pick up timetable changes. FairMeet reads trips for the selected New York service date. MTA updates the supplemented timetable hourly and includes many planned changes for the coming week. [MTA developer resources](https://www.mta.info/developers)

| Test screen | What you can try |
| --- | --- |
| Citywide meetup | Choose three starting stations and a meet-by time. Enable live updates to recalculate everyone’s trip to each public meeting point and see whether the recommended area changes. Each trip includes the modeled exit and final walk. |
| Station trip | Choose two stations and an arrival deadline. Enable live updates to see which train you can catch, how the itinerary compares with the schedule, and whether you can still arrive on time. |
| Door-to-door meetup | Enter three addresses, stations or landmarks near the Manhattan 6. This mode uses the bundled December 2 schedule and compares complete subway trips with direct street walks. |

The citywide search includes Staten Island Railway. Trips across disconnected rail networks need another mode, such as a ferry. The station chooser lists lines and GTFS IDs because some stations share names and some complexes have multiple boarding areas. The router uses the MTA’s directed transfer links and minimum times. When a published link connects distinct platforms with a zero minimum, FairMeet allows two minutes to walk between them. Actual station walking times vary.

**Try a transfer.** On December 3, 2026, with an arrival deadline of 6:30 p.m., the downloaded schedule let a rider leave Bedford Av in Brooklyn on the L at 6:13, arrive at Union Square at 6:19, board the 5 at 6:22:30, and reach the Grand Central–42 St platform at 6:26:30. A group meetup at the clock also needs time to exit and walk inside the terminal.

**Live planning.** On submission FairMeet checks the active MTA feed groups once, so all friends and candidate areas use the same updates. It matches updates to a scheduled line, run, service date and stop. A usable prediction can change a transfer, a skipped stop can rule out boarding or alighting there, and an explicit cancellation removes a train from the search. A matched terminal arrival can also show that a scheduled train has already finished its run. Trips without a usable update keep their scheduled times. An itinerary can therefore include both predicted and scheduled legs. The app checks the feeds again on the next submission. [MTA real-time feeds](https://api.mta.info/) · [MTA subway GTFS Realtime reference](https://www.mta.info/document/134521)

FairMeet handles explicit cancellations. A scheduled train omitted from an MTA replacement period remains eligible, and extra trains without a matching scheduled run are outside the search. Feed or train timestamps over one minute old fall back to the timetable. [MTA subway GTFS Realtime reference, pp. 2–5](https://www.mta.info/document/134521)

**Replay the transfer boundary.** In the offline test, the L must reach the junction by 6:19:30 to catch the 6:22:30 train after a three-minute transfer. At 6:21, the rider can still reach the destination platform on the following train. Reaching the Grand Central clock takes another six minutes, so the group planner selects an earlier departure for that rider and ranks Madison Square Park first. Run the replay with `.venv/bin/python -m unittest discover -s tests -p test_live_meetup.py -v`.

## Plan from three starting locations

```sh
python3 mta_group_demo.py --origins
```

Enter an NYC street address, station, or landmark for each friend, then a New York meetup time such as `18:30`. Try `The Public Theater`, `350 Fifth Avenue, Manhattan`, and `51 St Station`. Change the second entry and run again to see how it affects both meeting areas. Use `--rider 2` for that friend’s own entrance, platform, and exit details. The shared result labels the riders Friend 1, Friend 2, and Friend 3.

The bundled timetable covers **December 2, 2026** between Bleecker St and 68 St–Hunter College on the Manhattan 6/6X. For another service date, supply a subway GTFS archive with `--feed` and `--date`. FairMeet considers the two nearest modeled entrances in each direction within 1.5 km of each start. It requests sidewalk routes to those doors and compares the resulting subway trips with walking directly to each meeting point. Times inside stations and Grand Central are estimates.

Madison Square Park and Grand Central are the two meeting areas available today. The planner ranks the full catalog and shows up to three areas for any one meetup.

FairMeet resolves known corridor stations and landmarks locally. Other entries go to NYC Planning’s GeoSearch, and Valhalla receives coordinates to estimate walking routes. Private queries and per-person walking responses stay in memory within FairMeet. To use your own Valhalla instance, set `FAIRMEET_VALHALLA_URL` to its `/route` endpoint. [NYC GeoSearch](https://geosearch.planninglabs.nyc/docs/) · [Valhalla routing service](https://valhalla.github.io/valhalla/start/introduction/)

## Replay a three-friend meetup offline

```sh
python3 mta_group_demo.py
python3 mta_group_demo.py --rider Luis
```

The group run replays 13 saved Valhalla pedestrian routes. Five connect public starting landmarks to subway entrances, six are direct street walks to the two destinations, and two connect the 23 St exits to the park. Everyone heading to the park meets on the same footpath beside the Roscoe Conkling monument. At Grand Central, the direct street walks end at the E 42nd St entrance. FairMeet adds two minutes to reach the Main Concourse clock. [Park meeting point](https://www.openstreetmap.org/node/10179045535) · [Terminal entrance](https://www.openstreetmap.org/node/3842788780)

The group view shows travel time, early arrival, and total commitment for each friend. Add `--rider Maya`, `--rider Luis`, or `--rider Jo` for personal directions and a comparison of walking with the best subway trip to each area.

| 6:30 p.m. meeting point | Maya’s commitment | Luis’s | Jo’s | Gap |
| --- | ---: | ---: | ---: | ---: |
| Roscoe Conkling monument, Madison Square Park | 16m 01s | 12m 39s | 16m 06s | 3m 27s |
| Information booth clock, Grand Central | 20m 01s | 9m 12s | 12m 36s | 10m 49s |

Grand Central qualifies because its longest commitment is just 3m 55s above the park’s. The park ranks first because its gap is smaller. Luis’s mapped walk to the park takes 12m 39s, so he can leave the Morgan at 6:17:21. The best subway trip means leaving at 6:15:24. Maya takes the uptown 6 and Jo takes the downtown 6 to either area.

The snapshots record the public coordinates, source service and original responses. The group snapshot also identifies the source of each public pin. FairMeet rounds each street estimate up to the next whole second when needed. To refresh both snapshots, run `python3 -m samples.fetch_jo_walks` and `python3 -m samples.fetch_group_walks`. Both commands request only the fixed public points in this example. Routing data © OpenStreetMap contributors, available under the Open Database License. [Valhalla route API](https://valhalla.github.io/valhalla/api/route/api-reference/) · [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

### Trace Jo’s walk and train to Grand Central

```sh
python3 mta_group_demo.py --rider Jo --meet-by 18:31
```

For the December 2 schedule, the saved Valhalla routes put Jo **1m 36s** from the downtown stairs at Lexington and E 51st St, **3m 10s** from the elevator on E 52nd St, and **11m 53s** from Grand Central’s E 42nd St entrance on the outdoor route via Lexington. Each estimate starts on the Park Avenue sidewalk outside St. Bart’s. The subway doors use public MTA entrance and station records. [Park Avenue sidewalk](https://www.openstreetmap.org/way/1111970561) · [MTA entrance inventory](https://data.ny.gov/d/i9wp-a4ja) · [MTA station access](https://www.mta.info/accessibility/stations)

| Jo’s option for 6:31 p.m. | Leave the steps | Reach the Main Concourse clock |
| --- | ---: | ---: |
| Take the downtown 6 via the E 51st St stairs | 6:17:24 | 6:29:00 |
| Walk via Lexington Ave and E 42nd St | 6:17:07 | 6:31:00 |

The train lets Jo leave **17 seconds later**. That margin depends on walking and station estimates. The direct walk includes two minutes from the exterior door to the clock. The provider’s unconstrained route passed through the terminal underground on the way to the exterior door. To model an outdoor approach, the saved request passes through the sidewalk at Lexington and E 42nd St before entering the terminal. Other terminal entrances could give Jo a different result. [Surface waypoint](https://www.openstreetmap.org/node/10168841827) · [Terminal street entrance](https://www.openstreetmap.org/node/3842788780)

## Verify the planner

Run `.venv/bin/python -m unittest discover -s tests -v` to exercise the router, ranking, provider responses, and browser forms offline. The tests include exact transfer boundaries, directional entrances and exits, early arrivals, and per-friend commitments when live data changes a trip.

The bundled corridor contains 4,817 scheduled movements on 543 runs of the 6 and 6X between Bleecker St and 68 St–Hunter College on December 2, 2026. Rebuild it with `python3 -m samples.extract_manhattan /path/to/original.zip`. The extractor verifies the source archive’s SHA-256. [MTA developer data](https://www.mta.info/developers)
