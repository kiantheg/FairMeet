# FairMeet

FairMeet helps up to three friends choose an NYC meetup area where there is a reason to spend time and each person can see what the trip will cost them in minutes.

## Working with the project owner

- Use Python for routing and group ranking. The project owner makes the product decisions and should be able to trace why a route or area wins.
- Prefer the smallest readable implementation that meets the requirement. Reuse existing logic and remove superseded code after checking its callers and tests.
- For each new routing rule, work through a tiny timetable together and predict the result. Write a failing test, then give the owner the first pass at the function. Review their attempt together and offer a hint or write a small piece when requested.
- Settle behavior with plain-language examples before choosing frameworks or importing citywide schedules.
- Start each feature on its own branch from the current `master`. Commit and push incremental work to that branch. When the feature is complete, open one pull request for review and merge it into `master` after approval. If a pull request already exists for the feature, keep using it.

## Product decisions

- Collect one to three starting addresses and one NYC “meet by” time on a single screen. Check live MTA updates automatically for each submission. Compare the whole journey to the same public meeting point, including walks to feasible entrances, waiting, rides, transfers, and the final walk. Consider walking the entire way.
- Show travel time and early arrival separately. For fairness, count each person's full commitment from leaving until the meetup. For a 6:30 dinner, leaving at 5:50 and arriving at 6:15 means 25 minutes traveling, 15 minutes early, and a 40-minute commitment.
- Recommend distinct NYC neighborhoods. Route every friend to the same named public meeting point in each area, then search around the recommended points for food and coffee. For each fully routed option, find the longest individual commitment. The lowest of those times is the benchmark. Consider areas whose longest commitment falls within five minutes of it, then favor the smaller gap between friends. The five-minute window and 15-minute target gap are tunable defaults.
- Show up to three distinct areas. For a solo search favor the shortest trip. Show source-attributed ratings and counts while browsing the nearby businesses. For a group with fewer than three shortlisted areas, show farther alternatives separately when they meet the target gap, with their extra commitment. Include a specific public meeting point, individual times, nearby places on the map, and the tradeoff. In the example, Union Square comes first for balance. Essex gives Jo a 16-minute saving and offers different dinner choices. If every worthwhile area misses the target, show the best available one and identify the longest commitment and its gap from the shortest.
- Share the meeting point and useful trip details. Keep exact origins out of shared results and persistent storage.

## Routing regressions

Keep the original transfer example in `tests/test_arrive_by.py` running through the same router as the app. Maya reaches Junction on A1 at 6:08. With a two-minute transfer she misses B1 at 6:09, catches B2 at 6:10, and reaches the meeting point at 6:30. Changing only B1’s trip ID to A1 lets her stay aboard and arrive at 6:24.

Run `.venv/bin/python -m unittest discover -s tests -v` from the repository root to include the Streamlit and realtime checks.
