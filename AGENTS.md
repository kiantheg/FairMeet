# FairMeet

FairMeet helps three friends choose an NYC subway meetup area where there is a reason to spend time and each person can see what the trip will cost them in minutes.

## Working with the project owner

- Use Python for routing and group ranking. The project owner makes the product decisions and should be able to trace why a route or area wins.
- For each new routing rule, work through a tiny timetable together and predict the result. Write a failing test, then give the owner the first pass at the function. Review their attempt together and offer a hint or write a small piece when requested.
- Settle behavior with plain-language examples before choosing frameworks or importing citywide schedules.
- Start each feature on its own branch from the current `master`. Commit and push incremental work to that branch. When the feature is complete, open one pull request for review and merge it into `master` after approval. If a pull request already exists for the feature, keep using it.

## Product decisions

- Collect three starting locations and one NYC “meet by” time on a single screen. Accept addresses, stations, or landmarks. Compare the whole journey to the same public meeting point, including walks to feasible entrances, waiting, rides, transfers, and the final walk. Consider walking the entire way.
- Show travel time and early arrival separately. For fairness, count each person's full commitment from leaving until the meetup. For a 6:30 dinner, leaving at 5:50 and arriving at 6:15 means 25 minutes traveling, 15 minutes early, and a 40-minute commitment.
- Rank curated food or coffee areas. For each area, find the longest individual commitment. The lowest of those times is the benchmark. Consider areas whose longest commitment falls within five minutes of it, then favor the smaller gap between friends. The five-minute window and 15-minute target gap are tunable defaults.
- Show up to three distinct areas. Include a specific public meeting point, individual times, concrete places to eat or get coffee, and the tradeoff. In the example, Union Square comes first for balance. Essex gives Jo a 16-minute saving and offers different dinner choices. If every worthwhile area misses the target, show the best available one and identify the longest commitment and its gap from the shortest.
- Share the meeting point and useful trip details. Keep exact origins out of shared results and persistent storage.

## First Python milestone

Use the invented timetable in `tests/FirstRoutingTest.java` as a reference. Start with one rider, one junction, and one destination. Maya leaves at 6:00, walks four minutes to train A1, and reaches Junction aboard it at 6:08. Changing trains takes two minutes. Both onward services reach the same exit, a four-minute walk from the meeting point.

| Service departing Junction at 6:09 | Expected journey |
| --- | --- |
| A different train, B1 | Maya misses B1 and can board B2 at 6:10 exactly. B2 reaches the exit at 6:26. She reaches the meeting point at 6:30. |
| A1 continuing on the same run | Maya stays aboard A1 through the 6:09 departure. A1 reaches the exit at 6:20. She reaches the meeting point at 6:24. |

Change only the 6:09 service's trip ID between the cases. Use Python's standard `unittest` to check both the train taken and arrival time at the meeting point. Run `python3 -m unittest discover -s tests -v` from the repository root. The milestone is complete when both tests pass and the owner can explain the six-minute difference. Three-person ranking follows this exercise.
