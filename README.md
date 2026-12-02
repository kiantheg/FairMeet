# FairMeet

FairMeet uses scheduled subway and walking times to help friends choose a meetup area. Run the examples with Python 3.10 or newer.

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

This second example uses the invented timetable. It shows how reaching the correct platform, catching a transfer, and walking to the meeting point affect each person's commitment and the group's ranked options.
