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

**Live planning.** On submission FairMeet checks the active MTA feed groups once, so all friends and candidate areas use the same updates. It matches updates to a scheduled line, run, service date and stop. A usable prediction can change a transfer, a skipped stop can rule out boarding or alighting there, and a cancelled train is removed from the search. Trips without a usable update keep their scheduled times. An itinerary can therefore include both predicted and scheduled legs. The app checks the feeds again on the next submission. [MTA real-time feeds](https://api.mta.info/) · [MTA subway GTFS Realtime reference](https://www.mta.info/document/134521)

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

## Compare the three friends using mapped walks

```sh
python3 mta_group_demo.py --valhalla
python3 mta_group_demo.py --valhalla --rider Luis
```

The group run replays 13 saved Valhalla pedestrian routes. Five connect public starting landmarks to subway entrances, six are direct street walks to the two destinations, and two connect the 23 St exits to the park. Everyone heading to the park meets on the same footpath beside the Roscoe Conkling monument. At Grand Central, the direct street walks end at the E 42nd St entrance. FairMeet adds two minutes to reach the Main Concourse clock. The station-interior times and MTA schedule are the same as in the hand-estimated example. [Park meeting point](https://www.openstreetmap.org/node/10179045535) · [Terminal entrance](https://www.openstreetmap.org/node/3842788780)

The group view shows travel time, early arrival, and total commitment for each friend. Add `--rider Maya`, `--rider Luis`, or `--rider Jo` for personal directions and a comparison of walking with the best subway trip to each area.

| 6:30 p.m. meeting point | Maya’s commitment | Luis’s | Jo’s | Gap |
| --- | ---: | ---: | ---: | ---: |
| Roscoe Conkling monument, Madison Square Park | 16m 01s | 12m 39s | 16m 06s | 3m 27s |
| Information booth clock, Grand Central | 20m 01s | 9m 12s | 12m 36s | 10m 49s |

Grand Central qualifies because its longest commitment is just 3m 55s above the park’s. The park ranks first because its gap is smaller. Luis is the one rider whose mode changes from the hand-estimated example. His mapped walk to the park takes 12m 39s, so he can leave the Morgan at 6:17:21. The best subway trip means leaving at 6:15:24. Maya takes the uptown 6 and Jo takes the downtown 6 to either area.

The snapshots record the public coordinates, source service and original responses. The group snapshot also identifies the source of each public pin. FairMeet rounds each street estimate up to the next whole second when needed. To refresh both snapshots, run `python3 -m samples.fetch_jo_walks` and `python3 -m samples.fetch_group_walks`. Both commands request only the fixed public points in this example. Routing data © OpenStreetMap contributors, available under the Open Database License. [Valhalla route API](https://valhalla.github.io/valhalla/api/route/api-reference/) · [OpenStreetMap attribution and license](https://www.openstreetmap.org/copyright)

### Trace Jo’s walk and train to Grand Central

```sh
python3 mta_group_demo.py --valhalla --rider Jo --meet-by 18:31
```

For the December 2 schedule, the saved Valhalla routes put Jo **1m 36s** from the downtown stairs at Lexington and E 51st St, **3m 10s** from the elevator on E 52nd St, and **11m 53s** from Grand Central’s E 42nd St entrance on the outdoor route via Lexington. Each estimate starts on the Park Avenue sidewalk outside St. Bart’s. The subway doors use public MTA entrance and station records. [Park Avenue sidewalk](https://www.openstreetmap.org/way/1111970561) · [MTA entrance inventory](https://data.ny.gov/d/i9wp-a4ja) · [MTA station access](https://www.mta.info/accessibility/stations)

| Jo’s option for 6:31 p.m. | Leave the steps | Reach the Main Concourse clock |
| --- | ---: | ---: |
| Take the downtown 6 via the E 51st St stairs | 6:17:24 | 6:29:00 |
| Walk via Lexington Ave and E 42nd St | 6:17:07 | 6:31:00 |

The train lets Jo leave **17 seconds later**. That margin depends on walking and station estimates. The direct walk includes two minutes from the exterior door to the clock. The provider’s unconstrained route passed through the terminal underground on the way to the exterior door. To model an outdoor approach, the saved request passes through the sidewalk at Lexington and E 42nd St before entering the terminal. Other terminal entrances could give Jo a different result. [Surface waypoint](https://www.openstreetmap.org/node/10168841827) · [Terminal street entrance](https://www.openstreetmap.org/node/3842788780)

## Compare against the hand-estimated walks on the same 6 schedule

```sh
python3 mta_group_demo.py
python3 mta_group_demo.py --rider Jo
python3 mta_group_demo.py --rider Jo --meet-by 18:31
python3 mta_group_demo.py --rider Jo --meet-by 18:31 --close-crossing
```

The offline example uses a 6:30 p.m. meetup on December 2, 2026. Maya starts outside The Public Theater, Luis outside the Morgan Library & Museum, and Jo outside St. Bartholomew’s Church. Each can walk the whole way or take a scheduled 6 train via a mapped entrance and exit. The group view shows times and travel modes. The rider option adds the chosen doors, platforms and train runs. [The Public](https://publictheater.org/plan-your-visit/directions/) · [The Morgan](https://www.themorgan.org/visit/directions) · [St. Bart’s](https://stbarts.org/connect/directions-and-parking/)

| Public meeting point | Maya’s commitment | Luis’s | Jo’s | Gap |
| --- | ---: | ---: | ---: | ---: |
| Roscoe Conkling monument, Madison Square Park | 17m | 16m | 17m 30s | 1m 30s |
| Information booth clock, Grand Central Main Concourse | 21m | 11m | 14m | 10m |

The longest commitment at the park is 17m 30s. Grand Central qualifies because its longest commitment, 21m, is within five minutes. The park wins on the smaller gap. The terminal saves Luis five minutes and Jo three and a half. For dinner the park has Shake Shack and Eataly Flatiron. Grand Central has Veselka and the Oyster Bar. [Shake Shack](https://madisonsquarepark.org/park/park-guide/location/shake-shack/) · [Eataly](https://www.eataly.com/restaurants/new-york-city/nyc-flatiron/nyc-flatiron-la-pizza-and-la-pasta.html) · [Veselka](https://grandcentralterminal.com/shop/veselka/) · [Oyster Bar](https://grandcentralterminal.com/shop/oyster-bar-restaurant/)

**Trace Jo’s trip to Grand Central.** For 6:30 she can leave at 6:16 either way. The downtown 6 gets her to the clock at 6:29, one minute before the direct walk. For a 6:31 meetup she can walk from 6:17 and arrive exactly on time. The same router picks a different journey when only the deadline changes. In `planner.py`, `plan_meetup` asks for one journey per friend and destination. It passes the resulting commitments to `rank_areas` once everyone has a route.

**Try the crossing detour.** At 6:31, compare the last two commands. Jo’s small pedestrian map connects the steps at St. Bart’s to two subway doors and the Grand Central clock. Each sidewalk segment or crossing has an estimated time in minutes. Dijkstra’s algorithm adds those times and returns the quickest connected path. Closing the west-side crossing at Lexington Ave and E 48th St in the demo replaces one one-minute crossing with three. The direct walk becomes 16 minutes, so Jo would have to leave at 6:15. The path to the downtown 6 stairs still takes three minutes, and the train lets her leave at 6:16 and arrive at 6:29. Use `--rider Jo` to see the chosen path.

**Walking assumptions.** The named doors and public meeting points come from station and landmark records. Jo’s mapped paths use illustrative segment estimates in `midtown_walks.py`. Other street walks and station interiors use fixed estimates in `mta_landmarks.py`. The crossing closure is a simulation. This demo runs offline. At 23 St the downtown rider exits on the northwest corner for a three-minute walk west. The uptown rider exits on the northeast corner and gets an extra minute to cross Park Avenue South. At Grand Central both platforms connect via the mezzanine to the E 42nd St elevator, followed by an estimated two minutes to the clock. The example assumes the listed paths and venues are open. [MTA station access](https://www.mta.info/accessibility/stations) · [MTA elevator inventory](https://data.ny.gov/d/94fv-bak7) · [33 St station description](https://catalog.archives.gov/medialz/electronic-records/rg-079/NPS_NY/04001014.pdf#page=4) · [51 St downtown stairs](https://www.bers.nyc.gov/assets/planning/download/pdf/applicants/env-review/gem/12_feis.pdf#page=158) · [Astor Place kiosk](https://villagepreservation.org/2012/10/04/historic-station-sequel/) · [Park monument](https://madisonsquarepark.org/park/park-guide/location/roscoe-conkling-monument/) · [Terminal clock](https://grandcentralterminal.com/what-to-see/)

**Schedule coverage.** The group sample contains 4,817 scheduled movements on 543 runs of MTA routes `6` and `6X` between Bleecker St and 68 St–Hunter College in both directions. It keeps the original stop order, run IDs, seconds and boarding restrictions. Both examples use the same source archive identified below. Rebuild the group extract from that exact ZIP with `python3 -m samples.extract_manhattan /path/to/original.zip`. To compare another service day, pass `--feed` and `--date` to the group demo with a complete subway feed covering that date. [MTA developer data](https://www.mta.info/developers)

## Check a real downtown 6 trip

```sh
python3 mta_demo.py
python3 mta_demo.py --direct-walk 8
python3 mta_demo.py --meet-by 18:32:30
```

The offline example starts at the southwest corner elevator at E 28th Street and Park Avenue South. The downtown 6 serves platforms `633S` at 28 St and `634S` at 23 St. The rider uses the northwest corner elevator at E 23rd Street and Park Avenue South. The meeting point is the Roscoe Conkling monument at the southeast entrance to Madison Square Park. [MTA station access](https://www.mta.info/accessibility/stations) · [6 line stations](https://www.mta.info/maps/subway-line-maps/6-line) · [Park Conservancy monument guide](https://madisonsquarepark.org/park/park-guide/location/roscoe-conkling-monument/)

For a 6:30 p.m. meetup on December 2, 2026, the published train leaves 28 St at 6:23 and reaches 23 St at 6:24. The demo assumes two minutes from the street to the origin platform, two minutes from the destination platform to the street, and three minutes from the exit to the monument. That means entering at 6:21 and arriving at 6:29. The next train leaves at 6:26:30 and reaches the monument at 6:32:30 under the same assumptions. Walking directly takes an estimated ten minutes by default. The demo compares that option with the train using the same deadline. Live train and elevator status are outside this scheduled example.

The sample ZIP contains all 207 downtown 6 runs serving the consecutive platforms `633S` and `634S` on that service date. The excerpt preserves the original trip IDs and stop times. It was extracted from MTA New York City Transit's supplemented subway GTFS archive, retrieved December 2, 2026 (source SHA-256 `6eea75a67bcb6016820068e3c0ee5f729fcbc60602f95048fa285b69632d08cd`). The MTA updates the archive over time. [MTA developer data and feed details](https://www.mta.info/developers)

To try another service date, download the full feed and pass a date it covers. The reader selects the route and direction using the service calendar and dated additions or cancellations. Each invocation considers one NYC service day.

```sh
curl -fL https://rrgtfsfeeds.s3.amazonaws.com/gtfs_supplemented.zip -o /tmp/fairmeet-subway.zip
python3 mta_demo.py --feed /tmp/fairmeet-subway.zip --date 2026-12-02
```

## Trace the three-person ranking

```sh
python3 demo.py --rider Maya
python3 -m unittest discover -s tests -v
```

This example uses the invented timetable. It shows how reaching the correct platform, catching a transfer, and walking to the meeting point affect each person's commitment and the group's ranked options.
